"""New deployment approvals and SSH framing; no real transport or providers."""

import copy
import json
import time
from datetime import UTC, datetime, timedelta

import pytest

from scripts.auth_continuous_release import release as client


@pytest.fixture
def approved(tmp_path, monkeypatch):
    out = tmp_path / "new-local-evidence"
    out.mkdir()
    scope = tmp_path / "reviewed-scope.md"
    scope.write_text("isolated scope", encoding="utf-8")
    monkeypatch.setattr(client, "OUT", out)
    monkeypatch.setattr(client, "SCOPE", scope)
    plan = {"scopeSHA256": client.common.digest(scope), "permissions": client.PERMISSIONS}
    client.common.write_new(out / "plan.json", plan)
    now = datetime(2026, 11, 13, 6, tzinfo=UTC)
    grant = {"approved": True, "planSHA256": client.common.digest(out / "plan.json"),
             "scopeSHA256": plan["scopeSHA256"], "issuedAt": now.isoformat(),
             "expiresAt": (now + timedelta(hours=4)).isoformat(),
             "humanReference": "fresh precise user deployment approval",
             "maxSSHConnections": 1, "maxAuthentications": 1,
             "automaticRetry": False, "permissions": client.PERMISSIONS}
    return plan, grant, now


def test_runtime_unlimited_does_not_make_deployment_authorization_unlimited(approved):
    plan, grant, now = approved
    assert client.validate_grant(grant, plan, now=now)[1] - now == timedelta(hours=4)
    assert plan["permissions"]["runtimeExpiry"] is None
    for until in (now + timedelta(hours=4, seconds=1), now + timedelta(minutes=10), now):
        grant["expiresAt"] = until.isoformat()
        with pytest.raises(RuntimeError):
            client.validate_grant(grant, plan, now=now)


@pytest.mark.parametrize("field,value", [
    ("approved", False), ("planSHA256", "0" * 64), ("scopeSHA256", "0" * 64),
    ("maxSSHConnections", 2), ("maxAuthentications", True), ("automaticRetry", True),
    ("permissions", {"dailyFeeBudget": "unlimited", "migrations": 1}),
    ("humanReference", "FRESH_AUTHORIZATION_REQUIRED"),
])
def test_changed_grant_or_reused_broader_scope_is_refused(approved, field, value):
    plan, original, now = approved
    grant = copy.deepcopy(original)
    grant[field] = value
    with pytest.raises(RuntimeError):
        client.validate_grant(grant, plan, now=now)


class Channel:
    def __init__(self, payload, code=0):
        self.payload, self.code, self.closed = payload, code, False

    def settimeout(self, _): pass
    def exec_command(self, _): pass
    def sendall(self, _): pass
    def shutdown_write(self): pass
    def recv_ready(self): return bool(self.payload)
    def recv_stderr_ready(self): return False
    def exit_status_ready(self): return not self.payload
    def recv_exit_status(self): return self.code
    def recv(self, _):
        value, self.payload = self.payload, b""
        return value
    def close(self): self.closed = True


class Transport:
    def __init__(self, channel): self.channel = channel
    def open_session(self, timeout): return self.channel


def test_nonzero_exit_cannot_be_overridden_by_a_success_frame(monkeypatch):
    monkeypatch.setattr(client, "program", lambda *_: b"fixed-local-test-program")
    frame = client.PREFIX + json.dumps({"nonce": "abc", "status": "CONTINUOUS_AUTH_API_DEPLOYED"}).encode()
    channel = Channel(frame, code=1)
    with pytest.raises(RuntimeError, match="REMOTE_PROCESS_FAILED"):
        client.phase(Transport(channel), {"nonce": "abc"}, "apply", time.monotonic() + 1)
    assert channel.closed


@pytest.mark.parametrize("payload", [
    {"nonce": "other", "status": "CONTINUOUS_AUTH_API_DEPLOYED"},
    {"nonce": "abc", "environment": {"secret": "must-not-be-saved"}},
    {"nonce": "abc", "result": {"access_token": "must-not-be-saved"}},
])
def test_unbound_or_private_result_is_rejected_before_persistence(monkeypatch, payload):
    monkeypatch.setattr(client, "program", lambda *_: b"fixed-local-test-program")
    channel = Channel(client.PREFIX + json.dumps(payload).encode())
    with pytest.raises(RuntimeError, match="PRIVATE_OR_UNBOUND"):
        client.phase(Transport(channel), {"nonce": "abc"}, "apply", time.monotonic() + 1)
    assert channel.closed


def test_one_frame_is_required_and_initialization_status_is_preserved(monkeypatch):
    monkeypatch.setattr(client, "program", lambda *_: b"fixed-local-test-program")
    expected = {"nonce": "abc", "status": "CONTINUOUS_PRIVATE_DIRECTORY_CREATED"}
    frame = client.PREFIX + json.dumps(expected).encode()
    assert client.phase(Transport(Channel(frame)), {"nonce": "abc"}, "initialize", time.monotonic() + 1) == expected
    with pytest.raises(RuntimeError, match="MISSING_OR_AMBIGUOUS"):
        client.phase(Transport(Channel(frame + b"\n" + frame)), {"nonce": "abc"}, "initialize", time.monotonic() + 1)


def test_sealed_both_programs_compile_with_a_small_public_bootstrap():
    for action in ("initialize", "apply"):
        data = client.program({"nonce": "local-test"}, action)
        assert len(data) <= 256 * 1024
        assert len(client.cutover.bootstrap(data)) <= 32700
