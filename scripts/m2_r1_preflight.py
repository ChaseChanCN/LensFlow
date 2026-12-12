"""A fresh one-shot read-only release check; no deployment operation or old grant reuse."""

import base64
import hashlib
import json
import os
import secrets
import subprocess
import sys
import threading
from datetime import UTC, datetime
from pathlib import Path

from scripts.staging_deploy_v3.native_preflight import fingerprint, native_arguments

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/handoff/m2-r1-evidence/remote-preflight-01"
PROGRAM = ROOT / "deploy/m2-r1/remote_precheck.py"
SCOPE = ROOT / "deploy/m2-r1/READONLY_SCOPE.md"
SSH = Path(r"C:\Windows\System32\OpenSSH\ssh.exe")
FP = "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(name, data):
    with (OUT / name).open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)


def bindings():
    return {
        str(p.relative_to(ROOT)): sha(p)
        for p in [
            PROGRAM,
            SCOPE,
            Path(__file__),
            ROOT / "scripts/staging_deploy_v3/native_preflight.py",
            ROOT / "scripts/staging_deploy_v3/preflight_program.py",
            ROOT / "scripts/staging_v2/common.py",
            ROOT / "scripts/run-approved-m2-r1-precheck.cmd",
        ]
    }


def prepare():
    OUT.mkdir(parents=True, exist_ok=True)
    known = Path(os.environ["USERPROFILE"]) / ".ssh/known_hosts"
    read = subprocess.run(
        [
            r"C:\Windows\System32\OpenSSH\ssh-keygen.exe",
            "-F",
            "8.138.5.87",
            "-f",
            str(known),
        ],
        capture_output=True,
        timeout=10,
        check=False,
    )
    keys = {
        parts[2]
        for line in read.stdout.decode().splitlines()
        if len(parts := line.split()) >= 3
        and parts[1] == "ssh-ed25519"
        and fingerprint(parts[2]) == FP
    }
    if len(keys) != 1:
        raise RuntimeError("EXISTING_PINNED_PUBLIC_HOST_KEY_REQUIRED")
    pin = OUT / "approved.known_hosts"
    with pin.open("x", encoding="ascii") as stream:
        stream.write("8.138.5.87 ssh-ed25519 " + next(iter(keys)) + "\n")
    plan = {
        "mode": "READONLY_ONLY",
        "target": "root@8.138.5.87:22",
        "fingerprint": FP,
        "maxConnections": 1,
        "maxPasswordPrompts": 1,
        "clientSeconds": 120,
        "remoteSeconds": 60,
        "maximumWindowHours": 4,
        "remoteWritesAuthorized": False,
        "bindings": bindings(),
        "pinSHA256": sha(pin),
        "sshSHA256": sha(SSH),
        "oldGrantReused": False,
        "pythonExecutable": str(Path(sys.executable).resolve()),
        "pythonSHA256": sha(Path(sys.executable)),
    }
    write("plan.json", plan)
    print(
        json.dumps(
            {"status": "PREPARED_NOT_AUTHORIZED", "planSHA256": sha(OUT / "plan.json")}
        )
    )


def execute():
    plan = json.loads((OUT / "plan.json").read_text(encoding="utf-8"))
    grant = json.loads((OUT / "grant.json").read_text(encoding="utf-8"))
    now = datetime.now(UTC)
    start = datetime.fromisoformat(grant["issuedAt"])
    end = datetime.fromisoformat(grant["expiresAt"])
    if (
        not os.isatty(0)
        or not start.tzinfo
        or not end.tzinfo
        or not start <= now < end
        or (end - start).total_seconds() > 14400
        or grant.get("planSHA256") != sha(OUT / "plan.json")
        or not grant.get("humanReference")
        or grant.get("remoteWritesAuthorized") is not False
        or plan["bindings"] != bindings()
        or plan["pinSHA256"] != sha(OUT / "approved.known_hosts")
        or plan["sshSHA256"] != sha(SSH)
    ):
        raise RuntimeError(
            "CURRENT_EXACT_READONLY_GRANT_AND_INTERACTIVE_CONSOLE_REQUIRED"
        )
    if plan["pythonSHA256"] != sha(Path(sys.executable)):
        raise RuntimeError("FROZEN_PYTHON_REQUIRED")
    nonce = secrets.token_hex(16)
    args = native_arguments(OUT / "approved.known_hosts", nonce)
    args[-2:-2] = [
        "-o",
        "IdentityFile=none",
        "-o",
        "CertificateFile=none",
        "-o",
        "IdentityAgent=none",
    ]
    encoded = base64.b64encode(
        PROGRAM.read_text(encoding="utf-8").replace("__NONCE__", nonce).encode()
    ).decode()
    args[-1] = (
        "/usr/bin/python3 -c \"import base64;exec(base64.b64decode('"
        + encoded
        + "'))\""
    )
    if len(subprocess.list2cmdline(args)) >= 32767:
        raise RuntimeError("COMMAND_BUDGET_EXCEEDED")
    write(
        "connection-start.json",
        {
            "at": now.isoformat(),
            "reference": grant["humanReference"],
            "connectionsUsed": 1,
        },
    )
    print(
        "Enter the SSH password once in this native console. It is not echoed. Do not send it in chat.",
        flush=True,
    )
    process = subprocess.Popen(
        args, stdout=subprocess.PIPE, stderr=None, stdin=None, shell=False
    )
    timer = threading.Timer(120, process.kill)
    timer.start()
    result = {"status": "NOT_VERIFIED", "remoteWritesAuthorized": False}
    try:
        data = process.stdout.read(65537)
        if len(data) > 65536:
            process.kill()
            raise RuntimeError("READONLY_OUTPUT_BUDGET")
        process.wait(timeout=5)
        frames = [
            s.split("M2_R1_PREFLIGHT ", 1)[1]
            for s in data.decode(errors="replace").splitlines()
            if s.startswith("M2_R1_PREFLIGHT ")
        ]
        if process.returncode != 0 or len(frames) != 1:
            raise RuntimeError("NO_SINGLE_AUTHENTICATED_RESULT_FRAME")
        observation = json.loads(frames[0])
        if (
            observation.get("nonce") != nonce
            or observation.get("remoteStateWrites") != 0
            or observation.get("deploymentAuthorized") is not False
        ):
            raise RuntimeError("READONLY_FRAME_BOUNDARY_MISMATCH")
        result.update(status=observation["status"], observation=observation)
    except Exception as error:  # noqa: BLE001 -- no raw stdout/stderr/credentials enter evidence
        result["errorCode"] = (
            str(error) if type(error) is RuntimeError else type(error).__name__
        )
    finally:
        timer.cancel()
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        result["connectionClosed"] = True
        write("result.json", result)
    print(json.dumps({"status": result["status"], "connectionClosed": True}))


if __name__ == "__main__":
    prepare() if sys.argv[1:] == ["prepare"] else execute() if sys.argv[1:] == [
        "execute"
    ] else sys.exit(2)
