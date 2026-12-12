"""Verify archived algorithms separately; preserve current files without restoring them."""

import hashlib
import tarfile
from pathlib import PurePosixPath, PureWindowsPath

from scripts.staging.staging import public_source, source_sha
from scripts.staging_recovery.common import CANDIDATE, DEPLOYED, digest, load, public_path
from scripts.staging_recovery.r2.project_remote_evidence import VERSION_C

LEGACY_ROOTS = ("backend/app", "backend/alembic", "deploy/staging", "scripts/staging")


def valid_member(name):
    path = PurePosixPath(name)
    return (
        not path.is_absolute()
        and ".." not in path.parts
        and ":" not in name
        and "\\" not in name
        and not {".runtime", "__pycache__", ".git"}.intersection(path.parts)
        and not any(
            part.startswith(".env") and not part.endswith(".example") for part in path.parts
        )
        and path.suffix != ".pyc"
        and public_source(path)
    )


def source_hash(contents, algorithm, ordering="POSIX_PATH_ORDER"):
    if algorithm == "LEGACY_S1_FOUR_DIRECTORIES":
        classes = {"POSIX_PATH_ORDER": PurePosixPath, "WINDOWS_PATH_ORDER": PureWindowsPath}
        if ordering not in classes:
            raise ValueError("LEGACY_ORDERING_REQUIRED")
        names = [
            name
            for directory in LEGACY_ROOTS
            for name in sorted(contents, key=classes[ordering])
            if name.startswith(directory + "/")
        ]
    elif algorithm == "S1R_CAPSULE_SOURCE_V1":
        names = sorted(contents)
    else:
        raise ValueError("UNRECOGNIZED_SOURCE_ALGORITHM")
    checksum = hashlib.sha256()
    for name in names:
        checksum.update(name.encode() + b"\0" + contents[name])
    return checksum.hexdigest()


def inspect_archive(root, record, algorithm):
    archive_path = public_path(root, record["file"])
    if digest(archive_path) != record["sha256"] or archive_path.stat().st_size != record["bytes"]:
        return {"ok": False, "status": "ARCHIVE_HASH_MISMATCH"}
    contents = {}
    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        if len(members) > 2000:
            return {"ok": False, "status": "ARCHIVE_MEMBER_BUDGET_EXCEEDED"}
        for member in members:
            if (
                not member.isfile()
                or not valid_member(member.name)
                or member.name in contents
                or not 0 <= member.size <= 4 * 1024 * 1024
            ):
                return {"ok": False, "status": "UNSAFE_ARCHIVE_MEMBER"}
            with archive.extractfile(member) as stream:
                contents[member.name] = stream.read()
    hashes = (
        {
            name: source_hash(contents, algorithm, name)
            for name in ("POSIX_PATH_ORDER", "WINDOWS_PATH_ORDER")
        }
        if algorithm == "LEGACY_S1_FOUR_DIRECTORIES"
        else {"PORTABLE_SORTED_MEMBER_PATHS": source_hash(contents, algorithm)}
    )
    matches = [name for name, value in hashes.items() if value == record["sourceSHA"]]
    return {
        "ok": bool(matches),
        "sourceSHA": record["sourceSHA"],
        "recomputedHashes": hashes,
        "matchingOrdering": matches,
        "platformDependentLegacyHash": len(set(hashes.values())) > 1,
        "sourceAlgorithm": algorithm,
        "archiveSHA256": record["sha256"],
        "entries": len(contents),
        "privatePathsPresent": False,
        "currentDeployment": "UNKNOWN_AFTER_ROLLBACK",
    }


def verify(root):
    release = load(root, "docs/staging/evidence/delivery-status.json")
    capsule = load(root, "docs/staging-recovery/evidence/s1r-candidate.json")
    versions = {}
    for name, record, expected, algorithm in (
        ("A", release["deployedSource"], DEPLOYED, "LEGACY_S1_FOUR_DIRECTORIES"),
        ("B", release["sourceOnlyCandidate"], CANDIDATE, "LEGACY_S1_FOUR_DIRECTORIES"),
        ("C", capsule, VERSION_C, "S1R_CAPSULE_SOURCE_V1"),
    ):
        versions[name] = inspect_archive(root, record, algorithm)
        versions[name]["ok"] = versions[name]["ok"] and record["sourceSHA"] == expected
        versions[name]["historicalStatus"] = (
            "PRE_ROLLBACK_DEPLOYMENT_HISTORY_ONLY"
            if name == "A"
            else ("LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED")
        )
    bindings = load(root, "docs/staging-recovery-r2/evidence/local-tool-source-bindings.json")[
        "sourceFiles"
    ]
    changed_tools = [
        item["file"]
        for item in bindings
        if digest(public_path(root, item["file"])) != item["sha256"]
    ]
    current = source_sha(root)
    ok = (
        all(item["ok"] for item in versions.values()) and not changed_tools and current == CANDIDATE
    )
    return {
        "ok": ok,
        "status": "VERIFIED_LOCAL_SOURCE" if ok else "LOCAL_SOURCE_DRIFT_DETECTED",
        "versions": versions,
        "currentLegacyFourDirectorySHA": current,
        "currentLegacyMatchesB": current == CANDIDATE,
        "currentToolBindingChanges": changed_tools,
        "remoteVersion": "UNKNOWN_AFTER_ROLLBACK",
        "newDeploymentPerformed": False,
        "currentFilesRestoredOrOverwritten": False,
        "legacyPortabilityFinding": "LEGACY_HASH_DEPENDS_ON_PATH_PLATFORM_SORT",
        "legacyCandidateDirectCrossPlatformDeploymentAllowed": False,
    }
