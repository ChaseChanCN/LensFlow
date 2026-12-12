"""Sprint 1: isolated, real domain/media tests; never connect to public orders."""

import asyncio
import time
from datetime import UTC, datetime
from threading import Event

import pytest
from httpx import ASGITransport, AsyncClient
from jose import jwt
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token
from app.models.company import Company, CompanyMembership
from app.models.delivery import Delivery
from app.models.order import Order, OrderTimeline
from app.models.retouch import RetouchFeedback, RetouchTask, RetouchVersion
from app.models.sms_auth import PhoneIdentity
from app.models.todo import TodoItem
from app.services import customer_media
from app.services.customer_principal import CUSTOMER_AUDIENCE, CUSTOMER_SCOPE
from tests.media_fixtures import SAMPLE


def headers(user, *, scoped=False):
    claims = {"role": user.role}
    if scoped:
        claims.update(scope=CUSTOMER_SCOPE, aud=CUSTOMER_AUDIENCE)
    return {"Authorization": "Bearer " + create_access_token(str(user.id), extra=claims)}


@pytest.fixture
def review_case(jpeg_case):
    db, users, order, photo, storage, _ = jpeg_case
    order.status = "WAITING_CLIENT_CONFIRM"
    tasks = [
        RetouchTask(order_id=order.id, photo_id=photo.id, status="preview_uploaded")
        for _ in range(2)
    ]
    db.add_all(tasks)
    db.flush()
    versions = [
        RetouchVersion(retouch_task_id=t.id, storage_key=photo.storage_key, version_no=1)
        for t in tasks
    ]
    db.add_all(versions)
    db.commit()
    customer_media._rate.clear()
    return db, users, order, tasks, versions


def decision(tasks, versions, action="confirm", **extra):
    return {
        "action": action,
        "expected_versions": [
            {"task_id": t.id, "version_id": v.id} for t, v in zip(tasks, versions)
        ],
        **extra,
    }


@pytest.fixture
def scoped_headers(review_case):
    db, users, *_ = review_case
    db.add(PhoneIdentity(
        phone="+8613800000042",
        user_id=users[2].id,
        verification_method="trusted_migration",
        verified_at=datetime.now(UTC).replace(tzinfo=None),
    ))
    db.commit()
    return headers(users[2], scoped=True)


def assert_unchanged(db, order, tasks, stage="WAITING_CLIENT_CONFIRM"):
    db.expire_all()
    assert order.status == stage
    assert [task.status for task in tasks] == ["preview_uploaded"] * len(tasks)
    assert db.query(OrderTimeline).count() == 0
    assert db.query(RetouchFeedback).count() == 0
    assert db.query(Delivery).count() == 0
    assert db.query(TodoItem).count() == 0


def test_snapshot_owner_only_and_no_storage_keys(client, review_case):
    _, users, order, tasks, versions = review_case
    url = f"/api/v1/customer/orders/{order.id}/retouch-review"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=headers(users[0])).status_code == 403
    assert client.get(url, headers=headers(users[3])).status_code == 403
    result = client.get(url, headers=headers(users[2]))
    assert result.status_code == 200
    assert result.json()["editable"] is True
    assert [v["version_id"] for v in result.json()["versions"]] == [v.id for v in versions]
    assert "storage_key" not in result.text
    assert "no-store" in result.headers["cache-control"]


@pytest.mark.parametrize("scoped", [False, True])
def test_confirm_transitions_real_state_exactly_once(client, review_case, scoped_headers, scoped):
    db, users, order, tasks, versions = review_case
    url = f"/api/v1/customer/orders/{order.id}/retouch-review"
    payload = decision(tasks, versions)
    auth = scoped_headers if scoped else headers(users[2])
    response = client.post(url, json=payload, headers=auth)
    assert response.status_code == 200
    assert response.json()["status"] == "WAITING_DELIVERY"
    assert response.json()["editable"] is False
    assert client.post(url, json=payload, headers=auth).status_code == 409
    db.expire_all()
    assert order.status == "WAITING_DELIVERY"
    assert all(t.status == "confirmed" for t in tasks)
    assert (
        db.query(OrderTimeline).filter_by(order_id=order.id, action="confirm_retouch").count() == 1
    )
    failed_upload = client.post(
        f"/api/v1/retouch-tasks/{tasks[0].id}/versions",
        headers=headers(users[0]),
        files={"file": ("late.jpg", SAMPLE.read_bytes(), "image/jpeg")},
    )
    assert failed_upload.status_code == 409
    assert db.query(RetouchVersion).count() == len(versions)


@pytest.mark.asyncio
async def test_version_upload_keeps_asgi_loop_responsive(review_case, monkeypatch):
    from app.api.v1 import retouch
    from app.main import app

    _, users, _, tasks, _ = review_case
    url = f"/api/v1/retouch-tasks/{tasks[0].id}/versions"
    storage = retouch.get_storage()
    save = storage.save
    started, release = Event(), Event()

    def save_after_release(*args):
        started.set()
        assert release.wait(timeout=10), "ASGI loop did not release the upload"
        return save(*args)

    monkeypatch.setattr(storage, "save", save_after_release)
    monkeypatch.setattr(retouch, "get_storage", lambda: storage)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as api:
        upload = asyncio.create_task(
            api.post(
                url,
                headers=headers(users[0]),
                files={"file": ("new.jpg", SAMPLE.read_bytes(), "image/jpeg")},
            )
        )
        try:
            assert await asyncio.to_thread(started.wait, 5), "Upload never reached storage"
            assert not upload.done()
            result = await asyncio.wait_for(api.get("/health"), timeout=3)
            assert result.status_code == 200
        finally:
            release.set()
            response = await upload
    assert response.status_code == 201
    assert response.json()["version_no"] == 2


def test_legacy_unversioned_confirmation_is_denied_without_mutation(client, review_case):
    db, users, order, tasks, _ = review_case
    response = client.post(
        f"/api/v1/orders/{order.id}/confirm-retouch", headers=headers(users[2])
    )
    assert response.status_code == 409
    assert response.json()["code"] == "RETOUCH_REVIEW_REQUIRED"
    assert_unchanged(db, order, tasks)


@pytest.mark.parametrize("change", ["current", "stale", "partial", "unpublished"])
def test_legacy_confirmation_uses_same_version_boundary(client, review_case, change):
    db, users, order, tasks, versions = review_case
    payload = {"expected_versions": decision(tasks, versions)["expected_versions"]}
    if change == "stale":
        db.add(RetouchVersion(retouch_task_id=tasks[0].id,
                             storage_key=versions[0].storage_key, version_no=2))
    elif change == "partial":
        payload["expected_versions"].pop()
    elif change == "unpublished":
        order.status = "RETOUCHING"
    db.commit()
    response = client.post(f"/api/v1/orders/{order.id}/confirm-retouch",
                           json=payload, headers=headers(users[2]))
    assert response.status_code == (200 if change == "current" else 409)
    db.expire_all()
    assert (order.status == "WAITING_DELIVERY") == (change == "current")
    assert db.query(OrderTimeline).count() == int(change == "current")
    if change == "current":
        assert response.json()["id"] == tasks[0].id
        assert response.json()["status"] == "confirmed"
        assert client.post(f"/api/v1/orders/{order.id}/confirm-retouch",
                           json=payload, headers=headers(users[2])).status_code == 409


def test_feedback_binds_published_version_and_returns_to_retouching(client, review_case):
    db, users, order, tasks, versions = review_case
    payload = decision(tasks, versions, "feedback", task_id=tasks[0].id, content=" 请保留肤色 ")
    response = client.post(
        f"/api/v1/customer/orders/{order.id}/retouch-review",
        json=payload,
        headers=headers(users[2]),
    )
    assert response.status_code == 200
    assert response.json()["status"] == "RETOUCHING"
    db.expire_all()
    feedback = db.query(RetouchFeedback).one()
    assert (feedback.author_id, feedback.version_id, feedback.content) == (
        users[2].id,
        versions[0].id,
        "请保留肤色",
    )
    assert tasks[0].status == "rejected"


@pytest.mark.parametrize(
    "change", [
        "new_version", "missing_task", "added_task", "unfinished_task", "no_version",
        "wrong_state", "cancelled", "delivered", "foreign_version", "other_order",
    ],
)
def test_stale_or_incomplete_set_never_confirms(client, review_case, change):
    db, users, order, tasks, versions = review_case
    payload = decision(tasks, versions)
    if change == "new_version":
        # Imported histories may have gaps in their version numbers.
        versions[0].version_no = 4
        db.commit()
        previous = client.get(
            f"/api/v1/customer/orders/{order.id}/retouch-review", headers=headers(users[2])
        )
        assert previous.json()["versions"][0]["version_id"] == versions[0].id
        publication = client.post(
            f"/api/v1/retouch-tasks/{tasks[0].id}/versions",
            headers=headers(users[0]),
            files={"file": ("updated.jpg", SAMPLE.read_bytes(), "image/jpeg")},
        )
        assert publication.status_code == 201
        assert publication.json()["id"] != versions[0].id
        assert publication.json()["version_no"] == 5
    elif change == "missing_task":
        payload["expected_versions"].pop()
    elif change == "added_task":
        db.add(RetouchTask(order_id=order.id, photo_id=tasks[0].photo_id, status="pending"))
    elif change == "unfinished_task":
        tasks[1].status = "in_progress"
    elif change == "no_version":
        db.delete(versions[1])
    elif change == "wrong_state":
        order.status = "RETOUCHING"
    elif change in {"cancelled", "delivered"}:
        order.status = change.upper()
    elif change == "other_order":
        foreign = Order(
            booking_id=2, photographer_id=users[1].id, client_id=users[3].id, status=order.status
        )
        db.add(foreign)
        db.flush()
        task = RetouchTask(order_id=foreign.id, photo_id=tasks[0].photo_id)
        db.add(task)
        db.flush()
        version = RetouchVersion(retouch_task_id=task.id, storage_key="foreign.jpg", version_no=1)
        db.add(version)
        db.flush()
        payload["expected_versions"][0]["version_id"] = version.id
    else:
        payload["expected_versions"][0]["version_id"] = versions[1].id
    db.commit()
    previous = order.status
    statuses = [task.status for task in tasks]
    result = client.post(
        f"/api/v1/customer/orders/{order.id}/retouch-review",
        json=payload,
        headers=headers(users[2]),
    )
    assert result.status_code == 409
    db.expire_all()
    assert order.status == previous
    assert [task.status for task in tasks] == statuses
    assert db.query(OrderTimeline).count() == 0


@pytest.mark.parametrize(
    "mutation",
    ["duplicate", "bool", "zero", "negative", "string", "float", "overflow",
     "extra", "nested_extra", "empty_set", "missing_set", "missing_id", "empty_feedback",
     "null_feedback_field", "no_body"],
)
def test_strict_write_contract(client, review_case, mutation):
    db, users, order, tasks, versions = review_case
    payload = decision(tasks, versions)
    first = payload["expected_versions"][0]
    invalid_ids = {
        "bool": True, "zero": 0, "negative": -1, "string": "12", "float": 2.5,
        "overflow": 2**31,
    }
    if mutation == "duplicate":
        payload["expected_versions"].append(first)
    elif mutation in invalid_ids:
        first["version_id"] = invalid_ids[mutation]
    elif mutation == "extra":
        payload["status"] = "WAITING_DELIVERY"
    elif mutation == "nested_extra":
        first["status"] = "confirmed"
    elif mutation == "empty_set":
        payload["expected_versions"] = []
    elif mutation == "missing_set":
        payload.pop("expected_versions")
    elif mutation == "missing_id":
        first.pop("task_id")
    elif mutation == "empty_feedback":
        payload.update(action="feedback", task_id=tasks[0].id, content="   ")
    elif mutation == "null_feedback_field":
        payload["task_id"] = None
    else:
        payload = None
    assert (
        client.post(
            f"/api/v1/customer/orders/{order.id}/retouch-review",
            json=payload,
            headers=headers(users[2]),
        ).status_code
        == 422
    )
    assert_unchanged(db, order, tasks)


def test_foreign_customer_cannot_write(client, review_case):
    _, users, order, tasks, versions = review_case
    assert (
        client.post(
            f"/api/v1/customer/orders/{order.id}/retouch-review",
            json=decision(tasks, versions),
            headers=headers(users[3]),
        ).status_code
        == 403
    )


@pytest.mark.parametrize("target", ["WAITING_DELIVERY", "RETOUCHING"])
@pytest.mark.parametrize("scoped", [False, True])
def test_order_status_requires_version_bound_review(
    client, review_case, scoped_headers, scoped, target
):
    db, users, order, tasks, _ = review_case
    response = client.patch(
        f"/api/v1/orders/{order.id}/status",
        json={"target_status": target, "action": "status_change"},
        headers=scoped_headers if scoped else headers(users[2]),
    )
    assert response.status_code == (403 if scoped else 409)
    if not scoped:
        assert response.json()["code"] == "RETOUCH_REVIEW_REQUIRED"
    assert_unchanged(db, order, tasks)
    delivery = client.post(
        f"/api/v1/orders/{order.id}/delivery",
        headers=headers(users[0]),
        files={"file": ("delivery.jpg", SAMPLE.read_bytes(), "image/jpeg")},
    )
    assert delivery.status_code == 409
    assert_unchanged(db, order, tasks)


@pytest.mark.parametrize("action", ["confirm_retouch", "request_changes", "all_confirmed"])
def test_order_status_reserves_review_timeline_actions(client, review_case, action):
    db, users, order, tasks, _ = review_case
    order.status = "RETOUCHING"
    db.commit()
    response = client.patch(
        f"/api/v1/orders/{order.id}/status",
        json={"target_status": "WAITING_CLIENT_CONFIRM", "action": action},
        headers=headers(users[0]),
    )
    assert response.status_code == 409
    assert_unchanged(db, order, tasks, stage="RETOUCHING")


@pytest.mark.parametrize("stage,status", [("WAITING_CLIENT_CONFIRM", "confirmed"),
                                          ("WAITING_DELIVERY", "rejected")])
def test_legacy_task_status_cannot_make_customer_decision(client, review_case, stage, status):
    db, users, order, tasks, _ = review_case
    order.status = stage
    db.commit()
    response = client.patch(
        f"/api/v1/retouch-tasks/{tasks[0].id}/status",
        json={"status": status},
        headers=headers(users[2]),
    )
    assert response.status_code == 409
    assert response.json()["code"] == "RETOUCH_REVIEW_REQUIRED"
    assert_unchanged(db, order, tasks, stage=stage)


def test_studio_can_start_work_but_cannot_publish_or_decide_using_task_status(client, review_case):
    db, users, order, tasks, _ = review_case
    order.status = "RETOUCHING"
    tasks[0].status = "rejected"
    tasks[1].status = "pending"
    db.commit()
    url = f"/api/v1/retouch-tasks/{tasks[0].id}/status"
    for status in ("preview_uploaded", "confirmed", "rejected"):
        response = client.patch(url, json={"status": status}, headers=headers(users[0]))
        assert response.status_code == 409
    response = client.patch(url, json={"status": "in_progress"}, headers=headers(users[0]))
    assert response.status_code == 200
    assert response.json()["status"] == "in_progress"
    order.status = "WAITING_DELIVERY"
    db.commit()
    response = client.patch(url, json={"status": "pending"}, headers=headers(users[0]))
    assert response.status_code == 409
    db.expire_all()
    assert tasks[0].status == "in_progress"
    assert db.query(OrderTimeline).count() == 0


@pytest.mark.parametrize(
    "change", ["unversioned", "empty", "stale", "wrong_task", "closed", "valid"]
)
def test_legacy_feedback_requires_current_review_and_keeps_response(client, review_case, change):
    db, users, order, tasks, versions = review_case
    payload = {"content": " 保留肤色 "}
    if change != "unversioned":
        payload["expected_versions"] = decision(tasks, versions)["expected_versions"]
    if change == "empty":
        payload["expected_versions"] = []
    elif change == "stale":
        db.add(RetouchVersion(
            retouch_task_id=tasks[0].id, storage_key=versions[0].storage_key, version_no=2
        ))
    elif change == "wrong_task":
        payload["expected_versions"][0]["version_id"] = versions[1].id
    elif change == "closed":
        order.status = "WAITING_DELIVERY"
    db.commit()
    stage = order.status
    url = f"/api/v1/retouch-tasks/{tasks[0].id}/feedback"
    response = client.post(url, json=payload, headers=headers(users[2]))
    if change == "valid":
        assert response.status_code == 201
        assert response.json()["version_id"] == versions[0].id
        assert response.json()["content"] == "保留肤色"
        assert client.post(url, json=payload, headers=headers(users[2])).status_code == 409
        db.expire_all()
        assert tasks[0].status == "rejected"
        assert tasks[1].status == "preview_uploaded"
        assert order.status == "RETOUCHING"
        assert db.query(RetouchFeedback).count() == 1
        assert db.query(OrderTimeline).one().action == "request_changes"
    else:
        assert response.status_code == (422 if change == "empty" else 409)
        if change == "unversioned":
            assert response.json()["code"] == "RETOUCH_REVIEW_REQUIRED"
        assert_unchanged(db, order, tasks, stage=stage)


@pytest.mark.parametrize("scoped", [False, True])
def test_revoked_review_session_cannot_read_or_decide(client, review_case, scoped_headers, scoped):
    db, users, order, tasks, versions = review_case
    auth = scoped_headers if scoped else headers(users[2])
    url = f"/api/v1/customer/orders/{order.id}/retouch-review"
    assert client.get(url, headers=auth).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=auth).status_code == 200
    assert client.get(url, headers=auth).status_code == 401
    assert client.post(url, json=decision(tasks, versions), headers=auth).status_code == 401
    assert_unchanged(db, order, tasks)


def test_studio_and_platform_roles_cannot_decide_or_grant_across_tenants(client, review_case):
    db, users, order, tasks, versions = review_case
    studios = [
        Company(name=name, normalized_name=name, founder_user_id=user.id, status="approved")
        for name, user in zip(("studio-a", "studio-b"), users[:2])
    ]
    db.add_all(studios)
    db.flush()
    db.add_all([
        CompanyMembership(
            company_id=studio.id, user_id=user.id, role="company_admin",
            status="active", is_photographer=True,
        )
        for studio, user in zip(studios, users[:2])
    ])
    order.company_id = studios[0].id
    db.commit()
    url = f"/api/v1/customer/orders/{order.id}/retouch-review"
    generic = f"/api/v1/orders/{order.id}/status"
    for actor, status in ((users[0], 409), (users[1], 403), (users[4], 403)):
        auth = headers(actor)
        assert client.post(url, headers=auth, json=decision(tasks, versions)).status_code == 403
        assert client.patch(
            generic, headers=auth, json={"target_status": "WAITING_DELIVERY"}
        ).status_code == status
        assert grant(client, actor, versions[0]).status_code == 403
    assert grant(client, users[3], versions[0]).status_code == 403
    assert grant(client, users[2], versions[0]).status_code == 201
    assert_unchanged(db, order, tasks)


@pytest.mark.parametrize("action", ["confirm", "feedback"])
def test_failed_review_commit_rolls_back_all_rows(client, review_case, monkeypatch, action):
    db, users, order, tasks, versions = review_case
    extra = {"task_id": tasks[0].id, "content": "Isolated feedback"} if action == "feedback" else {}
    payload = decision(tasks, versions, action, **extra)
    url = f"/api/v1/customer/orders/{order.id}/retouch-review"

    def fail_after_flush(session):
        assert session.query(OrderTimeline).count() == 1
        assert session.query(RetouchFeedback).count() == int(action == "feedback")
        raise OperationalError("isolated commit failure", {}, Exception())

    with monkeypatch.context() as hooks:
        hooks.setattr(Session, "commit", fail_after_flush)
        assert client.post(url, json=payload, headers=headers(users[2])).status_code == 503
    assert_unchanged(db, order, tasks)


@pytest.mark.parametrize("confirmed_count", [1, 2])
def test_legacy_task_confirmations_still_allow_final_version_bound_review(
    client, review_case, confirmed_count
):
    db, users, order, tasks, versions = review_case
    for task in tasks[:confirmed_count]:
        task.status = "confirmed"
    db.commit()
    url = f"/api/v1/customer/orders/{order.id}/retouch-review"
    review = client.get(url, headers=headers(users[2]))
    assert review.json()["editable"] is True
    assert all(v["preview_available"] for v in review.json()["versions"])
    response = grant(client, users[2], versions[0])
    assert response.status_code == 201
    result = client.post(url, json=decision(tasks, versions), headers=headers(users[2]))
    assert result.status_code == 200
    assert result.json()["status"] == "WAITING_DELIVERY"


def grant(client, customer, version):
    return client.post(
        "/api/v1/customer/media-grants",
        json={"kind": "retouch", "media_id": version.id, "variant": "preview", "size": 1024},
        headers=headers(customer),
    )


def test_private_retouch_grant_jpeg_current_version_only_and_revoked_on_confirm(
    client, review_case
):
    db, users, order, tasks, versions = review_case
    response = grant(client, users[2], versions[0])
    assert response.status_code == 201
    auth = {"Authorization": "MediaGrant " + response.json()["token"]}
    image = client.get("/api/v1/customer/media", headers=auth)
    assert image.status_code == 200
    assert image.content.startswith(b"\xff\xd8\xff")
    assert "no-store" in image.headers["cache-control"]
    assert client.get("/api/v1/customer/media?x=1", headers=auth).status_code == 422
    client.post(
        f"/api/v1/customer/orders/{order.id}/retouch-review",
        json=decision(tasks, versions),
        headers=headers(users[2]),
    )
    assert client.get("/api/v1/customer/media", headers=auth).status_code == 404


def test_new_version_invalidates_existing_grant(client, review_case):
    db, users, _, tasks, versions = review_case
    auth = {"Authorization": "MediaGrant " + grant(client, users[2], versions[0]).json()["token"]}
    db.add(
        RetouchVersion(
            retouch_task_id=tasks[0].id, storage_key=versions[0].storage_key, version_no=2
        )
    )
    db.commit()
    assert client.get("/api/v1/customer/media", headers=auth).status_code == 404
    assert grant(client, users[2], versions[0]).status_code == 404


def test_feedback_invalidates_grants_even_when_review_reopens(client, review_case):
    _, users, order, tasks, versions = review_case
    response = grant(client, users[2], versions[1])
    assert response.status_code == 201
    media = "/api/v1/customer/media"
    auth = {"Authorization": "MediaGrant " + response.json()["token"]}
    assert client.get(media, headers=auth).status_code == 200
    response = client.post(
        f"/api/v1/customer/orders/{order.id}/retouch-review",
        json=decision(tasks, versions, "feedback", task_id=tasks[0].id, content="Revise"),
        headers=headers(users[2]),
    )
    assert response.status_code == 200
    assert client.get(media, headers=auth).status_code == 404
    studio = headers(users[0])
    new_version = client.post(
        f"/api/v1/retouch-tasks/{tasks[0].id}/versions",
        headers=studio,
        files={"file": ("revised.jpg", SAMPLE.read_bytes(), "image/jpeg")},
    )
    assert new_version.status_code == 201
    assert client.patch(
        f"/api/v1/orders/{order.id}/status",
        json={"target_status": "WAITING_CLIENT_CONFIRM", "action": "upload_preview"},
        headers=studio,
    ).status_code == 200
    assert client.get(media, headers=auth).status_code == 404
    assert grant(client, users[2], versions[0]).status_code == 404
    current = grant(client, users[2], versions[1])
    assert current.status_code == 201
    assert client.get(
        media, headers={"Authorization": "MediaGrant " + current.json()["token"]}
    ).status_code == 200


def test_expired_and_unauthorized_grants_fail_closed(client, review_case):
    _, users, _, _, versions = review_case
    response = grant(client, users[2], versions[0])
    claims = jwt.decode(
        response.json()["token"],
        settings.jwt_secret_key,
        algorithms=["HS256"],
        audience="customer-media",
    )
    claims.update(iat=int(time.time()) - 300, exp=int(time.time()) - 180)
    expired = jwt.encode(claims, settings.jwt_secret_key, algorithm="HS256")
    assert (
        client.get(
            "/api/v1/customer/media", headers={"Authorization": "MediaGrant " + expired}
        ).status_code
        == 401
    )
    assert client.get("/api/v1/customer/media", headers=headers(users[2])).status_code == 401
    assert (
        client.post(
            "/api/v1/customer/media-grants",
            json={
                "kind": "retouch",
                "media_id": versions[0].id,
                "variant": "preview",
                "size": 1024,
            },
            headers=headers(users[3]),
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/customer/media-grants",
            json={"kind": "retouch", "media_id": versions[0].id, "variant": "download", "size": 0},
            headers=headers(users[2]),
        ).status_code
        == 422
    )
