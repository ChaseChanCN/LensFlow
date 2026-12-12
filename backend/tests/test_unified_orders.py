"""Isolated domain acceptance: real APIs and DB, no public customers/providers."""

from datetime import datetime
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import text

from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.models.booking import Booking
from app.models.company import Company
from app.models.customer_service import CustomerServiceOrder
from app.models.order import Order
from app.models.retouch import RetouchTask, RetouchVersion
from app.models.user import User
from app.schemas.retouch import RETOUCH_REVIEW_TASK_LIMIT


def headers(user):
    return {"Authorization": "Bearer " + create_access_token(str(user.id))}


@pytest.fixture
def service_case():
    with SessionLocal() as db:
        photographer = User(
            email="service-studio@test.invalid",
            name="Studio owner",
            role="photographer",
            password_hash="unused",
        )
        customer = User(
            email="service-client@test.invalid",
            name="Client",
            role="client",
            password_hash="unused",
        )
        other = User(
            email="service-other@test.invalid",
            name="Other client",
            role="client",
            password_hash="unused",
        )
        db.add_all([photographer, customer, other])
        db.flush()
        company = None
        if hasattr(Booking, "company_id"):
            from app.models.company import CompanyMembership, CompanyReview

            company = Company(
                name="Fixture studio",
                normalized_name="fixture studio",
                status="approved",
                founder_user_id=photographer.id,
                reviewed_at=datetime.now(),
                reviewed_by=photographer.id,
            )
            db.add(company)
            db.flush()
            db.add(
                CompanyReview(
                    company_id=company.id,
                    actor_id=photographer.id,
                    from_status="pending",
                    to_status="approved",
                    created_at=datetime.now(),
                )
            )
            db.add(
                CompanyMembership(
                    company_id=company.id,
                    user_id=photographer.id,
                    role="company_admin",
                    status="active",
                    is_bookable=True,
                    is_photographer=True,
                )
            )
        db.commit()
        yield db, photographer, customer, other, company


def submit(client, case, key="unified.service.test.0001", **fields):
    _, photographer, user, _, company = case
    payload = {
        "shoot_type": "portrait",
        "contact_info": "isolated contact",
        "photographer_id": photographer.id,
        **fields,
    }
    if company:
        payload["company_id"] = company.id
    return client.post(
        "/api/v1/customer/service-orders",
        json=payload,
        headers={**headers(user), "Idempotency-Key": key},
    )


def test_unified_identity_survives_confirmation_and_reopen(client, service_case):
    db, photographer, user, _, _ = service_case
    response = submit(client, service_case)
    assert response.status_code == 201, response.text
    created = response.json()
    sid = created["service_order"]["id"]
    bid = created["booking"]["id"]
    assert created["service_order"]["status"] == "BOOKING_PENDING"
    assert created["service_order"]["production_order_id"] is None
    assert db.query(Order).count() == 0
    retry = submit(client, service_case)
    assert retry.status_code == 201 and retry.json()["service_order"]["id"] == sid
    assert db.query(Booking).count() == db.query(CustomerServiceOrder).count() == 1
    confirmed = client.patch(
        f"/api/v1/bookings/{bid}/confirm",
        json={"photographer_id": photographer.id},
        headers=headers(photographer),
    )
    assert confirmed.status_code == 200, confirmed.text
    assert (
        client.patch(
            f"/api/v1/bookings/{bid}/confirm",
            json={"photographer_id": photographer.id},
            headers=headers(photographer),
        ).status_code
        == 409
    )
    detail = client.get(f"/api/v1/customer/service-orders/{sid}", headers=headers(user)).json()
    assert detail["id"] == sid and detail["status"] == "CONFIRMED"
    assert detail["photographer_name"] == photographer.name
    assert detail["production_order_id"] == db.query(Order).one().id
    assert (
        client.get(
            f"/api/v1/customer/service-orders/by-booking/{bid}", headers=headers(user)
        ).json()["id"]
        == sid
    )
    with SessionLocal() as fresh:
        assert fresh.query(CustomerServiceOrder).filter_by(booking_id=bid).one().id == sid
    assert (
        client.get("/api/v1/customer/service-orders", headers=headers(user)).json()["items"][0][
            "id"
        ]
        == sid
    )


@pytest.mark.parametrize(
    "scope", ["legacy_match", "company_match", "other_customer", "other_company"]
)
def test_legacy_order_reads_respect_booking_scope(client, service_case, scope):
    db, photographer, user, other, company = service_case
    booking_company = company.id
    order_company = company.id
    if scope == "legacy_match":
        booking_company = order_company = None
    elif scope == "other_company":
        second = Company(
            name="Other Studio", normalized_name="other studio", founder_user_id=photographer.id
        )
        db.add(second)
        db.flush()
        booking_company = second.id
    booking = Booking(
        client_id=other.id if scope == "other_customer" else user.id,
        company_id=booking_company,
        photographer_id=photographer.id,
        shoot_type="portrait",
        contact_info="synthetic contact",
        location="synthetic appointment",
        status="confirmed",
    )
    db.add(booking)
    db.flush()
    order = Order(
        booking_id=booking.id, client_id=user.id, photographer_id=photographer.id,
        company_id=order_company, status="CONFIRMED",
    )
    db.add(order)
    db.commit()

    endpoint = "/api/v1/customer/orders"
    listing = client.get(endpoint, headers=headers(user))
    detail = client.get(f"{endpoint}/{order.id}", headers=headers(user))
    assert listing.status_code == detail.status_code == 200
    assert listing.json()["items"] == [detail.json()]
    assert detail.json()["id"] == order.id
    projection = detail.json()["booking"]
    if scope in {"legacy_match", "company_match"}:
        assert projection["id"] == booking.id
        assert projection["location"] == booking.location
    else:
        assert projection is None


@pytest.mark.parametrize(
    "scope", ["matching_production", "different_customer", "different_company"]
)
def test_confirm_only_counts_production_owned_by_booking(client, service_case, scope):
    db, photographer, user, other, company = service_case
    created = submit(client, service_case).json()
    booking_id = created["booking"]["id"]
    service_id = created["service_order"]["id"]
    historical = Order(
        booking_id=booking_id,
        client_id=other.id if scope == "different_customer" else user.id,
        photographer_id=photographer.id,
        company_id=None if scope == "different_company" else company.id,
        status="CONFIRMED",
    )
    db.add(historical)
    db.commit()

    response = client.patch(
        f"/api/v1/bookings/{booking_id}/confirm",
        json={"photographer_id": photographer.id},
        headers=headers(photographer),
    )
    db.expire_all()
    booking = db.get(Booking, booking_id)
    detail = client.get(f"/api/v1/customer/service-orders/{service_id}", headers=headers(user))
    assert detail.status_code == 200
    assert detail.json()["id"] == service_id
    if scope == "matching_production":
        assert response.status_code == 409
        assert booking.status == "pending"
        assert detail.json()["production_order_id"] == historical.id
        assert db.query(Order).count() == 1
    else:
        assert response.status_code == 200
        assert booking.status == "confirmed"
        assert detail.json()["production_order_id"] not in (None, historical.id)
        assert db.query(Order).count() == 2


def test_unified_cancel_retains_same_order_and_is_idempotent(client, service_case):
    _, _, user, _, _ = service_case
    sid = submit(client, service_case).json()["service_order"]["id"]
    url = f"/api/v1/customer/service-orders/{sid}/cancel"
    for _ in range(2):
        result = client.post(url, headers=headers(user))
        assert result.status_code == 200 and result.json()["status"] == "CANCELLED"
        assert result.json()["id"] == sid


def test_unified_owner_isolation_and_cursor_binding(client, service_case):
    _, _, user, other, _ = service_case
    sid = submit(client, service_case).json()["service_order"]["id"]
    url = f"/api/v1/customer/service-orders/{sid}"
    assert client.get(url, headers=headers(other)).status_code == 404
    assert client.post(url + "/cancel", headers=headers(other)).status_code == 404
    assert (
        client.get("/api/v1/customer/service-orders", headers=headers(other)).json()["items"] == []
    )
    assert client.get(url).status_code == 401


def test_unified_server_keyset_more_than_first_twenty(client, service_case):
    _, _, user, other, _ = service_case
    created = [
        submit(client, service_case, key=f"page.request.{i:04}").json()["service_order"]["id"]
        for i in range(24)
    ]
    first = client.get("/api/v1/customer/service-orders?limit=20", headers=headers(user)).json()
    assert len(first["items"]) == 20 and first["items"][0]["id"] == created[-1]
    cursor = first["next_cursor"]
    second = client.get(
        "/api/v1/customer/service-orders", params={"cursor": cursor}, headers=headers(user)
    ).json()
    assert len(second["items"]) == 4 and second["next_cursor"] is None
    assert {x["id"] for x in first["items"] + second["items"]} == set(created)
    assert (
        client.get(
            "/api/v1/customer/service-orders", params={"cursor": cursor}, headers=headers(other)
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/customer/service-orders",
            params={"cursor": cursor[:-4] + "AAAA"},
            headers=headers(user),
        ).status_code
        == 422
    )


def test_unified_keyset_preserves_exact_chronology_and_ties(client, service_case):
    db, _, user, _, _ = service_case
    created = [
        submit(client, service_case, key=f"precision.request.{i:04}").json()
        for i in range(5)
    ]
    booking_ids = [row["booking"]["id"] for row in created]
    service_ids = [row["service_order"]["id"] for row in created]
    for bid, microsecond in zip(booking_ids, (101, 100, 100, 0, 0), strict=True):
        db.get(Booking, bid).updated_at = datetime(2026, 11, 20, 10, 0, 0, microsecond)
    db.flush()
    if db.get_bind().dialect.name == "sqlite":
        # SQLite's default timestamp omits fractional zeros.
        db.execute(
            text("UPDATE bookings SET updated_at=:stamp WHERE id=:bid"),
            {"stamp": "2026-11-20 10:00:00", "bid": booking_ids[4]},
        )
    db.commit()

    expected = [service_ids[i] for i in (0, 2, 1, 4, 3)]
    params = {"limit": 1}
    for position, service_id in enumerate(expected):
        page = client.get("/api/v1/customer/service-orders", params=params, headers=headers(user))
        assert page.status_code == 200
        data = page.json()
        assert [item["id"] for item in data["items"]] == [service_id]
        if position < len(expected) - 1:
            assert data["next_cursor"]
            params["cursor"] = data["next_cursor"]
        else:
            assert data["next_cursor"] is None


def test_unified_retouch_action_respects_review_capacity(client, service_case):
    db, photographer, user, _, company = service_case
    created = submit(client, service_case).json()
    order = Order(
        booking_id=created["booking"]["id"], client_id=user.id, photographer_id=photographer.id,
        company_id=company.id, status="WAITING_CLIENT_CONFIRM",
    )
    db.add(order)
    db.flush()
    tasks = [
        RetouchTask(order_id=order.id, photo_id=i, status="preview_uploaded")
        for i in range(1, RETOUCH_REVIEW_TASK_LIMIT + 2)
    ]
    db.add_all(tasks[:-1])
    db.flush()
    db.add_all([
        RetouchVersion(retouch_task_id=task.id, storage_key=f"fixture/{task.id}")
        for task in tasks[:-1]
    ])
    db.commit()

    sid = created["service_order"]["id"]
    detail = f"/api/v1/customer/service-orders/{sid}"
    review = f"/api/v1/customer/orders/{order.id}/retouch-review"
    assert "retouch" in client.get(detail, headers=headers(user)).json()["actions"]
    assert client.get(review, headers=headers(user)).json()["editable"] is True

    overflow = tasks[-1]
    db.add(overflow)
    db.flush()
    db.add(RetouchVersion(retouch_task_id=overflow.id, storage_key="fixture/overflow"))
    db.commit()
    assert "retouch" not in client.get(detail, headers=headers(user)).json()["actions"]
    assert client.get(review, headers=headers(user)).status_code == 409


def test_unified_studio_rejection_uses_legacy_cancel_contract(client, service_case):
    db, owner, user, _, company = service_case
    if company is None:
        pytest.skip("Company schema tested in cloud-source PostgreSQL workspace")
    created = submit(client, service_case).json()
    sid = created["service_order"]["id"]
    result = client.post(
        f"/api/v1/company/service-orders/{sid}/reject",
        json={"reason": "档期不合适"},
        headers=headers(owner),
    )
    assert result.status_code == 200, result.text
    replay = client.post(
        f"/api/v1/company/service-orders/{sid}/reject",
        json={"reason": "不得覆盖首次拒绝原因"},
        headers=headers(owner),
    )
    assert replay.status_code == 200 and replay.json() == result.json()
    detail = client.get(f"/api/v1/customer/service-orders/{sid}", headers=headers(user)).json()
    assert detail["status"] == "REJECTED" and detail["resolution_reason"] == "档期不合适"
    db.expire_all()
    assert db.get(Booking, created["booking"]["id"]).status == "cancelled"
    assert db.query(Order).count() == 0


def test_unified_public_studio_logo_and_real_membership_flags(client, service_case):
    _, owner, user, _, company = service_case
    if company is None:
        pytest.skip("Company schema tested in cloud-source PostgreSQL workspace")
    url = "/api/v1/studio-profiles"
    initial = client.get(url, params={"ids": str(company.id)}).json()["items"][0]
    assert initial["logo_path"] is None and initial["reviewed"] is True
    assert initial["supports_photographer_choice"] is True
    assert not any(k in initial for k in ["rating", "positive_rate", "rank"])
    image = BytesIO()
    Image.new("RGB", (40, 30), (50, 100, 150)).save(image, format="PNG")
    denied = client.post(
        "/api/v1/company/public-logo",
        files={"file": ("logo.png", image.getvalue(), "image/png")},
        headers=headers(user),
    )
    assert denied.status_code == 403
    saved = client.post(
        "/api/v1/company/public-logo",
        files={"file": ("logo.png", image.getvalue(), "image/png")},
        headers=headers(owner),
    )
    assert saved.status_code == 200, saved.text
    path = saved.json()["logo_path"]
    fetched = client.get(path)
    assert fetched.status_code == 200 and fetched.content.startswith(b"\x89PNG")
    assert "storage_key" not in saved.text
    assert client.get(url, params={"ids": str(company.id)}).json()["items"][0]["logo_path"] == path
