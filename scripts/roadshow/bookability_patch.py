"""Prepare an API-only patch; execute requires a NEW exact, unconsumed grant."""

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
SCOPE = ROOT / "deploy/roadshow/BOOKABILITY_PATCH_APPROVAL.md"
OUT = ROOT / "docs/handoff/roadshow-evidence/bookability-patch-01"
RELEASE = ROOT / "artifacts/roadshow/20261103-113150-32e5191f538f/release.json"
ARCHIVE = RELEASE.parent / "lensflow-roadshow-api.docker.tar"
HOST_KEY = "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def source():
    patch = json.loads(RELEASE.read_text(encoding="utf-8"))
    assert patch["status"] == "LOCAL_ROADSHOW_API_VERIFIED"
    common = (ROOT / "scripts/m2_r1_ops/common.py").read_text(encoding="utf-8")
    remote = (ROOT / "deploy/roadshow/remote_bookability.py").read_text(encoding="utf-8")
    return common + "\nPATCH=" + repr(patch) + "\nPATCH_SCOPE_SHA=" + repr(digest(SCOPE)) + "\n" + remote


def write_new(name, value):
    with (OUT / name).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)


def validate_grant(value, bindings):
    start, end = [datetime.fromisoformat(value[k]) for k in ("issuedAt", "expiresAt")]
    now = datetime.now(UTC)
    if not (value["approved"] is True and value["scopeSHA256"] == bindings["scopeSHA256"] == digest(SCOPE)
            and start.utcoffset().total_seconds() == end.utcoffset().total_seconds() == 0
            and start <= now < end and 930 < (end - now).total_seconds()
            and 0 < (end - start).total_seconds() <= 14400
            and value["maxSSHConnections"] == 1 and value["automaticRetry"] is False):
        raise RuntimeError("NEW_EXACT_SINGLE_CONNECTION_PATCH_APPROVAL_REQUIRED")


def prepare():
    OUT.mkdir(parents=True, exist_ok=True)
    patch = json.loads(RELEASE.read_text(encoding="utf-8"))
    assert ARCHIVE.stat().st_size == patch["imageArchiveBytes"]
    assert digest(ARCHIVE) == patch["imageArchiveSHA256"]
    raw = source()
    compile(raw, "reviewed_bookability_patch", "exec")
    files = [SCOPE, Path(__file__), ROOT / "deploy/roadshow/remote_bookability.py",
             ROOT / "scripts/m2_r1_ops/common.py", RELEASE, ARCHIVE]
    value = {"status": "PREPARED_NOT_AUTHORIZED", "scopeSHA256": digest(SCOPE),
             "files": {str(p.relative_to(ROOT)): digest(p) for p in files},
             "remoteSourceSHA256": hashlib.sha256(raw.encode()).hexdigest(),
             "maxSSHConnections": 1, "timeoutSeconds": 900, "automaticRetry": False}
    write_new("bindings.json", value)
    print(json.dumps({k: value[k] for k in ("status", "scopeSHA256", "maxSSHConnections")}))


def execute():
    bindings = json.loads((OUT / "bindings.json").read_text(encoding="utf-8"))
    grant = json.loads((OUT / "grant.json").read_text(encoding="utf-8"))
    validate_grant(grant, bindings)
    if not all(digest(ROOT / p) == value for p, value in bindings["files"].items()):
        raise RuntimeError("FROZEN_PATCH_INPUT_CHANGED")
    raw = source()
    if hashlib.sha256(raw.encode()).hexdigest() != bindings["remoteSourceSHA256"]:
        raise RuntimeError("FROZEN_PATCH_PROGRAM_CHANGED")
    if (OUT / "connection-start.json").exists():
        raise RuntimeError("CONSUMED_PATCH_CONNECTION_NO_RETRY")
    password = getpass.getpass("Approved API-only patch: root SSH password (not echoed): ")
    if not password:
        raise RuntimeError("EMPTY_PASSWORD_NO_CONNECTION")
    validate_grant(grant, bindings)
    write_new("connection-start.json", {"startedAt": datetime.now(UTC).isoformat(),
        "scopeSHA256": bindings["scopeSHA256"], "automaticRetry": False, "timeoutSeconds": 900})
    transport = None
    result = {"status": "NOT_VERIFIED", "events": [], "automaticRetry": False}
    deadline = time.monotonic() + 900
    timer = threading.Timer(900, lambda: transport.close() if transport else None)
    try:
        timer.start()
        sock = socket.create_connection(("8.138.5.87", 22), timeout=10)
        transport = paramiko.Transport(sock)
        transport.get_security_options().key_types = ("ssh-ed25519",)
        transport.start_client(timeout=12)
        key = transport.get_remote_server_key()
        key_sha = "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
        if key.get_name() != "ssh-ed25519" or key_sha != HOST_KEY:
            raise RuntimeError("PINNED_HOST_KEY_MISMATCH_NO_AUTHENTICATION")
        transport.auth_timeout = 20
        transport.auth_password("root", password, fallback=False)
        password = None
        channel = transport.open_session(timeout=10)
        channel.set_combine_stderr(True)
        channel.settimeout(60)
        encoded = base64.b64encode(zlib.compress(raw.encode())).decode()
        channel.exec_command("/usr/bin/python3 -c \"import base64,zlib;exec(zlib.decompress(base64.b64decode('" + encoded + "')))\"")
        buffer = b""
        packet_sent = archive_sent = False
        while time.monotonic() < deadline:
            if channel.recv_ready():
                buffer += channel.recv(65536)
                if len(buffer) > 131072:
                    raise RuntimeError("PATCH_OUTPUT_BUDGET")
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if not line.startswith(b"ROADSHOW_PATCH_EVENT "):
                        continue
                    event = json.loads(line[len(b"ROADSHOW_PATCH_EVENT "):])
                    result["events"].append(event)
                    print(json.dumps(event), flush=True)
                    if event["event"] == "READY_FOR_PATCH_APPROVAL":
                        if packet_sent:
                            raise RuntimeError("DUPLICATE_APPROVAL_PROMPT")
                        packet = json.dumps({k: grant[k] for k in ("scopeSHA256", "issuedAt", "expiresAt")}).encode()
                        channel.sendall(str(len(packet)).encode() + b"\n" + packet)
                        packet_sent = True
                    if event["event"] == "READY_FOR_PATCH_ARCHIVE":
                        if archive_sent or not packet_sent or event["bytes"] != ARCHIVE.stat().st_size:
                            raise RuntimeError("UNEXPECTED_ARCHIVE_PROMPT")
                        with ARCHIVE.open("rb") as stream:
                            for block in iter(lambda: stream.read(65536), b""):
                                if time.monotonic() >= deadline:
                                    raise RuntimeError("UPLOAD_TOTAL_DEADLINE")
                                channel.sendall(block)
                        archive_sent = True
            elif channel.exit_status_ready():
                break
            else:
                time.sleep(.1)
        else:
            raise RuntimeError("PATCH_TOTAL_DEADLINE")
        status = channel.recv_exit_status()
        success = any(e["event"] == "BOOKABILITY_API_PATCH_DEPLOYED" for e in result["events"])
        result["status"] = "BOOKABILITY_API_PATCH_DEPLOYED" if status == 0 and success else "REMOTE_PATCH_STOPPED"
    except Exception as error:
        result["error"] = str(error) if type(error) is RuntimeError else type(error).__name__
    finally:
        password = None
        timer.cancel()
        if transport:
            transport.close()
        result["connectionClosed"] = True
        write_new("result.json", result)
    print(json.dumps({"status": result["status"], "connectionClosed": True}))
    return 0 if result["status"] == "BOOKABILITY_API_PATCH_DEPLOYED" else 2


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        prepare()
    elif sys.argv[1:] == ["execute"]:
        raise SystemExit(execute())
    else:
        raise SystemExit("Use prepare or execute; no default connection")
