"""Isolated HTTP business flow: no DB status writes, real JPEG/MediaGrant bytes."""

# ruff: noqa: F811
from datetime import datetime, timedelta
from io import BytesIO

from PIL import Image

from app.services import customer_workflow
from tests.test_unified_orders import headers, service_case, submit  # noqa: F401


def test_unified_intent_time_and_pending_reschedule(client, service_case):
    _, owner, user, _, _ = service_case
    first = submit(client, service_case, preferred_time="14:30")
    assert first.status_code == 201, first.text
    sid = first.json()["service_order"]["id"]
    assert first.json()["service_order"]["preferred_time"] == "14:30"
    assert submit(client, service_case, preferred_time="15:30").status_code == 409
    past = client.patch(
        f"/api/v1/customer/service-orders/{sid}/schedule",
        json={"preferred_date": "2000-01-01", "preferred_time": None},
        headers=headers(user),
    )
    assert past.status_code == 422, past.text
    unchanged = client.get(f"/api/v1/customer/service-orders/{sid}", headers=headers(user))
    assert unchanged.json()["preferred_time"] == "14:30"
    today = (customer_workflow.utcnow() + timedelta(hours=8)).date().isoformat()
    result = client.patch(
        f"/api/v1/customer/service-orders/{sid}/schedule",
        json={"preferred_date": today, "preferred_time": "15:30"},
        headers=headers(user),
    )
    assert result.status_code == 200 and result.json()["id"] == sid
    bid = result.json()["booking_id"]
    assert result.json()["preferred_date"] == today
    assert result.json()["preferred_time"] == "15:30"
    assert (
        client.patch(
            f"/api/v1/bookings/{bid}/confirm",
            json={"photographer_id": owner.id},
            headers=headers(owner),
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/customer/service-orders/{sid}/schedule",
            json={"preferred_date": None, "preferred_time": None},
            headers=headers(user),
        ).status_code
        == 409
    )


def test_booking_replay_across_beijing_midnight(client, service_case, monkeypatch):
    boundary = datetime(2026, 11, 25, 15, 55)
    monkeypatch.setattr(customer_workflow, "utcnow", lambda: boundary)
    original = submit(client, service_case, preferred_date="2026-11-25")
    assert original.status_code == 201, original.text
    boundary += timedelta(minutes=10)
    replay = submit(client, service_case, preferred_date="2026-11-25")
    assert replay.status_code == 201, replay.text
    assert replay.json()["service_order"]["id"] == original.json()["service_order"]["id"]
    past = submit(
        client, service_case, key="unified.service.test.past", preferred_date="2026-11-25"
    )
    assert past.status_code == 422, past.text


def test_unified_full_photography_flow_real_apis_and_media(client, service_case):
    _, owner, user, _, _ = service_case
    created = submit(client, service_case).json()
    sid = created["service_order"]["id"]
    bid = created["booking"]["id"]
    assert (
        client.patch(
            f"/api/v1/bookings/{bid}/confirm",
            json={"photographer_id": owner.id},
            headers=headers(owner),
        ).status_code
        == 200
    )

    def service():
        response = client.get(f"/api/v1/customer/service-orders/{sid}", headers=headers(user))
        assert response.status_code == 200, response.text
        assert response.json()["id"] == sid
        return response.json()

    oid = service()["production_order_id"]

    def advance(status):
        result = client.patch(
            f"/api/v1/orders/{oid}/status",
            json={"target_status": status, "action": "isolated_acceptance"},
            headers=headers(owner),
        )
        assert result.status_code == 200, result.text

    advance("WAITING_SHOOT")
    advance("WAITING_UPLOAD")
    output = BytesIO()
    Image.new("RGB", (128, 96), (100, 140, 180)).save(output, format="JPEG")
    jpeg = output.getvalue()
    upload = client.post(
        f"/api/v1/orders/{oid}/photos",
        files={"file": ("isolated.jpg", jpeg, "image/jpeg")},
        headers=headers(owner),
    )
    assert upload.status_code == 201, upload.text
    pid = upload.json()["photo"]["id"]
    advance("WAITING_REVIEW")
    selection = client.post(
        f"/api/v1/orders/{oid}/selection-set",
        json={"photo_ids": [pid], "max_select": 1},
        headers=headers(owner),
    )
    assert selection.status_code == 201, selection.text
    assert "selection" in service()["actions"]

    def preview(kind, media_id):
        grant = client.post(
            "/api/v1/customer/media-grants",
            json={"kind": kind, "media_id": media_id, "variant": "preview", "size": 1024},
            headers=headers(user),
        )
        assert grant.status_code == 201, grant.text
        auth = {"Authorization": "MediaGrant " + grant.json()["token"]}
        image = client.get("/api/v1/customer/media", headers=auth)
        assert image.status_code == 200 and image.content.startswith(b"\xff\xd8")
        return auth

    preview("photo", pid)
    state = client.get(f"/api/v1/customer/orders/{oid}/selection", headers=headers(user)).json()
    draft = client.put(
        f"/api/v1/customer/orders/{oid}/selection",
        json={"expected_revision": state["revision"], "selected_photo_ids": [pid]},
        headers=headers(user),
    )
    assert draft.status_code == 200, draft.text
    final = client.post(
        f"/api/v1/customer/orders/{oid}/selection/submit",
        json={"expected_revision": draft.json()["revision"]},
        headers=headers(user),
    )
    assert final.status_code == 200, final.text
    assert service()["status"] == "WAITING_RETOUCH"
    tasks = client.get(f"/api/v1/orders/{oid}/retouch-tasks", headers=headers(owner)).json()
    for task in tasks:
        version = client.post(
            f"/api/v1/retouch-tasks/{task['id']}/versions",
            files={"file": ("retouch.jpg", jpeg, "image/jpeg")},
            headers=headers(owner),
        )
        assert version.status_code == 201, version.text
    advance("WAITING_CLIENT_CONFIRM")
    assert "retouch" in service()["actions"]
    review = client.get(
        f"/api/v1/customer/orders/{oid}/retouch-review", headers=headers(user)
    ).json()
    refs = [{"task_id": v["task_id"], "version_id": v["version_id"]} for v in review["versions"]]
    old_auth = preview("retouch", refs[0]["version_id"])
    confirmed = client.post(
        f"/api/v1/customer/orders/{oid}/retouch-review",
        json={"expected_versions": refs, "action": "confirm"},
        headers=headers(user),
    )
    assert confirmed.status_code == 200, confirmed.text
    assert service()["status"] == "WAITING_DELIVERY"
    assert client.get("/api/v1/customer/media", headers=old_auth).status_code == 404
    delivered = client.post(
        f"/api/v1/orders/{oid}/delivery",
        files={"file": ("final.jpg", jpeg, "image/jpeg")},
        headers=headers(owner),
    )
    assert delivered.status_code == 201, delivered.text
    assert service()["status"] == "DELIVERED" and "delivery" in service()["actions"]
    grant = client.post(
        "/api/v1/customer/media-grants",
        json={"kind": "delivery", "media_id": delivered.json()["id"], "variant": "download"},
        headers=headers(user),
    )
    assert grant.status_code == 201, grant.text
    data = client.get(
        "/api/v1/customer/media", headers={"Authorization": "MediaGrant " + grant.json()["token"]}
    )
    assert data.status_code == 200 and data.content == jpeg
