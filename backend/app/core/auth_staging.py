"""Explicit bounded M2 Staging policy, preserving the original sealed S1 default.

Configuration validation is not deployment authorization. The release operator
must separately approve any image/config/migration change and paid provider use.
"""

import re

from app.core import auth_continuous, auth_pilot


def validate_auth_staging(settings, environ):
    expected = settings.staging_auth_source_sha256
    if (
        not re.fullmatch(r"[a-f0-9]{64}", expected)
        or environ.get("LENSFLOW_SOURCE_SHA256") != expected
    ):
        raise RuntimeError("Auth Staging requires the exact reviewed source identity")
    continuous = auth_continuous.enabled(settings)
    if continuous:
        auth_continuous.require_enabled(settings, environ)
    if settings.auth_legacy_password_enabled or settings.staging_synthetic_login_enabled:
        raise RuntimeError("Auth Staging requires verified phone-account password authentication")
    if (
        settings.notifications_enabled
        or settings.bark_device_key
        or settings.wechat_work_webhook_url
        or settings.obs_ak
        or settings.obs_sk
        or settings.obs_bucket
        or settings.email_enabled
        or settings.email_smtp_username
        or settings.email_smtp_password
    ):
        raise RuntimeError("Auth Staging must preserve unrelated external-channel restrictions")
    if settings.cors_origin_list not in ([], ["https://lensflow.icu"]):
        raise RuntimeError("Auth Staging origin is not approved")
    if settings.sms_provider != "aliyun":
        raise RuntimeError("Mock SMS is forbidden in public Staging")
    if not continuous and (
        settings.sms_enabled
        or settings.wechat_auth_enabled
        or settings.staging_auth_cloud_release_enabled
        or settings.staging_auth_cloud_release_business_phones
        or settings.staging_auth_cloud_release_admin_user_ids
        or auth_pilot.cloud_release(settings)
    ):
        auth_pilot.validate(settings, environ)
    if settings.sms_enabled:
        if (
            not settings.staging_auth_sms_approved
            or (not continuous and settings.sms_global_day_limit > 20)
            or settings.sms_global_minute_limit > 5
            or settings.sms_phone_day_limit > 5
            or settings.sms_ip_hour_limit > 10
        ):
            raise RuntimeError("Paid SMS requires separate approval and bounded pilot quotas")
        if (
            not settings.sms_access_key_id
            or not settings.sms_access_key_secret
            or len(settings.sms_code_pepper) < 32
            or not settings.sms_sign_name
            or not settings.sms_login_template_code
            or not settings.sms_register_template_code
            or (
                settings.sms_login_template_code == "SMS_512641429"
                and settings.sms_code_ttl_seconds > 300
            )
        ):
            raise RuntimeError("Approved SMS configuration is incomplete")
    elif (
        settings.sms_access_key_id or settings.sms_access_key_secret or settings.sms_security_token
    ):
        raise RuntimeError("Disabled SMS must not load provider credentials")
    if settings.wechat_auth_enabled:
        if (
            not settings.staging_auth_wechat_approved
            or (not continuous and settings.wechat_global_day_limit > 20)
            or settings.wechat_global_minute_limit > 5
            or settings.wechat_identity_hour_limit > 5
        ):
            raise RuntimeError(
                "WeChat exchange requires separate approval and bounded pilot quotas"
            )
        if (
            not re.fullmatch(r"wx[a-fA-F0-9]{16}", settings.wechat_app_id)
            or len(settings.wechat_app_secret) < 16
            or len(settings.wechat_auth_pepper) < 32
        ):
            raise RuntimeError("Approved WeChat configuration is incomplete")
    elif settings.wechat_app_secret:
        raise RuntimeError("Disabled WeChat must not load the AppSecret")
    return {
        "profile": "auth-m2-r1",
        "passwordCompatibility": "trusted-phone-account-password",
        "passwordIdentifiers": ["phone", "verified-email"],
        "smsEnabled": settings.sms_enabled,
        "wechatEnabled": settings.wechat_auth_enabled,
        "continuousAuth": continuous,
        "audience": "public-cn" if continuous else "approved-pilot-participants",
        "dailyFeeBudget": "unlimited" if continuous else "bounded-pilot",
        "pilotWindowApplied": not continuous,
        "deploymentAuthorized": False,
    }
