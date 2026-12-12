"""Auth API routes: register, login, logout, me."""

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.api.private_auth import PrivateAuthRoute
from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.security import create_access_token, verify_password
from app.deps import get_current_user, oauth2_scheme
from app.models.user import User
from app.schemas.auth import (
    AuthErrorResponse,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.schemas.sms_auth import (
    BusinessAccountRegisterRequest,
    SmsCodeRequest,
    SmsCodeResponse,
    SmsLinkLoginRequest,
    SmsLoginRequest,
    SmsRegisterRequest,
)
from app.services import email_identity, sms_auth
from app.services.auth_session import revoke
from app.services.staging_synthetic_auth import reserved_synthetic_email, synthetic_login_claims

router = APIRouter(
    prefix="/auth",
    tags=["auth"],
    route_class=PrivateAuthRoute,
    responses={
        status: {"model": AuthErrorResponse} for status in (401, 403, 409, 413, 422, 429, 503)
    },
)


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=201,
    summary="+86 手机短信注册",
    description="使用 register 用途短信验证码创建客户账户；邮箱不能独立注册。",
)
def register(req: SmsRegisterRequest | UserRegisterRequest, db: Session = Depends(get_db)):
    if isinstance(req, SmsRegisterRequest):
        return token_response(sms_auth.register(db, req))
    raise ForbiddenException("邮箱不能注册，请先完成手机号短信验证")


@router.post("/business/register", response_model=TokenResponse, status_code=201)
def register_business(req: BusinessAccountRegisterRequest, db: Session = Depends(get_db)):
    return token_response(sms_auth.register_business_account(db, req))


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="手机号或已验证邮箱密码登录，也兼容短信登录",
    description="邮箱必须已由手机号账户验证绑定；角色始终来自数据库。",
)
def login(req: SmsLoginRequest | UserLoginRequest, db: Session = Depends(get_db)):
    if isinstance(req, SmsLoginRequest):
        return token_response(sms_auth.login(db, req))
    identifier = req.login_identifier.strip()
    needs_synthetic = reserved_synthetic_email(settings, identifier)
    if needs_synthetic:
        user = db.query(User).filter(User.email == identifier).first()
        if not user or not user.is_active or not verify_password(req.password, user.password_hash):
            raise UnauthorizedException(detail="Invalid account or password")
    else:
        user = email_identity.password_user(db, identifier, req.password)

    # Recheck the absolute window after password hashing, immediately before issuance.
    # Reserved names can never be repurposed into administrative accounts.
    synthetic = synthetic_login_claims(settings, db, user) if needs_synthetic else None
    token = create_access_token(
        subject=str(user.id), extra={"role": user.role, **(synthetic or {})}
    )
    return TokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
    )


def token_response(user):
    from app.services.customer_principal import token_claims

    return TokenResponse(
        access_token=create_access_token(subject=str(user.id), extra=token_claims(user)),
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/sms/codes",
    response_model=SmsCodeResponse,
    status_code=202,
    summary="获取注册或登录短信验证码",
    description="只支持 +86，不返回验证码明文；202 仅表示供应商接受提交，不表示完成验证。",
)
def request_sms_code(
    req: SmsCodeRequest,
    request: Request,
    db: Session = Depends(get_db),
    device: str | None = Header(
        default=None, alias="X-Device-ID", pattern=r"^[A-Za-z0-9._-]{8,128}$"
    ),
):
    # Use the ASGI peer; never trust a caller's arbitrary X-Forwarded-For/body IP.
    return sms_auth.request_code(
        db,
        req.phone,
        req.purpose,
        request.client.host if request.client else "unknown",
        device=device,
    )


@router.post("/sms/link-login", response_model=TokenResponse)
def link_sms_login(req: SmsLinkLoginRequest, db: Session = Depends(get_db)):
    return token_response(sms_auth.link_login(db, req))


@router.post("/logout")
def logout(
    current_user: User = Depends(get_current_user),
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    revoke(db, token, current_user)
    return {"message": "Logged out successfully"}


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user
