"""One fresh pinned connection for backup + independent-copy f3 schema rehearsal.

No source migration, service replacement, provider call or admin role change.
The default strict acceptance function is explicitly called schema_only=True;
its result cannot authorize a production cutover.
"""

import argparse
import base64
import getpass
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

SOURCES = {
    "GUARD": ROOT / "deploy/cloud-release/remote_build.py",
    "PG": ROOT / "deploy/cloud-release/pg_rehearsal.py",
    "RUNNER": ROOT / "deploy/cloud-release/remote_pg.py",
}
SCOPE = ROOT / "deploy/cloud-release/PG_REHEARSAL_SCOPE.md"
TIMEOUT = 900
PREFIX = b"CLOUD_PG_RESULT "


def path_bound(value):
    result = Path(value).resolve()
    root = (ROOT / "docs/handoff/cloud-release-evidence").resolve()
    require(result.is_relative_to(root) and result != root, "PG_EVIDENCE_BOUNDARY")
    return result


def bindings():
    return {
        str(p.relative_to(ROOT)).replace("\\", "/"): digest(p)
        for p in (
            *SOURCES.values(),
            SCOPE,
            Path(__file__),
            ROOT / "scripts/cloud_release/preflight.py",
        )
    }


def remote_command(plan):
    source = "import sys,types\n"
    for name, path in SOURCES.items():
        body = path.read_text(encoding="utf-8")
        compile(body, str(path), "exec")
        source += (
            name
            + "=types.ModuleType("
            + repr("lf_cloud_" + name)
            + ");"
            + "sys.modules["
            + name
            + ".__name__]="
            + name
            + "\n"
            + "exec("
            + repr(body)
            + ","
            + name
            + ".__dict__)\n"
        )
    source += (
        "RUNNER.GUARD=GUARD;RUNNER.PG=PG;RUNNER.main(" + repr(plan["remote"]) + ")\n"
    )
    encoded = base64.b64encode(zlib.compress(source.encode(), 9)).decode()
    command = (
        "/usr/bin/python3 -c \"import base64,zlib;exec(zlib.decompress(base64.b64decode('"
        + encoded
        + "')))\""
    )
    require(len(command) <= 32700, "PG_REMOTE_COMMAND_BUDGET")
    return command


def prepare(out, *, resume=False):
    require(not out.exists(), "PG_EVIDENCE_ALREADY_EXISTS")
    build_path = ROOT / "docs/handoff/cloud-release-evidence/build-02/result.json"
    guard_path = ROOT / "docs/handoff/cloud-release-evidence/build-02/plan.json"
    build = json.loads(build_path.read_text())
    previous = json.loads(guard_path.read_text())
    baseline_path = (
        ROOT / "docs/handoff/cloud-release-evidence/preflight-01/result.json"
    )
    require(
        digest(baseline_path) == previous["baselineSHA256"],
        "PG_PREFLIGHT_BASELINE_CHANGED",
    )
    baseline = json.loads(baseline_path.read_text())
    require(
        build["status"] == "REMOTE_API_IMAGE_BUILT_NOT_DEPLOYED"
        and build["sourceRuntimeVerified"] is True,
        "BUILT_FROZEN_API_REQUIRED",
    )
    nonce = secrets.token_hex(8)
    marker = secrets.token_hex(16)
    remote = {
        "imageID": build["imageID"],
        "sourceSHA256": build["sourceSHA256"],
        "directory": previous["remote"]["directory"],
        "hostGuard": previous["remote"],
        "nonce": nonce,
        "adminRole": "lensflow_s1_de6826c95049bd23_admin",
        "isolatedNetwork": "lensflow_s1_de6826c95049bd23_isolated",
    }
    remote["isolatedNetworkID"] = next(
        row["id"]
        for row in baseline["sections"]["resources"]["network"]["items"]
        if row["name"] == remote["isolatedNetwork"]
    )
    remote["resourceOwner"] = baseline["sections"]["containers"]["project"]["db"][
        "owner"
    ]
    release = "/opt/lensflow-staging-v3/releases/" + remote["directory"]
    remote["pgPlan"] = {
        "source_database": "lensflow_s1_de6826c95049bd23_app",
        "restore_database": "lf_cr_restore_" + nonce,
        "app_role": "lensflow_s1_de6826c95049bd23_app",
        "owner_marker": marker,
        "image_id": build["imageID"],
        "source_sha256": build["sourceSHA256"],
        "private_release_root": release,
        "backup_path": release + "/private-backup/pg-" + nonce + "/source.dump",
    }
    if resume:
        old_dir = ROOT / "docs/handoff/cloud-release-evidence/pg-rehearsal-01"
        origin = json.loads((old_dir / "plan.json").read_text())
        receipt = json.loads((old_dir / "result.json").read_text())
        require(
            receipt.get("reason") == "RESTORED_SCHEMA_DIFFERS_INDEXES"
            and receipt.get("originalServicesVerified") is True
            and receipt.get("stages", {}).get("restoreCompleted") is True,
            "EXACT_PREVIOUS_RESTORE_REQUIRED",
        )
        remote = origin["remote"]
        remote["resumeExistingCopy"] = True
        remote["expectedBackup"] = receipt["stages"]["backup"]
    plan = {
        "schemaVersion": 1,
        "operation": "PG_RESTORE_SCHEMA_ONLY",
        "sshHost": HOST,
        "hostKey": HOST_KEY,
        "maxConnections": 1,
        "maxAuthentications": 1,
        "automaticRetry": False,
        "timeoutSeconds": TIMEOUT,
        "sourceDatabaseMigration": False,
        "serviceReplacement": False,
        "bindings": bindings(),
        "buildReceiptSHA256": digest(build_path),
        "buildPlanSHA256": digest(guard_path),
        "remote": remote,
    }
    command = remote_command(plan)
    out.mkdir(parents=True)
    write_new(out / "plan.json", plan)
    frozen = out / "frozen"
    for name in plan["bindings"]:
        target = frozen / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write((ROOT / name).read_bytes())
    write_new(
        out / "grant.template.json",
        {
            "approved": False,
            "planSHA256": digest(out / "plan.json"),
            "issuedAt": "ABSOLUTE_UTC_REQUIRED",
            "expiresAt": "ABSOLUTE_UTC_REQUIRED",
            "userReference": "CURRENT_USER_PHASE_B_AUTHORIZATION_REQUIRED",
            "maxConnections": 1,
            "maxAuthentications": 1,
            "automaticRetry": False,
            "operation": "PG_RESTORE_SCHEMA_ONLY",
            "sourceDatabaseMigration": False,
        },
    )
    print(
        json.dumps(
            {
                "status": "PG_SCHEMA_REHEARSAL_PLAN_FROZEN",
                "planSHA256": digest(out / "plan.json"),
                "restoreDatabase": remote["pgPlan"]["restore_database"],
                "commandBytes": len(command),
            }
        )
    )


def load_bound(out):
    plan = json.loads((out / "plan.json").read_text())
    require(plan.get("bindings") == bindings(), "PG_FROZEN_TOOL_CHANGED")
    require(
        plan.get("operation") == "PG_RESTORE_SCHEMA_ONLY"
        and plan.get("sourceDatabaseMigration") is False
        and plan.get("serviceReplacement") is False
        and plan.get("maxConnections") == 1
        and plan.get("maxAuthentications") == 1
        and plan.get("automaticRetry") is False
        and plan.get("timeoutSeconds") == TIMEOUT
        and plan.get("sshHost") == HOST
        and plan.get("hostKey") == HOST_KEY,
        "PG_PLAN_SCOPE_CHANGED",
    )
    require(
        digest(ROOT / "docs/handoff/cloud-release-evidence/build-02/result.json")
        == plan["buildReceiptSHA256"]
        and digest(ROOT / "docs/handoff/cloud-release-evidence/build-02/plan.json")
        == plan["buildPlanSHA256"],
        "PG_BUILD_IDENTITY_CHANGED",
    )
    grant = json.loads((out / "grant.json").read_text())
    require(
        grant.get("approved") is True
        and grant.get("planSHA256") == digest(out / "plan.json")
        and grant.get("operation") == "PG_RESTORE_SCHEMA_ONLY"
        and grant.get("sourceDatabaseMigration") is False
        and grant.get("maxConnections") == 1
        and grant.get("maxAuthentications") == 1
        and grant.get("automaticRetry") is False,
        "FRESH_PG_REHEARSAL_AUTHORIZATION_REQUIRED",
    )
    start, end, now = utc(grant["issuedAt"]), utc(grant["expiresAt"]), datetime.now(UTC)
    require(
        0 < (end - start).total_seconds() <= 14400
        and start <= now < end
        and (end - now).total_seconds() >= TIMEOUT + 30,
        "PG_REHEARSAL_WINDOW_INVALID",
    )
    reference = grant.get("userReference", "")
    require(
        len(reference) >= 16 and "REQUIRED" not in reference,
        "CURRENT_PG_TASK_REFERENCE_REQUIRED",
    )
    return plan


def parse(raw):
    require(len(raw) <= 512 * 1024, "PG_RESULT_BUDGET")
    frames = [
        line[len(PREFIX) :] for line in raw.splitlines() if line.startswith(PREFIX)
    ]
    require(len(frames) == 1, "PG_RESULT_MISSING_OR_AMBIGUOUS")
    value = json.loads(frames[0])
    require(
        value.get("sourceMigrated") is False
        and value.get("servicesReplaced") is False
        and value.get("releaseReady") is False,
        "PG_RESULT_SCOPE_CHANGED",
    )
    require(
        value.get("status")
        in {"NOT_VERIFIED", "SCHEMA_RESTORE_VERIFIED_ADMIN_ACCESS_NOT_VERIFIED"},
        "PG_SCHEMA_ONLY_RESULT_REQUIRED",
    )
    if value["status"] != "NOT_VERIFIED":
        require(
            value.get("source_migrated") is False
            and value.get("release_ready") is False
            and value.get("administrator_access_verified") is False,
            "PG_SCHEMA_IS_NOT_RELEASE_READY",
        )

    def public(item):
        if isinstance(item, dict):
            return all(
                k.casefold()
                not in {
                    "password",
                    "env",
                    "db_pg_password",
                    "code",
                    "phone",
                    "email",
                    "openid",
                    "token",
                }
                and public(v)
                for k, v in item.items()
            )
        if isinstance(item, list):
            return all(public(v) for v in item)
        if isinstance(item, str):
            return (
                re.search(r"(?<![A-Za-z0-9])(?:\+86)?1[3-9]\d{9}(?![A-Za-z0-9])", item)
                is None
            )
        return True

    require(public(value), "PG_RESULT_PRIVATE_FIELD_REJECTED")
    return value


def execute(out):
    plan = load_bound(out)
    require(
        not (out / "connection-start.json").exists(), "CONSUMED_PG_CONNECTION_NO_RETRY"
    )
    require(sys.stdin.isatty(), "NATIVE_PASSWORD_TTY_REQUIRED")
    import paramiko

    command = remote_command(plan)
    password = getpass.getpass(
        "Cloud PG restore-copy rehearsal: root SSH password once (not echoed/saved): "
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
    sock = transport = timer = channel = None
    started = time.monotonic()
    result = {
        "status": "NOT_VERIFIED",
        "sourceMigrated": False,
        "servicesReplaced": False,
        "releaseReady": False,
    }

    def close():
        if transport is not None:
            transport.close()
        if sock is not None:
            sock.close()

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
        require(transport.is_authenticated(), "PG_REHEARSAL_AUTHENTICATION_FAILED")
        channel = transport.open_session(timeout=10)
        channel.set_combine_stderr(False)
        channel.exec_command(command)
        channel.shutdown_write()
        raw = bytearray()
        while time.monotonic() - started < TIMEOUT:
            if channel.recv_ready():
                raw.extend(channel.recv(65536))
            require(len(raw) <= 512 * 1024, "PG_RESULT_BUDGET")
            if channel.recv_stderr_ready():
                channel.recv_stderr(65536)
            if channel.exit_status_ready() and not channel.recv_ready():
                break
            time.sleep(0.02)
        else:
            raise RuntimeError("PG_CLIENT_TIMEOUT_NO_RECONNECT")
        code = channel.recv_exit_status()
        result = parse(bytes(raw))
        require(code == 0, "REMOTE_PG_PROGRAM_EXIT")
    except Exception as error:  # noqa: BLE001 - private SSH/SQL errors must stay redacted.
        message = str(error)
        result.update(
            reason=message
            if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", message)
            else type(error).__name__
        )
    finally:
        password = None
        if channel is not None:
            with suppress(Exception):
                channel.close()
        with suppress(Exception):
            close()
        if timer is not None:
            timer.cancel()
        result.update(
            connectionClosed=True,
            seconds=round(time.monotonic() - started, 3),
            completedAt=datetime.now(UTC).isoformat(),
            planSHA256=digest(out / "plan.json"),
        )
        write_new(out / "result.json", result)
    print(json.dumps({k: result[k] for k in ("status", "connectionClosed", "seconds")}))
    return (
        0
        if result["status"] == "SCHEMA_RESTORE_VERIFIED_ADMIN_ACCESS_NOT_VERIFIED"
        else 2
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "prepare-resume", "execute"])
    parser.add_argument(
        "--out",
        default=str(ROOT / "docs/handoff/cloud-release-evidence/pg-rehearsal-01"),
    )
    args = parser.parse_args()
    out = path_bound(args.out)
    if args.action in {"prepare", "prepare-resume"}:
        prepare(out, resume=args.action == "prepare-resume")
        return 0
    return execute(out)


if __name__ == "__main__":
    raise SystemExit(main())
