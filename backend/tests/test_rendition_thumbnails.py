"""Read-only saved-artifact derivatives; all writes use conftest's isolated DB/storage."""

import hashlib
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from app.core.config import settings
from app.core.exceptions import AppException
from app.core.security import create_access_token
from app.models.order import Order
from app.models.photo_rendition import PhotoRendition
from app.services import rendition_thumbnails as thumbnails
from app.services.image_editor import decode_jpeg, render_slot
from app.services.photo_renditions import MAX_OUTPUT_BYTES
from tests.test_photo_renditions import setup_draft


@pytest.fixture
def saved(client, jpeg_case):
    db, users, order, photo, storage, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    rid = client.post(url, json=body, headers=headers).json()["id"]
    db.expire_all()
    row = db.get(PhotoRendition, rid)
    assert row.state == "ready"
    return jpeg_case, row, f"/api/v1/orders/{order.id}/renditions/{rid}/thumbnail"


@pytest.mark.parametrize("size", [256, 512])
def test_actual_saved_pixels_aspect_cache_private_headers_and_original_hash(client, saved, size):
    case, row, url = saved
    _, _, _, photo, storage, headers = case
    original = Path(storage.get_path(photo.storage_key)).read_bytes()
    rendered = Path(storage.get_path(row.storage_key)).read_bytes()
    result = client.get(url, params={"size": size}, headers=headers)
    assert result.status_code == 200
    assert result.headers["content-type"] == "image/jpeg"
    assert result.headers["x-thumbnail-cache"] == "MISS"
    assert "no-store" in result.headers["cache-control"]
    assert "Authorization" in result.headers["vary"]
    assert result.headers["x-content-type-options"] == "nosniff"
    assert row.storage_key not in str(result.headers)
    with Image.open(BytesIO(result.content)) as image:
        assert image.format == "JPEG" and max(image.size) <= size
        # The saved snapshot was rotated/cropped: source is portrait, saved pixels landscape.
        assert image.width > image.height
        assert abs(image.width / image.height - row.width / row.height) < 2 / image.height
        assert not image.getexif().get(274)
    cached = client.get(url, params={"size": size}, headers=headers)
    assert cached.status_code == 200 and cached.headers["x-thumbnail-cache"] == "HIT"
    assert cached.content == result.content
    assert Path(storage.get_path(photo.storage_key)).read_bytes() == original
    assert Path(storage.get_path(row.storage_key)).read_bytes() == rendered
    metadata = client.get(url.removesuffix("/thumbnail"), headers=headers).json()
    assert "storage_key" not in metadata and "lease_token" not in metadata


def test_cached_thumbnail_still_checks_role_order_and_current_ownership(client, saved):
    case, row, url = saved
    db, users, order, _, _, headers = case
    assert client.get(url, headers=headers).status_code == 200
    assert client.get(url).status_code == 401
    for user in users[1:]:
        auth = {"Authorization": "Bearer " + create_access_token(str(user.id))}
        assert client.get(url, headers=auth).status_code == 403
    other = Order(
        booking_id=2, photographer_id=users[0].id, client_id=users[2].id, status="WAITING_UPLOAD"
    )
    db.add(other)
    db.commit()
    wrong_order = url.replace(f"orders/{order.id}", f"orders/{other.id}")
    assert client.get(wrong_order, headers=headers).status_code == 404
    missing = url.replace(f"/{row.id}/thumbnail", "/999999/thumbnail")
    assert client.get(missing, headers=headers).status_code == 404
    order.photographer_id = users[1].id
    db.commit()
    assert client.get(url, headers=headers).status_code == 403
    new_owner = {"Authorization": "Bearer " + create_access_token(str(users[1].id))}
    transferred = client.get(url, headers=new_owner)
    assert transferred.status_code == 200 and transferred.headers["x-thumbnail-cache"] == "HIT"


@pytest.mark.parametrize("state", ["queued", "generating", "storing", "failed"])
def test_not_ready_is_rejected_even_after_cache_was_populated(client, saved, state):
    case, row, url = saved
    db, _, _, _, _, headers = case
    assert client.get(url, headers=headers).status_code == 200
    row.state = state
    db.commit()
    result = client.get(url, headers=headers)
    assert result.status_code == 409 and result.json()["code"] == "RENDITION_NOT_READY"


@pytest.mark.parametrize(
    "query", ["size=0", "size=128", "size=1024", "size=bad", "storage_key=../original.jpg"]
)
def test_invalid_query_is_rejected(client, saved, query):
    case, _, url = saved
    assert client.get(url + "?" + query, headers=case[-1]).status_code == 422


def test_tampered_and_missing_saved_file_cannot_be_hidden_by_thumbnail_cache(client, saved):
    case, row, url = saved
    _, _, _, _, storage, headers = case
    assert client.get(url, headers=headers).status_code == 200
    path = Path(storage.get_path(row.storage_key))
    content = path.read_bytes()
    path.write_bytes(b"tampered")
    invalid = client.get(url, headers=headers)
    assert invalid.status_code == 503 and invalid.json()["code"] == "RENDITION_INTEGRITY_FAILED"
    path.unlink()
    assert client.get(url, headers=headers).status_code == 404
    # Failure releases admission slots; a repaired real artifact can be read again.
    path.write_bytes(content)
    assert client.get(url, headers=headers).status_code == 200


def test_invalid_jpeg_with_matching_digest_is_not_returned_as_success(client, saved):
    case, row, url = saved
    db, _, _, _, storage, headers = case
    invalid = b"not a jpeg"
    Path(storage.get_path(row.storage_key)).write_bytes(invalid)
    row.size_bytes, row.sha256 = len(invalid), hashlib.sha256(invalid).hexdigest()
    db.commit()
    result = client.get(url, headers=headers)
    assert result.status_code == 422 and result.json()["code"] == "INVALID_JPEG"


def test_pixel_dimension_and_recorded_dimension_limits(client, saved, monkeypatch):
    case, row, url = saved
    db, _, _, _, _, headers = case
    with monkeypatch.context() as patch:
        patch.setattr(settings, "image_max_pixels", 10)
        assert client.get(url, headers=headers).status_code == 413
    with monkeypatch.context() as patch:
        patch.setattr(settings, "image_max_dimension", 10)
        assert client.get(url, headers=headers).status_code == 413
    row.width += 1
    db.commit()
    invalid = client.get(url, headers=headers)
    assert invalid.status_code == 503 and invalid.json()["code"] == "RENDITION_INTEGRITY_FAILED"


def test_saved_output_limit_is_independent_of_original_upload_limit(client, saved, monkeypatch):
    case, row, url = saved
    db, _, _, _, storage, headers = case
    content = Path(storage.get_path(row.storage_key)).read_bytes()
    monkeypatch.setattr(settings, "image_max_bytes", 1)
    with pytest.raises(AppException) as original:
        decode_jpeg(content)
    assert original.value.status_code == 413
    assert MAX_OUTPUT_BYTES == 128 * 1024 * 1024
    assert client.get(url, headers=headers).status_code == 200
    row.size_bytes = MAX_OUTPUT_BYTES + 1
    db.commit()
    assert client.get(url, headers=headers).status_code == 413


def test_reader_and_expensive_render_limits_return_retryable_errors_and_release(client, saved):
    case, _, url = saved
    headers = case[-1]
    assert thumbnails.thumbnail_slots.acquire(False)
    assert thumbnails.thumbnail_slots.acquire(False)
    try:
        assert client.get(url, headers=headers).status_code == 429
    finally:
        thumbnails.thumbnail_slots.release()
        thumbnails.thumbnail_slots.release()
    with render_slot():
        assert client.get(url, headers=headers).status_code == 429
    assert client.get(url, headers=headers).status_code == 200
    # Cache hits only decode the bounded cache image and need no expensive render slot.
    with render_slot():
        assert client.get(url, headers=headers).status_code == 200


@pytest.mark.parametrize("scope", ["workspace", "order"])
def test_state_filter_is_applied_before_limit_and_preserves_keyset(client, jpeg_case, scope):
    db, _, order, _, _, headers = jpeg_case
    rows = []
    for exposure in [0.2, 0.4, 0.6]:
        url, body = setup_draft(client, jpeg_case, exposure)
        rows.append(client.post(url, json=body, headers=headers).json())
    db.expire_all()
    db.get(PhotoRendition, rows[1]["id"]).state = "failed"
    db.get(PhotoRendition, rows[2]["id"]).state = "queued"
    db.commit()
    base = "/api/v1/renditions" if scope == "workspace" else f"/api/v1/orders/{order.id}/renditions"
    default = client.get(base, headers=headers)
    assert [r["id"] for r in default.json()] == [r["id"] for r in reversed(rows)]
    ready = client.get(base, params={"state": "ready", "limit": 1}, headers=headers)
    assert ready.status_code == 200 and [r["id"] for r in ready.json()] == [rows[0]["id"]]
    failed = client.get(base, params={"state": "failed", "after": rows[2]["id"]}, headers=headers)
    assert [r["id"] for r in failed.json()] == [rows[1]["id"]]
    assert client.get(base, params={"state": "delivered"}, headers=headers).status_code == 422
    assert client.get(base, params={"state": "ready"}).status_code == 401
