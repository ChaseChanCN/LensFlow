"""Canonical customer SMS contract with isolated, in-memory sender capture."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.models.sms_auth import PhoneIdentity, SmsChallenge
from app.models.user import User
from app.services import aliyun_sms
from app.services.customer_principal import CUSTOMER_AUDIENCE, CUSTOMER_SCOPE
from app.services.customer_workflow import utcnow

PHONE = "+8613800000044"
CODES = "/api/v1/auth/customer/sms/codes"
SESSION = "/api/v1/auth/customer/sms/session"


class CapturedCodes(dict):
    def __repr__(self):
        return "<captured synthetic SMS codes redacted>"


@pytest.fixture
def sms_case(monkeypatch):
    config = {
        "app_env": "test",
        "auth_continuous_enabled": False,
        "wechat_auth_enabled": False,
        "sms_enabled": True,
        "sms_provider": "aliyun",
        "sms_real_send_allowlist": PHONE,
        "sms_code_pepper": "lf044-isolated-test-pepper-not-a-provider-secret",
        "sms_access_key_id": "synthetic",
        "sms_access_key_secret": "synthetic",
    }
    for key, value in config.items():
        monkeypatch.setattr(settings, key, value)
    codes = CapturedCodes()

    def capture(phone, code, purpose, challenge_id):
        assert phone == PHONE and purpose == "login"
        codes[challenge_id] = code

    monkeypatch.setattr(aliyun_sms, "send_code", capture)
    with SessionLocal() as db:
        yield db, codes


def issue_customer_code(client, sms_case, *, endpoint=CODES):
    request = {"phone": PHONE}
    if endpoint != CODES:
        request["purpose"] = "login"
    response = client.post(endpoint, json=request)
    assert response.status_code == 202
    body = response.json()
    assert set(body) == {"challenge_id", "delivery_status", "expires_in", "resend_after"}
    assert body["delivery_status"] == "accepted"
    assert "no-store" in response.headers["Cache-Control"]
    challenge_id = body["challenge_id"]
    return {
        "phone": PHONE,
        "challenge_id": challenge_id,
        "code": sms_case[1][challenge_id],
        "accept_terms": True,
        "consent_version": "client-account-v1",
    }


def test_customer_sms_creates_scoped_client_and_reuses_uid(client, sms_case):
    db, _ = sms_case
    payload = issue_customer_code(client, sms_case)
    first = client.post(SESSION, json=payload)
    assert first.status_code == 200
    result = first.json()
    user_id = result["user"]["id"]
    claims = decode_access_token(result["access_token"])
    assert claims["scope"] == CUSTOMER_SCOPE
    assert claims["aud"] == CUSTOMER_AUDIENCE
    assert claims["role"] == result["user"]["role"] == "client"
    assert "no-store" in first.headers["Cache-Control"]
    auth = {"Authorization": f"Bearer {result['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=auth).json()["id"] == user_id
    assert client.get("/api/v1/customer/service-orders", headers=auth).status_code == 200
    business = client.post("/api/v1/business/company", json={"name": "blocked"}, headers=auth)
    assert business.status_code == 403
    assert client.post(SESSION, json=payload).status_code == 401

    row = db.get(SmsChallenge, payload["challenge_id"])
    assert row.consumed_at and row.attempts == 1
    row.created_at = utcnow() - timedelta(seconds=settings.sms_resend_seconds + 1)
    db.commit()
    legacy = issue_customer_code(client, sms_case, endpoint="/api/v1/auth/sms/codes")
    second = client.post(SESSION, json=legacy)
    assert second.status_code == 200 and second.json()["user"]["id"] == user_id
    assert db.query(User).count() == 1
    identity = db.query(PhoneIdentity).one()
    assert (identity.user_id, identity.phone, identity.verification_method) == (
        user_id, PHONE, "sms"
    )

    fresh_auth = {"Authorization": f"Bearer {second.json()['access_token']}"}
    assert client.post("/api/v1/auth/logout", headers=fresh_auth).status_code == 200
    assert client.get("/api/v1/auth/me", headers=fresh_auth).status_code == 401


@pytest.mark.parametrize("consent", [False, 1, 1.0, "true", None])
def test_customer_sms_requires_json_boolean_true(client, sms_case, consent):
    db, _ = sms_case
    payload = issue_customer_code(client, sms_case)
    response = client.post(SESSION, json={**payload, "accept_terms": consent})
    assert response.status_code == 422 and response.json()["code"] == "AUTH_INVALID_INPUT"
    assert PHONE not in response.text and payload["code"] not in response.text
    assert db.get(SmsChallenge, payload["challenge_id"]).attempts == 0
    assert db.query(User).count() == 0


@pytest.mark.parametrize("bare_phone", [PHONE, PHONE.removeprefix("+86")])
def test_customer_sms_rejects_both_unbound_legacy_phone_forms(client, sms_case, bare_phone):
    db, _ = sms_case
    existing = User(name="Legacy customer awaiting proof", role="client", phone=bare_phone)
    db.add(existing)
    db.commit()
    original_id = existing.id

    response = client.post(SESSION, json=issue_customer_code(client, sms_case))
    assert response.status_code == 409 and response.json()["code"] == "PHONE_IDENTITY_CONFLICT"
    db.expire_all()
    saved = db.query(User).one()
    assert (saved.id, saved.phone) == (original_id, bare_phone)
    assert db.query(PhoneIdentity).count() == 0


@pytest.mark.parametrize("state", ["sent", "unknown"])
def test_only_customer_route_reports_eligible_expiry(client, sms_case, state):
    db, _ = sms_case
    payload = issue_customer_code(client, sms_case)
    row = db.get(SmsChallenge, payload["challenge_id"])
    row.state = state
    row.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()

    response = client.post(SESSION, json=payload)
    assert response.status_code == 410 and response.json()["code"] == "SMS_CODE_EXPIRED"
    old_payload = {key: payload[key] for key in ("phone", "challenge_id", "code")}
    assert client.post("/api/v1/auth/login", json=old_payload).status_code == 401
    db.expire_all()
    assert row.attempts == 0 and row.consumed_at is None
    assert db.query(User).count() == 0


@pytest.mark.parametrize(
    "failure", ["failed", "sending", "synthetic", "used", "exhausted", "purpose"]
)
def test_ineligible_expired_challenge_remains_an_invalid_proof(client, sms_case, failure):
    db, _ = sms_case
    payload = issue_customer_code(client, sms_case)
    row = db.get(SmsChallenge, payload["challenge_id"])
    row.expires_at = utcnow() - timedelta(seconds=1)
    if failure in {"failed", "sending"}:
        row.state = failure
    elif failure == "synthetic":
        row.verification_method = "controlled_fixture"
    elif failure == "used":
        row.consumed_at = utcnow()
    elif failure == "exhausted":
        row.attempts = settings.sms_max_attempts
    else:
        row.purpose = "register"
    db.commit()

    response = client.post(SESSION, json=payload)
    assert response.status_code == 401 and response.json()["code"] == "UNAUTHORIZED"
    assert db.query(User).count() == 0


@pytest.mark.parametrize(
    "policy,expected",
    [
        ("sms_disabled", "SMS_NOT_CONFIGURED"),
        ("pilot_closed", "AUTH_PILOT_CLOSED"),
        ("source_mismatch", "AUTH_UNAVAILABLE"),
    ],
)
def test_canonical_policy_precedes_expiry(client, sms_case, monkeypatch, policy, expected):
    db, _ = sms_case
    payload = issue_customer_code(client, sms_case)
    row = db.get(SmsChallenge, payload["challenge_id"])
    row.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    if policy == "sms_disabled":
        monkeypatch.setattr(settings, "sms_enabled", False)
    else:
        now = datetime.now(UTC)
        config = {
            "app_env": "staging",
            "staging_profile": "auth-m2-r1",
            "staging_auth_pilot_id": "m2r2-0123456789abcdef",
            "staging_auth_pilot_started_at": (now - timedelta(hours=2)).isoformat(),
            "staging_auth_pilot_expires_at": (now - timedelta(hours=1)).isoformat(),
            "staging_auth_pilot_phones": PHONE,
            "staging_auth_pilot_sms_limit": 1,
            "staging_auth_roadshow_business_phones": "",
            "staging_auth_cloud_release_enabled": False,
            "staging_auth_cloud_release_business_phones": "",
            "staging_auth_cloud_release_admin_user_ids": "",
            "auth_continuous_enabled": policy == "source_mismatch",
            "auth_continuous_audience": "public-cn",
            "auth_continuous_daily_budget": "unlimited",
            "auth_continuous_source_sha256": "a" * 64,
            "staging_auth_source_sha256": "a" * 64,
        }
        for key, value in config.items():
            monkeypatch.setattr(settings, key, value)
        monkeypatch.setenv("LENSFLOW_SOURCE_SHA256", "b" * 64)

    response = client.post(SESSION, json=payload)
    assert response.status_code == 503 and response.json()["code"] == expected
    db.expire_all()
    assert row.attempts == 0 and row.consumed_at is None
    assert db.query(User).count() == 0
