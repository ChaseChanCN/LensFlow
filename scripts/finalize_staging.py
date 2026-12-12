"""Freeze S1 source/evidence and verify the two client trees remain read-only."""

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/staging/evidence"


def read(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def save(name, value):
    (OUT / name).write_text(
        json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if not (OUT / "workspace-after.json").exists():
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/staging/workspace.py"), "after"],
        check=True,
        cwd=ROOT,
    )
before = read("workspace-before.json")
if not (OUT / "workspace-after-final.json").exists():
    spec = importlib.util.spec_from_file_location(
        "audit_workspace", ROOT / "scripts/staging/workspace.py"
    )
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    records = [audit.snapshot(Path(item["root"])) for item in before]
    save("workspace-after-final.json", records)
after = read("workspace-after-final.json")
diff = []
for a, b in zip(before, after):
    old = {r["file"]: r["sha256"] for r in a["files"]}
    new = {r["file"]: r["sha256"] for r in b["files"]}
    changes = [
        {"file": name, "beforeSHA": old.get(name), "afterSHA": new.get(name)}
        for name in sorted(old.keys() | new.keys())
        if old.get(name) != new.get(name)
    ]
    diff.append(
        {
            "root": b["root"],
            "head": b["head"],
            "branch": b["branch"],
            "commonDir": b["commonDir"],
            "headUnchanged": a["head"] == b["head"],
            "branchUnchanged": a["branch"] == b["branch"],
            "gitStatusUnchanged": a["status"] == b["status"],
            "changed": changes,
        }
    )
save("protected-roots.json", diff[1:])
save(
    "changed-files.json",
    {
        **diff[0],
        "stagingDocumentation": [
            p.relative_to(ROOT).as_posix() for p in (ROOT / "docs/staging").glob("*.md")
        ],
        "note": "Compared with the original S1 audit; pre-existing modifications are preserved, no reset/clean/branch switch/commit/push.",
    },
)
for record in diff[1:]:
    assert not record["changed"], "Read-only client drift; do not overwrite"
    assert (
        record["headUnchanged"]
        and record["branchUnchanged"]
        and record["gitStatusUnchanged"]
    )
assert diff[0]["headUnchanged"] and diff[0]["branchUnchanged"]
allowed = {
    "backend/app/core/config.py",
    "backend/app/core/logging.py",
    "backend/app/main.py",
    "backend/app/services/notification_service.py",
    "backend/app/core/staging.py",
    "backend/tests/test_staging_security.py",
    "scripts/report_staging.py",
    "scripts/cleanup_staging_failed_cases.py",
    "scripts/finalize_staging.py",
}
tool_cache = []
for item in diff[0]["changed"]:
    if ".ruff_cache" in Path(item["file"]).parts:
        result = subprocess.run(
            ["git", "check-ignore", "-q", "--", item["file"]], cwd=ROOT, check=False
        )
        assert result.returncode == 0, "Unexpected non-ignored tool cache"
        tool_cache.append(item["file"])
unexpected = [
    x["file"]
    for x in diff[0]["changed"]
    if x["file"] not in allowed
    and x["file"] not in tool_cache
    and not x["file"].startswith(
        ("scripts/staging/", "deploy/staging/", "artifacts/staging/")
    )
]
save(
    "scope-verification.json",
    {
        "status": "PASS" if not unexpected else "REVIEW_REQUIRED",
        "unexpectedMainChanges": unexpected,
        "clientChangedFiles": sum(len(x["changed"]) for x in diff[1:]),
        "headsAndBranchesPreserved": True,
        "actualProductionEnvRead": False,
        "developmentOrProductionBusinessDbConnected": False,
        "sourceSymlinks": read("source-symlink-audit.json")["sourceSymlinks"],
        "generatedIgnoredToolCacheChanges": tool_cache,
    },
)
assert not unexpected, "Parallel main-tree drift requires review"
for name in ["delivery-artifact.json", "source-only-candidate.json"]:
    artifact = read(name)
    assert sha(ROOT / artifact["file"]) == artifact["sha256"]
spec = importlib.util.spec_from_file_location(
    "stage", ROOT / "scripts/staging/staging.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
assert module.source_sha() == read("source-only-candidate.json")["sourceSHA"]
for entry in read("source-candidate10.json")["entries"]:
    assert sha(ROOT / entry["file"]) == entry["sha256"]
assert read("final-test-source-binding.json")["status"] == "PASS"
assert read("provided-credential-scan.json")["status"] == "PASS"
assert read("evidence-jwt-scan.json")["status"] == "PASS"
subprocess.run(
    [sys.executable, str(ROOT / "scripts/report_staging.py")],
    check=True,
    cwd=ROOT,
    stdout=subprocess.DEVNULL,
)
final = {
    "status": "PARTIAL_ACCEPTANCE",
    "deployedSource": read("delivery-artifact.json"),
    "sourceOnlyCandidate": read("source-only-candidate.json"),
    "fullBackend": read("test-results.json")["fullBackend"],
    "sourceBinding": "full backend app/tests byte-identical to final tested copy",
    "liveClientIntegration": "BLOCKED",
    "remoteFinalStatus": read("remote-final-status.json"),
    "readOnlyClients": "PASS",
    "workspaceHeadsAndBranches": "UNCHANGED",
    "localFailureDbCleanup": read("local-owned-failure-cleanup.json")["status"],
    "openapi": "docs/staging/openapi.json",
    "mainReport": "docs/staging/18-staging-delivery-report.md",
    "noUploadOrProductionDeployment": True,
}
save("delivery-status.json", final)
files = [
    {
        "file": p.relative_to(ROOT).as_posix(),
        "sha256": sha(p),
        "bytes": p.stat().st_size,
    }
    for p in sorted((ROOT / "docs/staging").rglob("*"))
    if p.is_file() and p.name != "evidence-sha256.json" and "__pycache__" not in p.parts
]
save("evidence-sha256.json", files)
print(
    json.dumps(
        {
            "status": final["status"],
            "clientChanges": 0,
            "mainChangedFiles": len(diff[0]["changed"]),
            "evidenceFiles": len(files),
            "backend": final["fullBackend"],
            "candidateBuilt": False,
            "candidateDeployed": False,
        },
        ensure_ascii=False,
    )
)
