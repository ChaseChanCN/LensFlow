"""Isolated Phase A safety checks. No Docker, PostgreSQL, SSH or HTTP is contacted."""

import base64
import hashlib
import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.cloud_release import preflight as client

REMOTE_PATH = Path(__file__).resolve().parents[3] / "deploy/cloud-release/remote_preflight.py"
spec = importlib.util.spec_from_file_location("cloud_release_readonly_collector", REMOTE_PATH)
remote = importlib.util.module_from_spec(spec)
spec.loader.exec_module(remote)
NOW = datetime(2026, 11, 10, 2, 0, tzinfo=UTC)
NONCE = "a" * 32


def grant():
    return {
        "approved": True, "planSHA256": "plan", "scopeSHA256": "scope",
        "issuedAt": (NOW - timedelta(minutes=1)).isoformat(),
        "expiresAt": (NOW + timedelta(hours=3)).isoformat(),
        "humanReference": "current explicit user scope",
        "maxSSHConnections": 1, "maxAuthentications": 1,
        "automaticRetry": False, "remoteStateWrites": 0, "deploymentAuthorized": False,
    }


def frame(**parts):
    value = {"schemaVersion": 1, "nonce": NONCE, "remoteStateWrites": 0,
             "deploymentAuthorized": False, "status": "READONLY_VERIFIED", **parts}
    return client.PREFIX + json.dumps(value).encode() + b"\n"


@pytest.fixture
def local_plan(tmp_path, monkeypatch):
    """Freeze only disposable test inputs; never touch real approval/evidence paths."""
    monkeypatch.setattr(client, "ROOT", tmp_path)
    script = tmp_path / "scripts/cloud_release/preflight.py"
    script.parent.mkdir(parents=True)
    script.write_text("# disposable client binding\n", encoding="utf-8")
    monkeypatch.setattr(client, "__file__", str(script))
    collector = tmp_path / "deploy/cloud-release/remote_preflight.py"
    collector.parent.mkdir(parents=True)
    collector.write_text("result = 1\n", encoding="utf-8")
    scope = collector.with_name("READONLY_SCOPE.md")
    scope.write_text("disposable readonly scope\n", encoding="utf-8")
    monkeypatch.setattr(client, "REMOTE", collector)
    monkeypatch.setattr(client, "SCOPE", scope)
    out = tmp_path / "docs/handoff/cloud-release-evidence/test-only"
    client.prepare(out)
    value = grant()
    value.update(planSHA256=client.digest(out / "plan.json"), scopeSHA256=client.digest(scope),
                 issuedAt=(datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
                 expiresAt=(datetime.now(UTC) + timedelta(hours=1)).isoformat())
    client.write_new(out / "grant.json", value)
    return out


def test_valid_grant_is_bounded_readonly():
    client.validate_grant(grant(), "plan", "scope", NOW)


@pytest.mark.parametrize("field,value,code", [
    ("approved", False, "EXACT_FRESH_APPROVAL_REQUIRED"),
    ("planSHA256", "other", "EXACT_FRESH_APPROVAL_REQUIRED"),
    ("scopeSHA256", "other", "EXACT_FRESH_APPROVAL_REQUIRED"),
    ("maxSSHConnections", 2, "READONLY_SINGLE_CONNECTION_BOUNDARY_REQUIRED"),
    ("maxAuthentications", 2, "READONLY_SINGLE_CONNECTION_BOUNDARY_REQUIRED"),
    ("automaticRetry", True, "READONLY_SINGLE_CONNECTION_BOUNDARY_REQUIRED"),
    ("remoteStateWrites", 1, "READONLY_SINGLE_CONNECTION_BOUNDARY_REQUIRED"),
    ("deploymentAuthorized", True, "READONLY_SINGLE_CONNECTION_BOUNDARY_REQUIRED"),
    ("humanReference", "CURRENT_USER_AUTHORIZATION_REQUIRED", "CURRENT_AUTHORIZATION_REFERENCE_REQUIRED"),
])
def test_changed_grant_is_rejected(field, value, code):
    value_grant = grant()
    value_grant[field] = value
    with pytest.raises(RuntimeError, match=code):
        client.validate_grant(value_grant, "plan", "scope", NOW)


@pytest.mark.parametrize("start,end,code", [
    (NOW, NOW + timedelta(hours=4, seconds=1), "APPROVAL_WINDOW_EXPIRED_OR_TOO_LONG"),
    (NOW - timedelta(hours=2), NOW, "APPROVAL_WINDOW_EXPIRED_OR_TOO_LONG"),
    (NOW + timedelta(seconds=1), NOW + timedelta(hours=1), "APPROVAL_WINDOW_EXPIRED_OR_TOO_LONG"),
    (NOW - timedelta(seconds=1), NOW + timedelta(seconds=190), "INSUFFICIENT_REMAINING_APPROVAL_WINDOW"),
])
def test_invalid_approval_windows(start, end, code):
    value = grant()
    value.update(issuedAt=start.isoformat(), expiresAt=end.isoformat())
    with pytest.raises(RuntimeError, match=code):
        client.validate_grant(value, "plan", "scope", NOW)


@pytest.mark.parametrize("value", ["2026-11-10T02:00:00", "2026-11-10T10:00:00+08:00"])
def test_utc_requires_explicit_utc_offset(value):
    with pytest.raises(RuntimeError, match="ABSOLUTE_UTC_REQUIRED"):
        client.utc(value)


def test_numeric_resource_bytes_are_not_mistaken_for_phone():
    result = client.parse_output(frame(sections={"memoryBytes": 15800000000,
                                                 "diskBytes": 13400000000}), NONCE)
    assert result["sections"]["memoryBytes"] == 15800000000


@pytest.mark.parametrize("parts", [
    {"sections": {"nested": [{"password_hash": "private"}]}},
    {"sections": {"Env": []}},
    {"sections": {"APPSECRET": "private"}},
    {"sections": {"OpenID": "private"}},
    {"sections": {"any": "+8615800000000"}},
    {"sections": {"any": "customer phone: 15800000000"}},
])
def test_private_fields_and_full_phone_text_are_not_preserved(parts):
    with pytest.raises(RuntimeError, match="REMOTE_RESULT_PRIVATE_FIELD_REJECTED"):
        client.parse_output(frame(**parts), NONCE)


def test_masked_labels_and_hashes_are_allowed():
    value = client.parse_output(frame(sections={"maskedLabel": "158****2836",
        "sha256": "a15800000000b" + "0" * 52}), NONCE)
    assert value["sections"]["maskedLabel"] == "158****2836"


@pytest.mark.parametrize("raw,code", [
    (b"", "REMOTE_RESULT_MISSING_OR_AMBIGUOUS"),
    (frame() + frame(), "REMOTE_RESULT_MISSING_OR_AMBIGUOUS"),
    (frame(nonce="b" * 32), "REMOTE_READONLY_RESULT_BOUNDARY_INVALID"),
    (frame(remoteStateWrites=1), "REMOTE_READONLY_RESULT_BOUNDARY_INVALID"),
    (frame(deploymentAuthorized=True), "REMOTE_READONLY_RESULT_BOUNDARY_INVALID"),
    (frame(status="DEPLOYED"), "REMOTE_RESULT_STATUS_INVALID"),
    (b"x" * (512 * 1024 + 1), "REMOTE_OUTPUT_BUDGET"),
], ids=["missing", "duplicate", "nonce", "writes", "deployment", "status", "oversized"])
def test_output_envelope_fails_closed(raw, code):
    with pytest.raises(RuntimeError, match=code):
        client.parse_output(raw, NONCE)


def test_prepare_and_load_use_only_temp_inputs(local_plan):
    plan, source = client.load_bound(local_plan)
    assert plan["remoteStateWrites"] == 0
    assert "result = 1" in source
    assert not (local_plan / "connection-start.json").exists()
    assert not (local_plan / "result.json").exists()


def test_existing_evidence_is_never_overwritten(local_plan):
    with pytest.raises(RuntimeError, match="EVIDENCE_DIRECTORY_EXISTS_NO_OVERWRITE"):
        client.prepare(local_plan)
    with pytest.raises(FileExistsError):
        client.write_new(local_plan / "plan.json", {"changed": True})


def test_evidence_cannot_escape_owned_boundary(tmp_path):
    with pytest.raises(RuntimeError, match="NEW_EVIDENCE_DIRECTORY_REQUIRED"):
        client.evidence_path(tmp_path)


def test_mutated_source_is_rejected_before_connection(local_plan):
    client.REMOTE.write_text("changed = True\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="FROZEN_SOURCE_OR_SCOPE_CHANGED"):
        client.load_bound(local_plan)


@pytest.mark.parametrize("field,value,code", [
    ("maxSSHConnections", 2, "PLAN_CONNECTION_OR_TIMEOUT_BOUNDARY_CHANGED"),
    ("maxAuthentications", 2, "PLAN_CONNECTION_OR_TIMEOUT_BOUNDARY_CHANGED"),
    ("clientTimeoutSeconds", 3600, "PLAN_CONNECTION_OR_TIMEOUT_BOUNDARY_CHANGED"),
    ("remoteTimeoutSeconds", 3600, "PLAN_CONNECTION_OR_TIMEOUT_BOUNDARY_CHANGED"),
    ("ssh", {"host": "another-host"}, "FIXED_SSH_TARGET_CHANGED"),
    ("remoteSourceSHA256", "0" * 64, "BOUND_REMOTE_SOURCE_CHANGED"),
])
def test_mutated_plan_boundaries(local_plan, field, value, code):
    path = local_plan / "plan.json"
    plan = json.loads(path.read_text())
    plan[field] = value
    path.write_text(json.dumps(plan), encoding="utf-8")
    with pytest.raises(RuntimeError, match=code):
        client.load_bound(local_plan)


def test_consumed_ledger_never_retries_or_prompts(local_plan, monkeypatch):
    client.write_new(local_plan / "connection-start.json", {"consumed": True})
    monkeypatch.setattr(client.getpass, "getpass", lambda *_: pytest.fail("password prompt"))
    monkeypatch.setattr(client.socket, "create_connection", lambda *_args, **_kw: pytest.fail("network"))
    with pytest.raises(RuntimeError, match="CONSUMED_CONNECTION_MUST_NOT_RETRY"):
        client.execute(local_plan)


def test_no_tty_does_not_consume_connection(local_plan, monkeypatch):
    monkeypatch.setattr(client.sys, "stdin", SimpleNamespace(isatty=lambda: False))
    monkeypatch.setattr(client.socket, "create_connection", lambda *_args, **_kw: pytest.fail("network"))
    with pytest.raises(RuntimeError, match="NATIVE_TTY_PASSWORD_REQUIRED_NO_CONNECTION"):
        client.execute(local_plan)
    assert not (local_plan / "connection-start.json").exists()


@pytest.mark.parametrize("failure,auth_count,expected", [
    ("pin", 0, "NOT_VERIFIED"),
    ("authentication", 1, "NOT_VERIFIED"),
    (None, 1, "READONLY_VERIFIED"),
])
def test_one_shot_transport_checks_pin_before_auth_and_never_reconnects(
    local_plan, monkeypatch, failure, auth_count, expected,
):
    """A fake transport verifies ordering; socket.create_connection never opens a socket."""
    calls = []
    nonce = json.loads((local_plan / "plan.json").read_text())["nonce"]
    payload = frame(nonce=nonce)

    class Channel:
        sent = False
        def settimeout(self, *_a): pass
        def set_combine_stderr(self, value): assert value is False
        def exec_command(self, command):
            assert command.startswith("/usr/bin/python3 -c")
        def shutdown_write(self): pass
        def recv_ready(self): return not self.sent
        def recv(self, *_a):
            self.sent = True
            return payload
        def recv_stderr_ready(self): return False
        def exit_status_ready(self): return True
        def recv_exit_status(self): return 0
        def close(self): calls.append("channel-close")

    class Transport:
        def __init__(self, _sock): pass
        def get_security_options(self): return SimpleNamespace()
        def start_client(self, **_kw): calls.append("handshake")
        def get_remote_server_key(self): return Key()
        def auth_password(self, user, password, fallback):
            assert calls[-1] == "pin" and user == "root" and fallback is False
            assert password == "disposable-test-password"
            calls.append("auth")
            if failure == "authentication":
                raise RuntimeError("AUTHENTICATION_FAILED_NO_RETRY")
        def is_authenticated(self): return True
        def open_session(self, **_kw): return Channel()
        def close(self): calls.append("transport-close")

    def pin(_key):
        calls.append("pin")
        if failure == "pin":
            raise RuntimeError("PINNED_HOST_KEY_MISMATCH_NO_AUTHENTICATION")

    def socket_factory(*_a, **_kw):
        calls.append("socket")
        return SimpleNamespace(close=lambda: calls.append("socket-close"))

    monkeypatch.setitem(sys.modules, "paramiko", SimpleNamespace(Transport=Transport))
    monkeypatch.setattr(client.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(client.getpass, "getpass", lambda *_a: "disposable-test-password")
    monkeypatch.setattr(client.socket, "create_connection", socket_factory)
    monkeypatch.setattr(client, "pinned_key", pin)
    code = client.execute(local_plan)
    result = json.loads((local_plan / "result.json").read_text())
    assert calls.count("socket") == 1 and calls.count("auth") == auth_count
    assert result["status"] == expected and result["connectionClosed"] is True
    assert code == (0 if expected == "READONLY_VERIFIED" else 2)
    assert "disposable-test-password" not in (local_plan / "result.json").read_text()
    with pytest.raises(RuntimeError, match="CONSUMED_CONNECTION_MUST_NOT_RETRY"):
        client.execute(local_plan)
    assert calls.count("socket") == 1


class Key:
    def __init__(self, name="ssh-ed25519", value=b"test-only-key"):
        self.name, self.value = name, value

    def get_name(self):
        return self.name

    def asbytes(self):
        return self.value


def test_host_pin_checks_both_key_type_and_digest(monkeypatch):
    key = Key()
    fingerprint = "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
    monkeypatch.setattr(client, "HOST_KEY", fingerprint)
    client.pinned_key(key)
    for wrong in (Key("ssh-rsa"), Key(value=b"wrong")):
        with pytest.raises(RuntimeError, match="PINNED_HOST_KEY_MISMATCH_NO_AUTHENTICATION"):
            client.pinned_key(wrong)


def test_remote_source_compiles_and_command_is_bounded():
    text = REMOTE_PATH.read_text(encoding="utf-8")
    compile(text, str(REMOTE_PATH), "exec")
    assert len(client.remote_command("PREFLIGHT_NONCE=" + repr(NONCE) + "\n" + text)) <= 32700


def test_collector_subprocess_disconnects_stdin_and_rejects_failure(monkeypatch):
    calls = []
    def invoke(args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(returncode=0, stdout=b"safe", stderr=b"private")
    monkeypatch.setattr(remote.subprocess, "run", invoke)
    assert remote.run(["fixed-command"]) == "safe"
    assert calls[0][1]["stdin"] is remote.subprocess.DEVNULL
    monkeypatch.setattr(remote.subprocess, "run", lambda *_a, **_kw:
                        SimpleNamespace(returncode=1, stdout=b"secret", stderr=b"secret"))
    with pytest.raises(remote.Blocked, match="READONLY_COMMAND_FAILED"):
        remote.run(["fixed-command"])


@pytest.mark.parametrize("sql", ["UPDATE users SET role='admin'", "SELECT 1; DROP TABLE users", "COPY users TO STDOUT"])
def test_query_rejects_mutating_sql_before_docker(sql, monkeypatch):
    monkeypatch.setattr(remote, "docker", lambda *_args: pytest.fail("Docker was called"))
    with pytest.raises(remote.Blocked, match="NON_READONLY_SQL_FORBIDDEN"):
        remote.query("test-id", sql)


def test_query_has_readonly_transaction_and_fixed_database(monkeypatch):
    calls = []
    monkeypatch.setattr(remote, "docker", lambda args, timeout=12: calls.append((args, timeout)) or '{"one":1}')
    assert remote.query("test-id", "SELECT json_build_object('one',1)") == {"one": 1}
    args, timeout = calls[0]
    assert args[:3] == ["exec", "test-id", "psql"]
    assert "-X" in args and "-w" in args
    assert args[args.index("-d") + 1] == remote.PROJECT + "_app"
    assert args[-1].startswith("BEGIN READ ONLY;")
    assert "statement_timeout='5s'" in args[-1] and "lock_timeout='1s'" in args[-1]
    assert timeout == 15


def test_pre_f3_identity_query_does_not_claim_trusted_identity():
    columns = {"users": {"id", "role", "phone", "password_hash", "is_active"},
               "phone_identities": {"phone", "user_id", "verified_at"}, "alembic_version": {"version_num"}}
    sql = remote.identity_sql(columns)
    assert "'phoneIdentityTrusted',NULL::boolean" in sql
    assert "'pre_f3_unclassified'" in sql
    assert "verification_method" not in sql


def test_identity_sql_only_returns_fixed_masked_target_projection():
    columns = {"users": {"id", "role", "phone", "password_hash", "is_active"},
        "phone_identities": {"phone", "user_id", "verified_at", "verification_method"},
        "company_memberships": {"user_id", "company_id", "id", "role", "status"}}
    sql = remote.identity_sql(columns)
    assert "'hasPassword',coalesce(length(u.password_hash),0)>0" in sql
    assert "'maskedLabel',t.label" in sql
    assert "'phone'," not in sql and "'password_hash'," not in sql
    assert "'pre_f3_unclassified'" not in sql
    assert "'source',(SELECT p.verification_method" in sql


@pytest.mark.parametrize("counts", [{"photos.order_id": 1}, {}, {"status": "NOT_VERIFIED"}, {"photos.order_id": False}])
def test_database_integrity_does_not_pass_unverified_or_orphans(counts):
    with pytest.raises(remote.Blocked, match="DATABASE_ORPHANS_OR_INTEGRITY_NOT_VERIFIED"):
        remote.require_database_integrity({"metadata": {"invalidConstraints": 0}, "orphanCounts": counts})


def test_database_unvalidated_constraints_block():
    with pytest.raises(remote.Blocked, match="DATABASE_UNVALIDATED_CONSTRAINTS"):
        remote.require_database_integrity({"metadata": {"invalidConstraints": 1},
                                           "orphanCounts": {"photos.order_id": 0}})


def test_database_integrity_accepts_verified_zero_counts():
    remote.require_database_integrity({"metadata": {"invalidConstraints": 0},
                                      "orphanCounts": {"photos.order_id": 0, "orders.client_id": 0}})


def http_probes():
    return [{"status": code, "tlsVerified": i >= 3}
            for i, code in enumerate([200, 200, 401, 200, 200])]


@pytest.mark.parametrize("index,code", [(0, 500), (1, 503), (2, 200), (3, 301), (4, "NOT_VERIFIED")])
def test_http_unhealthy_or_redirects_block(index, code):
    probes = http_probes()
    probes[index]["status"] = code
    with pytest.raises(remote.Blocked, match="LENSFLOW_HTTP_HEALTH_NOT_VERIFIED"):
        remote.require_http_health(probes)


def test_http_public_tls_is_required():
    probes = http_probes()
    probes[3]["tlsVerified"] = False
    with pytest.raises(remote.Blocked, match="LENSFLOW_HTTP_HEALTH_NOT_VERIFIED"):
        remote.require_http_health(probes)
    remote.require_http_health(http_probes())


@pytest.mark.parametrize("url", ["https://other.example/", "https://secret@lensflow.icu/",
    "http://lensflow.icu/health", "https://lensflow.icu/private", "https://lensflow.icu/health?token=x",
    "http://127.0.0.1:8000/health", "ftp://lensflow.icu/health"])
def test_http_cannot_leave_exact_hosts(url, monkeypatch):
    monkeypatch.setattr(remote.urllib.request, "build_opener", lambda *_a: pytest.fail("network"))
    with pytest.raises(remote.Blocked, match="HTTP_TARGET_NOT_ALLOWED"):
        remote.http_probe(url)


def test_http_disallows_wrong_method_even_on_approved_url(monkeypatch):
    monkeypatch.setattr(remote.urllib.request, "build_opener", lambda *_a: pytest.fail("network"))
    with pytest.raises(remote.Blocked, match="HTTP_TARGET_NOT_ALLOWED"):
        remote.http_probe("https://lensflow.icu/", "POST")
    assert len(remote.HTTP_PROBES) == 5


def test_route_projection_cannot_export_credentials():
    for value in ("http://user:password@127.0.0.1:8000", "http://127.0.0.1/?token=private"):
        with pytest.raises(remote.Blocked, match="ROUTE_VALUE_UNSAFE"):
            remote.safe_route_value("proxy_pass", value)
    assert remote.safe_route_value("proxy_pass", "http://127.0.0.1:47115/api/") == "http://127.0.0.1:47115/api/"


def test_container_projection_excludes_environment_and_logs():
    assert not any("Env" in field or "LogPath" in field or "Cmd" in field
                   for field in remote.CONTAINER_FIELDS)
    assert len(remote.CONTAINER_NAMES) == len(remote.CONTAINER_FIELDS)


def test_import_does_not_execute_remote_main():
    assert "PREFLIGHT_NONCE" not in vars(remote)

