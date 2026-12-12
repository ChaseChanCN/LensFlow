"""Local fixtures only; no real SSH process, remote endpoint, password or grant."""

import base64
import io
import json
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.staging_deploy_v3 import native_docker_inventory as native
from scripts.staging_v2.common import Refused, file_sha, write_new


@pytest.fixture
def approved(tmp_path, monkeypatch):
    out = tmp_path / "evidence/docker-inventory-01"
    out.mkdir(parents=True)
    monkeypatch.setattr(native, "ROOT", tmp_path)
    monkeypatch.setattr(native, "OUT", out)
    ssh, scope, launcher = [
        tmp_path / x
        for x in ["ssh.exe", "scope.md", "run-approved-docker-inventory.cmd"]
    ]
    for p in [ssh, scope, launcher]:
        p.write_bytes(b"synthetic local fixture, never launched")
    monkeypatch.setattr(native, "SSH", ssh)
    monkeypatch.setattr(native, "SCOPE_DOCUMENT", scope)
    monkeypatch.setattr(native, "LAUNCHER", launcher)
    profile = tmp_path / "profile"
    known = profile / ".ssh/known_hosts"
    known.parent.mkdir(parents=True)
    known.write_text("synthetic public trust bytes")
    monkeypatch.setenv("USERPROFILE", str(profile))
    pin = out / "diagnostic-approved.known_hosts"
    pin.write_text("synthetic approved public pin")
    python_bin = tmp_path / "python.exe"
    python_bin.write_bytes(b"synthetic Python identity")
    monkeypatch.setattr(native, "sys", SimpleNamespace(executable=str(python_bin)))
    now = datetime.now(UTC)
    plan = {
        "format": native.FORMAT + "_PLAN",
        "host": native.HOST,
        "port": 22,
        "user": "root",
        "fingerprint": native.FINGERPRINT,
        "scope": native.SCOPE,
        "frame": native.FRAME,
        "preparedAt": (now - timedelta(seconds=1)).isoformat(),
        "operations": native.OPERATIONS,
        "maxConnections": 1,
        "maxRemotePrograms": 1,
        "maxPasswordPrompts": 1,
        "clientTimeoutSeconds": 120,
        "remoteTimeoutSeconds": 60,
        "client": str(ssh),
        "clientSHA256": file_sha(ssh),
        "pythonExecutable": str(python_bin.resolve()),
        "pythonExecutableSHA256": file_sha(python_bin),
        "programSHA256": native.program_sha(),
        "programModuleSHA256": file_sha(Path(native.diagnostic_program.__file__)),
        "wrapperSHA256": file_sha(Path(native.__file__)),
        "argumentHelperSHA256": file_sha(Path(native.native_preflight.__file__)),
        "localDependencies": native.local_dependencies(),
        "scopeDocumentSHA256": file_sha(scope),
        "launcherSHA256": file_sha(launcher),
        "pinFile": str(pin),
        "pinSHA256": file_sha(pin),
        "knownHostsFile": str(known),
        "knownHostsSHA256": file_sha(known),
    }
    write_new(out / "diagnostic-plan.json", plan)
    grant = {
        "format": native.FORMAT + "_GRANT",
        "humanReference": "synthetic-current-reply:question0",
        "issuedAt": now.isoformat(),
        "expiresAt": (now + timedelta(minutes=20)).isoformat(),
        "planSHA256": file_sha(out / "diagnostic-plan.json"),
        "programSHA256": native.program_sha(),
        "wrapperSHA256": file_sha(Path(native.__file__)),
        "maxConnections": 1,
        "connectionsUsed": 0,
        "maxRemotePrograms": 1,
        "maxPasswordPrompts": 1,
        "remoteDeploymentAuthorized": False,
        "oldPreflightReused": False,
    }
    return out, plan, grant


def observation(nonce="a" * 32):
    return {
        "scope": native.SCOPE,
        "nonce": nonce,
        "status": "PARTIAL_BOUNDED_DOCKER_INVENTORY",
        "remoteStateWrites": 0,
        "automaticRetry": False,
        "oldPreflightReused": False,
        "elapsedSeconds": 1.2,
        "identity": {
            "hostname": "iZ7xvc6kgcbss4vkj304raZ",
            "uid": 0,
            "architecture": "x86_64",
        },
        "units": {
            "status": "NOT_COLLECTED",
            "records": [],
            "rawCommandOutputPersisted": False,
        },
        "processes": {
            "status": "NOT_COLLECTED",
            "complete": False,
            "records": [],
            "argvRead": False,
            "environmentRead": False,
        },
        "sockets": {
            "status": "NOT_COLLECTED",
            "records": [],
            "socketConnectionsAttempted": False,
        },
    }


def test_fresh_reference_is_required_before_any_execution(approved):
    _, plan, grant = approved
    with pytest.raises(Refused, match="FRESH_HUMAN_REFERENCE"):
        native.authorize(grant, None)
    with pytest.raises(Refused, match="FRESH_HUMAN_REFERENCE"):
        native.authorize(grant, "a-different-current-reference")
    assert native.authorize(grant, grant["humanReference"]) == plan


@pytest.mark.parametrize(
    "key,value",
    [
        ("format", "LENSFLOW_V3_READONLY_GRANT"),
        ("remoteDeploymentAuthorized", True),
        ("oldPreflightReused", True),
        ("maxConnections", 2),
        ("maxConnections", True),
        ("connectionsUsed", 1),
        ("maxRemotePrograms", 2),
        ("maxPasswordPrompts", 2),
        ("expiresAt", "2000-01-01T00:00:00Z"),
        ("expiresAt", "2099-01-01T00:00:00Z"),
        ("expiresAt", "2026-01-01T00:00:00"),
        ("issuedAt", "2000-01-01T00:00:00Z"),
        ("issuedAt", "2099-01-01T00:00:00Z"),
        ("programSHA256", "a" * 64),
        ("wrapperSHA256", "b" * 64),
        ("planSHA256", "c" * 64),
        ("authorized", True),
        ("command", "arbitrary"),
        ("password", "synthetic-only"),
    ],
)
def test_old_expired_tampered_or_expanded_grants_fail_closed(approved, key, value):
    _, _, grant = approved
    grant[key] = value
    with pytest.raises(Refused):
        native.authorize(grant, grant["humanReference"])


@pytest.mark.parametrize(
    "name", ["diagnostic-connection-start.json", "diagnostic-result.json"]
)
def test_new_budget_is_create_only_and_separate_from_old_preflight(approved, name):
    out, _, grant = approved
    write_new(out.parent / "preflight-result.json", {"old": "already consumed"})
    native.authorize(grant, grant["humanReference"])
    write_new(out / name, {"this": "new budget consumed"})
    with pytest.raises(Refused, match="BUDGET_ALREADY_CONSUMED"):
        native.authorize(grant, grant["humanReference"])


@pytest.mark.parametrize(
    "which",
    ["client", "scopeDocument", "launcher", "pinFile", "knownHostsFile", "python"],
)
def test_all_bound_local_files_are_immutable_after_plan(approved, which):
    _, plan, grant = approved
    path = {
        "client": Path(plan["client"]),
        "python": Path(plan["pythonExecutable"]),
        "scopeDocument": native.SCOPE_DOCUMENT,
        "launcher": native.LAUNCHER,
        "pinFile": Path(plan["pinFile"]),
        "knownHostsFile": Path(plan["knownHostsFile"]),
    }[which]
    path.write_bytes(b"changed after approval plan")
    with pytest.raises(Refused):
        native.authorize(grant, grant["humanReference"])


def test_reference_file_is_fixed_bounded_and_must_match_grant(approved):
    out, _, grant = approved
    path = out / "diagnostic-human-reference.txt"
    path.write_text(grant["humanReference"] + "\n", encoding="utf-8")
    assert native.read_human_reference(path) == grant["humanReference"]
    path.write_text('untrusted" & shell input', encoding="utf-8")
    with pytest.raises(Refused):
        native.read_human_reference(path)
    path.write_text("different-current-human-reply", encoding="utf-8")
    with pytest.raises(Refused, match="FRESH_HUMAN_REFERENCE"):
        native.authorize(grant, native.read_human_reference(path))


def test_noninteractive_context_never_creates_a_process_or_consumes_budget(
    approved, monkeypatch
):
    out, _, grant = approved
    monkeypatch.setattr(native.os, "isatty", lambda _: False)

    def forbidden(*args, **kwargs):
        raise AssertionError("No actual process may start")

    monkeypatch.setattr(native.subprocess, "Popen", forbidden)
    with pytest.raises(Refused, match="MANUAL_INTERACTIVE_WINDOWS_CONSOLE"):
        native.execute(grant, grant["humanReference"])
    assert not (out / "diagnostic-connection-start.json").exists()


def test_fixed_diagnostic_command_contains_new_program_only(tmp_path):
    args = native.diagnostic_arguments(
        tmp_path / "diagnostic-approved.known_hosts", "a" * 32
    )
    assert args[0] == str(native.SSH) and args[-2] == "root@8.138.5.87"
    for value in [
        "StrictHostKeyChecking=yes",
        "ConnectionAttempts=1",
        "NumberOfPasswordPrompts=1",
        "ClearAllForwardings=yes",
        "PreferredAuthentications=password",
        "PubkeyAuthentication=no",
        "IdentityFile=none",
        "IdentityAgent=none",
        "CertificateFile=none",
        "ForwardAgent=no",
    ]:
        assert value in args
    assert "-L" not in args and "-R" not in args
    assert "--forward" not in " ".join(args)
    encoded = args[-1].split("b64decode('", 1)[1].split("')", 1)[0]
    text = base64.b64decode(encoded).decode()
    assert text == native.PROGRAM.replace("__NONCE__", "a" * 32)
    assert "LENSFLOW_V3_PREFLIGHT " not in text
    assert len(subprocess.list2cmdline(args)) < 32767


def test_unframed_noise_and_stderr_can_never_enter_projected_result():
    output = (
        b"unframed secret-noise\n"
        + (native.FRAME + json.dumps(observation()) + "\n").encode()
    )
    result = native.parse_observation(output, "a" * 32)
    assert result == observation() and "secret-noise" not in json.dumps(result)
    assert native.parse_observation(b"LENSFLOW_V3_PREFLIGHT {}\n", "a" * 32) is None


@pytest.mark.parametrize(
    "mutation",
    [
        lambda d: d.update(nonce="b" * 32),
        lambda d: d.update(scope="S1_DEPLOY_V3_READONLY"),
        lambda d: d.update(remoteStateWrites=1),
        lambda d: d.update(automaticRetry=True),
        lambda d: d.update(oldPreflightReused=True),
        lambda d: d.update(stderr="raw secret"),
        lambda d: d.update(processes={"argvRead": True}),
        lambda d: d.update(processes={"environmentRead": True}),
        lambda d: d.update(processes={"argv": ["unapproved"]}),
        lambda d: d.update(sockets={"socketConnectionsAttempted": True}),
        lambda d: d.update(units={"rawCommandOutputPersisted": True}),
        lambda d: d.update(units={"secret": "-----BEGIN PRIVATE KEY-----"}),
        lambda d: d.update(
            identity={"hostname": "another-host", "uid": 0, "architecture": "x86_64"}
        ),
        lambda d: d.update(
            identity={
                "hostname": "iZ7xvc6kgcbss4vkj304raZ",
                "uid": 1000,
                "architecture": "x86_64",
            }
        ),
    ],
)
def test_sensitive_unreviewed_or_wrong_scope_result_is_not_persistable(mutation):
    value = observation()
    mutation(value)
    with pytest.raises(Refused):
        native.public_observation(value, "a" * 32)


def test_duplicate_json_fields_and_multiple_frames_are_rejected():
    with pytest.raises(Refused):
        native.parse_observation(
            (native.FRAME + '{"scope":"one","scope":"two"}').encode(), "a" * 32
        )
    line = native.FRAME + json.dumps(observation()) + "\n"
    with pytest.raises(Refused):
        native.parse_observation((line + line).encode(), "a" * 32)


def test_execute_fixture_projects_output_and_consumes_only_new_budget(
    approved, monkeypatch
):
    if native.os.name != "nt":
        pytest.skip("actual native execution is Windows-only; fixture does not connect")
    out, _, grant = approved
    monkeypatch.setattr(native.os, "isatty", lambda _: True)
    monkeypatch.setattr(native.secrets, "token_hex", lambda _: "a" * 32)
    stderr = (
        f"debug1: Server host key: ssh-ed25519 {native.FINGERPRINT}\n"
        "Authenticated to 8.138.5.87\nraw-stderr-secret-not-persisted\n"
    ).encode()
    stdout = (
        "secret-unframed-noise\n" + native.FRAME + json.dumps(observation()) + "\n"
    ).encode()
    calls = []

    class FakeChild:
        pid = 1234

        def __init__(self):
            self.stdout = io.BytesIO(stdout)
            self.stderr = io.BytesIO(stderr)

        def wait(self, timeout):
            assert 0 < timeout <= 120
            return 0

        def kill(self):
            raise AssertionError("successful local fixture should not be killed")

    def popen(args, **kwargs):
        calls.append((args, kwargs))
        assert (
            kwargs["stdin"] is None and kwargs["env"]["SSH_ASKPASS_REQUIRE"] == "never"
        )
        return FakeChild()

    monkeypatch.setattr(native.subprocess, "Popen", popen)
    result = native.execute(grant, grant["humanReference"])
    assert (
        result["status"] == "VERIFIED_NATIVE_DIAGNOSTIC_CONNECTION" and len(calls) == 1
    )
    stored = (out / "diagnostic-result.json").read_text(encoding="utf-8")
    assert "raw-stderr-secret" not in stored and "secret-unframed" not in stored
    assert (
        result["rawStderrPersisted"] is False and result["rawStdoutPersisted"] is False
    )
    with pytest.raises(Refused, match="BUDGET_ALREADY_CONSUMED"):
        native.execute(grant, grant["humanReference"])


def test_prepare_only_reads_local_public_record_and_never_calls_ssh(
    tmp_path, monkeypatch
):
    if native.os.name != "nt":
        pytest.skip("prepare is only supported by native Windows")
    monkeypatch.setattr(native, "ROOT", tmp_path)
    monkeypatch.setattr(native, "OUT", tmp_path / "evidence/docker-inventory-01")
    ssh, keygen, scope, cmd = [
        tmp_path / x for x in ["ssh.exe", "ssh-keygen.exe", "scope.md", "run.cmd"]
    ]
    for p in [ssh, keygen, scope, cmd]:
        p.write_bytes(b"synthetic")
    monkeypatch.setattr(native, "SSH", ssh)
    monkeypatch.setattr(native, "KEYGEN", keygen)
    monkeypatch.setattr(native, "SCOPE_DOCUMENT", scope)
    monkeypatch.setattr(native, "LAUNCHER", cmd)
    profile = tmp_path / "profile"
    known = profile / ".ssh/known_hosts"
    known.parent.mkdir(parents=True)
    known.write_text("public fixture bytes")
    monkeypatch.setenv("USERPROFILE", str(profile))
    key = base64.b64encode(b"synthetic public key").decode()
    monkeypatch.setattr(native, "FINGERPRINT", native.native_preflight.fingerprint(key))
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(
            stdout=f"8.138.5.87 ssh-ed25519 {key}\n".encode(), returncode=0
        )

    monkeypatch.setattr(native.subprocess, "run", run)
    original = file_sha(known)
    plan = native.prepare()
    assert calls == [[str(keygen), "-F", native.HOST, "-f", str(known)]]
    assert plan["clientTimeoutSeconds"] == 120 and plan["remoteTimeoutSeconds"] == 60
    assert file_sha(known) == original
    assert not (native.OUT / "diagnostic-grant.json").exists()
    assert not (native.OUT / "diagnostic-human-reference.txt").exists()
    assert not (native.OUT / "diagnostic-connection-start.json").exists()


def test_cmd_has_only_new_fixed_paths_and_missing_authorization_fails_closed():
    text = native.LAUNCHER.read_text(encoding="utf-8")
    assert (
        "native_docker_inventory execute" in text
        and "native_preflight execute" not in text
    )
    assert "diagnostic-grant.json" in text and "diagnostic-human-reference.txt" in text
    assert text.count("goto missing") >= 2 and "call_2cc0bc" not in text
    assert "--human-reference-file" in text and "set /p" not in text.lower()


def test_full_grant_duration_must_be_within_four_hours(approved):
    _, _, grant = approved
    now = datetime.now(UTC)
    grant.update(
        issuedAt=(now - timedelta(hours=5)).isoformat(),
        expiresAt=(now + timedelta(minutes=20)).isoformat(),
    )
    with pytest.raises(Refused, match="ABSOLUTE_DIAGNOSTIC_WINDOW"):
        native.authorize(grant, grant["humanReference"], now)


def test_expired_validation_does_not_consume_connection(approved, monkeypatch):
    out, _, grant = approved
    grant["expiresAt"] = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    monkeypatch.setattr(
        native.subprocess, "Popen", lambda *a, **k: pytest.fail("SSH must not start")
    )
    with pytest.raises(Refused, match="ABSOLUTE_DIAGNOSTIC_WINDOW"):
        native.execute(grant, grant["humanReference"])
    assert not (out / "diagnostic-connection-start.json").exists()


def test_cmd_reports_local_refusal_separately_from_consumed_connection():
    text = native.LAUNCHER.read_text(encoding="utf-8")
    assert 'diagnostic-connection-start.json" goto attempted' in text
    assert "No SSH attempt was recorded" in text
    assert text.count("native_docker_inventory execute") == 1
    assert "remote_session execute" not in text


def test_validation_dependencies_cannot_drift_after_approval(approved, monkeypatch):
    _, _, grant = approved
    changed = dict(native.local_dependencies())
    changed["scripts/staging_v2/common.py"] = "f" * 64
    monkeypatch.setattr(native, "local_dependencies", lambda: changed)
    with pytest.raises(Refused, match="SOURCE_OR_CLIENT_CHANGED"):
        native.authorize(grant, grant["humanReference"])


@pytest.mark.parametrize("nonce", ["", "bad;command", "a" * 31, "g" * 32])
def test_inventory_command_refuses_unreviewed_nonce(tmp_path, nonce):
    with pytest.raises(Refused):
        native.diagnostic_arguments(tmp_path / "diagnostic-approved.known_hosts", nonce)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.update(status="VERIFIED_BOUNDED_DOCKER_INVENTORY"),
        lambda d: d["units"].update(status="UNIT_METADATA_COLLECTED"),
        lambda d: d["sockets"].update(status="SOCKET_METADATA_COLLECTED"),
        lambda d: d["units"].update(records=[{"unit": "another.service"}]),
        lambda d: d["units"].update(records=[{"unit": "docker.service"}] * 2),
        lambda d: d["sockets"].update(records=[{"path": "/etc/shadow"}]),
        lambda d: d["processes"].update(records=[{"pid": 1, "comm": "mysqld"}]),
        lambda d: d["processes"].update(records=[{"pid": True, "comm": "dockerd"}]),
    ],
)
def test_scope_and_completeness_cannot_be_invented_by_frames(mutate):
    value = observation()
    mutate(value)
    with pytest.raises(Refused):
        native.public_observation(value, "a" * 32)
