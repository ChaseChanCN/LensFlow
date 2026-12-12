"""Customer SMS acceptance on the canonical launcher-owned PostgreSQL database."""

# ruff: noqa: F811 -- pytest injects the imported fixtures by name.
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.api.v1.customer_sms_auth import SessionRequest, customer_session
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.exceptions import UnauthorizedException
from app.core.security import decode_access_token
from app.models.sms_auth import PhoneIdentity, SmsChallenge, SmsRateBucket
from app.models.user import User
from app.models.wechat_auth import WechatIdentity
from app.services import sms_auth, wechat_api
from app.services.customer_principal import CUSTOMER_AUDIENCE, CUSTOMER_SCOPE
from app.services.customer_workflow import utcnow
from tests.postgres.test_unified_orders import (  # noqa: F401
    client,
    migrated,
    migrated_schema,
    race_while_locked,
)
from tests.test_customer_sms_login import (  # noqa: F401
    CODES,
    PHONE,
    SESSION,
    issue_customer_code,
    sms_case,
    test_canonical_policy_precedes_expiry,
    test_customer_sms_creates_scoped_client_and_reuses_uid,
    test_customer_sms_rejects_both_unbound_legacy_phone_forms,
    test_customer_sms_requires_json_boolean_true,
    test_ineligible_expired_challenge_remains_an_invalid_proof,
    test_only_customer_route_reports_eligible_expiry,
)

pytestmark = pytest.mark.postgres
SOURCE = "d" * 64
APP_ID = "wx0123456789abcdef"


def permit_public_policy(monkeypatch):
    config = {
        "app_env": "staging",
        "staging_profile": "auth-m2-r1",
        "staging_auth_sms_approved": True,
        "auth_continuous_enabled": True,
        "auth_continuous_source_sha256": SOURCE,
        "auth_continuous_audience": "public-cn",
        "auth_continuous_daily_budget": "unlimited",
        "auth_continuous_admin_user_ids": "",
        "auth_dual_customer_user_ids": "",
        "auth_dual_customer_source_sha256": SOURCE,
        "staging_auth_source_sha256": SOURCE,
        "staging_auth_pilot_id": "m2r2-0123456789abcdef",
        "staging_auth_pilot_started_at": "2000-01-01T00:00:00Z",
        "staging_auth_pilot_expires_at": "2000-01-01T01:00:00Z",
        "staging_auth_pilot_sms_limit": 1,
        "sms_global_day_limit": 1,
        "sms_real_send_allowlist": "",
    }
    for name, value in config.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setenv("LENSFLOW_SOURCE_SHA256", SOURCE)
    monkeypatch.setattr(
        wechat_api, "new_client", lambda: pytest.fail("Unexpected outbound WeChat HTTP")
    )


def age_past_resend_cooldown(challenge_id):
    with SessionLocal.begin() as seed:
        previous = seed.get(SmsChallenge, challenge_id)
        previous.created_at = utcnow() - timedelta(seconds=settings.sms_resend_seconds + 1)


@pytest.mark.parametrize("exhaust", [False, True])
def test_customer_sms_counts_wrong_attempts_and_preserves_cooldown(client, sms_case, exhaust):
    db, _ = sms_case
    proof = issue_customer_code(client, sms_case)
    blocked = client.post(CODES, json={"phone": PHONE})
    assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0
    wrong = "000000" if proof["code"] != "000000" else "111111"
    attempts = settings.sms_max_attempts if exhaust else 1
    for _ in range(attempts):
        assert client.post(SESSION, json={**proof, "code": wrong}).status_code == 401
    verify = client.post(SESSION, json=proof)
    assert verify.status_code == (401 if exhaust else 200)
    row = db.get(SmsChallenge, proof["challenge_id"])
    assert row.attempts == attempts + (0 if exhaust else 1)
    assert (row.consumed_at is not None) == (not exhaust)


def test_customer_sms_public_mode_rejects_wrong_source_and_ignores_old_daily_limit(
    client, sms_case, monkeypatch
):
    db, captured = sms_case
    permit_public_policy(monkeypatch)
    monkeypatch.setenv("LENSFLOW_SOURCE_SHA256", "e" * 64)
    closed = client.post(CODES, json={"phone": PHONE})
    assert closed.status_code == 503 and closed.json()["code"] == "AUTH_UNAVAILABLE"
    assert not captured and db.query(SmsChallenge).count() == 0

    monkeypatch.setenv("LENSFLOW_SOURCE_SHA256", SOURCE)
    first = issue_customer_code(client, sms_case)
    first_login = client.post(SESSION, json=first)
    assert first_login.status_code == 200
    age_past_resend_cooldown(first["challenge_id"])
    second_login = client.post(SESSION, json=issue_customer_code(client, sms_case))
    assert second_login.status_code == 200 and len(captured) == 2
    assert first_login.json()["user"]["id"] == second_login.json()["user"]["id"]
    assert db.query(User).count() == db.query(PhoneIdentity).count() == 1


@pytest.mark.parametrize(
    "case",
    [
        "approved",
        "missing_sms_opt_in",
        "wrong_sms_id",
        "missing_projection_opt_in",
        "wrong_projection_source",
        "missing_wechat_identity",
    ],
)
def test_customer_sms_admin_requires_independent_projection_and_sms_opt_in(
    client, sms_case, monkeypatch, case
):
    db, _ = sms_case
    permit_public_policy(monkeypatch)
    admin = User(name="Isolated existing admin", role="admin", phone=PHONE)
    db.add(admin)
    db.flush()
    uid = admin.id
    now = utcnow()
    db.add(PhoneIdentity(phone=PHONE, user_id=uid, verified_at=now, verification_method="sms"))
    if case != "missing_wechat_identity":
        db.add(
            WechatIdentity(
                appid=APP_ID,
                openid_digest="f" * 64,
                user_id=uid,
                created_at=now,
                consented_at=now,
                consent_version="client-account-v1",
            )
        )
    db.commit()

    monkeypatch.setattr(settings, "wechat_auth_enabled", True)
    monkeypatch.setattr(settings, "wechat_app_id", APP_ID)
    if case != "missing_projection_opt_in":
        monkeypatch.setattr(settings, "auth_dual_customer_user_ids", str(uid))
    if case != "missing_sms_opt_in":
        approved_uid = uid + 1 if case == "wrong_sms_id" else uid
        monkeypatch.setattr(settings, "auth_continuous_admin_user_ids", str(approved_uid))
    if case == "wrong_projection_source":
        monkeypatch.setattr(settings, "auth_dual_customer_source_sha256", "e" * 64)

    response = client.post(SESSION, json=issue_customer_code(client, sms_case))
    if case == "approved":
        assert response.status_code == 200
        body = response.json()
        assert body["user"]["id"] == uid and body["user"]["role"] == "client"
        claims = decode_access_token(body["access_token"])
        assert (claims["aud"], claims["scope"], claims["role"]) == (
            CUSTOMER_AUDIENCE,
            CUSTOMER_SCOPE,
            "client",
        )
        auth = {"Authorization": "Bearer " + body["access_token"]}
        assert client.get("/api/v1/auth/me", headers=auth).json()["id"] == uid
        assert (
            client.post(
                "/api/v1/business/company", json={"name": "blocked"}, headers=auth
            ).status_code
            == 403
        )
        monkeypatch.setattr(settings, "auth_dual_customer_user_ids", "")
        assert client.get("/api/v1/auth/me", headers=auth).status_code == 401
    else:
        assert response.status_code == 403 and "access_token" not in response.json()
    db.expire_all()
    assert db.query(User).one().role == "admin"
    assert db.query(PhoneIdentity).one().user_id == uid


@pytest.mark.parametrize(
    "role,active,method",
    [
        ("photographer", True, "sms"),
        ("client", False, "sms"),
        ("client", True, "controlled_fixture"),
    ],
)
def test_customer_sms_preserves_ineligible_existing_accounts(
    client, sms_case, role, active, method
):
    db, _ = sms_case
    account = User(name="Isolated ineligible account", role=role, is_active=active, phone=PHONE)
    db.add(account)
    db.flush()
    uid = account.id
    db.add(
        PhoneIdentity(phone=PHONE, user_id=uid, verified_at=utcnow(), verification_method=method)
    )
    db.commit()

    response = client.post(SESSION, json=issue_customer_code(client, sms_case))
    assert response.status_code == 403 and "access_token" not in response.json()
    db.expire_all()
    original = db.query(User).one()
    assert (original.id, original.role, original.is_active) == (uid, role, active)
    assert db.query(PhoneIdentity).one().verification_method == method


def complete(session, proof):
    return customer_session(session, SessionRequest.model_validate(proof)).id


def verify_consumed_proofs(proofs, uid):
    with SessionLocal() as fresh:
        assert fresh.query(User).one().id == uid
        identity = fresh.query(PhoneIdentity).one()
        assert (identity.phone, identity.user_id, identity.verification_method) == (
            proofs[0]["phone"],
            uid,
            "sms",
        )
        assert all(
            row.consumed_at is not None and row.attempts == 1
            for row in (fresh.get(SmsChallenge, proof["challenge_id"]) for proof in proofs)
        )


def test_customer_sms_concurrent_same_challenge_only_consumes_once(client, sms_case):
    proof = issue_customer_code(client, sms_case)
    challenge_id = proof["challenge_id"]

    def replay(session):
        with pytest.raises(UnauthorizedException):
            complete(session, proof)

    with SessionLocal() as first:
        assert (
            first.scalar(
                select(SmsChallenge.id).where(SmsChallenge.id == challenge_id).with_for_update()
            )
            == challenge_id
        )
        uid, _ = race_while_locked(first, lambda session: complete(session, proof), replay)

    verify_consumed_proofs([proof], uid)


def test_customer_sms_concurrent_distinct_challenges_share_one_phone_identity(client, sms_case):
    first_proof = issue_customer_code(client, sms_case)
    age_past_resend_cooldown(first_proof["challenge_id"])
    second_proof = issue_customer_code(client, sms_case)
    assert first_proof["challenge_id"] != second_proof["challenge_id"]
    phone_key = sms_auth.digest("phone-lock\0" + first_proof["phone"])

    with SessionLocal() as first:
        assert (
            first.scalar(
                select(SmsRateBucket.key).where(SmsRateBucket.key == phone_key).with_for_update()
            )
            == phone_key
        )
        uid, second_uid = race_while_locked(
            first,
            lambda session: complete(session, first_proof),
            lambda session: complete(session, second_proof),
        )

    assert uid == second_uid
    verify_consumed_proofs([first_proof, second_proof], uid)
