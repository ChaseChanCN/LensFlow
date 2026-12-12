"""Real isolated DB/JWT/HTTP tests; WeChat upstream uses explicit test doubles."""

from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest
from fastapi import Request
from jose import jwt

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.core.exceptions import ForbiddenException
from app.core.security import create_access_token, decode_access_token, hash_password
from app.models.auth_session import RevokedAccessToken
from app.models.booking import Booking
from app.models.company import Company
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.models.wechat_auth import WechatIdentity
from app.services import customer_media
from app.services.customer_principal import (
    CustomerPrincipal,
    project_customer,
    require_customer_route,
)
from app.services.customer_workflow import utcnow
from tests.test_customer_bridge import bridge_case as bridge_case
from tests.test_wechat_auth import APPID, PHONE, PREFIX, exchange, linked
from tests.test_wechat_auth import wx as wx

SOURCE = "a" * 64


@pytest.mark.parametrize("template", ["/auth/me", "/api/v1/auth/me"])
def test_route_templates_bind_to_actual_api_prefix(template):
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/v1/auth/me",
        "route": SimpleNamespace(path=template),
    }
    require_customer_route(Request(scope))
    for path in ("/auth/me", "/unreviewed/auth/me", "/api/v1/auth/me/extra"):
        with pytest.raises(ForbiddenException):
            require_customer_route(Request({**scope, "path": path}))
    with pytest.raises(ForbiddenException):
        require_customer_route(Request({**scope, "method": "PUT"}))


def headers(token):
    return {"Authorization": "Bearer " + token}


def opt_in(monkeypatch, user_id):
    monkeypatch.setattr(settings, "auth_dual_customer_user_ids", str(user_id))
    monkeypatch.setattr(settings, "auth_dual_customer_source_sha256", SOURCE)
    monkeypatch.setenv("LENSFLOW_SOURCE_SHA256", SOURCE)


def restore(client, wx):
    return client.post(PREFIX + "/login", json={"login_code": wx.pair()["login_code"]})


@pytest.fixture
def dual_case(client, wx, monkeypatch):
    initial = linked(client, wx)
    uid = initial["user"]["id"]
    with SessionLocal() as db:
        user = db.get(User, uid)
        user.role = "admin"
        user.password_hash = hash_password("independent-admin-password")
        other = User(name="Other customer", role="client")
        db.add(other)
        db.flush()
        own = Booking(client_id=uid, shoot_type="retained", contact_info="synthetic")
        foreign = Booking(client_id=other.id, shoot_type="foreign", contact_info="synthetic")
        db.add_all([own, foreign])
        db.commit()
        own_id, foreign_id = own.id, foreign.id
    opt_in(monkeypatch, uid)
    response = restore(client, wx)
    assert response.status_code == 200, response.text
    return uid, initial["access_token"], response.json(), own_id, foreign_id


def test_same_user_separate_customer_and_admin_sessions(client, wx, dual_case):
    uid, old_client_token, customer, own_id, foreign_id = dual_case
    token = customer["access_token"]
    assert customer["user"]["id"] == uid and customer["user"]["role"] == "client"
    claims = decode_access_token(token)
    assert (claims["scope"], claims["aud"], claims["role"]) == (
        "customer",
        "lensflow-customer",
        "client",
    )
    me = client.get("/api/v1/auth/me", headers=headers(token))
    assert me.status_code == 200, me.text
    assert me.json()["role"] == "client"
    assert client.get(f"/api/v1/bookings/{own_id}", headers=headers(token)).status_code == 200
    assert client.get(f"/api/v1/bookings/{foreign_id}", headers=headers(token)).status_code == 403
    own = client.get("/api/v1/customer/bookings", headers=headers(token))
    assert [item["id"] for item in own.json()["items"]] == [own_id]
    # Old client JWTs cannot acquire the canonical role after promotion.
    assert (
        client.get("/api/v1/platform/companies", headers=headers(old_client_token)).status_code
        == 401
    )
    web = client.post(
        "/api/v1/auth/login", json={"identifier": PHONE, "password": "independent-admin-password"}
    )
    assert web.status_code == 200
    btoken = web.json()["access_token"]
    assert web.json()["user"]["id"] == uid and web.json()["user"]["role"] == "admin"
    assert "scope" not in decode_access_token(btoken)
    assert client.get("/api/v1/platform/companies", headers=headers(btoken)).status_code == 200
    assert client.get("/api/v1/customer/bookings", headers=headers(btoken)).status_code == 403
    phone_restored = exchange(client, wx)
    assert phone_restored.status_code == 200
    assert phone_restored.json()["user"]["id"] == uid
    assert decode_access_token(phone_restored.json()["access_token"])["scope"] == "customer"
    with SessionLocal() as db:
        user = db.get(User, uid)
        projected = project_customer(db, user)
        assert isinstance(projected, CustomerPrincipal)
        with pytest.raises((FrozenInstanceError, TypeError, AttributeError)):
            projected.role = "admin"
        assert user.role == "admin"
        assert db.query(User).count() == 2 and db.query(WechatIdentity).count() == 1
        assert db.get(Booking, own_id).client_id == uid


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("GET", "/api/v1/platform/companies", None),
        ("GET", "/api/v1/business/session", None),
        ("POST", "/api/v1/business/company", {"name": "Never created"}),
        ("POST", "/api/v1/business/join", {"company_id": 1}),
        ("GET", "/api/v1/company/members", None),
        ("GET", "/api/v1/orders", None),
        ("GET", "/api/v1/bookings", None),
        ("PATCH", "/api/v1/bookings/1/cancel", None),
        ("GET", "/api/v1/auth/email", None),
        ("GET", "/api/v1/auth/password", None),
        ("POST", "/api/v1/auth/password/initialization-code", {}),
        ("POST", "/api/v1/auth/password/initialize", {}),
        ("POST", "/api/v1/photos/1/preview", {"schema_version": 1}),
    ],
)
def test_customer_scope_cannot_enter_business_or_account_management(
    client, dual_case, method, path, body
):
    response = client.request(
        method, path, headers=headers(dual_case[2]["access_token"]), json=body
    )
    assert response.status_code == 403, (path, response.text)


@pytest.mark.parametrize(
    "change", ["disabled", "source", "multiple", "wrong_id", "wechat", "phone", "appid", "inactive"]
)
def test_every_request_rechecks_opt_in_current_identity_and_source(
    client, dual_case, monkeypatch, change
):
    uid, _, customer, *_ = dual_case
    if change == "disabled":
        monkeypatch.setattr(settings, "auth_dual_customer_user_ids", "")
    elif change == "source":
        monkeypatch.setenv("LENSFLOW_SOURCE_SHA256", "b" * 64)
    elif change == "multiple":
        monkeypatch.setattr(settings, "auth_dual_customer_user_ids", f"{uid},{uid + 1}")
    elif change == "wrong_id":
        monkeypatch.setattr(settings, "auth_dual_customer_user_ids", str(uid + 1))
    elif change == "appid":
        monkeypatch.setattr(settings, "wechat_app_id", "wx1111111111111111")
    else:
        with SessionLocal() as db:
            if change == "wechat":
                db.query(WechatIdentity).filter_by(user_id=uid).delete()
            elif change == "phone":
                db.query(PhoneIdentity).filter_by(user_id=uid).update(
                    {"verification_method": "controlled_fixture"}
                )
            else:
                db.get(User, uid).is_active = False
            db.commit()
    assert (
        client.get("/api/v1/auth/me", headers=headers(customer["access_token"])).status_code == 401
    )


def test_default_off_admin_cannot_restore_as_customer(client, wx, dual_case, monkeypatch):
    monkeypatch.setattr(settings, "auth_dual_customer_user_ids", "")
    assert restore(client, wx).status_code == 403


def test_customer_booking_write_retains_canonical_admin_identity(client, dual_case):
    uid, _, customer, *_ = dual_case
    with SessionLocal() as db:
        founder = User(name="Independent studio founder", role="photographer")
        db.add(founder)
        db.flush()
        company = Company(
            name="Independent studio",
            normalized_name="independent studio",
            status="approved",
            founder_user_id=founder.id,
        )
        db.add(company)
        db.commit()
        company_id = company.id
    created = client.post(
        "/api/v1/bookings",
        headers=headers(customer["access_token"]),
        json={"company_id": company_id, "shoot_type": "portrait", "contact_info": "synthetic"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["client_id"] == uid
    with SessionLocal() as db:
        assert db.get(User, uid).role == "admin"
        assert db.get(Booking, created.json()["id"]).client_id == uid


def test_scoped_logout_is_durably_revoked_and_does_not_revoke_web(client, dual_case):
    uid, _, customer, *_ = dual_case
    token = customer["access_token"]
    btoken = create_access_token(str(uid), {"role": "admin"})
    assert client.post("/api/v1/auth/logout", headers=headers(token)).status_code == 200
    engine.dispose()
    assert client.get("/api/v1/auth/me", headers=headers(token)).status_code == 401
    assert client.get("/api/v1/auth/me", headers=headers(btoken)).json()["role"] == "admin"
    with SessionLocal() as db:
        assert db.query(RevokedAccessToken).filter_by(user_id=uid).count() == 1


@pytest.mark.parametrize(
    "claims",
    [
        {"scope": "customer", "role": "client"},
        {"aud": "lensflow-customer", "role": "client"},
        {"scope": "customer", "aud": "lensflow-customer", "role": "admin"},
        {"scope": "business", "role": "client"},
        {"scope": "customer", "aud": ["lensflow-customer", "other"], "role": "client"},
        {"scope": "customer", "aud": "customer-media", "role": "client"},
    ],
)
def test_unknown_or_contradictory_scope_is_rejected(client, dual_case, claims):
    token = create_access_token(str(dual_case[0]), claims)
    assert decode_access_token(token) == {}
    assert client.get("/api/v1/auth/me", headers=headers(token)).status_code == 401


@pytest.mark.parametrize("old_role", ["client", "photographer", None, "unknown"])
def test_promoted_admin_needs_an_explicit_admin_access_claim(client, old_role):
    with SessionLocal() as db:
        user = User(name="Promoted administrator", role="admin")
        db.add(user)
        db.commit()
        uid = user.id
    stale = create_access_token(str(uid), {"role": old_role} if old_role is not None else None)
    assert client.get("/api/v1/auth/me", headers=headers(stale)).status_code == 401
    assert client.get("/api/v1/platform/companies", headers=headers(stale)).status_code == 401
    fresh = create_access_token(str(uid), {"role": "admin"})
    assert client.get("/api/v1/auth/me", headers=headers(fresh)).json()["role"] == "admin"
    assert client.get("/api/v1/platform/companies", headers=headers(fresh)).status_code == 200


def test_customer_media_grant_keeps_scope_and_rechecks_current_access(
    client, wx, bridge_case, monkeypatch
):
    db, users, order, photo, _, _, foreign, *_ = bridge_case
    user = users[2]
    uid = user.id
    user.role = "admin"
    db.add(
        PhoneIdentity(
            phone=PHONE, user_id=uid, verified_at=utcnow(), verification_method="wechat_phone"
        )
    )
    db.add(
        WechatIdentity(
            appid=APPID,
            openid_digest="f" * 64,
            user_id=uid,
            created_at=utcnow(),
            consented_at=utcnow(),
            consent_version="test",
        )
    )
    db.commit()
    opt_in(monkeypatch, uid)
    ctoken = create_access_token(
        str(uid), {"scope": "customer", "aud": "lensflow-customer", "role": "client"}
    )
    request = {"kind": "photo", "media_id": photo.id, "variant": "thumbnail", "size": 256}
    result = client.post("/api/v1/customer/media-grants", headers=headers(ctoken), json=request)
    assert result.status_code == 201, result.text
    grant = result.json()["token"]
    grant_claims = jwt.decode(
        grant, settings.jwt_secret_key, algorithms=["HS256"], audience="customer-media"
    )
    assert grant_claims["auth_scope"] == "customer"
    # A media grant is never accepted as an access token.
    assert client.get("/api/v1/auth/me", headers=headers(grant)).status_code == 401
    response = client.get(
        "/api/v1/customer/media", headers={"Authorization": "MediaGrant " + grant}
    )
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    foreign_result = client.post(
        "/api/v1/customer/media-grants",
        headers=headers(ctoken),
        json={**request, "media_id": foreign.id},
    )
    assert foreign_result.status_code == 403
    selection_url = f"/api/v1/customer/orders/{order.id}/selection"
    edited = client.put(
        selection_url,
        headers=headers(ctoken),
        json={"expected_revision": 0, "selected_photo_ids": [photo.id], "operation": "replace"},
    )
    assert edited.status_code == 200 and edited.json()["revision"] == 1
    submitted = client.post(
        selection_url + "/submit",
        headers=headers(ctoken),
        json={"expected_revision": 1},
    )
    assert submitted.status_code == 200 and submitted.json()["status"] == "submitted"
    monkeypatch.setattr(settings, "auth_dual_customer_user_ids", "")
    assert (
        client.get(
            "/api/v1/customer/media", headers={"Authorization": "MediaGrant " + grant}
        ).status_code
        == 401
    )
    assert db.get(User, uid).role == "admin"
    customer_media._rate.clear()
