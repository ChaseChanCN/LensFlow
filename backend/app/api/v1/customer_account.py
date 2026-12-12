"""Private customer profile and verified account-management operations."""

import base64
import binascii
import re
from datetime import datetime
from io import BytesIO
from types import SimpleNamespace
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.private_auth import PrivateAuthRoute
from app.core.database import get_db
from app.core.exceptions import AppException, UnauthorizedException
from app.deps import get_current_user, oauth2_scheme
from app.models.booking import Booking
from app.models.company import CompanyMembership
from app.models.customer_profile import CustomerProfile
from app.models.customer_service import CustomerServiceOrder
from app.models.email_identity import EmailIdentity, EmailVerificationChallenge
from app.models.order import Order
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.models.wechat_auth import WechatIdentity, WechatPhoneProof
from app.schemas.sms_auth import ChallengeId, Code, Phone
from app.services import sms_auth
from app.services.auth_session import token_digest
from app.services.customer_principal import CustomerPrincipal, project_customer
from app.services.customer_workflow import lock_user, utcnow

MAX_AVATAR_BASE64 = 800_000
Action = Literal["old_phone", "new_phone", "close_account"]


class AccountRoute(PrivateAuthRoute):
    max_body_bytes = MAX_AVATAR_BASE64 + 2048
    invalid_code = "ACCOUNT_INVALID_INPUT"
    unavailable_code = "ACCOUNT_UNAVAILABLE"


router = APIRouter(prefix="/customer/account", tags=["customer"], route_class=AccountRoute)
PRIVATE_HEADERS = {"Cache-Control": "private, no-store", "Vary": "Authorization"}


class ProfileChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    nickname: str | None = Field(default=None, max_length=100, repr=False)
    gender: Literal["male", "female"] | None = None
    birthday: str | None = Field(default=None, pattern=r"^[0-9]{2}-[0-9]{2}$")
    avatar: str | None = Field(default=None, max_length=MAX_AVATAR_BASE64, repr=False)

    @field_validator("nickname")
    @classmethod
    def clean_nickname(cls, value):
        if value and any(ord(character) < 32 for character in value):
            raise ValueError("Nickname contains control characters")
        return (value.strip() or None) if value is not None else None

    @field_validator("birthday")
    @classmethod
    def valid_birthday(cls, value):
        if value:
            datetime.strptime("2000-" + value, "%Y-%m-%d")
        return value


class SendCode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Action
    new_phone: Phone | None = None


class Verification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    challenge_id: ChallengeId
    code: Code = Field(repr=False)


class PhoneChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_phone: Phone
    old_proof: Verification
    new_proof: Verification


def customer(db, current):
    return current if isinstance(current, CustomerPrincipal) else project_customer(db, current)


def editable_user(db, current):
    lock_user(db, current, active_only=True)
    return db.get(User, current.id, populate_existing=True)


def security_user(db, current):
    user = db.get(User, current.id, populate_existing=True)
    if not user or not user.is_active:
        raise UnauthorizedException()
    business = (
        db.query(CompanyMembership.id)
        .filter(
            CompanyMembership.user_id == user.id,
            CompanyMembership.status.in_(("active", "pending")),
        )
        .first()
    )
    if user.role != "client" or business:
        raise AppException("ACCOUNT_CONTACT_SUPPORT", "请通过客服办理此账号操作", status_code=403)
    return project_customer(db, user)


def legacy_nickname(current):
    name = current.name.strip()
    if name in {"LensFlow 客户", "客户", "微信用户", "微信客户", "LensFlow客户"}:
        return None
    if re.fullmatch(r"时隙[0-9]{4}", name):
        return None
    return name or None


def profile_payload(current, record):
    nickname = record.nickname if record else legacy_nickname(current)
    return {
        "nickname": nickname,
        "display_name": nickname or ("时隙" + current.phone[-4:]),
        "gender": record.gender if record else None,
        "birthday": record.birthday if record else None,
        "avatar": base64.b64encode(record.avatar).decode("ascii")
        if record and record.avatar
        else None,
        "masked_phone": f"{current.phone[-11:-8]}****{current.phone[-4:]}",
    }


def normalize_avatar(value):
    if value is None:
        return None
    try:
        source = base64.b64decode(value, validate=True)
        with Image.open(BytesIO(source), formats=("JPEG", "PNG", "WEBP")) as image:
            if image.width * image.height > 12_000_000 or getattr(image, "is_animated", False):
                raise ValueError("Avatar exceeds bounds")
            avatar = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (256, 256))
            output = BytesIO()
            avatar.save(output, format="JPEG", quality=84, optimize=True)
            return output.getvalue()
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        ValueError,
        binascii.Error,
    ):
        raise AppException(
            "ACCOUNT_INVALID_AVATAR", "请重新选择一张有效头像", status_code=422
        ) from None


@router.get("")
def read_profile(
    response: Response, current=Depends(get_current_user), db: Session = Depends(get_db)
):
    response.headers.update(PRIVATE_HEADERS)
    principal = customer(db, current)
    return profile_payload(principal, db.get(CustomerProfile, principal.id))


@router.patch("")
def update_profile(
    body: ProfileChange,
    response: Response,
    current=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    response.headers.update(PRIVATE_HEADERS)
    changes = body.model_dump(exclude_unset=True)
    if "avatar" in changes:
        changes["avatar"] = normalize_avatar(changes["avatar"])
    principal = project_customer(db, editable_user(db, current))
    record = db.get(CustomerProfile, principal.id)
    if record is None:
        record = CustomerProfile(user_id=principal.id, nickname=legacy_nickname(principal))
        db.add(record)
    for field, value in changes.items():
        setattr(record, field, value)
    result = profile_payload(principal, record)
    db.commit()
    return result


def require_different_phone(new_phone, current_phone):
    if new_phone == current_phone:
        raise AppException("ACCOUNT_SAME_PHONE", "请输入不同的新手机号", status_code=422)


def proof_context(token, principal, action):
    return f"customer-account:{token_digest(token)}:{principal.id}:{principal.phone}:{action}"


@router.post("/codes", status_code=202)
def send_code(
    body: SendCode,
    request: Request,
    response: Response,
    current=Depends(get_current_user),
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    response.headers.update(PRIVATE_HEADERS)
    principal = security_user(db, current)
    phone = principal.phone
    if body.action == "new_phone":
        if body.new_phone is None:
            raise AppException("ACCOUNT_INVALID_INPUT", "请输入新手机号", status_code=422)
        require_different_phone(body.new_phone, phone)
        phone = body.new_phone
    return sms_auth.request_code(
        db,
        phone,
        "login",
        request.client.host if request.client else "unknown",
        account_id=principal.id,
        context=proof_context(token, principal, body.action),
    )


def verify(db, token, principal, action, phone, proof):
    try:
        challenge = sms_auth.verify_challenge(
            db,
            SimpleNamespace(phone=phone, **proof.model_dump()),
            "login",
            context=proof_context(token, principal, action),
            report_expired_sms=True,
        )
    except UnauthorizedException:
        raise AppException("ACCOUNT_CODE_INVALID", "验证码错误或已失效", status_code=422) from None
    if challenge.verification_method != "sms":
        raise AppException("ACCOUNT_CODE_INVALID", "请使用真实短信验证", status_code=422)
    # Successful proof keeps its retry budget if another required proof fails.
    challenge.attempts -= 1
    db.flush()
    return challenge


def require_unchanged(db, current, principal):
    user = editable_user(db, current)
    if principal.phone != security_user(db, current).phone:
        raise AppException("ACCOUNT_PHONE_CHANGED", "绑定手机号已改变，请重新验证", status_code=409)
    return user


@router.post("/phone")
def change_phone(
    body: PhoneChange,
    response: Response,
    current=Depends(get_current_user),
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    response.headers.update(PRIVATE_HEADERS)
    principal = security_user(db, current)
    require_different_phone(body.new_phone, principal.phone)
    old = verify(db, token, principal, "old_phone", principal.phone, body.old_proof)
    new = verify(db, token, principal, "new_phone", body.new_phone, body.new_proof)
    now = utcnow()
    for phone in sorted((principal.phone, body.new_phone)):
        sms_auth.lock_phone(db, phone, now)
    user = require_unchanged(db, current, principal)
    if (
        db.get(PhoneIdentity, body.new_phone)
        or db.query(User.id)
        .filter(User.phone.in_((body.new_phone, body.new_phone.removeprefix("+86"))))
        .first()
    ):
        raise AppException("ACCOUNT_PHONE_IN_USE", "新手机号暂不能绑定", status_code=409)
    identity = db.get(PhoneIdentity, principal.phone, populate_existing=True)
    identity.phone = body.new_phone
    identity.verified_at = now
    identity.verification_method = "sms"
    user.phone = body.new_phone
    old.consumed_at = new.consumed_at = now
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppException("ACCOUNT_PHONE_IN_USE", "新手机号暂不能绑定", status_code=409) from None
    principal = project_customer(db, user)
    return profile_payload(principal, db.get(CustomerProfile, principal.id))


def has_open_service(db, user_id):
    terminal = ("DELIVERED", "ARCHIVED", "CANCELLED")
    return (
        db.query(Order.id).filter(Order.client_id == user_id, Order.status.not_in(terminal)).first()
        or db.query(Booking.id)
        .filter(
            Booking.client_id == user_id,
            Booking.status.in_(("pending", "confirmed")),
            ~db.query(Order.id)
            .filter(Order.client_id == user_id, Order.booking_id == Booking.id)
            .exists(),
            ~db.query(CustomerServiceOrder.id)
            .filter(
                CustomerServiceOrder.booking_id == Booking.id,
                CustomerServiceOrder.client_id == user_id,
                CustomerServiceOrder.resolution == "rejected",
            )
            .exists(),
        )
        .first()
    )


@router.post("/close", status_code=204)
def close_account(
    proof: Verification,
    current=Depends(get_current_user),
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    principal = security_user(db, current)
    challenge = verify(db, token, principal, "close_account", principal.phone, proof)
    now = utcnow()
    sms_auth.lock_phone(db, principal.phone, now)
    user = require_unchanged(db, current, principal)
    if has_open_service(db, user.id):
        raise AppException("ACCOUNT_OPEN_SERVICES", "还有进行中的预约或订单", status_code=409)
    for binding in db.query(WechatIdentity).filter_by(user_id=user.id):
        db.execute(
            delete(WechatPhoneProof).where(
                WechatPhoneProof.appid == binding.appid,
                WechatPhoneProof.openid_digest == binding.openid_digest,
            )
        )
        db.delete(binding)
    for model in (CustomerProfile, PhoneIdentity, EmailIdentity, EmailVerificationChallenge):
        db.execute(delete(model).where(model.user_id == user.id))
    challenge.consumed_at = now
    user.is_active = False
    user.name = "已注销用户"
    user.phone = user.email = user.password_hash = None
    db.commit()
    return Response(status_code=204, headers=PRIVATE_HEADERS)
