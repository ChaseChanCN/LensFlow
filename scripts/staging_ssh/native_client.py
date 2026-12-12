"""Native OpenSSH with pinned public host key and terminal-only secret input."""

import base64
import hashlib
import json
import os
import re
import subprocess
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from scripts.staging_v2.common import Refused, file_sha, write_new

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/staging-ssh/evidence"
CACHE = ROOT / ".cache/staging-ssh"
SSH = Path(r"C:\Windows\System32\OpenSSH\ssh.exe")
KEYGEN = Path(r"C:\Windows\System32\OpenSSH\ssh-keygen.exe")
HOST = "8.138.5.87"
FINGERPRINT = "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"


def emit(name, value):
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.json", name):
        raise Refused("PUBLIC_EVIDENCE_BASENAME_REQUIRED")
    write_new(OUT / name, value)


def public_fingerprint(encoded):
    raw = base64.b64decode(encoded, validate=True)
    return "SHA256:" + base64.b64encode(hashlib.sha256(raw).digest()).decode().rstrip(
        "="
    )


def prepare_pin():
    known = Path(os.environ["USERPROFILE"]) / ".ssh/known_hosts"
    result = subprocess.run(
        [str(KEYGEN), "-F", HOST, "-f", str(known)],
        capture_output=True,
        timeout=10,
        check=False,
    )
    matches = []
    for line in result.stdout.decode(errors="replace").splitlines():
        fields = line.split()
        if (
            len(fields) >= 3
            and fields[1] == "ssh-ed25519"
            and public_fingerprint(fields[2]) == FINGERPRINT
        ):
            matches.append(fields[2])
    if not matches or len(set(matches)) != 1:
        raise Refused("CURRENT_APPROVED_HOST_KEY_NOT_IN_USER_TRUST_STORE")
    CACHE.mkdir(parents=True, exist_ok=True)
    pin = CACHE / "approved-host-01.known_hosts"
    if pin.exists():
        raise Refused("CREATE_ONLY_HOST_PIN_ALREADY_EXISTS")
    with pin.open("x", encoding="ascii") as stream:
        stream.write(HOST + " ssh-ed25519 " + matches[0] + "\n")
    return {
        "file": str(pin),
        "sha256": file_sha(pin),
        "fingerprint": FINGERPRINT,
        "source": "Public ED25519 record already in user known_hosts, independently matched to current human console fingerprint",
        "originalKnownHostsFile": str(known),
        "originalKnownHostsSHA256": file_sha(known),
        "privateKeyReadOrCopied": False,
    }


def authorize(grant, trusted_reference):
    if not trusted_reference or grant.get("humanReference") != trusted_reference:
        raise Refused("SSH_AUTHORIZATION_REQUIRED")
    if any(
        type(grant.get(k)) is not int
        for k in (
            "level",
            "port",
            "maxConnections",
            "connectionsUsed",
            "maxRemotePrograms",
        )
    ):
        raise Refused("INTEGER_SCOPE_BUDGET_REQUIRED")
    if any(
        k in grant for k in ("authorized", "command", "shell", "script", "password")
    ):
        raise Refused("SELF_AUTHORIZATION_OR_ARBITRARY_COMMAND_REFUSED")
    if (
        grant.get("host") != HOST
        or grant.get("port") != 22
        or grant.get("user") != "root"
        or grant.get("fingerprint") != FINGERPRINT
        or grant.get("level") != 1
        or grant.get("maxConnections") != 1
        or grant.get("connectionsUsed") != 0
        or grant.get("maxRemotePrograms") != 1
        or grant.get("operations")
        != ["identity", "bounded_resources", "installed_service_states"]
    ):
        raise Refused("EXACT_NATIVE_READONLY_SCOPE_REQUIRED")
    try:
        issued = datetime.fromisoformat(grant["issuedAt"])
        expires = datetime.fromisoformat(grant["expiresAt"])
        valid = issued.tzinfo is not None and expires.tzinfo is not None
        valid = valid and issued <= datetime.now(UTC) < expires
        valid = valid and 90 <= (expires - datetime.now(UTC)).total_seconds() <= 1800
    except (ValueError, KeyError, TypeError):
        valid = False
    if not valid:
        raise Refused("ABSOLUTE_WINDOW_EXPIRED_OR_INSUFFICIENT")


def native_options(pin, *, synthetic=False):
    if pin.is_symlink() or not pin.is_file():
        raise Refused("PINNED_PUBLIC_HOST_FILE_REQUIRED")
    args = [
        str(SSH),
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
        "ConnectionAttempts=1",
        "-o",
        "ConnectTimeout=10",
        "-o",
        "NumberOfPasswordPrompts=1",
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
    ]
    if synthetic:
        args += [
            "-F",
            "none",
            "-o",
            "ProxyCommand=none",
            "-o",
            "ProxyJump=none",
            "-o",
            "PreferredAuthentications=password",
            "-o",
            "PubkeyAuthentication=no",
        ]
    else:
        # These match the confirmed effective direct-IP path; do not permit
        # later config drift to silently select a different target or jump host.
        args += [
            "-o",
            "HostKeyAlgorithms=ssh-ed25519",
            "-o",
            "HostName=" + HOST,
            "-o",
            "ProxyCommand=none",
            "-o",
            "ProxyJump=none",
        ]
    return args


def execute(args, fingerprint, nonce, *, evidence_name, synthetic=False):
    """The child owns console stdin. This wrapper never receives the secret."""
    if os.name != "nt" or not os.isatty(0):
        raise Refused("WINDOWS_INTERACTIVE_CONSOLE_REQUIRED")
    if (OUT / evidence_name).exists():
        raise Refused("CREATE_ONLY_NATIVE_ATTEMPT_ALREADY_EXISTS")
    events, output, errors = [], bytearray(), bytearray()
    flags = {
        "hostKeyVerified": False,
        "passwordPromptObserved": False,
        "authenticationMethod": None,
        "authenticated": False,
        "outputBudgetExceeded": False,
    }
    started = datetime.now(UTC).isoformat()
    begin = time.monotonic()
    child = subprocess.Popen(
        args, stdin=None, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )

    def event(name, extra=None):
        item = {
            "event": name,
            "elapsedSeconds": round(time.monotonic() - begin, 3),
            **(extra or {}),
        }
        if item not in events:
            events.append(item)
            print("LF_NATIVE_EVENT " + json.dumps(item), flush=True)

    def stderr_reader():
        pending = ""
        while chunk := child.stderr.read1(1024):
            errors.extend(chunk)
            if len(errors) > 65536:
                flags["outputBudgetExceeded"] = True
                child.kill()
                return
            pending += chunk.decode("utf-8", errors="replace")
            found = re.search(
                r"Server host key:\s+\S+\s+(SHA256:[A-Za-z0-9+/]+)", pending
            )
            if found and not flags["hostKeyVerified"]:
                if found.group(1) != fingerprint:
                    event("HOST_KEY_MISMATCH_STOP")
                    child.kill()
                    return
                flags["hostKeyVerified"] = True
                event("HOST_KEY_MATCH", {"fingerprint": fingerprint})
            if (
                re.search(r"(?i)(?:password|passphrase)[^\r\n]{0,150}:\s*$", pending)
                and not flags["passwordPromptObserved"]
            ):
                if not flags["hostKeyVerified"]:
                    event("PROMPT_BEFORE_VERIFIED_HOST_STOP")
                    child.kill()
                    return
                flags["passwordPromptObserved"] = True
                event(
                    "PASSWORD_PROMPT_NATIVE_CONSOLE",
                    {
                        "secretInputHandledBy": "native ssh; never wrapper/argv/environment/file"
                    },
                )
            methods = re.findall(r"Next authentication method:\s+([a-z0-9-]+)", pending)
            if methods and flags["authenticationMethod"] != methods[-1]:
                flags["authenticationMethod"] = methods[-1]
                event("AUTH_METHOD", {"method": methods[-1]})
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

    readers = [
        threading.Thread(target=stderr_reader, daemon=True),
        threading.Thread(target=stdout_reader, daemon=True),
    ]
    for reader in readers:
        reader.start()
    timeout = False
    try:
        code = child.wait(timeout=90)
    except subprocess.TimeoutExpired:
        timeout = True
        child.kill()
        code = child.wait(timeout=5)
    for reader in readers:
        reader.join(timeout=3)
    parsed = None
    for line in output.decode("utf-8", errors="replace").splitlines():
        if line.startswith("LENSFLOW_SSH_RESULT "):
            item = json.loads(line.removeprefix("LENSFLOW_SSH_RESULT "))
            if item.get("nonce") == nonce and item.get("scope") == (
                "LOCAL_SYNTHETIC_ONLY" if synthetic else "S1_SSH_READONLY"
            ):
                parsed = item
    text = errors.decode("utf-8", errors="replace")
    failure = None
    if timeout:
        failure = "NATIVE_CLIENT_TIMEOUT_STOPPED_OWN_PID"
    elif flags["outputBudgetExceeded"]:
        failure = "NATIVE_OUTPUT_BUDGET_STOP"
    elif (
        "REMOTE HOST IDENTIFICATION HAS CHANGED" in text
        or "Host key verification failed" in text
    ):
        failure = "SSH_HOST_IDENTITY_MISMATCH"
    elif "Permission denied" in text:
        failure = "SSH_AUTHENTICATION_FAILED"
    elif "kex_exchange_identification" in text or "banner exchange" in text:
        failure = "SSH_BANNER_FAILURE_REPRODUCED"
    elif code != 0 or parsed is None or not flags["hostKeyVerified"]:
        failure = "NATIVE_CONNECTION_OR_FRAME_FAILED"
    result = {
        "at": started,
        "finishedAt": datetime.now(UTC).isoformat(),
        "source": "ACTUAL_WINDOWS_NATIVE_OPENSSH",
        "environment": "LOCAL_SYNTHETIC_LOOPBACK"
        if synthetic
        else "APPROVED_REMOTE_READONLY",
        "status": "PASS_LOCAL_SYNTHETIC_NATIVE_SSH"
        if synthetic and not failure
        else "VERIFIED_AGENT_SSH_CONNECTIVITY"
        if not failure
        else failure,
        "exitCode": code,
        "clientPID": child.pid,
        "elapsedSeconds": round(time.monotonic() - begin, 3),
        "events": events,
        "flags": flags,
        "observations": parsed,
        "connectionClosed": True,
        "automaticRetry": False,
        "passwordStoredOrReadByWrapper": False,
        "rawStderrOrBannerPersisted": False,
        "synthetic": synthetic,
    }
    emit(evidence_name, result)
    print(
        json.dumps(
            {
                k: result[k]
                for k in ("status", "exitCode", "elapsedSeconds", "synthetic")
            }
        ),
        flush=True,
    )
    return result
