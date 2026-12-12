"""Fresh, create-only one-shot Phase A preflight. prepare never opens a socket.

Run from repository root with ``python -m scripts.cloud_release.preflight``.
The operator installs a fresh grant only after matching current authorization.
"""

import argparse
import base64
import getpass
import hashlib
import json
import re
import secrets
import socket
import sys
import threading
import time
import zlib
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REMOTE = ROOT / "deploy/cloud-release/remote_preflight.py"
SCOPE = ROOT / "deploy/cloud-release/READONLY_SCOPE.md"
HOST = "8.138.5.87"
HOST_KEY = "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"
CLIENT_SECONDS = 180
REMOTE_SECONDS = 120
PREFIX = b"CLOUD_RELEASE_PREFLIGHT "


def require(condition, code):
    if not condition:
        raise RuntimeError(code)


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_new(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=True)
        stream.write("\n")


def evidence_path(value):
    path = Path(value).resolve()
    boundary = (ROOT / "docs/handoff/cloud-release-evidence").resolve()
    require(path.is_relative_to(boundary) and path != boundary, "NEW_EVIDENCE_DIRECTORY_REQUIRED")
    return path


def source(nonce):
    require(re.fullmatch(r"[a-f0-9]{32}", nonce) is not None, "INVALID_BOUND_NONCE")
    value = "PREFLIGHT_NONCE=" + repr(nonce) + "\n" + REMOTE.read_text(encoding="utf-8")
    compile(value, "cloud-release-phase-a", "exec")
    return value


def remote_command(value):
    encoded = base64.b64encode(zlib.compress(value.encode("utf-8"))).decode("ascii")
    command = ('/usr/bin/python3 -c "import base64,zlib;exec(zlib.decompress(base64.b64decode(\''
               + encoded + '\')))"')
    require(len(command) <= 32700, "REMOTE_COMMAND_BUDGET")
    return command


def prepare(out):
    out = evidence_path(out)
    require(not out.exists(), "EVIDENCE_DIRECTORY_EXISTS_NO_OVERWRITE")
    nonce = secrets.token_hex(16)
    value = source(nonce)
    remote_command(value)
    bindings = {str(path.relative_to(ROOT)).replace("\\", "/"): digest(path)
                for path in (Path(__file__), REMOTE, SCOPE)}
    plan = {"schemaVersion": 1, "scopeSHA256": digest(SCOPE), "bindings": bindings,
            "nonce": nonce, "remoteSourceSHA256": hashlib.sha256(value.encode()).hexdigest(),
            "ssh": {"host": HOST, "port": 22, "user": "root", "hostKey": HOST_KEY},
            "maxSSHConnections": 1, "maxAuthentications": 1,
            "clientTimeoutSeconds": CLIENT_SECONDS, "remoteTimeoutSeconds": REMOTE_SECONDS,
            "automaticRetry": False, "remoteStateWrites": 0, "deploymentAuthorized": False}
    out.mkdir(parents=True)
    write_new(out / "plan.json", plan)
    template = {"approved": False, "planSHA256": digest(out / "plan.json"),
                "scopeSHA256": digest(SCOPE), "issuedAt": "ABSOLUTE_UTC_REQUIRED",
                "expiresAt": "ABSOLUTE_UTC_REQUIRED", "humanReference": "CURRENT_USER_AUTHORIZATION_REQUIRED",
                "maxSSHConnections": 1, "maxAuthentications": 1, "automaticRetry": False,
                "remoteStateWrites": 0, "deploymentAuthorized": False}
    write_new(out / "grant.template.json", template)
    print(json.dumps({"status": "LOCAL_PLAN_FROZEN_NO_CONNECTION", "evidence": str(out),
                      "planSHA256": digest(out / "plan.json"), "scopeSHA256": digest(SCOPE)}))


def utc(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.tzinfo is not None and parsed.utcoffset().total_seconds() == 0,
            "ABSOLUTE_UTC_REQUIRED")
    return parsed


def validate_grant(grant, plan_sha, scope_sha, now):
    require(grant.get("approved") is True and grant.get("planSHA256") == plan_sha
            and grant.get("scopeSHA256") == scope_sha, "EXACT_FRESH_APPROVAL_REQUIRED")
    start, end = utc(grant["issuedAt"]), utc(grant["expiresAt"])
    require(0 < (end - start).total_seconds() <= 14400 and start <= now < end,
            "APPROVAL_WINDOW_EXPIRED_OR_TOO_LONG")
    require((end - now).total_seconds() >= CLIENT_SECONDS + 15,
            "INSUFFICIENT_REMAINING_APPROVAL_WINDOW")
    require(grant.get("maxSSHConnections") == 1 and grant.get("maxAuthentications") == 1
            and grant.get("automaticRetry") is False and grant.get("remoteStateWrites") == 0
            and grant.get("deploymentAuthorized") is False,
            "READONLY_SINGLE_CONNECTION_BOUNDARY_REQUIRED")
    require(isinstance(grant.get("humanReference"), str)
            and len(grant["humanReference"]) >= 12
            and "REQUIRED" not in grant["humanReference"], "CURRENT_AUTHORIZATION_REFERENCE_REQUIRED")


def load_bound(out):
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    require(plan.get("schemaVersion") == 1 and plan.get("remoteStateWrites") == 0
            and plan.get("deploymentAuthorized") is False and plan.get("automaticRetry") is False,
            "PLAN_BOUNDARY_CHANGED")
    require(plan.get("maxSSHConnections") == 1 and plan.get("maxAuthentications") == 1
            and plan.get("clientTimeoutSeconds") == CLIENT_SECONDS
            and plan.get("remoteTimeoutSeconds") == REMOTE_SECONDS,
            "PLAN_CONNECTION_OR_TIMEOUT_BOUNDARY_CHANGED")
    expected = {str(path.relative_to(ROOT)).replace("\\", "/") for path in (Path(__file__), REMOTE, SCOPE)}
    require(set(plan["bindings"]) == expected
            and all(digest(ROOT / name) == sha for name, sha in plan["bindings"].items()),
            "FROZEN_SOURCE_OR_SCOPE_CHANGED")
    require(plan["ssh"] == {"host": HOST, "port": 22, "user": "root", "hostKey": HOST_KEY},
            "FIXED_SSH_TARGET_CHANGED")
    value = source(plan["nonce"])
    require(hashlib.sha256(value.encode()).hexdigest() == plan["remoteSourceSHA256"],
            "BOUND_REMOTE_SOURCE_CHANGED")
    grant = json.loads((out / "grant.json").read_text(encoding="utf-8"))
    validate_grant(grant, digest(out / "plan.json"), digest(SCOPE), datetime.now(UTC))
    return plan, value


def pinned_key(key):
    fingerprint = "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
    require(key.get_name() == "ssh-ed25519" and fingerprint == HOST_KEY,
            "PINNED_HOST_KEY_MISMATCH_NO_AUTHENTICATION")


def parse_output(raw, nonce):
    require(len(raw) <= 512 * 1024, "REMOTE_OUTPUT_BUDGET")
    frames = [line[len(PREFIX):] for line in raw.splitlines() if line.startswith(PREFIX)]
    require(len(frames) == 1, "REMOTE_RESULT_MISSING_OR_AMBIGUOUS")
    value = json.loads(frames[0])
    require(value.get("schemaVersion") == 1 and value.get("nonce") == nonce
            and value.get("remoteStateWrites") == 0 and value.get("deploymentAuthorized") is False,
            "REMOTE_READONLY_RESULT_BOUNDARY_INVALID")
    require(value.get("status") in {"READONLY_VERIFIED", "ADMISSION_BLOCKED", "NOT_VERIFIED"},
            "REMOTE_RESULT_STATUS_INVALID")
    # Defense in depth: a collector bug must not preserve obvious PII/secrets.
    # Numeric resource sizes can legitimately look like an 11-digit phone.
    # Inspect typed leaves/field names instead of matching the serialized JSON.
    def public_projection(item):
        if isinstance(item, dict):
            forbidden = {"password", "password_hash", "openid", "openid_digest", "email", "phone",
                         "env", "token", "accesskeysecret", "appsecret", "privatekey"}
            return all(key.casefold() not in forbidden
                       and public_projection(part) for key, part in item.items())
        if isinstance(item, list):
            return all(public_projection(part) for part in item)
        if isinstance(item, str):
            return re.search(r"(?<![A-Za-z0-9])(?:\+86)?1[3-9]\d{9}(?![A-Za-z0-9])", item) is None
        return True
    require(public_projection(value), "REMOTE_RESULT_PRIVATE_FIELD_REJECTED")
    return value


def execute(out):
    out = evidence_path(out)
    plan, value = load_bound(out)
    require(not (out / "connection-start.json").exists(), "CONSUMED_CONNECTION_MUST_NOT_RETRY")
    require(sys.stdin.isatty(), "NATIVE_TTY_PASSWORD_REQUIRED_NO_CONNECTION")
    command = remote_command(value)
    # Dependency availability is a local check, before password input or ledger consumption.
    import paramiko

    password = getpass.getpass("Cloud Phase A: root SSH password once (not echoed or saved): ")
    require(bool(password), "EMPTY_PASSWORD_NO_CONNECTION")
    # Asking for input may outlive authorization; re-check before consuming budget.
    load_bound(out)
    grant_sha = digest(out / "grant.json")
    write_new(out / "connection-start.json", {
        "startedAt": datetime.now(UTC).isoformat(), "planSHA256": digest(out / "plan.json"),
        "grantSHA256": grant_sha, "connectionNumber": 1, "maxAuthentications": 1,
        "clientTimeoutSeconds": CLIENT_SECONDS, "remoteTimeoutSeconds": REMOTE_SECONDS,
        "automaticRetry": False, "remoteStateWrites": 0})
    transport = channel = sock = timer = None
    result = {"status": "NOT_VERIFIED", "connectionClosed": False, "automaticRetry": False,
              "remoteStateWrites": 0, "deploymentAuthorized": False}
    started = time.monotonic()

    def close_connection():
        if transport is not None:
            transport.close()
        if sock is not None:
            sock.close()

    try:
        timer = threading.Timer(CLIENT_SECONDS, close_connection)
        timer.daemon = True
        timer.start()
        sock = socket.create_connection((HOST, 22), timeout=10)
        transport = paramiko.Transport(sock)
        transport.get_security_options().key_types = ("ssh-ed25519",)
        transport.start_client(timeout=12)
        pinned_key(transport.get_remote_server_key())
        transport.auth_timeout = 20
        transport.auth_password("root", password, fallback=False)
        password = None
        require(transport.is_authenticated(), "AUTHENTICATION_FAILED_NO_RETRY")
        channel = transport.open_session(timeout=10)
        channel.settimeout(5)
        channel.set_combine_stderr(False)
        channel.exec_command(command)
        channel.shutdown_write()
        raw = bytearray()
        while time.monotonic() - started < CLIENT_SECONDS:
            if channel.recv_ready():
                raw.extend(channel.recv(65536))
                require(len(raw) <= 512 * 1024, "REMOTE_OUTPUT_BUDGET")
            if channel.recv_stderr_ready():
                # Never preserve remote stderr, even on Python startup failure.
                channel.recv_stderr(65536)
            if channel.exit_status_ready() and not channel.recv_ready():
                break
            time.sleep(0.02)
        else:
            raise RuntimeError("CLIENT_180_SECOND_BUDGET_NO_RECONNECT")
        code = channel.recv_exit_status()
        result = parse_output(bytes(raw), plan["nonce"])
        result["exitCode"] = code
        require(code == 0, "REMOTE_PROCESS_FAILED")
    except Exception as error:  # noqa: BLE001 - never export third-party exception messages.
        # Only controlled RuntimeError codes are exported; third-party messages may contain secrets.
        reason = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
        result.update(status="NOT_VERIFIED", reason=reason)
    finally:
        password = None
        if channel is not None:
            channel.close()
        close_connection()
        if timer is not None:
            timer.cancel()
        result.update(connectionClosed=True, seconds=round(time.monotonic() - started, 3),
                      completedAt=datetime.now(UTC).isoformat(),
                      planSHA256=digest(out / "plan.json"), grantSHA256=grant_sha)
        write_new(out / "result.json", result)
    print(json.dumps({key: result[key] for key in ("status", "connectionClosed", "seconds")}, ensure_ascii=True))
    return 0 if result["status"] == "READONLY_VERIFIED" else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "execute", "status"))
    parser.add_argument("--out", default=str(ROOT / "docs/handoff/cloud-release-evidence/preflight-01"))
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            prepare(args.out)
            return 0
        if args.action == "execute":
            return execute(args.out)
        out = evidence_path(args.out)
        print(json.dumps({"connectionBudgetConsumed": (out / "connection-start.json").exists(),
                          "resultExists": (out / "result.json").exists(), "networkAccess": False}))
        return 0
    except Exception as error:  # noqa: BLE001 - local refusal is always sanitized.
        reason = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
        print(json.dumps({"status": "LOCAL_REFUSAL_NO_NEW_CONNECTION", "reason": reason}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
