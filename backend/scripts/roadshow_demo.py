"""Bounded LOCAL engineering demo. Fresh DB, synthetic identities, mock SMS only.

No public OTP endpoint, real provider, real customer or remote connection.
Private test-control file follows the existing M2 integration harness convention;
it is never a deliverable and is removed along with the database on exit.
"""

import argparse
from contextlib import ExitStack
import json
import os
import secrets
import socket
import subprocess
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
    if not control.is_relative_to(root / ".agentwork/roadshow") or control.exists():
        raise RuntimeError("Fresh owned private control path required")
    control.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lensflow-roadshow-http-") as temporary, ExitStack() as cleanup:
        folder = Path(temporary)
        os.environ.update({
            "APP_ENV": "test", "APP_DEBUG": "false", "DB_TYPE": "sqlite",
            "DB_SQLITE_PATH": str(folder / "demo.sqlite"), "STORAGE_TYPE": "local",
            "STORAGE_LOCAL_PATH": str(folder / "uploads"), "JWT_SECRET_KEY": secrets.token_hex(48),
            "BARK_DEVICE_KEY": "", "WECHAT_WORK_WEBHOOK_URL": "", "AUTH_LEGACY_PASSWORD_ENABLED": "false",
            "SMS_ENABLED": "true", "SMS_PROVIDER": "mock", "SMS_CODE_PEPPER": secrets.token_hex(48),
            "WECHAT_AUTH_ENABLED": "false", "CORS_ORIGINS": "http://127.0.0.1:5192",
            "STAGING_SYNTHETIC_LOGIN_ENABLED": "false",
        })
        import uvicorn
        from alembic import command
        from alembic.config import Config
        from app.core.config import settings
        from app.core.database import engine, SessionLocal
        from app.core.security import create_access_token, hash_password
        from app.main import app
        from app.models.booking import Booking
        from app.models.user import User
        from app.services import sms_provider
        cleanup.callback(engine.dispose)

        if Path(engine.url.database).resolve() != folder / "demo.sqlite" or settings.app_env != "test":
            raise RuntimeError("Isolation mismatch before migration")
        config = Config(str(root / "backend/alembic.ini"))
        config.set_main_option("script_location", str(root / "backend/alembic"))
        command.upgrade(config, "head")
        password = secrets.token_urlsafe(20)
        with SessionLocal() as db:
            admin = User(id=4, email="roadshow-admin@example.com", password_hash=hash_password(password), name="隔离平台审核员", role="admin")
            customer = User(id=5, name="隔离预约客户", role="client")
            db.add_all([admin, customer]); db.flush()
            db.add(Booking(id=2, client_id=5, shoot_type="historical", contact_info="synthetic only", status="pending"))
            db.commit()
            customer_token = create_access_token("5")
        state = {"ready": False, "environment": "ISOLATED_TEST_ONLY", "realProviderCalls": 0,
                 "adminEmail": "roadshow-admin@example.com", "adminPassword": password, "clientToken": customer_token,
                 "codes": {}, "database": str(folder / "demo.sqlite")}
        mutex = threading.Lock()

        def save():
            temporary_control = control.with_suffix(".writing")
            temporary_control.write_text(json.dumps(state), encoding="utf-8")
            temporary_control.replace(control)

        original = sms_provider.send_code

        def capture(phone, code, purpose, challenge_id):
            # Still invokes the existing environment-restricted in-memory Mock provider.
            original(phone, code, purpose, challenge_id)
            with mutex:
                state["codes"][phone] = {"challenge_id": challenge_id, "code": code, "purpose": purpose}
                save()

        sms_provider.send_code = capture
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        api = f"http://127.0.0.1:{listener.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        environment = {**os.environ, "LENSFLOW_ROADSHOW_API": api}
        vite_log = (folder / "vite.log").open("w", encoding="utf-8")
        vite = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--config", "vite.roadshow.config.ts"],
                                cwd=root / "frontend", env=environment, stdout=vite_log, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            deadline = time.monotonic() + 30
            while not server.started:
                if time.monotonic() > deadline:
                    raise RuntimeError("Isolated API startup timeout")
                time.sleep(.1)
            with mutex:
                state.update(ready=True, api=api, web="http://127.0.0.1:5192")
                save()
            print(json.dumps({"status": "ISOLATED_DEMO_READY", "api": api, "web": state["web"], "realProviderCalls": 0}), flush=True)
            deadline = time.monotonic() + 1800
            while time.monotonic() < deadline and not control.with_suffix(".stop").exists():
                if vite.poll() is not None:
                    raise RuntimeError("Isolated Vite stopped")
                time.sleep(.5)
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            listener.close()
            vite.terminate()
            vite.wait(timeout=10)
            vite_log.close()
            engine.dispose()
            control.unlink(missing_ok=True)
            control.with_suffix(".stop").unlink(missing_ok=True)
            print(json.dumps({"status": "ISOLATED_DEMO_STOPPED", "controlRemoved": not control.exists()}), flush=True)


if __name__ == "__main__":
    main()
