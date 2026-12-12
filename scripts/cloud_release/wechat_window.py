"""Prepare one reviewed WeChat-only window; never infer a remote grant.

Only execute opens SSH. Credentials use the native terminal and never enter the
plan, argv or evidence. Preparation freezes the existing release and operators.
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

from scripts.cloud_release import cutover
from scripts.cloud_release import preflight as common

ROOT = common.ROOT
OUT = ROOT / "docs/handoff/cloud-release-evidence/wechat-window-01"
SCOPE = ROOT / "deploy/cloud-release/WECHAT_WINDOW_01_SCOPE.md"
PRIOR = ROOT / "docs/handoff/cloud-release-evidence/forward-02"
MODULES = {
    "GUARD": ROOT / "deploy/cloud-release/remote_build.py",
    "SWITCH": ROOT / "deploy/cloud-release/api_switch.py",
    "WINDOW": ROOT / "deploy/cloud-release/wechat_window_remote.py",
}
IMAGE = "sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0"
SOURCE = "0727129dfe1b0f6d3e44506bc23aa4ccf4aec56b0c7af0b9065ff15fdd493d93"
CURRENT_API = "71d24a2bd1af68c96678ab931060419e85d1d23a9a93de5b311dae6835bc6757"
DELTA = "/opt/lensflow-staging-v3/releases/cloud-0727129dfe1b-5d741b05/compose.cloud-auth-5d741b0580506080.json"
DELTA_SHA = "d70ce4e818ec267be89d6b3af8dba9429633e4ebbf3fb89cd076ff0bbaab50d8"
PREFIX = b"CLOUD_WECHAT_WINDOW_RESULT "
CLIENT_SECONDS = 900


def bindings():
    paths = [SCOPE, *MODULES.values(), ROOT / "scripts/cloud_release/cutover.py",
             ROOT / "scripts/cloud_release/preflight.py", ROOT / "scripts/cloud_release/wechat_window.py",
             PRIOR / "plan.json", PRIOR / "result.json"]
    return {p.relative_to(ROOT).as_posix(): common.digest(p) for p in paths}


def base_remote():
    prior, result = [json.loads((PRIOR / name).read_bytes()) for name in ("plan.json", "result.json")]
    common.require(result["status"] == "CLOUD_API_AND_WEB_DEPLOYED" and result["connectionClosed"] is True
                   and result["api"]["apiContainerID"] == CURRENT_API and result["imageID"] == IMAGE
                   and result["sourceSHA256"] == SOURCE, "WECHAT_CURRENT_RELEASE_PROOF_REQUIRED")
    old = prior["remote"]
    host = copy.deepcopy(old["hostGuard"])
    host["containerIDs"]["api"] = CURRENT_API
    host["imageIDs"]["api"] = IMAGE
    layers = copy.deepcopy(old["apiSwitch"]["composeLayers"])
    layers.append({"path": DELTA, "sha256": DELTA_SHA})
    return {"releaseDirectory": "cloud-wechat-window-01", "hostGuard": host,
            "composeLayers": layers, "siteConfigSHA256": old["siteConfigSHA256"],
            "owner": "s1-owned:716a8c96d9042d781b20281c7bf910815541c29f634a812b7285442b9907dd33",
            "currentAPI": CURRENT_API, "imageID": IMAGE, "sourceSHA256": SOURCE,
            "pilotId": "cloudrelease-5d741b0580506080"}


def program(remote):
    body = "import sys,types\n"
    for name, path in MODULES.items():
        source = path.read_text(encoding="utf-8")
        compile(source, name, "exec")
        body += name + "=types.ModuleType(" + repr("lf_wechat_window_" + name) + ");sys.modules[" + name + ".__name__]=" + name + "\n"
        body += "exec(" + repr(source) + "," + name + ".__dict__)\n"
    body += "WINDOW.main(" + repr(remote) + ",GUARD,SWITCH)\n"
    raw = body.encode()
    common.require(len(raw) < 256 * 1024, "WECHAT_OPERATOR_PROGRAM_BUDGET")
    compile(body, "sealed-wechat-window", "exec")
    return raw


def prepare():
    common.require(not OUT.exists(), "WECHAT_FRESH_EVIDENCE_REQUIRED")
    remote = {**base_remote(), "nonce": secrets.token_hex(8)}
    template = program({**remote, "issuedAt": "APPROVED_ABSOLUTE_UTC_START",
                        "expiresAt": "APPROVED_ABSOLUTE_UTC_END"})
    plan = {"operation": "SAME_IMAGE_WECHAT_ONLY_RESTRICTED_WINDOW", "scopeSHA256": common.digest(SCOPE),
            "ssh": {"host": common.HOST, "port": 22, "user": "root", "hostKey": common.HOST_KEY},
            "maxSSHConnections": 1, "maxAuthentications": 1, "automaticRetry": False,
            "clientTimeoutSeconds": CLIENT_SECONDS, "remoteTimeoutSeconds": 600,
            "permissions": {"newSMS": 0, "wechatPhoneExchanges": 1, "wechatRequestCumulativeLimit": 20,
                            "newAccounts": 0, "businessWrites": 0, "imageBuilds": 0, "migrations": 0},
            "bindings": bindings(), "remote": remote,
            "programTemplateSHA256": hashlib.sha256(template).hexdigest()}
    OUT.mkdir(parents=True)
    common.write_new(OUT / "plan.json", plan)
    common.write_new(OUT / "grant.template.json", {
        "approved": False, "planSHA256": common.digest(OUT / "plan.json"), "scopeSHA256": common.digest(SCOPE),
        "issuedAt": "ABSOLUTE_UTC_AFTER_FRESH_APPROVAL", "expiresAt": "AT_MOST_FOUR_HOURS_LATER",
        "humanReference": "FRESH_PRECISE_USER_AUTHORIZATION_REQUIRED", "maxSSHConnections": 1,
        "maxAuthentications": 1, "automaticRetry": False, "freeWechatPhoneQuotaConfirmed": True,
        "permissions": plan["permissions"]})
    for name in plan["bindings"]:
        target = OUT / "frozen" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write((ROOT / name).read_bytes())
    print(json.dumps({"status": "REMOTE_AUTHORIZATION_REQUIRED_NO_CONNECTION",
                      "planSHA256": common.digest(OUT / "plan.json"), "scopeSHA256": common.digest(SCOPE)}))


def validate_grant(grant, plan, *, now=None):
    now = datetime.now(UTC) if now is None else now
    common.require(grant.get("approved") is True
                   and grant.get("planSHA256") == common.digest(OUT / "plan.json")
                   and grant.get("scopeSHA256") == plan["scopeSHA256"] == common.digest(SCOPE)
                   and grant.get("permissions") == plan["permissions"]
                   and grant.get("freeWechatPhoneQuotaConfirmed") is True
                   and type(grant.get("maxSSHConnections")) is int and grant["maxSSHConnections"] == 1
                   and type(grant.get("maxAuthentications")) is int and grant["maxAuthentications"] == 1
                   and grant.get("automaticRetry") is False, "WECHAT_EXACT_FRESH_AUTHORIZATION_REQUIRED")
    start, end = common.utc(grant["issuedAt"]), common.utc(grant["expiresAt"])
    common.require(timedelta(0) < end - start <= timedelta(hours=4) and start <= now < end
                   and end - now > timedelta(seconds=CLIENT_SECONDS + 15), "WECHAT_FRESH_FOUR_HOUR_WINDOW_REQUIRED")
    common.require(isinstance(grant.get("humanReference"), str) and len(grant["humanReference"]) >= 12
                   and "REQUIRED" not in grant["humanReference"], "WECHAT_USER_AUTHORIZATION_REFERENCE_REQUIRED")
    return {**plan["remote"], "issuedAt": grant["issuedAt"], "expiresAt": grant["expiresAt"]}


def load():
    plan, grant = [json.loads((OUT / name).read_bytes()) for name in ("plan.json", "grant.json")]
    common.require(plan["bindings"] == bindings(), "WECHAT_FROZEN_INPUT_CHANGED")
    common.require({k: v for k, v in plan["remote"].items() if k != "nonce"} == base_remote()
                   and re.fullmatch(r"[a-f0-9]{16}", plan["remote"]["nonce"]), "WECHAT_FROZEN_REMOTE_SCOPE_CHANGED")
    common.require(plan["ssh"] == {"host": common.HOST, "port": 22, "user": "root", "hostKey": common.HOST_KEY}
                   and plan["maxSSHConnections"] == plan["maxAuthentications"] == 1
                   and plan["automaticRetry"] is False and plan["clientTimeoutSeconds"] == CLIENT_SECONDS
                   and plan["remoteTimeoutSeconds"] == 600, "WECHAT_CONNECTION_BOUNDARY_CHANGED")
    template = program({**plan["remote"], "issuedAt": "APPROVED_ABSOLUTE_UTC_START", "expiresAt": "APPROVED_ABSOLUTE_UTC_END"})
    common.require(hashlib.sha256(template).hexdigest() == plan["programTemplateSHA256"], "WECHAT_FROZEN_PROGRAM_CHANGED")
    return plan, validate_grant(grant, plan)


def safe_result(value):
    if isinstance(value, dict):
        blocked = {"env", "environment", "password", "password_hash", "phone", "phones", "openid",
                   "openid_digest", "access_token", "token", "appsecret", "accesskeysecret"}
        return all(k.casefold() not in blocked and safe_result(v) for k, v in value.items())
    if isinstance(value, list):
        return all(safe_result(v) for v in value)
    if isinstance(value, str):
        return re.search(r"(?<![A-Za-z0-9])(?:\+86)?1[3-9][0-9]{9}(?![A-Za-z0-9])", value) is None
    return True


def parse_output(raw, nonce, exit_code=0):
    common.require(type(exit_code) is int and exit_code == 0, "WECHAT_REMOTE_PROCESS_FAILED")
    common.require(len(raw) <= 256 * 1024, "WECHAT_RESULT_BUDGET")
    frames = [line[len(PREFIX):] for line in raw.splitlines() if line.startswith(PREFIX)]
    common.require(len(frames) == 1, "WECHAT_RESULT_MISSING_OR_AMBIGUOUS")
    value = json.loads(frames[0])
    common.require(value.get("nonce") == nonce and safe_result(value), "WECHAT_RESULT_BINDING_OR_PRIVATE_DATA_REJECTED")
    return value


def execute():
    import paramiko

    _, remote = load()
    common.require(sys.stdin.isatty() and not (OUT / "connection-start.json").exists(), "WECHAT_NATIVE_TTY_OR_UNUSED_BUDGET_REQUIRED")
    password = getpass.getpass("WeChat-only window: root SSH password once (not echoed or saved): ")
    common.require(bool(password), "EMPTY_PASSWORD_NO_CONNECTION")
    _, remote = load()
    data = program(remote)
    common.write_new(OUT / "connection-start.json", {"at": datetime.now(UTC).isoformat(),
        "planSHA256": common.digest(OUT / "plan.json"), "grantSHA256": common.digest(OUT / "grant.json"),
        "programSHA256": hashlib.sha256(data).hexdigest(), "maxSSHConnections": 1, "maxAuthentications": 1,
        "automaticRetry": False, "timeoutSeconds": CLIENT_SECONDS})
    sock = transport = timer = channel = None
    result = {"status": "NOT_VERIFIED", "automaticRetry": False}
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
        common.require(transport.is_authenticated(), "WECHAT_SSH_AUTHENTICATION_FAILED")
        channel = transport.open_session(timeout=10)
        channel.settimeout(5)
        channel.exec_command(cutover.bootstrap(data))
        channel.sendall(data)
        channel.shutdown_write()
        raw = bytearray()
        deadline = time.monotonic() + 620
        while time.monotonic() < deadline:
            if channel.recv_ready():
                raw.extend(channel.recv(65536))
                common.require(len(raw) <= 256 * 1024, "WECHAT_RESULT_BUDGET")
            if channel.recv_stderr_ready():
                channel.recv_stderr(65536)  # Never persist provider/config/subprocess diagnostics.
            if channel.exit_status_ready() and not channel.recv_ready():
                break
            time.sleep(.05)
        else:
            raise RuntimeError("WECHAT_CHANNEL_TIMEOUT_NO_RETRY")
        code = channel.recv_exit_status()
        result = parse_output(raw, remote["nonce"], code)
        result["sshExitCode"] = code
    except Exception as error:  # noqa: BLE001 - never export credentials or third-party payloads.
        result["status"] = "WECHAT_WINDOW_STOPPED"
        result["reason"] = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
    finally:
        password = None
        if channel:
            channel.close()
        if transport:
            transport.close()
        if sock:
            sock.close()
        if timer:
            timer.cancel()
        result.update(connectionClosed=True, at=datetime.now(UTC).isoformat(), planSHA256=common.digest(OUT / "plan.json"))
        common.write_new(OUT / "result.json", result)
    print(json.dumps({"status": result["status"], "connectionClosed": True}))
    return 0 if result["status"] == "WECHAT_ONLY_WINDOW_VERIFIED" else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "execute"])
    args = parser.parse_args()
    return prepare() if args.action == "prepare" else execute()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # noqa: BLE001 - sanitize all local pre-connection failures.
        reason = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
        print(json.dumps({"status": "WECHAT_WINDOW_LOCAL_REFUSAL", "reason": reason}))
        raise SystemExit(2) from None
