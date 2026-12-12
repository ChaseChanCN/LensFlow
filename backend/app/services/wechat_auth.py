"""Durable admission and explicit account enrollment. No User.phone matching."""

import hashlib
import hmac
import secrets
import time
from datetime import timedelta

from sqlalchemy import delete, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError

from app.core import auth_continuous, auth_pilot
from app.core.config import settings
from app.core.exceptions import AppException, UnauthorizedException
from app.core.security import verify_password
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.models.wechat_auth import (
    WechatCodeUse,
    WechatIdentity,
    WechatPhoneProof,
    WechatRateBucket,
)
from app.schemas.wechat_auth import CONSENT_VERSION
from app.services import email_identity, wechat_api
from app.services.auth_pilot import reserve as reserve_pilot
from app.services.customer_principal import project_customer
from app.services.customer_workflow import utcnow


def digest(kind, value):
    return hmac.new(
        settings.wechat_auth_pepper.encode(),
        (kind + "\0" + settings.wechat_app_id + "\0" + value).encode(),
        hashlib.sha256,
    ).hexdigest()


def quota(db, scope, subject, seconds, limit, now):
    current = int(time.time())
    key = digest("quota", f"{scope}\0{subject}\0{current // seconds}")
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    db.execute(
        insert(WechatRateBucket)
        .values(key=key, count=0, expires_at=now + timedelta(seconds=seconds * 2))
        .on_conflict_do_nothing(index_elements=["key"])
    )
    result = db.execute(
        update(WechatRateBucket)
        .where(
            WechatRateBucket.key == key,
            WechatRateBucket.count < limit,
        )
        .values(count=WechatRateBucket.count + 1)
    )
    if result.rowcount != 1:
        db.rollback()
        raise AppException(
            "WECHAT_RATE_LIMIT",
            "认证请求过于频繁",
            status_code=429,
            detail={
                "retry_after": seconds - current % seconds,
                "same_code_retry": False,
            },
        )


def admit(db, ip):
    wechat_api.require_config()
    auth_pilot.require_window(settings)
    now = utcnow()
    # Small bounded cleanup. Tombstones outlive the platform's five-minute code lifetime.
    for model, key in (
        (WechatCodeUse, WechatCodeUse.code_digest),
        (WechatPhoneProof, WechatPhoneProof.token_digest),
        (WechatRateBucket, WechatRateBucket.key),
    ):
        expired = db.query(key).filter(model.expires_at < now).order_by(key).limit(100).all()
        if expired:
            db.execute(delete(model).where(key.in_([row[0] for row in expired])))
    quota(db, "global-minute", "all", 60, settings.wechat_global_minute_limit, now)
    if not auth_continuous.has_unlimited_daily(settings):
        quota(db, "global-day", "all", 86400, settings.wechat_global_day_limit, now)
    quota(db, "ip-minute", ip, 60, settings.wechat_ip_minute_limit, now)
    quota(db, "ip-hour", ip, 3600, settings.wechat_ip_hour_limit, now)
    reserve_pilot(db, "wechat-request")
    db.commit()


def client(user, db=None):
    if user and user.is_active and user.role == "client":
        return user
    # Only restoration of an already-bound identity supplies db. Enrollment and
    # explicit new binding keep their ordinary-client restriction.
    if db is not None:
        try:
            return project_customer(db, user)
        except UnauthorizedException:
            pass
    if not user or not user.is_active or user.role != "client":
        raise AppException(
            "WECHAT_ACCOUNT_UNAVAILABLE", "客户账户不可用，请联系支持", status_code=403
        )
    return user


def login_existing(db, request, ip):
    """Restore an already linked identity without another paid phone exchange."""
    admit(db, ip)
    key = digest("code", request.login_code)
    db.add(
        WechatCodeUse(
            code_digest=key,
            kind="login",
            state="pending",
            created_at=utcnow(),
            expires_at=utcnow() + timedelta(days=1),
        )
    )
    try:
        db.commit()  # Durable reservation before consuming the upstream one-use code.
    except IntegrityError:
        db.rollback()
        raise AppException(
            "WECHAT_CODE_REPLAY",
            "请重新取得微信登录凭据",
            status_code=409,
            detail={"same_code_retry": False},
        ) from None
    try:
        raw_openid = wechat_api.provider.openid(request.login_code)
        auth_pilot.require_openid(settings, raw_openid)
        openid = digest("openid", raw_openid)
        quota(db, "identity-hour", openid, 3600, settings.wechat_identity_hour_limit, utcnow())
        db.execute(
            update(WechatCodeUse).where(WechatCodeUse.code_digest == key).values(state="succeeded")
        )
        db.commit()
    except AppException as error:
        db.rollback()
        db.execute(
            update(WechatCodeUse)
            .where(WechatCodeUse.code_digest == key)
            .values(state="unknown" if getattr(error, "uncertain", False) else "rejected")
        )
        db.commit()
        raise
    binding = db.get(WechatIdentity, (settings.wechat_app_id, openid))
    if not binding:
        raise AppException(
            "WECHAT_PHONE_AUTH_REQUIRED",
            "请主动授权手机号以完成首次登录",
            status_code=409,
            detail={"same_code_retry": False},
        )
    return client(db.get(User, binding.user_id), db)


def exchange(db, request, ip):
    admit(db, ip)
    now = utcnow()
    keys = [digest("code", request.phone_code), digest("code", request.login_code)]
    try:
        for key, kind in zip(keys, ("phone", "login"), strict=True):
            db.add(
                WechatCodeUse(
                    code_digest=key,
                    kind=kind,
                    state="pending",
                    created_at=now,
                    expires_at=now + timedelta(days=1),
                )
            )
        db.commit()  # Reserve both codes across workers BEFORE any upstream call.
    except IntegrityError:
        db.rollback()
        raise AppException(
            "WECHAT_CODE_REPLAY",
            "此平台凭据已提交，必须重新获取",
            status_code=409,
            detail={"same_code_retry": False},
        ) from None
    try:
        raw_openid = wechat_api.provider.openid(request.login_code)
        auth_pilot.require_openid(settings, raw_openid)
        openid = digest("openid", raw_openid)
        quota(db, "identity-hour", openid, 3600, settings.wechat_identity_hour_limit, utcnow())
        reserve_pilot(db, "wechat-phone")
        db.commit()  # No database transaction is held while consuming the paid phone code.
        token = wechat_api.provider.access_token()
        phone = wechat_api.provider.phone(request.phone_code, token)
        auth_pilot.require_phone(settings, phone)
    except AppException as error:
        db.rollback()
        db.execute(
            update(WechatCodeUse)
            .where(WechatCodeUse.code_digest.in_(keys))
            .values(state="unknown" if getattr(error, "uncertain", False) else "rejected")
        )
        db.commit()
        raise
    db.execute(
        update(WechatCodeUse).where(WechatCodeUse.code_digest.in_(keys)).values(state="succeeded")
    )
    db.commit()
    binding = db.get(WechatIdentity, (settings.wechat_app_id, openid))
    identity = db.get(PhoneIdentity, phone)
    if binding:
        user = client(db.get(User, binding.user_id), db)
        if not identity or identity.user_id != user.id:
            raise AppException(
                "PHONE_IDENTITY_CONFLICT", "身份不一致，不能自动换绑", status_code=409
            )
        return user
    if identity:
        client(db.get(User, identity.user_id))
    proof = secrets.token_urlsafe(32)
    db.add(
        WechatPhoneProof(
            token_digest=digest("proof", proof),
            appid=settings.wechat_app_id,
            openid_digest=openid,
            phone=phone,
            purpose="link" if identity else "enroll",
            attempts=0,
            created_at=utcnow(),
            expires_at=utcnow() + timedelta(minutes=5),
        )
    )
    db.commit()
    return {
        "next_step": "link_required" if identity else "registration_required",
        "proof_token": proof,
        "expires_in": 300,
        "consent_version": CONSENT_VERSION,
    }


def proof_for(db, token, purposes):
    result = db.execute(
        update(WechatPhoneProof)
        .where(
            WechatPhoneProof.token_digest == digest("proof", token),
            WechatPhoneProof.appid == settings.wechat_app_id,
            WechatPhoneProof.purpose.in_(purposes),
            WechatPhoneProof.expires_at > utcnow(),
            WechatPhoneProof.consumed_at.is_(None),
            WechatPhoneProof.attempts < 5,
        )
        .values(attempts=WechatPhoneProof.attempts + 1)
    )
    if result.rowcount != 1:
        db.rollback()
        raise AppException("WECHAT_PROOF_INVALID", "确认凭据无效、已过期或已使用", status_code=401)
    return db.get(WechatPhoneProof, digest("proof", token), populate_existing=True)


def reject(db, code="PHONE_IDENTITY_CONFLICT", status=409):
    db.commit()  # A failed proof attempt cannot be rolled back to bypass the attempt limit.
    raise AppException(code, "不能自动关联、合并或替换账户，请联系支持核验", status_code=status)


def consume(db, proof):
    proof.consumed_at = utcnow()
    db.commit()  # One use even if the subsequent account transaction fails or response is lost.


def bind(db, proof, user, version):
    db.add(
        WechatIdentity(
            appid=proof.appid,
            openid_digest=proof.openid_digest,
            user_id=user.id,
            created_at=utcnow(),
            consented_at=utcnow(),
            consent_version=version,
        )
    )


def commit_identity(db, user):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppException(
            "PHONE_IDENTITY_CONFLICT", "身份已被绑定，请重新开始并核对账户", status_code=409
        ) from None
    db.refresh(user)
    return client(user)


def register(db, request, ip):
    admit(db, ip)
    proof = proof_for(db, request.proof_token, ["enroll"])
    if db.get(PhoneIdentity, proof.phone):
        reject(db)
    if db.get(WechatIdentity, (proof.appid, proof.openid_digest)):
        reject(db)
    consume(db, proof)
    user = User(
        email=None, password_hash=None, name=request.name or "LensFlow 客户",
        role="client", phone=proof.phone,
    )
    db.add(user)
    try:
        db.flush()
        db.add(
            PhoneIdentity(
                phone=proof.phone,
                user_id=user.id,
                verified_at=utcnow(),
                verification_method="wechat_phone",
            )
        )
        bind(db, proof, user, request.consent_version)
        return commit_identity(db, user)
    except IntegrityError:
        db.rollback()
        raise AppException(
            "PHONE_IDENTITY_CONFLICT", "并发身份冲突，请重新开始", status_code=409
        ) from None


def link(db, request, ip):
    admit(db, ip)
    proof = proof_for(db, request.proof_token, ["enroll", "link"])
    if request.identifier is not None:
        try:
            # New phone-first accounts resolve through the exact password-login
            # identity contract. Historical User.email is not a verified email.
            user = email_identity.password_user(db, request.identifier, request.password)
        except UnauthorizedException:
            reject(db, "WECHAT_LINK_PROOF_REQUIRED", 401)
    else:
        # Preserve the pre-existing explicit legacy-link contract for old clients.
        # This is still a dual-proof association, never an email-only registration.
        user = db.query(User).filter(User.email == request.email).with_for_update().first()
    if (
        not user
        or not user.is_active
        or user.role != "client"
        or (
            request.identifier is None
            and not verify_password(request.password, user.password_hash)
        )
    ):
        reject(db, "WECHAT_LINK_PROOF_REQUIRED", 401)
    identity = db.get(PhoneIdentity, proof.phone)
    other = db.query(PhoneIdentity).filter(PhoneIdentity.user_id == user.id).first()
    existing = (
        db.query(WechatIdentity)
        .filter(
            WechatIdentity.appid == proof.appid,
            (WechatIdentity.user_id == user.id)
            | (WechatIdentity.openid_digest == proof.openid_digest),
        )
        .first()
    )
    if (
        (identity and identity.user_id != user.id)
        or (other and other.phone != proof.phone)
        or existing
    ):
        reject(db)
    consume(db, proof)
    # Recheck the target after consuming the proof; database unique constraints arbitrate races.
    user = db.query(User).filter(User.id == user.id).with_for_update().populate_existing().one()
    client(user)
    if not identity:
        db.add(
            PhoneIdentity(
                phone=proof.phone,
                user_id=user.id,
                verified_at=utcnow(),
                verification_method="wechat_phone",
            )
        )
    user.phone = proof.phone
    bind(db, proof, user, request.consent_version)
    return commit_identity(db, user)


def link_authenticated(db, request, user, ip):
    """No lookup by historical User.phone; caller already checked fresh session."""
    admit(db, ip)
    client(user)
    proof = proof_for(db, request.proof_token, ["enroll", "link"])
    identity = db.get(PhoneIdentity, proof.phone)
    other = db.query(PhoneIdentity).filter(PhoneIdentity.user_id == user.id).first()
    existing = (
        db.query(WechatIdentity)
        .filter(
            WechatIdentity.appid == proof.appid,
            (WechatIdentity.user_id == user.id)
            | (WechatIdentity.openid_digest == proof.openid_digest),
        )
        .first()
    )
    if (
        (identity and identity.user_id != user.id)
        or (other and other.phone != proof.phone)
        or existing
    ):
        reject(db)
    consume(db, proof)
    user = db.query(User).filter(User.id == user.id).with_for_update().populate_existing().one()
    client(user)
    if not identity:
        db.add(
            PhoneIdentity(
                phone=proof.phone,
                user_id=user.id,
                verified_at=utcnow(),
                verification_method="wechat_phone",
            )
        )
    user.phone = proof.phone
    bind(db, proof, user, request.consent_version)
    return commit_identity(db, user)
