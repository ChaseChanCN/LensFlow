"""Public phone accounts, verified login identifiers and persistent JWT revocation."""

import secrets

import pytest

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password, verify_password
from app.models.company import Company, CompanyMembership
from app.models.email_identity import EmailIdentity
from app.models.sms_auth import PhoneIdentity, SmsChallenge
from app.models.user import User
from app.services import email_provider, sms_provider
from app.services.customer_workflow import utcnow

PHONE = "+8613800138000"


@pytest.fixture
def phone_account():
    password = secrets.token_urlsafe(24)
    with SessionLocal() as db:
        user = User(
            name="Trusted phone account", role="client", password_hash=hash_password(password)
        )
        db.add(user)
        db.flush()
        db.add(
            PhoneIdentity(
                phone=PHONE, user_id=user.id, verified_at=utcnow(), verification_method="sms"
            )
        )
        db.commit()
        return user.id, password


@pytest.fixture
def mock_channels(monkeypatch):
    for key, value in {
        "app_env": "test",
        "sms_provider": "mock",
        "sms_enabled": True,
        "sms_code_pepper": secrets.token_urlsafe(48),
        "email_provider": "mock",
        "email_enabled": True,
        "email_code_pepper": secrets.token_urlsafe(48),
    }.items():
        monkeypatch.setattr(settings, key, value)
    monkeypatch.setattr(sms_provider, "mock", sms_provider.MockSmsProvider())
    monkeypatch.setattr(email_provider, "mock", email_provider.MockEmailProvider())
    return sms_provider.mock, email_provider.mock


def credentials(client, mock_channels):
    response = client.post("/api/v1/auth/sms/codes", json={"phone": PHONE, "purpose": "register"})
    assert response.status_code == 202
    body = response.json()
    message = mock_channels[0].take_for_test(body["challenge_id"])
    assert body["delivery_status"] == "mock" and message.code not in str(body)
    return {"phone": PHONE, "challenge_id": body["challenge_id"], "code": message.code}


def password_login(client, password, identifier=PHONE):
    return client.post("/api/v1/auth/login", json={"identifier": identifier, "password": password})


def authorization(response):
    assert response.status_code in (200, 201)
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.mark.parametrize("compatibility", [False, True])
def test_email_can_never_register(client, monkeypatch, compatibility):
    monkeypatch.setattr(settings, "auth_legacy_password_enabled", compatibility)
    payload = {
        "email": "unverified@example.com",
        "password": secrets.token_urlsafe(24),
        "name": "No phone",
        "role": "client",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 403
    with SessionLocal() as db:
        assert db.query(User).count() == db.query(PhoneIdentity).count() == 0


def test_web_base_registration_requires_phone_proof_and_password(client, mock_channels):
    proof = credentials(client, mock_channels)
    payload = {**proof, "name": "New studio founder"}
    assert client.post("/api/v1/auth/business/register", json=payload).status_code == 422
    payload["password"] = secrets.token_urlsafe(24)
    response = client.post("/api/v1/auth/business/register", json=payload)
    assert response.status_code == 201
    user = response.json()["user"]
    assert user["role"] == "client" and user["email"] is None
    with SessionLocal() as db:
        identity = db.get(PhoneIdentity, PHONE)
        assert (
            identity.user_id == user["id"] and identity.verification_method == "controlled_fixture"
        )
        assert verify_password(payload["password"], db.get(User, user["id"]).password_hash)
        assert db.query(Company).count() == db.query(CompanyMembership).count() == 0
        assert db.get(SmsChallenge, proof["challenge_id"]).consumed_at
    assert password_login(client, payload["password"]).json()["user"]["id"] == user["id"]
    assert client.post("/api/v1/auth/business/register", json=payload).status_code == 401


@pytest.mark.parametrize("role", ["admin", "company_admin", "photographer", "platform_admin"])
def test_web_registration_cannot_choose_role(client, mock_channels, role):
    payload = {
        **credentials(client, mock_channels),
        "name": "No promotion",
        "password": secrets.token_urlsafe(24),
        "role": role,
    }
    assert client.post("/api/v1/auth/business/register", json=payload).status_code == 422
    with SessionLocal() as db:
        assert db.query(User).count() == 0


def test_c_sms_registration_still_accepts_phone_only_payload(client, mock_channels):
    response = client.post(
        "/api/v1/auth/register", json={**credentials(client, mock_channels), "name": "C customer"}
    )
    assert response.status_code == 201
    with SessionLocal() as db:
        assert db.get(User, response.json()["user"]["id"]).password_hash is None


def test_mock_challenge_cannot_be_consumed_after_switching_to_real_provider(
    client, mock_channels, monkeypatch
):
    proof = credentials(client, mock_channels)
    monkeypatch.setattr(settings, "sms_provider", "aliyun")
    response = client.post("/api/v1/auth/business/register", json={
        **proof, "name": "No provenance promotion", "password": secrets.token_urlsafe(24)
    })
    assert response.status_code == 401
    with SessionLocal() as db:
        assert db.query(User).count() == db.query(PhoneIdentity).count() == 0
        assert db.get(SmsChallenge, proof["challenge_id"]).consumed_at is None


def test_phone_and_verified_email_login_return_same_existing_user(
    client, phone_account, mock_channels
):
    user_id, password = phone_account
    logged = password_login(client, password)
    headers = authorization(logged)
    assert logged.json()["user"]["id"] == user_id
    assert password_login(client, password, "identity@example.com").status_code == 401
    challenge = client.post(
        "/api/v1/auth/email/codes",
        headers=headers,
        json={"email": "Identity@Example.COM", "password": password},
    )
    assert challenge.status_code == 202
    body = challenge.json()
    message = mock_channels[1].take_for_test(body["challenge_id"])
    assert body["delivery_status"] == "mock" and message.code not in str(body)
    assert password_login(client, password, "identity@example.com").status_code == 401
    verified = client.post(
        "/api/v1/auth/email/verify",
        headers=headers,
        json={"challenge_id": body["challenge_id"], "code": message.code, "password": password},
    )
    assert verified.status_code == 200 and verified.json()["verified"]
    for payload in (
        {"identifier": "IDENTITY@EXAMPLE.COM"},
        {"email": "identity@example.com"},
        {"identifier": "13800138000"},
    ):
        response = client.post("/api/v1/auth/login", json={**payload, "password": password})
        assert response.status_code == 200 and response.json()["user"]["id"] == user_id
    with SessionLocal() as db:
        assert db.query(User).count() == db.query(EmailIdentity).count() == 1
    unbound = client.request(
        "DELETE", "/api/v1/auth/email", headers=headers, json={"password": password}
    )
    assert unbound.status_code == 200 and not unbound.json()["verified"]
    assert password_login(client, password, "identity@example.com").status_code == 401
    assert password_login(client, password).json()["user"]["id"] == user_id


def test_historical_unverified_email_is_never_a_login_identifier(client, phone_account):
    user_id, password = phone_account
    with SessionLocal() as db:
        db.get(User, user_id).email = "legacy@example.com"
        db.commit()
    assert password_login(client, password, "legacy@example.com").status_code == 401
    assert password_login(client, password).status_code == 200


def test_disabled_account_and_wrong_password_are_rejected(client, phone_account):
    user_id, password = phone_account
    assert password_login(client, "incorrect").status_code == 401
    assert password_login(client, password, "13900139000").status_code == 401
    with SessionLocal() as db:
        db.get(User, user_id).is_active = False
        db.commit()
    assert password_login(client, password).status_code == 401


def test_me_and_logout_preserve_user_but_revoke_current_jwt(client, phone_account):
    user_id, password = phone_account
    first = authorization(password_login(client, password))
    second = authorization(password_login(client, password))
    assert client.get("/api/v1/auth/me", headers=first).json()["id"] == user_id
    assert client.post("/api/v1/auth/logout", headers=first).status_code == 200
    assert client.get("/api/v1/auth/me", headers=first).status_code == 401
    assert client.get("/api/v1/auth/me", headers=second).status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalidtoken"}).status_code
        == 401
    )
    with SessionLocal() as db:
        assert db.get(User, user_id) is not None
