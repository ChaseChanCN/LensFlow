"""Create R2 local-only evidence templates and seal local scope. No remote collector."""

import argparse
import hashlib
import json
from datetime import datetime, timezone

from scripts.staging.workspace import snapshot

from ..analyze_resource_budget import analyze
from ..audit_frozen_evidence import audit, check_manifest
from ..common import CANDIDATE, DEPLOYED, NAMESPACE, ROOT, Refused, load, public_path
from .assess_incident_hypotheses import assess
from .authorization_scope import assess as authorization
from .common import OUT, write_new
from .project_remote_evidence import VERSION_C


def inherited():
    historical = audit(ROOT)
    s1r = check_manifest(
        ROOT, load(ROOT, "docs/staging-recovery/evidence/evidence-sha256.json")["files"]
    )
    candidate = load(ROOT, "docs/staging-recovery/evidence/s1r-candidate.json")
    prior = load(ROOT, "docs/staging-recovery/evidence/source-lineage.json")
    ok = (
        historical["ok"]
        and s1r["ok"]
        and candidate["sourceSHA"] == VERSION_C
        and prior["deployedBeforeReboot"]["sourceSHA"] == DEPLOYED
        and prior["laterS1Candidate"]["sourceSHA"] == CANDIDATE
    )
    return {
        "ok": ok,
        "status": "VERIFIED_HISTORICAL_EVIDENCE" if ok else "FROZEN_EVIDENCE_MISMATCH",
        "S1": historical,
        "S1R": s1r,
        "versionsMatched": ok,
    }


def prepare():
    verified = inherited()
    if not verified["ok"]:
        raise Refused("FROZEN_EVIDENCE_MISMATCH")
    required = sorted((ROOT / "docs/staging").glob("*.md"))
    required += sorted((ROOT / "docs/staging-recovery").glob("*.md"))
    if len(required) != 34:
        raise Refused("HISTORICAL_DOCUMENT_SET_CHANGED")
    write_new(
        ROOT,
        OUT + "/inherited-evidence-audit.json",
        {
            **verified,
            "documentsReviewed": [file.relative_to(ROOT).as_posix() for file in required],
            "S1RManifestSHA256": hashlib.sha256(
                (ROOT / "docs/staging-recovery/evidence/evidence-sha256.json").read_bytes()
            ).hexdigest(),
        },
    )
    write_new(
        ROOT,
        OUT + "/authorization-status.json",
        {
            **authorization({}),
            "actualLevel1Grants": [],
            "sshConnections": 0,
            "consoleAccesses": 0,
            "remoteRequests": 0,
            "remoteCommands": 0,
            "reasonSource": "S1-R2 prompt explicitly retains default LOCAL_ONLY; no separate grant",
            "level2": "NOT_AUTHORIZED",
            "level3": "NOT_AUTHORIZED",
        },
    )
    absent = {
        "execution": "NOT_EXECUTED",
        "status": "NOT_EXECUTED_REMOTE_FROZEN",
        "reason": "REMOTE_AUTHORIZATION_MISSING",
        "collectedAt": None,
        "source": None,
        "liveVerification": False,
    }
    write_new(
        ROOT,
        OUT + "/host-observations.json",
        {
            **absent,
            "current": None,
            "console": None,
            "historicalMetrics": "HISTORICAL_METRICS_UNAVAILABLE",
            "historicalReferenceOnly": {
                "totalMiB": 1613,
                "availableMiB": 590,
                "swapTotalMiB": 1024,
                "rootDiskGiBApprox": 40,
                "rootFreeGiBApprox": 7.6,
                "source": "docs/staging/evidence/server-initial-audit.json",
                "coverage": "SINGLE_PRE_INCIDENT_SNAPSHOT",
            },
        },
    )
    write_new(
        ROOT,
        OUT + "/existing-services.json",
        {
            **absent,
            "userObservation": "Prior forced reboot reported; no current health confirmation",
            "technicalObservations": {
                name: "NOT_VERIFIED" for name in ("website", "mail", "mysql", "ssh")
            },
            "serviceNamesAndApprovedHealthPaths": None,
        },
    )
    write_new(
        ROOT, OUT + "/incident-hypotheses.json", {**assess({}), "actualRemoteEvidenceCollected": 0}
    )
    write_new(
        ROOT,
        OUT + "/ssh-status.json",
        {
            **absent,
            "connectionAttempts": 0,
            "sessions": 0,
            "retryAllowed": False,
            "historicalTOFUPin": "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw",
            "independentHostKeyVerification": "NOT_VERIFIED",
            "currentBannerStatus": "NOT_VERIFIED",
        },
    )
    write_new(
        ROOT,
        OUT + "/docker-resources.json",
        {
            **absent,
            "daemon": None,
            "containers": None,
            "volumes": None,
            "expectedAuditName": NAMESPACE + "-pg16-audit-01",
            "actualAuditState": "NOT_VERIFIED",
            "exitCode": None,
            "oomKilled": None,
            "cleanupVerified": False,
        },
    )
    write_new(
        ROOT,
        OUT + "/postgres-readonly.json",
        {
            **absent,
            "queriesExecuted": 0,
            "currentIdentity": None,
            "expectedOnly": {
                "database": NAMESPACE + "_app",
                "owner": NAMESPACE + "_app",
                "oid": 16385,
                "revision": "c9d1e3f5a767",
            },
            "schema": "NOT_VERIFIED",
            "wal": "NOT_VERIFIED",
            "syntheticRecords": "NOT_VERIFIED",
            "dataIntegrity": "DATA_INTEGRITY_NOT_FULLY_VERIFIED",
        },
    )
    write_new(
        ROOT,
        OUT + "/running-version.json",
        {
            **absent,
            "current": "CURRENT_DEPLOYED_VERSION_UNKNOWN",
            "historicalA": {"sourceSHA": DEPLOYED, "status": "HISTORICAL_PRE_REBOOT_ONLY"},
            "localB": {"sourceSHA": CANDIDATE, "status": "LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED"},
            "localC": {
                "sourceSHA": VERSION_C,
                "algorithm": "S1R_CAPSULE_SOURCE_V1",
                "status": "LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED",
                "legacyLauncherCompatible": False,
            },
        },
    )
    resource = analyze(load(ROOT, "docs/staging-recovery/evidence/resource-input.json"))
    write_new(
        ROOT,
        OUT + "/resource-assessment.json",
        {
            **resource,
            "actualCurrentMeasurements": None,
            "recoverySafeToApprove": False,
            "baselineObservationStarted": False,
            "newLoadTestsRun": False,
        },
    )
    write_new(
        ROOT,
        OUT + "/stop-events.json",
        {
            "localGateStops": ["REMOTE_AUTHORIZATION_MISSING"],
            "observedRemoteStopEvents": [],
            "remoteStagesSkipped": list(range(1, 9)),
            "serverProcessesStopped": 0,
            "meaning": (
                "No remote observations; absence of observed events does not imply healthy host"
            ),
        },
    )
    write_new(
        ROOT,
        OUT + "/recovery-recommendations.json",
        {
            "outcome": "LOCAL_PREPARATION_COMPLETED",
            "nextLevel": "LEVEL1_READ_ONLY_DIAGNOSTICS",
            "nextLevelGranted": False,
            "readyForLevel2": False,
            "S1R3": "BLOCKED",
            "existingBusinessConfirmed": False,
            "currentHostSafeForReadOnly": "NOT_VERIFIED",
            "independentServer": (
                "CONDITIONAL_RECOMMENDATION_IF_MEASURED_SHARED_HOST_BUDGET_INSUFFICIENT"
            ),
            "remoteRecovery": "NOT_PERFORMED",
            "deployment": "NOT_AUTHORIZED",
            "https": "DEFERRED",
        },
    )
    return {
        "status": "LOCAL_PREPARATION_COMPLETED",
        "remoteOperations": 0,
        "S1HistoricalEntries": 165,
        "S1FreezeReferences": 5,
        "S1REntries": s1r_count(verified),
    }


def s1r_count(verified):
    return verified["S1R"]["entries"]


def seal():
    if not inherited()["ok"]:
        raise Refused("FROZEN_EVIDENCE_MISMATCH")
    before = load(ROOT, OUT + "/workspace-before.json")
    after = [
        snapshot(ROOT),
        snapshot(ROOT.parent / "LensFlow-Wechat"),
        snapshot(ROOT.parent / "LensFlow-HarmonyOS"),
    ]
    protected, differences, violations, existing_modified = [], [], [], []
    git_unchanged = True
    for index, (old, current) in enumerate(zip(before, after, strict=True)):
        old_files = {item["file"]: item["sha256"] for item in old["files"]}
        new_files = {item["file"]: item["sha256"] for item in current["files"]}
        changed = sorted(
            file
            for file in old_files.keys() | new_files.keys()
            if old_files.get(file) != new_files.get(file)
        )
        same_git = all(
            old[key] == current[key]
            for key in ("gitRoot", "commonDir", "head", "branch", "tracked", "worktrees")
        )
        git_unchanged = git_unchanged and same_git
        if index:
            same = not changed and same_git and old["status"] == current["status"]
            protected.append(
                {
                    "root": current["root"],
                    "ok": same,
                    "changedFiles": changed,
                    "gitUnchanged": same_git and old["status"] == current["status"],
                }
            )
            if not same:
                violations.append("READONLY_WORKSPACE_CHANGED")
        else:
            differences = changed
            existing_modified = [file for file in changed if file in old_files]
            violations.extend(
                file
                for file in changed
                if not file.startswith(
                    ("scripts/staging_recovery/r2/", "docs/staging-recovery-r2/")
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
    write_new(ROOT, OUT + "/workspace-after.json", after)
    write_new(
        ROOT,
        OUT + "/protected-roots.json",
        {
            "ok": not violations and not existing_modified,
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
            "existingFilesModified": existing_modified,
            "backendBusinessRulesChanged": False,
        },
    )
    if violations or existing_modified:
        raise Refused("WORKSPACE_SCOPE_VIOLATION")
    files = []
    for directory in ("scripts/staging_recovery/r2", "docs/staging-recovery-r2"):
        for path in sorted((ROOT / directory).rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            relative = path.relative_to(ROOT).as_posix()
            public_path(ROOT, relative)
            files.append(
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
            "files": files,
            "excludes": [OUT + "/evidence-sha256.json"],
            "status": "FROZEN_R2_LOCAL_ONLY",
        },
    )
    return {
        "status": "LOCAL_PREPARATION_COMPLETED",
        "manifestEntries": len(files),
        "scopeViolations": 0,
        "remoteConnections": 0,
        "remoteCommands": 0,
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
                    "reason": str(exc)
                    if isinstance(exc, Refused)
                    else "INVALID_OR_UNAVAILABLE_LOCAL_EVIDENCE",
                }
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
