"""Independent streaming Docker/OCI archive verifier; never loads or extracts images."""

import argparse
import gzip
import hashlib
import json
import re
import tarfile
from pathlib import PurePosixPath

from .common import (
    ROOT,
    Refused,
    canonical,
    file_sha,
    path_under,
    public_bytes,
    relative,
    sha,
    write_new,
)

MAX_LAYER = 2 * 1024**3


def digest_stream(stream, limit=MAX_LAYER):
    h, count = hashlib.sha256(), 0
    while chunk := stream.read(1048576):
        count += len(chunk)
        if count > limit:
            raise Refused("IMAGE_LAYER_BUDGET")
        h.update(chunk)
    return "sha256:" + h.hexdigest()


def configuration(config, source=None):
    public_bytes(canonical(config))
    if config.get("os") != "linux" or config.get("architecture") != "amd64":
        raise Refused("ARCHIVE_ARCHITECTURE_MISMATCH")
    body = config.get("config") or {}
    names = []
    for item in body.get("Env") or []:
        name, _, value = item.partition("=")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise Refused("INVALID_IMAGE_ENV_NAME")
        if value and re.search(
            r"(?i)(password|appsecret|app_secret|secret_key|access_token|api_key|jwt_secret)",
            name,
        ):
            raise Refused("IMAGE_BAKED_CREDENTIAL_REFUSED")
        names.append(name)
    for row in config.get("history", []):
        command = row.get("created_by", "")
        if re.search(
            r"(?i)(?:PASSWORD|APP_SECRET|JWT_SECRET_KEY|ACCESS_TOKEN|API_KEY)\s*=\s*[^\s]+",
            command,
        ):
            raise Refused("IMAGE_HISTORY_CREDENTIAL_REFUSED")
        if "-----BEGIN " in command and "PRIVATE KEY-----" in command:
            raise Refused("IMAGE_HISTORY_CREDENTIAL_REFUSED")
    if source:
        labels = body.get("Labels") or {}
        if (
            body.get("User") != "10001:10001"
            or body.get("Entrypoint") not in (None, [])
            or body.get("WorkingDir") != "/app/backend"
            or body.get("Cmd")
            != ["python", "-m", "scripts.staging_v2.runtime", "serve"]
            or labels.get("org.lensflow.source.sha256") != source
            or labels.get("org.lensflow.source.format") != "LENSFLOW_SOURCE_MANIFEST_V2"
        ):
            raise Refused("ARCHIVE_API_SOURCE_OR_ENTRYPOINT_MISMATCH")
    return {
        "os": "linux",
        "architecture": "amd64",
        "user": body.get("User"),
        "entrypoint": body.get("Entrypoint"),
        "command": body.get("Cmd"),
        "workingDirectory": body.get("WorkingDir"),
        "environmentNames": sorted(names),
        "rootfsType": config.get("rootfs", {}).get("type"),
        "sourceLabelVerified": bool(source),
    }


def verify_archive(path, expected_config=None, source=None, *, expected_rootfs=None):
    if path.stat().st_size > 8 * 1024**3:
        raise Refused("IMAGE_ARCHIVE_BUDGET")
    with tarfile.open(path, "r:*") as archive:
        entries = {}
        total = 0
        for member in archive:
            name = member.name.rstrip("/")
            relative(name)
            if (
                name in entries
                or member.issym()
                or member.islnk()
                or not (member.isfile() or member.isdir())
            ):
                raise Refused("UNSAFE_IMAGE_ARCHIVE_MEMBER")
            if len(entries) >= 10000 or member.size > MAX_LAYER:
                raise Refused("IMAGE_ARCHIVE_MEMBER_BUDGET")
            total += member.size
            if total > 8 * 1024**3:
                raise Refused("IMAGE_ARCHIVE_BUDGET")
            entries[name] = member

        def read(name, limit=8 * 1048576):
            relative(name)
            item = entries.get(name)
            if item is None or not item.isfile() or item.size > limit:
                raise Refused("IMAGE_ARCHIVE_RECORD_MISSING")
            with archive.extractfile(item) as stream:
                return stream.read()

        def layer(name, compressed=False):
            item = entries.get(name)
            if item is None or not item.isfile():
                raise Refused("IMAGE_LAYER_MISSING")
            with archive.extractfile(item) as stream:
                if compressed:
                    with gzip.GzipFile(fileobj=stream) as raw:
                        actual = digest_stream(raw)
                else:
                    actual = digest_stream(stream)
            try:
                with archive.extractfile(item) as stream:
                    raw = gzip.GzipFile(fileobj=stream) if compressed else stream
                    with tarfile.open(fileobj=raw, mode="r|") as filesystem:
                        total_size = 0
                        for count, entry in enumerate(filesystem, 1):
                            p = PurePosixPath(entry.name)
                            total_size += entry.size
                            if (
                                p.is_absolute()
                                or ".." in p.parts
                                or count > 500000
                                or total_size > MAX_LAYER
                            ):
                                raise Refused("UNSAFE_LAYER_TAR_PATH_OR_BUDGET")
            except tarfile.TarError as exc:
                raise Refused("INVALID_IMAGE_LAYER_TAR") from exc
            return actual

        manifest_digests = []
        if "oci-layout" in entries and "manifest.json" not in entries:
            if json.loads(read("oci-layout")) != {"imageLayoutVersion": "1.0.0"}:
                raise Refused("OCI_LAYOUT_VERSION_UNSUPPORTED")
            index = json.loads(read("index.json"))
            if (
                index.get("schemaVersion") != 2
                or not 1 <= len(index.get("manifests", [])) <= 32
            ):
                raise Refused("BOUNDED_OCI_INDEX_REQUIRED")

            def descriptor(value, budget=8 * 1048576):
                if value.get("urls") or not re.fullmatch(
                    r"sha256:[0-9a-f]{64}", value.get("digest", "")
                ):
                    raise Refused("OCI_DESCRIPTOR_INVALID")
                name = "blobs/sha256/" + value["digest"][7:]
                item = entries.get(name)
                if item is None or item.size != value.get("size"):
                    raise Refused("OCI_DESCRIPTOR_SIZE_MISMATCH")
                with archive.extractfile(item) as stream:
                    actual = digest_stream(stream)
                if actual != value["digest"]:
                    raise Refused("OCI_BLOB_DIGEST_MISMATCH")
                return name, read(name, budget) if item.size <= budget else None

            index_chain = ["sha256:" + sha(read("index.json"))]
            while (
                len(index["manifests"]) == 1
                and index["manifests"][0].get("mediaType")
                == "application/vnd.oci.image.index.v1+json"
            ):
                if len(index_chain) >= 4:
                    raise Refused("OCI_INDEX_NESTING_BUDGET")
                nested = index["manifests"][0]
                _, raw_index = descriptor(nested)
                index = json.loads(raw_index)
                if (
                    index.get("schemaVersion") != 2
                    or not 1 <= len(index.get("manifests", [])) <= 32
                ):
                    raise Refused("OCI_NESTED_INDEX_INVALID")
                index_chain.append(nested["digest"])
            runtime = [
                d
                for d in index["manifests"]
                if d.get("annotations", {}).get("vnd.docker.reference.type")
                != "attestation-manifest"
            ]
            if len(runtime) != 1:
                raise Refused("ONE_RUNTIME_PLATFORM_REQUIRED")
            selected = runtime[0]
            if selected.get("platform") and (
                selected["platform"].get("os") != "linux"
                or selected["platform"].get("architecture") != "amd64"
            ):
                raise Refused("OCI_PLATFORM_METADATA_MISMATCH")
            attestations = []
            for extra in index["manifests"]:
                if extra is selected:
                    continue
                annotations = extra.get("annotations", {})
                if (
                    annotations.get("vnd.docker.reference.type")
                    != "attestation-manifest"
                    or annotations.get("vnd.docker.reference.digest")
                    != selected["digest"]
                    or extra.get("mediaType")
                    != "application/vnd.oci.image.manifest.v1+json"
                ):
                    raise Refused("OCI_ATTESTATION_REFERENCE_INVALID")
                _, payload = descriptor(extra)
                statement = json.loads(payload)
                if statement.get("schemaVersion") != 2:
                    raise Refused("OCI_ATTESTATION_MANIFEST_INVALID")
                descriptor(statement["config"])
                for blob in statement.get("layers", []):
                    if blob.get("mediaType") != "application/vnd.in-toto+json":
                        raise Refused("OCI_ATTESTATION_MEDIA_TYPE_UNSUPPORTED")
                    _, data = descriptor(blob)
                    public_bytes(data)
                    json.loads(data)
                attestations.append(extra["digest"])
            if (
                selected.get("mediaType")
                != "application/vnd.oci.image.manifest.v1+json"
            ):
                raise Refused("OCI_NESTED_INDEX_OR_MEDIA_TYPE_UNSUPPORTED")
            _, raw_manifest = descriptor(selected)
            manifest = json.loads(raw_manifest)
            manifest_digests.append(selected["digest"])
            if manifest.get("schemaVersion") != 2:
                raise Refused("OCI_MANIFEST_VERSION_UNSUPPORTED")
            if (
                manifest["config"].get("mediaType")
                != "application/vnd.oci.image.config.v1+json"
            ):
                raise Refused("OCI_CONFIG_MEDIA_TYPE_UNSUPPORTED")
            _, config_bytes = descriptor(manifest["config"])
            computed = []
            for item in manifest.get("layers", []):
                name, _ = descriptor(item, 0)
                media = item.get("mediaType")
                if media not in {
                    "application/vnd.oci.image.layer.v1.tar",
                    "application/vnd.oci.image.layer.v1.tar+gzip",
                }:
                    raise Refused("OCI_LAYER_MEDIA_TYPE_UNSUPPORTED")
                computed.append(layer(name, compressed=media.endswith("+gzip")))
            format_name = "OCI_IMAGE_LAYOUT_ARCHIVE"
            index_digest = "sha256:" + sha(read("index.json"))
        elif "manifest.json" in entries:
            records = json.loads(read("manifest.json"))
            if not isinstance(records, list) or len(records) != 1:
                raise Refused("ONE_DOCKER_IMAGE_REQUIRED")
            record = records[0]
            config_bytes = read(record["Config"])
            computed = []
            for name in record.get("Layers", []):
                member = entries.get(name)
                if member is None or not member.isfile():
                    raise Refused("IMAGE_LAYER_MISSING")
                with archive.extractfile(member) as stream:
                    compressed = stream.read(2) == b"\x1f\x8b"
                computed.append(layer(name, compressed))
            format_name, index_digest, attestations, index_chain = (
                "DOCKER_IMAGE_ARCHIVE",
                None,
                [],
                [],
            )
        else:
            raise Refused("NOT_AN_IMAGE_ARCHIVE")
        config = json.loads(config_bytes)
        identity = "sha256:" + sha(config_bytes)
        if expected_config is not None and identity != expected_config:
            raise Refused("ARCHIVE_CONFIG_DIGEST_MISMATCH")
        if (
            config.get("rootfs", {}).get("type") != "layers"
            or config["rootfs"].get("diff_ids") != computed
        ):
            raise Refused("ROOTFS_DIFF_ID_MISMATCH")
        if expected_rootfs is not None and computed != expected_rootfs:
            raise Refused("ARCHIVE_ENGINE_ROOTFS_MISMATCH")
        safe_config = configuration(config, source)
        return {
            "status": "VERIFIED_ARCHIVE_STRUCTURE_AND_CONTENT",
            "format": format_name,
            "archiveSHA256": file_sha(path),
            "archiveBytes": path.stat().st_size,
            "configDigest": identity,
            "rootfsDiffIds": computed,
            "ociManifestDigests": manifest_digests,
            "ociIndexJSONDigest": index_digest,
            "ociIndexDigestChain": index_chain,
            "attestationManifestDigests": attestations,
            "registryDigest": "REGISTRY_DIGEST_NOT_AVAILABLE",
            "layers": len(computed),
            "configuration": safe_config,
            "runtimeExecuted": False,
            "imageSourceFilesVerified": False,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True)
    parser.add_argument(
        "--expected-config",
        "--expected-id",
        dest="expected_config",
        help="OCI config digest; never a containerd index/image handle",
    )
    parser.add_argument("--source")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if not args.archive.startswith("artifacts/staging-build/") or not (
        args.output.startswith("docs/staging-build/evidence/")
        or args.output.startswith("docs/staging-build/batches/")
    ):
        raise Refused("BUILD_OUTPUT_SCOPE_REQUIRED")
    value = verify_archive(
        path_under(ROOT, args.archive), args.expected_config, args.source
    )
    write_new(path_under(ROOT, args.output), value)
    print(canonical(value).decode(), end="")


if __name__ == "__main__":
    main()
