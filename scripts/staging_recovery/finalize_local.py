"""Create-only local delivery records. Git inspection only; no network/remote operations."""

import argparse
import hashlib
import json
from datetime import datetime, timezone

from scripts.staging.workspace import snapshot

from .analyze_resource_budget import analyze
from .audit_frozen_evidence import audit
from .common import HOST, NEW, ROOT, Refused, load, public_path, write_new


def new_document(relative, content):
    if not relative.startswith("docs/staging-recovery/") or not relative.endswith(".md"):
        raise Refused("RECOVERY_DOCUMENT_PATH_REQUIRED")
    with public_path(ROOT, relative).open("x", encoding="utf-8") as output:
        output.write(content)


def prepare():
    if not audit(ROOT)["ok"]:
        raise Refused("FROZEN_EVIDENCE_CHANGED")
    measurements = {
        "host_total_mib": 1613,
        "baseline_peak_mib": None,
        "baseline_verified": False,
        "swap_mib": 1024,
        "available_mib": None,
        "swap_used_mib": None,
        "daemon_kernel_reserve_mib": None,
        "peak_margin_mib": 256,
        "measurement_age_seconds": None,
        "measurement_window_seconds": None,
        "test_concurrency": 1,
        "containers_mib": {"api": 256, "pg": 160, "proxy": 32},
        "source": "historical server-initial-audit.json; no current measurements",
        "historicalAvailableMiBSingleSnapshotOnly": 590,
    }
    write_new(ROOT, NEW + "/resource-input.json", measurements)
    write_new(ROOT, NEW + "/resource-budget.json", analyze(measurements))
    write_new(
        ROOT,
        NEW + "/remote-status.json",
        {
            "status": "NOT_CHECKED_FROZEN",
            "host": HOST,
            "remoteAuthorization": False,
            "sshConnected": False,
            "consoleAccessed": False,
            "dnsQueried": False,
            "remoteCommandsExecuted": 0,
            "deploymentPerformed": False,
            "rootCause": "NOT_VERIFIED",
            "docker": "NOT_VERIFIED",
            "postgres": "NOT_VERIFIED",
            "existingServices": "NOT_VERIFIED",
            "extraAuditContainer": "NOT_VERIFIED",
            "dataIntegrity": "NOT_VERIFIED",
            "currentRemoteSourceSHA": "NOT_VERIFIED",
            "publicHTTPS": "BLOCKED",
        },
    )
    write_new(
        ROOT,
        NEW + "/authorization-gates.json",
        {
            "actualRemoteGrants": [],
            "currentPolicy": "REMOTE_FROZEN",
            "levelsIndependent": True,
            "remoteExecutionCapability": "ABSENT",
            "levels": {"1": "READ_ONLY_DIAGNOSTICS", "2": "SCOPED_RECOVERY", "3": "DEPLOYMENT"},
            "loadTests": "REMOTE_LOAD_TESTS_DISABLED",
            "resourceBaseline": "REQUIRED",
            "deployment": "DEPLOYMENT_NOT_AUTHORIZED",
            "scope": "OFFLINE_POLICY; supplied grants in unit fixtures are not real authorization",
        },
    )
    events = load(ROOT, NEW + "/incident-timeline.json")
    text = (
        "# 事故时间线\n\n仅依据冻结文件。排序为材料叙述顺序，不推算事件发生时刻或因果。"
        "没有原始事件时间戳时使用 TIME_NOT_VERIFIED；不使用文件名或mtime推断。\n\n"
        "用户反馈的记录时间为 "
        + events["userFeedbackRecordedAt"]
        + "，不是重启时间。patch与freeze的精确先后不能从表格顺序推出。\n\n"
    )
    for event in events["events"]:
        text += "## " + event["id"] + "\n\n"
        text += event["action"] + "。时间：`" + event["time"] + "`。\n\n"
        text += f"来源：`{event['source']}`；目标：`{event['target']}`。"
        text += f"远端：{event['remote']}；退出码：{event['exitCode']}；"
        text += f"日志/材料：{event['logEvidence']}；完成证据：{event['completionEvidence']}；"
        text += f"清理证据：{event['cleanupEvidence']}。"
        text += f"确定性：{event['certainty']}；事故关系：`{event['incidentRelation']}`。\n\n"
    text += (
        "未证实假设另列02；事故时主机/内核/cgroup曲线、额外PG16退出日志、重启精确时间、"
        "重启后服务/数据库状态均缺失。原始初次失败与超时保留，补跑通过不覆盖它们。\n"
    )
    new_document("docs/staging-recovery/01-incident-timeline.md", text)
    return {"status": "LOCAL_PREPARATION_RECORDED", "remoteExecuted": False}


def seal():
    if not audit(ROOT)["ok"]:
        raise Refused("FROZEN_EVIDENCE_CHANGED")
    before = load(ROOT, NEW + "/workspace-before.json")
    after = [
        snapshot(ROOT),
        snapshot(ROOT.parent / "LensFlow-Wechat"),
        snapshot(ROOT.parent / "LensFlow-HarmonyOS"),
    ]
    protected, changes, violations = [], [], []
    existing_modified = []
    git_identities_unchanged = True
    for index, (old, current) in enumerate(zip(before, after, strict=True)):
        old_files = {item["file"]: item["sha256"] for item in old["files"]}
        current_files = {item["file"]: item["sha256"] for item in current["files"]}
        differences = sorted(
            name
            for name in old_files.keys() | current_files.keys()
            if old_files.get(name) != current_files.get(name)
        )
        unchanged_git = all(
            old[key] == current[key]
            for key in ("gitRoot", "commonDir", "head", "branch", "tracked", "worktrees")
        )
        git_identities_unchanged = git_identities_unchanged and unchanged_git
        if index:
            ok = not differences and unchanged_git and old["status"] == current["status"]
            protected.append(
                {
                    "root": current["root"],
                    "ok": ok,
                    "changedFiles": differences,
                    "gitIdentityAndStatusUnchanged": unchanged_git
                    and old["status"] == current["status"],
                }
            )
            if not ok:
                violations.append("READ_ONLY_WORKSPACE_CHANGED")
        else:
            allowed = (
                "scripts/staging_recovery/",
                "deploy/staging-recovery/",
                "docs/staging-recovery/",
                "artifacts/staging-recovery/",
            )
            unexpected = [name for name in differences if not name.startswith(allowed)]
            if unexpected or not unchanged_git:
                violations.extend(unexpected or ["MAIN_GIT_IDENTITY_CHANGED"])
            changes = differences
            existing_modified = [name for name in differences if name in old_files]
    write_new(ROOT, NEW + "/workspace-after.json", after)
    write_new(
        ROOT,
        NEW + "/protected-roots.json",
        {"ok": not any(not x["ok"] for x in protected), "roots": protected},
    )
    generated = [
        NEW + "/" + name
        for name in (
            "workspace-after.json",
            "protected-roots.json",
            "changed-files.json",
            "scope-verification.json",
            "evidence-sha256.json",
        )
    ]
    write_new(
        ROOT,
        NEW + "/changed-files.json",
        {
            "filesAtSnapshot": changes,
            "generatedAfterSnapshot": generated,
            "existingFilesModified": existing_modified,
            "description": "Only new S1-R files; old evidence separately audited",
        },
    )
    write_new(
        ROOT,
        NEW + "/scope-verification.json",
        {
            "ok": not violations,
            "violations": violations,
            "backendBusinessRulesChanged": False,
            "historicalEvidenceChanged": False,
            "headBranchIndexWorktreesUnchanged": git_identities_unchanged,
            "generatedAfterSnapshot": generated,
        },
    )
    if violations:
        raise Refused("WORKSPACE_SCOPE_VIOLATION")
    files = []
    for directory in (
        "docs/staging-recovery",
        "scripts/staging_recovery",
        "deploy/staging-recovery",
        "artifacts/staging-recovery",
    ):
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
        NEW + "/evidence-sha256.json",
        {
            "recordedAt": datetime.now(timezone.utc).isoformat(),
            "status": "FROZEN_LOCAL_S1R",
            "excludes": [NEW + "/evidence-sha256.json"],
            "files": files,
        },
    )
    return {
        "status": "RECOVERY_PLAN_COMPLETED",
        "protectedRoots": len(protected),
        "scopeViolations": 0,
        "manifestEntries": len(files),
        "remoteStatus": "NOT_CHECKED_FROZEN",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["prepare", "seal"])
    args = parser.parse_args()
    try:
        print(json.dumps(prepare() if args.phase == "prepare" else seal()))
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "reason": str(exc)
                    if isinstance(exc, Refused)
                    else "INVALID_OR_UNAVAILABLE_INPUT",
                }
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
