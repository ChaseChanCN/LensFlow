"""Re-read original archives; never rebuild, extract, retag or replace them."""

import argparse
import hashlib
import json
import tarfile

from scripts.staging_v2.build_manifest import manifest
from scripts.staging_v2.image_archive import verify_archive
from scripts.staging_v2.package_source import verify_archive as verify_source_archive
from scripts.staging_v2.release_context import verify_context_inventory

from .common import (
    ARCHIVES,
    DELIVERY,
    IMAGES,
    ROOT,
    SOURCE,
    Refused,
    emit,
    file_sha,
    now,
    read,
)


def blob(archive, digest):
    member = archive.getmember("blobs/sha256/" + digest.removeprefix("sha256:"))
    if not member.isfile() or member.size > 8 * 1048576:
        raise Refused("MANIFEST_BLOB_BUDGET")
    content = archive.extractfile(member).read()
    if "sha256:" + hashlib.sha256(content).hexdigest() != digest:
        raise Refused("MANIFEST_DESCRIPTOR_DIGEST_MISMATCH")
    return json.loads(content)


def descriptor_chain(path, expected):
    # Docker hybrid archives retain the selected platform manifest and multiarch index.
    with tarfile.open(path, "r:*") as archive:
        outer = json.load(archive.extractfile("index.json"))
        candidates = outer.get("manifests", [])
        if not 1 <= len(candidates) <= 32:
            raise Refused("ARCHIVE_ROOT_DESCRIPTOR_REQUIRED")
        roots = {c["digest"] for c in candidates}
        if expected["index"] in roots:
            node = blob(archive, expected["index"])
        elif expected["manifest"] in roots:
            node = blob(archive, expected["manifest"])
        else:
            raise Refused("ARCHIVE_EXPECTED_MANIFEST_OR_INDEX_MISSING")
        if "manifests" in node:
            chosen = [
                c
                for c in node["manifests"]
                if c.get("platform", {}).get("os") == "linux"
                and c.get("platform", {}).get("architecture") == "amd64"
            ]
            if len(chosen) != 1 or chosen[0]["digest"] != expected["manifest"]:
                raise Refused("PLATFORM_MANIFEST_IDENTITY_MISMATCH")
            node = blob(archive, expected["manifest"])
        if node.get("config", {}).get("digest") != expected["config"]:
            raise Refused("MANIFEST_CONFIG_IDENTITY_MISMATCH")
        config = blob(archive, expected["config"])
        return {
            "rootDescriptors": sorted(roots),
            "runtimeManifestDigest": expected["manifest"],
            "configDigest": expected["config"],
            "rootfsDiffIds": config["rootfs"]["diff_ids"],
        }


def verify_one(path, name):
    if name not in ARCHIVES:
        raise Refused("UNAPPROVED_ARCHIVE")
    key, size, digest = ARCHIVES[name]
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_size != size
        or file_sha(path) != digest
    ):
        raise Refused("DELIVERY_ARTIFACT_INTEGRITY_FAILED")
    proof = verify_archive(
        path, IMAGES[key]["config"], SOURCE if key == "api" else None
    )
    chain = descriptor_chain(path, IMAGES[key])
    if chain["rootfsDiffIds"] != proof["rootfsDiffIds"]:
        raise Refused("ROOTFS_MANIFEST_MISMATCH")
    return {**proof, **chain, "key": key, "file": path.relative_to(ROOT).as_posix()}


def verify():
    files = {}
    for name in ARCHIVES:
        files[name] = verify_one(DELIVERY / "images" / name, name)
    for line in (
        (DELIVERY / "checksums.sha256").read_text(encoding="utf-8").splitlines()
    ):
        digest, relative = line.split("  ", 1)
        candidate = DELIVERY / relative
        if (
            candidate.is_symlink()
            or not candidate.resolve().is_relative_to(DELIVERY.resolve())
            or file_sha(candidate) != digest
        ):
            raise Refused("DELIVERY_CHECKSUM_FAILED")
    source = read(DELIVERY / "manifests/source-manifest.json")
    if source["sourceSHA256"] != SOURCE or manifest() != source:
        raise Refused("FIXED_SOURCE_IDENTITY_MISMATCH")
    verify_source_archive(DELIVERY / "source.tar.gz", source)
    verify_context_inventory(
        DELIVERY / "context.tar.gz",
        source,
        read(DELIVERY / "manifests/dependencies.json"),
    )
    return {
        "status": "VERIFIED_DELIVERY_INTEGRITY",
        "source": "ORIGINAL_LOCAL_FILES",
        "at": now(),
        "environment": "LOCAL_ONLY",
        "exitCode": 0,
        "sourceSHA256": SOURCE,
        "archives": files,
        "archiveBytes": 474315776,
        "rebuildOrRepackExecuted": False,
        "remoteExecuted": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default="delivery-integrity.json",
        help="New public evidence basename",
    )
    args = parser.parse_args()
    result = verify()
    emit(args.output, result)
    print(json.dumps({"status": result["status"], "archives": len(result["archives"])}))
