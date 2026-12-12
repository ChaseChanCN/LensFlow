"""Additional public-Staging admission, not an alternate authentication system.

The release operator supplies an immutable pilot ID/window and private allowlists.
Existing database quota tables hold cumulative reservations across worker restarts.
Expiry closes provider/login admission while /auth/me and logout remain available.
"""

import hashlib
import os
import re
from datetime import datetime, timedelta, timezone

from app.core.exceptions import AppException, UnauthorizedException


def applies(settings):
    return settings.app_env == "staging" and settings.staging_profile == "auth-m2-r1"


def values(value):
    return {part.strip() for part in value.split(",") if part.strip()}


def timestamp(value):
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.utcoffset() != timedelta(0):
            raise ValueError
        return result.astimezone(timezone.utc)
    except (ValueError, AttributeError):
        raise RuntimeError("Auth pilot requires absolute UTC timestamps") from None


def cloud_release(settings):
    return re.fullmatch(r"cloudrelease-[a-f0-9]{16}", settings.staging_auth_pilot_id) is not None


def canonical_cloud_phones(raw):
    parts = [part.strip() for part in raw.split(",")]
    if (
        len(parts) != 3
        or len(set(parts)) != 3
        or any(not re.fullmatch(r"\+861[3-9][0-9]{9}", part) for part in parts)
    ):
        raise RuntimeError(
            "Cloud release requires exactly three private canonical +86 participants"
        )
    return set(parts)


def validate_cloud_release(settings, environ):
    if not applies(settings) or not settings.staging_auth_cloud_release_enabled:
        raise RuntimeError(
            "Cloud release authentication requires its explicit default-off approval"
        )
    expected = settings.staging_auth_source_sha256
    if (
        not re.fullmatch(r"[a-f0-9]{64}", expected)
        or environ.get("LENSFLOW_SOURCE_SHA256") != expected
    ):
        raise RuntimeError("Cloud release requires the exact reviewed source identity")
    phones = canonical_cloud_phones(settings.staging_auth_pilot_phones)
    business = canonical_cloud_phones(settings.staging_auth_cloud_release_business_phones)
    if business != phones or settings.staging_auth_roadshow_business_phones:
        raise RuntimeError("Cloud release requires its exact independent B participant scope")
    if settings.sms_provider != "aliyun":
        raise RuntimeError("Cloud release forbids Mock SMS")
    if settings.sms_enabled and canonical_cloud_phones(settings.sms_real_send_allowlist) != phones:
        raise RuntimeError(
            "Cloud release SMS sender allowlist must match its approved participants"
        )
    administrator = settings.staging_auth_cloud_release_admin_user_ids
    if administrator and (
        not re.fullmatch(r"[1-9][0-9]{0,9}", administrator)
        or int(administrator) > 2**31 - 1
    ):
        raise RuntimeError("Cloud release permits at most one explicit positive administrator ID")


def validate(settings, environ=None):
    is_cloud = cloud_release(settings)
    if not re.fullmatch(
        r"(?:m2r2|roadshow|cloudrelease)-[a-f0-9]{16}", settings.staging_auth_pilot_id
    ):
        raise RuntimeError("Auth pilot requires a reviewed immutable ID")
    if is_cloud:
        validate_cloud_release(settings, os.environ if environ is None else environ)
    elif (
        settings.staging_auth_cloud_release_enabled
        or settings.staging_auth_cloud_release_business_phones
        or settings.staging_auth_cloud_release_admin_user_ids
    ):
        raise RuntimeError("An old pilot cannot acquire Cloud release authentication approval")
    start = timestamp(settings.staging_auth_pilot_started_at)
    end = timestamp(settings.staging_auth_pilot_expires_at)
    if not timedelta(0) < end - start <= timedelta(hours=4):
        raise RuntimeError("Auth pilot window must be at most four hours")
    phones = values(settings.staging_auth_pilot_phones)
    if not is_cloud and (
        not 1 <= len(phones) <= 2 or any(not re.fullmatch(r"\+861[3-9]\d{9}", p) for p in phones)
    ):
        raise RuntimeError("Auth pilot requires one or two private +86 participants")
    business = values(settings.staging_auth_roadshow_business_phones)
    if settings.staging_auth_pilot_id.startswith("roadshow-"):
        if not business or not business < phones:
            raise RuntimeError("Roadshow requires distinct approved B and C phone scopes")
    elif business:
        raise RuntimeError("An old M2-R2 pilot cannot acquire business participants")
    if settings.sms_enabled and not 1 <= settings.staging_auth_pilot_sms_limit <= 6:
        raise RuntimeError("Auth pilot requires a cumulative SMS budget")
    if settings.wechat_auth_enabled:
        ids = values(settings.staging_auth_pilot_openids)
        if not 1 <= len(ids) <= 2 or any(not re.fullmatch(r"[a-f0-9]{64}", p) for p in ids):
            raise RuntimeError("Auth pilot requires independently confirmed WeChat subjects")
        # Returning bound customers need wx.login only. A fresh Roadshow grant
        # can explicitly reserve ZERO paid phone exchanges; M2-R2 is unchanged.
        phone_minimum = (
            0 if is_cloud or settings.staging_auth_pilot_id.startswith("roadshow-") else 1
        )
        if not phone_minimum <= settings.staging_auth_pilot_wechat_phone_limit <= 4:
            raise RuntimeError("Auth pilot requires a cumulative WeChat phone budget")
        if not 1 <= settings.staging_auth_pilot_wechat_request_limit <= 30:
            raise RuntimeError("Auth pilot requires a cumulative WeChat request budget")
    return end


def require_window(settings):
    from app.core import auth_continuous

    if auth_continuous.enabled(settings):
        auth_continuous.require_enabled(settings)
        return None
    if not applies(settings):
        return None
    end = validate(settings)
    now = datetime.now(timezone.utc)
    if not timestamp(settings.staging_auth_pilot_started_at) <= now < end:
        raise AppException("AUTH_PILOT_CLOSED", "本轮平台联调已关闭，请联系支持", status_code=503)
    return end.replace(tzinfo=None)  # Existing quota models use naive UTC timestamps.


def require_phone(settings, phone):
    from app.core import auth_continuous

    if auth_continuous.enabled(settings):
        auth_continuous.require_phone(settings, phone)
        return
    if require_window(settings) and phone not in values(settings.staging_auth_pilot_phones):
        raise AppException("AUTH_PILOT_RESTRICTED", "当前认证仅向获准联调身份开放", status_code=403)


def subject_digest(appid, openid):
    # Separate from persistent identity HMACs: no existing identity pepper is rotated
    # or exported to enroll a pilot participant. Raw OpenID stays provider-private.
    return hashlib.sha256((appid + "\0" + openid).encode()).hexdigest()


def require_openid(settings, openid):
    from app.core import auth_continuous

    if auth_continuous.enabled(settings):
        auth_continuous.require_enabled(settings)
        return
    digest = subject_digest(settings.wechat_app_id, openid)
    if require_window(settings) and digest not in values(settings.staging_auth_pilot_openids):
        raise AppException("AUTH_PILOT_RESTRICTED", "当前认证仅向获准联调身份开放", status_code=403)


def require_client(settings, role):
    from app.core import auth_continuous

    if auth_continuous.enabled(settings):
        auth_continuous.require_enabled(settings)
        if role != "client":
            raise AppException(
                "AUTH_ROLE_RESTRICTED", "客户注册仅允许普通客户身份", status_code=403
            )
        return
    if require_window(settings) and role != "client":
        raise AppException("AUTH_PILOT_RESTRICTED", "本轮联调只允许普通客户身份", status_code=403)


def require_business(settings, phone):
    """Fresh bounded grant, explicit B allowlist; no old C-only grant conversion."""
    from app.core import auth_continuous

    if auth_continuous.enabled(settings):
        auth_continuous.require_phone(settings, phone)
        return
    require_phone(settings, phone)
    approved = (
        cloud_release(settings)
        and phone in values(settings.staging_auth_cloud_release_business_phones)
    ) or (
        settings.staging_auth_pilot_id.startswith("roadshow-")
        and phone in values(settings.staging_auth_roadshow_business_phones)
    )
    if applies(settings) and not approved:
        raise AppException(
            "AUTH_PILOT_RESTRICTED", "企业认证需要独立获准的路演身份", status_code=403
        )


def require_cloud_release_admin(settings, user, identity):
    """Default-closed SMS bootstrap for one explicitly reviewed existing admin.

    This authenticates an existing role; it never creates, promotes or links a
    User. The caller must already have verified a fresh real login OTP. Every
    admission rechecks the source-bound, finite Cloud window and B allowlist.
    """
    approved = settings.staging_auth_cloud_release_admin_user_ids
    if (
        not applies(settings)
        or not cloud_release(settings)
        or not settings.staging_auth_cloud_release_enabled
        or not re.fullmatch(r"[1-9][0-9]{0,9}", approved)
        or int(approved) > 2**31 - 1
        or not settings.sms_enabled
        or settings.sms_provider != "aliyun"
        or not settings.staging_auth_sms_approved
    ):
        raise UnauthorizedException("平台管理员不使用普通短信登录流程")
    require_window(settings)
    if (
        getattr(user, "role", None) != "admin"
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
    require_business(settings, identity.phone)
