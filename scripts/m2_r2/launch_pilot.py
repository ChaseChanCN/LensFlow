"""One fresh pinned SSH, streaming private config + the sealed API archive.

No grant is created here. No old connection authorization is consulted or reused.
Native SSH prompts once in the console; no password in argv/env/files/stdout.
"""

import base64
import hashlib
import json
import os
import subprocess
import threading
import zlib
from datetime import UTC, datetime
from pathlib import Path

from scripts.m2_r1_ops.private_credential import crypt
from scripts.m2_r2.private_config import directory, read
from scripts.staging_deploy_v3.native_preflight import native_arguments
from scripts.staging_v2.build_manifest import manifest

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/handoff/m2-r2-evidence/pilot-01"
PLAN = ROOT / "deploy/m2-r2/pilot-plan.json"
ARCHIVE = ROOT / "artifacts/m2-r2/20261102-124439-933d83ab28e1/lensflow-m2-r2-api.docker.tar"


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    grant_path = directory()/"pilot-grant.json"
    if not grant_path.is_file():
        raise RuntimeError("CURRENT_USER_APPROVAL_REQUIRED")
    grant = json.loads(grant_path.read_text())
    plan = json.loads(PLAN.read_text())
    now = datetime.now(UTC)
    start, end = datetime.fromisoformat(grant["issuedAt"]), datetime.fromisoformat(grant["expiresAt"])
    assert os.isatty(0) and start <= now < end and 0 < (end-start).total_seconds() <= 14400
    assert grant["planSHA256"] == digest(PLAN) and grant["maxSSHConnections"] == 1
    assert grant["providerPilotApproved"] is True and grant["wechatFeeConfirmed"] is True
    assert all(digest(ROOT/path) == sha for path, sha in plan["bindings"].items())
    assert all(digest(directory()/name) == sha for name, sha in plan["privateFiles"].items())
    assert manifest(ROOT)["sourceSHA256"] == plan["sourceSHA256"]
    assert digest(ARCHIVE) == plan["imageArchiveSHA256"]
    credentials = read()
    participant = json.loads(crypt((directory()/"participant.dpapi").read_bytes(), decrypt=True))
    proofs = [directory()/f"wechat-subject-{i}.dpapi" for i in (1, 2)]
    proofs = [path for path in proofs if path.is_file()]
    assert proofs
    subject = json.loads(crypt(proofs[-1].read_bytes(), decrypt=True))
    assert subject["appId"] == credentials["wechat_app_id"] == "wx17b8a71f38932e97"
    assert start <= datetime.fromisoformat(subject["verifiedAt"]) <= now
    packet = json.dumps({"issuedAt": grant["issuedAt"], "expiresAt": grant["expiresAt"],
        "providerPilotApproved": True, "sourceSHA256": plan["sourceSHA256"],
        "pilotId": plan["pilotId"], "phone": participant["phone"],
        "subjectDigest": subject["subjectDigest"],
        "credentials": {key: credentials[key] for key in (
            "sms_access_key_id", "sms_access_key_secret", "wechat_app_secret")}},
        ensure_ascii=True).encode()
    assert len(packet) <= 32768
    source = "\n".join((ROOT/path).read_text(encoding="utf-8") for path in (
        "scripts/m2_r1_ops/common.py", "scripts/m2_r2/overlay.py", "deploy/m2-r2/remote_pilot.py"))
    compile(source, "reviewed-m2-r2-pilot", "exec")
    encoded = base64.b64encode(zlib.compress(source.encode())).decode()
    args = native_arguments(ROOT/"docs/handoff/m2-r1-evidence/remote-preflight-01/approved.known_hosts", "0"*32)
    args.remove("-v")
    args[-1] = "/usr/bin/python3 -c \"import base64,zlib;exec(zlib.decompress(base64.b64decode('"+encoded+"')))\""
    assert len(subprocess.list2cmdline(args)) < 32767
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT/"connection-start.json").open("x") as stream:
        json.dump({"issuedAt": now.isoformat(), "planSHA256": digest(PLAN),
                   "connection": 1, "timeoutSeconds": 1800, "automaticRetry": False}, stream)
    print("One approved M2-R2 connection. Native SSH password is not echoed.", flush=True)
    process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=None)
    timer = threading.Timer(1800, process.kill)
    timer.start()
    events, send_errors = [], []
    sender = None

    def send():
        try:
            process.stdin.write(str(len(packet)).encode()+b"\n"+packet)
            process.stdin.write(str(ARCHIVE.stat().st_size).encode()+b"\n")
            with ARCHIVE.open("rb") as stream:
                while block := stream.read(1048576):
                    process.stdin.write(block)
            process.stdin.close()
        except (OSError, ValueError) as error:
            send_errors.append(type(error).__name__)

    try:
        for line in process.stdout:
            assert len(line) <= 65536
            if not line.startswith(b"M2_R2_EVENT "):
                continue
            event = json.loads(line[12:])
            events.append(event)
            print(json.dumps(event), flush=True)
            if event["event"] == "READY_FOR_APPROVED_INPUT":
                assert sender is None
                sender = threading.Thread(target=send, daemon=True)
                sender.start()
        process.wait(timeout=5)
    finally:
        timer.cancel()
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        if sender:
            sender.join(timeout=5)
        result = {"sshExitCode": process.returncode, "connectionClosed": True,
                  "events": events, "sendErrors": send_errors, "automaticRetry": False}
        with (OUT/"result.json").open("x") as stream:
            json.dump(result, stream, indent=2)
    return 0 if events and events[-1]["event"] == "BOUNDED_PILOT_ACTIVE" else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # noqa: BLE001 -- no private payload or credential traceback
        print(json.dumps({"status": "PILOT_NOT_EXECUTED_OR_STOPPED",
                          "reason": str(error) if type(error) is RuntimeError else type(error).__name__}))
        raise SystemExit(2) from None
