"""Use the tested read-only transport unchanged with a fresh fixed schema scope."""

import argparse
import hashlib
import json
import re
import secrets
from pathlib import Path

from scripts.cloud_release import preflight as transport

ROOT = transport.ROOT
REMOTE = ROOT / "deploy/cloud-release/remote_index_diag.py"
SCOPE = ROOT / "deploy/cloud-release/INDEX_DIAGNOSTIC_SCOPE.md"
ORIGIN = ROOT / "docs/handoff/cloud-release-evidence/pg-rehearsal-01/plan.json"


def source(nonce):
    transport.require(re.fullmatch(r"[a-f0-9]{32}", nonce), "DIAGNOSTIC_NONCE")
    origin = json.loads(ORIGIN.read_text())["remote"]
    data = {
        "source": origin["pgPlan"]["source_database"],
        "restore": origin["pgPlan"]["restore_database"],
        "role": origin["pgPlan"]["app_role"],
        "comment": "lensflow-cloud-release:" + origin["pgPlan"]["owner_marker"],
        "dbCID": origin["hostGuard"]["containerIDs"]["db"],
        "dbImage": origin["hostGuard"]["imageIDs"]["db"],
    }
    result = (
        "PREFLIGHT_NONCE="
        + repr(nonce)
        + "\nPARAMS="
        + repr(data)
        + "\n"
        + REMOTE.read_text(encoding="utf-8")
    )
    compile(result, "cloud-readonly-index-diagnostic", "exec")
    return result


def install_scope():
    # Authentication/pin/budget/grant/transport logic are not overridden.
    transport.REMOTE = REMOTE
    transport.SCOPE = SCOPE
    transport.REMOTE_SECONDS = 60
    transport.source = source


def prepare(out):
    transport.require(not out.exists(), "INDEX_EVIDENCE_ALREADY_EXISTS")
    nonce = secrets.token_hex(16)
    body = source(nonce)
    transport.remote_command(body)
    bindings = {
        str(p.relative_to(ROOT)).replace("\\", "/"): transport.digest(p)
        for p in (Path(transport.__file__), REMOTE, SCOPE)
    }
    plan = {
        "schemaVersion": 1,
        "scopeSHA256": transport.digest(SCOPE),
        "bindings": bindings,
        "nonce": nonce,
        "remoteSourceSHA256": hashlib.sha256(body.encode()).hexdigest(),
        "ssh": {
            "host": transport.HOST,
            "port": 22,
            "user": "root",
            "hostKey": transport.HOST_KEY,
        },
        "maxSSHConnections": 1,
        "maxAuthentications": 1,
        "clientTimeoutSeconds": transport.CLIENT_SECONDS,
        "remoteTimeoutSeconds": 60,
        "automaticRetry": False,
        "remoteStateWrites": 0,
        "deploymentAuthorized": False,
        "wrapperSHA256": transport.digest(Path(__file__)),
        "originPlanSHA256": transport.digest(ORIGIN),
    }
    out.mkdir(parents=True)
    transport.write_new(out / "plan.json", plan)
    for path in (Path(__file__), Path(transport.__file__), REMOTE, SCOPE, ORIGIN):
        target = out / "frozen" / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(path.read_bytes())
    transport.write_new(
        out / "grant.template.json",
        {
            "approved": False,
            "planSHA256": transport.digest(out / "plan.json"),
            "scopeSHA256": transport.digest(SCOPE),
            "issuedAt": "ABSOLUTE_UTC_REQUIRED",
            "expiresAt": "ABSOLUTE_UTC_REQUIRED",
            "humanReference": "CURRENT_USER_READONLY_PHASE_B_DIAGNOSIS_REQUIRED",
            "maxSSHConnections": 1,
            "maxAuthentications": 1,
            "automaticRetry": False,
            "remoteStateWrites": 0,
            "deploymentAuthorized": False,
        },
    )
    print(
        json.dumps(
            {
                "status": "READONLY_INDEX_PLAN_FROZEN",
                "planSHA256": transport.digest(out / "plan.json"),
            }
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "execute"])
    parser.add_argument(
        "--out", default=str(ROOT / "docs/handoff/cloud-release-evidence/index-diag-01")
    )
    args = parser.parse_args()
    out = transport.evidence_path(args.out)
    install_scope()
    if args.action == "prepare":
        prepare(out)
        return 0
    plan = json.loads((out / "plan.json").read_text())
    transport.require(
        plan.get("wrapperSHA256") == transport.digest(Path(__file__))
        and plan.get("originPlanSHA256") == transport.digest(ORIGIN),
        "INDEX_FROZEN_WRAPPER_OR_TARGET_CHANGED",
    )
    return transport.execute(out)


if __name__ == "__main__":
    raise SystemExit(main())
