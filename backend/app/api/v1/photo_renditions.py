import hashlib
from threading import BoundedSemaphore, Lock
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.core.database import get_db
from app.core.exceptions import AppException, NotFoundException, ValidationException
from app.deps import require_role
from app.models.order import Order
from app.models.photo import Photo
from app.models.photo_rendition import PhotoRendition
from app.models.user import User
from app.schemas.photo_rendition import RenditionResponse, RetryRendition, SaveRendition
from app.services import photo_renditions as service
from app.services.customer_media import HEADERS, source_stream
from app.services.photo_access import require_order_access
from app.services.rendition_thumbnails import rendition_thumbnail
from app.services.tenancy import business_scope

router = APIRouter(tags=["photo-renditions"])
content_slots = BoundedSemaphore(2)
RenditionState = Literal["queued", "generating", "storing", "ready", "failed"]


@router.get("/renditions", response_model=list[RenditionResponse])
def list_workspace_renditions(
    response: Response,
    after: int | None = Query(None, ge=1),
    limit: int = Query(50, ge=1, le=100),
    state: RenditionState | None = Query(None),
    user: User = Depends(require_role("photographer")),
    db: Session = Depends(get_db),
):
    # Ownership comes from the current Order, never a caller-supplied order ID.
    query = (
        select(PhotoRendition)
        .join(Order, Order.id == PhotoRendition.order_id)
        .join(Photo, (Photo.id == PhotoRendition.photo_id) & (Photo.order_id == Order.id))
        .where(business_scope(db, Order, user))
    )
    if after is not None:
        query = query.where(PhotoRendition.id < after)
    if state is not None:
        query = query.where(PhotoRendition.state == state)
    rows = db.scalars(query.order_by(PhotoRendition.id.desc()).limit(limit)).all()
    response.headers.update(HEADERS)
    return [service.response(row) for row in rows]


@router.post(
    "/orders/{order_id}/photos/{photo_id}/renditions",
    response_model=RenditionResponse,
    status_code=202,
)
def save_rendition(
    order_id: int,
    photo_id: int,
    req: SaveRendition,
    tasks: BackgroundTasks,
    response: Response,
    user: User = Depends(require_role("photographer")),
    db: Session = Depends(get_db),
):
    row, scheduled = service.reserve(db, order_id, photo_id, user, req)
    result = service.response(row)
    if scheduled:
        tasks.add_task(service.generate, row.id, row.lease_token)
    response.status_code = 200 if row.state == "ready" else 202
    response.headers.update(HEADERS)
    return result


@router.get("/orders/{order_id}/renditions", response_model=list[RenditionResponse])
def list_renditions(
    order_id: int,
    response: Response,
    photo_id: int | None = Query(None, ge=1),
    after: int | None = Query(None, ge=1),
    limit: int = Query(50, ge=1, le=100),
    state: RenditionState | None = Query(None),
    user: User = Depends(require_role("photographer")),
    db: Session = Depends(get_db),
):
    require_order_access(db, order_id, user)
    query = select(PhotoRendition).where(PhotoRendition.order_id == order_id)
    if photo_id is not None:
        service.access_photo(db, order_id, photo_id, user, write=False)
        query = query.where(PhotoRendition.photo_id == photo_id)
    if after is not None:
        query = query.where(PhotoRendition.id < after)
    if state is not None:
        query = query.where(PhotoRendition.state == state)
    rows = db.scalars(query.order_by(PhotoRendition.id.desc()).limit(limit)).all()
    response.headers.update(HEADERS)
    return [service.response(row) for row in rows]


def owned(db, order_id, rid, user):
    require_order_access(db, order_id, user)
    row = db.get(PhotoRendition, rid)
    if row is None or row.order_id != order_id:
        raise NotFoundException("Rendition")
    service.access_photo(db, order_id, row.photo_id, user, write=False)
    return row


@router.get("/orders/{order_id}/renditions/{rid}/thumbnail")
def rendition_thumbnail_content(
    order_id: int,
    rid: int,
    request: Request,
    size: int = Query(512, json_schema_extra={"enum": [256, 512]}),
    user: User = Depends(require_role("photographer")),
    db: Session = Depends(get_db),
):
    if set(request.query_params) - {"size"}:
        raise ValidationException("Unknown rendition thumbnail query parameter")
    if size not in (256, 512):
        raise ValidationException("Unsupported rendition thumbnail size")
    row = owned(db, order_id, rid, user)
    if row.state != "ready" or not row.storage_key or not row.size_bytes:
        raise AppException("RENDITION_NOT_READY", "Rendered asset is not ready", status_code=409)
    content, status = rendition_thumbnail(row, size)
    return Response(
        content,
        media_type="image/jpeg",
        headers={
            **HEADERS,
            "X-Thumbnail-Cache": status,
            "Content-Disposition": (
                f'inline; filename="photo-{row.photo_id}-v{row.version_no}-thumbnail.jpg"'
            ),
        },
    )


@router.get("/orders/{order_id}/renditions/{rid}", response_model=RenditionResponse)
def get_rendition(
    order_id: int,
    rid: int,
    response: Response,
    user: User = Depends(require_role("photographer")),
    db: Session = Depends(get_db),
):
    row = owned(db, order_id, rid, user)
    response.headers.update(HEADERS)
    return service.response(row)


@router.post(
    "/orders/{order_id}/renditions/{rid}/retry", response_model=RenditionResponse, status_code=202
)
def retry_rendition(
    order_id: int,
    rid: int,
    req: RetryRendition,
    tasks: BackgroundTasks,
    response: Response,
    user: User = Depends(require_role("photographer")),
    db: Session = Depends(get_db),
):
    row, scheduled = service.retry_snapshot(db, owned(db, order_id, rid, user), user, req)
    result = service.response(row)
    if scheduled:
        tasks.add_task(service.generate, row.id, row.lease_token)
    response.status_code = 200 if row.state == "ready" else 202
    response.headers.update(HEADERS)
    return result


@router.get("/orders/{order_id}/renditions/{rid}/content")
def rendition_content(
    order_id: int,
    rid: int,
    user: User = Depends(require_role("photographer")),
    db: Session = Depends(get_db),
):
    row = owned(db, order_id, rid, user)
    if row.state != "ready" or not row.storage_key or not row.size_bytes:
        raise AppException("RENDITION_NOT_READY", "Rendered asset is not ready", status_code=409)
    if not content_slots.acquire(False):
        raise AppException("MEDIA_BUSY", "Private media readers busy", status_code=429)
    context = source_stream(row.storage_key)
    try:
        stream = context.__enter__()
        digest, size = hashlib.sha256(), 0
        while chunk := stream.read(64 * 1024):
            size += len(chunk)
            if size > service.MAX_OUTPUT_BYTES:
                break
            digest.update(chunk)
        if size != row.size_bytes or digest.hexdigest() != row.sha256:
            raise AppException(
                "RENDITION_INTEGRITY_FAILED", "Stored asset integrity check failed", status_code=503
            )
        stream.seek(0)
    except BaseException:
        context.__exit__(None, None, None)
        content_slots.release()
        raise
    lock, closed = Lock(), False

    def close():
        nonlocal closed
        with lock:
            if not closed:
                closed = True
                try:
                    context.__exit__(None, None, None)
                finally:
                    content_slots.release()

    def chunks():
        try:
            while chunk := stream.read(64 * 1024):
                yield chunk
        finally:
            close()

    return StreamingResponse(
        chunks(),
        media_type="image/jpeg",
        background=BackgroundTask(close),
        headers={
            **HEADERS,
            "Content-Length": str(row.size_bytes),
            "Content-Disposition": f'inline; filename="photo-{row.photo_id}-v{row.version_no}.jpg"',
            "X-Content-SHA256": row.sha256,
        },
    )
