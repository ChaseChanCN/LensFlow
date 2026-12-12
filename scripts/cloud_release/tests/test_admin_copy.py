import io
import json
import threading
from datetime import UTC, datetime, timedelta
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import pytest

from scripts.cloud_release import admin_copy as copy


class Channel:
    def __init__(self, frames):
        self.reader = io.BytesIO(b"".join(json.dumps(value).encode() + b"\n" for value in frames))
        self.sent = []

    def makefile(self, _):
        return self.reader

    def sendall(self, value):
        self.sent.append(value)


def test_unknown_result_never_replayed():
    channel = Channel([])
    rpc = copy.CopyRPC(channel, datetime.now(UTC) + timedelta(minutes=1), lambda *_: None)
    assert rpc.call("authenticate", {"password": "isolated-test-only"})["code"] == "COPY_RESULT_UNKNOWN"
    assert rpc.call("authenticate", {"password": "isolated-test-only"})["code"] == "COPY_GATE_CLOSED"
    assert len(channel.sent) == 1


def test_coarse_receipt_does_not_hold_password_and_finished_cannot_reenter():
    events = []
    channel = Channel([{"ok": True, "data": {"old_token_status": 401, "relogin_status": 200,
                       "originalServicesVerified": True, "temporaryEnvRemoved": True}}])
    rpc = copy.CopyRPC(channel, datetime.now(UTC) + timedelta(minutes=1), lambda *e: events.append(e))
    assert rpc.call("authenticate", {"password": "isolated-test-only"})["ok"]
    assert rpc.verified and "isolated-test-only" not in json.dumps(events)
    assert rpc.call("authenticate", {})["code"] == "COPY_GATE_CLOSED"


def test_auth_status_without_terminal_cleanup_and_original_health_is_not_acceptance():
    channel = Channel([{"ok": True, "data": {"old_token_status": 401, "relogin_status": 200}}])
    rpc = copy.CopyRPC(channel, datetime.now(UTC) + timedelta(minutes=1), lambda *_: None)
    assert rpc.call("authenticate", {"password": "isolated-test-only"})["ok"]
    assert not rpc.verified


@pytest.mark.parametrize("value", [{"ok": True, "data": {"access_token": "secret"}},
                                    {"ok": True, "data": {"password": "secret"}},
                                    {"ok": False, "code": "private error body"}])
def test_private_receipts_refused(value):
    with pytest.raises(RuntimeError):
        copy.projection(value)


@pytest.fixture
def page():
    class Fake:
        def __init__(self):
            self.calls = []

        def call(self, op, body):
            self.calls.append(op)
            return {"ok": True, "data": {"ready": True}}

    rpc = Fake()
    rpc.calls = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), copy.handler(rpc, "csrf-test"))
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield server, rpc
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def post(server, body, *, origin=True):
    client = HTTPConnection("127.0.0.1", server.server_port)
    headers = {"Content-Type": "application/json", "X-Preparation-CSRF": "csrf-test"}
    if origin:
        headers["Origin"] = f"http://127.0.0.1:{server.server_port}"
    client.request("POST", "/api/authenticate", json.dumps(body), headers)
    response = client.getresponse()
    status = response.status
    response.read()
    client.close()
    return status


def test_real_local_server_rejects_browser_identity_selection_and_cross_origin(page):
    server, rpc = page
    assert post(server, {"password": "isolated-test-only"}, origin=False) == 403
    assert post(server, {"password": "isolated-test-only", "user_id": 6}) == 422
    assert rpc.calls == []
    assert post(server, {"password": "isolated-test-only"}) == 200
    assert rpc.calls == ["authenticate"]


def test_live_source_and_provider_enablement_absent_from_copy_tool():
    text = copy.FILES["REMOTE"].read_text(encoding="utf-8")
    assert '"SMS_ENABLED": "false"' in text and '"WECHAT_AUTH_ENABLED": "false"' in text
    assert '"DB_PG_NAME": target["restore_database"]' in text
    assert "provision_admin" in text and "source_writes_quiesced=True" not in text
    assert "command.upgrade" not in text and '"compose"' not in text


def test_actual_frozen_source_payload_fits_transport_without_unused_pg_operations():
    pg = json.loads((copy.ORIGIN / "plan.json").read_text())["remote"]
    result = json.loads((copy.ORIGIN / "result.json").read_text())
    proof_module = copy.module(copy.FILES["PROOF"], "copy_test_real_proof")
    proof = proof_module.build_proof((copy.PREP / "plan.json").read_bytes(), (copy.PREP / "result.json").read_bytes(),
        (copy.PREP / "event-003.json").read_bytes(), (copy.PREP / "event-004.json").read_bytes(),
        expected_plan_sha256="ee5252673fdad6710ba93ed27c8e32e0aa90ff5c9d8e9f89b97c52016ef2eeda")
    value = copy.command({"remote": {"pg": pg, "proof": proof, "backupSHA256": result["backup"]["sha256"],
        "operatorSHA256": pg["hostGuard"]["operatorSHA256"], "nonce": "a"*16,
        "issuedAt": datetime.now(UTC).isoformat(), "expiresAt": (datetime.now(UTC)+timedelta(minutes=20)).isoformat()}})
    assert len(value) < 32700
    import base64
    import zlib

    payload = zlib.decompress(base64.b64decode(value.split("base64.b64decode('")[1].split("'")[0])).decode()
    compile(payload, "test-frozen-copy-payload", "exec")
    assert "def migrate_frozen_image" not in payload and "def build(plan" not in payload


def test_preexisting_env_conflict_cannot_delete_unowned_file(tmp_path):
    remote = copy.module(copy.FILES["REMOTE"], "copy_env_ownership_test")
    existing = tmp_path / "preexisting.env"
    existing.write_text("unrelated-content")
    assert remote.remove_owned_env(existing, None) is False
    assert existing.read_text() == "unrelated-content"
    with pytest.raises(RuntimeError, match="OWNERSHIP_CHANGED"):
        remote.remove_owned_env(existing, (-1, -1))
    assert existing.exists()
    metadata = existing.stat()
    assert remote.remove_owned_env(existing, (metadata.st_dev, metadata.st_ino))
    assert not existing.exists()
