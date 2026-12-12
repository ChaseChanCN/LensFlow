"""Pinned Windows OpenSSH preflight; prepare is local-only, execute needs a grant.

The SSH child owns the interactive console. This process never asks for, reads,
stores, or forwards a password. Its only persisted output is projected JSON.
"""

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from scripts.staging_v2.common import Refused, canonical, file_sha, load, write_new

from .preflight_program import PROGRAM

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/staging-deploy-v3/evidence"
SCOPE_DOCUMENT = ROOT / "docs/staging-deploy-v3/00-preflight-scope.md"
SSH = Path(r"C:\Windows\System32\OpenSSH\ssh.exe")
KEYGEN = Path(r"C:\Windows\System32\OpenSSH\ssh-keygen.exe")
HOST = "8.138.5.87"
FINGERPRINT = "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"
OPERATIONS = [
    "identity",
    "bounded_resources",
    "service_states",
    "listener_metadata",
    "docker_readonly_metadata",
    "old_s1_metadata",
    "bounded_existing_site_head",
    "mysql_socket_select_one",
    "unauthenticated_mail_greeting",
    "journal_priority_counts",
]


def program_sha():
    return hashlib.sha256(PROGRAM.encode("utf-8")).hexdigest()


def fingerprint(encoded):
    raw = base64.b64decode(encoded, validate=True)
    return "SHA256:" + base64.b64encode(hashlib.sha256(raw).digest()).decode().rstrip(
        "="
    )


def emit(name, value):
    if not re.fullmatch(r"preflight-[a-z0-9.-]+\.json", name):
        raise Refused("PREFLIGHT_EVIDENCE_BASENAME_REQUIRED")
    write_new(OUT / name, value)


def prepare():
    """Read only the existing public trust store; do not establish any socket."""
    if os.name != "nt" or not SSH.is_file() or not KEYGEN.is_file():
        raise Refused("WINDOWS_NATIVE_OPENSSH_REQUIRED")
    if (OUT / "preflight-plan.json").exists():
        raise Refused("CREATE_ONLY_PREFLIGHT_PLAN_ALREADY_EXISTS")
    known = Path(os.environ["USERPROFILE"]) / ".ssh/known_hosts"
    if known.is_symlink() or not known.is_file():
        raise Refused("EXISTING_PUBLIC_KNOWN_HOSTS_REQUIRED")
    result = subprocess.run(
        [str(KEYGEN), "-F", HOST, "-f", str(known)],
        capture_output=True,
        timeout=10,
        check=False,
    )
    matches = set()
    for line in result.stdout.decode(errors="replace").splitlines():
        fields = line.split()
        if (
            len(fields) >= 3
            and fields[1] == "ssh-ed25519"
            and fingerprint(fields[2]) == FINGERPRINT
        ):
            matches.add(fields[2])
    if len(matches) != 1:
        raise Refused("APPROVED_ED25519_NOT_IN_EXISTING_TRUST_STORE")
    OUT.mkdir(parents=True, exist_ok=True)
    pin = OUT / "preflight-approved.known_hosts"
    with pin.open("x", encoding="ascii") as stream:
        stream.write(f"{HOST} ssh-ed25519 {next(iter(matches))}\n")
    plan = {
        "format": "LENSFLOW_V3_READONLY_PLAN",
        "status": "PREPARED_NOT_CONNECTED",
        "host": HOST,
        "port": 22,
        "user": "root",
        "fingerprint": FINGERPRINT,
        "maxConnections": 1,
        "maxRemotePrograms": 1,
        "maxPasswordPrompts": 1,
        "clientTimeoutSeconds": 180,
        "remoteTimeoutSeconds": 120,
        "operations": OPERATIONS,
        "client": str(SSH),
        "clientSHA256": file_sha(SSH),
        "knownHostsFile": str(known),
        "knownHostsSHA256": file_sha(known),
        "pinFile": str(pin),
        "pinSHA256": file_sha(pin),
        "programSHA256": program_sha(),
        "wrapperSHA256": file_sha(Path(__file__)),
        "scopeDocumentSHA256": file_sha(SCOPE_DOCUMENT),
        "userConfig": "NOT_MODIFIED; -F none uses only the fixed direct-IP plan",
        "privateKeysRead": False,
        "credentialsWritten": False,
        "automaticRetry": False,
    }
    emit("preflight-plan.json", plan)
    return plan


def authorize(grant, human_reference, now=None):
    """A caller supplies an actual current user-reply reference, never a bool."""
    if not human_reference or grant.get("humanReference") != human_reference:
        raise Refused("CURRENT_HUMAN_REFERENCE_REQUIRED")
    allowed = {
        "format",
        "humanReference",
        "issuedAt",
        "expiresAt",
        "planSHA256",
        "programSHA256",
        "wrapperSHA256",
        "maxConnections",
        "connectionsUsed",
        "maxRemotePrograms",
        "maxPasswordPrompts",
        "remoteDeploymentAuthorized",
    }
    if set(grant) != allowed:
        raise Refused("EXACT_READONLY_GRANT_FIELDS_REQUIRED")
    if (
        grant.get("format") != "LENSFLOW_V3_READONLY_GRANT"
        or grant.get("remoteDeploymentAuthorized") is not False
    ):
        raise Refused("EXACT_READONLY_GRANT_REQUIRED")
    for field, value in [
        ("maxConnections", 1),
        ("connectionsUsed", 0),
        ("maxRemotePrograms", 1),
        ("maxPasswordPrompts", 1),
    ]:
        if type(grant.get(field)) is not int or grant[field] != value:
            raise Refused("SINGLE_ATTEMPT_BUDGET_REQUIRED")
    try:
        current = now or datetime.now(UTC)
        issued = datetime.fromisoformat(grant["issuedAt"])
        expires = datetime.fromisoformat(grant["expiresAt"])
        if (
            issued.tzinfo is None
            or expires.tzinfo is None
            or not issued <= current < expires
        ):
            raise ValueError()
        if not 180 <= (expires - current).total_seconds() <= 3600:
            raise ValueError()
    except (TypeError, ValueError, KeyError):
        raise Refused("ABSOLUTE_GRANT_WINDOW_INVALID") from None
    path = OUT / "preflight-plan.json"
    if path.is_symlink() or not path.is_file() or file_sha(path) != grant["planSHA256"]:
        raise Refused("APPROVED_PLAN_DIGEST_CHANGED")
    plan = load(path)
    if (
        plan.get("format") != "LENSFLOW_V3_READONLY_PLAN"
        or plan.get("host") != HOST
        or plan.get("port") != 22
        or plan.get("user") != "root"
        or plan.get("fingerprint") != FINGERPRINT
        or plan.get("operations") != OPERATIONS
        or plan.get("maxConnections") != 1
        or plan.get("maxRemotePrograms") != 1
        or plan.get("maxPasswordPrompts") != 1
        or plan.get("clientTimeoutSeconds") != 180
        or plan.get("remoteTimeoutSeconds") != 120
        or plan.get("programSHA256") != program_sha()
        or grant["programSHA256"] != program_sha()
        or plan.get("wrapperSHA256") != file_sha(Path(__file__))
        or grant["wrapperSHA256"] != file_sha(Path(__file__))
        or plan.get("client") != str(SSH)
        or plan.get("clientSHA256") != file_sha(SSH)
        or plan.get("scopeDocumentSHA256") != file_sha(SCOPE_DOCUMENT)
    ):
        raise Refused("APPROVED_FIXED_PROGRAM_OR_CLIENT_CHANGED")
    expected_pin = OUT / "preflight-approved.known_hosts"
    if (
        plan.get("pinFile") != str(expected_pin)
        or expected_pin.is_symlink()
        or file_sha(expected_pin) != plan.get("pinSHA256")
    ):
        raise Refused("PINNED_HOST_CHANGED")
    known = Path(plan["knownHostsFile"])
    if (
        known != Path(os.environ["USERPROFILE"]) / ".ssh/known_hosts"
        or file_sha(known) != plan["knownHostsSHA256"]
    ):
        raise Refused("PUBLIC_TRUST_STORE_CHANGED")
    if (OUT / "preflight-connection-start.json").exists() or (
        OUT / "preflight-result.json"
    ).exists():
        raise Refused("SINGLE_CONNECTION_BUDGET_ALREADY_CONSUMED")
    return plan


def native_arguments(pin, nonce):
    if not re.fullmatch(r"[0-9a-f]{32}", nonce):
        raise Refused("FIXED_NONCE_REQUIRED")
    encoded = base64.b64encode(PROGRAM.replace("__NONCE__", nonce).encode()).decode()
    command = (
        "/usr/bin/python3 -c \"import base64;exec(base64.b64decode('"
        + encoded
        + "'))\""
    )
    return [
        str(SSH),
        "-F",
        "none",
        "-T",
        "-v",
        "-o",
        "StrictHostKeyChecking=yes",
        "-o",
        "UserKnownHostsFile=" + str(pin),
        "-o",
        "GlobalKnownHostsFile=" + str(pin),
        "-o",
        "UpdateHostKeys=no",
        "-o",
        "HostKeyAlgorithms=ssh-ed25519",
        "-o",
        "ConnectionAttempts=1",
        "-o",
        "ConnectTimeout=10",
        "-o",
        "NumberOfPasswordPrompts=1",
        "-o",
        "PreferredAuthentications=password",
        "-o",
        "PubkeyAuthentication=no",
        "-o",
        "ForwardAgent=no",
        "-o",
        "ClearAllForwardings=yes",
        "-o",
        "PermitLocalCommand=no",
        "-o",
        "ControlMaster=no",
        "-o",
        "ControlPath=none",
        "-o",
        "ControlPersist=no",
        "-o",
        "HostName=" + HOST,
        "-o",
        "ProxyCommand=none",
        "-o",
        "ProxyJump=none",
        "-p",
        "22",
        "root@" + HOST,
        command,
    ]


def execute(grant, human_reference):
    plan = authorize(grant, human_reference)
    if os.name != "nt" or not os.isatty(0):
        raise Refused("USER_INTERACTIVE_WINDOWS_CONSOLE_REQUIRED")
    nonce = secrets.token_hex(16)
    args = native_arguments(Path(plan["pinFile"]), nonce)
    # Atomic create consumes this one budget before Popen; failures are not retried.
    emit(
        "preflight-connection-start.json",
        {
            "humanReference": human_reference,
            "startedAt": datetime.now(UTC).isoformat(),
            "planSHA256": grant["planSHA256"],
            "programSHA256": program_sha(),
            "connectionsUsed": 1,
            "remoteProgramsMaximum": 1,
            "automaticRetry": False,
        },
    )
    print(
        "LensFlow V3 read-only preflight. Enter the server password in this console once if requested. Input is not echoed; do not paste it into chat.",
        flush=True,
    )
    flags = {
        "hostKeyVerified": False,
        "passwordPromptObserved": False,
        "authenticated": False,
        "outputBudgetExceeded": False,
    }
    events, output, errors = [], bytearray(), bytearray()
    env = os.environ.copy()
    env.pop("SSH_ASKPASS", None)
    env["SSH_ASKPASS_REQUIRE"] = "never"
    began = time.monotonic()
    try:
        child = subprocess.Popen(
            args, stdin=None, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env
        )
    except OSError:
        result = {
            "status": "NATIVE_START_FAILED_BUDGET_CONSUMED",
            "automaticRetry": False,
            "connectionClosed": True,
        }
        emit("preflight-result.json", result)
        return result

    def event(name):
        if not any(x["event"] == name for x in events):
            value = {"event": name, "seconds": round(time.monotonic() - began, 3)}
            events.append(value)
            print("LF_PREFLIGHT_EVENT " + json.dumps(value), flush=True)

    def stderr_reader():
        pending = ""
        while chunk := child.stderr.read1(1024):
            errors.extend(chunk)
            if len(errors) > 65536:
                flags["outputBudgetExceeded"] = True
                child.kill()
                return
            pending = (pending + chunk.decode(errors="replace"))[-65536:]
            found = re.search(
                r"Server host key:\s+ssh-ed25519\s+(SHA256:[A-Za-z0-9+/]+)", pending
            )
            if found and not flags["hostKeyVerified"]:
                if found.group(1) != FINGERPRINT:
                    event("HOST_KEY_MISMATCH_STOP")
                    child.kill()
                    return
                flags["hostKeyVerified"] = True
                event("HOST_KEY_MATCH")
            if (
                re.search(r"(?i)password[^\r\n]{0,150}:\s*$", pending)
                and not flags["passwordPromptObserved"]
            ):
                if not flags["hostKeyVerified"]:
                    event("PROMPT_BEFORE_HOST_VERIFIED_STOP")
                    child.kill()
                    return
                flags["passwordPromptObserved"] = True
                event("PASSWORD_PROMPT_NATIVE_CONSOLE")
            if "Authenticated to " in pending and not flags["authenticated"]:
                flags["authenticated"] = True
                event("AUTHENTICATED")

    def stdout_reader():
        while chunk := child.stdout.read1(4096):
            output.extend(chunk)
            if len(output) > 131072:
                flags["outputBudgetExceeded"] = True
                child.kill()
                return

    threads = [
        threading.Thread(target=f, daemon=True) for f in [stderr_reader, stdout_reader]
    ]
    for thread in threads:
        thread.start()
    timed_out = False
    try:
        code = child.wait(timeout=180)
    except subprocess.TimeoutExpired:
        timed_out = True
        child.kill()
        code = child.wait(timeout=5)
    for thread in threads:
        thread.join(timeout=3)
    observation = None
    for line in output.decode(errors="replace").splitlines():
        if line.startswith("LENSFLOW_V3_PREFLIGHT "):
            try:
                value = json.loads(line.removeprefix("LENSFLOW_V3_PREFLIGHT "))
                if (
                    value.get("nonce") == nonce
                    and value.get("scope") == "S1_DEPLOY_V3_READONLY"
                ):
                    observation = value
            except ValueError:
                pass
    failure = None
    stderr = errors.decode(errors="replace")
    if timed_out:
        failure = "CLIENT_TIMEOUT_BUDGET_STOP"
    elif flags["outputBudgetExceeded"]:
        failure = "OUTPUT_BUDGET_STOP"
    elif (
        "HOST_KEY_MISMATCH_STOP" in [x["event"] for x in events]
        or "Host key verification failed" in stderr
        or "REMOTE HOST IDENTIFICATION HAS CHANGED" in stderr
    ):
        failure = "HOST_IDENTITY_MISMATCH"
    elif "Permission denied" in stderr:
        failure = "AUTHENTICATION_FAILED"
    elif (
        code
        or not observation
        or not flags["hostKeyVerified"]
        or not flags["authenticated"]
    ):
        failure = "NATIVE_CONNECTION_OR_RESULT_FAILED"
    result = {
        "status": failure or "VERIFIED_NATIVE_READONLY_CONNECTION",
        "exitCode": code,
        "seconds": round(time.monotonic() - began, 3),
        "clientPID": child.pid,
        "flags": flags,
        "events": events,
        "observations": observation,
        "connectionClosed": True,
        "automaticRetry": False,
        "passwordReadOrStoredByWrapper": False,
        "rawStderrPersisted": False,
        "remoteDeploymentAuthorized": False,
    }
    emit("preflight-result.json", result)
    print(
        canonical({k: result[k] for k in ["status", "exitCode", "seconds"]}).decode(),
        flush=True,
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["prepare", "execute"])
    parser.add_argument("--grant")
    parser.add_argument("--human-reference")
    args = parser.parse_args()
    if args.operation == "prepare":
        if args.grant or args.human_reference:
            raise Refused("PREPARE_DOES_NOT_AUTHORIZE_CONNECTION")
        value = prepare()
        print(canonical(value).decode(), end="")
        return 0
    if not args.grant or not args.human_reference:
        raise Refused("CURRENT_GRANT_AND_HUMAN_REFERENCE_REQUIRED")
    grant_path = Path(args.grant).resolve()
    if (
        grant_path != (OUT / "preflight-grant.json").resolve()
        or grant_path.is_symlink()
    ):
        raise Refused("EXACT_PREFLIGHT_GRANT_PATH_REQUIRED")
    value = execute(load(grant_path), args.human_reference)
    return 0 if value["status"] == "VERIFIED_NATIVE_READONLY_CONNECTION" else 2


if __name__ == "__main__":
    raise SystemExit(main())
