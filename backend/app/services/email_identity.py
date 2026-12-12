"""Explicit, reauthenticated email binding for an existing phone-created account."""

import hashlib
import hmac
import secrets
import time
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import delete, func, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.exceptions import AppException, UnauthorizedException
from app.core.security import verify_password
from app.models.audit import AuditLog
from app.models.email_identity import (
    EmailIdentity,
    EmailRateBucket,
    EmailVerificationChallenge,
)
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.schemas.email_identity import EmailBindingStatus
from app.services import email_provider
from app.services.customer_workflow import utcnow
from app.services.phone_identity_trust import phone_identity_trusted


def normalized_email(value: str) -> str:
    return value.strip().casefold()


def _digest(value: str) -> str:
    return hmac.new(
        settings.jwt_secret_key.encode(), ("email-security\0" + value).encode(), hashlib.sha256
    ).hexdigest()


def _code_digest(challenge_id: str, user_id: int, email: str, code: str) -> str:
    return hmac.new(
        getattr(settings, "email_code_pepper", "").encode(),
        ("email-bind\0" + "\0".join((challenge_id, str(user_id), email, code))).encode(),
        hashlib.sha256,
    ).hexdigest()


def _quota(db, scope: str, subject: str, seconds: int, limit: int):
    current = utcnow()
    slot = int(time.time()) // seconds
    key = _digest(f"quota\0{scope}\0{subject}\0{slot}")
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    db.execute(
        insert(EmailRateBucket)
        .values(key=key, count=0, expires_at=current + timedelta(seconds=seconds * 2))
        .on_conflict_do_nothing(index_elements=["key"])
    )
    result = db.execute(
        update(EmailRateBucket)
        .where(EmailRateBucket.key == key, EmailRateBucket.count < limit)
        .values(count=EmailRateBucket.count + 1)
    )
    if result.rowcount != 1:
        db.commit()
        raise AppException(
            "EMAIL_RATE_LIMIT",
            "邮箱安全操作过于频繁，请稍后重试",
            detail={"retry_after": seconds - int(time.time()) % seconds},
            status_code=429,
        )


def _lock_user(db, user_id: int):
    # A portable write lock serializes binding/verification/unbinding per account.
    db.execute(text("UPDATE users SET id=id WHERE id=:uid"), {"uid": user_id})


def _reauthenticate(db, user, password: str):
    _quota(db, "reauth-account", str(user.id), 3600, 15)
    current = db.query(User).filter_by(id=user.id).populate_existing().first()
    phone = db.query(PhoneIdentity).filter_by(user_id=user.id).first()
    if (
        current is None
        or not current.is_active
        or not phone_identity_trusted(phone, app_env=settings.app_env)
    ):
        db.commit()
        raise UnauthorizedException("请使用已验证手机号的有效账户重新登录")
    if not verify_password(password, current.password_hash):
        # Failed reauthentication must retain its budget across requests/workers.
        db.commit()
        raise UnauthorizedException("密码无效，请重新认证")
    return current


def status(db, user):
    identity = db.query(EmailIdentity).filter_by(user_id=user.id).first()
    return EmailBindingStatus(
        email=identity.email if identity else None,
        verified=identity is not None,
        verified_at=identity.verified_at if identity else None,
        delivery_available=email_provider.available(),
    )


def request_binding(db, user, request, *, ip="unknown"):
    email_provider.require_config()
    _lock_user(db, user.id)
    _reauthenticate(db, user, request.password)
    email = normalized_email(str(request.email))
    current = utcnow()
    for model in (EmailVerificationChallenge, EmailRateBucket):
        key = model.id if model is EmailVerificationChallenge else model.key
        expired = (
            db.query(key)
            .filter(model.expires_at < current - timedelta(days=1))
            .order_by(key)
            .limit(200)
            .all()
        )
        if expired:
            db.execute(delete(model).where(key.in_([row[0] for row in expired])))
    _quota(db, "send-global", "all", 86400, 100)
    _quota(db, "send-account-hour", str(user.id), 3600, 5)
    _quota(db, "send-account-day", str(user.id), 86400, 10)
    _quota(db, "send-address-day", email, 86400, 5)
    _quota(db, "send-ip-hour", ip, 3600, 20)
    if (
        db.query(EmailVerificationChallenge.id)
        .filter(
            EmailVerificationChallenge.user_id == user.id,
            EmailVerificationChallenge.created_at > current - timedelta(seconds=60),
        )
        .first()
    ):
        db.commit()
        raise AppException(
            "EMAIL_RATE_LIMIT",
            "请稍后重新获取邮箱验证码",
            detail={"retry_after": 60},
            status_code=429,
        )
    binding = db.query(EmailIdentity).filter_by(user_id=user.id).first()
    occupied = (
        db.query(EmailIdentity.id)
        .filter(EmailIdentity.email == email, EmailIdentity.user_id != user.id)
        .first()
    )
    historical = (
        db.query(User.id).filter(func.lower(User.email) == email, User.id != user.id).first()
    )
    if occupied or historical or (binding and binding.email == email):
        db.commit()
        raise AppException(
            "EMAIL_UNAVAILABLE", "该邮箱无法绑定，请核对后使用其他邮箱", status_code=409
        )
    challenge_id, code = uuid4().hex, f"{secrets.randbelow(1_000_000):06d}"
    challenge = EmailVerificationChallenge(
        id=challenge_id,
        user_id=user.id,
        email=email,
        expected_identity_id=binding.id if binding else None,
        code_digest=_code_digest(challenge_id, user.id, email, code),
        state="sending",
        attempts=0,
        created_at=current,
        expires_at=current + timedelta(seconds=email_provider.code_ttl()),
    )
    db.add(challenge)
    db.commit()
    try:
        email_provider.send_code(email, code, challenge_id)
    except email_provider.EmailDeliveryError:
        db.execute(
            update(EmailVerificationChallenge)
            .where(EmailVerificationChallenge.id == challenge_id)
            .values(state="unknown")
        )
        db.commit()
        raise AppException(
            "EMAIL_SEND_UNCERTAIN",
            "邮件发送结果尚未确认，请勿重复点击",
            detail={
                "challenge_id": challenge_id,
                "expires_in": email_provider.code_ttl(),
                "retry_after": 60,
            },
            status_code=503,
        ) from None
    db.execute(
        update(EmailVerificationChallenge)
        .where(EmailVerificationChallenge.id == challenge_id)
        .values(state="sent", expires_at=utcnow() + timedelta(seconds=email_provider.code_ttl()))
    )
    db.commit()
    return {
        "challenge_id": challenge_id,
        "expires_in": email_provider.code_ttl(),
        "resend_after": 60,
        "delivery_status": "mock"
        if getattr(settings, "email_provider", "smtp") == "mock"
        else "accepted",
    }


def verify_binding(db, user, request):
    email_provider.require_config()
    _lock_user(db, user.id)
    current_user = _reauthenticate(db, user, request.password)
    result = db.execute(
        update(EmailVerificationChallenge)
        .where(
            EmailVerificationChallenge.id == request.challenge_id,
            EmailVerificationChallenge.user_id == user.id,
            EmailVerificationChallenge.state.in_(["sent", "unknown"]),
            EmailVerificationChallenge.expires_at > utcnow(),
            EmailVerificationChallenge.consumed_at.is_(None),
            EmailVerificationChallenge.attempts < 5,
        )
        .values(attempts=EmailVerificationChallenge.attempts + 1)
    )
    if result.rowcount != 1:
        db.commit()
        raise UnauthorizedException("邮箱验证码无效、已过期或已使用")
    challenge = db.get(EmailVerificationChallenge, request.challenge_id, populate_existing=True)
    expected = _code_digest(challenge.id, user.id, challenge.email, request.code)
    if not hmac.compare_digest(challenge.code_digest, expected):
        db.commit()
        raise UnauthorizedException("邮箱验证码无效、已过期或已使用")
    binding = db.query(EmailIdentity).filter_by(user_id=user.id).populate_existing().first()
    if (binding.id if binding else None) != challenge.expected_identity_id:
        challenge.consumed_at = utcnow()
        db.commit()
        raise AppException(
            "EMAIL_BINDING_CHANGED", "登录邮箱已改变，请重新发起验证", status_code=409
        )
    # Recheck uniqueness after delivery; another account may bind the address.
    occupied = (
        db.query(EmailIdentity.id)
        .filter(EmailIdentity.email == challenge.email, EmailIdentity.user_id != user.id)
        .first()
    )
    historical = (
        db.query(User.id)
        .filter(func.lower(User.email) == challenge.email, User.id != user.id)
        .first()
    )
    if occupied or historical:
        challenge.consumed_at = utcnow()
        db.commit()
        raise AppException(
            "EMAIL_UNAVAILABLE", "该邮箱无法绑定，请核对后使用其他邮箱", status_code=409
        )
    if binding:
        db.delete(binding)
        db.flush()
    db.add(
        EmailIdentity(id=uuid4().hex, email=challenge.email, user_id=user.id, verified_at=utcnow())
    )
    current_user.email = challenge.email
    # Only the successful challenge survives as a consumed audit tombstone.
    db.execute(
        update(EmailVerificationChallenge)
        .where(
            EmailVerificationChallenge.user_id == user.id,
            EmailVerificationChallenge.consumed_at.is_(None),
        )
        .values(consumed_at=utcnow())
    )
    db.add(
        AuditLog(user_id=user.id, action="auth.email_bound", entity_type="user", entity_id=user.id)
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppException(
            "EMAIL_UNAVAILABLE", "该邮箱无法绑定，请核对后使用其他邮箱", status_code=409
        ) from None
    return status(db, current_user)


def unbind(db, user, request):
    _lock_user(db, user.id)
    current_user = _reauthenticate(db, user, request.password)
    binding = db.query(EmailIdentity).filter_by(user_id=user.id).first()
    if binding:
        db.delete(binding)
        current_user.email = None
    db.execute(
        update(EmailVerificationChallenge)
        .where(
            EmailVerificationChallenge.user_id == user.id,
            EmailVerificationChallenge.consumed_at.is_(None),
        )
        .values(consumed_at=utcnow())
    )
    db.add(
        AuditLog(
            user_id=user.id, action="auth.email_unbound", entity_type="user", entity_id=user.id
        )
    )
    db.commit()
    return status(db, current_user)


def password_user(db, identifier: str, password: str):
    """Resolve phone or verified email to the same existing stable User ID."""
    identifier = identifier.strip()
    if "@" in identifier:
        resolved = (
            db.query(User, PhoneIdentity)
            .join(EmailIdentity, EmailIdentity.user_id == User.id)
            .join(PhoneIdentity, PhoneIdentity.user_id == User.id)
            .filter(EmailIdentity.email == normalized_email(identifier))
            .first()
        )
    else:
        from app.schemas.sms_auth import normalize_phone

        try:
            phone = normalize_phone(identifier)
        except ValueError:
            phone = "invalid"
        resolved = (
            db.query(User, PhoneIdentity)
            .join(PhoneIdentity, PhoneIdentity.user_id == User.id)
            .filter(PhoneIdentity.phone == phone)
            .first()
        )
    user, identity = resolved if resolved else (None, None)
    if (
        not user
        or not user.is_active
        or not phone_identity_trusted(identity, app_env=settings.app_env)
        or not verify_password(password, user.password_hash)
    ):
        raise UnauthorizedException("账号或密码无效")
    return user
