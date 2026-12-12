"""Database-backed OTP admission/consumption shared by Web, Mini and HarmonyOS."""

import hashlib
import hmac
import secrets
import time
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import delete, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError

from app.core import auth_continuous, auth_pilot
from app.core.config import settings
from app.core.exceptions import AppException, UnauthorizedException
from app.core.security import hash_password, verify_password
from app.models.sms_auth import PhoneIdentity, SmsChallenge, SmsRateBucket
from app.models.user import User
from app.services import aliyun_sms, sms_provider
from app.services.auth_pilot import reserve as reserve_pilot
from app.services.customer_workflow import utcnow


def digest(value):
    return hmac.new(settings.sms_code_pepper.encode(), value.encode(), hashlib.sha256).hexdigest()


def code_digest(challenge_id, phone, purpose, code, *, context=None):
    parts = (challenge_id, phone, purpose, code)
    return digest("otp\0" + "\0".join(parts if context is None else (*parts, context)))


def quota(db, scope, subject, seconds, limit, now):
    slot = int(time.time()) // seconds
    key = digest(f"quota\0{scope}\0{subject}\0{slot}")
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    db.execute(
        insert(SmsRateBucket)
        .values(key=key, count=0, expires_at=now + timedelta(seconds=seconds * 2))
        .on_conflict_do_nothing(index_elements=["key"])
    )
    result = db.execute(
        update(SmsRateBucket)
        .where(SmsRateBucket.key == key, SmsRateBucket.count < limit)
        .values(count=SmsRateBucket.count + 1)
    )
    if result.rowcount != 1:
        raise AppException(
            "SMS_RATE_LIMIT",
            "验证码发送过于频繁，请稍后重试",
            detail={"retry_after": seconds - int(time.time()) % seconds},
            status_code=429,
        )


def lock_phone(db, phone, now):
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    phone_lock = digest("phone-lock\0" + phone)
    db.execute(
        insert(SmsRateBucket)
        .values(key=phone_lock, count=0, expires_at=now + timedelta(days=2))
        .on_conflict_do_nothing(index_elements=["key"])
    )
    db.execute(
        update(SmsRateBucket)
        .where(SmsRateBucket.key == phone_lock)
        .values(expires_at=now + timedelta(days=2))
    )


def request_code(db, phone, purpose, ip, device=None, account_id=None, *, context=None):
    sms_provider.require_recipient(phone)
    sms_provider.require_config()
    auth_pilot.require_phone(settings, phone)
    now = utcnow()
    # Finite DB cleanup; no unbounded background task or Redis dependency.
    for model, retention in [(SmsChallenge, now - timedelta(days=1)), (SmsRateBucket, now)]:
        pk = model.id if model is SmsChallenge else model.key
        expired = db.query(pk).filter(model.expires_at < retention).order_by(pk).limit(200).all()
        if expired:
            db.execute(delete(model).where(pk.in_([row[0] for row in expired])))
    # Same deterministic lock order across workers. Reserve before any paid API call.
    quota(db, "global-minute", "all", 60, settings.sms_global_minute_limit, now)
    if not auth_continuous.has_unlimited_daily(settings):
        quota(db, "global-day", "all", 86400, settings.sms_global_day_limit, now)
    quota(db, "phone-hour", phone, 3600, settings.sms_phone_hour_limit, now)
    quota(db, "phone-day", phone, 86400, settings.sms_phone_day_limit, now)
    quota(db, "ip-hour", ip, 3600, settings.sms_ip_hour_limit, now)
    # Device IDs are caller-controlled hints, never authentication or an IP bypass.
    device = device or "peer:" + ip
    quota(db, "device-hour", device, 3600, settings.sms_device_hour_limit, now)
    quota(db, "device-day", device, 86400, settings.sms_device_day_limit, now)
    identity = db.get(PhoneIdentity, phone)
    resolved_account = account_id or (identity.user_id if identity else None)
    if resolved_account:
        quota(db, "account-hour", str(resolved_account), 3600, settings.sms_account_hour_limit, now)
    # Stable phone lock also covers requests crossing an hour/day boundary.
    lock_phone(db, phone, now)
    if (
        db.query(SmsChallenge.id)
        .filter(
            SmsChallenge.phone == phone,
            SmsChallenge.created_at > now - timedelta(seconds=settings.sms_resend_seconds),
        )
        .first()
    ):
        raise AppException(
            "SMS_RATE_LIMIT",
            "请稍后重新获取验证码",
            detail={"retry_after": settings.sms_resend_seconds},
            status_code=429,
        )
    reserve_pilot(db, "sms")
    cid, code = uuid4().hex, f"{secrets.randbelow(1_000_000):06d}"
    challenge = SmsChallenge(
        id=cid,
        phone=phone,
        purpose=purpose,
        verification_method="controlled_fixture" if settings.sms_provider == "mock" else "sms",
        code_digest=code_digest(cid, phone, purpose, code, context=context),
        state="sending",
        attempts=0,
        created_at=now,
        expires_at=now + timedelta(seconds=settings.sms_code_ttl_seconds),
    )
    db.add(challenge)
    db.commit()  # Never keep a database transaction open while waiting for Aliyun.
    try:
        sms_provider.send_code(phone, code, purpose, cid)
    except aliyun_sms.SmsDeliveryError as exc:
        state = "unknown" if exc.uncertain else "failed"
        db.execute(update(SmsChallenge).where(SmsChallenge.id == cid).values(state=state))
        db.commit()
        # Unknown may have been delivered. Do not retry a non-idempotent paid send.
        raise AppException(
            "SMS_SEND_UNCERTAIN" if exc.uncertain else "SMS_SEND_FAILED",
            "短信发送结果尚未确认，请勿重复点击" if exc.uncertain else "短信发送失败，请稍后重试",
            detail={
                "challenge_id": cid,
                "expires_in": settings.sms_code_ttl_seconds,
                "retry_after": settings.sms_resend_seconds,
            }
            if exc.uncertain
            else {"retry_after": settings.sms_resend_seconds},
            status_code=503,
        ) from None
    db.execute(
        update(SmsChallenge)
        .where(SmsChallenge.id == cid)
        .values(
            state="sent", expires_at=utcnow() + timedelta(seconds=settings.sms_code_ttl_seconds)
        )
    )
    db.commit()
    return {
        "challenge_id": cid,
        "expires_in": settings.sms_code_ttl_seconds,
        "resend_after": settings.sms_resend_seconds,
        "delivery_status": "mock" if settings.sms_provider == "mock" else "accepted",
    }


def verify_challenge(db, request, purpose, *, report_expired_sms=False, context=None):
    # No response/log ever includes the plaintext code. Attempts survive failures.
    auth_pilot.require_phone(settings, request.phone)
    if len(settings.sms_code_pepper) < 32 or not settings.sms_enabled:
        raise AppException("SMS_NOT_CONFIGURED", "短信认证尚未启用", status_code=503)
    if settings.sms_provider == "mock":
        sms_provider.require_config()
    method = "controlled_fixture" if settings.sms_provider == "mock" else "sms"
    now = utcnow()
    eligible = (
        SmsChallenge.id == request.challenge_id,
        SmsChallenge.phone == request.phone,
        SmsChallenge.purpose == purpose,
        SmsChallenge.verification_method == method,
        SmsChallenge.state.in_(["sent", "unknown"]),
        SmsChallenge.consumed_at.is_(None),
        SmsChallenge.attempts < settings.sms_max_attempts,
    )
    result = db.execute(
        update(SmsChallenge)
        .where(*eligible, SmsChallenge.expires_at > now)
        .values(attempts=SmsChallenge.attempts + 1)
    )
    if result.rowcount != 1:
        db.rollback()
        if (
            report_expired_sms
            and method == "sms"
            and db.query(SmsChallenge.id).filter(*eligible, SmsChallenge.expires_at <= now).first()
        ):
            raise AppException("SMS_CODE_EXPIRED", "验证码已过期，请重新获取", status_code=410)
        raise UnauthorizedException("验证码无效、已过期或尝试次数已用尽，请重新获取")
    challenge = db.get(SmsChallenge, request.challenge_id, populate_existing=True)
    expected = code_digest(challenge.id, request.phone, purpose, request.code, context=context)
    if not hmac.compare_digest(challenge.code_digest, expected):
        db.commit()
        raise UnauthorizedException("验证码无效、已过期或尝试次数已用尽，请重新获取")
    return challenge


def finish(db, challenge, user):
    if user.role == "photographer":
        # Keeps explicit password+OTP legacy binding usable for approved B
        # participants, while the historical C-only pilot still rejects it.
        auth_pilot.require_business(settings, user.phone)
    elif user.role == "client":
        auth_pilot.require_client(settings, user.role)
    elif user.role == "admin":
        if settings.app_env == "staging":
            identity = (
                db.query(PhoneIdentity).filter_by(user_id=getattr(user, "id", None)).first()
            )
            if auth_continuous.enabled(settings):
                auth_continuous.require_administrator(settings, user, identity)
            else:
                auth_pilot.require_cloud_release_admin(settings, user, identity)
            if (
                challenge.verification_method != "sms"
                or challenge.phone != identity.phone
                or challenge.purpose != "login"
                or challenge.state not in {"sent", "unknown"}
                or challenge.consumed_at is not None
                or challenge.expires_at <= utcnow()
            ):
                raise UnauthorizedException("管理员短信凭证无效，请重新获取验证码")
    else:
        raise UnauthorizedException("账号不支持短信登录")
    challenge.consumed_at = utcnow()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppException(
            "PHONE_IDENTITY_CONFLICT", "手机号或账号已绑定，请重新获取验证码后登录", status_code=409
        ) from None
    db.refresh(user)
    return user


def register(db, request):
    auth_pilot.require_client(settings, request.role)
    challenge = verify_challenge(db, request, "register")
    if db.get(PhoneIdentity, request.phone):
        db.commit()  # Persist attempt; never change an existing user's role.
        raise AppException(
            "PHONE_ALREADY_REGISTERED", "该手机号已注册，请使用短信登录", status_code=409
        )
    user = User(
        email=None,
        password_hash=hash_password(request.password) if request.password else None,
        name=request.name,
        role=request.role,
        phone=request.phone,
    )
    db.add(user)
    db.flush()
    db.add(
        PhoneIdentity(
            phone=request.phone,
            user_id=user.id,
            verified_at=utcnow(),
            verification_method="controlled_fixture" if settings.sms_provider == "mock" else "sms",
        )
    )
    return finish(db, challenge, user)


def register_business_account(db, request):
    """Create a phone-authenticated B account before the separate company application."""
    auth_pilot.require_business(settings, request.phone)
    challenge = verify_challenge(db, request, "register")
    if db.get(PhoneIdentity, request.phone):
        db.commit()
        raise AppException(
            "PHONE_ALREADY_REGISTERED", "该手机号已注册，请使用密码或短信登录", status_code=409
        )
    user = User(
        email=None,
        password_hash=hash_password(request.password),
        name=request.name.strip(),
        role="client",
        phone=request.phone,
    )
    db.add(user)
    db.flush()
    db.add(
        PhoneIdentity(
            phone=request.phone,
            user_id=user.id,
            verified_at=utcnow(),
            verification_method="controlled_fixture" if settings.sms_provider == "mock" else "sms",
        )
    )
    challenge.consumed_at = utcnow()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppException(
            "PHONE_IDENTITY_CONFLICT", "手机号或账号已注册，请重新获取验证码后登录", status_code=409
        ) from None
    db.refresh(user)
    return user


def login(db, request):
    challenge = verify_challenge(db, request, "login")
    identity = db.get(PhoneIdentity, request.phone)
    user = db.get(User, identity.user_id) if identity else None
    if not user or not user.is_active or user.role not in ("client", "photographer", "admin"):
        db.commit()
        raise UnauthorizedException("账号未注册、已停用或不支持短信登录")
    return finish(db, challenge, user)


def link_login(db, request):
    challenge = verify_challenge(db, request, "login")
    user = db.query(User).filter(User.email == request.email).with_for_update().first()
    if (
        not user
        or not user.is_active
        or user.role not in ("client", "photographer")
        or not verify_password(request.password, user.password_hash)
    ):
        db.commit()
        raise UnauthorizedException("账号凭据或验证码无效")
    identity = db.get(PhoneIdentity, request.phone)
    other = db.query(PhoneIdentity).filter(PhoneIdentity.user_id == user.id).first()
    if (identity and identity.user_id != user.id) or (other and other.phone != request.phone):
        db.commit()
        raise AppException(
            "PHONE_IDENTITY_CONFLICT", "手机号或账号已经绑定，不能自动合并或换绑", status_code=409
        )
    if not identity:
        db.add(
            PhoneIdentity(
                phone=request.phone,
                user_id=user.id,
                verified_at=utcnow(),
                verification_method="controlled_fixture"
                if settings.sms_provider == "mock"
                else "sms",
            )
        )
    user.phone = request.phone
    return finish(db, challenge, user)
