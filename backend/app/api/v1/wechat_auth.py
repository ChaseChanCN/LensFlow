"""Private validation boundary for the Mini Program identity bridge."""

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException
from starlette.requests import Request as BufferedRequest

from app.api.v1.auth import token_response
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.security import decode_access_token
from app.deps import get_current_user, oauth2_scheme
from app.models.user import User
from app.schemas.auth import TokenResponse
from app.schemas.wechat_auth import (
    WechatBindRequest,
    WechatConfirmationRequired,
    WechatErrorResponse,
    WechatLinkRequest,
    WechatLoginRequest,
    WechatPhoneLoginRequest,
    WechatRegisterRequest,
)
from app.services import wechat_auth
from app.services.customer_principal import CustomerPrincipal


class PrivateWechatRoute(APIRoute):
    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request):
            try:
                body = bytearray()
                async for chunk in request.stream():
                    if len(body) + len(chunk) > 8192:
                        raise AppException(
                            "WECHAT_INPUT_TOO_LARGE", "认证输入过大", status_code=413
                        )
                    body.extend(chunk)
                sent = False

                async def receive():
                    nonlocal sent
                    if sent:
                        return await request.receive()
                    sent = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}

                return await original(BufferedRequest(request.scope, receive))
            except RequestValidationError:
                error = AppException("WECHAT_INVALID_INPUT", "认证输入格式无效", status_code=422)
            except AppException as caught:
                error = caught
            except HTTPException as caught:
                return JSONResponse(
                    status_code=caught.status_code,
                    headers={"Cache-Control": "private, no-store", "Vary": "Authorization"},
                    content={
                        "code": "UNAUTHORIZED",
                        "message": "Authentication required",
                        "detail": "",
                    },
                )
            except Exception:
                # Debug mode must not reflect SQL, request credentials, or provider exceptions.
                error = AppException(
                    "WECHAT_AUTH_UNAVAILABLE",
                    "认证结果未能确认，请重新开始",
                    status_code=503,
                    detail={"same_code_retry": False},
                )
            headers = {"Cache-Control": "private, no-store", "Vary": "Authorization"}
            if error.status_code == 429 and isinstance(error.detail, dict):
                headers["Retry-After"] = str(error.detail.get("retry_after", 60))
            return JSONResponse(
                status_code=error.status_code,
                headers=headers,
                content={
                    "code": error.code,
                    "message": error.message,
                    "detail": error.detail,
                },
            )

        return handler


router = APIRouter(prefix="/auth/wechat", tags=["auth"], route_class=PrivateWechatRoute)
ERRORS = {
    code: {"description": description, "model": WechatErrorResponse}
    for code, description in {
        401: "Invalid platform code, confirmation proof, or old-account proof",
        403: "App mismatch or unavailable client account",
        409: "Replay or identity conflict",
        413: "Input exceeds 8 KiB",
        422: "Private validation error; input never echoed",
        429: "Rate limit; Retry-After applies to a new flow",
        503: "Unavailable or unknown outcome",
    }.items()
}


def peer(request):
    # No X-Forwarded-For/body IP trust. Configure ingress ASGI peer handling explicitly.
    return request.client.host if request.client else "unknown"


@router.post(
    "/login",
    response_model=TokenResponse,
    responses=ERRORS,
    summary="仅凭新的 wx.login code 恢复已绑定客户会话",
)
def login_existing(req: WechatLoginRequest, request: Request, db: Session = Depends(get_db)):
    return token_response(wechat_auth.login_existing(db, req, peer(request)))


@router.post(
    "/bind",
    response_model=TokenResponse,
    responses=ERRORS,
    summary="新近认证的既有客户会话显式绑定微信和已验证手机号",
)
def bind_existing(
    req: WechatBindRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    token: str = Depends(oauth2_scheme),
):
    import time

    issued = decode_access_token(token).get("iat")
    if type(issued) is not int or not 0 <= time.time() - issued <= 300:
        raise AppException(
            "AUTH_REAUTHENTICATION_REQUIRED", "请重新登录后确认关联", status_code=401
        )
    return token_response(wechat_auth.link_authenticated(db, req, current_user, peer(request)))


@router.post(
    "/phone-login",
    response_model=TokenResponse,
    responses={**ERRORS, 202: {"model": WechatConfirmationRequired}},
    summary="兑换两个独立微信 code 并登录或取得账户确认凭据",
    description="phone_code 来自 getPhoneNumber；login_code 单独来自 wx.login。"
    "200 为既有微信绑定客户的 TokenResponse；202 必须继续注册或双重证明关联。",
)
def phone_login(
    req: WechatPhoneLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    result = wechat_auth.exchange(db, req, peer(request))
    if isinstance(result, (User, CustomerPrincipal)):
        return token_response(result)
    return JSONResponse(
        status_code=202, content=WechatConfirmationRequired.model_validate(result).model_dump()
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=201,
    responses=ERRORS,
    summary="确认称呼及协议后创建统一 client 身份",
)
def register(req: WechatRegisterRequest, request: Request, db: Session = Depends(get_db)):
    return token_response(wechat_auth.register(db, req, peer(request)))


@router.post(
    "/link",
    response_model=TokenResponse,
    responses=ERRORS,
    summary="同时证明旧账户密码和微信手机号后显式关联",
)
def link(req: WechatLinkRequest, request: Request, db: Session = Depends(get_db)):
    return token_response(wechat_auth.link(db, req, peer(request)))
