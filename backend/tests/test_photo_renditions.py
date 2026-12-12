import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from threading import Event
from uuid import uuid4

import pytest
from PIL import Image, ImageChops

from app.core.security import create_access_token
from app.models.delivery import Delivery
from app.models.order import Order
from app.models.photo_rendition import PhotoRendition
from app.models.retouch import RetouchVersion
from app.services import photo_renditions as service
from app.services.storage import LocalStorage


def setup_draft(client, case, exposure=1):
    db, users, order, photo, storage, headers = case
    draft_url = f"/api/v1/photos/{photo.id}/edit-draft"
    state = client.get(draft_url, headers=headers).json()
    saved = client.put(
        draft_url,
        headers=headers,
        json={
            "parameters": {
                "schema_version": 2,
                "exposure_ev": exposure,
                "contrast": 10,
                "saturation": -5,
                "geometry": {
                    "rotation_quadrants": 1,
                    "flip_horizontal": True,
                    "flip_vertical": False,
                    "crop": {"x": 0.1, "y": 0.1, "width": 0.8, "height": 0.8},
                },
            },
            "expected_revision": state["revision"],
            "expected_source_sha256": state["source_sha256"],
        },
    )
    assert saved.status_code == 200
    return f"/api/v1/orders/{order.id}/photos/{photo.id}/renditions", {
        "request_id": str(uuid4()),
        "expected_revision": saved.json()["revision"],
        "expected_source_sha256": state["source_sha256"],
    }


def test_real_jpeg_persist_hash_versions_permissions_and_no_formal_delivery(client, jpeg_case):
    db, users, order, photo, storage, headers = jpeg_case
    before = Path(storage.get_path(photo.storage_key)).read_bytes()
    url, body = setup_draft(client, jpeg_case)
    posted = client.post(url, json=body, headers=headers)
    assert posted.status_code == 202 and posted.json()["state"] == "queued"
    rid = posted.json()["id"]
    item_url = f"/api/v1/orders/{order.id}/renditions/{rid}"
    ready = client.get(item_url, headers=headers).json()
    assert ready["state"] == "ready" and ready["version_no"] == 1
    assert ready["draft_revision"] == 1 and ready["parameters"]["exposure_ev"] == 1
    assert "storage_key" not in ready and "lease_token" not in ready
    content = client.get(item_url + "/content", headers=headers)
    assert content.status_code == 200 and content.headers["content-type"] == "image/jpeg"
    assert content.headers["content-disposition"].startswith("inline;")
    assert "no-store" in content.headers["cache-control"]
    assert hashlib.sha256(content.content).hexdigest() == ready["sha256"]
    assert len(content.content) == ready["size_bytes"]
    with Image.open(BytesIO(content.content)) as image:
        assert image.size == (ready["width"], ready["height"])
        assert (
            image.width == round(606 * 0.9) - round(606 * 0.1) or abs(image.width - 606 * 0.8) <= 2
        )
    assert content.content != before
    neutral = {**ready["parameters"], "exposure_ev": 0, "contrast": 0, "saturation": 0}
    baseline = client.post(
        f"/api/v1/photos/{photo.id}/export", json={"edit": neutral}, headers=headers
    )
    assert baseline.status_code == 200
    with (
        Image.open(BytesIO(content.content)) as rendered,
        Image.open(BytesIO(baseline.content)) as original,
    ):
        assert rendered.size == original.size
        assert ImageChops.difference(rendered, original).getbbox() is not None
    db.expire_all()
    row = db.get(PhotoRendition, rid)
    assert Path(storage.get_path(row.storage_key)).read_bytes() == content.content
    assert Path(storage.get_path(photo.storage_key)).read_bytes() == before
    assert db.get(Order, order.id).status == "WAITING_UPLOAD"
    assert db.query(Delivery).count() == db.query(RetouchVersion).count() == 0
    assert client.get(f"/api/v1/orders/{order.id}/renditions", headers=headers).json()[0] == ready
    same = client.post(url, json=body, headers=headers)
    assert same.status_code == 200 and same.json()["id"] == rid
    another_request = client.post(url, json={**body, "request_id": str(uuid4())}, headers=headers)
    assert another_request.json()["id"] == rid and db.query(PhotoRendition).count() == 1
    url, second_body = setup_draft(client, jpeg_case, 0.5)
    second = client.post(url, json=second_body, headers=headers).json()
    assert second["version_no"] == 2 and second["id"] != rid
    assert client.get(item_url + "/content", headers=headers).content == content.content
    assert (
        client.delete(f"/api/v1/orders/{order.id}/photos/{photo.id}", headers=headers).status_code
        == 409
    )
    assert Path(storage.get_path(photo.storage_key)).read_bytes() == before


def test_auth_ownership_wrong_order_and_client_never_sees_private_versions(client, jpeg_case):
    db, users, order, photo, storage, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    rid = client.post(url, json=body, headers=headers).json()["id"]
    base = f"/api/v1/orders/{order.id}/renditions"
    for path in [base, f"{base}/{rid}", f"{base}/{rid}/content"]:
        assert client.get(path).status_code == 401
        for user in users[1:]:
            auth = {"Authorization": "Bearer " + create_access_token(str(user.id))}
            assert client.get(path, headers=auth).status_code == 403
            assert client.post(url, json=body, headers=auth).status_code == 403
    other = Order(
        booking_id=2, photographer_id=users[0].id, client_id=users[2].id, status="WAITING_UPLOAD"
    )
    db.add(other)
    db.commit()
    assert (
        client.post(
            url.replace(f"orders/{order.id}", f"orders/{other.id}"), json=body, headers=headers
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/orders/{other.id}/renditions/{rid}/content", headers=headers
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/orders/{other.id}/renditions", headers=headers).json() == []


def test_workspace_library_is_paginated_and_owned_by_current_order(client, jpeg_case):
    db, users, order, photo, storage, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    first = client.post(url, json=body, headers=headers).json()
    url, body = setup_draft(client, jpeg_case, 0.5)
    second = client.post(url, json=body, headers=headers).json()
    result = client.get("/api/v1/renditions?limit=1", headers=headers)
    assert result.status_code == 200 and "no-store" in result.headers["cache-control"]
    assert [row["id"] for row in result.json()] == [second["id"]]
    after = client.get(f"/api/v1/renditions?after={second['id']}", headers=headers).json()
    assert [row["id"] for row in after] == [first["id"]]
    assert all("storage_key" not in row for row in after)
    assert client.get("/api/v1/renditions").status_code == 401
    for user in users[1:]:
        auth = {"Authorization": "Bearer " + create_access_token(str(user.id))}
        result = client.get("/api/v1/renditions", headers=auth)
        if user.role == "photographer":
            assert result.status_code == 200 and result.json() == []
        else:
            assert result.status_code == 403
    # Historical author alone is never the authorization source after transfer.
    order.photographer_id = users[1].id
    db.commit()
    assert client.get("/api/v1/renditions", headers=headers).json() == []
    new_owner = {"Authorization": "Bearer " + create_access_token(str(users[1].id))}
    assert len(client.get("/api/v1/renditions", headers=new_owner).json()) == 2
    assert client.get("/api/v1/renditions?limit=101", headers=headers).status_code == 422
    assert client.get("/api/v1/renditions?after=-1", headers=headers).status_code == 422


@pytest.mark.parametrize(
    "change",
    [
        {"expected_revision": 0},
        {"expected_revision": True},
        {"request_id": "../evil"},
        {"storage_key": "../original.jpg"},
        {"parameters": {}},
        {"expected_source_sha256": "bad"},
    ],
)
def test_invalid_contract_has_no_artifact(client, jpeg_case, change):
    db, users, order, photo, storage, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    assert client.post(url, json={**body, **change}, headers=headers).status_code == 422
    assert db.query(PhotoRendition).count() == 0


def test_stale_revision_and_source_are_not_silently_exported(client, jpeg_case):
    db, users, order, photo, storage, headers = jpeg_case
    url, old = setup_draft(client, jpeg_case)
    _, current = setup_draft(client, jpeg_case, 0.3)
    assert client.post(url, json=old, headers=headers).status_code == 409
    source = Path(storage.get_path(photo.storage_key))
    source.write_bytes(source.read_bytes() + b"changed")
    assert client.post(url, json=current, headers=headers).status_code == 412
    assert db.query(PhotoRendition).count() == 0


def test_request_id_cannot_be_reused_for_different_version(client, jpeg_case):
    _, _, _, _, _, headers = jpeg_case
    url, first = setup_draft(client, jpeg_case)
    client.post(url, json=first, headers=headers)
    _, second = setup_draft(client, jpeg_case, 0.4)
    result = client.post(url, json={**second, "request_id": first["request_id"]}, headers=headers)
    assert result.status_code == 409 and result.json()["code"] == "IDEMPOTENCY_CONFLICT"


def test_partial_storage_failure_is_private_cleaned_and_retryable(client, jpeg_case, monkeypatch):
    db, users, order, photo, storage, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    original = LocalStorage.save_reserved

    def partial(self, key, content, content_type=""):
        Path(self.get_path(key)).write_bytes(b"partial")
        raise OSError("sensitive internal path")

    monkeypatch.setattr(LocalStorage, "save_reserved", partial)
    rid = client.post(url, json=body, headers=headers).json()["id"]
    item = f"/api/v1/orders/{order.id}/renditions/{rid}"
    state = client.get(item, headers=headers)
    assert state.json()["state"] == "failed" and "sensitive" not in state.text
    assert client.get(item + "/content", headers=headers).status_code == 409
    assert not list(Path(storage.base_path).glob("rendition-*"))
    monkeypatch.setattr(LocalStorage, "save_reserved", original)
    assert client.post(url, json=body, headers=headers).json()["id"] == rid
    assert client.get(item, headers=headers).json()["state"] == "ready"
    db.expire_all()
    assert db.query(PhotoRendition).count() == 1


def test_failed_cleanup_stays_journaled_then_reclaims_owned_file(client, jpeg_case, monkeypatch):
    db, users, order, photo, storage, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    original_write, original_cleanup = LocalStorage.save_reserved, service.cleanup_key

    def partial(self, key, content, content_type=""):
        Path(self.get_path(key)).write_bytes(b"partial")
        raise OSError()

    monkeypatch.setattr(LocalStorage, "save_reserved", partial)
    monkeypatch.setattr(service, "cleanup_key", lambda key: (_ for _ in ()).throw(OSError()))
    rid = client.post(url, json=body, headers=headers).json()["id"]
    db.expire_all()
    row = db.get(PhotoRendition, rid)
    old_key = row.storage_key
    assert row.state == "failed" and storage.exists(old_key)
    monkeypatch.setattr(LocalStorage, "save_reserved", original_write)
    monkeypatch.setattr(service, "cleanup_key", original_cleanup)
    client.post(url, json=body, headers=headers)
    db.expire_all()
    assert db.get(PhotoRendition, rid).state == "ready" and not storage.exists(old_key)


def test_commit_failure_after_write_does_not_publish_success(client, jpeg_case, monkeypatch):
    db, users, order, photo, storage, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    original = service.transition

    def failing(db, rid, token, from_state, **values):
        if from_state == "storing":
            raise RuntimeError("commit failed")
        return original(db, rid, token, from_state, **values)

    monkeypatch.setattr(service, "transition", failing)
    rid = client.post(url, json=body, headers=headers).json()["id"]
    state = client.get(f"/api/v1/orders/{order.id}/renditions/{rid}", headers=headers).json()
    assert state["state"] == "failed" and not list(Path(storage.base_path).glob("rendition-*"))


def test_expired_attempt_is_fenced_and_same_version_recovers(client, jpeg_case, monkeypatch):
    db, users, order, photo, storage, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    original = service.generate
    monkeypatch.setattr(service, "generate", lambda *_: None)
    rid = client.post(url, json=body, headers=headers).json()["id"]
    db.expire_all()
    row = db.get(PhotoRendition, rid)
    old = row.lease_token
    row.lease_expires_at = service.now() - timedelta(seconds=1)
    db.commit()
    assert client.post(url, json=body, headers=headers).json()["id"] == rid
    db.expire_all()
    new = db.get(PhotoRendition, rid).lease_token
    assert new != old
    original(rid, old)
    db.expire_all()
    assert db.get(PhotoRendition, rid).state == "queued"
    original(rid, new)
    db.expire_all()
    assert db.get(PhotoRendition, rid).state == "ready"


def test_concurrent_duplicate_has_one_generator_and_one_version(client, jpeg_case, monkeypatch):
    db, users, order, photo, storage, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    entered, release = Event(), Event()
    original = service.edited_jpeg

    def slow(*args, **kwargs):
        entered.set()
        assert release.wait(8)
        return original(*args, **kwargs)

    monkeypatch.setattr(service, "edited_jpeg", slow)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(client.post, url, json=body, headers=headers)
        try:
            assert entered.wait(5)
            duplicate = client.post(url, json={**body, "request_id": str(uuid4())}, headers=headers)
            assert duplicate.status_code == 202 and duplicate.json()["state"] == "generating"
        finally:
            release.set()
        assert future.result(10).json()["id"] == duplicate.json()["id"]
    db.expire_all()
    assert db.query(PhotoRendition).count() == 1


def test_asset_integrity_tampering_is_rejected(client, jpeg_case):
    db, users, order, photo, storage, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    rid = client.post(url, json=body, headers=headers).json()["id"]
    db.expire_all()
    row = db.get(PhotoRendition, rid)
    Path(storage.get_path(row.storage_key)).write_bytes(b"tampered")
    result = client.get(f"/api/v1/orders/{order.id}/renditions/{rid}/content", headers=headers)
    assert result.status_code == 503 and result.json()["code"] == "RENDITION_INTEGRITY_FAILED"


def test_lost_final_commit_acknowledgement_keeps_the_committed_asset(
    client, jpeg_case, monkeypatch
):
    db, users, order, photo, storage, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    original = service.transition

    def uncertain(db, rid, token, from_state, **values):
        result = original(db, rid, token, from_state, **values)
        if from_state == "storing":
            raise OSError("acknowledgement lost after commit")
        return result

    monkeypatch.setattr(service, "transition", uncertain)
    rid = client.post(url, json=body, headers=headers).json()["id"]
    item = f"/api/v1/orders/{order.id}/renditions/{rid}"
    assert client.get(item, headers=headers).json()["state"] == "ready"
    assert client.get(item + "/content", headers=headers).status_code == 200


def test_rendition_waits_for_a_busy_preview_renderer_without_failing(
    client, jpeg_case, monkeypatch
):
    from app.services.image_editor import render_slot

    _, _, order, _, _, headers = jpeg_case
    url, body = setup_draft(client, jpeg_case)
    entered = Event()
    original = service.edited_jpeg

    def observed(*args, **kwargs):
        entered.set()
        return original(*args, **kwargs)

    monkeypatch.setattr(service, "edited_jpeg", observed)
    with ThreadPoolExecutor(max_workers=1) as pool:
        held = render_slot()
        held.__enter__()
        try:
            future = pool.submit(client.post, url, json=body, headers=headers)
            assert entered.wait(5)
            assert not future.done()
        finally:
            held.__exit__(None, None, None)
        rid = future.result(10).json()["id"]
    assert (
        client.get(f"/api/v1/orders/{order.id}/renditions/{rid}", headers=headers).json()["state"]
        == "ready"
    )


def test_recover_historical_snapshot_after_live_draft_has_advanced(client, jpeg_case, monkeypatch):
    db, users, order, photo, storage, headers = jpeg_case
    url, first = setup_draft(client, jpeg_case, 1)
    original = service.generate
    monkeypatch.setattr(service, "generate", lambda *_: None)
    rid = client.post(url, json=first, headers=headers).json()["id"]
    setup_draft(client, jpeg_case, 0.5)
    db.expire_all()
    row = db.get(PhotoRendition, rid)
    row.lease_expires_at = service.now() - timedelta(seconds=1)
    db.commit()
    monkeypatch.setattr(service, "generate", original)
    retry_url = f"/api/v1/orders/{order.id}/renditions/{rid}/retry"
    retry_body = {key: value for key, value in first.items() if key != "request_id"}
    recovered = client.post(retry_url, headers=headers, json=retry_body)
    assert recovered.status_code == 202 and recovered.json()["version_no"] == 1
    ready = client.get(f"/api/v1/orders/{order.id}/renditions/{rid}", headers=headers).json()
    assert ready["state"] == "ready" and ready["parameters"]["exposure_ev"] == 1
    live = client.get(f"/api/v1/photos/{photo.id}/edit-draft", headers=headers).json()
    assert live["revision"] == 2 and live["parameters"]["exposure_ev"] == 0.5
    assert client.post(retry_url, headers=headers, json=retry_body).status_code == 200
    assert client.post(retry_url, json=retry_body).status_code == 401
    client_headers = {"Authorization": "Bearer " + create_access_token(str(users[2].id))}
    assert client.post(retry_url, headers=client_headers, json=retry_body).status_code == 403
    assert (
        client.post(
            retry_url, headers=headers, json={**retry_body, "expected_revision": 2}
        ).status_code
        == 409
    )
