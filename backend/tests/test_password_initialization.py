"""Isolated SQLite/JWT/HTTP tests; SMS is non-delivering in-process test provider."""

import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from types import SimpleNamespace

import pytest
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password, verify_password
from app.models.audit import AuditLog
from app.models.sms_auth import PhoneIdentity, SmsChallenge, SmsRateBucket
from app.models.user import User
from app.services import aliyun_sms, password_initialization, sms_provider
from app.services.customer_workflow import utcnow

PHONE = "+8613800138000"
OTHER_PHONE = "+8613900139000"
PASSWORD = "Isolated-new-password-42"
BASE = "/api/v1/auth/password"


@pytest.fixture
def case(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "sms_provider", "mock")
    monkeypatch.setattr(settings, "sms_enabled", True)
    monkeypatch.setattr(settings, "sms_code_pepper", secrets.token_urlsafe(48))
    monkeypatch.setattr(sms_provider, "mock", sms_provider.MockSmsProvider())
    with SessionLocal() as db:
        user = User(name="Isolated first password", role="client", phone=PHONE)
        db.add(user)
        db.flush()
        db.add(PhoneIdentity(
            phone=PHONE, user_id=user.id, verified_at=utcnow(), verification_method="sms"
        ))
        db.commit()
        user_id = user.id
    token = create_access_token(str(user_id), extra={
        "role": "client", "iat": utcnow() - timedelta(seconds=120)
    })
    return SimpleNamespace(id=user_id, token=token, headers={"Authorization": "Bearer " + token})


def send(client, case):
    response = client.post(BASE + "/initialization-code", json={}, headers=case.headers)
    assert response.status_code == 202, response.text
    data = response.json()
    message = sms_provider.mock.take_for_test(data["challenge_id"])
    assert message.phone == PHONE and message.purpose == "login"
    assert message.code not in response.text
    return {
        "challenge_id": data["challenge_id"], "code": message.code,
        "action_proof": data["action_proof"],
        "new_password": PASSWORD, "confirm_password": PASSWORD,
    }


def initialize(client, case, body):
    return client.post(BASE + "/initialize", json=body, headers=case.headers)


def test_status_and_initialize_keep_same_account_and_true_password_login(case, client, caplog):
    status = client.get(BASE, headers=case.headers)
    assert status.status_code == 200
    assert status.json() == {
        "has_password": False, "can_initialize": True,
        "sms_available": True, "masked_phone": "+86138****8000",
    }
    assert "no-store" in status.headers["cache-control"]
    request = send(client, case)
    response = initialize(client, case, request)
    assert response.status_code == 200 and response.json() == {"initialized": True}
    assert PASSWORD not in response.text and PASSWORD not in caplog.text
    with SessionLocal() as db:
        user = db.get(User, case.id)
        assert user.role == "client" and user.phone == PHONE
        assert verify_password(PASSWORD, user.password_hash)
        assert db.query(User).count() == db.query(PhoneIdentity).count() == 1
        assert db.get(SmsChallenge, request["challenge_id"]).consumed_at is not None
        audit = db.query(AuditLog).one()
        assert audit.action == "auth.password_initialized" and audit.payload is None
    login = client.post("/api/v1/auth/login", json={"identifier": PHONE, "password": PASSWORD})
    assert login.status_code == 200 and login.json()["user"]["id"] == case.id
    # First initialization intentionally does not claim to revoke every JWT.
    assert client.get("/api/v1/auth/me", headers=case.headers).status_code == 200
    assert client.get(BASE, headers=case.headers).json()["has_password"] is True
    assert initialize(client, case, request).status_code == 409


@pytest.mark.parametrize("existing", ["", "invalid-existing-hash", "valid"])
def test_never_overwrites_any_nonnull_password(case, client, existing):
    request = send(client, case)
    saved = hash_password("existing-password-42") if existing == "valid" else existing
    with SessionLocal() as db:
        db.get(User, case.id).password_hash = saved
        db.commit()
    response = initialize(client, case, request)
    assert response.status_code == 409
    assert response.json()["code"] == "PASSWORD_ALREADY_INITIALIZED"
    repeated = client.post(BASE + "/initialization-code", json={}, headers=case.headers)
    assert repeated.status_code == 409
    with SessionLocal() as db:
        assert db.get(User, case.id).password_hash == saved
        assert db.get(SmsChallenge, request["challenge_id"]).consumed_at is None


@pytest.mark.parametrize("path,method,body", [
    ("", "get", None), ("/initialization-code", "post", {}),
    ("/initialize", "post", {}),
])
def test_unauthenticated_cannot_manage_password(case, client, path, method, body):
    response = getattr(client, method)(BASE + path, **({"json": body} if body is not None else {}))
    assert response.status_code == 401


@pytest.mark.parametrize("reason", ["disabled", "untrusted", "missing"])
def test_ineligible_account_no_send_or_change(case, client, reason):
    with SessionLocal() as db:
        if reason == "disabled":
            db.get(User, case.id).is_active = False
        elif reason == "untrusted":
            db.get(PhoneIdentity, PHONE).verification_method = "controlled_fixture"
        else:
            db.delete(db.get(PhoneIdentity, PHONE))
        db.commit()
    if reason == "untrusted":
        # Service call isolates the provenance check from the general auth gate.
        with SessionLocal() as db:
            user = db.get(User, case.id)
            previous = settings.app_env
            try:
                settings.app_env = "production"
                status = password_initialization.status(db, user, case.token)
                assert status.can_initialize is False and status.sms_available is False
            finally:
                settings.app_env = previous
        return
    response = client.post(BASE + "/initialization-code", json={}, headers=case.headers)
    assert response.status_code == (401 if reason == "disabled" else 403)
    with SessionLocal() as db:
        assert db.query(SmsChallenge).count() == 0
        assert db.get(User, case.id).password_hash is None


@pytest.mark.parametrize("extra", [{"phone": OTHER_PHONE}, {"user_id": 8}, {"role": "admin"}])
def test_send_cannot_choose_recipient_or_authority(case, client, extra):
    response = client.post(BASE + "/initialization-code", json=extra, headers=case.headers)
    assert response.status_code == 422
    with SessionLocal() as db:
        assert db.query(SmsChallenge).count() == 0


@pytest.mark.parametrize("mutate", [
    {"new_password": "short", "confirm_password": "short"},
    {"new_password": 12345678, "confirm_password": 12345678},
    {"new_password": "a" * 73, "confirm_password": "a" * 73},
    {"new_password": "汉" * 25, "confirm_password": "汉" * 25},
    {"new_password": "abcd\0efgh", "confirm_password": "abcd\0efgh"},
    {"confirm_password": "does-not-match"}, {"phone": OTHER_PHONE},
    {"role": "admin"}, {"code": 123456}, {"action_proof": "bad"},
])
def test_validation_never_echoes_credentials(case, client, mutate):
    request = send(client, case)
    response = initialize(client, case, {**request, **mutate})
    assert response.status_code == 422
    assert PASSWORD not in response.text and request["code"] not in response.text
    with SessionLocal() as db:
        assert db.get(User, case.id).password_hash is None


@pytest.mark.parametrize("kind", ["proof", "token", "challenge", "code"])
def test_proof_is_bound_to_user_session_and_challenge(case, client, kind):
    request = send(client, case)
    if kind == "proof":
        request["action_proof"] = "0" * 64
    elif kind == "token":
        token = create_access_token(str(case.id), extra={"role": "client"})
        case.headers = {"Authorization": "Bearer " + token}
    elif kind == "challenge":
        request["challenge_id"] = "f" * 32
    else:
        request["code"] = "000000" if request["code"] != "000000" else "000001"
    response = initialize(client, case, request)
    assert response.status_code == 401
    with SessionLocal() as db:
        assert db.get(User, case.id).password_hash is None


@pytest.mark.parametrize("kind", ["expired", "consumed", "purpose", "old-before-login", "too-old"])
def test_rejects_ineligible_or_not_fresh_challenges(case, client, kind):
    request = send(client, case)
    with SessionLocal() as db:
        challenge = db.get(SmsChallenge, request["challenge_id"])
        if kind == "expired":
            challenge.expires_at = utcnow() - timedelta(seconds=1)
        elif kind == "consumed":
            challenge.consumed_at = utcnow()
        elif kind == "purpose":
            challenge.purpose = "register"
        elif kind == "old-before-login":
            challenge.created_at = utcnow() - timedelta(seconds=125)
        else:
            challenge.created_at = utcnow() - timedelta(minutes=6)
        db.commit()
    response = initialize(client, case, request)
    assert response.status_code == 401
    with SessionLocal() as db:
        assert db.get(User, case.id).password_hash is None


def test_wrong_attempts_persist_and_lock_even_correct_code(case, client):
    request = send(client, case)
    wrong = {**request, "code": "000000" if request["code"] != "000000" else "000001"}
    for _ in range(5):
        assert initialize(client, case, wrong).status_code == 401
    assert initialize(client, case, request).status_code == 401
    with SessionLocal() as db:
        assert db.get(SmsChallenge, request["challenge_id"]).attempts == 5
        assert db.get(SmsChallenge, request["challenge_id"]).consumed_at is None


def test_mock_challenge_cannot_be_used_after_real_provider_switch(case, client, monkeypatch):
    request = send(client, case)
    monkeypatch.setattr(settings, "sms_provider", "aliyun")
    assert initialize(client, case, request).status_code == 401


def test_customer_scoped_token_and_principal_are_denied(case, client):
    token = create_access_token(str(case.id), extra={
        "role": "client", "scope": "customer", "aud": "lensflow-customer"
    })
    response = client.get(BASE, headers={"Authorization": "Bearer " + token})
    # General scope admission can reject before the private service does.
    assert response.status_code in (401, 403)
    with SessionLocal() as db:
        from app.core.exceptions import ForbiddenException
        user = db.get(User, case.id)
        with pytest.raises(ForbiddenException):
            password_initialization.status(db, user, token)


def test_revoked_token_cannot_initialize(case, client):
    request = send(client, case)
    assert client.post("/api/v1/auth/logout", headers=case.headers).status_code == 200
    assert initialize(client, case, request).status_code == 401


@pytest.mark.parametrize("failure", ["hash", "audit", "commit"])
def test_failure_never_half_commits_password_or_consumption(case, client, monkeypatch, failure):
    request = send(client, case)
    if failure == "hash":
        def fail(_):
            raise RuntimeError("private-hash-error-must-not-echo")
        monkeypatch.setattr(password_initialization, "hash_password", fail)
    elif failure == "commit":
        def fail(_):
            raise RuntimeError("private-commit-error-must-not-echo")
        monkeypatch.setattr(Session, "commit", fail)
    else:
        def fail(session, *_):
            if any(isinstance(row, AuditLog) for row in session.new):
                raise RuntimeError("private-audit-error-must-not-echo")
        event.listen(Session, "before_flush", fail)
    try:
        response = initialize(client, case, request)
    finally:
        if failure == "audit":
            event.remove(Session, "before_flush", fail)
    assert response.status_code == 503
    assert PASSWORD not in response.text and "private-" not in response.text
    with SessionLocal() as db:
        assert db.get(User, case.id).password_hash is None
        assert db.get(SmsChallenge, request["challenge_id"]).consumed_at is None
        assert db.query(AuditLog).count() == 0


@pytest.mark.parametrize("same_challenge", [True, False])
def test_concurrent_initializations_have_only_one_winner(case, client, same_challenge):
    first = send(client, case)
    second = dict(first)
    second["new_password"] = second["confirm_password"] = "second-password-must-not-overwrite"
    if not same_challenge:
        # Age the earlier challenge only past send cooldown, still after JWT iat.
        with SessionLocal() as db:
            challenge = db.get(SmsChallenge, first["challenge_id"])
            challenge.created_at = utcnow() - timedelta(seconds=61)
            db.commit()
        second = {**send(client, case),
                  "new_password": second["new_password"],
                  "confirm_password": second["confirm_password"]}
    barrier = Barrier(2)
    def run(request):
        barrier.wait(timeout=10)
        return initialize(client, case, request)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(run, [first, second]))
    assert sum(response.status_code == 200 for response in responses) == 1
    assert all(response.status_code in (200, 401, 409, 503) for response in responses)
    winner = [first, second][next(i for i, r in enumerate(responses) if r.status_code == 200)]
    with SessionLocal() as db:
        assert verify_password(winner["new_password"], db.get(User, case.id).password_hash)
        assert db.query(AuditLog).count() == 1
        assert db.query(SmsChallenge).filter(SmsChallenge.consumed_at.is_not(None)).count() == 1


def test_sending_obeys_existing_cooldown_and_account_buckets(case, client):
    send(client, case)
    response = client.post(BASE + "/initialization-code", json={}, headers=case.headers)
    assert response.status_code == 429 and "Retry-After" in response.headers
    with SessionLocal() as db:
        assert db.query(SmsChallenge).count() == 1
        assert db.query(SmsRateBucket).count() > 0


def test_uncertain_send_returns_session_proof_without_retry(case, client, monkeypatch):
    calls = []
    def uncertain(phone, code, purpose, cid):
        calls.append((phone, code, purpose, cid))
        raise aliyun_sms.SmsDeliveryError(uncertain=True)
    monkeypatch.setattr(sms_provider, "send_code", uncertain)
    response = client.post(BASE + "/initialization-code", json={}, headers=case.headers)
    assert response.status_code == 503 and response.json()["code"] == "SMS_SEND_UNCERTAIN"
    detail = response.json()["detail"]
    assert len(calls) == 1 and "action_proof" in detail and calls[0][1] not in response.text
    request = {
        "challenge_id": detail["challenge_id"], "code": calls[0][1],
        "action_proof": detail["action_proof"],
        "new_password": PASSWORD, "confirm_password": PASSWORD,
    }
    assert initialize(client, case, request).status_code == 200
    assert len(calls) == 1


def test_sms_disabled_status_is_honest_and_does_not_send(case, client, monkeypatch):
    monkeypatch.setattr(settings, "sms_enabled", False)
    status = client.get(BASE, headers=case.headers).json()
    assert status["can_initialize"] is True and status["sms_available"] is False
    response = client.post(BASE + "/initialization-code", json={}, headers=case.headers)
    assert response.status_code == 503
    with SessionLocal() as db:
        assert db.query(SmsChallenge).count() == 0


@pytest.mark.parametrize("role", ["client", "photographer", "admin"])
def test_initialization_does_not_change_existing_server_role(case, client, role):
    with SessionLocal() as db:
        db.get(User, case.id).role = role
        db.commit()
    token = create_access_token(str(case.id), extra={
        "role": role, "iat": utcnow() - timedelta(seconds=120)
    })
    case.token = token
    case.headers = {"Authorization": "Bearer " + token}
    request = send(client, case)
    assert initialize(client, case, request).status_code == 200
    with SessionLocal() as db:
        assert db.get(User, case.id).role == role


def test_another_users_token_cannot_consume_initialization_proof(case, client):
    request = send(client, case)
    with SessionLocal() as db:
        other = User(name="Other isolated user", role="client", phone=OTHER_PHONE)
        db.add(other)
        db.flush()
        db.add(PhoneIdentity(
            phone=OTHER_PHONE, user_id=other.id,
            verified_at=utcnow(), verification_method="sms",
        ))
        db.commit()
        other_id = other.id
    token = create_access_token(str(other_id), extra={"role": "client"})
    response = client.post(
        BASE + "/initialize", json=request, headers={"Authorization": "Bearer " + token}
    )
    assert response.status_code == 401
    with SessionLocal() as db:
        assert db.get(User, case.id).password_hash is None
        assert db.get(User, other_id).password_hash is None
        assert db.get(SmsChallenge, request["challenge_id"]).consumed_at is None


@pytest.mark.parametrize("issued", [None, "invalid", True, -1])
def test_initialization_requires_an_issued_session_timestamp(case, client, issued):
    # Model a signed older/malformed session rather than bypassing get_current_user.
    from datetime import UTC, datetime

    from jose import jwt

    payload = {"sub": str(case.id), "role": "client",
               "exp": datetime.now(UTC) + timedelta(minutes=5)}
    if issued is not None:
        payload["iat"] = issued
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    response = client.post(
        BASE + "/initialization-code", json={}, headers={"Authorization": "Bearer " + token}
    )
    assert response.status_code == 401
    with SessionLocal() as db:
        assert db.query(SmsChallenge).count() == 0
