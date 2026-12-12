"""Extend the frozen V2 wheel check with CPython ABI, metadata and dependency closure.

No downloads, installation, resolver mutation, shell or network operations.
"""

import argparse
import tomllib
import zipfile
from email.parser import BytesParser

from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.tags import compatible_tags, cpython_tags
from packaging.utils import canonicalize_name, parse_wheel_filename
from packaging.version import Version

from .common import ROOT, Refused, canonical, file_sha, path_under, write_new
from .package_source import wheels


def target_tags():
    platforms = [f"manylinux_2_{n}_x86_64" for n in range(36, 4, -1)]
    platforms += ["manylinux2014_x86_64", "manylinux2010_x86_64", "manylinux1_x86_64"]
    return set(cpython_tags((3, 12), ["cp312", "abi3", "none"], platforms)) | set(
        compatible_tags((3, 12), "cp312", platforms)
    )


def wheel_metadata(path):
    name, version, _, tags = parse_wheel_filename(path.name)
    if not tags & target_tags():
        raise Refused("WHEEL_CPYTHON_ABI_OR_GLIBC_INCOMPATIBLE")
    with zipfile.ZipFile(path) as archive:
        metas = [
            x for x in archive.infolist() if x.filename.endswith(".dist-info/METADATA")
        ]
        wheel = [
            x for x in archive.infolist() if x.filename.endswith(".dist-info/WHEEL")
        ]
        if len(metas) != 1 or len(wheel) != 1 or metas[0].file_size > 2097152:
            raise Refused("WHEEL_METADATA_INVALID")
        meta = BytesParser().parsebytes(archive.read(metas[0]))
        wheel_meta = BytesParser().parsebytes(archive.read(wheel[0]))
    from packaging.tags import parse_tag

    declared = set().union(*(parse_tag(tag) for tag in wheel_meta.get_all("Tag", [])))
    if tags != declared:
        raise Refused("WHEEL_FILENAME_METADATA_TAG_MISMATCH")
    if canonicalize_name(meta["Name"]) != name or Version(meta["Version"]) != version:
        raise Refused("WHEEL_NAME_VERSION_MISMATCH")
    if not SpecifierSet(meta.get("Requires-Python", "")).contains("3.12.0"):
        raise Refused("WHEEL_PYTHON_VERSION_UNSUPPORTED")
    return {
        "name": name,
        "version": str(version),
        "requiresPython": meta.get("Requires-Python"),
        "tags": sorted(str(tag) for tag in tags),
        "requiresDist": meta.get_all("Requires-Dist", []),
    }


def closure(packages, roots):
    env = default_environment()
    env.update(
        {
            "python_version": "3.12",
            "python_full_version": "3.12.0",
            "os_name": "posix",
            "sys_platform": "linux",
            "platform_machine": "x86_64",
            "platform_system": "Linux",
            "platform_python_implementation": "CPython",
            "implementation_name": "cpython",
            "implementation_version": "3.12.0",
            "extra": "",
        }
    )
    pending = list(roots) + [p["name"] for p in packages.values()]
    visited, missing, incompatible = set(), {}, {}
    while pending:
        raw = pending.pop()
        requirement = Requirement(raw)
        if requirement.url:
            raise Refused("DIRECT_URL_DEPENDENCY_REFUSED")
        if requirement.marker and not requirement.marker.evaluate(env):
            continue
        name = canonicalize_name(requirement.name)
        package = packages.get(name)
        if package is None:
            missing[str(requirement)] = {"name": name, "requirement": str(requirement)}
            continue
        if not requirement.specifier.contains(package["version"], prereleases=True):
            incompatible[str(requirement)] = {
                "name": name,
                "installed": package["version"],
                "requirement": str(requirement),
            }
        extras = frozenset(requirement.extras)
        key = (name, extras)
        if key in visited:
            continue
        visited.add(key)
        for dependency in package.get("requiresDist", []):
            req = Requirement(dependency)
            if req.url:
                raise Refused("DIRECT_URL_DEPENDENCY_REFUSED")
            if req.marker is None or any(
                req.marker.evaluate({**env, "extra": e}) for e in extras | {""}
            ):
                # Marker was evaluated for the correct parent extra. Strip before queueing.
                req.marker = None
                pending.append(str(req))
    return {
        "satisfied": not missing and not incompatible,
        "missing": sorted(missing.values(), key=lambda x: x["requirement"]),
        "versionConflicts": sorted(
            incompatible.values(), key=lambda x: x["requirement"]
        ),
    }


def audit(root=ROOT):
    entries, byte_check = wheels(root)
    packages = {}
    records = []
    for _, path in entries:
        meta = wheel_metadata(path)
        if meta["name"] in packages:
            raise Refused("DUPLICATE_WHEEL_PROJECT")
        packages[meta["name"]] = meta
        records.append(
            {
                **meta,
                "file": path.name,
                "sha256": file_sha(path),
                "bytes": path.stat().st_size,
            }
        )
    project = tomllib.loads((root / "backend/pyproject.toml").read_text())
    roots = (
        project["project"]["dependencies"]
        + project["project"]["optional-dependencies"]["postgres"]
    )
    result = closure(packages, roots)
    return {
        "status": "VERIFIED_DEPENDENCIES"
        if result["satisfied"]
        else "BUILD_BLOCKED_DEPENDENCIES",
        "frozenWheelBytesVerified": True,
        "frozenWheelCount": 49,
        "wheelRuntimeCompatible": True,
        "target": {
            "os": "linux",
            "architecture": "amd64",
            "python": "3.12",
            "glibc": "2.36 expected Bookworm; not runtime measured",
        },
        "frozenBundle": byte_check,
        "projectRuntimeRequirements": roots,
        "closure": result,
        "wheels": sorted(records, key=lambda x: x["name"]),
        "source": "User-approved frozen local S1 wheel bundle; original network provenance not re-established",
        "downloads": 0,
        "installedDependencyImports": "NOT_VERIFIED",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output")
    args = parser.parse_args()
    result = audit()
    if args.output:
        if not args.output.startswith("docs/staging-build/evidence/"):
            raise Refused("BUILD_EVIDENCE_SCOPE_REQUIRED")
        write_new(path_under(ROOT, args.output), result)
    print(
        canonical({k: v for k, v in result.items() if k != "wheels"}).decode(), end=""
    )
    return 0 if result["closure"]["satisfied"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
