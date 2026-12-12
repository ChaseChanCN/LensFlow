"""Read and hash existing archives; no extraction, Docker, build or network."""

import json
import tarfile

from scripts.staging_v2.build_manifest import manifest, verify
from scripts.staging_v2.common import file_sha, path_under

DELIVERY = "artifacts/staging-build/docker-ready-20261024-01/delivery"


def inspect(root):
    base = path_under(root, DELIVERY)
    frozen = json.loads((base / "manifests/source-manifest.json").read_text())
    verify(frozen)
    current = manifest(root)
    if current != frozen:
        raise ValueError("SOURCE_CHANGED")
    images = json.loads((base / "manifests/images.json").read_text())
    records, layers = [], {}
    for item in images["images"]:
        path = path_under(base, item["file"])
        if path.stat().st_size != item["bytes"] or file_sha(path) != item["sha256"]:
            raise ValueError("FROZEN_IMAGE_CHANGED")
        records.append(item)
        # OCI and Docker API archives represent the same image. Count Docker once.
        if item["format"] != "DOCKER_IMAGE_ARCHIVE":
            continue
        with tarfile.open(path) as outer:
            manifests = json.load(outer.extractfile("manifest.json"))
            for entry in manifests:
                for layer in entry["Layers"]:
                    if layer in layers:
                        continue
                    with (
                        outer.extractfile(layer) as blob,
                        tarfile.open(fileobj=blob, mode="r|*") as inner,
                    ):
                        payload = count = 0
                        for member in inner:
                            count += 1
                            if member.isfile():
                                payload += member.size
                            if count > 250000:
                                raise ValueError("LAYER_MEMBER_BUDGET")
                    layers[layer] = {
                        "regularFilePayloadBytes": payload,
                        "memberCount": count,
                    }
    return {
        "status": "VERIFIED_FROZEN_SOURCE_AND_ARCHIVE_BYTES",
        "sourceSHA256": current["sourceSHA256"],
        "sourceFileCount": len(current["files"]),
        "images": records,
        "allFourArchiveBytes": sum(x["bytes"] for x in records),
        "uniqueLayers": layers,
        "derivedLayerPayloadBytes": sum(
            x["regularFilePayloadBytes"] for x in layers.values()
        ),
        "actualDiskUsageMeasured": False,
        "dockerExecuted": False,
        "imagesRebuilt": False,
    }
