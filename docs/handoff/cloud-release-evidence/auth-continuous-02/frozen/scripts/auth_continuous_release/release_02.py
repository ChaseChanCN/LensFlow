"""Freeze and execute one precisely approved continuous-auth API increment.

Preparation never connects. Deployment keeps its own finite authorization even
though the reviewed application's authentication policy has no pilot expiry.
"""

import argparse
import copy
import getpass
import hashlib
import json
import re
import secrets
import socket
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath

from scripts.auth_continuous_release import package
from scripts.cloud_release import cutover
from scripts.cloud_release import preflight as common

ROOT = common.ROOT
OUT = ROOT / "docs/handoff/cloud-release-evidence/auth-continuous-02"
SCOPE = ROOT / "deploy/auth-continuous/APPROVAL_REQUEST_02.md"
PRIOR = ROOT / "docs/handoff/cloud-release-evidence/forward-02"
WINDOW = ROOT / "docs/handoff/cloud-release-evidence/wechat-window-01"
MODULES = {
    "GUARD": ROOT / "deploy/cloud-release/remote_build.py",
    "SWITCH": ROOT / "deploy/cloud-release/api_switch.py",
    "MAIN": ROOT / "deploy/auth-continuous/remote_operator_02.py",
}
PREFIX = b"CLOUD_AUTH_CONTINUOUS_RESULT "
CLIENT_SECONDS = 1800
PERMISSIONS = {
    "continuousAudience": "public-cn", "dailyFeeBudget": "unlimited",
    "runtimeExpiry": None, "operatorProviderCalls": 0, "migrations": 0,
    "operatorAccountWrites": 0, "webPublish": False, "automaticRollback": False,
}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def bindings(artifact):
    files = [SCOPE, Path(__file__), Path(package.__file__), package.ROOT / package.DOCKERFILE,
             ROOT / "scripts/cloud_release/cutover.py", ROOT / "scripts/cloud_release/preflight.py",
             ROOT / "scripts/cloud_release/package_api.py", ROOT / "scripts/staging_v2/build_manifest.py",
             ROOT / "scripts/staging_v2/common.py", *MODULES.values(),
             PRIOR / "plan.json", PRIOR / "result.json", WINDOW / "plan.json", WINDOW / "grant.json",
             WINDOW / "result.json", artifact / "release.json", artifact / "source-manifest.json"]
    return {p.relative_to(ROOT).as_posix(): common.digest(p) for p in files}


def verify_artifact(artifact):
    artifact = Path(artifact).resolve()
    common.require(artifact.is_relative_to(ROOT / "artifacts/auth-continuous/api"), "CONTINUOUS_ARTIFACT_BOUNDARY")
    report = read(artifact / "release.json")
    common.require(report["baseImageID"] == package.BASE_IMAGE_ID and report["releaseKind"] == "continuous-auth"
                   and report["targetRevision"] == "f3c4a7b9d10e" and report["dependenciesChanged"] is False,
                   "CONTINUOUS_ARTIFACT_IDENTITY_CHANGED")
    source, extra = package.snapshot(ROOT)
    common.require(source == read(artifact / "source-manifest.json")
                   and source["sourceSHA256"] == report["sourceSHA256"]
                   and extra[0]["sha256"] == report["operatorSHA256"]
                   and extra[1]["sha256"] == report["dockerfileSHA256"], "CONTINUOUS_SOURCE_CHANGED_SINCE_PACKAGE")
    for name, size, sha in (("context.tar", report["contextBytes"], report["contextSHA256"]),
                            ("build-inputs.json", report["inputsBytes"], report["inputsSHA256"])):
        path = artifact / name
        common.require(path.stat().st_size == size and common.digest(path) == sha, "CONTINUOUS_ARTIFACT_BYTES_CHANGED")
    package.verify_context(artifact / "context.tar", report["inputs"])
    common.require(read(artifact / "build-inputs.json") == report["inputs"], "CONTINUOUS_BUILD_INPUTS_CHANGED")
    return report


def base_remote(artifact):
    report = verify_artifact(artifact)
    prior, deployed, window, grant = read(PRIOR / "plan.json"), read(PRIOR / "result.json"), read(WINDOW / "result.json"), read(WINDOW / "grant.json")
    common.require(deployed["status"] == "CLOUD_API_AND_WEB_DEPLOYED"
                   and window["status"] == "WECHAT_ONLY_WINDOW_VERIFIED" and window["connectionClosed"] is True
                   and window["imageID"] == package.BASE_IMAGE_ID, "CONTINUOUS_CURRENT_RECEIPT_REQUIRED")
    host = copy.deepcopy(prior["remote"]["hostGuard"])
    host["containerIDs"]["api"] = window["apiContainerID"]
    host["imageIDs"]["api"] = window["imageID"]
    projection = cutover.module(MODULES["MAIN"], "continuous_local_plan_projection")
    # Use successful Linux receipts, never str(native Path('/opt/...')) on the
    # Windows preparation host. Serialized remote paths must be POSIX strings.
    layers = copy.deepcopy(read(WINDOW / "plan.json")["remote"]["composeLayers"])
    prior_window = {"issuedAt": grant["issuedAt"], "expiresAt": grant["expiresAt"], "smsUsed": window["afterUsed"]["sms"]}
    layers += [{"path": "/opt/lensflow-staging-v3/releases/cloud-wechat-window-01/compose.wechat-window.json",
                "sha256": projection.expected_eighth_sha(prior_window)}]
    keys = ("sourceSHA256", "operatorSHA256", "dockerfileSHA256", "releaseSHA256", "contextSHA256", "contextBytes", "inputsSHA256", "inputsBytes", "baseImageID")
    return {**{key: report[key] for key in keys}, "hostGuard": host, "composeLayers": layers,
            "siteConfigSHA256": prior["remote"]["siteConfigSHA256"], "currentAPI": window["apiContainerID"],
            "priorSourceSHA256": window["sourceSHA256"], "owner": projection.OWNER, "priorWindow": prior_window}


def assert_linux_paths(remote):
    paths = [row["path"] for row in remote["composeLayers"]]
    common.require(len(paths) == len(set(paths)) == 8, "CONTINUOUS_LOCAL_LINUX_LAYER_COUNT_REQUIRED")
    for value in paths:
        common.require(isinstance(value, str), "CONTINUOUS_LOCAL_LINUX_PATH_STRING_REQUIRED")
        path = PurePosixPath(value)
        common.require(value.startswith("/opt/lensflow-staging-v3/") and "\\" not in value
                       and ".." not in path.parts and path.is_absolute() and path.as_posix() == value,
                       "CONTINUOUS_LOCAL_CANONICAL_LINUX_PATH_REQUIRED")


def validate_remote_contract(remote, issued_at=None, expires_at=None):
    # Execute the actual receiver's PURE admission locally, before connection.
    # Local structural-check times are not grants or live authentication dates.
    now = datetime.now(UTC)
    value = {**remote, "issuedAt": issued_at or now.isoformat(),
             "expiresAt": expires_at or (now + timedelta(hours=4)).isoformat(),
             "operationStartedAt": now.isoformat()}
    receiver = cutover.module(MODULES["MAIN"], "continuous_v02_local_receiver")
    projection = cutover.module(MODULES["SWITCH"], "continuous_v02_local_projection")
    assert_linux_paths(value)
    receiver.validate_linux_paths(value, projection)
    receiver.validate_plan(value, projection, now=now)


def program(remote, action):
    common.require(action in {"initialize", "apply"}, "CONTINUOUS_ACTION_INVALID")
    body = "import sys,types\n"
    for name, path in MODULES.items():
        source = path.read_text(encoding="utf-8")
        compile(source, name, "exec")
        body += name + "=types.ModuleType(" + repr("lf_continuous_" + name) + ");sys.modules[" + name + ".__name__]=" + name + "\n"
        body += "exec(" + repr(source) + "," + name + ".__dict__)\n"
    body += "MAIN.main(" + repr(remote) + "," + repr(action) + ",GUARD,SWITCH)\n"
    raw = body.encode()
    common.require(len(raw) <= 256 * 1024, "CONTINUOUS_PROGRAM_BUDGET")
    compile(body, "sealed-continuous-auth", "exec")
    return raw


def prepare(artifact):
    artifact = Path(artifact).resolve()
    common.require(not OUT.exists(), "CONTINUOUS_FRESH_EVIDENCE_REQUIRED")
    nonce = secrets.token_hex(8)
    remote = {**base_remote(artifact), "nonce": nonce}
    remote["releaseDirectory"] = "cloud-continuous-" + remote["sourceSHA256"][:12] + "-" + nonce[:8]
    validate_remote_contract(remote)
    template = {**remote, "issuedAt": "APPROVED_UTC_START", "expiresAt": "APPROVED_UTC_END", "operationStartedAt": "CURRENT_OPERATION_UTC_START"}
    plan = {"operation": "PUBLIC_CONTINUOUS_AUTH_APPLICATION_INCREMENT", "scopeSHA256": common.digest(SCOPE),
            "ssh": {"host": common.HOST, "port": 22, "user": "root", "hostKey": common.HOST_KEY},
            "maxSSHConnections": 1, "maxAuthentications": 1, "maxExecutionChannels": 2,
            "clientTimeoutSeconds": CLIENT_SECONDS, "remoteTimeoutSeconds": 1200, "automaticRetry": False,
            "permissions": PERMISSIONS, "artifact": artifact.relative_to(ROOT).as_posix(), "bindings": bindings(artifact),
            "remote": remote, "programTemplates": {a: hashlib.sha256(program(template, a)).hexdigest() for a in ("initialize", "apply")}}
    OUT.mkdir(parents=True)
    common.write_new(OUT / "plan.json", plan)
    common.write_new(OUT / "grant.template.json", {"approved": False, "planSHA256": common.digest(OUT / "plan.json"),
        "scopeSHA256": common.digest(SCOPE), "issuedAt": "ABSOLUTE_UTC_AFTER_APPROVAL", "expiresAt": "AT_MOST_FOUR_HOURS_LATER",
        "humanReference": "FRESH_EXACT_DEPLOYMENT_AUTHORIZATION_REQUIRED", "maxSSHConnections": 1,
        "maxAuthentications": 1, "automaticRetry": False, "permissions": PERMISSIONS})
    for name in plan["bindings"]:
        target = OUT / "frozen" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write((ROOT / name).read_bytes())
    print(json.dumps({"status": "CONTINUOUS_RELEASE_FROZEN_AUTHORIZATION_REQUIRED", "planSHA256": common.digest(OUT / "plan.json"),
                      "sourceSHA256": remote["sourceSHA256"], "releaseDirectory": remote["releaseDirectory"]}))


def validate_grant(grant, plan, *, now=None):
    now = datetime.now(UTC) if now is None else now
    common.require(grant.get("approved") is True and grant.get("planSHA256") == common.digest(OUT / "plan.json")
                   and grant.get("scopeSHA256") == plan["scopeSHA256"] == common.digest(SCOPE)
                   and grant.get("permissions") == plan["permissions"] == PERMISSIONS
                   and type(grant.get("maxSSHConnections")) is int and grant["maxSSHConnections"] == 1
                   and type(grant.get("maxAuthentications")) is int and grant["maxAuthentications"] == 1
                   and grant.get("automaticRetry") is False, "CONTINUOUS_EXACT_NEW_APPROVAL_REQUIRED")
    start, end = common.utc(grant["issuedAt"]), common.utc(grant["expiresAt"])
    common.require(timedelta(0) < end - start <= timedelta(hours=4) and start <= now < end
                   and end - now > timedelta(seconds=CLIENT_SECONDS + 30), "CONTINUOUS_DEPLOYMENT_GRANT_EXPIRED")
    common.require(isinstance(grant.get("humanReference"), str) and len(grant["humanReference"]) >= 12
                   and "REQUIRED" not in grant["humanReference"], "CONTINUOUS_AUTHORIZATION_REFERENCE_REQUIRED")
    return start, end


def load():
    plan, grant = read(OUT / "plan.json"), read(OUT / "grant.json")
    artifact = ROOT / plan["artifact"]
    common.require(plan["bindings"] == bindings(artifact), "CONTINUOUS_FROZEN_INPUT_CHANGED")
    common.require({k: v for k, v in plan["remote"].items() if k not in {"nonce", "releaseDirectory"}} == base_remote(artifact)
                   and re.fullmatch(r"[a-f0-9]{16}", plan["remote"]["nonce"]), "CONTINUOUS_FROZEN_PLAN_CHANGED")
    common.require(plan["remote"]["releaseDirectory"] == "cloud-continuous-" + plan["remote"]["sourceSHA256"][:12] + "-" + plan["remote"]["nonce"][:8], "CONTINUOUS_RELEASE_PATH_CHANGED")
    common.require(plan["ssh"] == {"host": common.HOST, "port": 22, "user": "root", "hostKey": common.HOST_KEY}
                   and plan["maxSSHConnections"] == plan["maxAuthentications"] == 1
                   and plan["maxExecutionChannels"] == 2 and plan["clientTimeoutSeconds"] == CLIENT_SECONDS
                   and plan["remoteTimeoutSeconds"] == 1200 and plan["automaticRetry"] is False,
                   "CONTINUOUS_CONNECTION_BOUNDARY_CHANGED")
    template = {**plan["remote"], "issuedAt": "APPROVED_UTC_START", "expiresAt": "APPROVED_UTC_END", "operationStartedAt": "CURRENT_OPERATION_UTC_START"}
    common.require(plan["programTemplates"] == {a: hashlib.sha256(program(template, a)).hexdigest() for a in ("initialize", "apply")}, "CONTINUOUS_PROGRAM_CHANGED")
    validate_grant(grant, plan)
    validate_remote_contract(plan["remote"], grant["issuedAt"], grant["expiresAt"])
    return plan, grant


def safe(value):
    if isinstance(value, dict):
        blocked = {"env", "environment", "password", "password_hash", "phone", "phones", "openid", "access_token", "token", "appsecret"}
        return all(key.casefold() not in blocked and safe(part) for key, part in value.items())
    if isinstance(value, list):
        return all(safe(part) for part in value)
    if isinstance(value, str):
        return re.search(r"(?<![A-Za-z0-9])(?:\+86)?1[3-9][0-9]{9}(?![A-Za-z0-9])", value) is None
    return True


def phase(transport, remote, action, deadline):
    data = program(remote, action)
    channel = transport.open_session(timeout=10)
    raw = bytearray()
    try:
        channel.settimeout(5)
        channel.exec_command(cutover.bootstrap(data))
        channel.sendall(data)
        channel.shutdown_write()
        while time.monotonic() < deadline:
            if channel.recv_ready():
                raw.extend(channel.recv(65536))
                common.require(len(raw) <= 256 * 1024, "CONTINUOUS_RESULT_BUDGET")
            if channel.recv_stderr_ready():
                channel.recv_stderr(65536)
            if channel.exit_status_ready() and not channel.recv_ready():
                break
            time.sleep(.05)
        else:
            raise RuntimeError("CONTINUOUS_CHANNEL_DEADLINE_NO_RETRY")
        common.require(channel.recv_exit_status() == 0, "CONTINUOUS_REMOTE_PROCESS_FAILED")
        frames = [line[len(PREFIX):] for line in raw.splitlines() if line.startswith(PREFIX)]
        common.require(len(frames) == 1, "CONTINUOUS_RESULT_MISSING_OR_AMBIGUOUS")
        result = json.loads(frames[0])
        common.require(result.get("nonce") == remote["nonce"] and safe(result), "CONTINUOUS_PRIVATE_OR_UNBOUND_RESULT")
        return result
    finally:
        channel.close()


def execute():
    import paramiko

    load()
    common.require(sys.stdin.isatty() and not (OUT / "connection-start.json").exists(), "CONTINUOUS_UNUSED_BUDGET_AND_NATIVE_TTY_REQUIRED")
    password = getpass.getpass("Continuous public auth: root SSH password once (not echoed or saved): ")
    common.require(bool(password), "EMPTY_PASSWORD_NO_CONNECTION")
    plan, grant = load()
    remote = {**plan["remote"], "issuedAt": grant["issuedAt"], "expiresAt": grant["expiresAt"], "operationStartedAt": datetime.now(UTC).isoformat()}
    common.write_new(OUT / "connection-start.json", {"at": remote["operationStartedAt"], "planSHA256": common.digest(OUT / "plan.json"),
        "grantSHA256": common.digest(OUT / "grant.json"), "maxSSHConnections": 1, "maxAuthentications": 1,
        "automaticRetry": False, "remoteOperationPlan": remote})
    sock = transport = timer = None
    result = {"status": "NOT_VERIFIED", "automaticRetry": False}
    deadline = time.monotonic() + 1200
    try:
        def close():
            if transport:
                transport.close()
            if sock:
                sock.close()

        timer = threading.Timer(CLIENT_SECONDS, close)
        timer.daemon = True
        timer.start()
        sock = socket.create_connection((common.HOST, 22), timeout=10)
        transport = paramiko.Transport(sock)
        transport.get_security_options().key_types = ("ssh-ed25519",)
        transport.start_client(timeout=12)
        common.pinned_key(transport.get_remote_server_key())
        transport.auth_timeout = 20
        transport.auth_password("root", password, fallback=False)
        password = None
        common.require(transport.is_authenticated(), "CONTINUOUS_SSH_AUTHENTICATION_FAILED")
        initialized = phase(transport, remote, "initialize", deadline)
        common.write_new(OUT / "initialize-result.json", initialized)
        common.require(initialized["status"] == "CONTINUOUS_PRIVATE_DIRECTORY_CREATED", "CONTINUOUS_INITIALIZATION_REFUSED")
        artifact = ROOT / plan["artifact"]
        sftp = paramiko.SFTPClient.from_transport(transport)
        try:
            sftp.get_channel().settimeout(30)
            for name in ("context.tar", "build-inputs.json"):
                target = "/opt/lensflow-staging-v3/releases/" + remote["releaseDirectory"] + "/" + name
                with sftp.file(target, "wx") as stream:
                    stream.chmod(0o600)
                    with (artifact / name).open("rb") as local:
                        for block in iter(lambda: local.read(65536), b""):
                            common.require(time.monotonic() < deadline - 60, "CONTINUOUS_UPLOAD_DEADLINE")
                            stream.write(block)
                common.require(sftp.stat(target).st_size == (artifact / name).stat().st_size, "CONTINUOUS_UPLOAD_SIZE_CHANGED")
        finally:
            sftp.close()
        result = phase(transport, remote, "apply", deadline + 5)
    except Exception as error:  # noqa: BLE001 - never persist third-party config/credential diagnostics.
        result["status"] = "CONTINUOUS_RELEASE_STOPPED"
        result["reason"] = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
    finally:
        password = None
        if transport:
            transport.close()
        if sock:
            sock.close()
        if timer:
            timer.cancel()
        result.update(connectionClosed=True, at=datetime.now(UTC).isoformat(), planSHA256=common.digest(OUT / "plan.json"))
        common.write_new(OUT / "result.json", result)
    print(json.dumps({"status": result["status"], "connectionClosed": True}))
    return 0 if result["status"] == "CONTINUOUS_AUTH_API_DEPLOYED" else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "execute"])
    parser.add_argument("--artifact")
    args = parser.parse_args()
    return prepare(args.artifact) if args.action == "prepare" else execute()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # noqa: BLE001 - sanitize local refusals before any connection.
        reason = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
        print(json.dumps({"status": "CONTINUOUS_RELEASE_LOCAL_REFUSAL", "reason": reason}))
        raise SystemExit(2) from None
