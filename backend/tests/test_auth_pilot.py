"""Real DB reservations with synthetic transports; never real provider calls."""

from datetime import datetime, timedelta, timezone

import pytest

from app.core import auth_pilot
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.exceptions import AppException
from app.models.sms_auth import SmsRateBucket
from app.models.wechat_auth import WechatRateBucket
from app.services import aliyun_sms, sms_auth, wechat_api, wechat_auth
from app.services.auth_pilot import reserve

PHONE = "+8613800138000"
SUBJECT = "synthetic-controlled-wechat-subject"


@pytest.fixture
def pilot(monkeypatch):
    now = datetime.now(timezone.utc)
    changes = dict(
        app_env="staging", staging_profile="auth-m2-r1",
        staging_auth_pilot_id="m2r2-0123456789abcdef",
        staging_auth_pilot_started_at=(now - timedelta(minutes=1)).isoformat(),
        staging_auth_pilot_expires_at=(now + timedelta(hours=1)).isoformat(),
        staging_auth_pilot_phones=PHONE,
        staging_auth_pilot_sms_limit=2,
        staging_auth_pilot_wechat_phone_limit=1,
        staging_auth_pilot_wechat_request_limit=10,
        sms_enabled=True, sms_provider="aliyun",
        sms_real_send_allowlist="13800138000,13900139000",
        sms_access_key_id="synthetic", sms_access_key_secret="synthetic",
        sms_code_pepper="s" * 64, sms_global_minute_limit=5,
        wechat_auth_enabled=True, wechat_app_id="wx0123456789abcdef",
        wechat_app_secret="synthetic" * 4, wechat_auth_pepper="w" * 64,
    )
    for key, value in changes.items():
        monkeypatch.setattr(settings, key, value)
    monkeypatch.setattr(
        settings, "staging_auth_pilot_openids",
        auth_pilot.subject_digest(settings.wechat_app_id, SUBJECT),
    )
    # Guard the test boundary independently of any individual assertion.
    monkeypatch.setattr(aliyun_sms, "send_code", lambda *a: pytest.fail("Unexpected SMS call"))
    monkeypatch.setattr(
        wechat_api.provider, "phone", lambda *a: pytest.fail("Unexpected phone call")
    )
    return monkeypatch


def test_sms_other_phone_rejected_before_provider_or_quota(pilot):
    with SessionLocal() as db, pytest.raises(AppException) as error:
        sms_auth.request_code(db, "+8613900139000", "login", "127.0.0.1")
    assert error.value.code == "AUTH_PILOT_RESTRICTED"
    with SessionLocal() as db:
        assert db.query(SmsRateBucket).count() == 0


@pytest.mark.parametrize("channel,model,limit", [
    ("sms", SmsRateBucket, 2), ("wechat-phone", WechatRateBucket, 1),
    ("wechat-request", WechatRateBucket, 10),
])
def test_cumulative_quota_survives_new_sessions(pilot, channel, model, limit):
    for _ in range(limit):
        with SessionLocal() as db:
            reserve(db, channel)
            db.commit()
    with SessionLocal() as db, pytest.raises(AppException) as error:
        reserve(db, channel)
    assert error.value.code == "AUTH_PILOT_BUDGET_EXHAUSTED"
    with SessionLocal() as db:
        assert db.query(model).one().count == limit


def test_failed_and_uncertain_sms_consume_budget(pilot):
    def fail(*args):
        raise aliyun_sms.SmsDeliveryError(uncertain=True)

    pilot.setattr(aliyun_sms, "send_code", fail)
    with SessionLocal() as db, pytest.raises(AppException) as error:
        sms_auth.request_code(db, PHONE, "login", "127.0.0.1")
    assert error.value.code == "SMS_SEND_UNCERTAIN"
    with SessionLocal() as db:
        assert db.query(SmsRateBucket).filter(SmsRateBucket.count == 1).count() >= 1
        # The pilot row is the only row with the fixed end + two-day retention.
        end = auth_pilot.timestamp(settings.staging_auth_pilot_expires_at).replace(tzinfo=None)
        assert db.query(SmsRateBucket).filter(
            SmsRateBucket.expires_at == end + timedelta(days=2)
        ).one().count == 1


def test_expiry_closes_calls_but_configuration_can_restart(pilot):
    now = datetime.now(timezone.utc)
    pilot.setattr(settings, "staging_auth_pilot_started_at", (now-timedelta(hours=2)).isoformat())
    pilot.setattr(settings, "staging_auth_pilot_expires_at", (now-timedelta(hours=1)).isoformat())
    auth_pilot.validate(settings)  # Startup stays valid: /me, logout and admin remain usable.
    with pytest.raises(AppException) as error:
        auth_pilot.require_phone(settings, PHONE)
    assert error.value.code == "AUTH_PILOT_CLOSED"


@pytest.mark.parametrize("changes", [
    {"staging_auth_pilot_expires_at": "2026-11-02T12:00:00"},
    {"staging_auth_pilot_id": ""}, {"staging_auth_pilot_phones": ""},
    {"staging_auth_pilot_openids": "not-an-openid-hmac"},
    {"staging_auth_pilot_sms_limit": 0}, {"staging_auth_pilot_wechat_phone_limit": 0},
    {"staging_auth_pilot_started_at": "2000-01-01T00:00:00Z"},
])
def test_invalid_pilot_fails_closed(pilot, changes):
    for key, value in changes.items():
        pilot.setattr(settings, key, value)
    with pytest.raises(RuntimeError):
        auth_pilot.validate(settings)


def test_sms_cannot_enroll_photographer_in_customer_pilot(pilot):
    with pytest.raises(AppException) as error:
        auth_pilot.require_client(settings, "photographer")
    assert error.value.status_code == 403


def test_other_openid_cannot_reach_paid_phone_exchange(pilot):
    from app.schemas.wechat_auth import WechatPhoneLoginRequest

    calls = []
    pilot.setattr(wechat_api.provider, "openid", lambda code: "unapproved-subject")
    pilot.setattr(wechat_api.provider, "access_token", lambda: calls.append("token"))
    with SessionLocal() as db, pytest.raises(AppException) as error:
        wechat_auth.exchange(db, WechatPhoneLoginRequest(
            login_code="new-login-code", phone_code="new-phone-code",
        ), "127.0.0.1")
    assert error.value.code == "AUTH_PILOT_RESTRICTED"
    assert not calls


def test_wechat_uncertain_phone_consumes_budget_and_does_not_retry(pilot):
    from app.schemas.wechat_auth import WechatPhoneLoginRequest

    calls = []
    pilot.setattr(wechat_api.provider, "openid", lambda code: SUBJECT)
    pilot.setattr(wechat_api.provider, "access_token", lambda: "synthetic-token")

    def fail(*args):
        calls.append("phone")
        raise wechat_api.WechatError("WECHAT_EXCHANGE_UNCERTAIN", "test", uncertain=True)

    pilot.setattr(wechat_api.provider, "phone", fail)
    for index in range(2):
        with SessionLocal() as db, pytest.raises(AppException) as error:
            wechat_auth.exchange(db, WechatPhoneLoginRequest(
                login_code=f"login-code-{index}", phone_code=f"phone-code-{index}",
            ), "127.0.0.1")
        assert error.value.code == (
            "WECHAT_EXCHANGE_UNCERTAIN" if index == 0 else "AUTH_PILOT_BUDGET_EXHAUSTED"
        )
    assert calls == ["phone"]


def test_non_staging_existing_contract_unchanged(pilot):
    pilot.setattr(settings, "app_env", "test")
    assert auth_pilot.require_window(settings) is None
    auth_pilot.require_phone(settings, "+8613900139000")
    auth_pilot.require_client(settings, "photographer")


def test_old_pilot_cannot_authorize_business_or_accept_business_scope(pilot):
    with pytest.raises(AppException):
        auth_pilot.require_business(settings, PHONE)
    pilot.setattr(settings, "staging_auth_roadshow_business_phones", PHONE)
    with pytest.raises(RuntimeError, match="old M2-R2"):
        auth_pilot.validate(settings)


def test_fresh_roadshow_has_separate_b_and_c_scopes(pilot):
    business = "+8613900139000"
    pilot.setattr(settings, "staging_auth_pilot_id", "roadshow-0123456789abcdef")
    pilot.setattr(settings, "staging_auth_pilot_phones", PHONE + "," + business)
    pilot.setattr(settings, "staging_auth_roadshow_business_phones", business)
    auth_pilot.validate(settings)
    auth_pilot.require_business(settings, business)
    with pytest.raises(AppException):
        auth_pilot.require_business(settings, PHONE)
    # C registration still cannot choose a B/global-admin role.
    with pytest.raises(AppException):
        auth_pilot.require_client(settings, "photographer")


def test_roadshow_can_disable_paid_phone_exchange_without_disabling_native_login(pilot):
    pilot.setattr(settings, "staging_auth_pilot_id", "roadshow-0123456789abcdef")
    pilot.setattr(settings, "staging_auth_pilot_phones", PHONE + ",+8613900139000")
    pilot.setattr(settings, "staging_auth_roadshow_business_phones", "+8613900139000")
    pilot.setattr(settings, "staging_auth_pilot_wechat_phone_limit", 0)
    auth_pilot.validate(settings)
    with SessionLocal() as db:
        reserve(db, "wechat-request")
        db.commit()
    with SessionLocal() as db, pytest.raises(AppException) as error:
        reserve(db, "wechat-phone")
    assert error.value.code == "AUTH_PILOT_BUDGET_EXHAUSTED"


def test_roadshow_missing_distinct_scope_or_expired_window_fails_closed(pilot):
    pilot.setattr(settings, "staging_auth_pilot_id", "roadshow-0123456789abcdef")
    with pytest.raises(RuntimeError):
        auth_pilot.validate(settings)
    pilot.setattr(settings, "staging_auth_roadshow_business_phones", PHONE)
    with pytest.raises(RuntimeError):
        auth_pilot.validate(settings)
    pilot.setattr(settings, "staging_auth_pilot_phones", PHONE + ",+8613900139000")
    expired = datetime.now(timezone.utc) - timedelta(hours=1)
    pilot.setattr(settings, "staging_auth_pilot_expires_at", expired.isoformat())
    pilot.setattr(settings, "staging_auth_pilot_started_at", (expired - timedelta(hours=1)).isoformat())
    with pytest.raises(AppException) as error:
        auth_pilot.require_business(settings, PHONE)
    assert error.value.code == "AUTH_PILOT_CLOSED"
