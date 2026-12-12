"""V2-compatible context adapter for the approved additive wheel supplement."""

import gzip
import re
import tarfile
from pathlib import PurePosixPath

from .build_manifest import manifest, verify
from .common import ROOT, Refused, canonical, file_sha, load, path_under, sha
from .dependency_audit import closure, wheel_metadata
from .package_source import EMBEDDED, add, wheels
from .prepare_supplement import owned_folder, trusted_url


def dependencies(root=ROOT):
    base, _ = wheels(root)
    supplement = load(root / "deploy/staging-v2/build/wheel-supplement.json")
    if (
        supplement.get("format") != "S1_BUILD_WHEEL_SUPPLEMENT_V1"
        or supplement.get("frozenVersionsChanged") is not False
    ):
        raise Refused("SUPPLEMENT_FORMAT_REQUIRED")
    entries = list(base)
    seen = {p.name for _, p in entries}
    for record in supplement["wheels"]:
        trusted_url(record["sourceURL"])
        relative = record["cacheFile"]
        parent, _, filename = relative.rpartition("/")
        folder = owned_folder(root, parent)
        p = folder / filename
        if (
            filename != record["file"]
            or p.name in seen
            or p.is_symlink()
            or not p.is_file()
        ):
            raise Refused("SUPPLEMENT_WHEEL_PATH_INVALID")
        if p.stat().st_size != record["bytes"] or file_sha(p) != record["sha256"]:
            raise Refused("SUPPLEMENT_WHEEL_HASH_MISMATCH")
        entries.append((".wheelhouse/" + filename, p))
        seen.add(filename)
    packages, pins, records = {}, [], []
    for _, path in entries:
        item = wheel_metadata(path)
        if item["name"] in packages:
            raise Refused("FROZEN_PROJECT_REPLACED")
        packages[item["name"]] = item
        digest = file_sha(path)
        pins.append(f"{item['name']}=={item['version']} --hash=sha256:{digest}")
        records.append(
            {**item, "file": path.name, "bytes": path.stat().st_size, "sha256": digest}
        )
    lock = root / "deploy/staging-v2/build/requirements.lock"
    if lock.read_text().splitlines() != sorted(
        pins, key=lambda line: line.split("==")[0]
    ):
        raise Refused("SUPPLEMENT_LOCK_MISMATCH")
    import tomllib

    project = tomllib.loads((root / "backend/pyproject.toml").read_text())["project"]
    roots = project["dependencies"] + project["optional-dependencies"]["postgres"]
    checked = closure(packages, roots)
    if not checked["satisfied"]:
        raise Refused("RUNTIME_DEPENDENCIES_INCOMPLETE")
    return entries, {
        "status": "VERIFIED_DEPENDENCIES",
        "frozenWheels": 49,
        "supplementalWheels": len(supplement["wheels"]),
        "totalWheels": len(entries),
        "lockSHA256": file_sha(lock),
        "closure": checked,
        "wheels": records,
        "target": "CPython3.12/linux-amd64/manylinux glibc<=2.36",
    }


def package(root, value, target):
    verify(value)
    entries, details = dependencies(root)
    if manifest(root) != value:
        raise Refused("SOURCE_CHANGED_BEFORE_CONTEXT")
    target.parent.mkdir(parents=True, exist_ok=True)
    with (
        target.open("xb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0) as gz,
        tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as archive,
    ):
        for item in value["files"]:
            data = path_under(root, item["path"]).read_bytes()
            if len(data) != item["bytes"] or sha(data) != item["sha256"]:
                raise Refused("SOURCE_CHANGED_DURING_CONTEXT")
            add(archive, item["path"], data)
        add(archive, EMBEDDED, canonical(value))
        for name, path in sorted(entries):
            add(archive, name, path.read_bytes())
    if manifest(root) != value:
        raise Refused("SOURCE_CHANGED_AFTER_CONTEXT")
    verify_context(target, value, root)
    return {
        "sourceSHA256": value["sourceSHA256"],
        "contextSHA256": file_sha(target),
        "contextBytes": target.stat().st_size,
        "wheelCount": details["totalWheels"],
    }


def verify_context(target, value, root=ROOT):
    verify(value)
    _, inventory = dependencies(root)
    return verify_context_inventory(target, value, inventory)


def verify_context_inventory(target, value, inventory):
    """Offline consumer check; no host wheel cache or downloads required."""
    verify(value)
    expected = {f["path"]: (f["bytes"], f["sha256"]) for f in value["files"]}
    raw = canonical(value)
    expected[EMBEDDED] = (len(raw), sha(raw))
    records = inventory.get("wheels")
    if not isinstance(records, list) or not 1 <= len(records) <= 256:
        raise Refused("DEPENDENCY_INVENTORY_REQUIRED")
    projects, pins = set(), []
    for item in records:
        filename = item["file"]
        if (
            PurePosixPath(filename).name != filename
            or "\\" in filename
            or not filename.endswith(".whl")
            or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
            or type(item["bytes"]) is not int
            or not 0 < item["bytes"] <= 64 * 1048576
            or item["name"] in projects
        ):
            raise Refused("DEPENDENCY_INVENTORY_INVALID")
        projects.add(item["name"])
        key = ".wheelhouse/" + filename
        if key in expected:
            raise Refused("DUPLICATE_CONTEXT_WHEEL")
        expected[key] = (item["bytes"], item["sha256"])
        pins.append(f"{item['name']}=={item['version']} --hash=sha256:{item['sha256']}")
    seen = set()
    actual_lock = None
    with tarfile.open(target, "r:gz") as archive:
        for item in archive:
            if (
                item.name not in expected
                or item.name in seen
                or not item.isfile()
                or item.size != expected[item.name][0]
            ):
                raise Refused("CONTEXT_MEMBER_INVALID")
            with archive.extractfile(item) as stream:
                content = stream.read()
                if sha(content) != expected[item.name][1]:
                    raise Refused("CONTEXT_CONTENT_MISMATCH")
                if item.name == "deploy/staging-v2/build/requirements.lock":
                    actual_lock = content.decode("utf-8").splitlines()
            seen.add(item.name)
    if seen != set(expected):
        raise Refused("CONTEXT_MEMBER_MISSING")
    if actual_lock != sorted(pins, key=lambda line: line.split("==")[0]):
        raise Refused("OFFLINE_INVENTORY_LOCK_MISMATCH")
    return True


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--dependencies", required=True)
    args = parser.parse_args()
    verify_context_inventory(
        path_under(ROOT, args.archive),
        load(path_under(ROOT, args.manifest)),
        load(path_under(ROOT, args.dependencies)),
    )
    print("VERIFIED_OFFLINE_CONTEXT_NO_HOST_CACHE_REQUIRED")
