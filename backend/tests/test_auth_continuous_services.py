"""Continuous public authentication against the isolated DB and synthetic providers."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.core import auth_pilot
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.exceptions import AppException
from app.models.sms_auth import PhoneIdentity, SmsChallenge, SmsRateBucket
from app.models.user import User
from app.models.wechat_auth import WechatCodeUse, WechatIdentity
from app.schemas.sms_auth import SmsLoginRequest, SmsRegisterRequest
from app.schemas.wechat_auth import WechatLoginRequest, WechatPhoneLoginRequest
from app.services import aliyun_sms, sms_auth, sms_recipient, wechat_api, wechat_auth
from app.services.customer_workflow import utcnow

SOURCE = "c" * 64
PHONE = "+8613800138000"
OTHER_PHONE = "+8613900139000"
SUBJECT = "synthetic-public-customer"
IP = "127.0.0.20"


@pytest.fixture
def continuous(monkeypatch):
    """Real policy admission, with all paid provider boundaries replaced in-process."""
    changes = {
        "app_env": "staging",
        "staging_profile": "auth-m2-r1",
        "auth_continuous_enabled": True,
        "auth_continuous_source_sha256": SOURCE,
        "auth_continuous_audience": "public-cn",
        "auth_continuous_daily_budget": "unlimited",
        "auth_continuous_admin_user_ids": "5",
        "staging_auth_source_sha256": SOURCE,
        "staging_auth_pilot_id": "",
        "staging_auth_pilot_phones": "",
        "staging_auth_pilot_openids": "",
        "staging_auth_pilot_sms_limit": 0,
        "staging_auth_pilot_wechat_request_limit": 0,
        "staging_auth_pilot_wechat_phone_limit": 0,
        "sms_enabled": True,
        "sms_provider": "aliyun",
        "sms_real_send_allowlist": "",
        "sms_code_pepper": "continuous-test-sms-" + "s" * 48,
        "sms_access_key_id": "synthetic-not-a-provider-key",
        "sms_access_key_secret": "synthetic-not-a-provider-secret",
        "sms_global_minute_limit": 100,
        "sms_global_day_limit": 1,
        "sms_phone_hour_limit": 20,
        "sms_phone_day_limit": 50,
        "sms_ip_hour_limit": 200,
        "sms_device_hour_limit": 50,
        "sms_device_day_limit": 100,
        "sms_account_hour_limit": 50,
        "wechat_auth_enabled": True,
        "wechat_app_id": "wx0123456789abcdef",
        "wechat_app_secret": "continuous-synthetic-provider-secret",
        "wechat_auth_pepper": "continuous-test-wechat-" + "w" * 48,
        "wechat_global_minute_limit": 100,
        "wechat_global_day_limit": 1,
        "wechat_ip_minute_limit": 30,
        "wechat_ip_hour_limit": 200,
        "wechat_identity_hour_limit": 50,
    }
    for key, value in changes.items():
        monkeypatch.setattr(settings, key, value)
    monkeypatch.setenv("LENSFLOW_SOURCE_SHA256", SOURCE)
    # Keep rate-limit assertions away from minute/hour/day rollover boundaries.
    clock = SimpleNamespace(time=lambda: 1_900_000_010)
    monkeypatch.setattr(sms_auth, "time", clock)
    monkeypatch.setattr(wechat_auth, "time", clock)
    captured = SimpleNamespace(sms=[], logins=[], phones=[])
    monkeypatch.setattr(aliyun_sms, "send_code", lambda *args: captured.sms.append(args))
    monkeypatch.setattr(
        wechat_api, "new_client", lambda: pytest.fail("Unexpected outbound WeChat HTTP")
    )

    def openid(code):
        captured.logins.append(code)
        return SUBJECT

    def phone(code, token):
        assert token == "synthetic-access-token"
        captured.phones.append(code)
        return PHONE

    monkeypatch.setattr(wechat_api.provider, "openid", openid)
    monkeypatch.setattr(wechat_api.provider, "access_token", lambda: "synthetic-access-token")
    monkeypatch.setattr(wechat_api.provider, "phone", phone)
    return captured


def request_sms(db, captured, phone=PHONE, purpose="login"):
    result = sms_auth.request_code(db, phone, purpose, IP, device="synthetic-device")
    return SmsLoginRequest(
        phone=phone, challenge_id=result["challenge_id"], code=captured.sms[-1][1]
    )


def end_cooldown(db):
    db.query(SmsChallenge).update({"created_at": utcnow() - timedelta(seconds=61)})
    db.commit()


def add_user(db, *, user_id=None, role="client", phone=PHONE):
    user = User(id=user_id, name="Synthetic customer", role=role, phone=phone)
    db.add(user)
    db.flush()
    db.add(
        PhoneIdentity(
            phone=phone, user_id=user.id, verified_at=utcnow(), verification_method="sms"
        )
    )
    db.commit()
    return user


def bind_customer(db):
    user = add_user(db)
    db.add(
        WechatIdentity(
            appid=settings.wechat_app_id,
            openid_digest=wechat_auth.digest("openid", SUBJECT),
            user_id=user.id,
            created_at=utcnow(),
            consented_at=utcnow(),
            consent_version="synthetic-consent",
        )
    )
    db.commit()
    return user


def test_public_sms_register_login_exceeds_old_pilot_and_global_daily_limits(continuous):
    with SessionLocal() as db:
        first_id = None
        # Seven independent public phones exceed the old pilot's maximum six SMS.
        for index in range(7):
            phone = PHONE if index == 0 else f"+86138001381{index:02d}"
            login = request_sms(db, continuous, phone, "register")
            user = sms_auth.register(
                db, SmsRegisterRequest(**login.model_dump(), name=f"Customer {index}")
            )
            assert user.role == "client"
            first_id = user.id if index == 0 else first_id
        end_cooldown(db)
        user = sms_auth.login(db, request_sms(db, continuous))
        assert user.id == first_id and user.role == "client"
        assert len(continuous.sms) == 8
        assert db.query(PhoneIdentity).count() == 7


@pytest.mark.parametrize("phone", ["+8613900139000", "13900139000"])
def test_public_real_sender_accepts_mainland_phone_outside_old_allowlist(continuous, phone):
    sms_recipient.require_real_recipient(phone)


@pytest.mark.parametrize("phone", ["+14155552671", "+886912345678", "008613800138000", "abc"])
def test_public_sms_rejects_non_mainland_before_provider_or_quota(continuous, phone):
    with SessionLocal() as db, pytest.raises(AppException):
        sms_auth.request_code(db, phone, "login", IP)
    assert not continuous.sms
    with SessionLocal() as db:
        assert db.query(SmsRateBucket).count() == 0
        assert db.query(SmsChallenge).count() == 0


def test_invalid_continuous_source_cannot_open_the_public_sender(continuous, monkeypatch):
    monkeypatch.setenv("LENSFLOW_SOURCE_SHA256", "d" * 64)
    with SessionLocal() as db, pytest.raises(RuntimeError):
        sms_auth.request_code(db, OTHER_PHONE, "login", IP)
    assert not continuous.sms
    with SessionLocal() as db:
        assert db.query(SmsRateBucket).count() == 0


@pytest.mark.parametrize(
    "limit_name,same_phone",
    [
        ("sms_global_minute_limit", False),
        ("sms_phone_hour_limit", True),
        ("sms_phone_day_limit", True),
        ("sms_ip_hour_limit", False),
        ("sms_device_hour_limit", False),
        ("sms_device_day_limit", False),
        ("sms_account_hour_limit", True),
    ],
)
def test_public_sms_retains_abuse_limits(continuous, monkeypatch, limit_name, same_phone):
    monkeypatch.setattr(settings, limit_name, 1)
    with SessionLocal() as db:
        add_user(db)
        request_sms(db, continuous)
        end_cooldown(db)
        with pytest.raises(AppException) as error:
            request_sms(db, continuous, PHONE if same_phone else OTHER_PHONE)
        assert error.value.code == "SMS_RATE_LIMIT"
    assert len(continuous.sms) == 1


def test_public_sms_retains_resend_cooldown(continuous):
    with SessionLocal() as db:
        request_sms(db, continuous)
        with pytest.raises(AppException) as error:
            request_sms(db, continuous)
        assert error.value.code == "SMS_RATE_LIMIT"
    assert len(continuous.sms) == 1


def test_public_sms_keeps_otp_one_use_and_registration_role(continuous):
    with SessionLocal() as db:
        request = request_sms(db, continuous, purpose="register")
        payload = SmsRegisterRequest(**request.model_dump(), name="Synthetic customer")
        assert sms_auth.register(db, payload).role == "client"
        with pytest.raises(AppException):
            sms_auth.register(db, payload)
        assert db.query(User).count() == 1


def test_continuous_admin_sms_preserves_canonical_existing_role(continuous):
    with SessionLocal() as db:
        admin = add_user(db, user_id=5, role="admin")
        user = sms_auth.login(db, request_sms(db, continuous))
        assert user.id == admin.id == 5 and user.role == "admin"
        assert db.query(User).count() == 1
        assert db.get(User, 5).role == "admin"


def test_continuous_sms_cannot_admit_an_unapproved_existing_admin(continuous):
    with SessionLocal() as db:
        add_user(db, user_id=6, role="admin")
        with pytest.raises(AppException):
            sms_auth.login(db, request_sms(db, continuous))
        assert db.get(User, 6).role == "admin"


def test_bound_wx_login_exceeds_global_daily_limit_without_paid_phone(continuous):
    with SessionLocal() as db:
        user = bind_customer(db)
        for index in range(3):
            request = WechatLoginRequest(login_code=f"fresh-native-login-{index}")
            assert wechat_auth.login_existing(db, request, IP).id == user.id
        assert db.query(WechatCodeUse).count() == 3
    assert len(continuous.logins) == 3 and not continuous.phones


def test_public_wechat_phone_exchange_has_no_old_cumulative_or_daily_cap(continuous):
    with SessionLocal() as db:
        # Five fresh exchanges exceed the historical four-phone pilot maximum.
        for index in range(5):
            result = wechat_auth.exchange(
                db,
                WechatPhoneLoginRequest(
                    login_code=f"fresh-exchange-login-{index}",
                    phone_code=f"fresh-phone-grant-{index}",
                ),
                IP,
            )
            assert result["next_step"] == "registration_required"
    assert len(continuous.phones) == 5


@pytest.mark.parametrize(
    "limit_name",
    [
        "wechat_global_minute_limit",
        "wechat_ip_minute_limit",
        "wechat_ip_hour_limit",
        "wechat_identity_hour_limit",
    ],
)
def test_public_wechat_login_retains_abuse_limits(continuous, monkeypatch, limit_name):
    monkeypatch.setattr(settings, limit_name, 1)
    with SessionLocal() as db:
        bind_customer(db)
        wechat_auth.login_existing(db, WechatLoginRequest(login_code="first-native-login"), IP)
        with pytest.raises(AppException) as error:
            wechat_auth.login_existing(db, WechatLoginRequest(login_code="second-native-login"), IP)
        assert error.value.code == "WECHAT_RATE_LIMIT"
    assert not continuous.phones


def test_public_wechat_phone_grant_remains_one_use(continuous):
    request = WechatPhoneLoginRequest(
        login_code="single-native-login", phone_code="single-phone-grant"
    )
    with SessionLocal() as db:
        wechat_auth.exchange(db, request, IP)
        with pytest.raises(AppException) as error:
            wechat_auth.exchange(db, request, IP)
        assert error.value.code == "WECHAT_CODE_REPLAY"
    assert len(continuous.phones) == 1


@pytest.mark.parametrize("allowed", ["", PHONE])
def test_disabled_continuous_keeps_empty_or_explicit_sender_allowlist(
    continuous, monkeypatch, allowed
):
    monkeypatch.setattr(settings, "auth_continuous_enabled", False)
    monkeypatch.setattr(settings, "sms_real_send_allowlist", allowed)
    with pytest.raises(AppException) as error:
        sms_recipient.require_real_recipient(OTHER_PHONE)
    assert error.value.code == "SMS_TEST_ALLOWLIST"
    if allowed:
        sms_recipient.require_real_recipient(PHONE)
    assert not continuous.sms


def test_disabled_continuous_keeps_sms_global_daily_limit(continuous, monkeypatch):
    monkeypatch.setattr(settings, "auth_continuous_enabled", False)
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "sms_real_send_allowlist", PHONE + "," + OTHER_PHONE)
    with SessionLocal() as db:
        request_sms(db, continuous)
        with pytest.raises(AppException) as error:
            request_sms(db, continuous, OTHER_PHONE)
        assert error.value.code == "SMS_RATE_LIMIT"
    assert len(continuous.sms) == 1


def test_disabled_continuous_keeps_wechat_global_daily_limit(continuous, monkeypatch):
    monkeypatch.setattr(settings, "auth_continuous_enabled", False)
    monkeypatch.setattr(settings, "app_env", "test")
    with SessionLocal() as db:
        wechat_auth.admit(db, IP)
        with pytest.raises(AppException) as error:
            wechat_auth.admit(db, IP)
        assert error.value.code == "WECHAT_RATE_LIMIT"
    assert not continuous.logins and not continuous.phones


def test_disabled_continuous_keeps_pilot_whitelist_and_cumulative_sms(continuous, monkeypatch):
    now = datetime.now(timezone.utc)
    changes = {
        "auth_continuous_enabled": False,
        "staging_auth_pilot_id": "m2r2-0123456789abcdef",
        "staging_auth_pilot_started_at": (now - timedelta(minutes=1)).isoformat(),
        "staging_auth_pilot_expires_at": (now + timedelta(hours=1)).isoformat(),
        "staging_auth_pilot_phones": PHONE,
        "staging_auth_pilot_openids": auth_pilot.subject_digest(settings.wechat_app_id, SUBJECT),
        "staging_auth_pilot_sms_limit": 1,
        "staging_auth_pilot_wechat_phone_limit": 1,
        "staging_auth_pilot_wechat_request_limit": 10,
        "sms_real_send_allowlist": PHONE + "," + OTHER_PHONE,
        "sms_global_day_limit": 20,
    }
    for key, value in changes.items():
        monkeypatch.setattr(settings, key, value)
    with SessionLocal() as db:
        with pytest.raises(AppException) as error:
            request_sms(db, continuous, OTHER_PHONE)
        assert error.value.code == "AUTH_PILOT_RESTRICTED"
        request_sms(db, continuous)
        end_cooldown(db)
        with pytest.raises(AppException) as error:
            request_sms(db, continuous)
        assert error.value.code == "AUTH_PILOT_BUDGET_EXHAUSTED"
    assert len(continuous.sms) == 1
