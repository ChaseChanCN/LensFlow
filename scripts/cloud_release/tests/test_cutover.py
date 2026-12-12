import io
import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import pytest

from scripts.cloud_release import cutover

remote = cutover.module(cutover.SOURCES["MAIN"], "cutover_test_remote")


def test_current_dirty_tree_and_frozen_archives_match_without_rebuild():
    api, web, built = cutover.verify_artifacts()
    assert api["sourceSHA256"] == built["sourceSHA256"]
    assert web["status"] == "WEB_PACKAGE_VERIFIED_NOT_PUBLISHED"


def test_actual_frozen_entry_uses_original_crlf_bytes_without_normalization():
    web = cutover.json_file(cutover.WEB / "release.json")
    entry = (cutover.ROOT / "frontend/dist/index.html").read_bytes()
    assets = cutover.primary_assets(web["outputs"], entry)
    assert len(assets) == 3 and all(row["path"].startswith("assets/") for row in assets)
    assert sum(row["path"].endswith(".css") for row in assets) == 2
    if b"\r\n" in entry:
        with pytest.raises(RuntimeError, match="FROZEN_ENTRY_DOCUMENT_CHANGED"):
            cutover.primary_assets(web["outputs"], entry.replace(b"\r\n", b"\n"))


def test_holder_gate_binds_actual_completed_login_sequence():
    gate = cutover.clone_gate()
    event = json.loads(gate["eventRaw"])["result"]["data"]
    assert event["password_login_status"] == event["relogin_status"] == 200
    assert event["old_token_status"] == 401 and event["company_members_status"] == 403
    assert event["temporaryEnvRemoved"] is True
    assert cutover.sha(gate["eventRaw"].encode()) == gate["eventSHA256"]


@pytest.mark.parametrize("mutate", ["duplicate", "extra", "unapproved", "reordered"])
def test_phone_delta_cannot_expand_or_replace_approved_hashes(mutate):
    phones = ["+8613800010001", "+8613800010002", "+8613800010003"]
    now = datetime.now(UTC)
    plan = {"phoneSHA256s": [cutover.sha(p.encode()) for p in phones], "sourceSHA256": "a"*64,
            "administratorID": 5, "authPilotID": "cloudrelease-"+"b"*16,
            "issuedAt": now.isoformat(), "expiresAt": (now+timedelta(hours=4)).isoformat()}
    if mutate == "duplicate":
        phones[1] = phones[0]
    elif mutate == "extra":
        phones.append("+8613800010004")
    elif mutate == "unapproved":
        phones[2] = "+8613800010004"
    else:
        phones.reverse()
    with pytest.raises(RuntimeError):
        remote.environment(plan, phones)


def test_bootstrap_checks_source_bytes_and_does_not_eat_private_packet():
    import base64
    import zlib

    source = b"import sys;assert sys.stdin.buffer.readline()==b'private-test-packet\\n';print('WIRE_BOUNDARY_VERIFIED')"
    command = cutover.bootstrap(source)
    encoded = command.split("base64.b64decode('")[1].split("'")[0]
    bootstrap = zlib.decompress(base64.b64decode(encoded)).decode()
    process = subprocess.run([sys.executable, "-c", bootstrap], input=source+b"private-test-packet\n",
                             capture_output=True, timeout=10, check=False)
    assert process.returncode == 0 and process.stdout.strip() == b"WIRE_BOUNDARY_VERIFIED"
    tampered = subprocess.run([sys.executable, "-c", bootstrap], input=b"X"+source[1:]+b"private-test-packet\n",
                             capture_output=True, timeout=10, check=False)
    assert tampered.returncode != 0 and b"WIRE_BOUNDARY_VERIFIED" not in tampered.stdout


def test_all_actual_operator_modules_compile_and_use_stdin_for_large_program():
    source = cutover.program({}, "initialize")
    assert len(source) < 512 * 1024
    assert len(cutover.bootstrap(source)) < 32700


@pytest.mark.parametrize("outcome,expected", [
    ({"sourceMigrationAttempted": False}, (False, False)),
    ({"sourceMigrationAttempted": True}, (None, False)),
    ({"sourceMigrationAttempted": True, "sourceF3": True, "adminPrepared": False}, (True, False)),
    ({"sourceMigrationAttempted": True, "sourceF3": True, "adminPrepared": True}, (True, True)),
])
def test_partial_source_transition_is_never_reported_as_unchanged(outcome, expected):
    report = {}
    remote.merge_migration_receipt(report, outcome)
    assert (report["sourceMigrated"], report["sourcePromoted"]) == expected


class FakeChannel:
    def __init__(self, output):
        self.output = output
        self.sent = io.BytesIO()
        self.closed = False
    def settimeout(self, _): pass
    def exec_command(self, _): pass
    def sendall(self, value): self.sent.write(value)
    def shutdown_write(self): pass
    def recv_ready(self): return bool(self.output)
    def recv(self, _):
        result, self.output = self.output, b""
        return result
    def recv_stderr_ready(self): return False
    def exit_status_ready(self): return True
    def recv_exit_status(self): return 0
    def close(self): self.closed = True


def test_result_parser_never_persists_private_remote_fields(monkeypatch):
    channel = FakeChannel(b'CLOUD_CUTOVER_RESULT {"status":"oops","environment":{"secret":"do-not-save"}}\n')
    monkeypatch.setattr(cutover, "program", lambda *_: b"public-operator")
    monkeypatch.setattr(cutover, "bootstrap", lambda *_: "public-command")
    class Transport:
        def open_session(self, **_): return channel
    with pytest.raises(RuntimeError, match="PRIVATE_RESULT_REJECTED"):
        cutover.phase(Transport(), {"remote": {}}, "initialize")
    assert channel.closed
