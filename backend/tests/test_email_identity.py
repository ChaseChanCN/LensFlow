"""Email identity security against isolated SQLite and a non-delivering provider."""

import secrets
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1.email_identity import router
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.exceptions import AppException, UnauthorizedException, app_exception_handler
from app.core.security import create_access_token, hash_password
from app.models.email_identity import EmailIdentity, EmailVerificationChallenge
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.schemas.email_identity import (
    EmailBindingRequest,
    EmailBindingVerifyRequest,
    EmailUnbindRequest,
)
from app.services import email_identity, email_provider
from app.services.customer_workflow import utcnow
from app.services.phone_identity_trust import phone_identity_trusted


@pytest.fixture
def email_setup(monkeypatch):
    config = SimpleNamespace(
        app_env="test",
        jwt_secret_key=settings.jwt_secret_key,
        email_enabled=True,
        email_provider="mock",
        email_code_pepper=secrets.token_urlsafe(48),
        email_code_ttl_seconds=300,
    )
    monkeypatch.setattr(email_identity, "settings", config)
    monkeypatch.setattr(email_provider, "settings", config)
    monkeypatch.setattr(email_provider, "mock", email_provider.MockEmailProvider())
    return config


def account(db, suffix=0, *, with_phone=True, verification_method="sms"):
    password = secrets.token_urlsafe(24)
    user = User(
        name="Isolated email test",
        role="photographer",
        password_hash=hash_password(password),
        is_active=True,
    )
    db.add(user)
    db.flush()
    if with_phone:
        db.add(
            PhoneIdentity(
                phone=f"+8613800138{suffix:03}",
                user_id=user.id,
                verified_at=utcnow(),
                verification_method=verification_method,
            )
        )
    db.commit()
    return user, password


def request_code(db, user, password, email="identity@example.com"):
    response = email_identity.request_binding(
        db, user, EmailBindingRequest(email=email, password=password), ip="isolated-peer"
    )
    message = email_provider.mock.take_for_test(response["challenge_id"])
    assert response["delivery_status"] == "mock"
    assert message.code not in str(response)
    return response["challenge_id"], message.code


def verify(db, user, password, challenge_id, code):
    return email_identity.verify_binding(
        db, user, EmailBindingVerifyRequest(challenge_id=challenge_id, code=code, password=password)
    )


def test_phone_and_verified_email_resolve_same_user(email_setup):
    with SessionLocal() as db:
        user, password = account(db)
        original_id = user.id
        assert email_identity.status(db, user).verified is False
        challenge_id, code = request_code(db, user, password, "Identity@Example.COM")
        assert db.query(EmailIdentity).count() == 0
        with pytest.raises(UnauthorizedException):
            email_identity.password_user(db, "identity@example.com", password)
        result = verify(db, user, password, challenge_id, code)
        assert result.email == "identity@example.com" and result.verified
        assert email_identity.password_user(db, "13800138000", password).id == original_id
        assert email_identity.password_user(db, "IDENTITY@EXAMPLE.COM", password).id == original_id
        assert db.query(User).count() == 1
        with pytest.raises(UnauthorizedException):
            verify(db, user, password, challenge_id, code)


def test_historical_unverified_email_never_logs_in(email_setup):
    with SessionLocal() as db:
        user, password = account(db)
        user.email = "legacy@example.com"
        db.commit()
        with pytest.raises(UnauthorizedException):
            email_identity.password_user(db, user.email, password)
        assert not email_identity.status(db, user).verified


@pytest.mark.parametrize("environment", ["development", "staging", "production"])
def test_controlled_fixture_cannot_authenticate_or_change_email_outside_test(
    email_setup, monkeypatch, environment
):
    with SessionLocal() as db:
        user, password = account(db, verification_method="controlled_fixture")
        challenge_id, code = request_code(db, user, password)
        verify(db, user, password, challenge_id, code)
        assert email_identity.password_user(db, "13800138000", password).id == user.id
        assert email_identity.password_user(db, "identity@example.com", password).id == user.id
        db.query(EmailVerificationChallenge).update(
            {"created_at": utcnow() - timedelta(seconds=61)}
        )
        db.commit()
        replacement_id, replacement_code = request_code(db, user, password, "new@example.com")
        email_setup.app_env = environment
        # Model an available real delivery configuration without ever sending.
        monkeypatch.setattr(email_provider, "require_config", lambda: None)
        deliveries = []
        monkeypatch.setattr(email_provider, "send_code", lambda *args: deliveries.append(1))
        for identifier in ("13800138000", "identity@example.com"):
            with pytest.raises(UnauthorizedException):
                email_identity.password_user(db, identifier, password)
        with pytest.raises(UnauthorizedException):
            email_identity.request_binding(
                db, user, EmailBindingRequest(email="third@example.com", password=password)
            )
        with pytest.raises(UnauthorizedException):
            verify(db, user, password, replacement_id, replacement_code)
        with pytest.raises(UnauthorizedException):
            email_identity.unbind(db, user, EmailUnbindRequest(password=password))
        assert deliveries == []
        assert db.query(EmailIdentity).one().email == "identity@example.com"
        assert db.get(EmailVerificationChallenge, replacement_id).consumed_at is None


@pytest.mark.parametrize("method", ["sms", "wechat_phone", "trusted_migration"])
def test_recorded_trusted_provenance_retains_same_account_login(email_setup, method):
    with SessionLocal() as db:
        user, password = account(db, verification_method=method)
        challenge_id, code = request_code(db, user, password)
        verify(db, user, password, challenge_id, code)
        email_setup.app_env = "production"
        assert email_identity.password_user(db, "13800138000", password).id == user.id
        assert email_identity.password_user(db, "identity@example.com", password).id == user.id


def test_unknown_or_unverified_phone_provenance_fails_closed():
    assert not phone_identity_trusted(None, app_env="test")
    assert not phone_identity_trusted(
        SimpleNamespace(verification_method="sms", verified_at=None), app_env="test"
    )
    assert not phone_identity_trusted(
        SimpleNamespace(verification_method="unknown", verified_at=utcnow()), app_env="test"
    )


def test_provider_disabled_or_wrong_environment_never_verifies(email_setup):
    with SessionLocal() as db:
        user, password = account(db)
        email_setup.email_enabled = False
        with pytest.raises(AppException) as error:
            request_code(db, user, password)
        assert error.value.code == "EMAIL_NOT_CONFIGURED"
        assert db.query(EmailVerificationChallenge).count() == 0
        assert db.query(EmailIdentity).count() == 0
        email_setup.email_enabled = True
        email_setup.app_env = "production"
        with pytest.raises(AppException):
            request_code(db, user, password)
        assert db.query(EmailIdentity).count() == 0
        email_setup.app_env = "staging"
        with pytest.raises(AppException):
            request_code(db, user, password)


def test_binding_requires_phone_and_current_password(email_setup):
    with SessionLocal() as db:
        user, password = account(db, with_phone=False)
        with pytest.raises(UnauthorizedException):
            request_code(db, user, password)
        assert db.query(EmailVerificationChallenge).count() == 0
        db.add(PhoneIdentity(phone="+8613800138000", user_id=user.id, verified_at=utcnow()))
        db.commit()
        with pytest.raises(UnauthorizedException):
            request_code(db, user, password + "-wrong")
        assert db.query(EmailVerificationChallenge).count() == 0


def test_wrong_expired_other_user_and_attempt_limited_codes(email_setup):
    with SessionLocal() as db:
        user, password = account(db)
        other, other_password = account(db, suffix=1)
        challenge_id, code = request_code(db, user, password)
        with pytest.raises(UnauthorizedException):
            verify(db, other, other_password, challenge_id, code)
        wrong = "000001" if code != "000001" else "000002"
        for _ in range(5):
            with pytest.raises(UnauthorizedException):
                verify(db, user, password, challenge_id, wrong)
        with pytest.raises(UnauthorizedException):
            verify(db, user, password, challenge_id, code)
        assert db.query(EmailIdentity).count() == 0
        challenge = db.get(EmailVerificationChallenge, challenge_id)
        challenge.attempts = 0
        challenge.expires_at = utcnow() - timedelta(seconds=1)
        db.commit()
        with pytest.raises(UnauthorizedException):
            verify(db, user, password, challenge_id, code)


def test_email_unique_even_if_another_account_binds_after_send(email_setup):
    with SessionLocal() as db:
        first, password = account(db)
        second, second_password = account(db, suffix=1)
        cid1, code1 = request_code(db, first, password)
        cid2, code2 = request_code(db, second, second_password)
        verify(db, second, second_password, cid2, code2)
        with pytest.raises(AppException) as error:
            verify(db, first, password, cid1, code1)
        assert error.value.code == "EMAIL_UNAVAILABLE"
        assert db.query(EmailIdentity).count() == 1
        assert db.query(EmailIdentity).one().user_id == second.id


def test_replacement_and_unbind_keep_phone_and_block_old_email(email_setup):
    with SessionLocal() as db:
        user, password = account(db)
        first_id, first_code = request_code(db, user, password)
        verify(db, user, password, first_id, first_code)
        db.query(EmailVerificationChallenge).update(
            {"created_at": utcnow() - timedelta(seconds=61)}
        )
        db.commit()
        replacement_id, replacement_code = request_code(db, user, password, "new@example.com")
        assert email_identity.password_user(db, "identity@example.com", password).id == user.id
        verify(db, user, password, replacement_id, replacement_code)
        with pytest.raises(UnauthorizedException):
            email_identity.password_user(db, "identity@example.com", password)
        assert email_identity.password_user(db, "new@example.com", password).id == user.id
        result = email_identity.unbind(db, user, EmailUnbindRequest(password=password))
        assert result.email is None and not result.verified
        with pytest.raises(UnauthorizedException):
            email_identity.password_user(db, "new@example.com", password)
        assert email_identity.password_user(db, "13800138000", password).id == user.id


def test_pending_challenge_cannot_restore_unbound_email(email_setup):
    with SessionLocal() as db:
        user, password = account(db)
        challenge_id, code = request_code(db, user, password)
        email_identity.unbind(db, user, EmailUnbindRequest(password=password))
        with pytest.raises(UnauthorizedException):
            verify(db, user, password, challenge_id, code)
        assert db.query(EmailIdentity).count() == 0


def test_delivery_uncertain_is_not_verified_or_resent(email_setup, monkeypatch):
    calls = []

    def unavailable(*args):
        calls.append(1)
        raise email_provider.EmailDeliveryError()

    monkeypatch.setattr(email_provider, "send_code", unavailable)
    with SessionLocal() as db:
        user, password = account(db)
        with pytest.raises(AppException) as error:
            request_code(db, user, password)
        assert error.value.code == "EMAIL_SEND_UNCERTAIN"
        assert len(calls) == 1
        assert db.query(EmailIdentity).count() == 0
        assert db.query(EmailVerificationChallenge).one().state == "unknown"
        with pytest.raises(AppException) as limited:
            request_code(db, user, password)
        assert limited.value.status_code == 429 and len(calls) == 1


def test_api_auth_private_errors_and_real_binding(email_setup):
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    app.add_exception_handler(AppException, app_exception_handler)
    with SessionLocal() as db:
        user, password = account(db)
        uid = user.id
    headers = {"Authorization": "Bearer " + create_access_token(str(uid))}
    with TestClient(app) as client:
        assert client.get("/api/v1/auth/email").status_code == 401
        assert client.get("/api/v1/auth/email", headers=headers).json()["verified"] is False
        bad = client.post(
            "/api/v1/auth/email/codes",
            headers=headers,
            json={"email": "private@example.com", "password": password, "role": "admin"},
        )
        assert bad.status_code == 422
        assert password not in bad.text and "private@example.com" not in bad.text
        assert bad.headers["Cache-Control"] == "private, no-store"
        sent = client.post(
            "/api/v1/auth/email/codes",
            headers=headers,
            json={"email": "private@example.com", "password": password},
        )
        assert sent.status_code == 202
        cid = sent.json()["challenge_id"]
        message = email_provider.mock.take_for_test(cid)
        assert message.code not in sent.text
        verified = client.post(
            "/api/v1/auth/email/verify",
            headers=headers,
            json={"challenge_id": cid, "code": message.code, "password": password},
        )
        assert verified.status_code == 200
        assert verified.json()["verified"] is True
        assert verified.json()["email"] == "private@example.com"
        removed = client.request(
            "DELETE", "/api/v1/auth/email", headers=headers, json={"password": password}
        )
        assert removed.status_code == 200 and not removed.json()["verified"]
