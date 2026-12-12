"""Read-only workspace fingerprints; evidence is written only in the main checkout."""

import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "docs/wechat-phone-bridge/evidence"


def git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf8",
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
    )
    return result.stdout.strip() if result.returncode == 0 else "UNBORN_OR_UNAVAILABLE"


def snapshot(root, folders, suffixes):
    files = []
    for folder in folders:
        for file in sorted((root / folder).rglob("*")):
            if file.is_file() and file.suffix in suffixes and "__pycache__" not in file.parts:
                files.append(
                    {
                        "file": file.relative_to(root).as_posix(),
                        "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                    }
                )
    return {
        "root": str(root),
        "git_root": git(root, "rev-parse", "--show-toplevel"),
        "branch": git(root, "branch", "--show-current"),
        "head": git(root, "rev-parse", "HEAD"),
        "status": git(root, "status", "--short"),
        "worktrees": git(root, "worktree", "list", "--porcelain"),
        "files": files,
    }


def main():
    destination = OUTPUT / ("workspace-" + sys.argv[1] + ".json")
    if sys.argv[1] not in ("before", "after") or destination.exists():
        raise RuntimeError("Refusing invalid or overwritten snapshot")
    records = [
        snapshot(ROOT, ["backend/app", "backend/alembic", "backend/tests"], {".py"}),
        snapshot(
            ROOT.parent / "LensFlow-Wechat",
            ["miniprogram", "docs/m2"],
            {".ts", ".js", ".json", ".wxss", ".wxml", ".md"},
        ),
        snapshot(ROOT.parent / "LensFlow-HarmonyOS", ["entry/src/main/ets"], {".ets"}),
    ]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(
            {
                "captured_at": datetime.now(timezone.utc).isoformat(),
                "roots": records,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )
    print(destination)


if __name__ == "__main__":
    main()
