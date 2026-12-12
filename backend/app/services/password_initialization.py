"""Authenticated NULL-only password initialization with fresh, session-bound OTP.

The existing login SMS purpose is reused internally, but an HMAC action proof
binds the dedicated send to this User, JWT and challenge. No identity/role is
created, changed or inferred from a phone supplied by the client. This is not a
password-reset endpoint and makes no claim about revoking all other sessions.
"""

import hashlib
import hmac
import math
from datetime import UTC, datetime, timedelta

from sqlalchemy import exists, update

from app.core import auth_pilot
from app.core.config import settings
from app.core.exceptions import AppException, ForbiddenException, UnauthorizedException
from app.core.security import decode_access_token, hash_password
from app.models.audit import AuditLog
from app.models.sms_auth import PhoneIdentity, SmsChallenge
from app.models.user import User
from app.schemas.password_initialization import PasswordInitializationStatus
from app.schemas.sms_auth import SmsLoginRequest
from app.services import sms_auth, sms_provider
from app.services.customer_workflow import utcnow
from app.services.phone_identity_trust import phone_identity_trusted


def _actor(db, user, token):
    payload = decode_access_token(token)
    if (
        getattr(user, "auth_scope", None) is not None
        or "scope" in payload
        or "aud" in payload
    ):
        raise ForbiddenException("客户作用域不能管理账户登录凭据")
    if not payload or payload.get("sub") != str(user.id):
        raise UnauthorizedException("请重新登录后设置密码")
    issued = payload.get("iat")
    if (
        isinstance(issued, bool)
        or not isinstance(issued, (int, float))
        or not math.isfinite(issued)
        or issued < 0
        or issued > datetime.now(UTC).timestamp() + 30
    ):
        raise UnauthorizedException("请重新登录后设置密码")
    current = db.query(User).filter(User.id == user.id).populate_existing().first()
    if current is None or not current.is_active:
        raise UnauthorizedException("请重新登录后设置密码")
    identity = db.query(PhoneIdentity).filter_by(user_id=current.id).first()
    return current, identity, datetime.fromtimestamp(issued, UTC).replace(tzinfo=None)


def _eligible(current, identity):
    if current.password_hash is not None:
        raise AppException(
            "PASSWORD_ALREADY_INITIALIZED",
            "账户已设置密码，本入口不能覆盖现有密码",
            status_code=409,
        )
    if not phone_identity_trusted(identity, app_env=settings.app_env):
        raise ForbiddenException("请先使用已验证手机号的有效账户登录")


def _proof(user_id, token, challenge_id):
    if len(settings.sms_code_pepper) < 32:
        raise AppException("SMS_NOT_CONFIGURED", "短信认证尚未启用", status_code=503)
    message = "password-init-v1\0" + "\0".join(
        (str(user_id), hashlib.sha256(token.encode()).hexdigest(), challenge_id)
    )
    return hmac.new(settings.sms_code_pepper.encode(), message.encode(), hashlib.sha256).hexdigest()


def status(db, user, token):
    current, identity, _ = _actor(db, user, token)
    trusted = phone_identity_trusted(identity, app_env=settings.app_env)
    available = False
    if trusted:
        try:
            sms_provider.require_recipient(identity.phone)
            sms_provider.require_config()
            auth_pilot.require_phone(settings, identity.phone)
            available = True
        except (AppException, RuntimeError):
            # Configuration/expiry never becomes a misleading available control.
            available = False
    return PasswordInitializationStatus(
        has_password=current.password_hash is not None,
        can_initialize=current.password_hash is None and trusted,
        sms_available=available,
        masked_phone=identity.phone[:6] + "****" + identity.phone[-4:] if trusted else None,
    )


def request_code(db, user, token, *, ip, device=None):
    current, identity, _ = _actor(db, user, token)
    _eligible(current, identity)
    try:
        result = sms_auth.request_code(
            db, identity.phone, "login", ip, device=device, account_id=current.id
        )
    except AppException as error:
        if error.code == "SMS_SEND_UNCERTAIN" and isinstance(error.detail, dict):
            # A paid send may have succeeded. Preserve the one-shot admission and
            # let this same authenticated session use the received OTP, no retry.
            cid = error.detail.get("challenge_id")
            challenge = db.get(SmsChallenge, cid) if isinstance(cid, str) else None
            if (
                challenge is not None
                and challenge.phone == identity.phone
                and challenge.purpose == "login"
                and challenge.state == "unknown"
            ):
                error.detail = {**error.detail, "action_proof": _proof(current.id, token, cid)}
        raise
    return {**result, "action_proof": _proof(current.id, token, result["challenge_id"])}


def initialize(db, user, token, request):
    current, identity, issued = _actor(db, user, token)
    _eligible(current, identity)
    if not hmac.compare_digest(
        request.action_proof, _proof(current.id, token, request.challenge_id)
    ):
        raise UnauthorizedException("本次密码设置凭证无效，请重新获取验证码")
    phone_request = SmsLoginRequest(
        phone=identity.phone, challenge_id=request.challenge_id, code=request.code
    )
    # Keep the established lock ordering: SMS challenge, then User CAS. The
    # legacy explicit link flow uses that ordering too; reversing it can deadlock.
    challenge = sms_auth.verify_challenge(db, phone_request, "login")
    now = utcnow()
    if challenge.created_at <= issued or challenge.created_at < now - timedelta(minutes=5):
        db.commit()  # Preserve the successful-verification attempt, not consumption.
        raise UnauthorizedException("请在本次登录后重新获取验证码")
    try:
        new_hash = hash_password(request.new_password)
        same_identity = exists().where(
            PhoneIdentity.user_id == User.id,
            PhoneIdentity.phone == identity.phone,
            PhoneIdentity.verification_method == identity.verification_method,
            PhoneIdentity.verified_at == identity.verified_at,
        )
        changed = db.execute(
            update(User)
            .where(
                User.id == current.id,
                User.is_active.is_(True),
                User.password_hash.is_(None),
                same_identity,
            )
            .values(password_hash=new_hash)
            .execution_options(synchronize_session=False)
        )
        if changed.rowcount != 1:
            db.commit()  # No password/challenge mutation; retain OTP attempt.
            raise AppException(
                "PASSWORD_ALREADY_INITIALIZED",
                "账户状态已变化，请重新登录核对；现有密码未被覆盖",
                status_code=409,
            )
        challenge.consumed_at = now
        db.add(AuditLog(
            user_id=current.id,
            action="auth.password_initialized",
            entity_type="user",
            entity_id=current.id,
        ))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"initialized": True}
