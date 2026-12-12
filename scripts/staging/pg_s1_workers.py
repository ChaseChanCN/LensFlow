"""Separate-process HTTP competitors, only imported by isolated PostgreSQL tests."""


def compete(operation, payload, barrier, output):
    try:
        import httpx
        from app.core.config import settings
        from app.main import app
        from app.services import wechat_api
        from fastapi.testclient import TestClient
        from tests.test_wechat_auth import APPID, PHONE, FakeWechat

        settings.notifications_enabled = False
        settings.wechat_auth_enabled = True
        settings.wechat_app_id = APPID
        settings.wechat_app_secret = "controlled-secret-not-for-production"
        settings.wechat_auth_pepper = "controlled-wechat-pepper-" + "z" * 40
        settings.wechat_global_minute_limit = 100
        settings.wechat_global_day_limit = 10000
        settings.wechat_ip_minute_limit = 30
        settings.wechat_ip_hour_limit = 200
        fake = FakeWechat()
        if operation == "exchange":
            fake.pairs = {
                payload["phone_code"]: PHONE,
                payload["login_code"]: "s1-shared-openid",
            }
        wechat_api.provider = wechat_api.WechatAPI()
        wechat_api.new_client = lambda: httpx.Client(
            transport=httpx.MockTransport(fake),
            trust_env=False,
            follow_redirects=False,
            timeout=2,
        )
        with TestClient(app) as client:
            barrier.wait(timeout=20)
            if operation == "exchange":
                r = client.post("/api/v1/auth/wechat/phone-login", json=payload)
            elif operation == "register":
                r = client.post("/api/v1/auth/wechat/register", json=payload)
            else:
                r = client.request(
                    payload["method"],
                    payload["path"],
                    headers=payload["headers"],
                    **(
                        {"files": payload["files"]}
                        if "files" in payload
                        else {"json": payload["body"]}
                    ),
                )
            body = r.json()
            output.put(
                {
                    "status": r.status_code,
                    "id": body.get("id"),
                    "code": body.get("code"),
                    "revision": body.get("revision"),
                    "selected": body.get("selected_photo_ids"),
                    "upstreamCalls": len(fake.calls),
                }
            )
    except BaseException as error:
        output.put({"exception": type(error).__name__})
