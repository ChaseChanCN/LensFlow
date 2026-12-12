import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import threading
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import pytest

from scripts.cloud_release import prepare_account as p

spec = importlib.util.spec_from_file_location("prep_helper_tests", p.HELPER)
helper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helper)


@pytest.mark.parametrize("body", [None, [], {"op": "reset"}, {"op": "send", "phone": "other"},
                                   {"op": "status", "user_id": 5},
                                   {"op": "initialize", "code": "123456", "password": "short", "confirm": "short"},
                                   {"op": "initialize", "code": 123456, "password": "test-password", "confirm": "test-password"},
                                   {"op": "initialize", "code": "123456", "password": "汉" * 25, "confirm": "汉" * 25},
                                   {"op": "initialize", "code": "123456", "password": "test-password", "confirm": "different"}])
def test_reject_unapproved_or_unsafe_requests(body):
    with pytest.raises(RuntimeError):
        helper.validate_request(body)


def test_valid_no_destination_or_authority_fields():
    assert helper.validate_request({"op": "send"}) == "send"
    assert helper.validate_request({"op": "initialize", "code": "123456", "password": "Local-test-only", "confirm": "Local-test-only"}) == "initialize"


@pytest.mark.parametrize("value", [{"ok": True, "data": {"password": "secret"}},
                                    {"ok": False, "code": "secret with spaces"},
                                    {"ok": True, "data": {"maskedPhone": "+8615800002836"}},
                                    {"ok": True, "data": {"maxSMS": 2}}])
def test_rpc_cannot_export_private_values(value):
    with pytest.raises(RuntimeError):
        p.public_result(value)


class Channel:
    def __init__(self, responses):
        self.stream = io.BytesIO(b"".join(json.dumps(x).encode() + b"\n" for x in responses))
        self.sent = []

    def makefile(self, _):
        return self.stream

    def sendall(self, body):
        self.sent.append(body)


def test_paid_send_never_replayed_even_when_result_unknown():
    channel = Channel([])
    rpc = p.RPC(channel, datetime.now(UTC) + timedelta(minutes=1), lambda *_: None)
    assert rpc.call("send", {})["code"] == "RPC_RESULT_UNKNOWN"
    assert rpc.call("send", {})["code"] == "PREPARATION_EXPIRED"
    assert len(channel.sent) == 1


def test_one_send_and_no_calls_after_initialized():
    channel = Channel([{"ok": True, "data": {"sent": True}},
                       {"ok": True, "data": {"initialized": True, "promoted": False}}])
    rpc = p.RPC(channel, datetime.now(UTC) + timedelta(minutes=1), lambda *_: None)
    assert rpc.call("send", {})["ok"]
    assert rpc.call("send", {})["code"] == "OPERATION_BUDGET"
    assert rpc.call("initialize", {"code": "123456", "password": "test-password", "confirm": "test-password"})["ok"]
    assert rpc.call("initialize", {})["code"] == "PREPARATION_FINISHED"
    assert len(channel.sent) == 2


@pytest.fixture
def local_page():
    class FakeRPC:
        def __init__(self):
            self.calls = []

        def call(self, op, body):
            self.calls.append((op, body))
            return {"ok": True, "data": {"ready": True}}

    rpc = FakeRPC()
    server = ThreadingHTTPServer(("127.0.0.1", 0), p.handler_for(rpc, "unit-test-csrf"))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, rpc
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def post(server, body, *, origin=True, csrf=True, path="/api/send"):
    client = HTTPConnection("127.0.0.1", server.server_port)
    headers = {"Content-Type": "application/json"}
    if origin:
        headers["Origin"] = f"http://127.0.0.1:{server.server_port}"
    if csrf:
        headers["X-Preparation-CSRF"] = "unit-test-csrf"
    client.request("POST", path, json.dumps(body), headers)
    response = client.getresponse()
    result = response.status, json.loads(response.read())
    client.close()
    return result


@pytest.mark.parametrize("origin,csrf", [(False, True), (True, False), (False, False)])
def test_browser_cross_origin_or_no_csrf_never_reaches_rpc(local_page, origin, csrf):
    server, rpc = local_page
    assert post(server, {}, origin=origin, csrf=csrf)[0] == 403
    assert not rpc.calls


@pytest.mark.parametrize("body", [{"user_id": 6}, {"op": "send"}, {"phone": "other"}, []])
def test_browser_cannot_select_identity_or_rpc_operation(local_page, body):
    server, rpc = local_page
    assert post(server, body)[0] == 422
    assert not rpc.calls


def test_actual_loopback_page_asset_security_and_only_manual_actions(local_page):
    server, rpc = local_page
    client = HTTPConnection("127.0.0.1", server.server_port)
    client.request("GET", "/")
    response = client.getresponse()
    html = response.read().decode()
    assert response.status == 200 and 'type="password"' in html
    assert "no-store" in response.headers["Cache-Control"]
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert not rpc.calls
    client.close()
    assert post(server, {})[0] == 200
    assert rpc.calls == [("send", {})]


def test_no_expired_row_cleanup_or_role_assignment_or_persistent_secret():
    source = p.HELPER.read_text(encoding="utf-8")
    assert "delete(" not in source and "request_code(" not in source
    assert '.values(password_hash=' in source and 'User.password_hash.is_(None)' in source
    assert "verify_challenge" in source and "challenge.consumed_at" in source
    assert "finish(" not in source and '.values(role=' not in source
    ui = (p.UI / "ui.js").read_text(encoding="utf-8")
    assert "localStorage" not in ui and "sessionStorage" not in ui
    assert "form').reset()" in ui


def test_actual_archived_f2_orm_otp_cas_transaction_in_isolated_sqlite(tmp_path):
    """Runs old real ORM and OTP code; fake sender, never a platform/send claim."""
    archive = p.ROOT / "artifacts/roadshow/20261103-113150-32e5191f538f/context.tar"
    with tarfile.open(archive) as package:
        for member in package.getmembers():
            if member.isfile() and member.name.startswith("backend/app/") and member.name.endswith(".py"):
                target = tmp_path / member.name
                assert target.resolve().is_relative_to(tmp_path.resolve())
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(package.extractfile(member).read())
    helper_path = tmp_path / "helper.py"
    helper_path.write_bytes(p.HELPER.read_bytes())
    code = r'''
import hashlib, importlib.util, secrets, logging
logging.disable(logging.CRITICAL)
from datetime import UTC, datetime, timedelta
from sqlalchemy import text
from app.core.config import settings
from app.core.database import engine, SessionLocal
import app.models
from app.models.base import Base
from app.models.user import User
from app.models.sms_auth import PhoneIdentity, SmsChallenge, SmsRateBucket
from app.models.audit import AuditLog
from app.core.security import verify_password
from app.services import sms_provider, sms_auth
from app.services.customer_workflow import utcnow
spec=importlib.util.spec_from_file_location('helper','helper.py')
helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
settings.app_env='test';settings.sms_provider='mock';settings.sms_enabled=True
settings.sms_code_pepper=secrets.token_urlsafe(48)
captured={}
def sender(phone,code,purpose,cid): captured.update(phone=phone,code=code,purpose=purpose,cid=cid)
sms_provider.send_code=sender
phone='+8613800138000'
Base.metadata.create_all(engine)
with engine.begin() as c:
 c.execute(text('CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)'))
 c.execute(text("INSERT INTO alembic_version VALUES ('f2b4c6d8e090')"))
with SessionLocal() as db:
 u=User(name='Isolated holder',role='client',phone=phone)
 db.add(u);db.flush();uid=u.id
 db.add(PhoneIdentity(phone=phone,user_id=uid,verified_at=utcnow()))
 # Expired unrelated rows prove no cleanup side effects.
 db.add(SmsRateBucket(key='a'*64,count=1,expires_at=utcnow()-timedelta(days=5)))
 db.add(SmsChallenge(id='b'*32,phone='+8613900139000',purpose='login',code_digest='c'*64,
 state='failed',attempts=0,created_at=utcnow()-timedelta(days=5),expires_at=utcnow()-timedelta(days=4)))
 db.commit()
now=datetime.now(UTC)
params=dict(userID=uid,phoneSHA256=hashlib.sha256(phone.encode()).hexdigest(),issuedAt=(now-timedelta(seconds=1)).isoformat(),expiresAt=(now+timedelta(minutes=5)).isoformat())
s=helper.Preparation(params)
assert s.handle({'op':'status'})['canInitialize']
assert s.handle({'op':'send'})['sent']
assert captured['phone']==phone and captured['purpose']=='login'
try: s.handle({'op':'send'})
except RuntimeError as e: assert str(e)=='OPERATION_BUDGET'
else: raise AssertionError('second send accepted')
wrong='000000' if captured['code']!='000000' else '111111'
try:s.handle(dict(op='initialize',code=wrong,password='Isolated-only-password',confirm='Isolated-only-password'))
except Exception:pass
else:raise AssertionError('wrong OTP accepted')
with SessionLocal() as db:
 assert db.get(User,uid).password_hash is None
 assert db.get(SmsChallenge,captured['cid']).consumed_at is None
 assert db.get(SmsChallenge,captured['cid']).attempts==1
# A conflicting User.phone change between eligibility and CAS cannot set a password.
original_verify=sms_auth.verify_challenge
def concurrent_phone_change(db,request,purpose):
 challenge=original_verify(db,request,purpose)
 db.execute(text('UPDATE users SET phone=:phone WHERE id=:uid'),dict(phone='+8613900139000',uid=uid))
 return challenge
sms_auth.verify_challenge=concurrent_phone_change
try:s.handle(dict(op='initialize',code=captured['code'],password='Isolated-only-password',confirm='Isolated-only-password'))
except RuntimeError as e:assert str(e)=='PASSWORD_ALREADY_EXISTS'
else:raise AssertionError('changed phone accepted')
sms_auth.verify_challenge=original_verify
with SessionLocal() as db:
 assert db.get(User,uid).password_hash is None and db.get(User,uid).phone==phone
 assert db.get(SmsChallenge,captured['cid']).consumed_at is None
result=s.handle(dict(op='initialize',code=captured['code'],password='Isolated-only-password',confirm='Isolated-only-password'))
assert result['initialized'] and not result['promoted']
with SessionLocal() as db:
 u=db.get(User,uid);assert u.role=='client' and verify_password('Isolated-only-password',u.password_hash)
 assert db.get(SmsChallenge,captured['cid']).consumed_at is not None
 assert db.get(SmsChallenge,captured['cid']).attempts==2
 assert db.get(SmsChallenge,'b'*32) is not None and db.get(SmsRateBucket,'a'*64) is not None
 assert db.query(PhoneIdentity).count()==1 and db.query(AuditLog).one().payload is None
try:s.handle(dict(op='initialize',code=captured['code'],password='different-password',confirm='different-password'))
except RuntimeError as e:assert str(e)=='PASSWORD_ALREADY_EXISTS'
else:raise AssertionError('existing password overwritten')
engine.dispose()
print('F2_ORM_OTP_CAS_ISOLATED_VERIFIED_NO_REAL_SEND')
'''
    env = {**os.environ, "PYTHONPATH": str(tmp_path / "backend"), "APP_ENV": "test", "APP_DEBUG": "false", "DB_TYPE": "sqlite",
           "DB_SQLITE_PATH": str(tmp_path / "test.sqlite"), "STORAGE_LOCAL_PATH": str(tmp_path / "media"),
           "SMS_ENABLED": "false", "WECHAT_AUTH_ENABLED": "false", "WECHAT_APP_SECRET": "",
           "SMS_ACCESS_KEY_ID": "", "SMS_ACCESS_KEY_SECRET": "", "JWT_SECRET_KEY": "isolated-test-key-" * 5}
    result = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env, capture_output=True, timeout=45, check=False)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert result.stdout.strip() == b"F2_ORM_OTP_CAS_ISOLATED_VERIFIED_NO_REAL_SEND"
