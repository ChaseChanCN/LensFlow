"""No remote connection, no Linux entry-point execution, no real credentials."""

import ast
import base64
import hashlib
import json
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import CodeType, FunctionType, SimpleNamespace

import pytest

from scripts.staging_deploy_v3 import native_preflight as native
from scripts.staging_deploy_v3.preflight_program import PROGRAM
from scripts.staging_v2.common import Refused, file_sha, write_new


@pytest.fixture
def approved(tmp_path, monkeypatch):
    out = tmp_path / "evidence"
    out.mkdir()
    profile = tmp_path / "profile"
    known = profile / ".ssh/known_hosts"
    known.parent.mkdir(parents=True)
    known.write_text("public trust record\n")
    pin = out / "preflight-approved.known_hosts"
    pin.write_text("public pin\n")
    ssh = tmp_path / "ssh.exe"
    ssh.write_bytes(b"synthetic test executable, never launched")
    scope = tmp_path / "scope.md"
    scope.write_text("fixed approved read-only scope")
    monkeypatch.setattr(native, "OUT", out)
    monkeypatch.setattr(native, "SSH", ssh)
    monkeypatch.setattr(native, "SCOPE_DOCUMENT", scope)
    monkeypatch.setenv("USERPROFILE", str(profile))
    plan = {
        "format": "LENSFLOW_V3_READONLY_PLAN",
        "host": native.HOST,
        "port": 22,
        "user": "root",
        "fingerprint": native.FINGERPRINT,
        "operations": native.OPERATIONS,
        "maxConnections": 1,
        "maxRemotePrograms": 1,
        "maxPasswordPrompts": 1,
        "clientTimeoutSeconds": 180,
        "remoteTimeoutSeconds": 120,
        "programSHA256": native.program_sha(),
        "wrapperSHA256": file_sha(Path(native.__file__)),
        "client": str(ssh),
        "clientSHA256": file_sha(ssh),
        "scopeDocumentSHA256": file_sha(scope),
        "pinFile": str(pin),
        "pinSHA256": file_sha(pin),
        "knownHostsFile": str(known),
        "knownHostsSHA256": file_sha(known),
    }
    write_new(out / "preflight-plan.json", plan)
    now = datetime.now(UTC)
    grant = {
        "format": "LENSFLOW_V3_READONLY_GRANT",
        "humanReference": "synthetic-human-reply",
        "issuedAt": now.isoformat(),
        "expiresAt": (now + timedelta(minutes=20)).isoformat(),
        "planSHA256": file_sha(out / "preflight-plan.json"),
        "programSHA256": native.program_sha(),
        "wrapperSHA256": file_sha(Path(native.__file__)),
        "maxConnections": 1,
        "connectionsUsed": 0,
        "maxRemotePrograms": 1,
        "maxPasswordPrompts": 1,
        "remoteDeploymentAuthorized": False,
    }
    return out, plan, grant


def test_authorization_requires_out_of_band_current_human_reference(approved):
    _, plan, grant = approved
    with pytest.raises(Refused, match="CURRENT_HUMAN"):
        native.authorize(grant, None)
    assert native.authorize(grant, "synthetic-human-reply") == plan


@pytest.mark.parametrize(
    "field,value",
    [
        ("format", "old-s1"),
        ("maxConnections", 2),
        ("maxConnections", True),
        ("connectionsUsed", 1),
        ("maxRemotePrograms", 2),
        ("maxPasswordPrompts", 2),
        ("remoteDeploymentAuthorized", True),
        ("programSHA256", "a" * 64),
        ("wrapperSHA256", "b" * 64),
        ("planSHA256", "c" * 64),
        ("issuedAt", "2099-01-01T00:00:00Z"),
        ("expiresAt", "2000-01-01T00:00:00Z"),
        ("expiresAt", "2099-01-01T00:00:00Z"),
        ("expiresAt", "2026-01-01T00:00:00"),
        ("password", "synthetic-only"),
        ("command", "arbitrary"),
        ("authorized", True),
    ],
)
def test_tampered_grant_and_unbounded_scope_refused(approved, field, value):
    _, _, grant = approved
    grant[field] = value
    with pytest.raises(Refused):
        native.authorize(grant, "synthetic-human-reply")


@pytest.mark.parametrize(
    "name", ["preflight-connection-start.json", "preflight-result.json"]
)
def test_single_connection_budget_is_create_only(approved, name):
    out, _, grant = approved
    write_new(out / name, {"previous": "attempt"})
    with pytest.raises(Refused, match="BUDGET_ALREADY_CONSUMED"):
        native.authorize(grant, "synthetic-human-reply")


def test_noninteractive_execution_never_spawns_or_consumes_connection(
    approved, monkeypatch
):
    out, _, grant = approved
    monkeypatch.setattr(native.os, "isatty", lambda _: False)

    def forbidden(*args, **kwargs):
        raise AssertionError("No remote child may start")

    monkeypatch.setattr(native.subprocess, "Popen", forbidden)
    with pytest.raises(Refused, match="INTERACTIVE_WINDOWS_CONSOLE"):
        native.execute(grant, "synthetic-human-reply")
    assert not (out / "preflight-connection-start.json").exists()


@pytest.mark.parametrize("item", ["client", "scope", "pin", "known_hosts"])
def test_approved_files_cannot_drift(approved, item):
    _, plan, grant = approved
    path = {
        "client": Path(plan["client"]),
        "scope": native.SCOPE_DOCUMENT,
        "pin": Path(plan["pinFile"]),
        "known_hosts": Path(plan["knownHostsFile"]),
    }[item]
    path.write_bytes(b"changed bytes")
    with pytest.raises(Refused):
        native.authorize(grant, "synthetic-human-reply")


def test_native_command_pins_host_and_disables_extraneous_access(tmp_path):
    args = native.native_arguments(tmp_path / "public-known-hosts", "a" * 32)
    assert args[0] == str(native.SSH) and args[1:3] == ["-F", "none"]
    for value in [
        "StrictHostKeyChecking=yes",
        "UpdateHostKeys=no",
        "HostKeyAlgorithms=ssh-ed25519",
        "ConnectionAttempts=1",
        "NumberOfPasswordPrompts=1",
        "ForwardAgent=no",
        "ClearAllForwardings=yes",
        "PermitLocalCommand=no",
        "ControlMaster=no",
        "PreferredAuthentications=password",
        "PubkeyAuthentication=no",
        "ProxyCommand=none",
        "ProxyJump=none",
    ]:
        assert value in args
    assert args[-2] == "root@8.138.5.87"
    assert all(x not in args for x in ["-L", "-R", "-D", "-A", "-i"])
    assert "StrictHostKeyChecking=no" not in " ".join(args)
    encoded = args[-1].split("b64decode('", 1)[1].split("')", 1)[0]
    source = base64.b64decode(encoded).decode()
    assert source == PROGRAM.replace("__NONCE__", "a" * 32)
    assert len(subprocess.list2cmdline(args)) < 32767


def test_arbitrary_nonce_cannot_enter_shell_command(tmp_path):
    with pytest.raises(Refused):
        native.native_arguments(tmp_path / "pin", '"; arbitrary')


def extract(name, globals):
    tree = ast.parse(PROGRAM)
    definition = next(
        x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name == name
    )
    module = compile(
        ast.Module(body=[definition], type_ignores=[]), "fixed_function", "exec"
    )
    code = next(x for x in module.co_consts if isinstance(x, CodeType))
    return FunctionType(code, globals, name)


def sample(available=16000, memory=0, io=0, oom=0):
    return {
        "availableMiB": available,
        "oomKills": oom,
        "pressure": {
            "memory": {"full": {"avg10": memory}},
            "io": {"full": {"avg10": io}},
        },
    }


def test_severe_pressure_needs_two_samples_but_new_oom_stops_immediately():
    severe = extract("severe", {})
    assert not severe([sample(), sample()])
    assert not severe([sample(), sample(available=100)])
    assert severe([sample(available=100), sample(available=100)])
    assert severe([sample(), sample(oom=1)])
    assert severe([sample(memory=2), sample(memory=2)])
    assert severe([sample(io=20), sample(io=20)])


def test_mysql_is_one_attempt_minimal_env_and_does_not_export_stderr():
    calls = []
    command = lambda argv, **kw: calls.append((argv, kw)) or {"exit": 1, "stdout": ""}
    value = extract("mysql_health", {"command": command, "re": __import__("re")})()
    assert len(calls) == 1
    argv = calls[0][0]
    assert argv[:3] == ["mysql", "--no-defaults", "--no-login-paths"]
    assert "--protocol=socket" in argv and "--execute=SELECT 1, VERSION()" in argv
    assert value["status"] == "NOT_VERIFIED" and value["retry"] is False
    tree = ast.parse(PROGRAM)
    env = next(
        x
        for x in tree.body
        if isinstance(x, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "ENV" for t in x.targets)
    )
    environment = ast.literal_eval(env.value)
    assert environment["MYSQL_TEST_LOGIN_FILE"] == "/dev/null"
    assert "MYSQL_PWD" not in environment and "MYSQL_HOST" not in environment


def test_missing_optional_systemd_unit_does_not_discard_valid_service_states():
    data = "Id=nginx.service\nLoadState=loaded\nActiveState=active\nSubState=running\nMainPID=123\n\nId=mysql.service\nLoadState=not-found\nActiveState=inactive\n\n"
    value = extract(
        "service_states",
        {
            "UNITS": ["nginx.service", "mysql.service"],
            "command": lambda *a, **kw: {"exit": 1, "stdout": data},
        },
    )()
    assert value["nginx.service"]["ActiveState"] == "active"
    assert value["_commandExitCode"] == 1


def test_website_checks_are_only_loopback_head_without_redirect_or_insecure_tls():
    calls = []
    command = lambda argv, **kw: calls.append(argv) or {"exit": 0, "stdout": "200"}
    value = extract(
        "websites",
        {
            "website_names": lambda: ["site.example.com"],
            "command": command,
            "re": __import__("re"),
        },
    )()
    assert len(calls) == 2
    for argv in calls:
        assert argv[:2] == ["curl", "--disable"]
        assert "--head" in argv and "--resolve" in argv and "--max-redirs" in argv
        assert any(x.endswith(":127.0.0.1") for x in argv)
        assert (
            "-k" not in argv and "--insecure" not in argv and "--location" not in argv
        )
    assert all(x["status"] == 200 for x in value["checks"])


def test_docker_never_emits_environment_or_full_inspect():
    calls = []

    def docker_get(path, endpoint):
        calls.append((path, endpoint))
        if endpoint == "/info":
            return {"ID": "id", "Config": {"Env": ["SECRET=hidden"]}}
        if endpoint == "/version":
            return {"Version": "1", "Os": "linux", "Arch": "amd64"}
        if endpoint.startswith("/containers/"):
            return [
                {"Id": "id", "Labels": {"password": "hidden"}, "Env": ["SECRET=hidden"]}
            ]
        if endpoint == "/volumes":
            return {"Volumes": []}
        return []

    path_type = SimpleNamespace(isfile=lambda _: False)
    value = extract(
        "docker_summary",
        {
            "metadata": lambda p: {"socket": True, "symlink": False},
            "docker_get": docker_get,
            "os": SimpleNamespace(path=path_type),
            "re": __import__("re"),
        },
    )()
    assert calls and all(
        endpoint
        in ["/info", "/version", "/containers/json?all=1", "/volumes", "/networks"]
        for _, endpoint in calls
    )
    assert "SECRET" not in json.dumps(value) and "hidden" not in json.dumps(value)


def test_program_compiles_and_uses_only_readonly_execution_primitives():
    tree = ast.parse(PROGRAM)
    assert (
        "signal.alarm(120)" in PROGRAM
        and "range(7)" in PROGRAM
        and "time.sleep(5)" in PROGRAM
    )
    assert "'GET',endpoint" in PROGRAM and "'POST'" not in PROGRAM
    assert "'PRIORITY'" in PROGRAM and "--output-fields=PRIORITY" in PROGRAM
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "open"
        ):
            assert len(node.args) < 2 or ast.literal_eval(node.args[1]) in ["rb", "r"]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr not in {
                "write_text",
                "write_bytes",
                "unlink",
                "mkdir",
                "rmdir",
                "chmod",
                "chown",
                "sendmail",
            }
    assert "Config.Env" not in PROGRAM and "journalctl" in PROGRAM


def test_prepare_has_no_network_and_only_reads_public_known_hosts(
    tmp_path, monkeypatch
):
    if native.os.name != "nt":
        pytest.skip(
            "native prepare requires Windows; all pure plan tests still execute"
        )
    out = tmp_path / "evidence"
    ssh, keygen, scope = [
        tmp_path / x for x in ["ssh.exe", "ssh-keygen.exe", "scope.md"]
    ]
    for p in [ssh, keygen, scope]:
        p.write_bytes(b"synthetic")
    profile = tmp_path / "profile"
    known = profile / ".ssh/known_hosts"
    known.parent.mkdir(parents=True)
    known.write_text("synthetic public trust")
    monkeypatch.setattr(native, "OUT", out)
    monkeypatch.setattr(native, "SSH", ssh)
    monkeypatch.setattr(native, "KEYGEN", keygen)
    monkeypatch.setattr(native, "SCOPE_DOCUMENT", scope)
    monkeypatch.setenv("USERPROFILE", str(profile))
    key = base64.b64encode(b"synthetic public key bytes").decode()
    monkeypatch.setattr(native, "FINGERPRINT", native.fingerprint(key))
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(
            stdout=f"8.138.5.87 ssh-ed25519 {key}\n".encode(), returncode=0
        )

    monkeypatch.setattr(native.subprocess, "run", run)
    before = hashlib.sha256(known.read_bytes()).hexdigest()
    value = native.prepare()
    assert calls == [[str(keygen), "-F", native.HOST, "-f", str(known)]]
    assert value["status"] == "PREPARED_NOT_CONNECTED"
    assert file_sha(known) == before and value["privateKeysRead"] is False
    with pytest.raises(Refused, match="CREATE_ONLY"):
        native.prepare()
