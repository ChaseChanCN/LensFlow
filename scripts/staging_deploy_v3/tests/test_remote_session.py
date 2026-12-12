"""Pure temporary fixtures: never run SSH, Docker, sockets, or the remote runtime."""

import hashlib
import io
import json
import os
import shlex
import struct
import subprocess
import sys
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.staging_deploy_v3 import remote_session as session
from scripts.staging_deploy_v3.policy import NGINX, PG
from scripts.staging_v2.common import Refused, canonical, file_sha, load, write_new


@pytest.fixture(autouse=True)
def no_external_process_or_network(monkeypatch):
    def refused(*args, **kwargs):
        raise AssertionError("a pure session test attempted a real process or socket")

    monkeypatch.setattr(session.subprocess, "Popen", refused)
    monkeypatch.setattr(session.subprocess, "run", refused)
    monkeypatch.setattr(session.socket, "socket", refused)


@pytest.fixture
def approved(tmp_path, monkeypatch):
    root = tmp_path / "fixture-repository"
    root.mkdir()
    out, private = root / "evidence/deploy", root / "private/deploy"
    out.mkdir(parents=True)
    private.mkdir(parents=True)
    monkeypatch.setattr(session, "ROOT", root)
    monkeypatch.setattr(session, "OUT", out)
    monkeypatch.setattr(session, "PRIVATE", private)
    ssh, scope_doc = root / "ssh.exe", root / "approved-scope.md"
    ssh.write_bytes(b"a synthetic native client, never launched")
    scope_doc.write_text("A reviewable isolated fixture scope.", encoding="utf-8")
    monkeypatch.setattr(session, "SSH", ssh)
    monkeypatch.setattr(session, "SCOPE_DOC", scope_doc)
    launchers = [root / "deploy.cmd", root / "watch.cmd"]
    for path in launchers:
        path.write_text("@echo off\nexit /b 2\n", encoding="ascii")
    monkeypatch.setattr(session, "launchers", lambda: launchers)
    profile = root / "profile"
    known = profile / ".ssh/known_hosts"
    known.parent.mkdir(parents=True)
    known.write_text("synthetic public known-host record\n", encoding="ascii")
    monkeypatch.setenv("USERPROFILE", str(profile))
    (out / "approved.known_hosts").write_text("synthetic exact public pin\n")
    monkeypatch.setattr(session, "program", lambda: b"# sealed fixture; no runtime\n")
    monkeypatch.setattr(session, "manifest", lambda: {"sourceSHA256": session.SOURCE})
    for index, relative in enumerate(session.OPERATIONS):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"FIXTURE_SOURCE_{index} = {index}\n", encoding="ascii")
    operations = session.make_operations(out / "operations.tar")
    candidate = root / "candidate"
    candidate.mkdir()
    monkeypatch.setattr(session, "CANDIDATE", candidate)
    archive = candidate / "lensflow-staging-v3-candidate.tar"
    archive.write_bytes(b"synthetic candidate archive, never loaded")
    image_manifest = {"images": [{"id": "sha256:" + "b" * 64}]}
    write_new(candidate / "MANIFEST.json", image_manifest)
    bundle = {
        "sourceSHA256": session.SOURCE,
        "remoteDeploymentApproved": False,
        "candidateManifestSHA256": file_sha(candidate / "MANIFEST.json"),
        "bundle": {
            "archiveBytes": archive.stat().st_size,
            "archiveSHA256": file_sha(archive),
        },
    }
    write_new(candidate / "bundle-identity.json", bundle)
    suffix = "0123456789abcdef"
    scope = {
        "format": "LENSFLOW_REMOTE_DEPLOYMENT_SCOPE_V3",
        "guardScope": {
            "namespace": "lensflow_s1_" + suffix,
            "owner": "s1-owned:" + "a" * 64,
            "root": "/opt/lensflow-staging-v3",
            "loopbackPort": 47115,
            "subnets": ["172.30.240.0/28", "172.30.240.16/28"],
        },
        "unitName": f"lensflow-v3-{suffix}.service",
        "sliceName": f"lensflowv3{suffix}.slice",
        "sourceSHA256": session.SOURCE,
        "candidate": {"bytes": archive.stat().st_size, "sha256": file_sha(archive)},
        "candidateManifestSHA256": bundle["candidateManifestSHA256"],
        "operations": operations,
        "images": image_manifest["images"],
        "allowSyntheticDelivery": True,
        "businessContract": {
            "allowSyntheticDelivery": True,
            "maxOrders": 3,
            "maxOriginalPhotos": 3,
            "photoWidth": 640,
            "photoHeight": 360,
        },
    }
    now = datetime.now(UTC)
    plan = {
        "format": session.FORMAT + "_PLAN",
        "status": "PREPARED_NOT_AUTHORIZED",
        "preparedAtUTC": (now - timedelta(seconds=2)).isoformat(),
        "host": session.HOST,
        "user": "root",
        "port": 22,
        "fingerprint": session.FINGERPRINT,
        "scope": scope,
        "sourceSHA256": session.SOURCE,
        "programSHA256": hashlib.sha256(session.program()).hexdigest(),
        "bootstrapSHA256": hashlib.sha256(session.BOOTSTRAP.encode()).hexdigest(),
        "wrapperSHA256": file_sha(Path(session.__file__)),
        "argumentHelperSHA256": file_sha(Path(session.native_preflight.__file__)),
        "clientSHA256": file_sha(ssh),
        "policySHA256": file_sha(Path(session.policy.__file__)),
        "pythonExecutableSHA256": file_sha(Path(session.sys.executable)),
        "pinSHA256": file_sha(out / "approved.known_hosts"),
        "trustFileSHA256": file_sha(known),
        "launcherSHA256": {path.name: file_sha(path) for path in launchers},
        "scopeDocumentSHA256": file_sha(scope_doc),
        "maxConnections": 2,
        "passwordPromptsPerConnection": 1,
        "deployTimeoutSeconds": 1800,
        "watchTimeoutSeconds": 3600,
        "localForwardPort": 18000,
    }
    write_new(out / "plan.json", plan)
    grant = {
        "format": session.FORMAT + "_GRANT",
        "humanReference": "synthetic-current-H-reply:question0",
        "issuedAtUTC": now.isoformat(),
        "expiresAtUTC": (now + timedelta(minutes=20)).isoformat(),
        "planSHA256": file_sha(out / "plan.json"),
        "remoteDeploymentApproved": True,
        "maxConnections": 2,
        "deployConnections": 1,
        "watchConnections": 1,
        "passwordPromptsPerConnection": 1,
        "postgresqlOnly": True,
        "mysqlWrites": False,
        "otherProjectWrites": False,
    }
    return SimpleNamespace(
        root=root, out=out, private=private, plan=plan, grant=grant, now=now
    )


def private_fixture(approved):
    guard, expires = (
        approved.plan["scope"]["guardScope"],
        approved.grant["expiresAtUTC"],
    )
    environment = {
        "S1_NAMESPACE": guard["namespace"],
        "S1_OWNER_MARKER": guard["owner"],
        "S1_DB_PASSWORD": "1" * 64,
        "S1_ADMIN_PASSWORD": "2" * 64,
        "S1_JWT": "3" * 96,
        "S1_API_IMAGE": "sha256:" + "b" * 64,
        "S1_PG_IMAGE": PG,
        "S1_NGINX_IMAGE": NGINX,
        "S1_HTTP_PORT": "47115",
        "LENSFLOW_SOURCE_SHA256": session.SOURCE,
        "S1_SYNTHETIC_EXPIRES_AT": expires,
    }
    accounts = {}
    for index, key in enumerate(
        ["photographer", "client", "other-photographer", "other-client"]
    ):
        accounts[key] = {
            "email": f"{key}.{guard['namespace']}@example.com",
            "role": "photographer" if key.endswith("photographer") else "client",
            "password": f"{index + 4:x}" * 64,
        }
    return {"environment": environment, "accounts": accounts}


def test_exact_new_grant_and_sources_accept_without_consuming_connection(approved):
    assert (
        session.authorize(
            approved.grant, approved.grant["humanReference"], "deploy", approved.now
        )
        == approved.plan
    )
    assert not (approved.out / "deploy-start.json").exists()
    assert not (approved.out / "grant.json").exists()


def test_prepare_and_seal_are_local_only_and_do_not_create_a_grant(
    approved, monkeypatch
):
    out, private = (
        approved.root / "prepared/evidence",
        approved.root / "prepared/private",
    )
    monkeypatch.setattr(session, "OUT", out)
    monkeypatch.setattr(session, "PRIVATE", private)
    monkeypatch.setattr(
        session, "os", SimpleNamespace(name="nt", environ=dict(os.environ))
    )
    key = "cHVibGljLWZpeHR1cmU="
    monkeypatch.setattr(
        session, "FINGERPRINT", session.native_preflight.fingerprint(key)
    )
    calls = []

    def public_key_lookup(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(
            stdout=f"8.138.5.87 ssh-ed25519 {key}\n".encode(), returncode=0
        )

    monkeypatch.setattr(session.subprocess, "run", public_key_lookup)
    plan = session.prepare()
    assert calls == [
        [
            str(session.native_preflight.KEYGEN),
            "-F",
            session.HOST,
            "-f",
            str(approved.root / "profile/.ssh/known_hosts"),
        ]
    ]
    assert plan["status"] == "PREPARED_NOT_AUTHORIZED"
    assert not (out / "plan.json").exists()
    sealed = session.seal_plan()
    assert sealed["status"] == "SEALED_NOT_AUTHORIZED"
    assert sealed["planSHA256"] == file_sha(out / "plan.json")
    assert load(out / "plan.json")["scopeDocumentSHA256"] == file_sha(session.SCOPE_DOC)
    for filename in [
        "grant.json",
        "approval-reference.txt",
        "deploy-start.json",
        "watch-start.json",
    ]:
        assert not (out / filename).exists()
    with pytest.raises(Refused, match="CREATE_ONLY"):
        session.prepare()
    with pytest.raises(Refused, match="CREATE_ONLY"):
        session.seal_plan()


@pytest.mark.parametrize(
    "key,value",
    [
        ("format", "LENSFLOW_V3_DIAGNOSTIC_SESSION_V1_GRANT"),
        ("format", "LENSFLOW_V3_READONLY_GRANT"),
        ("remoteDeploymentApproved", False),
        ("remoteDeploymentApproved", 1),
        ("postgresqlOnly", False),
        ("mysqlWrites", True),
        ("otherProjectWrites", True),
        ("maxConnections", 3),
        ("maxConnections", True),
        ("deployConnections", 2),
        ("watchConnections", 0),
        ("passwordPromptsPerConnection", 2),
        ("expiresAtUTC", "2000-01-01T00:00:00Z"),
        ("expiresAtUTC", "2099-01-01T00:00:00Z"),
        ("expiresAtUTC", "2026-10-31T00:00:00"),
        ("issuedAtUTC", "2099-01-01T00:00:00Z"),
        ("issuedAtUTC", "2000-01-01T00:00:00Z"),
        ("planSHA256", "f" * 64),
        ("password", "never-accept-credentials"),
    ],
)
def test_old_overbroad_or_malformed_grants_fail_before_process(approved, key, value):
    grant = dict(approved.grant, **{key: value})
    with pytest.raises(Refused):
        session.authorize(grant, grant["humanReference"], "deploy", approved.now)


@pytest.mark.parametrize(
    "reference", [None, "", "different-exact-reference", "reply\ncommand"]
)
def test_human_reference_must_match_exact_new_approval(approved, reference):
    with pytest.raises(Refused, match="H_HUMAN_REPLY"):
        session.authorize(approved.grant, reference, "deploy", approved.now)


@pytest.mark.parametrize("mode", ["deploy", "watch"])
@pytest.mark.parametrize("suffix", ["start", "result"])
def test_each_stage_budget_is_create_only(approved, mode, suffix):
    write_new(approved.out / f"{mode}-{suffix}.json", {"used": True})
    with pytest.raises(Refused, match="BUDGET_ALREADY_CONSUMED"):
        session.authorize(
            approved.grant, approved.grant["humanReference"], mode, approved.now
        )


def test_expiry_minimum_and_scope_approval_order_are_enforced(approved):
    with pytest.raises(Refused, match="WINDOW_REQUIRED"):
        session.authorize(
            approved.grant,
            approved.grant["humanReference"],
            "deploy",
            approved.now + timedelta(minutes=19),
        )
    approved.plan["preparedAtUTC"] = (approved.now + timedelta(seconds=1)).isoformat()
    (approved.out / "plan.json").write_bytes(canonical(approved.plan))
    approved.grant["planSHA256"] = file_sha(approved.out / "plan.json")
    with pytest.raises(Refused, match="APPROVAL_MUST_FOLLOW"):
        session.authorize(
            approved.grant, approved.grant["humanReference"], "deploy", approved.now
        )


@pytest.mark.parametrize(
    "change",
    [
        "client",
        "pin",
        "trust",
        "launcher",
        "scope",
        "operator",
        "candidate",
        "archive",
        "program",
        "product",
    ],
)
def test_post_review_file_or_source_drift_is_rejected(approved, monkeypatch, change):
    paths = {
        "client": session.SSH,
        "pin": approved.out / "approved.known_hosts",
        "trust": approved.root / "profile/.ssh/known_hosts",
        "scope": session.SCOPE_DOC,
        "launcher": session.launchers()[0],
        "operator": approved.root / session.OPERATIONS[0],
        "candidate": session.CANDIDATE / "lensflow-staging-v3-candidate.tar",
        "archive": approved.out / "operations.tar",
    }
    if change in paths:
        with paths[change].open("ab") as stream:
            stream.write(b"changed-after-review")
    elif change == "program":
        monkeypatch.setattr(session, "program", lambda: b"changed remote program")
    else:
        monkeypatch.setattr(session, "manifest", lambda: {"sourceSHA256": "f" * 64})
    with pytest.raises(Refused):
        session.authorize(
            approved.grant, approved.grant["humanReference"], "deploy", approved.now
        )


def test_watch_requires_verified_deployment_and_exact_private_identity(approved):
    write_new(approved.out / "deploy-result.json", {"status": "DEPLOYMENT_FAILED"})
    with pytest.raises(Refused, match="SUCCESSFUL_DEPLOYMENT"):
        session.authorize(
            approved.grant, approved.grant["humanReference"], "watch", approved.now
        )
    (approved.out / "deploy-result.json").write_bytes(
        canonical({"status": "VERIFIED_NATIVE_DEPLOYMENT_SESSION"})
    )
    write_new(approved.private / "runtime-private.json", private_fixture(approved))
    assert (
        session.authorize(
            approved.grant, approved.grant["humanReference"], "watch", approved.now
        )
        == approved.plan
    )


@pytest.mark.parametrize(
    "mutation",
    [
        lambda v: v.update(rawPassword="no"),
        lambda v: v["environment"].update(S1_HTTP_PORT="47116"),
        lambda v: v["environment"].update(S1_NAMESPACE="lensflow_s1_1111111111111111"),
        lambda v: v["environment"].update(S1_OWNER_MARKER="s1-owned:" + "f" * 64),
        lambda v: v["environment"].update(LENSFLOW_SOURCE_SHA256="f" * 64),
        lambda v: v["accounts"]["client"].update(role="admin"),
        lambda v: v["accounts"]["client"].update(email="real-user@example.com"),
        lambda v: v["accounts"].pop("other-client"),
        lambda v: v["accounts"]["client"].update(password="bad-secret"),
    ],
)
def test_private_frame_cannot_change_owned_scope_or_accounts(approved, mutation):
    value = private_fixture(approved)
    mutation(value)
    with pytest.raises(Refused):
        session.private_payload(value, approved.plan, approved.grant["expiresAtUTC"])


@pytest.mark.parametrize("mode", ["deploy", "watch"])
def test_native_argv_is_pinned_password_only_one_attempt_and_bounded(approved, mode):
    args = session.arguments(approved.plan, "a" * 32, mode)
    assert args[0] == str(session.SSH)
    assert args[-2] == "root@8.138.5.87" and args[args.index("-p") + 1] == "22"
    for option in [
        "StrictHostKeyChecking=yes",
        "HostKeyAlgorithms=ssh-ed25519",
        "ConnectionAttempts=1",
        "NumberOfPasswordPrompts=1",
        "PreferredAuthentications=password",
        "PubkeyAuthentication=no",
        "ForwardAgent=no",
        "PermitLocalCommand=no",
        "ProxyCommand=none",
        "ProxyJump=none",
        "ControlMaster=no",
        "ControlPath=none",
        "ControlPersist=no",
        "UpdateHostKeys=no",
    ]:
        assert option in args
    for key in ["UserKnownHostsFile", "GlobalKnownHostsFile"]:
        assert key + "=" + str(approved.out / "approved.known_hosts") in args
    assert args[1:4] == ["-F", "none", "-T"]
    assert "-R" not in args and "-D" not in args
    remote = shlex.split(args[-1])
    assert remote[:4] == ["/usr/bin/python3", "-u", "-c", session.BOOTSTRAP]
    assert len(subprocess.list2cmdline(args)) < 32767
    if mode == "deploy":
        assert "ClearAllForwardings=yes" in args and "-L" not in args
    else:
        assert "ExitOnForwardFailure=yes" in args and "GatewayPorts=no" in args
        assert args[args.index("-L") + 1] == "127.0.0.1:18000:127.0.0.1:47115"
        assert "ClearAllForwardings=no" in args


@pytest.mark.parametrize(
    "payload",
    [
        '{"nonce":"a","nonce":"a","kind":"public","value":{}}',
        '{"nonce":"a","kind":"public","value":{"x":NaN}}',
        '{"nonce":"a","kind":"public","value":{"x":Infinity}}',
        '{"nonce":"other","kind":"public","value":{}}',
        '{"nonce":"a","kind":"public","value":{},"raw":"secret"}',
        '{"nonce":"a","kind":"unknown","value":{}}',
        '{"nonce":"a","kind":"public","value":[]}',
        "not-json",
    ],
)
def test_wrong_nonce_duplicate_nonfinite_or_unknown_frames_are_rejected(payload):
    with pytest.raises(Refused):
        session.frame(session.FRAME + payload, "a")


def test_only_new_bounded_frame_protocol_accepts_objects():
    value = {"nonce": "a", "kind": "public", "value": {"status": "VERIFIED_FIXTURE"}}
    assert session.frame(session.FRAME + json.dumps(value), "a") == value
    for line in ["LENSFLOW_V3_PREFLIGHT {}", session.FRAME + "x" * 262145]:
        with pytest.raises(Refused):
            session.frame(line, "a")


@pytest.mark.parametrize(
    "name",
    [
        "../grant.json",
        "x/plan.json",
        "..\\grant.json",
        "C:grant.json",
        "runtime.pem",
        "plan.json ",
    ],
)
def test_output_paths_cannot_escape_fixed_fixture_directory(approved, name):
    with pytest.raises(Refused):
        session.output(name)


def fake_child(monkeypatch, frames, stderr=None):
    """The only Popen replacement; all streams are in-memory, with no subprocess."""
    calls = []
    nonce = "a" * 32
    monkeypatch.setattr(session.secrets, "token_hex", lambda _: nonce)
    monkeypatch.setattr(
        session,
        "os",
        SimpleNamespace(
            name="nt",
            isatty=lambda _: True,
            environ=dict(
                os.environ, SSH_ASKPASS="forbidden", SSH_AUTH_SOCK="forbidden"
            ),
        ),
    )

    class Input(io.BytesIO):
        def __init__(self):
            super().__init__()
            self.done = threading.Event()

        def close(self):
            self.done.set()  # Keep captured bytes inspectable by the test.

    class Child:
        def __init__(self):
            self.stdin = Input()
            stdout = b"raw-output-never-persisted\n"
            for kind, value in frames:
                stdout += (
                    session.FRAME
                    + json.dumps({"nonce": nonce, "kind": kind, "value": value})
                    + "\n"
                ).encode()
            self.stdout = io.BytesIO(stdout)
            self.stderr = io.BytesIO(
                stderr
                if stderr is not None
                else (
                    f"debug1: Server host key: ssh-ed25519 {session.FINGERPRINT}\nAuthenticated to 8.138.5.87\nraw-stderr-never-persisted\n"
                ).encode()
            )
            self.returncode = None

        def poll(self):
            return self.returncode

        def kill(self):
            self.returncode = -9
            self.stdin.done.set()

        def wait(self, timeout):
            if not self.stdin.done.wait(min(timeout, 3)):
                raise subprocess.TimeoutExpired("fixture-no-process", timeout)
            self.returncode = self.returncode if self.returncode is not None else 0
            return self.returncode

    child = Child()

    def popen(args, **kwargs):
        calls.append((args, kwargs))
        return child

    monkeypatch.setattr(session.subprocess, "Popen", popen)
    return child, calls


def test_mock_execute_uploads_framed_source_scope_then_exact_archives(
    approved, monkeypatch, capsys
):
    private = private_fixture(approved)
    child, calls = fake_child(
        monkeypatch,
        [
            ("ready", {"status": "READY_FIXED_UPLOAD"}),
            ("private", private),
            ("result", {"status": "VERIFIED_REMOTE_FIXTURE"}),
        ],
    )
    result = session.execute(approved.grant, approved.grant["humanReference"], "deploy")
    assert result["status"] == "VERIFIED_NATIVE_DEPLOYMENT_SESSION" and len(calls) == 1
    assert calls[0][1]["stdin"] == subprocess.PIPE
    assert calls[0][1]["env"]["SSH_ASKPASS_REQUIRE"] == "never"
    assert (
        "SSH_ASKPASS" not in calls[0][1]["env"]
        and "SSH_AUTH_SOCK" not in calls[0][1]["env"]
    )
    stream = io.BytesIO(child.stdin.getvalue())
    source = stream.read(struct.unpack(">I", stream.read(4))[0])
    scope = json.loads(stream.read(struct.unpack(">I", stream.read(4))[0]))
    assert source == session.program()
    assert scope["mode"] == "deploy" and scope["nonce"] == "a" * 32
    assert scope["windowExpiresUTC"] == approved.grant["expiresAtUTC"]
    assert 0 < scope["maxSessionSeconds"] <= 1800
    assert (
        stream.read()
        == (session.CANDIDATE / "lensflow-staging-v3-candidate.tar").read_bytes()
        + (approved.out / "operations.tar").read_bytes()
    )
    assert load(approved.private / "runtime-private.json") == private
    public = (approved.out / "deploy-result.json").read_text(encoding="utf-8")
    console = capsys.readouterr().out
    for secret in [
        private["environment"]["S1_DB_PASSWORD"],
        private["accounts"]["client"]["password"],
        "raw-output-never-persisted",
        "raw-stderr-never-persisted",
    ]:
        assert secret not in public and secret not in console
    with pytest.raises(Refused, match="BUDGET_ALREADY_CONSUMED"):
        session.execute(approved.grant, approved.grant["humanReference"], "deploy")
    assert len(calls) == 1


def test_public_secret_after_private_is_rejected_and_never_persisted(
    approved, monkeypatch, capsys
):
    private = private_fixture(approved)
    secret = private["environment"]["S1_DB_PASSWORD"]
    _, calls = fake_child(
        monkeypatch,
        [("private", private), ("public", {"status": "UNEXPECTED", "value": secret})],
    )
    result = session.execute(approved.grant, approved.grant["humanReference"], "deploy")
    assert not result["status"].startswith("VERIFIED_") and len(calls) == 1
    assert secret not in (approved.out / "deploy-result.json").read_text()
    assert secret not in capsys.readouterr().out


def test_public_secret_before_private_is_never_persisted(approved, monkeypatch, capsys):
    private = private_fixture(approved)
    secret = private["environment"]["S1_DB_PASSWORD"]
    _, calls = fake_child(
        monkeypatch,
        [
            ("public", {"status": secret, "value": secret}),
            ("private", private),
            ("result", {"status": "VERIFIED_REMOTE_FIXTURE"}),
        ],
    )
    result = session.execute(approved.grant, approved.grant["humanReference"], "deploy")
    assert len(calls) == 1
    assert not result["status"].startswith("VERIFIED_")
    assert secret not in (approved.out / "deploy-result.json").read_text()
    assert secret not in capsys.readouterr().out


def test_invalid_private_identity_does_not_leave_prior_public_secret(
    approved, monkeypatch, capsys
):
    private = private_fixture(approved)
    secret = private["accounts"]["client"]["password"]
    private["accounts"]["client"]["role"] = "admin"
    fake_child(monkeypatch, [("public", {"status": secret}), ("private", private)])
    result = session.execute(approved.grant, approved.grant["humanReference"], "deploy")
    assert not result["status"].startswith("VERIFIED_")
    assert secret not in (approved.out / "deploy-result.json").read_text()
    assert not (approved.private / "runtime-private.json").exists()
    assert secret not in capsys.readouterr().out


@pytest.mark.parametrize("leak", [False, True])
def test_mock_watch_uses_loopback_only_and_redacts_existing_private_values(
    approved, monkeypatch, capsys, leak
):
    private = private_fixture(approved)
    secret = private["environment"]["S1_JWT"]
    write_new(approved.private / "runtime-private.json", private)
    write_new(
        approved.out / "deploy-result.json",
        {"status": "VERIFIED_NATIVE_DEPLOYMENT_SESSION"},
    )
    # The real sealed runtime emits this watch ready handshake before polling.
    frames = [
        ("ready", {"nonce": "a" * 32, "mode": "watch"}),
        ("result", {"status": "VERIFIED_REMOTE_WATCH_FIXTURE"}),
    ]
    if leak:
        frames.insert(0, ("public", {"status": secret, "detail": secret}))
    child, calls = fake_child(monkeypatch, frames)
    bindings = []

    class BoundSocket:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def bind(self, address):
            bindings.append(address)

    monkeypatch.setattr(session.socket, "socket", BoundSocket)
    result = session.execute(approved.grant, approved.grant["humanReference"], "watch")
    assert bindings == [("127.0.0.1", 18000)] and len(calls) == 1
    assert result["status"].startswith("VERIFIED_") is not leak
    assert secret not in (approved.out / "watch-result.json").read_text()
    assert secret not in capsys.readouterr().out
    stream = io.BytesIO(child.stdin.getvalue())
    assert stream.read(struct.unpack(">I", stream.read(4))[0]) == session.program()
    scope = json.loads(stream.read(struct.unpack(">I", stream.read(4))[0]))
    assert scope["mode"] == "watch" and stream.read() == b""
    with pytest.raises(Refused, match="BUDGET_ALREADY_CONSUMED"):
        session.execute(approved.grant, approved.grant["humanReference"], "watch")
    assert len(calls) == 1


def test_native_start_failure_consumes_budget_without_retry(approved, monkeypatch):
    monkeypatch.setattr(
        session,
        "os",
        SimpleNamespace(name="nt", isatty=lambda _: True, environ=dict(os.environ)),
    )
    calls = []

    def failed(*args, **kwargs):
        calls.append(args)
        raise OSError("untrusted-error-never-persisted")

    monkeypatch.setattr(session.subprocess, "Popen", failed)
    result = session.execute(approved.grant, approved.grant["humanReference"], "deploy")
    assert result["status"] == "NATIVE_START_FAILED_BUDGET_CONSUMED"
    assert "untrusted-error" not in (approved.out / "deploy-result.json").read_text()
    with pytest.raises(Refused, match="BUDGET_ALREADY_CONSUMED"):
        session.execute(approved.grant, approved.grant["humanReference"], "deploy")
    assert len(calls) == 1


@pytest.mark.parametrize("interactive", [False, True])
def test_execution_needs_both_windows_and_manual_console_before_budget(
    approved, monkeypatch, interactive
):
    monkeypatch.setattr(
        session,
        "os",
        SimpleNamespace(
            name="posix" if interactive else "nt",
            isatty=lambda _: interactive,
            environ=dict(os.environ),
        ),
    )
    with pytest.raises(Refused, match="MANUAL_NATIVE_WINDOWS_CONSOLE"):
        session.execute(approved.grant, approved.grant["humanReference"], "deploy")
    assert not (approved.out / "deploy-start.json").exists()


def test_atomic_budget_creation_prevents_racing_second_session(approved, monkeypatch):
    authorize = session.authorize

    def raced(*args, **kwargs):
        plan = authorize(*args, **kwargs)
        write_new(approved.out / "deploy-start.json", {"consumedByFixtureRacer": True})
        return plan

    monkeypatch.setattr(session, "authorize", raced)
    monkeypatch.setattr(
        session,
        "os",
        SimpleNamespace(name="nt", isatty=lambda _: True, environ=dict(os.environ)),
    )
    with pytest.raises(FileExistsError):
        session.execute(approved.grant, approved.grant["humanReference"], "deploy")
    assert not (approved.out / "deploy-result.json").exists()


@pytest.mark.parametrize(
    "stderr",
    [
        b"raw-native-failure-not-persisted\n",
        b"debug1: Server host key: ssh-ed25519 SHA256:wrong\nAuthenticated to 8.138.5.87\n",
        (
            f"debug1: Server host key: ssh-ed25519 {session.FINGERPRINT}\nPermission denied\n"
        ).encode(),
        b"x" * 131073,
    ],
    ids=["no-auth", "wrong-pin", "permission-denied", "output-budget"],
)
def test_missing_identity_auth_or_excessive_output_cannot_be_verified(
    approved, monkeypatch, stderr
):
    child, calls = fake_child(
        monkeypatch,
        [
            ("ready", {"status": "READY"}),
            ("private", private_fixture(approved)),
            ("result", {"status": "VERIFIED_FIXTURE"}),
        ],
        stderr,
    )
    result = session.execute(approved.grant, approved.grant["humanReference"], "deploy")
    assert not result["status"].startswith("VERIFIED_") and len(calls) == 1
    public = (approved.out / "deploy-result.json").read_text()
    assert "raw-native-failure-not-persisted" not in public
    assert child.poll() is not None


@pytest.mark.parametrize("mode", ["deploy", "watch"])
def test_manual_cmd_never_grants_or_retries_and_fails_closed_without_approval(mode):
    path = Path(session.__file__).parent / f"run-approved-{mode}-02.cmd"
    text = path.read_text(encoding="utf-8")
    assert text.count("remote_session execute") == 1
    assert f"--mode {mode}" in text
    assert "--plan-id remote-deploy-02" in text
    assert "evidence\\remote-deploy-02\\grant.json" in text
    assert (
        'grant.json" goto missing' in text
        and 'approval-reference.txt" goto missing' in text
    )
    assert "exit /b 2" in text and "pause" in text
    assert "authorize" not in text and " prepare" not in text
    assert "password" not in text.lower() and "goto retry" not in text.lower()
    assert "service-diagnostics-01" not in text and "preflight" not in text


@pytest.mark.parametrize("mode", ["deploy", "watch"])
def test_consumed_old_launcher_cannot_select_successor_plan_without_explicit_id(
    monkeypatch, mode
):
    monkeypatch.setattr(sys, "argv", ["remote_session", "execute", "--mode", mode])
    monkeypatch.setattr(
        session,
        "load",
        lambda *_: pytest.fail("old launcher must not even load a successor grant"),
    )
    with pytest.raises(Refused, match="EXPLICIT_NEW_H_PLAN_ID_REQUIRED"):
        session.main()
