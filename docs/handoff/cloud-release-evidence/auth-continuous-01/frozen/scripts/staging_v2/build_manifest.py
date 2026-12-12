"""Portable source identity. Source bytes are never normalized or restored."""

import argparse
import os
from pathlib import Path

from .common import (
    FORMAT,
    ROOT,
    SHA,
    Refused,
    canonical,
    file_sha,
    load,
    path_under,
    public_bytes,
    relative,
    sha,
    write_new,
)

SOURCE_ROOTS = (
    "backend/app",
    "backend/alembic",
    "backend/alembic.ini",
    "backend/pyproject.toml",
    "deploy/staging-v2",
    "scripts/staging_v2",
)
SKIP = {"__pycache__", ".pytest_cache", ".ruff_cache", "manifests"}


def selected(name):
    return any(name == p or name.startswith(p + "/") for p in SOURCE_ROOTS)


def manifest(root=ROOT):
    names = []
    for source in SOURCE_ROOTS:
        start = path_under(root, source)
        if not start.exists():
            raise Refused("SOURCE_ROOT_MISSING")
        if start.is_file():
            names.append(source)
            continue
        for folder, dirs, files in os.walk(start, followlinks=False):
            for name in dirs + files:
                path_under(root, (Path(folder) / name).relative_to(root).as_posix())
            dirs[:] = sorted(d for d in dirs if d not in SKIP)
            names.extend(
                (Path(folder) / name).relative_to(root).as_posix()
                for name in files
                if not name.endswith(".pyc")
            )
    names.sort(key=lambda n: n.encode("utf-8"))
    if len({n.casefold() for n in names}) != len(names):
        raise Refused("PATH_COLLISION")
    files = []
    for name in names:
        p = path_under(root, name)
        if not p.is_file() or p.stat().st_size > 8 * 1024 * 1024:
            raise Refused("SOURCE_FILE_BUDGET")
        public_bytes(p.read_bytes())
        files.append({"path": name, "bytes": p.stat().st_size, "sha256": file_sha(p)})
    body = {
        "format": FORMAT,
        "pathEncoding": "UTF-8 NFC POSIX",
        "ordering": "unsigned UTF-8 bytes ascending",
        "linkPolicy": "reject",
        "files": files,
    }
    return {**body, "sourceSHA256": sha(canonical(body))}


def verify(value):
    if not isinstance(value, dict) or set(value) != {
        "format",
        "pathEncoding",
        "ordering",
        "linkPolicy",
        "files",
        "sourceSHA256",
    }:
        raise Refused("MANIFEST_SCHEMA")
    if (
        value["format"] != FORMAT
        or value["pathEncoding"] != "UTF-8 NFC POSIX"
        or value["ordering"] != "unsigned UTF-8 bytes ascending"
        or value["linkPolicy"] != "reject"
    ):
        raise Refused("MANIFEST_SPEC")
    entries = value["files"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= 3000:
        raise Refused("MANIFEST_BUDGET")
    names = []
    for f in entries:
        if (
            set(f) != {"path", "bytes", "sha256"}
            or type(f["bytes"]) is not int
            or not 0 <= f["bytes"] <= 8 * 1024 * 1024
            or not SHA.fullmatch(f["sha256"])
        ):
            raise Refused("FILE_RECORD_INVALID")
        relative(f["path"])
        if not selected(f["path"]) or set(f["path"].split("/")) & SKIP:
            raise Refused("SOURCE_PATH_NOT_ALLOWED")
        names.append(f["path"])
    if names != sorted(names, key=lambda n: n.encode("utf-8")) or len(
        {n.casefold() for n in names}
    ) != len(names):
        raise Refused("MANIFEST_ORDER_OR_DUPLICATE")
    body = {k: v for k, v in value.items() if k != "sourceSHA256"}
    if sha(canonical(body)) != value["sourceSHA256"]:
        raise Refused("MANIFEST_DIGEST_MISMATCH")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify", help="Existing V2 manifest; compare current source too"
    )
    parser.add_argument(
        "--output", help="Create-only manifest below deploy/staging-v2/manifests"
    )
    args = parser.parse_args()
    value = manifest()
    if args.verify:
        previous = load(path_under(ROOT, args.verify))
        verify(previous)
        if previous != value:
            raise Refused("SOURCE_CHANGED")
    if args.output:
        if not args.output.startswith("deploy/staging-v2/manifests/"):
            raise Refused("OUTPUT_SCOPE")
        write_new(path_under(ROOT, args.output), value)
    print(value["sourceSHA256"])


if __name__ == "__main__":
    main()
