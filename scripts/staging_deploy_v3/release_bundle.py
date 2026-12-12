"""Create-only offline candidate. No network, subprocess, Docker, deployment or secrets."""

import argparse
import hashlib
import io
import stat
import tarfile
from dataclasses import dataclass
from pathlib import PurePosixPath

from scripts.staging_v2.build_manifest import manifest, verify
from scripts.staging_v2.common import (
    ROOT,
    Refused,
    canonical,
    file_sha,
    load,
    public_bytes,
    relative,
    write_new,
)
from scripts.staging_v2.image_archive import verify_archive

FORMAT = "LENSFLOW_STAGING_RELEASE_CANDIDATE_V1"
SOURCE = "0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6"
BATCH = "v3-20261031-003440-pool-fix"
BUILD = f"artifacts/staging-build/{BATCH}/build"
RESULT = BUILD + "/result.json"
SOURCE_MANIFEST = f"deploy/staging-v2/manifests/{BATCH}.json"
STATIC = ".cache/staging-deploy-v3/docker-static-29.9.2-01"
DOCKER_TGZ = STATIC + "/docker-29.9.2.tgz"
DOCKER_SHA = "9ac225999fd5e863f7694c728ef23d480616b1e5639328fa309befd4243d69eb"
DOCKER_BYTES = 86374273
PLUGIN = ".cache/staging-deploy-v2/engine-binaries-01/docker-compose"
PLUGIN_SHA = "47737f4236e6d3ccea7291995203f8f018058783b4c3a9469119811a0b5db8c0"
PLUGIN_BYTES = 32676477
DOWNLOAD = "docs/staging-deploy-v3/evidence/docker-static-candidate-download.json"
ELF = "docs/staging-deploy-v3/evidence/docker-static-elf-inspection.json"
PLUGIN_PROOF = "docs/staging-deploy-v2/evidence/local-engine-cli-provenance.json"
BINARY_NAMES = frozenset(
    {
        "containerd",
        "runc",
        "containerd-shim-runc-v2",
        "docker",
        "docker-proxy",
        "ctr",
        "dockerd",
        "docker-init",
    }
)
CONFIG_PATHS = (
    "deploy/staging-v3/compose.local.yml",
    "deploy/staging-v2/init-db.sh",
    "deploy/staging-v2/proxy/nginx.conf",
    "deploy/staging-v2/build/Dockerfile",
    "deploy/staging-v2/build/requirements.lock",
)
INPUTS = frozenset(
    {
        RESULT,
        SOURCE_MANIFEST,
        DOCKER_TGZ,
        PLUGIN,
        DOWNLOAD,
        ELF,
        PLUGIN_PROOF,
        *CONFIG_PATHS,
        *(
            BUILD + "/" + name + ".docker.tar"
            for name in ["lensflow-api", "postgres16", "nginx"]
        ),
        *(STATIC + "/" + name for name in BINARY_NAMES),
    }
)


@dataclass(frozen=True)
class Entry:
    source: str
    member: str
    size: int
    digest: str
    text: bool = False
    executable: bool = False


def safe_file(root, name, allowed=INPUTS):
    if name not in allowed:
        raise Refused("SOURCE_NOT_IN_EXPLICIT_ALLOWLIST")
    if root.is_symlink() or getattr(root, "is_junction", lambda: False)():
        raise Refused("BUNDLE_LINK_REFUSED")
    # The existing helper deliberately rejects all caches. Only these exact pinned
    # cache files are admitted; the remaining path/link restrictions still apply.
    relative(name.removeprefix(".cache/") if name.startswith(".cache/") else name)
    current = root
    for part in PurePosixPath(name).parts:
        current = current / part
        if current.is_symlink() or getattr(current, "is_junction", lambda: False)():
            raise Refused("BUNDLE_LINK_REFUSED")
    if not current.resolve().is_relative_to(root.resolve()) or not stat.S_ISREG(
        current.stat().st_mode
    ):
        raise Refused("BUNDLE_REQUIRES_REGULAR_WORKSPACE_FILE")
    return current


def elf_header(path):
    with path.open("rb") as stream:
        header = stream.read(64)
    if (
        len(header) < 64
        or header[:6] != b"\x7fELF\x02\x01"
        or int.from_bytes(header[18:20], "little") != 62
    ):
        raise Refused("FROZEN_HOST_BINARY_PLATFORM_MISMATCH")
    return {"elfClassBits": 64, "byteOrder": "little", "machine": 62}


def checked_entry(root, source, member, expected=None, *, text=False, executable=False):
    relative(member)
    path = safe_file(root, source)
    size, digest = path.stat().st_size, file_sha(path)
    if expected is not None and (size, digest) != expected:
        raise Refused("PINNED_INPUT_BYTES_OR_SHA_MISMATCH")
    if text:
        if size > 8 * 1024**2:
            raise Refused("PUBLIC_TEXT_BUDGET_EXCEEDED")
        public_bytes(path.read_bytes())
    return Entry(source, member, size, digest, text, executable)


def static_identity(root):
    download, elf = load(safe_file(root, DOWNLOAD)), load(safe_file(root, ELF))
    if download.get(
        "url"
    ) != "https://download.docker.com/linux/static/stable/x86_64/docker-29.9.2.tgz" or (
        download.get("archiveBytes"),
        download.get("archiveSHA256"),
    ) != (DOCKER_BYTES, DOCKER_SHA):
        raise Refused("OFFICIAL_STATIC_DOWNLOAD_PROOF_MISMATCH")
    if (
        elf.get("status") != "VERIFIED_LOCAL_ELF_AND_ARCHIVE_METADATA_NOT_EXECUTED"
        or elf.get("archive", {}).get("sha256") != DOCKER_SHA
    ):
        raise Refused("STATIC_ELF_PROOF_REQUIRED")
    files = {row["name"]: row for row in download.get("files", [])}
    inspected = {row["name"]: row for row in elf.get("files", [])}
    if (
        set(files) != BINARY_NAMES
        or set(inspected) != BINARY_NAMES
        or len(download["files"]) != 8
        or len(elf["files"]) != 8
    ):
        raise Refused("EXACT_STATIC_BINARY_SET_REQUIRED")
    for name, row in files.items():
        proof = inspected[name]
        if (
            (proof.get("bytes"), proof.get("sha256")) != (row["bytes"], row["sha256"])
            or proof.get("symlink") is not False
            or proof.get("elfClassBits") != 64
            or proof.get("byteOrder") != "little"
            or proof.get("machine") != 62
            or proof.get("PT_INTERP") != []
            or proof.get("DT_NEEDED") != []
        ):
            raise Refused("STATIC_BINARY_ELF_METADATA_MISMATCH")
        checked_entry(
            root,
            STATIC + "/" + name,
            "_not_packed/" + name,
            (row["bytes"], row["sha256"]),
        )
        elf_header(safe_file(root, STATIC + "/" + name))
    tgz = safe_file(root, DOCKER_TGZ)
    if (tgz.stat().st_size, file_sha(tgz)) != (DOCKER_BYTES, DOCKER_SHA):
        raise Refused("STATIC_TGZ_PIN_MISMATCH")
    seen = set()
    with tarfile.open(tgz, "r:gz") as archive:
        for item in archive:
            if item.isdir() and item.name.rstrip("/") == "docker":
                continue
            if item.type not in {
                tarfile.REGTYPE,
                tarfile.AREGTYPE,
            } or not item.name.startswith("docker/"):
                raise Refused("STATIC_TGZ_UNAPPROVED_MEMBER")
            name = item.name.removeprefix("docker/")
            if name not in files or name in seen or item.size != files[name]["bytes"]:
                raise Refused("STATIC_TGZ_BINARY_SET_MISMATCH")
            with archive.extractfile(item) as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != files[name]["sha256"]:
                raise Refused("STATIC_TGZ_BINARY_HASH_MISMATCH")
            seen.add(name)
    if seen != BINARY_NAMES:
        raise Refused("STATIC_TGZ_MISSING_BINARY")
    return {
        "version": "29.9.2",
        "origin": download["url"],
        "archiveSHA256": DOCKER_SHA,
        "archiveBytes": DOCKER_BYTES,
        "binaryFiles": [files[name] for name in sorted(files)],
        "separatePublisherSignatureVerified": False,
        "executed": False,
    }


def plan(root=ROOT):
    result = load(safe_file(root, RESULT))
    source = load(safe_file(root, SOURCE_MANIFEST))
    verify(source)
    if (
        result.get("status") != "VERIFIED_IMAGE_EXPORT"
        or result.get("platform") != "linux/amd64"
        or result.get("sourceSHA256") != SOURCE
        or source["sourceSHA256"] != SOURCE
        or manifest(root) != source
    ):
        raise Refused("LATEST_FROZEN_BUILD_AND_CURRENT_SOURCE_REQUIRED")
    records, images = [], {}
    for key in ["lensflow-api", "postgres16", "nginx"]:
        proof = result["archives"][key]
        source_path = BUILD + "/" + key + ".docker.tar"
        if (
            proof.get("file") != source_path
            or proof.get("format") != "DOCKER_IMAGE_ARCHIVE"
        ):
            raise Refused("LATEST_DOCKER_ARCHIVE_REFERENCE_MISMATCH")
        entry = checked_entry(
            root,
            source_path,
            "images/" + key + ".docker.tar",
            (proof["archiveBytes"], proof["archiveSHA256"]),
        )
        parsed = verify_archive(
            safe_file(root, source_path),
            proof["configDigest"],
            SOURCE if key == "lensflow-api" else None,
            expected_rootfs=proof["rootfsDiffIds"],
        )
        records.append(entry)
        images[key] = {
            "dockerArchiveSHA256": entry.digest,
            "dockerArchiveBytes": entry.size,
            "configDigest": parsed["configDigest"],
            "localEngineImageId": proof["engineImageId"],
            "platform": "linux/amd64",
            "rootfsDiffIds": parsed["rootfsDiffIds"],
            "remoteLaunchReference": "NOT_VERIFIED_AFTER_IMPORT",
        }
    host = static_identity(root)
    plugin = load(safe_file(root, PLUGIN_PROOF))
    matches = [row for row in plugin.get("files", []) if row.get("file") == PLUGIN]
    if (
        len(matches) != 1
        or (matches[0].get("bytes"), matches[0].get("sha256"))
        != (PLUGIN_BYTES, PLUGIN_SHA)
        or matches[0].get("isoMember")
        != "usr/local/lib/docker/cli-plugins/docker-compose"
    ):
        raise Refused("COMPOSE_ISO_PROVENANCE_MISMATCH")
    records += [
        checked_entry(
            root, DOCKER_TGZ, "host/docker-29.9.2.tgz", (DOCKER_BYTES, DOCKER_SHA)
        ),
        checked_entry(
            root,
            PLUGIN,
            "host/docker-compose",
            (PLUGIN_BYTES, PLUGIN_SHA),
            executable=True,
        ),
    ]
    plugin_platform = elf_header(safe_file(root, PLUGIN))
    for path in CONFIG_PATHS:
        records.append(
            checked_entry(
                root,
                path,
                "config/" + path,
                text=True,
                executable=path.endswith("init-db.sh"),
            )
        )
    for path, member in [
        (RESULT, "evidence/build-result.json"),
        (SOURCE_MANIFEST, "evidence/source-manifest-v2.json"),
        (DOWNLOAD, "evidence/docker-static-download.json"),
        (ELF, "evidence/docker-static-elf.json"),
        (PLUGIN_PROOF, "evidence/compose-iso-provenance.json"),
    ]:
        records.append(checked_entry(root, path, member, text=True))
    by_path = {row["path"]: row for row in source["files"]}
    if (
        by_path["deploy/staging-v2/build/Dockerfile"]["sha256"]
        != result["dockerfileSHA256"]
        or by_path["deploy/staging-v2/build/requirements.lock"]["sha256"]
        != result["lockSHA256"]
    ):
        raise Refused("BUILD_RECIPE_SOURCE_DIGEST_MISMATCH")
    identity = {
        "format": FORMAT,
        "version": "release-candidate-01",
        "sourceFormat": "LENSFLOW_SOURCE_MANIFEST_V2",
        "sourceSHA256": SOURCE,
        "buildBatch": BATCH,
        "buildResultSHA256": file_sha(safe_file(root, RESULT)),
        "sourceManifestSHA256": file_sha(safe_file(root, SOURCE_MANIFEST)),
        "images": images,
        "hostEngine": host,
        "composePlugin": {
            **matches[0],
            **plugin_platform,
            "source": plugin["source"],
            "isoSHA256": plugin["isoSHA256"],
            "partOfOfficialDockerTGZ": False,
            "executedOnServer": False,
        },
        "dockerfileSHA256": result["dockerfileSHA256"],
        "requirementsSHA256": result["lockSHA256"],
        "localAPIManifestDigest": result["ociManifestDigest"],
        "localAPIConfigDigest": result["apiConfigDigest"],
        "remoteDeploymentApproved": False,
        "remoteUploadedBytes": 0,
        "remoteDaemonStarted": False,
        "remoteImageMappingVerified": False,
        "runtimePrivateFilesIncluded": False,
        "customerMediaIncluded": False,
        "liveDatabaseIncluded": False,
        "boundaries": [
            "Candidate packaging only; no SSH, upload, Docker or installation executed.",
            "Compose is the original candidate template, not a resolved remote launch configuration.",
            "Remote load/config/manifest/platform/launch-reference mapping remains mandatory after precise approval.",
            "lensflow.icu HTTPS/CDN is context only; no DNS/CDN/production Nginx/MySQL/mail change is authorized by this bundle.",
            "Static ELF metadata and frozen SHA do not prove target-kernel/cgroup/seccomp/network runtime compatibility.",
        ],
    }
    return records, identity


def tar_info(name, size, executable=False):
    relative(name)
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.mtime, info.uid, info.gid = (
        size,
        0o755 if executable else 0o644,
        0,
        0,
        0,
    )
    return info


def verify_outer(archive_path, expected):
    seen = set()
    with tarfile.open(archive_path, "r:") as archive:
        for item in archive:
            relative(item.name)
            if (
                item.name not in expected
                or item.name in seen
                or item.type not in {tarfile.REGTYPE, tarfile.AREGTYPE}
                or item.size != expected[item.name]["bytes"]
                or item.uid
                or item.gid
                or item.mtime
                or item.mode not in {0o644, 0o755}
            ):
                raise Refused("CANDIDATE_TAR_MEMBER_REFUSED")
            with archive.extractfile(item) as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            if digest != expected[item.name]["sha256"]:
                raise Refused("CANDIDATE_TAR_HASH_MISMATCH")
            seen.add(item.name)
    if seen != set(expected):
        raise Refused("CANDIDATE_TAR_MEMBER_MISSING")
    return {
        "format": "USTAR_REGULAR_FILES_ONLY",
        "members": len(seen),
        "payloadBytes": sum(row["bytes"] for row in expected.values()),
        "archiveBytes": archive_path.stat().st_size,
        "archiveSHA256": file_sha(archive_path),
        "extractedOrExecuted": False,
    }


def assemble(root, entries, identity, output, *, allowed=INPUTS):
    """Stream an already verified explicit plan. Tests use tiny allowlisted fixtures."""
    if not output.startswith("artifacts/staging-deploy-v3/release-candidate-"):
        raise Refused("NEW_RELEASE_CANDIDATE_DIRECTORY_REQUIRED")
    relative(output)
    destination = root
    for part in PurePosixPath(output).parts:
        destination = destination / part
        if (
            destination.is_symlink()
            or getattr(destination, "is_junction", lambda: False)()
        ):
            raise Refused("CANDIDATE_OUTPUT_LINK_REFUSED")
    if not destination.resolve().is_relative_to(root.resolve()):
        raise Refused("CANDIDATE_OUTPUT_ESCAPED_ROOT")
    destination.mkdir(parents=True, exist_ok=False)
    names = [entry.member for entry in entries]
    if len(set(names)) != len(names) or set(names) & {
        "MANIFEST.json",
        "README.md",
        "CHECKSUMS.sha256",
    }:
        raise Refused("CANDIDATE_MEMBER_COLLISION")
    files = {
        entry.member: {
            "bytes": entry.size,
            "sha256": entry.digest,
            "origin": entry.source,
        }
        for entry in entries
    }
    manifest_bytes = canonical({**identity, "payloadFiles": files})
    readme = (
        "# LensFlow V3 offline release candidate\n\n"
        f"Source: {identity['sourceSHA256']}\n\n"
        "This archive is a candidate, not a deployment approval or deployment result. "
        "Remote transfer/installation/import/startup have NOT been executed. "
        "Before use, approve exact host, directory, socket, namespace, resources, volumes, ports, "
        "migration, bounded synthetic business scope, rollback and time window.\n\n"
        "The three Docker archives require independent SHA, linux/amd64, config and rootfs verification after transfer. "
        "The local engine's image handle may be an OCI manifest/index; do not reuse it as a presumed remote config ID. "
        "The original Compose template retains variable placeholders and is NOT ready to launch on the server. "
        "Its relative init-db/Nginx paths are preserved under config/deploy. "
        "The Dockerfile and lock are provenance only; do not build or pip install on the shared server.\n\n"
        "host/docker-29.9.2.tgz is the official frozen static archive. host/docker-compose is a separate "
        "frozen Docker Desktop ISO extraction, not part of that TGZ. Neither proves target host runtime compatibility. "
        "No installer, daemon unit, runtime-private file, resolved .env, password, JWT, database, demo or customer media is included. "
        "No MySQL account, original website, mail, Nginx, DNS, CDN or TLS configuration may be modified using this candidate.\n"
    ).encode()
    public_bytes(manifest_bytes)
    public_bytes(readme)
    generated = {"MANIFEST.json": manifest_bytes, "README.md": readme}
    checksum_rows = {
        **files,
        **{
            name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in generated.items()
        },
    }
    generated["CHECKSUMS.sha256"] = "".join(
        f"{row['sha256']}  {name}\n" for name, row in sorted(checksum_rows.items())
    ).encode()
    expected = {
        **files,
        **{
            name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in generated.items()
        },
    }
    archive_path = destination / "lensflow-staging-v3-candidate.tar"
    with (
        archive_path.open("xb") as raw,
        tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as archive,
    ):
        for entry in sorted(entries, key=lambda row: row.member):
            path = safe_file(root, entry.source, allowed)
            if path.stat().st_size != entry.size or file_sha(path) != entry.digest:
                raise Refused("INPUT_CHANGED_BEFORE_PACKAGING")
            if entry.text:
                public_bytes(path.read_bytes())
            with path.open("rb") as source:
                archive.addfile(
                    tar_info(entry.member, entry.size, entry.executable), source
                )
            if file_sha(path) != entry.digest:
                raise Refused("INPUT_CHANGED_DURING_PACKAGING")
        for name, data in sorted(generated.items()):
            archive.addfile(tar_info(name, len(data)), io.BytesIO(data))
    verification = verify_outer(archive_path, expected)
    for name, data in generated.items():
        with (destination / name).open("xb") as stream:
            stream.write(data)
    write_new(
        destination / "bundle-identity.json",
        {
            "status": "VERIFIED_OFFLINE_RELEASE_CANDIDATE_ONLY",
            "sourceSHA256": identity["sourceSHA256"],
            "candidateManifestSHA256": hashlib.sha256(manifest_bytes).hexdigest(),
            "bundle": verification,
            "remoteUploadedBytes": 0,
            "remoteDeploymentApproved": False,
            "secretsIncluded": False,
        },
    )
    return {
        "directory": output,
        "directoryTotalBytes": sum(
            path.stat().st_size for path in destination.iterdir() if path.is_file()
        ),
        "sourceSHA256": identity["sourceSHA256"],
        **verification,
        "remoteUploadedBytes": 0,
        "remoteDeploymentApproved": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", default="artifacts/staging-deploy-v3/release-candidate-01"
    )
    args = parser.parse_args()
    entries, identity = plan()
    result = assemble(ROOT, entries, identity, args.output)
    if manifest()["sourceSHA256"] != SOURCE:
        raise Refused("FROZEN_PRODUCT_SOURCE_CHANGED_AFTER_PACKAGING")
    print(canonical(result).decode(), end="")


if __name__ == "__main__":
    main()
