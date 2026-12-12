"""Bounded loopback integration harness, never a deployment or debug HTTP API.

Fresh temporary SQLite/media, mock upstreams and synthetic accounts only. Test
credentials/OTP travel through an ephemeral local harness control file (not an
API response or evidence log), removed when the server exits. No paid network.
"""

import argparse
import json
import os
import secrets
import socket
import tempfile
import threading
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control-file", required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    control = Path(args.control_file).resolve()
    if not control.is_relative_to(root / ".agentwork/m2-auth") or control.exists():
        raise RuntimeError("New private M2 test control path required")
    control.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lensflow-m2-http-") as temporary:
        folder = Path(temporary)
        os.environ.update(
            {
                "APP_ENV": "test",
                "APP_DEBUG": "false",
                "DB_TYPE": "sqlite",
                "DB_SQLITE_PATH": str(folder / "test.sqlite"),
                "STORAGE_TYPE": "local",
                "STORAGE_LOCAL_PATH": str(folder / "uploads"),
                "JWT_SECRET_KEY": secrets.token_hex(48),
                "NOTIFICATIONS_ENABLED": "false",
                "BARK_DEVICE_KEY": "",
                "WECHAT_WORK_WEBHOOK_URL": "",
                "AUTH_LEGACY_PASSWORD_ENABLED": "true",
                "SMS_ENABLED": "true",
                "SMS_PROVIDER": "mock",
                "SMS_CODE_PEPPER": secrets.token_hex(48),
                "SMS_IP_HOUR_LIMIT": "200",
                "WECHAT_AUTH_ENABLED": "true",
                "WECHAT_APP_ID": "wx0123456789abcdef",
                "WECHAT_APP_SECRET": secrets.token_hex(24),
                "WECHAT_AUTH_PEPPER": secrets.token_hex(48),
                "WECHAT_IP_MINUTE_LIMIT": "30",
                "WECHAT_IP_HOUR_LIMIT": "200",
                "WECHAT_IDENTITY_HOUR_LIMIT": "50",
                "WECHAT_GLOBAL_MINUTE_LIMIT": "100",
                "STAGING_SYNTHETIC_LOGIN_ENABLED": "false",
                "CORS_ORIGINS": "http://127.0.0.1:5183",
            }
        )
        # Application is imported only AFTER all persistence/side effects are isolated.
        import uvicorn
        from alembic.config import Config

        from alembic import command
        from app.core.config import settings
        from app.core.database import SessionLocal, engine
        from app.core.security import hash_password
        from app.main import app
        from app.models.sms_auth import PhoneIdentity
        from app.models.user import User
        from app.models.wechat_auth import WechatIdentity
        from app.services import sms_provider, wechat_api, wechat_auth
        from app.services.customer_workflow import utcnow

        if (
            Path(engine.url.database).resolve() != folder / "test.sqlite"
            or settings.app_env != "test"
        ):
            raise RuntimeError("Harness isolation failed before DDL")
        command.upgrade(Config(str(root / "backend/alembic.ini")), "head")
        codes = {
            name: secrets.token_hex(24) for name in ("existingCode", "restoreCode", "unknownCode")
        }
        used, lock = set(), threading.Lock()

        class WechatFixture:
            def openid(self, code):
                from app.core.exceptions import AppException

                with lock:
                    if code in used or code not in codes.values():
                        raise AppException(
                            "WECHAT_CODE_INVALID", "Invalid synthetic code", status_code=401
                        )
                    used.add(code)
                return (
                    "openid-m2-controlled-unknown"
                    if code == codes["unknownCode"]
                    else "openid-m2-controlled-client"
                )

        wechat_api.provider = WechatFixture()
        password = secrets.token_hex(18)
        with SessionLocal() as db:
            user = User(
                name="M2 synthetic client",
                email="m2-client@example.com",
                password_hash=hash_password(password),
                role="client",
                phone="+8613800138000",
            )
            db.add(user)
            db.flush()
            db.add(PhoneIdentity(phone=user.phone, user_id=user.id, verified_at=utcnow()))
            db.add(
                WechatIdentity(
                    appid=settings.wechat_app_id,
                    openid_digest=wechat_auth.digest("openid", "openid-m2-controlled-client"),
                    user_id=user.id,
                    created_at=utcnow(),
                    consented_at=utcnow(),
                    consent_version="client-account-v1",
                )
            )
            db.commit()
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        state = {
            "test_only": True,
            "pid": os.getpid(),
            "port": port,
            "baseUrl": f"http://127.0.0.1:{port}/api/v1",
            "email": "m2-client@example.com",
            "password": password,
            **codes,
            "testRoot": str(folder),
            "maximumSeconds": 900,
        }
        state_lock = threading.Lock()

        def write_control():
            control.write_text(json.dumps(state), encoding="utf-8")

        class CapturingMock(sms_provider.MockSmsProvider):
            def send_code(self, phone, code, purpose, challenge_id):
                super().send_code(phone, code, purpose, challenge_id)
                with state_lock:
                    state["latestMockSms"] = {
                        "phone": phone,
                        "code": code,
                        "challenge_id": challenge_id,
                        "purpose": purpose,
                        "expires_at": time.time() + settings.sms_code_ttl_seconds,
                    }
                    write_control()

        sms_provider.mock = CapturingMock()
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False)
        )
        timer = threading.Timer(900, lambda: setattr(server, "should_exit", True))
        timer.daemon = True
        try:
            write_control()
            timer.start()
            print(json.dumps({"status": "ISOLATED_LOOPBACK_M2_HARNESS", "port": port}), flush=True)
            server.run(sockets=[sock])
        finally:
            timer.cancel()
            engine.dispose()
            control.unlink(missing_ok=True)
            print("M2_TEST_HARNESS_STOPPED_PRIVATE_CONTROL_REMOVED", flush=True)


if __name__ == "__main__":
    main()
