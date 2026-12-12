"""Compiled mini-program repositories against the actual app over loopback TCP."""

# ruff: noqa: F811
import json
import os
import secrets
import shutil
import socket
import subprocess
import threading
from pathlib import Path

import uvicorn

from tests.test_unified_orders import service_case  # noqa: F401


def test_actual_wechat_repositories_use_persisted_api_data(service_case):
    from app.core.security import hash_password
    from app.main import app
    from app.models.customer_service import CustomerServiceOrder
    from app.models.sms_auth import PhoneIdentity
    from app.services.customer_workflow import utcnow

    db, photographer, customer, other, company = service_case
    password = secrets.token_urlsafe(24)
    credentials = []
    for index, user in enumerate([customer, other, photographer]):
        phone = f"+861380000000{index}"
        user.phone = phone
        user.password_hash = hash_password(password)
        db.add(PhoneIdentity(phone=phone, user_id=user.id, verified_at=utcnow(),
                             verification_method="trusted_migration"))
        credentials.append({"identifier": phone, "password": password})
    db.commit()
    root = Path(__file__).resolve().parents[2]
    client_root = root.parent / "LensFlow-Wechat"
    node = shutil.which("node") or "C:/Program Files/nodejs/node.exe"
    assert Path(node).is_file(), "Node is required for actual compiled-client integration"
    assert (client_root / "miniprogram/services/service-orders.js").is_file()
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    started = threading.Event()
    original_startup = server.startup

    async def startup(sockets=None):
        await original_startup(sockets=sockets)
        started.set()

    server.startup = startup
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        assert started.wait(10), "Owned loopback server did not start"
        payload = {"baseUrl": f"http://127.0.0.1:{port}/api/v1",
                   "clientRoot": str(client_root), "companyId": company.id,
                   "photographerId": photographer.id, "customer": credentials[0],
                   "otherCustomer": credentials[1], "photographer": credentials[2]}
        result = subprocess.run(
            [node, str(root / "scripts/verify_wechat_database_http.cjs")],
            input=json.dumps(payload), text=True, capture_output=True, timeout=45,
            env={**os.environ, "NODE_OPTIONS": ""},
        )
        assert result.returncode == 0, result.stderr
        report = json.loads(result.stdout)
        assert report["status"] == "PASS" and report["mockRepositoriesLoaded"] == 0
        assert report["requests"] >= 15
        db.expire_all()
        assert db.query(CustomerServiceOrder).count() == 2
        print(json.dumps(report))
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        listener.close()
        assert not thread.is_alive(), "Owned server did not shut down"
