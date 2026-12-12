"""Bounded auth inputs and redacted errors, including FastAPI validation failures."""

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException
from starlette.requests import Request

from app.core.exceptions import AppException


class PrivateAuthRoute(APIRoute):
    invalid_code = "AUTH_INVALID_INPUT"
    unavailable_code = "AUTH_UNAVAILABLE"
    max_body_bytes = 8192

    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request):
            try:
                body = bytearray()
                async for chunk in request.stream():
                    if len(body) + len(chunk) > self.max_body_bytes:
                        raise AppException("AUTH_INPUT_TOO_LARGE", "认证输入过大", status_code=413)
                    body.extend(chunk)
                sent = False

                async def receive():
                    nonlocal sent
                    if sent:
                        return await request.receive()
                    sent = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}

                return await original(Request(request.scope, receive))
            except RequestValidationError:
                error = AppException(self.invalid_code, "认证输入格式无效", status_code=422)
            except AppException as caught:
                error = caught
            except HTTPException as caught:
                headers = {"Cache-Control": "private, no-store", "Vary": "Authorization"}
                if caught.status_code == 401:
                    headers["WWW-Authenticate"] = "Bearer"
                return JSONResponse(
                    status_code=caught.status_code,
                    headers=headers,
                    content={
                        "code": "UNAUTHORIZED"
                        if caught.status_code == 401
                        else "AUTH_REQUEST_REJECTED",
                        "message": "Authentication required"
                        if caught.status_code == 401
                        else "Authentication request rejected",
                        "detail": "",
                    },
                )
            except Exception:
                error = AppException(
                    self.unavailable_code, "认证结果未能确认，请安全重试", status_code=503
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
