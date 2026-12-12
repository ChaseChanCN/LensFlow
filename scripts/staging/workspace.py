"""Fingerprint source trees without reading local secrets, databases or media."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/staging/evidence"
SKIP = {
    ".git",
    ".cache",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".hvigor",
    "oh_modules",
    "build",
    ".idea",
    "storage_local",
    ".local",
    ".npm",
    ".codeartsdoer",
    ".codegraph",
    ".config",
    ".openviking",
}


def git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else "UNAVAILABLE"


def snapshot(root):
    files = []

    def scan(folder):
        for p in sorted(folder.iterdir()):
            if p.name in SKIP or p.is_symlink():
                continue
            if p.is_dir():
                scan(p)
            elif (
                not p.name.startswith(".env") or p.name.endswith(".example")
            ) and p.suffix.lower() not in {
                ".db",
                ".sqlite",
                ".sqlite3",
                ".pem",
                ".key",
                ".pfx",
                ".p12",
                ".hap",
                ".har",
            }:
                if "docs/staging/" in p.as_posix():
                    continue
                files.append(
                    {
                        "file": p.relative_to(root).as_posix(),
                        "bytes": p.stat().st_size,
                        "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                    }
                )

    scan(root)
    return {
        "root": str(root),
        "gitRoot": git(root, "rev-parse", "--show-toplevel"),
        "commonDir": git(root, "rev-parse", "--git-common-dir"),
        "head": git(root, "rev-parse", "--verify", "HEAD"),
        "branch": git(root, "symbolic-ref", "--short", "HEAD"),
        "status": git(root, "status", "--porcelain=v1", "--untracked-files=all"),
        "worktrees": git(root, "worktree", "list", "--porcelain"),
        "tracked": git(root, "ls-files"),
        "files": files,
    }


if __name__ == "__main__":
    stage = sys.argv[1]
    assert stage in {"before", "after"}
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / f"workspace-{stage}.json"
    if target.exists():
        raise SystemExit("Refusing to overwrite existing audit")
    roots = [ROOT, ROOT.parent / "LensFlow-Wechat", ROOT.parent / "LensFlow-HarmonyOS"]
    records = [snapshot(p) for p in roots]
    target.write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            [
                {
                    "root": x["root"],
                    "files": len(x["files"]),
                    "branch": x["branch"],
                    "head": x["head"],
                }
                for x in records
            ]
        )
    )
