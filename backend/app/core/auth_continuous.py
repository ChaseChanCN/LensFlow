"""Explicit public authentication policy, independent from historical pilots.

This policy has no artificial expiry or whole-site daily paid-call allowance.
Ordinary phone/IP/device/minute throttles, one-use proofs, identity checks and
owned Staging protections remain active. Validation never authorizes deployment.
"""

import os
import re

from app.core.exceptions import AppException, UnauthorizedException


def enabled(settings):
    return getattr(settings, "auth_continuous_enabled", False) is True


def require_enabled(settings, environ=None):
    env = os.environ if environ is None else environ
    source = getattr(settings, "auth_continuous_source_sha256", "")
    if (
        not enabled(settings)
        or settings.app_env != "staging"
        or settings.staging_profile != "auth-m2-r1"
        or settings.auth_continuous_audience != "public-cn"
        or settings.auth_continuous_daily_budget != "unlimited"
        or not re.fullmatch(r"[a-f0-9]{64}", source)
        or settings.staging_auth_source_sha256 != source
        or env.get("LENSFLOW_SOURCE_SHA256") != source
    ):
        raise RuntimeError("Continuous authentication requires its explicit reviewed public policy")
    administrator = settings.auth_continuous_admin_user_ids
    if administrator and (
        not re.fullmatch(r"[1-9][0-9]{0,9}", administrator)
        or int(administrator) > 2**31 - 1
    ):
        raise RuntimeError("Continuous authentication permits one explicit existing administrator")


def has_unlimited_daily(settings):
    if not enabled(settings):
        return False
    require_enabled(settings)
    return True


def require_phone(settings, phone):
    require_enabled(settings)
    # API schemas canonicalize +86. The second paid-provider check also accepts
    # its existing internal national form, never another country or prefix.
    if not isinstance(phone, str) or not re.fullmatch(r"(?:\+86)?1[3-9][0-9]{9}", phone):
        raise AppException("INVALID_PHONE", "仅支持中国大陆 +86 手机号", status_code=422)


def require_administrator(settings, user, identity):
    require_enabled(settings)
    approved = settings.auth_continuous_admin_user_ids
    if (
        not approved
        or getattr(user, "role", None) != "admin"
        or type(getattr(user, "id", None)) is not int
        or user.id != int(approved)
        or not getattr(user, "is_active", False)
        or identity is None
        or identity.user_id != user.id
        or identity.phone != user.phone
        or identity.verified_at is None
        or identity.verification_method not in {"sms", "wechat_phone", "trusted_migration"}
    ):
        raise UnauthorizedException("管理员短信身份未获准，请使用已有登录方式")
    require_phone(settings, identity.phone)
