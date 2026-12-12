"""Create and seal an offline post-rollback baseline; never collect remote state."""

import argparse
import hashlib
import json
from datetime import datetime, timezone

from scripts.staging_recovery.audit_frozen_evidence import audit, check_manifest
from scripts.staging_recovery.common import BASE, ROOT, Refused, load, public_path

from .assess_staging_placement import assess as placement
from .audit_rollback_scope import audit as rollback
from .common import OUT, SCAN_SKIP, snapshot, write_new
from .compare_pre_post_rollback import authorization_status, compare
from .verify_source_lineage import verify


def inherited():
    old = audit(ROOT)
    r1 = check_manifest(
        ROOT, load(ROOT, "docs/staging-recovery/evidence/evidence-sha256.json")["files"]
    )
    r2 = check_manifest(
        ROOT, load(ROOT, "docs/staging-recovery-r2/evidence/evidence-sha256.json")["files"]
    )
    return {"ok": old["ok"] and r1["ok"] and r2["ok"], "S1": old, "S1R": r1, "S1R2": r2}


def prepare():
    evidence = inherited()
    if not evidence["ok"]:
        raise Refused("FROZEN_EVIDENCE_MISMATCH")
    lineage = verify(ROOT)
    if not lineage["ok"]:
        raise Refused("LOCAL_SOURCE_DRIFT_DETECTED")
    write_new(ROOT, OUT + "/inherited-evidence-audit.json", evidence)
    write_new(ROOT, OUT + "/source-lineage.json", lineage)
    write_new(
        ROOT,
        OUT + "/rollback-scope.json",
        {
            **rollback({"userReportedRollback": True}),
            "factSource": "User S1-RB statement: rollback to before Codex Staging deployment",
            "rollbackType": None,
            "snapshotId": None,
            "snapshotCreatedAt": None,
            "rollbackExecutedAt": None,
            "includedDisks": None,
            "excludedDisks": None,
            "postRollbackInstanceIdentity": None,
            "dataPreservation": "NOT_VERIFIED",
        },
    )
    write_new(
        ROOT,
        OUT + "/authorization-status.json",
        {
            **authorization_status({}),
            "sshConnections": 0,
            "consoleAccesses": 0,
            "remoteRequests": 0,
            "remoteCommands": 0,
            "remoteWriteOperations": 0,
            "level2": "NOT_AUTHORIZED",
            "level3": "NOT_AUTHORIZED",
        },
    )
    absent = {
        "execution": "NOT_EXECUTED",
        "status": "NOT_EXECUTED_REMOTE_AUTHORIZATION_REQUIRED",
        "source": None,
        "collectedAt": None,
        "liveVerification": False,
    }
    write_new(
        ROOT,
        OUT + "/post-rollback-host.json",
        {
            **absent,
            "baseline": "REMOTE_BASELINE_NOT_VERIFIED",
            "actual": None,
            "hostKey": None,
            "oldIdentityReused": False,
            "oldResourceSnapshotReused": False,
        },
    )
    write_new(
        ROOT,
        OUT + "/existing-services.json",
        {
            **absent,
            "services": {name: "NOT_VERIFIED" for name in ("website", "mysql", "mail", "ssh")},
            "userHealthConfirmation": None,
            "technicalObservations": None,
        },
    )
    write_new(
        ROOT,
        OUT + "/residual-resources.json",
        {
            **absent,
            "residueStatus": "ROLLBACK_RESIDUE_UNKNOWN",
            "observations": None,
            "legacyDirectoryLocatorOnly": BASE,
            "globalAbsenceProven": False,
            "cleanupNeed": "NOT_VERIFIED",
            "cleanupAuthorized": False,
        },
    )
    write_new(
        ROOT,
        OUT + "/database-status.json",
        {
            **absent,
            "actualDatabaseIdentity": None,
            "WAL": "NOT_VERIFIED",
            "dataConsistency": "NOT_VERIFIED",
            "actualDataLoss": "NOT_VERIFIED",
            "backupPresent": None,
            "queriesExecuted": 0,
            "restoreAllowed": False,
            "migrationAllowed": False,
            "historicalOIDReusedAsProof": False,
        },
    )
    write_new(
        ROOT,
        OUT + "/resource-budget.json",
        {
            **compare({}),
            "resourceStatus": "RESOURCE_BASELINE_REQUIRED",
            "currentHostMeasurements": None,
            "sharedDeploymentAllowed": False,
        },
    )
    write_new(ROOT, OUT + "/architecture-decision.json", placement({}))
    policy = load(ROOT, "deploy/staging-rollback/placement-policy.json")
    write_new(
        ROOT,
        OUT + "/build-separation-policy.json",
        {
            "policy": policy,
            "executed": False,
            "status": "REVIEW_ONLY_NOT_A_RUNTIME_CONFIG",
        },
    )
    return {
        "status": "LOCAL_PREPARATION_COMPLETED",
        "nextAction": "LOCAL_STAGING_ONLY",
        "remoteBaseline": "REMOTE_BASELINE_NOT_VERIFIED",
        "deploymentAuthorized": False,
    }


def seal():
    if not inherited()["ok"] or not verify(ROOT)["ok"]:
        raise Refused("INHERITED_SOURCE_OR_EVIDENCE_MISMATCH")
    before = load(ROOT, OUT + "/workspace-before.json")
    if (
        before["scanPolicy"] != "S1_RB_PUBLIC_SOURCE_V1"
        or set(before["excludedDirectories"]) != SCAN_SKIP
    ):
        raise Refused("WORKSPACE_SCAN_POLICY_MISMATCH")
    after = [
        snapshot(ROOT),
        snapshot(ROOT.parent / "LensFlow-Wechat"),
        snapshot(ROOT.parent / "LensFlow-HarmonyOS"),
    ]
    protected, differences, existing, violations = [], [], [], []
    git_unchanged = True
    for index, (old, new) in enumerate(zip(before["roots"], after, strict=True)):
        old_files = {item["file"]: item["sha256"] for item in old["files"]}
        new_files = {item["file"]: item["sha256"] for item in new["files"]}
        changed = sorted(
            name
            for name in old_files.keys() | new_files.keys()
            if old_files.get(name) != new_files.get(name)
        )
        same_git = all(
            old[key] == new[key]
            for key in ("gitRoot", "commonDir", "head", "branch", "tracked", "worktrees")
        )
        git_unchanged = git_unchanged and same_git
        if index:
            same = not changed and same_git and old["status"] == new["status"]
            protected.append(
                {
                    "root": new["root"],
                    "ok": same,
                    "changedFiles": changed,
                    "gitUnchanged": same_git and old["status"] == new["status"],
                }
            )
            if not same:
                violations.append("READONLY_WORKSPACE_CHANGED")
        else:
            differences = changed
            existing = [name for name in changed if name in old_files]
            violations.extend(
                name
                for name in changed
                if not name.startswith(
                    (
                        "scripts/staging_rollback/",
                        "docs/staging-rollback/",
                        "deploy/staging-rollback/",
                    )
                )
            )
    if not git_unchanged:
        violations.append("GIT_IDENTITY_CHANGED")
    generated = [
        OUT + "/" + name
        for name in (
            "workspace-after.json",
            "protected-roots.json",
            "changed-files.json",
            "evidence-sha256.json",
        )
    ]
    write_new(
        ROOT,
        OUT + "/workspace-after.json",
        {
            "scanPolicy": before["scanPolicy"],
            "excludedDirectories": sorted(SCAN_SKIP),
            "roots": after,
        },
    )
    write_new(
        ROOT,
        OUT + "/protected-roots.json",
        {
            "ok": not violations and not existing,
            "roots": protected,
            "violations": violations,
            "gitIdentitiesUnchanged": git_unchanged,
            "historicalEvidenceUnchanged": True,
        },
    )
    write_new(
        ROOT,
        OUT + "/changed-files.json",
        {
            "filesAtSnapshot": differences,
            "generatedAfterSnapshot": generated,
            "existingFilesModified": existing,
            "backendBusinessRulesChanged": False,
        },
    )
    if violations or existing:
        raise Refused("WORKSPACE_SCOPE_VIOLATION")
    entries = []
    for directory in (
        "scripts/staging_rollback",
        "docs/staging-rollback",
        "deploy/staging-rollback",
    ):
        for path in sorted((ROOT / directory).rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            relative = path.relative_to(ROOT).as_posix()
            public_path(ROOT, relative)
            entries.append(
                {
                    "file": relative,
                    "bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
            )
    write_new(
        ROOT,
        OUT + "/evidence-sha256.json",
        {
            "recordedAt": datetime.now(timezone.utc).isoformat(),
            "status": "FROZEN_RB_LOCAL_ONLY",
            "files": entries,
            "excludes": [OUT + "/evidence-sha256.json"],
        },
    )
    return {
        "status": "LOCAL_PREPARATION_COMPLETED",
        "manifestEntries": len(entries),
        "scopeViolations": 0,
        "nextAction": "LOCAL_STAGING_ONLY",
        "remoteOperations": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["prepare", "seal"])
    args = parser.parse_args()
    try:
        print(json.dumps(prepare() if args.phase == "prepare" else seal()))
        return 0
    except Exception as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "reason": str(exc) if isinstance(exc, Refused) else "INVALID_LOCAL_EVIDENCE",
                }
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
