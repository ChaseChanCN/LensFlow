"""Source-bound cloud admission and persistent real DB quotas; no provider I/O."""

import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session

from app.core import auth_pilot
from app.core.auth_staging import validate_auth_staging
from app.core.config import Settings, settings
from app.core.database import SessionLocal, engine
from app.core.exceptions import AppException, UnauthorizedException
from app.core.security import decode_access_token, hash_password
from app.main import app
from app.models.email_identity import EmailIdentity
from app.models.sms_auth import PhoneIdentity, SmsRateBucket
from app.models.user import User
from app.models.wechat_auth import WechatRateBucket
from app.services import aliyun_sms, email_identity, sms_auth, wechat_api
from app.services.auth_pilot import reserve

SOURCE = "c" * 64
PHONE = "+8613800138000"
SECOND = "+8613900139000"
THIRD = "+8613700137000"
PHONES = ",".join((PHONE, SECOND, THIRD))
SUBJECT = "synthetic-existing-wechat-client"


@pytest.fixture
def cloud(monkeypatch):
    now = datetime.now(timezone.utc)
    values = dict(
        app_env="staging",
        staging_profile="auth-m2-r1",
        staging_auth_source_sha256=SOURCE,
        staging_auth_sms_approved=True,
        staging_auth_wechat_approved=True,
        staging_auth_cloud_release_enabled=True,
        staging_auth_cloud_release_business_phones=PHONES,
        staging_auth_roadshow_business_phones="",
        staging_auth_pilot_id="cloudrelease-0123456789abcdef",
        staging_auth_pilot_started_at=(now - timedelta(minutes=1)).isoformat(),
        staging_auth_pilot_expires_at=(now + timedelta(hours=1)).isoformat(),
        staging_auth_pilot_phones=PHONES,
        staging_auth_pilot_sms_limit=6,
        staging_auth_pilot_wechat_phone_limit=0,
        staging_auth_pilot_wechat_request_limit=20,
        sms_enabled=True,
        sms_provider="aliyun",
        sms_real_send_allowlist=PHONES,
        sms_access_key_id="synthetic",
        sms_access_key_secret="synthetic",
        sms_code_pepper="s" * 64,
        sms_global_day_limit=20,
        sms_global_minute_limit=5,
        sms_phone_day_limit=5,
        sms_ip_hour_limit=10,
        wechat_auth_enabled=True,
        wechat_app_id="wx0123456789abcdef",
        wechat_app_secret="synthetic" * 4,
        wechat_auth_pepper="w" * 64,
        wechat_global_day_limit=20,
        wechat_global_minute_limit=5,
        wechat_identity_hour_limit=5,
        auth_legacy_password_enabled=False,
        staging_synthetic_login_enabled=False,
        notifications_enabled=False,
        bark_device_key="",
        wechat_work_webhook_url="",
        obs_ak="",
        obs_sk="",
        obs_bucket="",
        email_enabled=False,
        email_smtp_username="",
        email_smtp_password="",
        cors_origins="",
    )
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)
    monkeypatch.setattr(
        settings,
        "staging_auth_pilot_openids",
        auth_pilot.subject_digest(settings.wechat_app_id, SUBJECT),
    )
    monkeypatch.setenv("LENSFLOW_SOURCE_SHA256", SOURCE)
    # These remain tripwires: tests never call a real paid or identity provider.
    monkeypatch.setattr(aliyun_sms, "send_code", lambda *_a: pytest.fail("real SMS call"))
    monkeypatch.setattr(wechat_api.provider, "phone", lambda *_a: pytest.fail("real phone call"))
    monkeypatch.setattr(
        wechat_api.provider, "openid", lambda *_a: pytest.fail("real wx.login call")
    )
    return monkeypatch


def test_cloud_is_default_off():
    config = Settings(_env_file=None)
    assert config.staging_auth_cloud_release_enabled is False
    assert config.staging_auth_cloud_release_business_phones == ""
    assert config.staging_auth_cloud_release_admin_user_ids == ""


def test_explicit_cloud_source_and_scopes_validate_without_provider_calls(cloud):
    auth_pilot.validate(settings)
    report = validate_auth_staging(settings, {"LENSFLOW_SOURCE_SHA256": SOURCE})
    assert report["smsEnabled"] and report["wechatEnabled"]
    assert not report["deploymentAuthorized"]
    assert report["passwordCompatibility"] == "trusted-phone-account-password"
    for phone in (PHONE, SECOND, THIRD):
        auth_pilot.require_phone(settings, phone)
        auth_pilot.require_business(settings, phone)


@pytest.mark.parametrize(
    "key,value",
    [
        ("staging_auth_cloud_release_enabled", False),
        ("staging_auth_source_sha256", ""),
        ("staging_auth_source_sha256", "d" * 64),
        ("staging_auth_pilot_id", "cloudrelease-123"),
        ("staging_auth_pilot_phones", PHONE + "," + SECOND),
        ("staging_auth_pilot_phones", PHONES + "," + PHONE),
        ("staging_auth_pilot_phones", PHONES.replace("+86138", "138")),
        ("staging_auth_pilot_phones", PHONES.replace("3800138000", "380013800０")),
        ("staging_auth_cloud_release_business_phones", PHONE),
        ("staging_auth_cloud_release_business_phones", PHONES.replace(THIRD, "+8613600136000")),
        ("staging_auth_roadshow_business_phones", PHONE),
        ("sms_real_send_allowlist", PHONES.replace("+86", "")),
        ("sms_real_send_allowlist", PHONES + ",+8613600136000"),
        ("sms_provider", "mock"),
        ("staging_auth_pilot_openids", ""),
        ("staging_auth_pilot_openids", "unhashed-subject"),
        ("staging_auth_pilot_sms_limit", 7),
        ("staging_auth_pilot_sms_limit", 0),
    ],
)
def test_cloud_malformed_or_broadened_scope_fails_closed(cloud, key, value):
    cloud.setattr(settings, key, value)
    with pytest.raises(RuntimeError):
        auth_pilot.validate(settings)


def test_cloud_source_binding_is_checked_again_on_each_admission(cloud):
    auth_pilot.require_phone(settings, PHONE)
    cloud.setenv("LENSFLOW_SOURCE_SHA256", "f" * 64)
    with pytest.raises(RuntimeError, match="source identity"):
        auth_pilot.require_phone(settings, PHONE)
    with SessionLocal() as db:
        assert db.query(SmsRateBucket).count() == 0


@pytest.mark.parametrize("hours", [0, 4.01])
def test_cloud_window_never_exceeds_four_hours(cloud, hours):
    start = datetime.now(timezone.utc)
    cloud.setattr(settings, "staging_auth_pilot_started_at", start.isoformat())
    cloud.setattr(
        settings, "staging_auth_pilot_expires_at", (start + timedelta(hours=hours)).isoformat()
    )
    with pytest.raises(RuntimeError, match="four hours"):
        auth_pilot.validate(settings)


def test_cloud_expiry_blocks_new_admission_but_not_configuration_restart(cloud):
    end = datetime.now(timezone.utc) - timedelta(minutes=1)
    cloud.setattr(settings, "staging_auth_pilot_started_at", (end - timedelta(hours=1)).isoformat())
    cloud.setattr(settings, "staging_auth_pilot_expires_at", end.isoformat())
    auth_pilot.validate(settings)
    with pytest.raises(AppException) as error:
        auth_pilot.require_phone(settings, PHONE)
    assert error.value.code == "AUTH_PILOT_CLOSED"


def test_cloud_wrong_phone_or_wechat_subject_is_denied_before_provider(cloud):
    for admit, value in (
        (auth_pilot.require_phone, "+8613600136000"),
        (auth_pilot.require_openid, "another-subject"),
    ):
        with pytest.raises(AppException) as error:
            admit(settings, value)
        assert error.value.code == "AUTH_PILOT_RESTRICTED"
    auth_pilot.require_openid(settings, SUBJECT)
    cloud.setattr(settings, "wechat_app_id", "wx1111111111111111")
    with pytest.raises(AppException):
        auth_pilot.require_openid(settings, SUBJECT)


def test_cloud_wechat_and_registration_still_need_effective_client_role(cloud):
    auth_pilot.require_client(settings, "client")
    for role in ("photographer", "admin", "company_admin"):
        with pytest.raises(AppException):
            auth_pilot.require_client(settings, role)


def test_cloud_does_not_open_normal_admin_sms_login(cloud):
    with SessionLocal() as db, pytest.raises(UnauthorizedException):
        sms_auth.finish(db, SimpleNamespace(), SimpleNamespace(role="admin", phone=PHONE))


def cumulative_key(channel):
    pepper = settings.sms_code_pepper if channel == "sms" else settings.wechat_auth_pepper
    return hmac.new(
        pepper.encode(),
        ("pilot\0" + settings.staging_auth_pilot_id + "\0" + channel).encode(),
        hashlib.sha256,
    ).hexdigest()


@pytest.mark.parametrize(
    "channel,model,limit",
    [
        ("sms", SmsRateBucket, 6),
        ("wechat-request", WechatRateBucket, 20),
    ],
)
def test_cloud_cumulative_quota_survives_new_engine_cleanup_and_window_change(
    cloud,
    channel,
    model,
    limit,
):
    for _ in range(limit):
        with SessionLocal() as db:
            reserve(db, channel)
            db.commit()
    # Mimic a fresh worker/connection pool against the same disposable DB file.
    replacement_engine = create_engine(engine.url)
    try:
        with Session(replacement_engine) as db:
            key = cumulative_key(channel)
            row = db.get(model, key)
            assert row.count == limit and row.expires_at == datetime(9999, 1, 1)
            # The actual sender's expired-bucket cleanup cannot delete this audit row.
            db.execute(
                delete(model).where(
                    model.expires_at
                    < datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=30)
                )
            )
            db.commit()
            assert db.get(model, key).count == limit
            now = datetime.now(timezone.utc)
            cloud.setattr(
                settings, "staging_auth_pilot_started_at", (now - timedelta(seconds=1)).isoformat()
            )
            cloud.setattr(
                settings, "staging_auth_pilot_expires_at", (now + timedelta(hours=2)).isoformat()
            )
            cloud.setattr(settings, "staging_auth_source_sha256", "d" * 64)
            cloud.setenv("LENSFLOW_SOURCE_SHA256", "d" * 64)
            with pytest.raises(AppException) as error:
                reserve(db, channel)
            assert error.value.code == "AUTH_PILOT_BUDGET_EXHAUSTED"
    finally:
        replacement_engine.dispose()


def test_cloud_zero_phone_exchange_is_a_real_zero_not_unlimited(cloud):
    with SessionLocal() as db, pytest.raises(AppException) as error:
        reserve(db, "wechat-phone")
    assert error.value.code == "AUTH_PILOT_BUDGET_EXHAUSTED"


def test_cloud_failed_send_is_not_refunded_or_retried(cloud):
    calls = []

    def uncertain(*_args):
        calls.append("one synthetic send")
        raise aliyun_sms.SmsDeliveryError(uncertain=True)

    cloud.setattr(aliyun_sms, "send_code", uncertain)
    with SessionLocal() as db, pytest.raises(AppException) as error:
        sms_auth.request_code(db, PHONE, "login", "127.0.0.1", device="synthetic-device")
    assert error.value.code == "SMS_SEND_UNCERTAIN"
    assert len(calls) == 1
    with SessionLocal() as db:
        assert db.get(SmsRateBucket, cumulative_key("sms")).count == 1


@pytest.mark.parametrize("legacy", ["m2r2-0123456789abcdef", "roadshow-0123456789abcdef"])
def test_legacy_pilots_cannot_inherit_cloud_authority(cloud, legacy):
    cloud.setattr(settings, "staging_auth_pilot_id", legacy)
    with pytest.raises(RuntimeError, match="old pilot"):
        auth_pilot.validate(settings)


@pytest.mark.parametrize(
    "changes",
    [
        {"staging_auth_sms_approved": False},
        {"staging_auth_wechat_approved": False},
        {"sms_global_day_limit": 21},
        {"sms_global_minute_limit": 6},
        {"sms_phone_day_limit": 6},
        {"sms_ip_hour_limit": 11},
        {"email_enabled": True},
        {"email_smtp_password": "synthetic"},
        {"notifications_enabled": True},
        {"auth_legacy_password_enabled": True},
    ],
)
def test_cloud_staging_preserves_channel_and_rate_protections(cloud, changes):
    cloud.setattr(settings, "staging_auth_sms_approved", True)
    cloud.setattr(settings, "staging_auth_wechat_approved", True)
    for key, value in changes.items():
        cloud.setattr(settings, key, value)
    with pytest.raises(RuntimeError):
        validate_auth_staging(settings, {"LENSFLOW_SOURCE_SHA256": SOURCE})


def test_staging_password_policy_does_not_add_legacy_admin_email_exception(cloud):
    with SessionLocal() as db:
        user = User(
            name="Synthetic administrator",
            role="admin",
            phone=PHONE,
            email="legacy-admin@example.invalid",
            password_hash=hash_password("Synthetic-Password-Only"),
        )
        db.add(user)
        db.commit()
        with pytest.raises(UnauthorizedException):
            email_identity.password_user(db, user.email, "Synthetic-Password-Only")
        db.add(
            PhoneIdentity(
                phone=PHONE,
                user_id=user.id,
                verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
                verification_method="sms",
            )
        )
        db.commit()
        assert email_identity.password_user(db, PHONE, "Synthetic-Password-Only").id == user.id
        with pytest.raises(UnauthorizedException):
            email_identity.password_user(db, user.email, "Synthetic-Password-Only")
        db.add(
            EmailIdentity(
                id="e" * 32,
                email=user.email,
                user_id=user.id,
                verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )
        )
        db.commit()
        assert email_identity.password_user(db, user.email, "Synthetic-Password-Only").id == user.id


@pytest.fixture
def route_client():
    # Exercise request-time Staging admission on the isolated SQLite engine.
    # Staging PG/owner startup validation is independently tested, not simulated
    # by pretending this disposable SQLite connection is a real PG deployment.
    result = TestClient(app)
    yield result
    result.close()


def test_opted_in_existing_admin_uses_real_otp_path_without_granting_any_role(cloud, route_client):
    client = route_client
    captured = []
    cloud.setattr(aliyun_sms, "send_code", lambda *args: captured.append(args))
    with SessionLocal() as db:
        user = User(name="Existing approved admin", role="admin", phone=PHONE, password_hash=None)
        db.add(user)
        db.flush()
        uid = user.id
        db.add(PhoneIdentity(phone=PHONE, user_id=uid,
                             verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
                             verification_method="trusted_migration"))
        db.commit()
    cloud.setattr(settings, "staging_auth_cloud_release_admin_user_ids", str(uid))
    sent = client.post("/api/v1/auth/sms/codes", json={"phone": PHONE, "purpose": "login"})
    assert sent.status_code == 202
    assert len(captured) == 1
    body = {"phone": PHONE, "challenge_id": sent.json()["challenge_id"], "code": captured[0][1]}
    response = client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 200
    result = response.json()
    assert result["user"]["id"] == uid and result["user"]["role"] == "admin"
    claims = decode_access_token(result["access_token"])
    assert claims["role"] == "admin" and "scope" not in claims
    headers = {"Authorization": "Bearer " + result["access_token"]}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/login", json=body).status_code == 401
    with SessionLocal() as db:
        assert db.get(User, uid).role == "admin" and db.get(User, uid).password_hash is None


@pytest.mark.parametrize("variant", [
    "default_off", "wrong_user", "multiple_ids", "not_admin", "inactive", "missing_identity",
    "wrong_owner", "wrong_phone", "unverified", "fixture_source", "old_pilot", "expired",
    "source_changed",
])
def test_admin_bootstrap_never_broadens_ordinary_staging_sms(cloud, variant):
    user = SimpleNamespace(id=23, role="admin", phone=PHONE, is_active=True)
    identity = SimpleNamespace(user_id=23, phone=PHONE,
        verified_at=datetime.now(timezone.utc).replace(tzinfo=None), verification_method="sms")
    cloud.setattr(settings, "staging_auth_cloud_release_admin_user_ids", "23")
    if variant == "default_off":
        cloud.setattr(settings, "staging_auth_cloud_release_admin_user_ids", "")
    elif variant == "wrong_user":
        user.id = 24
    elif variant == "multiple_ids":
        cloud.setattr(settings, "staging_auth_cloud_release_admin_user_ids", "23,24")
    elif variant == "not_admin":
        user.role = "client"
    elif variant == "inactive":
        user.is_active = False
    elif variant == "missing_identity":
        identity = None
    elif variant == "wrong_owner":
        identity.user_id = 24
    elif variant == "wrong_phone":
        identity.phone = SECOND
    elif variant == "unverified":
        identity.verified_at = None
    elif variant == "fixture_source":
        identity.verification_method = "controlled_fixture"
    elif variant == "old_pilot":
        cloud.setattr(settings, "staging_auth_pilot_id", "roadshow-0123456789abcdef")
    elif variant == "expired":
        end = datetime.now(timezone.utc) - timedelta(minutes=1)
        cloud.setattr(
            settings, "staging_auth_pilot_started_at", (end-timedelta(hours=1)).isoformat()
        )
        cloud.setattr(settings, "staging_auth_pilot_expires_at", end.isoformat())
    elif variant == "source_changed":
        cloud.setenv("LENSFLOW_SOURCE_SHA256", "d" * 64)
    with pytest.raises((AppException, RuntimeError)):
        auth_pilot.require_cloud_release_admin(settings, user, identity)
