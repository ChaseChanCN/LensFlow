"""Durable reservations, fenced attempts and journaled files for private renditions."""

import hashlib
import logging
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.database import SessionLocal
from app.core.exceptions import AppException, NotFoundException
from app.models.photo_edit_draft import PhotoEditDraft
from app.models.photo_rendition import PhotoRendition
from app.models.user import User
from app.schemas.image_edit import parse_edit_parameters
from app.schemas.photo_rendition import RenditionResponse
from app.services.image_editor import edited_jpeg
from app.services.photo_access import require_photo_access
from app.services.photo_edit_draft import revision_conflict, source_conflict, source_fingerprint
from app.services.storage import get_storage

LEASE_SECONDS = 300
MAX_OUTPUT_BYTES = 128 * 1024 * 1024
log = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def response(row):
    return RenditionResponse(
        **{key: getattr(row, key) for key in RenditionResponse.model_fields if key != "parameters"},
        parameters=parse_edit_parameters(row.parameters_json),
    )


def access_photo(db, order_id, photo_id, user, *, write=True):
    photo = require_photo_access(db, photo_id, user, write=write)
    if photo.order_id != order_id:
        raise NotFoundException("Photo")
    return photo


def cleanup_key(key):
    if not key:
        return
    if not re.fullmatch(r"rendition-[0-9a-f]{32}\.jpg", key):
        raise AppException(
            "RENDITION_CLEANUP_FAILED", "Owned artifact cleanup unavailable", status_code=503
        )
    try:
        storage = get_storage()
        if not storage.delete(key) and storage.exists(key):
            raise OSError()
    except (OSError, ImportError):
        raise AppException(
            "RENDITION_CLEANUP_FAILED", "Owned artifact cleanup unavailable", status_code=503
        ) from None


def reserve(db, order_id, photo_id, user, req):
    photo = access_photo(db, order_id, photo_id, user)
    # A bounded row lock on PostgreSQL; a real writer lock on SQLite, too.
    # Shared with deletion: don't remove a source between reservation and FK insertion.
    db.execute(text("UPDATE photos SET id=id WHERE id=:id"), {"id": photo.id})
    db.refresh(photo)
    access_photo(db, order_id, photo_id, user)
    prior = db.scalar(
        select(PhotoRendition)
        .where(PhotoRendition.user_id == user.id, PhotoRendition.request_id == req.request_id)
        .with_for_update()
    )
    if prior and (
        prior.photo_id != photo_id
        or prior.order_id != order_id
        or prior.draft_revision != req.expected_revision
        or prior.source_sha256 != req.expected_source_sha256
    ):
        raise AppException(
            "IDEMPOTENCY_CONFLICT", "Request ID belongs to another edit", status_code=409
        )
    if prior and prior.state == "ready":
        return prior, False
    if prior and prior.state != "failed" and prior.lease_expires_at > now():
        return prior, False
    fingerprint = source_fingerprint(photo.storage_key)
    if fingerprint != req.expected_source_sha256:
        source_conflict()
    draft = db.scalar(
        select(PhotoEditDraft)
        .where(PhotoEditDraft.photo_id == photo_id, PhotoEditDraft.user_id == user.id)
        .with_for_update()
    )
    if not draft or draft.revision != req.expected_revision:
        revision_conflict()
    if draft.source_sha256 != fingerprint:
        source_conflict()
    row = prior or db.scalar(
        select(PhotoRendition)
        .where(
            PhotoRendition.photo_id == photo_id,
            PhotoRendition.user_id == user.id,
            PhotoRendition.draft_revision == draft.revision,
            PhotoRendition.source_sha256 == fingerprint,
        )
        .with_for_update()
    )
    if row and (row.state == "ready" or (row.state != "failed" and row.lease_expires_at > now())):
        return row, False
    if row:
        # A failed/expired attempt's key stays journaled until cleanup succeeds.
        cleanup_key(row.storage_key)
    else:
        version = (
            db.scalar(
                select(func.max(PhotoRendition.version_no)).where(
                    PhotoRendition.photo_id == photo_id
                )
            )
            or 0
        )
        row = PhotoRendition(
            order_id=order_id,
            photo_id=photo_id,
            user_id=user.id,
            request_id=req.request_id,
            draft_revision=draft.revision,
            version_no=version + 1,
            parameters_json=draft.parameters_json,
            source_sha256=fingerprint,
            mime="image/jpeg",
        )
        db.add(row)
    row.state = "queued"
    row.lease_token = uuid4().hex
    row.lease_expires_at = now() + timedelta(seconds=LEASE_SECONDS)
    row.storage_key = None
    row.failure_code = None
    row.updated_at = now()
    try:
        db.commit()
    except (IntegrityError, OperationalError):
        db.rollback()
        raise AppException(
            "RENDITION_CONFLICT", "Concurrent reservation; retry the same request", status_code=409
        ) from None
    db.refresh(row)
    return row, True


def transition(db, rid, token, from_state, **values):
    result = db.execute(
        update(PhotoRendition)
        .where(
            PhotoRendition.id == rid,
            PhotoRendition.lease_token == token,
            PhotoRendition.state == from_state,
        )
        .values(updated_at=now(), **values)
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return result.rowcount == 1


def retry_snapshot(db, row, user, req):
    """Recover an acknowledged immutable version even when the live draft moved on."""
    photo = access_photo(db, row.order_id, row.photo_id, user)
    if row.user_id != user.id:
        raise AppException("FORBIDDEN", "Only the author can retry this snapshot", status_code=403)
    db.execute(text("UPDATE photos SET id=id WHERE id=:id"), {"id": photo.id})
    db.refresh(row, with_for_update=True)
    if row.draft_revision != req.expected_revision:
        revision_conflict()
    if row.source_sha256 != req.expected_source_sha256:
        source_conflict()
    if row.state == "ready" or (row.state != "failed" and row.lease_expires_at > now()):
        return row, False
    if source_fingerprint(photo.storage_key) != row.source_sha256:
        source_conflict()
    cleanup_key(row.storage_key)
    row.state = "queued"
    row.lease_token = uuid4().hex
    row.lease_expires_at = now() + timedelta(seconds=LEASE_SECONDS)
    row.storage_key = None
    row.failure_code = None
    row.updated_at = now()
    db.commit()
    db.refresh(row)
    return row, True


def generate(rid, token):
    """FastAPI BackgroundTasks runs this sync function off the async event loop.

    No volatile queue is authoritative. A restarted/stale job is recoverable by
    explicitly repeating its reservation after the 5-minute lease, with fencing.
    """
    key = None
    try:
        with SessionLocal() as db:
            if not transition(db, rid, token, "queued", state="generating"):
                return
            row = db.get(PhotoRendition, rid)
            user = db.get(User, row.user_id)
            if not user or not user.is_active or user.role != "photographer":
                raise AppException("FORBIDDEN", "Photographer access revoked", status_code=403)
            photo = access_photo(db, row.order_id, row.photo_id, user)
            content, size, fingerprint = edited_jpeg(
                photo.storage_key, parse_edit_parameters(row.parameters_json), wait_seconds=5
            )
            if fingerprint != row.source_sha256:
                source_conflict()
            if len(content) > MAX_OUTPUT_BYTES:
                raise AppException(
                    "IMAGE_TOO_LARGE", "Rendered file exceeds safety limit", status_code=413
                )
            key = f"rendition-{uuid4().hex}.jpg"
            # Commit the owned key BEFORE any write; even a process crash leaves
            # enough information to remove an incomplete/uncommitted file.
            if not transition(db, rid, token, "generating", state="storing", storage_key=key):
                return
            get_storage().save_reserved(key, content, "image/jpeg")
            # An expired worker can never publish over a reclaimed attempt.
            if not transition(
                db,
                rid,
                token,
                "storing",
                state="ready",
                sha256=hashlib.sha256(content).hexdigest(),
                size_bytes=len(content),
                width=size[0],
                height=size[1],
            ):
                cleanup_key(key)
    except Exception as error:
        # A lost commit acknowledgement is not proof of rollback. Never delete
        # the file of an already committed ready row (or an unverifiable commit).
        if key:
            try:
                with SessionLocal() as check:
                    recorded = check.get(PhotoRendition, rid)
                    if recorded and recorded.state == "ready" and recorded.storage_key == key:
                        return
            except Exception:
                log.warning("Rendition commit acknowledgement requires recovery for record %s", rid)
                return
        cleaned = False
        try:
            cleanup_key(key)
            cleaned = True
        except Exception:
            log.warning("Rendition cleanup pending for record %s", rid)
        code = error.code if isinstance(error, AppException) else "RENDITION_FAILED"
        try:
            with SessionLocal() as db:
                db.execute(
                    update(PhotoRendition)
                    .where(
                        PhotoRendition.id == rid,
                        PhotoRendition.lease_token == token,
                        PhotoRendition.state != "ready",
                    )
                    .values(
                        state="failed",
                        failure_code=code,
                        **({"storage_key": None} if cleaned else {}),
                        updated_at=now(),
                    )
                )
                db.commit()
        except Exception:
            # Reservation/key journal survives. Explicit retry after lease expiry
            # will fence this attempt and clean only its owned key.
            log.warning("Rendition recovery required for record %s", rid)
