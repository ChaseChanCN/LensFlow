"""Fresh one-shot SSH to upload/build only a frozen application image.

prepare is local-only. The new grant is bound to current task authorization,
source/tool/scope hashes and a fresh absolute UTC window. Never reuse old grants.
"""

import argparse
import base64
import getpass
import hashlib
import json
import re
import secrets
import socket
import sys
import threading
import time
import zlib
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from scripts.cloud_release.preflight import (
    HOST,
    HOST_KEY,
    ROOT,
    digest,
    pinned_key,
    require,
    utc,
    write_new,
)

PROGRAM = ROOT / "deploy/cloud-release/remote_build.py"
SCOPE = ROOT / "deploy/cloud-release/BUILD_SCOPE.md"
PREFIX = b"CLOUD_BUILD_RESULT "
TIMEOUT = 900


def output_path(value):
    path = Path(value).resolve()
    root = (ROOT / "docs/handoff/cloud-release-evidence").resolve()
    require(path.is_relative_to(root) and path != root, "BUILD_EVIDENCE_BOUNDARY")
    return path


def api_folder(value):
    path = Path(value).resolve()
    root = (ROOT / "artifacts/cloud-release/api").resolve()
    require(path.is_relative_to(root) and path != root, "API_ARTIFACT_BOUNDARY")
    report = json.loads((path / "release.json").read_text())
    require(
        report["status"] == "API_CONTEXT_VERIFIED_NOT_BUILT",
        "API_ARTIFACT_NOT_VERIFIED",
    )
    require(
        digest(path / "context.tar") == report["contextSHA256"]
        and (path / "context.tar").stat().st_size == report["contextBytes"],
        "API_CONTEXT_CHANGED",
    )
    return path, report


def bindings():
    return {
        str(p.relative_to(ROOT)).replace("\\", "/"): digest(p)
        for p in (
            Path(__file__),
            PROGRAM,
            SCOPE,
            ROOT / "scripts/cloud_release/preflight.py",
        )
    }


def command(plan, action):
    require(action in {"initialize", "build"}, "UNKNOWN_BUILD_ACTION")
    source = PROGRAM.read_text(encoding="utf-8")
    source += "\nmain(" + repr(plan["remote"]) + "," + repr(action) + ")\n"
    compile(source, "cloud-build-frozen", "exec")
    value = base64.b64encode(zlib.compress(source.encode())).decode()
    result = (
        "/usr/bin/python3 -c \"import base64,zlib;exec(zlib.decompress(base64.b64decode('"
        + value
        + "')))\""
    )
    require(len(result) <= 32700, "REMOTE_BUILD_COMMAND_BUDGET")
    return result


def prepare(artifact, out):
    out = output_path(out)
    require(not out.exists(), "BUILD_EVIDENCE_ALREADY_EXISTS")
    artifact, report = api_folder(artifact)
    baseline_path = (
        ROOT / "docs/handoff/cloud-release-evidence/preflight-01/result.json"
    )
    baseline = json.loads(baseline_path.read_text())
    require(baseline["status"] == "READONLY_VERIFIED", "FRESH_PREFLIGHT_REQUIRED")
    sections = baseline["sections"]
    services = sections["containers"]["project"]
    inputs = json.dumps(
        report["inputs"], sort_keys=True, separators=(",", ":")
    ).encode()
    nonce = secrets.token_hex(4)
    remote = {
        k: report[k]
        for k in (
            "baseImageID",
            "sourceSHA256",
            "operatorSHA256",
            "releaseSHA256",
            "contextSHA256",
            "contextBytes",
        )
    }
    remote.update(
        host=sections["hostAfter"]["hostname"],
        engineID=sections["engine"]["id"],
        containerIDs={k: v["id"] for k, v in services.items()},
        imageIDs={k: v["imageID"] for k, v in services.items()},
        units=sections["hostAfter"]["units"],
        tcpListeners=sections["hostAfter"]["tcpListeners"],
        directory="cloud-" + report["sourceSHA256"][:12] + "-" + nonce,
        inputsSHA256=hashlib.sha256(inputs).hexdigest(),
    )
    plan = {
        "schemaVersion": 1,
        "operation": "BUILD_API_ONLY",
        "sshHost": HOST,
        "hostKey": HOST_KEY,
        "maxConnections": 1,
        "maxAuthentications": 1,
        "automaticRetry": False,
        "timeoutSeconds": TIMEOUT,
        "bindings": bindings(),
        "scopeSHA256": digest(SCOPE),
        "artifact": str(artifact.relative_to(ROOT)).replace("\\", "/"),
        "artifactReceiptSHA256": digest(artifact / "release.json"),
        "baselineSHA256": digest(baseline_path),
        "remote": remote,
    }
    command(plan, "initialize")
    command(plan, "build")
    out.mkdir(parents=True)
    write_new(out / "plan.json", plan)
    with (out / "build-inputs.json").open("xb") as stream:
        stream.write(inputs)
    write_new(
        out / "grant.template.json",
        {
            "approved": False,
            "planSHA256": digest(out / "plan.json"),
            "issuedAt": "ABSOLUTE_UTC_REQUIRED",
            "expiresAt": "ABSOLUTE_UTC_REQUIRED",
            "userReference": "CURRENT_USER_CLOUD_RELEASE_AUTHORIZATION_REQUIRED",
            "maxConnections": 1,
            "maxAuthentications": 1,
            "automaticRetry": False,
            "operation": "BUILD_API_ONLY",
        },
    )
    print(
        json.dumps(
            {
                "status": "LOCAL_BUILD_PLAN_FROZEN",
                "evidence": str(out),
                "planSHA256": digest(out / "plan.json"),
                "remoteDirectory": remote["directory"],
            }
        )
    )


def load_bound(out):
    plan = json.loads((out / "plan.json").read_text())
    require(
        plan.get("bindings") == bindings() and plan.get("scopeSHA256") == digest(SCOPE),
        "BUILD_TOOL_OR_SCOPE_CHANGED",
    )
    require(
        plan.get("sshHost") == HOST
        and plan.get("hostKey") == HOST_KEY
        and plan.get("operation") == "BUILD_API_ONLY"
        and plan.get("maxConnections") == 1
        and plan.get("maxAuthentications") == 1
        and plan.get("automaticRetry") is False
        and plan.get("timeoutSeconds") == TIMEOUT,
        "BUILD_PLAN_BOUNDARY_CHANGED",
    )
    artifact, report = api_folder(ROOT / plan["artifact"])
    require(
        digest(artifact / "release.json") == plan["artifactReceiptSHA256"]
        and report["contextSHA256"] == plan["remote"]["contextSHA256"]
        and digest(out / "build-inputs.json") == plan["remote"]["inputsSHA256"],
        "BUILD_ARTIFACT_BINDING_CHANGED",
    )
    require(
        digest(ROOT / "docs/handoff/cloud-release-evidence/preflight-01/result.json")
        == plan["baselineSHA256"],
        "BUILD_PREFLIGHT_CHANGED",
    )
    grant = json.loads((out / "grant.json").read_text())
    require(
        grant.get("approved") is True
        and grant.get("planSHA256") == digest(out / "plan.json")
        and grant.get("operation") == "BUILD_API_ONLY"
        and grant.get("maxConnections") == 1
        and grant.get("maxAuthentications") == 1
        and grant.get("automaticRetry") is False,
        "FRESH_BUILD_AUTHORIZATION_REQUIRED",
    )
    start, end, now = utc(grant["issuedAt"]), utc(grant["expiresAt"]), datetime.now(UTC)
    require(
        0 < (end - start).total_seconds() <= 14400
        and start <= now < end
        and (end - now).total_seconds() >= TIMEOUT + 15,
        "BUILD_AUTHORIZATION_WINDOW",
    )
    reference = grant.get("userReference", "")
    require(
        len(reference) >= 16 and "REQUIRED" not in reference,
        "CURRENT_TASK_REFERENCE_REQUIRED",
    )
    return plan, artifact


def parse(raw):
    require(len(raw) <= 128 * 1024, "BUILD_RESULT_BUDGET")
    frames = [
        line[len(PREFIX) :] for line in raw.splitlines() if line.startswith(PREFIX)
    ]
    require(len(frames) == 1, "BUILD_RESULT_MISSING_OR_AMBIGUOUS")
    value = json.loads(frames[0])
    require(
        value.get("servicesReplaced") is False
        and value.get("databaseTouched") is False,
        "BUILD_ONLY_RESULT_BOUNDARY",
    )
    require(
        set(value)
        <= {
            "status",
            "reason",
            "seconds",
            "servicesReplaced",
            "databaseTouched",
            "imageID",
            "imageTag",
            "baseImageID",
            "sourceSHA256",
            "operatorSHA256",
            "releaseDirectory",
            "sourceRuntimeVerified",
        },
        "BUILD_RESULT_FIELD_NOT_ALLOWED",
    )
    require(
        value.get("status")
        in {
            "NOT_VERIFIED",
            "OWNED_BUILD_DIRECTORY_CREATED",
            "REMOTE_API_IMAGE_BUILT_NOT_DEPLOYED",
        },
        "BUILD_RESULT_STATUS",
    )
    if "reason" in value:
        require(
            isinstance(value["reason"], str)
            and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,100}", value["reason"]),
            "BUILD_REASON_NOT_SANITIZED",
        )
    for key in ("sourceSHA256", "operatorSHA256"):
        if key in value:
            require(re.fullmatch(r"[a-f0-9]{64}", value[key]), "BUILD_RESULT_SHA")
    for key in ("imageID", "baseImageID"):
        if key in value:
            require(
                re.fullmatch(r"sha256:[a-f0-9]{64}", value[key]), "BUILD_RESULT_IMAGE"
            )
    return value


def upload_new(sftp, local, remote):
    # Paramiko x adds O_EXCL but does not add WRITE. wx is required; x alone
    # silently creates a non-writable handle on the installed implementation.
    with local.open("rb") as source, sftp.open(remote, "wx") as target:
        target.set_pipelined(False)
        while block := source.read(65536):
            target.write(block)
    sftp.chmod(remote, 0o600)


def execute(out):
    plan, artifact = load_bound(out)
    require(
        not (out / "connection-start.json").exists(),
        "CONSUMED_BUILD_CONNECTION_NO_RETRY",
    )
    require(sys.stdin.isatty(), "NATIVE_PASSWORD_TTY_REQUIRED")
    import paramiko

    password = getpass.getpass(
        "Cloud API build: root SSH password once (not echoed or saved): "
    )
    require(bool(password), "EMPTY_PASSWORD_NO_CONNECTION")
    load_bound(out)
    write_new(
        out / "connection-start.json",
        {
            "startedAt": datetime.now(UTC).isoformat(),
            "planSHA256": digest(out / "plan.json"),
            "grantSHA256": digest(out / "grant.json"),
            "maxConnections": 1,
            "maxAuthentications": 1,
            "automaticRetry": False,
        },
    )
    sock = transport = timer = sftp = None
    started = time.monotonic()
    report = {
        "status": "NOT_VERIFIED",
        "servicesReplaced": False,
        "databaseTouched": False,
    }

    def close():
        if transport is not None:
            transport.close()
        if sock is not None:
            sock.close()

    def remote(action):
        channel = transport.open_session(timeout=10)
        channel.set_combine_stderr(False)
        channel.exec_command(command(plan, action))
        channel.shutdown_write()
        raw = bytearray()
        while time.monotonic() - started < TIMEOUT:
            if channel.recv_ready():
                raw.extend(channel.recv(65536))
            require(len(raw) <= 128 * 1024, "BUILD_RESULT_BUDGET")
            if channel.recv_stderr_ready():
                channel.recv_stderr(65536)
            if channel.exit_status_ready() and not channel.recv_ready():
                break
            time.sleep(0.02)
        else:
            raise RuntimeError("CLIENT_BUILD_TIMEOUT_NO_RECONNECT")
        code = channel.recv_exit_status()
        channel.close()
        value = parse(bytes(raw))
        require(code == 0, "REMOTE_BUILD_PROGRAM_EXIT")
        write_new(out / (action + "-result.json"), value)
        require(
            value["status"]
            == (
                "OWNED_BUILD_DIRECTORY_CREATED"
                if action == "initialize"
                else "REMOTE_API_IMAGE_BUILT_NOT_DEPLOYED"
            ),
            value.get("reason", "REMOTE_BUILD_FAILED"),
        )
        return value

    try:
        timer = threading.Timer(TIMEOUT, close)
        timer.daemon = True
        timer.start()
        sock = socket.create_connection((HOST, 22), timeout=10)
        transport = paramiko.Transport(sock)
        transport.get_security_options().key_types = ("ssh-ed25519",)
        transport.start_client(timeout=12)
        pinned_key(transport.get_remote_server_key())
        transport.auth_timeout = 20
        transport.auth_password("root", password, fallback=False)
        password = None
        require(transport.is_authenticated(), "BUILD_AUTHENTICATION_FAILED")
        remote("initialize")
        sftp = paramiko.SFTPClient.from_transport(transport)
        path = "/opt/lensflow-staging-v3/releases/" + plan["remote"]["directory"]
        for local, name in (
            (artifact / "context.tar", "context.tar"),
            (out / "build-inputs.json", "build-inputs.json"),
        ):
            upload_new(sftp, local, path + "/" + name)
        sftp.close()
        sftp = None
        report = remote("build")
    except Exception as error:  # noqa: BLE001 - never export transport/credential exceptions.
        code = str(error)
        report.update(
            reason=code
            if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", code)
            else type(error).__name__
        )
    finally:
        password = None
        if sftp is not None:
            with suppress(Exception):
                sftp.close()
        with suppress(Exception):
            close()
        if timer is not None:
            timer.cancel()
        report.update(
            connectionClosed=True,
            seconds=round(time.monotonic() - started, 3),
            completedAt=datetime.now(UTC).isoformat(),
            planSHA256=digest(out / "plan.json"),
        )
        write_new(out / "result.json", report)
    print(json.dumps({k: report[k] for k in ("status", "connectionClosed", "seconds")}))
    return 0 if report["status"] == "REMOTE_API_IMAGE_BUILT_NOT_DEPLOYED" else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "execute"])
    parser.add_argument("--artifact")
    parser.add_argument(
        "--out", default=str(ROOT / "docs/handoff/cloud-release-evidence/build-01")
    )
    args = parser.parse_args()
    out = output_path(args.out)
    if args.action == "prepare":
        require(bool(args.artifact), "API_ARTIFACT_ARGUMENT_REQUIRED")
        prepare(args.artifact, out)
        return 0
    return execute(out)


if __name__ == "__main__":
    raise SystemExit(main())
