"""Clone request-layer contracts; no remote or real provider calls."""

import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

ROOT = Path(__file__).resolve().parents[3]
MODULE = ROOT / "deploy/cloud-release/clone_admin_auth.py"
spec = importlib.util.spec_from_file_location("clone_admin_auth_test", MODULE)
clone = importlib.util.module_from_spec(spec)
spec.loader.exec_module(clone)


@pytest.fixture
def params():
    return {"database": "lf_cr_restore_" + "a" * 16, "role": clone.APP_ROLE,
            "comment": "lensflow-cloud-release:" + "b" * 32, "source": clone.SOURCE,
            "user_id": 5, "phone_sha256": "c" * 64, "clone_jwt_sha256": "d" * 64}


@pytest.mark.parametrize("changes", [
    {"database": clone.APP_ROLE}, {"database": "postgres"}, {"database": "lf_cr_restore_../source"},
    {"role": "postgres"}, {"source": "a" * 64}, {"comment": "unknown"}, {"user_id": True},
    {"user_id": 0}, {"phone_sha256": "actual-phone"}, {"clone_jwt_sha256": "short"}, {"phone": "not-accepted"},
])
def test_refuse_source_or_unknown_target_before_any_io(params, changes):
    with pytest.raises(RuntimeError):
        clone.validate_params({**params, **changes})


@pytest.mark.parametrize("password", [None, 12345678, "short", "a" * 73, "汉" * 25, "nul\0password"])
def test_password_validation_does_not_echo(password):
    with pytest.raises(RuntimeError, match="^CLONE_PASSWORD_INPUT_INVALID$"):
        clone.validate_password(password)


class Response:
    def __init__(self, status, body=None):
        self.status_code, self.body = status, body

    def json(self):
        return self.body


class Client:
    def __init__(self, fail=None):
        self.fail = fail or {}
        self.calls = []
        self.logins = 0
        self.revoked = False

    def get(self, path, headers):
        self.calls.append(("GET", path))
        if path in self.fail:
            return self.fail[path]
        if path == "/api/v1/auth/me":
            return Response(401 if self.revoked else 200, {"id": 5, "role": "admin"})
        if path == "/api/v1/platform/companies":
            return Response(200, [])
        if path == "/api/v1/orders":
            return Response(200, [])
        return Response(403)

    def post(self, path, **kwargs):
        self.calls.append(("POST", path))
        if path in self.fail:
            return self.fail[path]
        if path == "/api/v1/auth/login":
            self.logins += 1
            self.revoked = False
            return Response(200, {"access_token": "synthetic-token-" + "x" * 30 + str(self.logins),
                                  "user": {"id": 5, "role": "admin"}})
        self.revoked = True
        return Response(200, {"message": "Logged out"})


def test_actual_normal_login_sequence_no_token_or_password_result():
    client = Client()
    result = clone._sequence(client, 5, "+8613800138000", "synthetic-password-only", 7)
    assert result["password_login_status"] == result["relogin_status"] == 200
    assert result["me_status"] == result["logout_status"] == 200 and result["old_token_status"] == 401
    assert result["company_members_status"] == result["order_detail_status"] == 403
    assert result["orders_list_status"] == 200
    assert result["layer"] == "request_layer_owned_postgres_copy"
    assert not result["deployed_server_verified"] and not result["startup_policy_verified"]
    serialized = json.dumps(result)
    assert "synthetic-token" not in serialized and "synthetic-password" not in serialized
    assert "+8613800138000" not in serialized
    assert client.calls.count(("POST", "/api/v1/auth/login")) == 2
    assert client.calls.count(("POST", "/api/v1/auth/logout")) == 2


@pytest.mark.parametrize("path,response,code", [
    ("/api/v1/auth/login", Response(401), "ADMIN_PASSWORD_LOGIN_FAILED"),
    ("/api/v1/auth/me", Response(200, {"id": 6, "role": "admin"}), "ADMIN_ME_IDENTITY_MISMATCH"),
    ("/api/v1/company/members", Response(200, []), "ADMIN_COMPANY_BOUNDARY_FAILED"),
    ("/api/v1/orders", Response(200, [{"id": 99}]), "ADMIN_ORDER_LIST_LEAKED"),
    ("/api/v1/orders/7", Response(200, {"id": 7}), "ADMIN_ORDER_DETAIL_BOUNDARY_FAILED"),
    ("/api/v1/auth/logout", Response(500), "ADMIN_LOGOUT_FAILED"),
])
def test_bad_status_or_identity_never_passes(path, response, code):
    with pytest.raises(RuntimeError, match="^" + code + "$"):
        clone._sequence(Client({path: response}), 5, "+8613800138000", "synthetic-password-only", 7)


def test_failed_sequence_attempts_cleanup_without_exporting_error():
    client = Client({"/api/v1/company/members": Response(200, [])})
    with pytest.raises(RuntimeError):
        clone._sequence(client, 5, "+8613800138000", "synthetic-password-only", 7)
    assert client.calls[-1] == ("POST", "/api/v1/auth/logout")


def test_three_attempt_cap_and_no_retry_after_success(params, monkeypatch):
    calls = []

    def failure(p, password):
        calls.append(password)
        raise RuntimeError("ADMIN_PASSWORD_LOGIN_FAILED")

    monkeypatch.setattr(clone, "request_sequence", failure)
    gate = clone.ClonePasswordGate(params)
    for _ in range(3):
        with pytest.raises(RuntimeError, match="ADMIN_PASSWORD_LOGIN_FAILED"):
            gate.submit({"password": "synthetic-password-only"})
    with pytest.raises(RuntimeError, match="CLONE_PASSWORD_ATTEMPTS_EXHAUSTED"):
        gate.submit({"password": "synthetic-password-only"})
    assert len(calls) == 3
    monkeypatch.setattr(clone, "request_sequence", lambda *_: {"verified": True})
    gate = clone.ClonePasswordGate(params)
    assert gate.submit({"password": "synthetic-password-only"}) == {"verified": True}
    with pytest.raises(RuntimeError, match="CLONE_LOGIN_ALREADY_VERIFIED"):
        gate.submit({"password": "synthetic-password-only"})


def test_browser_cannot_choose_identifier_or_authority(params):
    gate = clone.ClonePasswordGate(params)
    with pytest.raises(RuntimeError, match="CLONE_LOGIN_BODY_INVALID"):
        gate.submit({"password": "synthetic-password-only", "user_id": 6})
    assert gate.attempts == 0


@pytest.fixture
def resume_data(params):
    proof = {"userID": params["user_id"], "phoneSHA256": params["phone_sha256"], "proofSHA256": "e"*64,
             "preparationPlanSHA256": "f"*64, "resultSHA256": "1"*64,
             "issuedAt": "2026-11-10T10:00:00+00:00", "expiresAt": "2026-11-10T10:20:00+00:00"}
    prior = {"database": params["database"], "userID": 5, "proofSHA256": proof["proofSHA256"],
             "authenticationAttempts": 0, "previousConnectionClosed": True}
    verifier = SimpleNamespace(validate_proof=lambda _: None, utc=datetime.fromisoformat, ACTION="proof.audit")
    return proof, prior, verifier


@pytest.mark.parametrize("attempts", [1, 3, True, False, "0", None])
def test_resume_cannot_refund_used_or_ambiguous_attempts(params, resume_data, monkeypatch, attempts):
    proof, prior, verifier = resume_data
    prior["authenticationAttempts"] = attempts
    monkeypatch.setattr(clone, "_admit", lambda _: pytest.fail("must reject before database admission"))
    with pytest.raises(RuntimeError, match="COPY_RESUME_RECEIPT_MISMATCH"):
        clone.resume_existing_copy(params, proof, verifier, prior)


@pytest.mark.parametrize("mutation", ["none", "proof", "challenge", "grant"])
def test_resume_only_reads_bound_existing_copy(params, resume_data, monkeypatch, mutation):
    import hashlib

    proof, prior, verifier = resume_data
    payload = {"proofSHA256": proof["proofSHA256"], "preparationPlanSHA256": proof["preparationPlanSHA256"],
               "resultSHA256": proof["resultSHA256"], "challengeSHA256": hashlib.sha256(b"a"*32).hexdigest(),
               "passwordAuditID": 9, "source": "holder_real_aliyun_f2_password_initialization"}
    if mutation == "proof":
        payload["proofSHA256"] = "2"*64
    code = SimpleNamespace(id="a"*32, purpose="login", state="unknown" if mutation == "challenge" else "sent",
                           attempts=1, consumed_at=datetime.now(), verification_method="sms")
    audit_type = MagicMock()
    code_type = MagicMock()
    from sqlalchemy import column

    code_type.phone = column("phone")
    code_type.created_at = column("created_at")
    class Query:
        def __init__(self, model):
            self.model, self.kwargs = model, {}
        def filter_by(self, **kwargs):
            self.kwargs = kwargs
            return self
        def filter(self, *_):
            return self
        def all(self):
            if self.model is code_type:
                return [code]
            if self.kwargs.get("action") == verifier.ACTION:
                return [SimpleNamespace(payload=json.dumps(payload))]
            return [] if mutation == "grant" else [(1,)]
    statements = []
    class Session:
        def __enter__(self):
            return self
        def __exit__(self, *_):
            pass
        def execute(self, sql):
            statements.append(str(sql))
        def query(self, model):
            return Query(model)
        def get(self, model, key):
            assert model is audit_type and key == 9
            return SimpleNamespace(user_id=5, action="auth.password_initialized", entity_type="user", entity_id=5, payload=None)
    for name, attrs in {"app.core.database": {"SessionLocal": Session}, "app.models.audit": {"AuditLog": audit_type},
                        "app.models.sms_auth": {"SmsChallenge": code_type}}.items():
        fake = ModuleType(name)
        fake.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, fake)
    monkeypatch.setattr(clone, "_admit", lambda _: ("+8613800138000", 7))
    if mutation != "none":
        with pytest.raises(RuntimeError):
            clone.resume_existing_copy(params, proof, verifier, prior)
    else:
        result = clone.resume_existing_copy(params, proof, verifier, prior)
        assert result["copyAdministratorReused"] is True and result["sourcePromoted"] is False
    assert statements and all(sql.startswith("SET ") for sql in statements)


def test_real_current_auth_routes_in_isolated_sqlite_without_lifespan(tmp_path):
    """Real app handlers/ORM/JWT, synthetic local identity; not PG/server proof."""
    code = r'''
import importlib.util, logging, json
logging.disable(logging.CRITICAL)
from app.core.config import settings
from app.core.database import engine, SessionLocal
from app.core.security import hash_password
from app.models.base import Base
from app.models.user import User
from app.models.order import Order
from app.models.sms_auth import PhoneIdentity
from app.models.auth_session import RevokedAccessToken
from app.services.customer_workflow import utcnow
from app.main import app
from fastapi.testclient import TestClient
from contextlib import asynccontextmanager
@asynccontextmanager
async def forbidden_lifespan(_):
 raise AssertionError('lifespan must not run for copy request-layer sequence')
 yield
app.router.lifespan_context=forbidden_lifespan
Base.metadata.create_all(engine)
with SessionLocal() as db:
 db.add(User(id=5,name='Isolated admin',role='admin',phone='+8613800138000',password_hash=hash_password('synthetic-password-only')))
 db.flush()
 db.add(PhoneIdentity(phone='+8613800138000',user_id=5,verified_at=utcnow(),verification_method='trusted_migration'))
 db.add(Order(id=7,booking_id=123,client_id=5,photographer_id=111,status='WAITING_UPLOAD'))
 db.commit()
spec=importlib.util.spec_from_file_location('clone',MODULE_PATH)
clone=importlib.util.module_from_spec(spec);spec.loader.exec_module(clone)
client=TestClient(app,raise_server_exceptions=False)
try:
 result=clone._sequence(client,5,'+8613800138000','synthetic-password-only',7)
 assert result['old_token_status']==401 and result['relogin_status']==200
 assert result['company_members_status']==403 and result['order_detail_status']==403
 with SessionLocal() as db:
  assert db.query(RevokedAccessToken).count()==2
  assert db.get(User,5).role=='admin' and db.query(Order).count()==1
 print('REAL_LOCAL_AUTH_ROUTES_VERIFIED_SQLITE_ONLY')
finally:
 client.close();engine.dispose()
'''.replace("MODULE_PATH", repr(str(MODULE)))
    env = {**os.environ, "PYTHONPATH": str(ROOT / "backend"), "APP_ENV": "staging", "APP_DEBUG": "false",
           "DB_TYPE": "sqlite", "DB_SQLITE_PATH": str(tmp_path / "isolated.sqlite"),
           "STORAGE_LOCAL_PATH": str(tmp_path / "media"), "SMS_ENABLED": "false",
           "SMS_ACCESS_KEY_ID": "", "SMS_ACCESS_KEY_SECRET": "", "SMS_SECURITY_TOKEN": "",
           "WECHAT_AUTH_ENABLED": "false", "WECHAT_APP_SECRET": "", "EMAIL_ENABLED": "false",
           "EMAIL_SMTP_USERNAME": "", "EMAIL_SMTP_PASSWORD": "", "NOTIFICATIONS_ENABLED": "false",
           "AUTH_LEGACY_PASSWORD_ENABLED": "false", "STAGING_SYNTHETIC_LOGIN_ENABLED": "false",
           "JWT_SECRET_KEY": "synthetic-clone-key-" * 6}
    run = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, timeout=45, check=False)
    assert run.returncode == 0, run.stderr.decode(errors="replace")
    assert run.stdout.strip() == b"REAL_LOCAL_AUTH_ROUTES_VERIFIED_SQLITE_ONLY"
