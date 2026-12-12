"""Reuse frozen input/redaction rules and isolate create-only RB output."""

import argparse
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from scripts.staging.workspace import SKIP, git
from scripts.staging_recovery.common import ROOT, Refused, load, public_path
from scripts.staging_recovery.r2.common import instant
from scripts.staging_recovery.redact_diagnostics import redact

OUT = "docs/staging-rollback/evidence"
SCAN_SKIP = SKIP | {".runtime", ".wheelhouse", ".ruff_cache"}
PRIVATE_SUFFIXES = {
    ".db",
    ".sqlite",
    ".sqlite3",
    ".pem",
    ".key",
    ".pfx",
    ".p12",
    ".hap",
    ".har",
    ".dump",
    ".pyc",
}


def write_new(root, relative, value):
    if not relative.startswith(OUT + "/") or not relative.endswith(".json"):
        raise Refused("RB_OUTPUT_PATH_REQUIRED")
    path = public_path(root, relative)
    if redact(value) != value:
        raise Refused("UNREDACTED_OUTPUT_REFUSED")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def capture_valid(data, now=None):
    now = now or datetime.now(timezone.utc)
    info = data.get("capture", {})
    if (
        not isinstance(info, dict)
        or info.get("source") not in {"CONSOLE_EXPORT", "AUTHORIZED_READONLY_SUMMARY", "SYNTHETIC"}
        or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", str(info.get("targetReference", "")))
        or info.get("postRollbackIdentityConfirmed") is not True
    ):
        return False
    try:
        collected, rollback = (
            instant(info.get(key)) for key in ("collectedAt", "rollbackCompletedAt")
        )
    except ValueError:
        return False
    if not rollback <= collected or not -5 <= (now - collected).total_seconds() <= 300:
        return False
    if info["source"] == "AUTHORIZED_READONLY_SUMMARY" and (
        type(info.get("exitCode")) is not int or info["exitCode"] != 0
    ):
        return False
    return True


def snapshot(root):
    files = []
    for folder, directories, names in os.walk(root, followlinks=False):
        directories[:] = sorted(
            name
            for name in directories
            if name not in SCAN_SKIP
            and not (Path(folder) / name).is_junction()
            and not (Path(folder) / name).is_symlink()
        )
        for name in sorted(names):
            file = Path(folder) / name
            if (
                file.is_symlink()
                or file.is_junction()
                or not file.is_file()
                or (name.startswith(".env") and not name.endswith(".example"))
                or file.suffix.lower() in PRIVATE_SUFFIXES
            ):
                continue
            checksum = hashlib.sha256()
            with file.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1048576), b""):
                    checksum.update(chunk)
            files.append(
                {
                    "file": file.relative_to(root).as_posix(),
                    "bytes": file.stat().st_size,
                    "sha256": checksum.hexdigest(),
                }
            )
    result = {"root": str(root), "files": files}
    commands = {
        "gitRoot": ("rev-parse", "--show-toplevel"),
        "commonDir": ("rev-parse", "--git-common-dir"),
        "head": ("rev-parse", "--verify", "HEAD"),
        "branch": ("symbolic-ref", "--short", "HEAD"),
        "status": ("status", "--porcelain=v1", "--untracked-files=all"),
        "tracked": ("ls-files",),
        "worktrees": ("worktree", "list", "--porcelain"),
    }
    result.update({key: git(root, *args) for key, args in commands.items()})
    return result


def cli(analyzer):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="RB public, projected/synthetic JSON only")
    parser.add_argument("--output", help="Create-only RB evidence JSON")
    args = parser.parse_args()
    try:
        if not args.input.startswith(OUT + "/") or not args.input.endswith(".json"):
            raise Refused("RB_PROJECTED_INPUT_PATH_REQUIRED")
        if args.output and (
            not args.output.startswith(OUT + "/") or not args.output.endswith(".json")
        ):
            raise Refused("RB_OUTPUT_PATH_REQUIRED")
        if args.output and public_path(ROOT, args.output).exists():
            raise Refused("OUTPUT_EXISTS")
        data = load(ROOT, args.input)
        if not isinstance(data, dict):
            raise Refused("INPUT_OBJECT_REQUIRED")
        result = analyzer(data)
        if redact(result) != result:
            raise Refused("UNREDACTED_OUTPUT_REFUSED")
        if args.output:
            write_new(ROOT, args.output, result)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        return 0 if result.get("ok", False) else 2
    except Exception as exc:
        print(
            json.dumps(
                {"ok": False, "reason": str(exc) if isinstance(exc, Refused) else "INVALID_INPUT"}
            )
        )
        return 2
