"""One pinned SSH per approved stage, no retries or secret argv/env/logging.

Password is read from native no-echo console. Private participants use current-
user DPAPI. No remote connection is opened by prepare/freeze/status.
"""

import ast
import base64
import getpass
import hashlib
import json
import os
import re
import socket
import sys
import threading
import time
import zlib
from datetime import UTC, datetime
from pathlib import Path

import paramiko

from scripts.m2_r1_ops.private_credential import crypt
from scripts.staging_v2.build_manifest import manifest

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/handoff/roadshow-evidence/deployment-01"
SCOPE = ROOT / "deploy/roadshow/APPROVAL_REQUEST.md"
APPROVED_SCOPE = "f87d3b9a98aae537333ec235adb68b6860dc473c2de2a4d39d8a3880600820cc"
HOST_KEY = "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"
PRIVATE = Path(os.environ["LOCALAPPDATA"]) / "LensFlow/Roadshow"
SOURCE = "589647a432244b48bb89761b57e09271dd2756ad44ef6b7d38b92f2566ea8420"
FILES = [
    ("api.docker.tar", ROOT / "artifacts/roadshow/20261103-030119-589647a43224/lensflow-roadshow-api.docker.tar"),
    ("compose.template.json", ROOT / "deploy/roadshow/compose.override.template.json"),
    ("release-manifest.json", ROOT / "deploy/roadshow/RELEASE_MANIFEST.json"),
    ("image-release.json", ROOT / "artifacts/roadshow/20261103-030119-589647a43224/release.json"),
]


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_new(name, data):
    with (OUT / name).open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)


def grant():
    value = json.loads((OUT / "grant.json").read_text())
    now = datetime.now(UTC)
    start, end = [datetime.fromisoformat(value[key]) for key in ("issuedAt", "expiresAt")]
    if not (value["approved"] is True and value["scopeSHA256"] == APPROVED_SCOPE == digest(SCOPE)
            and start <= now < end and 0 < (end - start).total_seconds() <= 14400
            and value["maxSSHConnections"] == 2 and value["automaticRetry"] is False):
        raise RuntimeError("EXACT_NEW_CURRENT_APPROVAL_REQUIRED")
    return value


def prepare():
    grant()
    target = PRIVATE / "business-participant.dpapi"
    if target.exists():
        raise RuntimeError("PRIVATE_PARTICIPANT_EXISTS_NO_OVERWRITE")
    phone = getpass.getpass("Approved B phone (native input, not echoed): ")
    phone = phone if phone.startswith("+86") else "+86" + phone
    if not re.fullmatch(r"\+861[3-9]\d{9}", phone) or not (phone.startswith("+86134") and phone.endswith("2836")):
        raise RuntimeError("APPROVED_B_PARTICIPANT_REQUIRED")
    PRIVATE.mkdir(parents=True, exist_ok=True)
    # Inherit only the current user's private LocalAppData. Store no plaintext.
    with target.open("xb") as stream:
        stream.write(crypt(json.dumps({"phone": phone, "role": "business"}).encode()))
    if json.loads(crypt(target.read_bytes(), decrypt=True))["phone"] != phone:
        raise RuntimeError("DPAPI_READBACK_FAILED")
    print(json.dumps({"status": "PRIVATE_B_PARTICIPANT_SAVED", "secretsPrinted": False}))


def remote_source(stage):
    common = (ROOT / "scripts/m2_r1_ops/common.py").read_text(encoding="utf-8")
    old = (ROOT / "scripts/m2_r1_ops/execute.py").read_text(encoding="utf-8")
    tree = ast.parse(old)
    canonical = next(ast.get_source_segment(old, node) for node in tree.body
                     if isinstance(node, ast.FunctionDef) and node.name == "canonical_constraint")
    files = [(name, path.stat().st_size, digest(path)) for name, path in FILES]
    injected = "\nSTAGE=" + repr(stage) + "\nUPLOAD_FILES=" + repr(files) + "\n"
    source = common + "\n" + canonical + injected + (ROOT / "deploy/roadshow/remote_upgrade.py").read_text(encoding="utf-8")
    compile(source, "approved-roadshow-" + stage, "exec")
    return source


def freeze():
    value = grant()
    if manifest(ROOT)["sourceSHA256"] != SOURCE:
        raise RuntimeError("FROZEN_API_SOURCE_CHANGED")
    image = json.loads(FILES[-1][1].read_text())
    if digest(FILES[0][1]) != image["imageArchiveSHA256"] or image["status"] != "LOCAL_ROADSHOW_API_VERIFIED":
        raise RuntimeError("ARCHIVE_NOT_VERIFIED")
    bindings = [SCOPE, ROOT / "deploy/roadshow/remote_upgrade.py", Path(__file__),
                ROOT / "scripts/m2_r1_ops/common.py", ROOT / "scripts/m2_r1_ops/execute.py"]
    bindings += [path for _, path in FILES]
    record = {"scopeSHA256": APPROVED_SCOPE,
              "bindings": {str(p.relative_to(ROOT)): digest(p) for p in bindings},
              "remoteSourceSHA256": {stage: hashlib.sha256(remote_source(stage).encode()).hexdigest()
                                      for stage in ("upload", "execute")},
              "grantSHA256": digest(OUT / "grant.json"), "automaticRetry": False}
    private_paths = [PRIVATE / "business-participant.dpapi"]
    private_paths += [Path(os.environ["LOCALAPPDATA"]) / "LensFlow/M2-R2" / name
                      for name in ("participant.dpapi", "wechat-subject-1.dpapi")]
    private_paths += [Path(os.environ["LOCALAPPDATA"]) / "LensFlow/M2-R1/L3-02/admin-credential.dpapi"]
    record["privateFileHashes"] = {str(path): digest(path) for path in private_paths}
    write_new("driver-bindings.json", record)
    print(json.dumps({"status": "APPROVED_DRIVER_FROZEN", "expiresAt": value["expiresAt"]}))


def packet_for(value, stage):
    packet = {key: value[key] for key in ("scopeSHA256", "issuedAt", "expiresAt", "pilotId")}
    if stage == "execute":
        original = Path(os.environ["LOCALAPPDATA"]) / "LensFlow/M2-R2"
        client = json.loads(crypt((original / "participant.dpapi").read_bytes(), decrypt=True))
        business = json.loads(crypt((PRIVATE / "business-participant.dpapi").read_bytes(), decrypt=True))
        subject = json.loads(crypt((original / "wechat-subject-1.dpapi").read_bytes(), decrypt=True))
        admin = json.loads(crypt((Path(os.environ["LOCALAPPDATA"]) / "LensFlow/M2-R1/L3-02/admin-credential.dpapi").read_bytes(), decrypt=True))
        if not (client["role"] == "client" and business["role"] == "business"
                and client["phone"] != business["phone"] and subject["appId"] == "wx17b8a71f38932e97"
                and re.fullmatch(r"[a-f0-9]{64}", subject["subjectDigest"])
                and admin["confirmEmail"] == "staging-admin@lensflow.icu"):
            raise RuntimeError("APPROVED_PRIVATE_IDENTITIES_INVALID")
        packet.update(clientPhone=client["phone"], businessPhone=business["phone"],
                      subjectDigest=subject["subjectDigest"], adminPassword=admin["password"])
    return json.dumps(packet, ensure_ascii=True).encode()


def execute(stage):
    if stage not in ("upload", "execute"):
        raise RuntimeError("STAGE_NOT_APPROVED")
    value = grant()
    record = json.loads((OUT / "driver-bindings.json").read_text())
    if not all(digest(ROOT / path) == sha for path, sha in record["bindings"].items()):
        raise RuntimeError("FROZEN_DRIVER_OR_INPUT_CHANGED")
    if not all(digest(path) == sha for path, sha in record["privateFileHashes"].items()):
        raise RuntimeError("APPROVED_PRIVATE_IDENTITY_FILE_CHANGED")
    if digest(OUT / "grant.json") != record["grantSHA256"] or manifest(ROOT)["sourceSHA256"] != SOURCE:
        raise RuntimeError("GRANT_OR_API_SOURCE_CHANGED")
    if (OUT / (stage + "-connection-start.json")).exists():
        raise RuntimeError("CONSUMED_STAGE_MUST_NOT_RETRY")
    if stage == "execute":
        upload = json.loads((OUT / "upload-result.json").read_text())
        if upload["status"] != "UPLOAD_VERIFIED" or not upload["connectionClosed"]:
            raise RuntimeError("SUCCESSFUL_CLOSED_UPLOAD_REQUIRED")
    source = remote_source(stage)
    if hashlib.sha256(source.encode()).hexdigest() != record["remoteSourceSHA256"][stage]:
        raise RuntimeError("REMOTE_DRIVER_SOURCE_CHANGED")
    private_packet = packet_for(value, stage)  # DPAPI failure cannot spend SSH budget.
    timeout = 900 if stage == "upload" else 1800
    end = datetime.fromisoformat(value["expiresAt"])
    if (end - datetime.now(UTC)).total_seconds() < timeout + 30:
        raise RuntimeError("INSUFFICIENT_CURRENT_APPROVAL_WINDOW")
    password = getpass.getpass("Approved root SSH password (native input, not echoed): ")
    if not password:
        raise RuntimeError("EMPTY_PASSWORD_NO_CONNECTION")
    grant()
    if digest(OUT / "grant.json") != record["grantSHA256"] or (end - datetime.now(UTC)).total_seconds() < timeout + 30:
        raise RuntimeError("APPROVAL_CHANGED_OR_EXPIRED_BEFORE_CONNECTION")
    write_new(stage + "-connection-start.json", {"startedAt": datetime.now(UTC).isoformat(),
        "connectionNumber": 1 if stage == "upload" else 2, "timeoutSeconds": timeout,
        "scopeSHA256": APPROVED_SCOPE, "automaticRetry": False})
    transport = None
    channel = None
    timer = None
    events, send_errors = [], []
    result = {"status": "NOT_VERIFIED", "stage": stage, "automaticRetry": False}
    sender = None
    deadline = time.monotonic() + timeout

    def send_frame(raw):
        channel.sendall(str(len(raw)).encode() + b"\n" + raw)

    def send_files():
        try:
            for name, path in FILES:
                send_frame(json.dumps({"name": name, "size": path.stat().st_size, "sha256": digest(path)}).encode())
                with path.open("rb") as stream:
                    while block := stream.read(65536):
                        channel.sendall(block)
        except Exception as error:
            send_errors.append(type(error).__name__)

    try:
        timer = threading.Timer(timeout, lambda: transport.close() if transport else None)
        timer.start()
        sock = socket.create_connection(("8.138.5.87", 22), timeout=10)
        transport = paramiko.Transport(sock)
        transport.get_security_options().key_types = ("ssh-ed25519",)
        transport.start_client(timeout=12)
        key = transport.get_remote_server_key()
        fingerprint = "SHA256:" + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
        if key.get_name() != "ssh-ed25519" or fingerprint != HOST_KEY:
            raise RuntimeError("PINNED_HOST_KEY_MISMATCH_NO_AUTHENTICATION")
        transport.auth_timeout = 20
        transport.auth_password("root", password, fallback=False)
        password = None
        if not transport.is_authenticated():
            raise RuntimeError("AUTHENTICATION_FAILED_NO_RETRY")
        transport.set_keepalive(15)
        channel = transport.open_session(timeout=10)
        encoded = base64.b64encode(zlib.compress(source.encode())).decode()
        command = "/usr/bin/python3 -c \"import base64,zlib;exec(zlib.decompress(base64.b64decode('" + encoded + "')))\""
        if len(command) > 32700:
            raise RuntimeError("REMOTE_COMMAND_LENGTH_BUDGET")
        channel.set_combine_stderr(True)
        channel.exec_command(command)
        buffer = b""
        while time.monotonic() < deadline:
            if channel.recv_ready():
                buffer += channel.recv(65536)
                if len(buffer) > 131072:
                    raise RuntimeError("REMOTE_OUTPUT_BUDGET")
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if not line.startswith(b"ROADSHOW_EVENT "):
                        continue
                    event = json.loads(line[len(b"ROADSHOW_EVENT "):])
                    events.append(event)
                    print(json.dumps(event), flush=True)
                    if event["event"] == "READY_FOR_APPROVED_PACKET":
                        send_frame(private_packet)
                    if event["event"] == "READY_FOR_UPLOAD":
                        if stage != "upload" or sender is not None:
                            raise RuntimeError("UNEXPECTED_UPLOAD_PROMPT")
                        sender = threading.Thread(target=send_files, daemon=True); sender.start()
            elif channel.exit_status_ready():
                break
            else:
                time.sleep(.05)
        else:
            raise RuntimeError("APPROVED_STAGE_TIMEOUT_NO_RECONNECT")
        exit_code = channel.recv_exit_status()
        success = "UPLOAD_VERIFIED" if stage == "upload" else "ROADSHOW_API_DEPLOYED"
        result.update(status=success if exit_code == 0 and events and events[-1]["event"] == success else "STAGE_STOPPED",
                      sshExitCode=exit_code)
    except Exception as error:
        result["error"] = str(error) if type(error) is RuntimeError else type(error).__name__
    finally:
        password = None
        if timer:
            timer.cancel()
        if transport:
            transport.close()
        if sender:
            sender.join(timeout=5)
        result.update(events=events, sendErrors=send_errors, connectionClosed=True)
        write_new(stage + "-result.json", result)
    print(json.dumps({"status": result["status"], "connectionClosed": True, "automaticRetry": False}))
    return 0 if result["status"] in ("UPLOAD_VERIFIED", "ROADSHOW_API_DEPLOYED") else 2


def main():
    command = sys.argv[1]
    if command == "prepare":
        prepare(); return 0
    if command == "freeze":
        freeze(); return 0
    return execute(command)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(json.dumps({"status": "LOCAL_REFUSAL_OR_STOP", "error": str(error) if type(error) is RuntimeError else type(error).__name__}))
        raise SystemExit(2) from None
