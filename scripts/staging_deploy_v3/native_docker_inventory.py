"""Fresh pinned one-connection Docker inventory. prepare is local and never authorizes SSH.

Transport derives from native_diagnostic; its frozen files and consumed grants
are never modified or reused. No deployment operation is implemented here.
"""

import argparse
import base64
import hashlib
import json
import math
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from scripts.staging_v2.common import (
    Refused,
    canonical,
    file_sha,
    load,
    path_under,
    public_bytes,
    write_new,
)

from . import docker_inventory_program as diagnostic_program
from . import native_preflight

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/staging-deploy-v3/evidence/docker-inventory-01"
SCOPE_DOCUMENT = ROOT / "docs/staging-deploy-v3/27-docker-inventory-scope.md"
LAUNCHER = ROOT / "scripts/staging_deploy_v3/run-approved-docker-inventory.cmd"
SSH = Path(r"C:\Windows\System32\OpenSSH\ssh.exe")
KEYGEN = Path(r"C:\Windows\System32\OpenSSH\ssh-keygen.exe")
HOST = "8.138.5.87"
FINGERPRINT = "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"
PROGRAM = diagnostic_program.PROGRAM
FORMAT = "LENSFLOW_V3_DOCKER_INVENTORY"
SCOPE = "S1_DEPLOY_V3_DOCKER_INVENTORY"
FRAME = "LENSFLOW_V3_DOCKER_INVENTORY "
OPERATIONS = [
    "identity",
    "three_docker_unit_properties",
    "daemon_process_metadata",
    "fixed_socket_metadata",
]
PUBLIC_KEYS = diagnostic_program.PUBLIC_KEYS
FALSE_CONTROLS = diagnostic_program.FALSE_CONTROLS
TRUE_CONTROLS = diagnostic_program.TRUE_CONTROLS
UNIT_IDS = {"docker.service", "docker.socket", "containerd.service"}
SOCKET_PATHS = {
    "/run/docker.sock",
    "/var/run/docker.sock",
    "/run/containerd/containerd.sock",
    "/var/run/containerd/containerd.sock",
    "/opt/lensflow-staging-v3/engine/docker.sock",
    "/opt/lensflow-staging-s1-20261024/docker.sock",
}


def program_sha():
    return hashlib.sha256(PROGRAM.encode("utf-8")).hexdigest()


def local_dependencies():
    """Bind the project import closure used by validation and argv construction."""
    root = Path(__file__).resolve().parents[2]
    paths = (
        "scripts/staging_v2/__init__.py",
        "scripts/staging_v2/common.py",
        "scripts/staging_deploy_v3/__init__.py",
        "scripts/staging_deploy_v3/native_preflight.py",
        "scripts/staging_deploy_v3/preflight_program.py",
    )
    return {relative: file_sha(path_under(root, relative)) for relative in paths}


def out_file(name):
    if not re.fullmatch(r"diagnostic-[a-z0-9.-]+\.(?:json|txt|known_hosts)", name):
        raise Refused("DIAGNOSTIC_EVIDENCE_BASENAME_REQUIRED")
    path_under(ROOT, OUT.relative_to(ROOT).as_posix())
    return path_under(OUT, name)


def emit(name, value):
    write_new(out_file(name), value)


def prepare():
    """Only reads the existing local public host record; does not call ssh."""
    if os.name != "nt" or not SSH.is_file() or not KEYGEN.is_file():
        raise Refused("WINDOWS_NATIVE_OPENSSH_REQUIRED")
    if out_file("diagnostic-plan.json").exists():
        raise Refused("CREATE_ONLY_DIAGNOSTIC_PLAN_ALREADY_EXISTS")
    diagnostic_arguments(out_file("diagnostic-approved.known_hosts"), "0" * 32)
    known = Path(os.environ["USERPROFILE"]) / ".ssh/known_hosts"
    if known.is_symlink() or not known.is_file():
        raise Refused("EXISTING_PUBLIC_TRUST_STORE_REQUIRED")
    readback = subprocess.run(
        [str(KEYGEN), "-F", HOST, "-f", str(known)],
        capture_output=True,
        timeout=10,
        check=False,
    )
    matches = set()
    for line in readback.stdout.decode(errors="replace").splitlines():
        fields = line.split()
        if (
            len(fields) >= 3
            and fields[1] == "ssh-ed25519"
            and native_preflight.fingerprint(fields[2]) == FINGERPRINT
        ):
            matches.add(fields[2])
    if len(matches) != 1:
        raise Refused("APPROVED_ED25519_NOT_IN_PUBLIC_TRUST_STORE")
    OUT.mkdir(parents=True, exist_ok=True)
    pin = out_file("diagnostic-approved.known_hosts")
    with pin.open("x", encoding="ascii") as stream:
        stream.write(f"{HOST} ssh-ed25519 {next(iter(matches))}\n")
    plan = {
        "format": FORMAT + "_PLAN",
        "status": "PREPARED_NOT_AUTHORIZED_NOT_CONNECTED",
        "preparedAt": datetime.now(UTC).isoformat(),
        "host": HOST,
        "port": 22,
        "user": "root",
        "fingerprint": FINGERPRINT,
        "maxConnections": 1,
        "maxRemotePrograms": 1,
        "maxPasswordPrompts": 1,
        "clientTimeoutSeconds": 120,
        "remoteTimeoutSeconds": 60,
        "operations": OPERATIONS,
        "scope": SCOPE,
        "frame": FRAME,
        "client": str(SSH),
        "clientSHA256": file_sha(SSH),
        "pythonExecutable": str(Path(sys.executable).resolve()),
        "pythonExecutableSHA256": file_sha(Path(sys.executable)),
        "knownHostsFile": str(known),
        "knownHostsSHA256": file_sha(known),
        "pinFile": str(pin),
        "pinSHA256": file_sha(pin),
        "programSHA256": program_sha(),
        "programModuleSHA256": file_sha(Path(diagnostic_program.__file__)),
        "wrapperSHA256": file_sha(Path(__file__)),
        "argumentHelperSHA256": file_sha(Path(native_preflight.__file__)),
        "localDependencies": local_dependencies(),
        "scopeDocumentSHA256": file_sha(SCOPE_DOCUMENT),
        "launcherSHA256": file_sha(LAUNCHER),
        "userConfig": "NOT_MODIFIED; fixed -F none direct-IP arguments",
        "privateKeysRead": False,
        "credentialsWritten": False,
        "automaticRetry": False,
        "oldGrantReused": False,
    }
    emit("diagnostic-plan.json", plan)
    return plan


def authorize(grant, human_reference, now=None):
    if (
        not isinstance(human_reference, str)
        or not re.fullmatch(r"[A-Za-z0-9:/_.-]{10,256}", human_reference)
        or grant.get("humanReference") != human_reference
    ):
        raise Refused("FRESH_HUMAN_REFERENCE_REQUIRED")
    fields = {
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
        "oldPreflightReused",
    }
    if set(grant) != fields or grant.get("format") != FORMAT + "_GRANT":
        raise Refused("EXACT_NEW_DIAGNOSTIC_GRANT_REQUIRED")
    if (
        grant.get("remoteDeploymentAuthorized") is not False
        or grant.get("oldPreflightReused") is not False
    ):
        raise Refused("ONLY_NEW_READONLY_DIAGNOSTIC_ALLOWED")
    for name, value in [
        ("maxConnections", 1),
        ("connectionsUsed", 0),
        ("maxRemotePrograms", 1),
        ("maxPasswordPrompts", 1),
    ]:
        if type(grant.get(name)) is not int or grant[name] != value:
            raise Refused("ONE_CONNECTION_ONE_PASSWORD_BUDGET_REQUIRED")
    try:
        current = now or datetime.now(UTC)
        issued = datetime.fromisoformat(grant["issuedAt"])
        expires = datetime.fromisoformat(grant["expiresAt"])
        if (
            issued.tzinfo is None
            or expires.tzinfo is None
            or issued.utcoffset().total_seconds() != 0
            or expires.utcoffset().total_seconds() != 0
            or not issued <= current < expires
        ):
            raise ValueError()
        if (
            not 120 <= (expires - current).total_seconds() <= 4 * 3600
            or not 0 < (expires - issued).total_seconds() <= 4 * 3600
        ):
            raise ValueError()
    except (TypeError, ValueError, KeyError):
        raise Refused("FRESH_ABSOLUTE_DIAGNOSTIC_WINDOW_REQUIRED") from None
    plan_file = out_file("diagnostic-plan.json")
    if not plan_file.is_file() or file_sha(plan_file) != grant["planSHA256"]:
        raise Refused("APPROVED_DIAGNOSTIC_PLAN_CHANGED")
    plan = load(plan_file)
    try:
        prepared = datetime.fromisoformat(plan["preparedAt"])
        if prepared.tzinfo is None or issued < prepared:
            raise ValueError()
    except (KeyError, TypeError, ValueError):
        raise Refused("GRANT_MUST_FOLLOW_NEW_DIAGNOSTIC_PLAN") from None
    expected = {
        "format": FORMAT + "_PLAN",
        "host": HOST,
        "port": 22,
        "user": "root",
        "fingerprint": FINGERPRINT,
        "scope": SCOPE,
        "frame": FRAME,
        "operations": OPERATIONS,
        "maxConnections": 1,
        "maxRemotePrograms": 1,
        "maxPasswordPrompts": 1,
        "clientTimeoutSeconds": 120,
        "remoteTimeoutSeconds": 60,
        "client": str(SSH),
        "clientSHA256": file_sha(SSH),
        "pythonExecutable": str(Path(sys.executable).resolve()),
        "pythonExecutableSHA256": file_sha(Path(sys.executable)),
        "programSHA256": program_sha(),
        "programModuleSHA256": file_sha(Path(diagnostic_program.__file__)),
        "wrapperSHA256": file_sha(Path(__file__)),
        "argumentHelperSHA256": file_sha(Path(native_preflight.__file__)),
        "localDependencies": local_dependencies(),
        "scopeDocumentSHA256": file_sha(SCOPE_DOCUMENT),
        "launcherSHA256": file_sha(LAUNCHER),
        "pinFile": str(out_file("diagnostic-approved.known_hosts")),
    }
    if (
        any(plan.get(k) != v for k, v in expected.items())
        or grant["programSHA256"] != program_sha()
        or grant["wrapperSHA256"] != expected["wrapperSHA256"]
    ):
        raise Refused("APPROVED_DIAGNOSTIC_SOURCE_OR_CLIENT_CHANGED")
    pin = out_file("diagnostic-approved.known_hosts")
    if not pin.is_file() or file_sha(pin) != plan.get("pinSHA256"):
        raise Refused("DIAGNOSTIC_PUBLIC_PIN_CHANGED")
    known = Path(os.environ["USERPROFILE"]) / ".ssh/known_hosts"
    if (
        known.is_symlink()
        or plan.get("knownHostsFile") != str(known)
        or file_sha(known) != plan.get("knownHostsSHA256")
    ):
        raise Refused("PUBLIC_HOST_TRUST_STORE_CHANGED")
    if (
        out_file("diagnostic-connection-start.json").exists()
        or out_file("diagnostic-result.json").exists()
    ):
        raise Refused("NEW_DIAGNOSTIC_BUDGET_ALREADY_CONSUMED")
    return plan


def diagnostic_arguments(pin, nonce):
    # This existing helper is pure: it only builds pinned, no-forwarding argv.
    # We do not call old authorize/prepare/execute or change any old module state.
    args = native_preflight.native_arguments(pin, nonce)
    if not re.fullmatch(r"[a-f0-9]{32}", nonce):
        raise Refused("FIXED_INVENTORY_NONCE_REQUIRED")
    args[-2:-2] = [
        "-o",
        "IdentityFile=none",
        "-o",
        "CertificateFile=none",
        "-o",
        "IdentityAgent=none",
        "-o",
        "ForwardAgent=no",
    ]
    encoded = base64.b64encode(PROGRAM.replace("__NONCE__", nonce).encode()).decode()
    args[0] = str(SSH)
    args[-1] = (
        "/usr/bin/python3 -c \"import base64;exec(base64.b64decode('"
        + encoded
        + "'))\""
    )
    if len(subprocess.list2cmdline(args)) >= 32767:
        raise Refused("WINDOWS_DIAGNOSTIC_COMMAND_BUDGET_EXCEEDED")
    return args


def public_observation(value, nonce):
    allowed_top = {
        "scope",
        "nonce",
        "remoteStateWrites",
        "automaticRetry",
        "oldPreflightReused",
        "status",
        "elapsedSeconds",
        "identity",
        "units",
        "processes",
        "sockets",
        "exceptionDetailRedacted",
    }
    if (
        not isinstance(value, dict)
        or set(value) - allowed_top
        or not (allowed_top - {"exceptionDetailRedacted"}).issubset(value)
        or value.get("scope") != SCOPE
        or value.get("nonce") != nonce
    ):
        raise Refused("FIXED_DOCKER_INVENTORY_FRAME_REQUIRED")
    if (
        type(value.get("remoteStateWrites")) is not int
        or value["remoteStateWrites"] != 0
    ):
        raise Refused("REMOTE_MUTATION_EVIDENCE_REFUSED")
    if (
        value.get("automaticRetry") is not False
        or value.get("oldPreflightReused") is not False
    ):
        raise Refused("NON_INVENTORY_OPERATION_REFUSED")
    identity = value.get("identity", {})
    if (
        not isinstance(identity, dict)
        or identity.get("hostname") != "iZ7xvc6kgcbss4vkj304raZ"
        or type(identity.get("uid")) is not int
        or identity["uid"] != 0
        or identity.get("architecture") != "x86_64"
    ):
        raise Refused("INVENTORY_HOST_IDENTITY_MISMATCH")
    if any(
        not isinstance(value[key], dict) for key in ("units", "processes", "sockets")
    ):
        raise Refused("MISSING_INVENTORY_COMPONENT_PROJECTION")
    component_fields = {
        "units": {"status", "records", "rawCommandOutputPersisted"},
        "processes": {"status", "records", "complete", "argvRead", "environmentRead"},
        "sockets": {"status", "records", "socketConnectionsAttempted"},
    }
    completed = {
        "units": "UNIT_METADATA_COLLECTED",
        "processes": "PROCESS_SCAN_COMPLETE",
        "sockets": "SOCKET_METADATA_COLLECTED",
    }
    for name, fields in component_fields.items():
        component = value[name]
        if (
            not fields.issubset(component)
            or set(component) - (fields | {"errorCode"})
            or not isinstance(component["status"], str)
            or not isinstance(component["records"], list)
            or any(not isinstance(row, dict) for row in component["records"])
        ):
            raise Refused("INVENTORY_COMPONENT_SCHEMA_REFUSED")
    for component, key, expected in (
        (value["units"], "unit", UNIT_IDS),
        (value["sockets"], "path", SOCKET_PATHS),
    ):
        rows = component["records"]
        ids = [row.get(key) for row in rows]
        if any(
            not isinstance(item, str) or item not in expected for item in ids
        ) or len(set(ids)) != len(ids):
            raise Refused("INVENTORY_FIXED_RESOURCE_SET_REFUSED")
        if component["status"] in completed.values() and set(ids) != expected:
            raise Refused("INVENTORY_COMPONENT_COMPLETENESS_REFUSED")
    process = value["processes"]
    if (
        type(process["complete"]) is not bool
        or len(process["records"]) > 16
        or any(
            row.get("comm") not in {"dockerd", "containerd"}
            or type(row.get("pid")) is not int
            or not 0 < row["pid"] < 2**31
            for row in process["records"]
        )
        or (
            process["status"] == completed["processes"]
            and process["complete"] is not True
        )
    ):
        raise Refused("INVENTORY_DAEMON_PROJECTION_REFUSED")
    if value["status"] == "VERIFIED_BOUNDED_DOCKER_INVENTORY" and any(
        value[name]["status"] != status for name, status in completed.items()
    ):
        raise Refused("INVENTORY_COMPLETE_CLAIM_REFUSED")
    nodes = 0

    def visit(item, depth=0):
        nonlocal nodes
        nodes += 1
        if nodes > 4096 or depth > 16:
            raise Refused("INVENTORY_PROJECTION_BUDGET")
        if isinstance(item, dict):
            for key, child in item.items():
                if key not in PUBLIC_KEYS:
                    raise Refused("UNREVIEWED_INVENTORY_FIELD_REFUSED")
                if key in FALSE_CONTROLS and child is not False:
                    raise Refused("MUTATING_INVENTORY_CONTROL_REFUSED")
                if key in TRUE_CONTROLS and child is not True:
                    raise Refused("INVENTORY_METADATA_CONTRACT_REFUSED")
                visit(child, depth + 1)
        elif isinstance(item, list):
            if len(item) > 128:
                raise Refused("INVENTORY_LIST_BUDGET")
            for child in item:
                visit(child, depth + 1)
        elif isinstance(item, str):
            if (
                len(item) > 4096
                or any(ord(c) < 32 and c not in "\r\n\t" for c in item)
                or "-----BEGIN" in item
            ):
                raise Refused("PRIVATE_OR_RAW_INVENTORY_MATERIAL_REFUSED")
        elif isinstance(item, float):
            if not math.isfinite(item):
                raise Refused("NONFINITE_INVENTORY_VALUE_REFUSED")
        elif item is not None and not isinstance(item, (bool, int)):
            raise Refused("INVALID_INVENTORY_VALUE")

    visit(value)
    public_bytes(canonical(value))
    return value


def parse_observation(output, nonce):
    found = None
    for line in output.decode(errors="replace").splitlines():
        if not line.startswith(FRAME):
            continue
        if found is not None:
            raise Refused("MULTIPLE_DIAGNOSTIC_FRAMES_REFUSED")

        def unique(pairs):
            result = {}
            for key, item in pairs:
                if key in result:
                    raise Refused("DUPLICATE_DIAGNOSTIC_JSON_FIELD")
                result[key] = item
            return result

        try:
            value = json.loads(
                line.removeprefix(FRAME),
                object_pairs_hook=unique,
                parse_constant=lambda _: (_ for _ in ()).throw(
                    Refused("NONFINITE_DIAGNOSTIC_JSON")
                ),
            )
        except ValueError as exc:
            raise Refused("INVALID_DIAGNOSTIC_RESULT_JSON") from exc
        found = public_observation(value, nonce)
    return found


def execute(grant, human_reference):
    plan = authorize(grant, human_reference)
    if os.name != "nt" or not os.isatty(0):
        raise Refused("MANUAL_INTERACTIVE_WINDOWS_CONSOLE_REQUIRED")
    nonce = secrets.token_hex(16)
    args = diagnostic_arguments(Path(plan["pinFile"]), nonce)
    try:
        emit(
            "diagnostic-connection-start.json",
            {
                "humanReference": human_reference,
                "startedAt": datetime.now(UTC).isoformat(),
                "planSHA256": grant["planSHA256"],
                "programSHA256": program_sha(),
                "connectionsUsed": 1,
                "maxPasswordPrompts": 1,
                "automaticRetry": False,
                "oldGrantReused": False,
            },
        )
    except FileExistsError:
        raise Refused("NEW_DIAGNOSTIC_BUDGET_ALREADY_CONSUMED") from None
    print(
        "LensFlow read-only Docker inventory. Enter the server password in this console once if requested. Native SSH handles input without echo; do not send it in chat.",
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
    env.pop("SSH_AUTH_SOCK", None)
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
            "oldGrantReused": False,
        }
        emit("diagnostic-result.json", result)
        return result

    def event(name):
        if not any(x["event"] == name for x in events):
            item = {"event": name, "seconds": round(time.monotonic() - began, 3)}
            events.append(item)
            print("LF_DIAGNOSTIC_EVENT " + json.dumps(item), flush=True)

    def stderr_reader():
        pending = ""
        while chunk := child.stderr.read1(1024):
            errors.extend(chunk)
            if len(errors) > 65536:
                flags["outputBudgetExceeded"] = True
                child.kill()
                return
            pending = (pending + chunk.decode(errors="replace"))[-65536:]
            match = re.search(
                r"Server host key:\s+ssh-ed25519\s+(SHA256:[A-Za-z0-9+/]+)", pending
            )
            if match and not flags["hostKeyVerified"]:
                if match.group(1) != FINGERPRINT:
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
        code = child.wait(timeout=max(0.1, 120 - (time.monotonic() - began)))
    except subprocess.TimeoutExpired:
        timed_out = True
        child.kill()
        code = child.wait(timeout=1)
    for thread in threads:
        thread.join(timeout=1)
    failure = None
    observation = None
    if flags["hostKeyVerified"] and flags["authenticated"]:
        try:
            observation = parse_observation(output, nonce)
        except Refused:
            failure = "DIAGNOSTIC_RESULT_PROJECTION_REFUSED"
    stderr = errors.decode(errors="replace")
    if timed_out:
        failure = "CLIENT_120_SECOND_BUDGET_STOP"
    elif flags["outputBudgetExceeded"]:
        failure = "OUTPUT_BUDGET_STOP"
    elif (
        any(
            x["event"] in {"HOST_KEY_MISMATCH_STOP", "PROMPT_BEFORE_HOST_VERIFIED_STOP"}
            for x in events
        )
        or "Host key verification failed" in stderr
        or "REMOTE HOST IDENTIFICATION HAS CHANGED" in stderr
    ):
        failure = "HOST_IDENTITY_MISMATCH"
    elif "Permission denied" in stderr:
        failure = "AUTHENTICATION_FAILED"
    elif not failure and (
        code
        or not observation
        or not flags["hostKeyVerified"]
        or not flags["authenticated"]
    ):
        failure = "NATIVE_DIAGNOSTIC_CONNECTION_OR_FRAME_FAILED"
    result = {
        "status": failure or "VERIFIED_NATIVE_DIAGNOSTIC_CONNECTION",
        "exitCode": code,
        "seconds": round(time.monotonic() - began, 3),
        "clientPID": child.pid,
        "flags": flags,
        "events": events,
        "observations": observation,
        "connectionClosed": True,
        "automaticRetry": False,
        "oldGrantReused": False,
        "passwordReadOrStoredByWrapper": False,
        "rawStderrPersisted": False,
        "rawStdoutPersisted": False,
        "remoteDeploymentAuthorized": False,
    }
    emit("diagnostic-result.json", result)
    print(
        canonical({k: result[k] for k in ["status", "exitCode", "seconds"]}).decode(),
        flush=True,
    )
    return result


def read_human_reference(path):
    expected = out_file("diagnostic-human-reference.txt")
    if (
        path.is_symlink()
        or path.resolve() != expected.resolve()
        or not expected.is_file()
        or expected.stat().st_size > 512
    ):
        raise Refused("EXACT_NEW_HUMAN_REFERENCE_FILE_REQUIRED")
    reference = expected.read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[A-Za-z0-9:/_.-]{10,256}", reference):
        raise Refused("INVALID_NEW_HUMAN_REFERENCE")
    return reference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["prepare", "execute"])
    parser.add_argument("--grant")
    reference = parser.add_mutually_exclusive_group()
    reference.add_argument("--human-reference")
    reference.add_argument("--human-reference-file")
    args = parser.parse_args()
    if args.operation == "prepare":
        if args.grant or args.human_reference or args.human_reference_file:
            raise Refused("PREPARE_NEVER_AUTHORIZES_A_SESSION")
        print(canonical(prepare()).decode(), end="")
        return 0
    if not args.grant or not (args.human_reference or args.human_reference_file):
        raise Refused("NEW_GRANT_AND_HUMAN_REPLY_REFERENCE_REQUIRED")
    grant_path = Path(args.grant)
    expected = out_file("diagnostic-grant.json")
    if (
        grant_path.is_symlink()
        or grant_path.resolve() != expected.resolve()
        or not expected.is_file()
    ):
        raise Refused("EXACT_NEW_DIAGNOSTIC_GRANT_PATH_REQUIRED")
    human = (
        read_human_reference(Path(args.human_reference_file))
        if args.human_reference_file
        else args.human_reference
    )
    result = execute(load(expected), human)
    return 0 if result["status"] == "VERIFIED_NATIVE_DIAGNOSTIC_CONNECTION" else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Refused, OSError) as exc:
        print(
            "INVENTORY_REFUSED: "
            + (str(exc) if isinstance(exc, Refused) else type(exc).__name__),
            flush=True,
        )
        raise SystemExit(2) from None
