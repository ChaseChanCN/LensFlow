"""Separate, unapproved-until-granted native SSH diagnostic session.

prepare is local-only. execute needs a fresh exact grant and current human reply
reference; it cannot consume or reuse the completed preflight A authorization.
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

from . import diagnostic_program, native_preflight

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/staging-deploy-v3/evidence/service-diagnostics-01"
SCOPE_DOCUMENT = ROOT / "docs/staging-deploy-v3/diagnostic-scope.md"
LAUNCHER = ROOT / "scripts/staging_deploy_v3/run-approved-diagnostic.cmd"
SSH = Path(r"C:\Windows\System32\OpenSSH\ssh.exe")
KEYGEN = Path(r"C:\Windows\System32\OpenSSH\ssh-keygen.exe")
HOST = "8.138.5.87"
FINGERPRINT = "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"
PROGRAM = diagnostic_program.PROGRAM
FORMAT = "LENSFLOW_V3_SERVICE_DIAGNOSTIC"
SCOPE = "S1_DEPLOY_V3_SERVICE_DIAGNOSTIC"
FRAME = "LENSFLOW_V3_DIAGNOSTIC "
OPERATIONS = [
    "identity",
    "three_existing_sites_strict_tls",
    "configured_public_certificate_fields",
    "mysql_client_and_single_socket_select",
    "root_disk_metadata_and_resize_tool_presence",
]
FALSE_CONTROLS = {
    "automaticRetry",
    "oldPreflightReused",
    "verificationBypass",
    "certificatePEMPersisted",
    "privateKeysRead",
    "rawHandshakePersisted",
    "verifiedPeerCertificate",
    "retry",
    "businessTablesRead",
    "credentialsRead",
    "rawClientOutputPersisted",
    "inheritedVariables",
    "resizeCommandsExecuted",
    "executed",
}
TRUE_CONTROLS = {
    "hostnameVerificationEnabled",
    "chainVerificationEnabled",
    "publicCertificateOnly",
    "configuredFileIsNotVerifiedPeerEvidence",
}
PUBLIC_KEYS = {
    "scope",
    "nonce",
    "remoteStateWrites",
    "automaticRetry",
    "oldPreflightReused",
    "status",
    "elapsedSeconds",
    "exceptionDetailRedacted",
    "identity",
    "hostname",
    "uid",
    "username",
    "architecture",
    "observedAtUTC",
    "bootId",
    "tls",
    "opensslBinary",
    "checks",
    "rawHandshakePersisted",
    "privateKeysRead",
    "maximumHandshakes",
    "host",
    "connectAddress",
    "sni",
    "hostnameVerificationEnabled",
    "chainVerificationEnabled",
    "verificationBypass",
    "verifyErrorCode",
    "exitCode",
    "category",
    "publicLeafParsed",
    "certificatePEMPersisted",
    "certificate",
    "publicCertificateOnly",
    "notBefore",
    "notAfter",
    "issuer",
    "dnsSAN",
    "ipSAN",
    "sha256Fingerprint",
    "configuredPublicCertificates",
    "configuredFileIsNotVerifiedPeerEvidence",
    "source",
    "verifiedPeerCertificate",
    "mysql",
    "queryAttempts",
    "retry",
    "businessTablesRead",
    "credentialsRead",
    "rawClientOutputPersisted",
    "sockets",
    "minimalEnvironment",
    "HOME",
    "MYSQL_TEST_LOGIN_FILE",
    "inheritedVariables",
    "clientBinary",
    "clientBinaryMetadata",
    "clientIdentity",
    "vendor",
    "version",
    "clientExit",
    "failure",
    "errorNumber",
    "sqlState",
    "transportCategory",
    "safeOptionEvidence",
    "noDefaultsAdvertised",
    "noLoginPathsAdvertised",
    "policy",
    "activeMySQLSocketPaths",
    "selectedSocket",
    "queryExit",
    "serverVersion",
    "path",
    "exists",
    "symlink",
    "gid",
    "mode",
    "socket",
    "device",
    "inode",
    "disk",
    "root",
    "totalBytes",
    "availableBytes",
    "totalInodes",
    "availableInodes",
    "resizeCommandsExecuted",
    "tools",
    "growpart",
    "resize2fs",
    "metadata",
    "blockDevices",
    "blockdevices",
    "name",
    "type",
    "size",
    "fstype",
    "mountpoints",
    "pkname",
    "children",
    "dfBytes",
    "dfInodes",
    "executed",
}


def program_sha():
    return hashlib.sha256(PROGRAM.encode("utf-8")).hexdigest()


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
        "remoteTimeoutSeconds": 90,
        "operations": OPERATIONS,
        "scope": SCOPE,
        "frame": FRAME,
        "client": str(SSH),
        "clientSHA256": file_sha(SSH),
        "knownHostsFile": str(known),
        "knownHostsSHA256": file_sha(known),
        "pinFile": str(pin),
        "pinSHA256": file_sha(pin),
        "programSHA256": program_sha(),
        "programModuleSHA256": file_sha(Path(diagnostic_program.__file__)),
        "wrapperSHA256": file_sha(Path(__file__)),
        "argumentHelperSHA256": file_sha(Path(native_preflight.__file__)),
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
            or not issued <= current < expires
        ):
            raise ValueError()
        if not 120 <= (expires - current).total_seconds() <= 3600:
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
        "remoteTimeoutSeconds": 90,
        "client": str(SSH),
        "clientSHA256": file_sha(SSH),
        "programSHA256": program_sha(),
        "programModuleSHA256": file_sha(Path(diagnostic_program.__file__)),
        "wrapperSHA256": file_sha(Path(__file__)),
        "argumentHelperSHA256": file_sha(Path(native_preflight.__file__)),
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
    """Only the reviewed diagnostic projection may cross the evidence boundary."""
    allowed_top = {
        "scope",
        "nonce",
        "remoteStateWrites",
        "automaticRetry",
        "oldPreflightReused",
        "status",
        "elapsedSeconds",
        "identity",
        "tls",
        "mysql",
        "disk",
        "exceptionDetailRedacted",
    }
    if (
        not isinstance(value, dict)
        or set(value) - allowed_top
        or value.get("scope") != SCOPE
        or value.get("nonce") != nonce
    ):
        raise Refused("FIXED_DIAGNOSTIC_FRAME_REQUIRED")
    if (
        type(value.get("remoteStateWrites")) is not int
        or value["remoteStateWrites"] != 0
    ):
        raise Refused("REMOTE_MUTATION_EVIDENCE_REFUSED")
    if (
        value.get("automaticRetry") is not False
        or value.get("oldPreflightReused") is not False
    ):
        raise Refused("NON_DIAGNOSTIC_OPERATION_REFUSED")
    nodes = 0

    def visit(item, depth=0):
        nonlocal nodes
        nodes += 1
        if nodes > 4096 or depth > 16:
            raise Refused("DIAGNOSTIC_PROJECTION_BUDGET_EXCEEDED")
        if isinstance(item, dict):
            for key, child in item.items():
                if key not in PUBLIC_KEYS:
                    raise Refused("UNREVIEWED_DIAGNOSTIC_FIELD_REFUSED")
                if key in FALSE_CONTROLS and child is not False:
                    raise Refused("SENSITIVE_OR_MUTATING_DIAGNOSTIC_CONTROL_REFUSED")
                if key in TRUE_CONTROLS and child is not True:
                    raise Refused("TLS_VERIFICATION_OR_PUBLIC_CERT_CONTRACT_REFUSED")
                if key == "queryAttempts" and (
                    type(child) is not int or child not in {0, 1}
                ):
                    raise Refused("SINGLE_READONLY_QUERY_BUDGET_EXCEEDED")
                if key == "maximumHandshakes" and (
                    type(child) is not int or child != 3
                ):
                    raise Refused("THREE_SITE_TLS_BUDGET_CHANGED")
                visit(child, depth + 1)
        elif isinstance(item, list):
            if len(item) > 128:
                raise Refused("DIAGNOSTIC_LIST_BUDGET_EXCEEDED")
            for child in item:
                visit(child, depth + 1)
        elif isinstance(item, str):
            if len(item) > 4096 or "-----BEGIN" in item:
                raise Refused("RAW_CERTIFICATE_OR_PRIVATE_MATERIAL_REFUSED")
        elif isinstance(item, float):
            if not math.isfinite(item):
                raise Refused("NONFINITE_DIAGNOSTIC_VALUE_REFUSED")
        elif item is not None and not isinstance(item, (bool, int)):
            raise Refused("INVALID_DIAGNOSTIC_VALUE")

    visit(value)
    public_bytes(canonical(value))  # Supplementary JWT/private-key detection.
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
        "LensFlow service diagnostic. Enter the server password in this console once if requested. Native SSH handles input without echo; do not send it in chat.",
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
    except Refused as exc:
        print("DIAGNOSTIC_REFUSED: " + str(exc), flush=True)
        raise SystemExit(2) from None
