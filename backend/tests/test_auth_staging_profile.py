"""Pure release-profile admission; no remote writes or provider traffic."""

import pytest

from app.core.auth_staging import validate_auth_staging
from app.core.config import Settings

SOURCE = "a" * 64


def pilot():
    return dict(
        staging_auth_pilot_id="m2r2-0123456789abcdef",
        staging_auth_pilot_started_at="2026-11-02T00:00:00Z",
        staging_auth_pilot_expires_at="2026-11-02T04:00:00Z",
        staging_auth_pilot_phones="+8613800138000",
        staging_auth_pilot_openids="a" * 64,
        staging_auth_pilot_sms_limit=4,
        staging_auth_pilot_wechat_phone_limit=2,
        staging_auth_pilot_wechat_request_limit=20,
    )


def configuration(**changes):
    values = dict(
        app_env="staging",
        app_debug=False,
        staging_profile="auth-m2-r1",
        staging_auth_source_sha256=SOURCE,
        notifications_enabled=False,
        auth_legacy_password_enabled=False,
        staging_synthetic_login_enabled=False,
        cors_origins="",
        sms_enabled=False,
        wechat_auth_enabled=False,
    )
    return Settings(_env_file=None, **(values | changes))


def test_closed_providers_and_trusted_account_passwords_are_default():
    result = validate_auth_staging(configuration(), {"LENSFLOW_SOURCE_SHA256": SOURCE})
    assert result["passwordCompatibility"] == "trusted-phone-account-password"
    assert result["passwordIdentifiers"] == ["phone", "verified-email"]
    assert not result["smsEnabled"] and not result["wechatEnabled"]
    assert not result["deploymentAuthorized"]


@pytest.mark.parametrize(
    "changes",
    [
        {"sms_provider": "mock"},
        {"auth_legacy_password_enabled": True},
        {"staging_synthetic_login_enabled": True},
        {"sms_enabled": True},
        {"wechat_auth_enabled": True},
        {"sms_access_key_id": "not-loaded-when-disabled"},
        {"wechat_app_secret": "not-loaded-when-disabled"},
        {"cors_origins": "https://another-project.invalid"},
    ],
)
def test_unapproved_channels_or_public_compatibility_are_rejected(changes):
    with pytest.raises(RuntimeError):
        validate_auth_staging(configuration(**changes), {"LENSFLOW_SOURCE_SHA256": SOURCE})


def test_source_identity_is_required():
    with pytest.raises(RuntimeError, match="source identity"):
        validate_auth_staging(configuration(), {"LENSFLOW_SOURCE_SHA256": "b" * 64})


def test_explicit_bounded_sms_approval_validates_without_sending():
    settings = configuration(
        sms_enabled=True,
        staging_auth_sms_approved=True,
        sms_global_day_limit=20,
        sms_global_minute_limit=5,
        sms_phone_day_limit=5,
        sms_ip_hour_limit=10,
        sms_access_key_id="synthetic",
        sms_access_key_secret="synthetic",
        sms_code_pepper="p" * 64,
        **pilot(),
    )
    assert validate_auth_staging(settings, {"LENSFLOW_SOURCE_SHA256": SOURCE})["smsEnabled"]
    settings.sms_global_day_limit = 21
    with pytest.raises(RuntimeError, match="bounded pilot quotas"):
        validate_auth_staging(settings, {"LENSFLOW_SOURCE_SHA256": SOURCE})


def test_explicit_bounded_wechat_approval_validates_without_exchange():
    settings = configuration(
        wechat_auth_enabled=True,
        staging_auth_wechat_approved=True,
        wechat_global_day_limit=20,
        wechat_global_minute_limit=5,
        wechat_identity_hour_limit=5,
        wechat_app_id="wx0123456789abcdef",
        wechat_app_secret="s" * 32,
        wechat_auth_pepper="p" * 64,
        **pilot(),
    )
    assert validate_auth_staging(settings, {"LENSFLOW_SOURCE_SHA256": SOURCE})["wechatEnabled"]


def test_new_profile_still_requires_existing_database_and_owner_guard():
    from app.core.staging import validate_staging
    from tests.test_staging_security import config

    ns = "lensflow_s1_0123456789abcdef"
    env = {
        "S1_NAMESPACE": ns,
        "S1_OWNER_MARKER": "s1-owned:" + "c" * 64,
        "LENSFLOW_SOURCE_SHA256": SOURCE,
    }
    settings = config(staging_profile="auth-m2-r1", staging_auth_source_sha256=SOURCE)
    assert (
        validate_staging(settings, env)["authProfile"]["passwordCompatibility"]
        == "trusted-phone-account-password"
    )
    settings.db_pg_name = "another_database"
    with pytest.raises(RuntimeError, match="dedicated PostgreSQL"):
        validate_staging(settings, env)
