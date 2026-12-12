"""Customer-only SMS enrolment/login on the current cloud auth implementation.

The old WeChat backend lacks the cloud SMS modules. Register this additive
router only in the verified cloud/Unified Order candidate, never replace auth.
"""

from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.private_auth import PrivateAuthRoute
from app.api.v1.auth import token_response
from app.core import auth_continuous, auth_pilot
from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import AppException, UnauthorizedException
from app.models.sms_auth import PhoneIdentity, SmsRateBucket
from app.models.user import User
from app.schemas.sms_auth import Phone, SmsLoginRequest
from app.services import sms_auth
from app.services.customer_principal import TRUSTED_PHONE_METHODS, project_customer
from app.services.customer_workflow import utcnow

router = APIRouter(prefix="/auth/customer/sms", tags=["auth"], route_class=PrivateAuthRoute)


class CodeRequest(BaseModel):
    # Reuse the canonical phone validator, not a second phone identity scheme.
    model_config = ConfigDict(extra="forbid")
    phone: Phone


class SessionRequest(SmsLoginRequest):
    accept_terms: Literal[True]
    consent_version: Literal["client-account-v1"]

    @field_validator("accept_terms", mode="before")
    @classmethod
    def require_explicit_consent(cls, value):
        if value is not True:
            raise ValueError("Consent must be the JSON boolean true")
        return value


@router.post("/codes", status_code=202)
def codes(
    req: CodeRequest,
    request: Request,
    device: str | None = Header(None, alias="X-Device-ID", pattern=r"^[A-Za-z0-9._-]{8,128}$"),
    db: Session = Depends(get_db),
):
    # Same recipient admission, provider, phone/IP/device/account quotas and
    # purpose as the existing login OTP. Never reveal account existence here.
    return sms_auth.request_code(
        db, req.phone, "login", request.client.host if request.client else "unknown", device=device
    )


def customer_session(db, req):
    # Atomic challenge update is also the row lock: attempts, expiry, sender
    # trust and single consumption stay under the canonical verifier.
    challenge = sms_auth.verify_challenge(db, req, "login", report_expired_sms=True)
    if challenge.verification_method != "sms":
        db.commit()
        raise AppException("CUSTOMER_ACCOUNT_UNAVAILABLE", "请使用真实短信认证", status_code=403)
    auth_pilot.require_client(settings, "client")
    now = utcnow()
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    key = sms_auth.digest("phone-lock\0" + req.phone)
    db.execute(
        insert(SmsRateBucket)
        .values(key=key, count=0, expires_at=now + timedelta(days=2))
        .on_conflict_do_nothing(index_elements=["key"])
    )
    db.execute(
        update(SmsRateBucket)
        .where(SmsRateBucket.key == key)
        .values(expires_at=now + timedelta(days=2))
    )
    identity = db.query(PhoneIdentity).filter_by(phone=req.phone).with_for_update().first()
    if identity:
        user = db.query(User).filter_by(id=identity.user_id).with_for_update().first()
        if (
            not user
            or not user.is_active
            or identity.verification_method not in TRUSTED_PHONE_METHODS
        ):
            db.commit()  # Persist the verification attempt without changing identity.
            raise AppException(
                "CUSTOMER_ACCOUNT_UNAVAILABLE", "账户暂不可用，请联系支持", status_code=403
            )
        if user.role == "client":
            result = user
        else:
            try:
                if user.role == "admin" and settings.app_env == "staging":
                    if auth_continuous.enabled(settings):
                        auth_continuous.require_administrator(settings, user, identity)
                    else:
                        auth_pilot.require_cloud_release_admin(settings, user, identity)
                # Only the pre-existing, explicit, source-bound customer
                # projection can qualify. No B/admin role is minted by SMS.
                result = project_customer(db, user)
            except UnauthorizedException:
                db.commit()
                raise AppException(
                    "CUSTOMER_ACCOUNT_UNAVAILABLE", "账户暂不可用，请联系支持", status_code=403
                ) from None
    else:
        if db.query(User.id).filter(
            User.phone.in_((req.phone, req.phone.removeprefix("+86")))
        ).first():
            db.commit()
            raise AppException(
                "PHONE_IDENTITY_CONFLICT", "历史身份需要独立核验，不会自动合并", status_code=409
            )
        result = User(
            name="LensFlow 客户", role="client", phone=req.phone, email=None, password_hash=None
        )
        db.add(result)
        db.flush()
        db.add(
            PhoneIdentity(
                phone=req.phone, user_id=result.id, verified_at=now, verification_method="sms"
            )
        )
    challenge.consumed_at = now
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppException(
            "PHONE_IDENTITY_CONFLICT", "身份状态已改变，请重新验证", status_code=409
        ) from None
    return project_customer(db, result) if isinstance(result, User) else result


@router.post("/session")
def session(req: SessionRequest, db: Session = Depends(get_db)):
    return token_response(customer_session(db, req))
