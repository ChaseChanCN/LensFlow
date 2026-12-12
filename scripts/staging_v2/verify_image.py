"""Validate a projected docker image-inspect object; never runs Docker itself."""

import re

from .common import Refused


def verify_image(data, source):
    if not isinstance(data, list) or len(data) != 1:
        raise Refused("ONE_IMAGE_REQUIRED")
    image = data[0]
    if (
        image.get("Os") != "linux"
        or image.get("Architecture") != "amd64"
        or not re.fullmatch(r"sha256:[0-9a-f]{64}", image.get("Id", ""))
    ):
        raise Refused("IMAGE_ID_OR_ARCHITECTURE_MISMATCH")
    config = image.get("Config", {})
    labels = config.get("Labels") or {}
    if (
        labels.get("org.lensflow.source.format") != "LENSFLOW_SOURCE_MANIFEST_V2"
        or labels.get("org.lensflow.source.sha256") != source
        or config.get("User") != "10001:10001"
        or config.get("Cmd") != ["python", "-m", "scripts.staging_v2.runtime", "serve"]
    ):
        raise Refused("IMAGE_CONFIGURATION_MISMATCH")
    digests = image.get("RepoDigests") or []
    if not all(re.fullmatch(r"[a-z0-9./:_-]+@sha256:[0-9a-f]{64}", d) for d in digests):
        raise Refused("IMAGE_REPO_DIGEST_INVALID")
    return {
        "status": "VERIFIED_IMAGE_METADATA_ONLY",
        "imageId": image["Id"],
        "repoDigests": digests,
        "sourceSHA256": source,
        "platform": "linux/amd64",
        "runtimeVerified": False,
        "digestKind": "OCI_REPO_DIGEST" if digests else "LOCAL_CONFIG_DIGEST_ONLY",
    }
