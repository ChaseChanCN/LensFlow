"""Fixed-origin WeChat HTTPS transport. No automatic platform-code retries."""

import base64
import hashlib
import json
import logging
import re
import threading
import time
from contextvars import ContextVar

import httpx

from app.core.config import settings
from app.core.exceptions import AppException
from app.schemas.sms_auth import normalize_phone

HOST = "api.weixin.qq.com"
_private_request = ContextVar("wechat_private_request", default=False)


class PrivateWechatLogFilter(logging.Filter):
    def filter(self, record):
        return not _private_request.get() and HOST not in record.getMessage()


# httpx INFO includes credential query strings; httpcore DEBUG is private too.
for _name in (
    "httpx",
    "httpcore.connection",
    "httpcore.http11",
    "httpcore.http2",
    "httpcore.proxy",
    "httpcore.socks",
):
    logging.getLogger(_name).addFilter(PrivateWechatLogFilter())


class WechatError(AppException):
    def __init__(self, code, message, *, status=503, uncertain=False, retry_after=0):
        self.uncertain = uncertain
        detail = {"same_code_retry": False, "action": "get_new_platform_codes"}
        if retry_after:
            detail["retry_after"] = retry_after
        super().__init__(code, message, detail=detail, status_code=status)


def require_config():
    if (
        not settings.wechat_auth_enabled
        or not re.fullmatch(r"wx[a-fA-F0-9]{16}", settings.wechat_app_id)
        or len(settings.wechat_app_secret) < 16
        or len(settings.wechat_auth_pepper) < 32
    ):
        raise AppException("WECHAT_NOT_CONFIGURED", "微信认证服务尚未配置", status_code=503)


def new_client():
    return httpx.Client(
        timeout=httpx.Timeout(settings.wechat_http_timeout_seconds, connect=2, pool=1),
        verify=True,
        follow_redirects=False,
        trust_env=False,
    )


def request_json(method, path, *, params=None, body=None):
    """Only called with module-owned paths; no client URL/host/proxy is accepted."""
    private = _private_request.set(True)
    started = time.monotonic()
    try:
        with new_client() as client:
            with client.stream(method, "https://" + HOST + path, params=params, json=body) as reply:
                if reply.status_code != 200:
                    raise WechatError(
                        "WECHAT_EXCHANGE_UNCERTAIN", "平台响应未能确认", uncertain=True
                    )
                data = bytearray()
                for chunk in reply.iter_bytes(chunk_size=4096):
                    data.extend(chunk)
                    if (
                        len(data) > 16384
                        or time.monotonic() - started > settings.wechat_http_timeout_seconds * 2
                    ):
                        raise WechatError(
                            "WECHAT_EXCHANGE_UNCERTAIN", "平台响应未能确认", uncertain=True
                        )
                value = json.loads(data)
                if not isinstance(value, dict):
                    raise ValueError
                return value
    except (httpx.RequestError, ValueError, UnicodeError):
        raise WechatError(
            "WECHAT_EXCHANGE_UNCERTAIN", "平台兑换结果未知，请重新取得两种凭据", uncertain=True
        ) from None
    finally:
        _private_request.reset(private)


def check_result(value):
    code = value.get("errcode", 0)
    if type(code) is not int:
        raise WechatError("WECHAT_INVALID_RESPONSE", "平台响应格式无效", uncertain=True)
    if code == 0:
        return
    if code in (40029, 40163):
        raise WechatError("WECHAT_CODE_INVALID", "平台凭据无效、已过期或已使用", status=401)
    if code == 40013:
        raise WechatError("WECHAT_APP_MISMATCH", "平台应用归属不匹配", status=403)
    if code in (40001, 40014, 42001):
        raise WechatError("WECHAT_TOKEN_INVALID", "平台服务凭据无效，请稍后重新开始")
    if code in (45009, 45011):
        raise WechatError(
            "WECHAT_PLATFORM_RATE_LIMIT",
            "平台调用已受限，请等待后重新开始",
            status=429,
            retry_after=3600 if code == 45009 else 60,
        )
    if code in (40002, 40125, 40164, 48001, 48002, 89503):
        raise WechatError("WECHAT_PLATFORM_UNAVAILABLE", "微信能力或服务端配置尚不可用")
    # Never reflect errmsg, which may include request data or infrastructure hints.
    raise WechatError("WECHAT_EXCHANGE_UNCERTAIN", "平台兑换未能确认", uncertain=True)


class WechatAPI:
    def __init__(self):
        self._lock = threading.Lock()
        self._token = None
        self._key = None
        self._expires = 0.0

    def access_token(self):
        require_config()
        key = (settings.wechat_app_id, hashlib.sha256(settings.wechat_app_secret.encode()).digest())
        if not self._lock.acquire(timeout=settings.wechat_http_timeout_seconds + 1):
            raise WechatError("WECHAT_SERVICE_BUSY", "微信认证服务繁忙", retry_after=2)
        try:
            if key == self._key and self._token and time.monotonic() < self._expires:
                return self._token
            value = request_json(
                "POST",
                "/cgi-bin/stable_token",
                body={
                    "grant_type": "client_credential",
                    "appid": settings.wechat_app_id,
                    "secret": settings.wechat_app_secret,
                    "force_refresh": False,
                },
            )
            check_result(value)
            token, seconds = value.get("access_token"), value.get("expires_in")
            if (
                not isinstance(token, str)
                or not re.fullmatch(r"[A-Za-z0-9_./+=-]{8,2048}", token)
                or type(seconds) is not int
                or not 1 <= seconds <= 7200
            ):
                raise WechatError("WECHAT_INVALID_RESPONSE", "平台服务凭据响应无效")
            self._key, self._token = key, token
            self._expires = time.monotonic() + seconds - min(60, seconds / 10)
            return token
        finally:
            self._lock.release()

    def invalidate(self):
        with self._lock:
            self._token = None
            self._expires = 0

    def openid(self, code):
        value = request_json(
            "GET",
            "/sns/jscode2session",
            params={
                "appid": settings.wechat_app_id,
                "secret": settings.wechat_app_secret,
                "js_code": code,
                "grant_type": "authorization_code",
            },
        )
        check_result(value)
        openid, session = value.get("openid"), value.get("session_key")
        try:
            if (
                not isinstance(openid, str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}", openid)
                or not isinstance(session, str)
                or len(base64.b64decode(session, validate=True)) != 16
            ):
                raise ValueError
        except (ValueError, UnicodeError):
            raise WechatError(
                "WECHAT_INVALID_RESPONSE", "微信登录证明响应无效", uncertain=True
            ) from None
        # session_key / unionid are not persisted, returned, or used as LensFlow credentials.
        return openid

    def phone(self, code, token):
        value = request_json(
            "POST",
            "/wxa/business/getuserphonenumber",
            params={"access_token": token},
            body={"code": code},
        )
        try:
            check_result(value)
        except WechatError as error:
            if error.code == "WECHAT_TOKEN_INVALID":
                self.invalidate()  # Refresh on a future request; never replay this phone code.
            raise
        info = value.get("phone_info")
        if type(value.get("errcode")) is not int or not isinstance(info, dict):
            raise WechatError("WECHAT_INVALID_RESPONSE", "手机号响应无效", uncertain=True)
        watermark = info.get("watermark")
        if not isinstance(watermark, dict) or watermark.get("appid") != settings.wechat_app_id:
            raise WechatError("WECHAT_APP_MISMATCH", "手机号应用归属不匹配", status=403)
        timestamp = watermark.get("timestamp")
        if type(timestamp) is not int or not -30 <= time.time() - timestamp <= 330:
            raise WechatError("WECHAT_CODE_INVALID", "手机号证明已过期或时钟无法核验", status=401)
        pure = info.get("purePhoneNumber")
        if (
            info.get("countryCode") != "86"
            or not isinstance(pure, str)
            or not re.fullmatch(r"1[3-9][0-9]{9}", pure)
            or info.get("phoneNumber") not in (pure, "+86" + pure, "86" + pure)
        ):
            raise WechatError("WECHAT_PHONE_UNSUPPORTED", "仅接受一致的中国大陆手机号", status=422)
        return normalize_phone(pure)


provider = WechatAPI()
