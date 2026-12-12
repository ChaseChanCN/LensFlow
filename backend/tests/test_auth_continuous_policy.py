"""Public-auth admission and retained historical boundaries; no provider traffic."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.core import auth_continuous, auth_pilot
from app.core.auth_staging import validate_auth_staging
from app.core.config import Settings, settings
from app.core.database import SessionLocal
from app.core.exceptions import AppException, UnauthorizedException
from app.core.staging import validate_staging
from app.models.sms_auth import SmsRateBucket
from app.models.wechat_auth import WechatRateBucket
from app.services import aliyun_sms, wechat_api
from app.services.auth_pilot import reserve

SOURCE = "a" * 64
PHONE = "+8613800138000"
NAMESPACE = "lensflow_s1_0123456789abcdef"
ENVIRONMENT = {
    "LENSFLOW_SOURCE_SHA256": SOURCE,
    "S1_NAMESPACE": NAMESPACE,
    "S1_OWNER_MARKER": "s1-owned:" + "c" * 64,
}


def configuration(**changes):
    """Pure config objects never replace the isolated application DB engine."""
    values = dict(
        app_env="staging",
        app_debug=False,
        staging_profile="auth-m2-r1",
        staging_auth_source_sha256=SOURCE,
        auth_continuous_enabled=True,
        auth_continuous_source_sha256=SOURCE,
        auth_continuous_audience="public-cn",
        auth_continuous_daily_budget="unlimited",
        auth_continuous_admin_user_ids="",
        auth_legacy_password_enabled=False,
        staging_synthetic_login_enabled=False,
        db_type="postgresql",
        db_pg_host="db",
        db_pg_name=NAMESPACE + "_app",
        db_pg_user=NAMESPACE + "_app",
        db_pg_password="d" * 64,
        jwt_secret_key="j" * 96,
        storage_type="local",
        storage_local_path="/srv/lensflow/media",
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
        sms_enabled=False,
        sms_provider="aliyun",
        sms_access_key_id="",
        sms_access_key_secret="",
        sms_security_token="",
        wechat_auth_enabled=False,
        wechat_app_secret="",
    )
    return Settings(_env_file=None, **(values | changes))


def approved_providers():
    """Synthetic credentials validate configuration without calling a sender."""
    return dict(
        sms_enabled=True,
        staging_auth_sms_approved=True,
        sms_global_day_limit=10000,
        sms_global_minute_limit=5,
        sms_phone_day_limit=5,
        sms_ip_hour_limit=10,
        sms_access_key_id="synthetic-key",
        sms_access_key_secret="synthetic-secret",
        sms_code_pepper="s" * 64,
        wechat_auth_enabled=True,
        staging_auth_wechat_approved=True,
        wechat_global_day_limit=10000,
        wechat_global_minute_limit=5,
        wechat_identity_hour_limit=5,
        wechat_app_id="wx0123456789abcdef",
        wechat_app_secret="w" * 32,
        wechat_auth_pepper="p" * 64,
    )


def expired_pilot():
    return dict(
        staging_auth_pilot_id="m2r2-0123456789abcdef",
        staging_auth_pilot_started_at="2000-01-01T00:00:00Z",
        staging_auth_pilot_expires_at="2000-01-01T01:00:00Z",
        staging_auth_pilot_phones=PHONE,
        staging_auth_pilot_openids="b" * 64,
        staging_auth_pilot_sms_limit=2,
        staging_auth_pilot_wechat_phone_limit=1,
        staging_auth_pilot_wechat_request_limit=3,
    )


@pytest.fixture(autouse=True)
def no_provider_io(monkeypatch):
    def reject(*args, **kwargs):
        pytest.fail("Policy tests must never call an external authentication provider")

    monkeypatch.setenv("LENSFLOW_SOURCE_SHA256", SOURCE)
    monkeypatch.setattr(aliyun_sms, "send_code", reject)
    for method in ("openid", "access_token", "phone"):
        monkeypatch.setattr(wechat_api.provider, method, reject)


def test_continuous_policy_defaults_are_explicitly_closed():
    defaults = Settings.model_fields
    assert defaults["auth_continuous_enabled"].default is False
    assert defaults["auth_continuous_source_sha256"].default == ""
    assert defaults["auth_continuous_audience"].default == "closed"
    assert defaults["auth_continuous_daily_budget"].default == "bounded"
    assert defaults["auth_continuous_admin_user_ids"].default == ""
    closed = configuration(auth_continuous_enabled=False)
    assert not auth_continuous.enabled(closed)
    assert not auth_continuous.has_unlimited_daily(closed)
    with pytest.raises(RuntimeError):
        auth_continuous.require_enabled(closed, ENVIRONMENT)


@pytest.mark.parametrize(
    "changes",
    [
        {"auth_continuous_enabled": False},
        {"app_env": "development"},
        {"app_env": "test"},
        {"app_env": "production"},
        {"staging_profile": "sealed-s1"},
        {"auth_continuous_audience": "closed"},
        {"auth_continuous_daily_budget": "bounded"},
        {"auth_continuous_source_sha256": ""},
        {"auth_continuous_source_sha256": "a" * 63},
        {"auth_continuous_source_sha256": "A" * 64},
        {"auth_continuous_source_sha256": "g" * 64},
        {"auth_continuous_source_sha256": SOURCE + "\n"},
        {"auth_continuous_source_sha256": "b" * 64},
        {"staging_auth_source_sha256": "b" * 64},
    ],
)
def test_partial_or_different_public_policy_is_refused(changes):
    with pytest.raises(RuntimeError, match="explicit reviewed public policy"):
        auth_continuous.require_enabled(configuration(**changes), ENVIRONMENT)


@pytest.mark.parametrize("source", [None, "", "b" * 64, SOURCE + "\n"])
def test_runtime_source_must_match_both_reviewed_sources(source):
    env = {} if source is None else {"LENSFLOW_SOURCE_SHA256": source}
    with pytest.raises(RuntimeError, match="explicit reviewed public policy"):
        auth_continuous.require_enabled(configuration(), env)


def test_valid_policy_has_no_expiry_and_describes_public_operation():
    configured = configuration(**approved_providers(), **expired_pilot())
    assert auth_continuous.has_unlimited_daily(configured)
    assert auth_pilot.require_window(configured) is None
    report = validate_staging(configured, ENVIRONMENT)
    assert report["externalChannels"] == "continuous-auth-only"
    assert report["authProfile"]["continuousAuth"] is True
    assert report["authProfile"]["audience"] == "public-cn"
    assert report["authProfile"]["dailyFeeBudget"] == "unlimited"
    assert report["authProfile"]["pilotWindowApplied"] is False
    assert report["authProfile"]["deploymentAuthorized"] is False


def test_expired_or_incomplete_pilot_cannot_enable_public_mode_by_itself():
    bounded = approved_providers() | {
        "sms_global_day_limit": 20,
        "wechat_global_day_limit": 20,
    }
    configured = configuration(
        auth_continuous_enabled=False, **bounded, **expired_pilot()
    )
    report = validate_auth_staging(configured, ENVIRONMENT)
    assert report["continuousAuth"] is False
    assert report["dailyFeeBudget"] == "bounded-pilot"
    assert report["pilotWindowApplied"] is True
    with pytest.raises(AppException) as error:
        auth_pilot.require_window(configured)
    assert error.value.code == "AUTH_PILOT_CLOSED"
    configured.staging_auth_pilot_id = ""
    with pytest.raises(RuntimeError, match="immutable ID"):
        validate_auth_staging(configured, ENVIRONMENT)
    configured.auth_continuous_enabled = True
    configured.auth_continuous_daily_budget = "bounded"
    with pytest.raises(RuntimeError, match="explicit reviewed public policy"):
        validate_auth_staging(configured, ENVIRONMENT)


@pytest.mark.parametrize(
    "changes",
    [
        {"notifications_enabled": True},
        {"bark_device_key": "synthetic-secret"},
        {"wechat_work_webhook_url": "https://example.invalid/hook"},
        {"obs_ak": "synthetic-key"},
        {"obs_sk": "synthetic-secret"},
        {"obs_bucket": "another-project"},
        {"email_enabled": True},
        {"email_smtp_username": "synthetic-user"},
        {"email_smtp_password": "synthetic-secret"},
        {"auth_legacy_password_enabled": True},
        {"staging_synthetic_login_enabled": True},
        {"sms_provider": "mock"},
        {"cors_origins": "https://another-project.invalid"},
    ],
)
def test_public_mode_preserves_unrelated_channel_and_legacy_restrictions(changes):
    with pytest.raises(RuntimeError):
        validate_auth_staging(configuration(**changes), ENVIRONMENT)


@pytest.mark.parametrize(
    "changes",
    [
        {"staging_auth_sms_approved": False},
        {"staging_auth_wechat_approved": False},
        {"sms_global_minute_limit": 6},
        {"sms_phone_day_limit": 6},
        {"sms_ip_hour_limit": 11},
        {"wechat_global_minute_limit": 6},
        {"wechat_identity_hour_limit": 6},
        {"sms_access_key_id": ""},
        {"sms_code_pepper": "too-short"},
        {"wechat_app_secret": "too-short"},
    ],
)
def test_public_mode_preserves_provider_approval_and_abuse_configuration(changes):
    configured = configuration(**(approved_providers() | changes))
    with pytest.raises(RuntimeError):
        validate_auth_staging(configured, ENVIRONMENT)


@pytest.mark.parametrize(
    "changes",
    [
        {"db_type": "sqlite"},
        {"db_pg_host": "another-project.invalid"},
        {"db_pg_name": "development"},
        {"db_pg_user": "postgres"},
        {"storage_local_path": "../customer-photos"},
        {"app_debug": True},
    ],
)
def test_public_mode_keeps_owned_database_and_storage_guards(changes):
    with pytest.raises(RuntimeError):
        validate_staging(configuration(**changes), ENVIRONMENT)


@pytest.mark.parametrize(
    "changes", [{"S1_NAMESPACE": "other"}, {"S1_OWNER_MARKER": "wrong"}]
)
def test_public_mode_keeps_explicit_resource_ownership(changes):
    with pytest.raises(RuntimeError, match="ownership marker"):
        validate_staging(configuration(), ENVIRONMENT | changes)


@pytest.mark.parametrize("prefix", range(3, 10))
@pytest.mark.parametrize("canonical", [True, False])
def test_any_mainland_phone_can_request_phone_and_business_admission(prefix, canonical):
    phone = f"1{prefix}000123456"
    if canonical:
        phone = "+86" + phone
    configured = configuration(**expired_pilot())
    auth_pilot.require_phone(configured, phone)
    auth_pilot.require_business(configured, phone)


@pytest.mark.parametrize(
    "phone",
    [None, 13800138000, "", "+85213800138000", "+12125551234", "+8612800138000",
     "+861380013800", "+86138001380000", "+86 13800138000", "13800138000\n",
     "+861380013800０", "008613800138000"],
)
def test_non_mainland_or_noncanonical_internal_phone_is_rejected(phone):
    with pytest.raises(AppException) as error:
        auth_pilot.require_business(configuration(), phone)
    assert error.value.code == "INVALID_PHONE"
    assert error.value.status_code == 422


def test_public_customer_registration_cannot_choose_business_or_admin_role():
    configured = configuration()
    auth_pilot.require_client(configured, "client")
    for role in ("photographer", "company_admin", "admin", "CLIENT", None):
        with pytest.raises(AppException) as error:
            auth_pilot.require_client(configured, role)
        assert error.value.code == "AUTH_ROLE_RESTRICTED"
    auth_pilot.require_openid(configured, "new-public-wechat-subject")


@pytest.mark.parametrize(
    "approved", ["0", "-1", "01", "+5", " 5", "5 ", "5,6", "2147483648", "５"]
)
def test_administrator_opt_in_requires_one_canonical_existing_id(approved):
    with pytest.raises(RuntimeError, match="one explicit existing administrator"):
        auth_continuous.require_enabled(
            configuration(auth_continuous_admin_user_ids=approved), ENVIRONMENT
        )


def administrator(**changes):
    return SimpleNamespace(**(dict(id=5, role="admin", is_active=True, phone=PHONE) | changes))


def trusted_identity(**changes):
    values = dict(
        user_id=5, phone=PHONE, verified_at=datetime(2026, 11, 1), verification_method="sms"
    )
    return SimpleNamespace(**(values | changes))


@pytest.mark.parametrize("method", ["sms", "wechat_phone", "trusted_migration"])
def test_only_opted_in_existing_administrator_with_matching_trusted_phone_is_admitted(method):
    configured = configuration(auth_continuous_admin_user_ids="5")
    user = administrator()
    identity = trusted_identity(verification_method=method)
    before_user, before_identity = vars(user).copy(), vars(identity).copy()
    auth_continuous.require_administrator(configured, user, identity)
    assert vars(user) == before_user
    assert vars(identity) == before_identity


@pytest.mark.parametrize(
    "user_changes,identity_changes,approved",
    [
        ({}, {}, ""),
        ({}, {}, "6"),
        ({"role": "client"}, {}, "5"),
        ({"role": "photographer"}, {}, "5"),
        ({"is_active": False}, {}, "5"),
        ({"id": "5"}, {}, "5"),
        ({"id": True}, {"user_id": True}, "1"),
        ({}, {"user_id": 6}, "5"),
        ({}, {"phone": "+8613900139000"}, "5"),
        ({}, {"verified_at": None}, "5"),
        ({}, {"verification_method": "controlled_fixture"}, "5"),
        ({}, {"verification_method": "unknown"}, "5"),
    ],
)
def test_admin_policy_never_promotes_relinks_or_admits_untrusted_identity(
    user_changes, identity_changes, approved
):
    user = administrator(**user_changes)
    identity = trusted_identity(**identity_changes)
    before_user, before_identity = vars(user).copy(), vars(identity).copy()
    with pytest.raises(UnauthorizedException):
        auth_continuous.require_administrator(
            configuration(auth_continuous_admin_user_ids=approved), user, identity
        )
    assert vars(user) == before_user
    assert vars(identity) == before_identity


def test_admin_identity_is_required_and_mainland_phone_rule_still_applies():
    configured = configuration(auth_continuous_admin_user_ids="5")
    with pytest.raises(UnauthorizedException):
        auth_continuous.require_administrator(configured, administrator(), None)
    with pytest.raises(AppException) as error:
        auth_continuous.require_administrator(
            configured, administrator(phone="+12125551234"), trusted_identity(phone="+12125551234")
        )
    assert error.value.code == "INVALID_PHONE"


def bucket_snapshot(db):
    return {
        model.__tablename__: [
            (row.key, row.count, row.expires_at)
            for row in db.query(model).order_by(model.key).all()
        ]
        for model in (SmsRateBucket, WechatRateBucket)
    }


def test_continuous_reservations_preserve_historical_counters_across_sessions(monkeypatch):
    now = datetime.now(timezone.utc)
    historical = expired_pilot() | {
        "app_env": "staging",
        "staging_profile": "auth-m2-r1",
        "auth_continuous_enabled": False,
        "sms_enabled": True,
        "wechat_auth_enabled": True,
        "sms_code_pepper": "s" * 64,
        "wechat_auth_pepper": "w" * 64,
        "staging_auth_pilot_started_at": (now - timedelta(minutes=1)).isoformat(),
        "staging_auth_pilot_expires_at": (now + timedelta(hours=1)).isoformat(),
    }
    for key, value in historical.items():
        monkeypatch.setattr(settings, key, value)
    channels = ("sms", "wechat-request", "wechat-phone")
    for channel in channels:
        with SessionLocal() as db:
            reserve(db, channel)
            db.commit()
    with SessionLocal() as db:
        before = bucket_snapshot(db)
    assert sum(len(rows) for rows in before.values()) == 3
    assert all(row[1] == 1 for rows in before.values() for row in rows)

    public = dict(
        auth_continuous_enabled=True,
        auth_continuous_source_sha256=SOURCE,
        staging_auth_source_sha256=SOURCE,
        auth_continuous_audience="public-cn",
        auth_continuous_daily_budget="unlimited",
        auth_continuous_admin_user_ids="",
        **expired_pilot(),
    )
    for key, value in public.items():
        monkeypatch.setattr(settings, key, value)
    # Fresh sessions exceed every old cumulative allowance without resetting,
    # incrementing, or creating an alternative historical reservation row.
    for _ in range(8):
        with SessionLocal() as db:
            for channel in channels:
                reserve(db, channel)
            db.commit()
    with SessionLocal() as db:
        assert bucket_snapshot(db) == before

    monkeypatch.setattr(settings, "auth_continuous_enabled", False)
    with SessionLocal() as db, pytest.raises(AppException) as error:
        reserve(db, "sms")
    assert error.value.code == "AUTH_PILOT_CLOSED"
    with SessionLocal() as db:
        assert bucket_snapshot(db) == before
