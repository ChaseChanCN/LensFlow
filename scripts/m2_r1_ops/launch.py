"""Native pinned SSH, explicit L3 ledger, no retry and no credential storage."""

import base64
import hashlib
import json
import os
import subprocess
import sys
import threading
import zlib
from datetime import UTC, datetime
from pathlib import Path

from scripts.staging_deploy_v3.native_preflight import native_arguments

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/handoff/m2-r1-evidence/L3-04"
PLAN = ROOT / "deploy/m2-r1/change-plan-04.json"


def file_sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def new_json(name, value):
    with (OUT / name).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)


def main():
    stage = sys.argv[1]
    assert stage == "execute"
    grant = json.loads((OUT / "grant.json").read_text())
    expected = grant["planSHA256"]
    plan = json.loads(PLAN.read_text())
    now = datetime.now(UTC)
    assert os.isatty(0)
    assert (
        datetime.fromisoformat(grant["issuedAt"])
        <= now
        < datetime.fromisoformat(grant["expiresAt"])
    )
    assert grant["remoteWritesAuthorized"] is True and grant["maxSSHConnections"] == 1
    assert (
        datetime.fromisoformat(grant["expiresAt"])
        - datetime.fromisoformat(grant["issuedAt"])
    ).total_seconds() <= 14400
    assert file_sha(PLAN) == expected
    assert all(file_sha(ROOT / p) == value for p, value in plan["bindings"].items())
    assert all(file_sha(p) == value for p, value in plan["executables"].items())
    uploaded = json.loads((OUT.parent / "L3-02/upload-result.json").read_text())
    assert uploaded["sshExitCode"] == 0
    assert uploaded["events"][-1]["event"] == "UPLOAD_VERIFIED"
    previous = json.loads((OUT.parent / "L3-03/execute-result.json").read_text())
    assert previous["events"][-1]["phase"] == "API_MAINTENANCE"
    assert previous["events"][-1]["apiStopped"] is True
    assert previous["events"][-1]["oldApiRestartRequested"] is True
    assert previous["events"][-1]["migrationAttempted"] is False
    assert previous["events"][-1]["adminCreated"] is False
    assert previous["events"][-1]["apiReplaced"] is False
    assert any(
        e.get("event") == "REMOTE_IMAGES_IMPORTED"
        and e.get("sourceSHA256") == plan["sourceSHA256"]
        for e in previous["events"]
    )
    assert (
        file_sha(plan["privateCredential"]["path"])
        == plan["privateCredential"]["sha256"]
    )
    from scripts.m2_r1_ops.private_credential import payload

    secret_payload = (
        payload()
    )  # Preflight DPAPI locally before consuming the sole SSH budget.
    source_files = [
        Path(__file__).with_name("common.py"),
        Path(__file__).with_name(stage + ".py"),
    ]
    source = "\n".join(p.read_text(encoding="utf-8") for p in source_files)
    compile(source, "approved-" + stage, "exec")
    encoded = base64.b64encode(zlib.compress(source.encode())).decode()
    args = native_arguments(
        ROOT / "docs/handoff/m2-r1-evidence/remote-preflight-01/approved.known_hosts",
        "0" * 32,
    )
    args.remove(
        "-v"
    )  # Do not print an encoded remote command or authentication debug log.
    args[-1] = (
        "/usr/bin/python3 -c \"import base64,zlib;exec(zlib.decompress(base64.b64decode('"
        + encoded
        + "')))\""
    )
    assert len(subprocess.list2cmdline(args)) < 32767
    timeout = 1800
    new_json(
        stage + "-connection-start.json",
        {
            "startedAt": now.isoformat(),
            "planSHA256": expected,
            "connectionNumber": 1,
            "timeoutSeconds": timeout,
            "sourceSHA256": hashlib.sha256(source.encode()).hexdigest(),
            "automaticRetry": False,
        },
    )
    print(
        "Approved "
        + stage
        + ": one SSH authentication only; native password input is not echoed.",
        flush=True,
    )
    process = subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=None
    )
    timer = threading.Timer(timeout, process.kill)
    timer.start()
    send_errors = []

    def send():
        try:
            process.stdin.write(secret_payload)
            process.stdin.close()
        except Exception as error:  # noqa: BLE001 -- only the exception type enters evidence
            send_errors.append(type(error).__name__)
        finally:
            if not process.stdin.closed:
                process.stdin.close()

    sender = threading.Thread(target=send, daemon=True)
    sender.start()
    events = []
    try:
        for line in process.stdout:
            assert len(line) < 1048576
            if line.startswith(b"M2_R1_EVENT "):
                value = json.loads(line[12:])
                events.append(value)
                print(json.dumps(value), flush=True)
        process.wait(timeout=5)
    finally:
        timer.cancel()
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        sender.join(timeout=5)
        new_json(
            stage + "-result.json",
            {
                "sshExitCode": process.returncode,
                "connectionClosed": True,
                "events": events,
                "sendErrors": send_errors,
                "automaticRetry": False,
            },
        )
    print("Connection closed; this stage must not be retried.", flush=True)
    return 0 if process.returncode == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
