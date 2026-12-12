"""Prepare or execute one separately approved time-only renewal. No implicit grant."""

import base64
import getpass
import hashlib
import json
import socket
import sys
import threading
import time
import zlib
from datetime import UTC, datetime
from pathlib import Path

import paramiko

ROOT = Path(__file__).resolve().parents[2]
SCOPE = ROOT / "deploy/roadshow/RENEW_AUTH_WINDOW_01.md"
OUT = ROOT / "docs/handoff/roadshow-evidence/renewal-01"
HOST_KEY = "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source():
    return ((ROOT / "scripts/m2_r1_ops/common.py").read_text(encoding="utf-8")
            + "\nRENEW_SCOPE_SHA=" + repr(digest(SCOPE)) + "\n"
            + (ROOT / "deploy/roadshow/remote_auth_window.py").read_text(encoding="utf-8"))


def write_new(name, value):
    with (OUT / name).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)


def prepare():
    OUT.mkdir(parents=True, exist_ok=True)
    raw = source()
    compile(raw, "reviewed_auth_window_renewal", "exec")
    paths = [SCOPE, Path(__file__), ROOT / "deploy/roadshow/remote_auth_window.py", ROOT / "scripts/m2_r1_ops/common.py"]
    write_new("bindings.json", {"scopeSHA256": digest(SCOPE),
        "files": {str(path.relative_to(ROOT)): digest(path) for path in paths},
        "remoteSourceSHA256": hashlib.sha256(raw.encode()).hexdigest(),
        "maxSSHConnections": 1, "clientTimeoutSeconds": 600, "automaticRetry": False})
    print(json.dumps({"status": "TIME_ONLY_RENEWAL_PREPARED_NOT_AUTHORIZED", "scopeSHA256": digest(SCOPE)}))


def validate_grant(grant, bindings):
    now = datetime.now(UTC)
    start, end = [datetime.fromisoformat(grant[key]) for key in ("issuedAt", "expiresAt")]
    if not (grant["approved"] is True and grant["scopeSHA256"] == bindings["scopeSHA256"] == digest(SCOPE)
            and start <= now < end and 630 < (end - now).total_seconds()
            and 0 < (end - start).total_seconds() <= 14400 and grant["maxSSHConnections"] == 1
            and grant["automaticRetry"] is False):
        raise RuntimeError("NEW_SINGLE_CONNECTION_RENEWAL_APPROVAL_REQUIRED")
    return grant


def activate():
    bindings = json.loads((OUT / "bindings.json").read_text())
    grant = validate_grant(json.loads((OUT / "grant.json").read_text()), bindings)
    if not all(digest(ROOT / path) == value for path, value in bindings["files"].items()):
        raise RuntimeError("FROZEN_RENEWAL_INPUT_CHANGED")
    raw = source()
    if hashlib.sha256(raw.encode()).hexdigest() != bindings["remoteSourceSHA256"]:
        raise RuntimeError("FROZEN_RENEWAL_PROGRAM_CHANGED")
    if (OUT / "connection-start.json").exists():
        raise RuntimeError("CONSUMED_RENEWAL_MUST_NOT_RETRY")
    password = getpass.getpass("Approved root SSH password (native, not echoed): ")
    if not password:
        raise RuntimeError("EMPTY_PASSWORD_NO_CONNECTION")
    validate_grant(grant, bindings)
    write_new("connection-start.json", {"startedAt": datetime.now(UTC).isoformat(), "scopeSHA256": digest(SCOPE),
                                       "maxSSHConnections": 1, "timeoutSeconds": 600, "automaticRetry": False})
    transport = None
    timer = None
    result = {"status": "NOT_VERIFIED", "events": [], "automaticRetry": False}
    deadline = time.monotonic() + 600
    try:
        timer = threading.Timer(600, lambda: transport.close() if transport else None); timer.start()
        sock = socket.create_connection(("8.138.5.87", 22), timeout=10)
        transport = paramiko.Transport(sock)
        transport.get_security_options().key_types = ("ssh-ed25519",)
        transport.start_client(timeout=12)
        key = transport.get_remote_server_key()
        fingerprint = "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
        if key.get_name() != "ssh-ed25519" or fingerprint != HOST_KEY:
            raise RuntimeError("PINNED_KEY_MISMATCH_NO_AUTHENTICATION")
        transport.auth_timeout = 20
        transport.auth_password("root", password, fallback=False)
        password = None
        channel = transport.open_session(timeout=10)
        channel.set_combine_stderr(True)
        encoded = base64.b64encode(zlib.compress(raw.encode())).decode()
        channel.exec_command("/usr/bin/python3 -c \"import base64,zlib;exec(zlib.decompress(base64.b64decode('" + encoded + "')))\"")
        buffer = b""
        packet_sent = False
        while time.monotonic() < deadline:
            if channel.recv_ready():
                buffer += channel.recv(65536)
                if len(buffer) > 131072:
                    raise RuntimeError("RENEWAL_OUTPUT_BUDGET")
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if not line.startswith(b"ROADSHOW_WINDOW_EVENT "):
                        continue
                    event = json.loads(line[len(b"ROADSHOW_WINDOW_EVENT "):])
                    result["events"].append(event)
                    print(json.dumps(event), flush=True)
                    if event["event"] == "READY_FOR_RENEWAL_APPROVAL":
                        if packet_sent:
                            raise RuntimeError("DUPLICATE_APPROVAL_PROMPT")
                        packet = json.dumps({key: grant[key] for key in ("scopeSHA256", "issuedAt", "expiresAt")}).encode()
                        channel.sendall(str(len(packet)).encode() + b"\n" + packet)
                        packet_sent = True
            elif channel.exit_status_ready():
                break
            else:
                time.sleep(.05)
        else:
            raise RuntimeError("RENEWAL_TIMEOUT_NO_RETRY")
        code = channel.recv_exit_status()
        result["sshExitCode"] = code
        if code == 0 and result["events"] and result["events"][-1]["event"] == "AUTH_WINDOW_RENEWED":
            result["status"] = "AUTH_WINDOW_RENEWED"
        else:
            result["status"] = "RENEWAL_STOPPED"
    except Exception as error:
        result["error"] = str(error) if type(error) is RuntimeError else type(error).__name__
    finally:
        password = None
        if timer:
            timer.cancel()
        if transport:
            transport.close()
        result["connectionClosed"] = True
        write_new("result.json", result)
    print(json.dumps({"status": result["status"], "connectionClosed": True}))
    return 0 if result["status"] == "AUTH_WINDOW_RENEWED" else 2


if __name__ == "__main__":
    try:
        if sys.argv[1] == "prepare":
            prepare(); raise SystemExit(0)
        if sys.argv[1] != "activate":
            raise RuntimeError("UNKNOWN_RENEWAL_ACTION")
        raise SystemExit(activate())
    except Exception as error:
        print(json.dumps({"status": "RENEWAL_NOT_EXECUTED_OR_STOPPED", "error": str(error) if type(error) is RuntimeError else type(error).__name__}))
        raise SystemExit(2) from None
