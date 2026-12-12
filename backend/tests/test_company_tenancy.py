"""Real SQLite/HTTP/pixels; captured SMS transport only, never a paid provider."""

import secrets
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.models.booking import Booking
from app.models.company import Company, CompanyMembership, CompanyReview
from app.models.order import Order
from app.models.photo import Photo
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.services import sms_provider


def headers(user):
    # Match the real login issuer. A role-less legacy JWT must never inherit
    # platform privileges merely because its User was later promoted.
    return {"Authorization": "Bearer " + create_access_token(str(user.id), {"role": user.role})}


@pytest.fixture
def tenants(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "sms_enabled", True)
    monkeypatch.setattr(settings, "sms_provider", "mock")
    monkeypatch.setattr(settings, "sms_code_pepper", "isolated-company-tests-" + "x" * 48)
    with SessionLocal() as db:
        people = [
            User(name=name, role=role)
            for name, role in [
                ("platform", "admin"),
                ("founder A", "photographer"),
                ("founder B", "photographer"),
                ("photographer A", "photographer"),
                ("photographer B", "photographer"),
                ("customer", "client"),
                ("pending employee", "photographer"),
                ("staff A", "photographer"),
            ]
        ]
        db.add_all(people)
        db.flush()
        a, b = [
            Company(
                name=name,
                normalized_name=name.casefold(),
                founder_user_id=founder.id,
                status="approved",
            )
            for name, founder in [("Studio A", people[1]), ("Studio B", people[2])]
        ]
        db.add_all([a, b])
        db.flush()
        for company, user, role, state in [
            (a, people[1], "company_admin", "active"),
            (b, people[2], "company_admin", "active"),
            (a, people[3], "photographer", "active"),
            (b, people[4], "photographer", "active"),
            (a, people[6], "staff", "pending"),
            (a, people[7], "staff", "active"),
        ]:
            db.add(
                CompanyMembership(
                    company_id=company.id,
                    user_id=user.id,
                    role=role,
                    status=state,
                    is_bookable=role == "photographer",
                )
            )
        bookings = [
            Booking(
                client_id=people[5].id,
                company_id=company.id,
                photographer_id=None,
                shoot_type="portrait",
                contact_info="test only",
                status="pending",
            )
            for company in (a, b)
        ]
        db.add_all(bookings)
        db.flush()
        orders = [
            Order(
                booking_id=booking.id,
                company_id=company.id,
                client_id=people[5].id,
                photographer_id=owner.id,
                status="WAITING_UPLOAD",
            )
            for company, booking, owner in [
                (a, bookings[0], people[3]),
                (b, bookings[1], people[4]),
            ]
        ]
        db.add_all(orders)
        db.flush()
        photos = [
            Photo(
                order_id=order.id,
                filename="private.jpg",
                storage_key="not-readable.jpg",
                mime="image/jpeg",
                size_bytes=1,
            )
            for order in orders
        ]
        db.add_all(photos)
        db.commit()
        yield db, people, a, b, bookings, orders, photos


def sms(client, phone, purpose="register"):
    response = client.post("/api/v1/auth/sms/codes", json={"phone": phone, "purpose": purpose})
    assert response.status_code == 202, response.text
    challenge = response.json()["challenge_id"]
    message = sms_provider.mock.take_for_test(challenge)
    return {"phone": phone, "challenge_id": challenge, "code": message.code}


def test_sms_enterprise_join_approval_booking_and_real_jpeg(client, tenants):
    db, people, *_ = tenants
    request = sms(client, "+8613800138991")
    result = client.post(
        "/api/v1/business/register",
        json={
            **request,
            "name": "Founder",
            "password": secrets.token_urlsafe(24),
            "mode": "create",
            "company": {"name": "New Studio", "description": "Portrait photography"},
        },
    )
    assert result.status_code == 201, result.text
    founder_headers = {"Authorization": "Bearer " + result.json()["access_token"]}
    state = client.get("/api/v1/business/session", headers=founder_headers).json()
    cid = state["company"]["id"]
    assert state["company"]["status"] == "pending" and state["membership"]["status"] == "pending"
    assert state["membership"]["role"] == "company_admin"
    assert state["membership"]["is_photographer"] is False
    assert state["membership"]["is_bookable"] is False
    assert client.get("/api/v1/company/members", headers=founder_headers).status_code == 403
    assert (
        client.patch(
            f"/api/v1/platform/companies/{cid}/review",
            headers=founder_headers,
            json={"status": "approved", "expected_status": "pending"},
        ).status_code
        == 403
    )
    approval = client.patch(
        f"/api/v1/platform/companies/{cid}/review",
        headers=headers(people[0]),
        json={"status": "approved", "expected_status": "pending"},
    )
    assert approval.status_code == 200, approval.text
    assert (
        client.get("/api/v1/business/session", headers=founder_headers).json()["membership"][
            "status"
        ]
        == "active"
    )
    joined = client.post(
        "/api/v1/business/register",
        json={
            **sms(client, "+8613800138992"),
            "name": "Employee",
            "password": secrets.token_urlsafe(24),
            "mode": "join",
            "company_id": cid,
        },
    )
    assert joined.status_code == 201, joined.text
    employee = {"Authorization": "Bearer " + joined.json()["access_token"]}
    mid = client.get("/api/v1/business/session", headers=employee).json()["membership"]["id"]
    assert client.get(f"/api/v1/companies/{cid}/photographers").json() == []
    assert (
        client.patch(
            f"/api/v1/company/members/{mid}",
            headers=founder_headers,
            json={"status": "active", "role": "photographer", "is_bookable": True},
        ).status_code
        == 200
    )
    photographer = client.get(f"/api/v1/companies/{cid}/photographers").json()[0]
    assert set(photographer) == {"id", "name"}
    booking = client.post(
        "/api/v1/bookings",
        headers=headers(people[5]),
        json={
            "company_id": cid,
            "shoot_type": "portrait",
            "contact_info": "test",
            "photographer_id": None,
        },
    )
    assert booking.status_code == 201, booking.text
    bid = booking.json()["id"]
    assert bid in [r["id"] for r in client.get("/api/v1/bookings", headers=founder_headers).json()]
    confirmed = client.patch(
        f"/api/v1/bookings/{bid}/confirm",
        headers=founder_headers,
        json={"photographer_id": photographer["id"]},
    )
    assert confirmed.status_code == 200, confirmed.text
    db.expire_all()
    order = db.query(Order).filter_by(booking_id=bid).one()
    assert order.company_id == cid and order.photographer_id == photographer["id"]
    sample = (Path(__file__).parent / "fixtures/grace_hopper.jpg").read_bytes()
    uploaded = client.post(
        f"/api/v1/orders/{order.id}/photos",
        headers=employee,
        files={"file": ("real.jpg", sample, "image/jpeg")},
    )
    assert uploaded.status_code == 201, uploaded.text
    pid = uploaded.json()["photo"]["id"]
    assert client.get(f"/api/v1/photos/{pid}/preview", headers=founder_headers).status_code == 200
    assert (
        client.post(
            f"/api/v1/photos/{pid}/export",
            headers=founder_headers,
            json={"edit": {"schema_version": 1}},
        ).status_code
        == 403
    )
    founder_member = client.get("/api/v1/business/session", headers=founder_headers).json()[
        "membership"
    ]
    assert (
        client.patch(
            f"/api/v1/company/members/{founder_member['id']}/photographer",
            headers=founder_headers,
            json={"is_photographer": True},
        ).status_code
        == 200
    )
    output = client.post(
        f"/api/v1/photos/{pid}/export",
        headers=founder_headers,
        json={"edit": {"schema_version": 1, "exposure_ev": 0.5, "contrast": 10, "saturation": -10}},
    )
    assert output.status_code == 200 and output.content.startswith(b"\xff\xd8"), (
        output.text[:100] if output.status_code != 200 else ""
    )


@pytest.mark.parametrize("actor", [1, 3, 6, 7])
def test_other_company_detail_media_upload_export_and_batch_denied(client, tenants, actor):
    db, people, a, b, bookings, orders, photos = tenants
    auth = headers(people[actor])
    oid, pid = orders[1].id, photos[1].id
    for path in [
        f"/orders/{oid}",
        f"/orders/{oid}/photos",
        f"/photos/{pid}/preview",
        f"/photos/{pid}/thumbnail",
        f"/orders/{oid}/retouch-tasks",
        f"/orders/{oid}/delivery",
    ]:
        assert client.get("/api/v1" + path, headers=auth).status_code == 403, path
    assert (
        client.post(
            f"/api/v1/photos/{pid}/export", headers=auth, json={"edit": {"schema_version": 1}}
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/orders/{oid}/photos",
            headers=auth,
            files={"file": ("a.jpg", b"invalid", "image/jpeg")},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/photos/annotations/batch",
            headers=auth,
            json={"items": [{"photo_id": pid, "expected_revision": 0}], "changes": {"rating": 2}},
        ).status_code
        == 403
    )
    assert client.get(f"/api/v1/bookings/{bookings[1].id}", headers=auth).status_code == 403


def test_directory_and_list_scope_staff_and_pending(client, tenants):
    db, people, a, b, bookings, orders, photos = tenants
    assert [r["id"] for r in client.get("/api/v1/orders", headers=headers(people[1])).json()] == [
        orders[0].id
    ]
    assert [r["id"] for r in client.get("/api/v1/bookings", headers=headers(people[3])).json()] == [
        bookings[0].id
    ]
    assert client.get("/api/v1/orders", headers=headers(people[6])).json() == []
    assert (
        client.get(f"/api/v1/orders/{orders[0].id}", headers=headers(people[6])).status_code == 403
    )
    assert (
        client.get(f"/api/v1/orders/{orders[0].id}", headers=headers(people[7])).status_code == 200
    )
    assert (
        client.post(
            f"/api/v1/photos/{photos[0].id}/export",
            headers=headers(people[7]),
            json={"edit": {"schema_version": 1}},
        ).status_code
        == 403
    )
    a.status = "suspended"
    db.commit()
    assert (
        client.get(f"/api/v1/orders/{orders[0].id}", headers=headers(people[1])).status_code == 403
    )
    directory = client.get("/api/v1/companies").json()
    assert [r["id"] for r in directory] == [b.id]
    assert set(directory[0]) == {"id", "name", "description", "contact_phone"}
    assert client.get(f"/api/v1/companies/{a.id}/photographers").status_code == 404


def test_customer_company_and_photographer_validation_and_idempotency(client, tenants):
    db, people, a, b, *_ = tenants
    request = {"company_id": a.id, "shoot_type": "portrait", "contact_info": "test"}
    auth = headers(people[5])
    assert (
        client.post(
            "/api/v1/bookings",
            headers=auth,
            json={k: v for k, v in request.items() if k != "company_id"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/bookings", headers=auth, json={**request, "photographer_id": people[4].id}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/bookings", headers=auth, json={**request, "photographer_id": people[6].id}
        ).status_code
        == 422
    )
    first = client.post(
        "/api/v1/bookings", headers={**auth, "Idempotency-Key": "new-company-retry"}, json=request
    )
    assert first.status_code == 201
    a.status = "suspended"
    db.commit()
    retry = client.post(
        "/api/v1/bookings", headers={**auth, "Idempotency-Key": "new-company-retry"}, json=request
    )
    assert retry.json()["id"] == first.json()["id"]
    assert client.post("/api/v1/bookings", headers=auth, json=request).status_code == 422


def test_assignment_and_approval_role_escalation_blocked(client, tenants):
    db, people, a, b, bookings, *_ = tenants
    assert (
        client.patch(
            f"/api/v1/bookings/{bookings[0].id}/confirm",
            headers=headers(people[1]),
            json={"photographer_id": people[4].id},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/v1/bookings/{bookings[0].id}/confirm",
            headers=headers(people[7]),
            json={"photographer_id": people[3].id},
        ).status_code
        == 403
    )
    foreign = db.query(CompanyMembership).filter_by(user_id=people[4].id).one()
    assert (
        client.patch(
            f"/api/v1/company/members/{foreign.id}",
            headers=headers(people[1]),
            json={"status": "active", "role": "photographer", "is_bookable": True},
        ).status_code
        == 404
    )
    assert client.get("/api/v1/platform/companies", headers=headers(people[1])).status_code == 403
    pending = db.query(CompanyMembership).filter_by(user_id=people[6].id).one()
    assert (
        client.patch(
            f"/api/v1/company/members/{pending.id}",
            headers=headers(people[1]),
            json={"status": "active", "role": "company_admin"},
        ).status_code
        == 422
    )


def test_founder_bookability_preserves_admin_and_drives_booking_directory(client, tenants):
    db, people, a, _, *_ = tenants
    founder = db.query(CompanyMembership).filter_by(user_id=people[1].id).one()
    original_role, original_status, original_approval = (
        founder.role,
        founder.status,
        founder.approved_at,
    )
    url = f"/api/v1/company/members/{founder.id}/bookability"
    directory = f"/api/v1/companies/{a.id}/photographers"
    assert people[1].id not in {row["id"] for row in client.get(directory).json()}
    assert (
        client.patch(url, headers=headers(people[1]), json={"is_bookable": True}).status_code == 422
    )
    capability = client.patch(
        f"/api/v1/company/members/{founder.id}/photographer",
        headers=headers(people[1]),
        json={"is_photographer": True},
    )
    assert capability.status_code == 200, capability.text
    assert capability.json()["role"] == "company_admin"
    assert capability.json()["is_photographer"] is True
    assert capability.json()["is_bookable"] is False
    assert people[1].id not in {row["id"] for row in client.get(directory).json()}
    enabled = client.patch(url, headers=headers(people[1]), json={"is_bookable": True})
    assert enabled.status_code == 200, enabled.text
    assert enabled.json()["role"] == "company_admin"
    assert enabled.json()["status"] == "active"
    assert enabled.json()["is_bookable"] is True
    assert people[1].id in {row["id"] for row in client.get(directory).json()}
    request = {
        "company_id": a.id,
        "photographer_id": people[1].id,
        "shoot_type": "portrait",
        "contact_info": "isolated test",
    }
    created = client.post("/api/v1/bookings", headers=headers(people[5]), json=request)
    assert created.status_code == 201, created.text
    confirmed = client.patch(
        f"/api/v1/bookings/{created.json()['id']}/confirm",
        headers=headers(people[1]),
        json={"photographer_id": people[1].id},
    )
    assert confirmed.status_code == 200, confirmed.text
    order = db.query(Order).filter_by(booking_id=created.json()["id"]).one()
    order_id = order.id
    assert order.photographer_id == people[1].id
    disabled = client.patch(url, headers=headers(people[1]), json={"is_bookable": False})
    assert disabled.status_code == 200
    assert people[1].id not in {row["id"] for row in client.get(directory).json()}
    assert (
        client.post("/api/v1/bookings", headers=headers(people[5]), json=request).status_code == 422
    )
    db.refresh(founder)
    assert (founder.role, founder.status, founder.approved_at) == (
        original_role,
        original_status,
        original_approval,
    )
    assert client.get(f"/api/v1/orders/{order_id}", headers=headers(people[1])).status_code == 200
    assert client.get("/api/v1/company/members", headers=headers(people[1])).status_code == 200
    assert (
        client.patch(url, headers=headers(people[1]), json={"is_bookable": True}).status_code == 200
    )
    disabled_capability = client.patch(
        f"/api/v1/company/members/{founder.id}/photographer",
        headers=headers(people[1]),
        json={"is_photographer": False},
    )
    assert disabled_capability.status_code == 200
    assert disabled_capability.json()["role"] == "company_admin"
    assert disabled_capability.json()["is_photographer"] is False
    assert disabled_capability.json()["is_bookable"] is False
    assert people[1].id not in {row["id"] for row in client.get(directory).json()}
    assert client.get("/api/v1/company/members", headers=headers(people[1])).status_code == 200


@pytest.mark.parametrize("actor", [0, 2, 3, 5, 6, 7, None])
def test_only_own_company_admin_changes_bookability(client, tenants, actor):
    db, people, _, _, *_ = tenants
    member = db.query(CompanyMembership).filter_by(user_id=people[1].id).one()
    response = client.patch(
        f"/api/v1/company/members/{member.id}/bookability",
        headers=headers(people[actor]) if actor is not None else {},
        json={"is_bookable": True},
    )
    assert response.status_code == (401 if actor is None else 404 if actor == 2 else 403)
    db.refresh(member)
    assert member.is_bookable is False


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"is_bookable": "true"},
        {"is_bookable": 1},
        {"is_bookable": None},
        {"is_bookable": True, "role": "photographer"},
        {"is_bookable": True, "status": "active"},
        {"is_bookable": True, "company_id": 1},
    ],
)
def test_bookability_payload_cannot_modify_identity(client, tenants, payload):
    db, people, *_ = tenants
    member = db.query(CompanyMembership).filter_by(user_id=people[1].id).one()
    response = client.patch(
        f"/api/v1/company/members/{member.id}/bookability",
        headers=headers(people[1]),
        json=payload,
    )
    assert response.status_code == 422
    db.refresh(member)
    assert member.role == "company_admin" and member.is_bookable is False


@pytest.mark.parametrize("target,status", [(6, 409), (7, 422)])
def test_pending_and_staff_members_cannot_become_bookable(client, tenants, target, status):
    db, people, *_ = tenants
    member = db.query(CompanyMembership).filter_by(user_id=people[target].id).one()
    response = client.patch(
        f"/api/v1/company/members/{member.id}/bookability",
        headers=headers(people[1]),
        json={"is_bookable": True},
    )
    assert response.status_code == status
    db.refresh(member)
    assert member.is_bookable is False


@pytest.mark.parametrize("blocked", ["suspended-company", "disabled-admin", "disabled-target"])
def test_bookability_rechecks_current_activation(client, tenants, blocked):
    db, people, a, *_ = tenants
    member = db.query(CompanyMembership).filter_by(user_id=people[3].id).one()
    member.is_bookable = False
    if blocked == "suspended-company":
        a.status = "suspended"
    elif blocked == "disabled-admin":
        people[1].is_active = False
    else:
        people[3].is_active = False
    db.commit()
    response = client.patch(
        f"/api/v1/company/members/{member.id}/bookability",
        headers=headers(people[1]),
        json={"is_bookable": True},
    )
    expected = {"suspended-company": 403, "disabled-admin": 401, "disabled-target": 409}
    assert response.status_code == expected[blocked]
    db.refresh(member)
    assert member.is_bookable is False


def test_bookability_existing_photographer_and_admin_identity_protection(client, tenants):
    db, people, *_ = tenants
    photographer = db.query(CompanyMembership).filter_by(user_id=people[3].id).one()
    founder = db.query(CompanyMembership).filter_by(user_id=people[1].id).one()
    url = f"/api/v1/company/members/{photographer.id}/bookability"
    for bookable in (False, True):
        response = client.patch(url, headers=headers(people[1]), json={"is_bookable": bookable})
        assert response.status_code == 200
        assert response.json()["is_bookable"] is bookable
        assert response.json()["role"] == "photographer"
    assert (
        client.patch(
            f"/api/v1/company/members/{founder.id}",
            headers=headers(people[1]),
            json={"role": "photographer", "status": "active", "is_bookable": True},
        ).status_code
        == 403
    )


def test_platform_approval_does_not_grant_company_business_access(client, tenants):
    _, people, _, _, bookings, orders, photos = tenants
    auth = headers(people[0])
    assert client.get("/api/v1/platform/companies", headers=auth).status_code == 200
    assert client.get("/api/v1/orders", headers=auth).json() == []
    assert client.get("/api/v1/bookings", headers=auth).json() == []
    for booking, order, photo in zip(bookings, orders, photos):
        for path in (
            f"/api/v1/bookings/{booking.id}",
            f"/api/v1/orders/{order.id}",
            f"/api/v1/orders/{order.id}/timeline",
            f"/api/v1/photos/{photo.id}/preview",
        ):
            assert client.get(path, headers=auth).status_code == 403, path
        assert (
            client.patch(
                f"/api/v1/bookings/{booking.id}/confirm",
                headers=auth,
                json={"photographer_id": people[3].id},
            ).status_code
            == 403
        )
    assert client.get("/api/v1/company/members", headers=auth).status_code == 403


@pytest.mark.parametrize("actor", [0, 2, 3, 5, 6, 7, None])
def test_only_the_active_company_admin_changes_own_photographer_capability(client, tenants, actor):
    db, people, *_ = tenants
    member = db.query(CompanyMembership).filter_by(user_id=people[1].id).one()
    response = client.patch(
        f"/api/v1/company/members/{member.id}/photographer",
        headers=headers(people[actor]) if actor is not None else {},
        json={"is_photographer": True},
    )
    assert response.status_code == (401 if actor is None else 404 if actor == 2 else 403)
    db.refresh(member)
    assert member.is_photographer is False
    assert member.role == "company_admin"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"is_photographer": "true"},
        {"is_photographer": 1},
        {"is_photographer": True, "role": "photographer"},
        {"is_photographer": True, "is_bookable": True},
    ],
)
def test_photographer_capability_payload_cannot_change_identity(client, tenants, payload):
    db, people, *_ = tenants
    member = db.query(CompanyMembership).filter_by(user_id=people[1].id).one()
    response = client.patch(
        f"/api/v1/company/members/{member.id}/photographer",
        headers=headers(people[1]),
        json=payload,
    )
    assert response.status_code == 422
    db.refresh(member)
    assert member.role == "company_admin"
    assert member.is_photographer is False and member.is_bookable is False


def test_manager_cannot_change_photographer_capability_through_self_switch(client, tenants):
    db, people, *_ = tenants
    member = db.query(CompanyMembership).filter_by(user_id=people[3].id).one()
    response = client.patch(
        f"/api/v1/company/members/{member.id}/photographer",
        headers=headers(people[1]),
        json={"is_photographer": False},
    )
    assert response.status_code == 403
    db.refresh(member)
    assert member.is_photographer is True


def test_photographer_capability_guard_is_independent_of_management(client, tenants):
    from app.core.exceptions import ForbiddenException
    from app.services.tenancy import require_photographer_capability

    db, people, a, b, *_ = tenants
    admin_member = db.query(CompanyMembership).filter_by(user_id=people[1].id).one()
    assert admin_member.is_photographer is False
    with pytest.raises(ForbiddenException):
        require_photographer_capability(db, people[1], a.id)
    assert require_photographer_capability(db, people[3], a.id).is_photographer is True
    with pytest.raises(ForbiddenException):
        require_photographer_capability(db, people[3], b.id)
    with pytest.raises(ForbiddenException):
        require_photographer_capability(db, people[0], a.id)


def test_legacy_null_rows_and_customer_identity_are_preserved(client, tenants):
    db, people, a, b, *_ = tenants
    legacy = Booking(
        client_id=people[5].id, shoot_type="legacy", contact_info="original", status="pending"
    )
    old_order = Order(
        booking_id=999, client_id=people[5].id, photographer_id=people[3].id, status="CONFIRMED"
    )
    db.add_all([legacy, old_order])
    db.commit()
    assert (
        client.get(f"/api/v1/bookings/{legacy.id}", headers=headers(people[5])).status_code == 200
    )
    assert (
        client.get(f"/api/v1/bookings/{legacy.id}", headers=headers(people[1])).status_code == 403
    )
    assert (
        client.get(f"/api/v1/bookings/{legacy.id}", headers=headers(people[3])).status_code == 403
    )
    assert (
        client.get(f"/api/v1/orders/{old_order.id}", headers=headers(people[3])).status_code == 200
    )
    assert client.get("/api/v1/business/session", headers=headers(people[3])).json()[
        "legacy_access_available"
    ]
    assert client.get("/api/v1/business/session", headers=headers(people[5])).status_code == 403
    assert (
        client.post(
            "/api/v1/business/company", headers=headers(people[5]), json={"name": "Bad promotion"}
        ).status_code
        == 403
    )
    db.expire_all()
    assert (
        db.get(Booking, legacy.id).company_id is None
        and db.get(User, people[5].id).role == "client"
    )


def test_rejection_audit_resubmit_duplicate_approval_and_one_membership(client, tenants):
    db, people, a, b, *_ = tenants
    founder = User(name="applicant", role="photographer")
    db.add(founder)
    db.commit()
    auth = headers(founder)
    response = client.post(
        "/api/v1/business/company", headers=auth, json={"name": " Application Studio "}
    )
    assert response.status_code == 201, response.text
    cid = response.json()["id"]
    assert (
        client.post("/api/v1/business/join", headers=auth, json={"company_id": a.id}).status_code
        == 409
    )
    rejected = client.patch(
        f"/api/v1/platform/companies/{cid}/review",
        headers=headers(people[0]),
        json={"status": "rejected", "expected_status": "pending", "reason": "missing details"},
    )
    assert rejected.status_code == 200
    assert (
        client.post(
            "/api/v1/business/company/resubmit",
            headers=auth,
            json={"name": "Application Studio", "description": "Updated"},
        ).status_code
        == 200
    )
    review = {"status": "approved", "expected_status": "pending"}
    assert (
        client.patch(
            f"/api/v1/platform/companies/{cid}/review", headers=headers(people[0]), json=review
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/platform/companies/{cid}/review", headers=headers(people[0]), json=review
        ).status_code
        == 409
    )
    db.expire_all()
    assert db.query(CompanyReview).filter_by(company_id=cid).count() == 3
    assert (
        db.query(CompanyMembership)
        .filter_by(company_id=cid, user_id=founder.id, status="active")
        .count()
        == 1
    )


def test_existing_customer_sms_cannot_become_business(client, tenants):
    db, people, *_ = tenants
    phone = "+8613800138993"
    db.add(
        PhoneIdentity(
            phone=phone, user_id=people[5].id, verified_at=__import__("datetime").datetime.now()
        )
    )
    db.commit()
    registered = client.post(
        "/api/v1/business/register",
        json={
            **sms(client, phone),
            "name": "Client",
            "password": secrets.token_urlsafe(24),
            "mode": "create",
            "company": {"name": "No promotion"},
        },
    )
    assert registered.status_code == 409
    db.expire_all()
    assert db.get(User, people[5].id).role == "client"


def test_membership_database_constraint_and_normalized_name(client, tenants):
    db, people, a, b, *_ = tenants
    db.add(
        CompanyMembership(
            company_id=b.id, user_id=people[1].id, role="staff", status="pending", is_bookable=False
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
    newcomer = User(name="new", role="photographer")
    db.add(newcomer)
    db.commit()
    assert (
        client.post(
            "/api/v1/business/company",
            headers=headers(newcomer),
            json={"name": "  Ｓｔｕｄｉｏ   Ａ  "},
        ).status_code
        == 409
    )


def test_rendition_delivery_and_media_grants_keep_tenant_boundary(client, tenants):
    from datetime import datetime, timedelta

    from app.models.delivery import Delivery
    from app.models.photo_rendition import PhotoRendition

    db, people, a, b, bookings, orders, photos = tenants
    rows = []
    for order, photo, owner in zip(orders, photos, [people[3], people[4]]):
        row = PhotoRendition(
            order_id=order.id,
            photo_id=photo.id,
            user_id=owner.id,
            request_id=f"00000000-0000-4000-8000-{order.id:012d}",
            draft_revision=1,
            version_no=1,
            parameters_json={"schema_version": 1},
            source_sha256="a" * 64,
            state="ready",
            lease_token="b" * 32,
            lease_expires_at=datetime.now() + timedelta(minutes=1),
            storage_key="private-result.jpg",
            sha256="c" * 64,
            size_bytes=100,
            width=10,
            height=10,
        )
        db.add(row)
        rows.append(row)
    orders[1].status = "DELIVERED"
    delivery = Delivery(order_id=orders[1].id, filename="private.jpg", storage_key="private.jpg")
    db.add(delivery)
    stranger = User(name="Other customer", role="client")
    db.add(stranger)
    db.commit()
    auth = headers(people[1])
    listing = client.get("/api/v1/renditions", headers=auth)
    assert listing.status_code == 200 and [r["id"] for r in listing.json()] == [rows[0].id]
    base = f"/api/v1/orders/{orders[1].id}/renditions/{rows[1].id}"
    for suffix in ("", "/thumbnail", "/content"):
        assert client.get(base + suffix, headers=auth).status_code == 403
    assert client.get(f"/api/v1/deliveries/{delivery.id}/download", headers=auth).status_code == 403
    body = {"kind": "delivery", "media_id": delivery.id, "variant": "download"}
    assert client.post("/api/v1/customer/media-grants", headers=auth, json=body).status_code == 403
    assert (
        client.post(
            "/api/v1/customer/media-grants", headers=headers(stranger), json=body
        ).status_code
        == 403
    )


def test_member_disable_immediately_removes_access_without_new_jwt(client, tenants):
    db, people, a, b, bookings, orders, photos = tenants
    member = db.query(CompanyMembership).filter_by(user_id=people[3].id).one()
    token = headers(people[3])
    assert client.get(f"/api/v1/orders/{orders[0].id}", headers=token).status_code == 200
    assert (
        client.patch(
            f"/api/v1/company/members/{member.id}",
            headers=headers(people[1]),
            json={"status": "disabled", "role": "photographer", "is_bookable": False},
        ).status_code
        == 200
    )
    assert client.get(f"/api/v1/orders/{orders[0].id}", headers=token).status_code == 403
    assert client.get(f"/api/v1/companies/{a.id}/photographers").json() == []
