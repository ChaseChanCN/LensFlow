"""Bind imported images to archive bytes, never to an untrusted tag alone."""

from scripts.staging_v2.image_archive import configuration

from .common import IMAGES, SOURCE, Refused, checked_digest


def compare(key, original, inspected, reexport):
    expected = IMAGES.get(key)
    if expected is None or not isinstance(inspected, dict):
        raise Refused("UNAPPROVED_IMAGE")
    actual_id = checked_digest(inspected.get("Id"))
    if (
        original["configDigest"] != expected["config"]
        or original["runtimeManifestDigest"] != expected["manifest"]
        or reexport["configDigest"] != expected["config"]
        or reexport["rootfsDiffIds"] != original["rootfsDiffIds"]
        or inspected.get("RootFS", {}).get("Layers") != original["rootfsDiffIds"]
        or inspected.get("Os") != "linux"
        or inspected.get("Architecture") != "amd64"
        or actual_id
        not in {expected["config"], expected["manifest"], expected["index"]}
    ):
        raise Refused("IMPORTED_IMAGE_CONTENT_MISMATCH")
    safe = configuration(
        {
            "os": inspected["Os"],
            "architecture": inspected["Architecture"],
            "config": inspected["Config"],
            "rootfs": {"type": "layers"},
        },
        SOURCE if key == "api" else None,
    )
    if safe != original["configuration"]:
        raise Refused("IMPORTED_IMAGE_CONFIGURATION_MISMATCH")
    return {
        "key": key,
        "imageId": actual_id,
        "platform": "linux/amd64",
        "configDigest": expected["config"],
        "runtimeManifestDigest": expected["manifest"],
        "originalRegistryIndexDigest": expected["index"],
        "rootfsDiffIds": original["rootfsDiffIds"],
        "alias": "lensflow-s1-deploy-v2/"
        + key
        + ":"
        + expected["config"].split(":")[1],
        "aliasIsLocatorOnly": True,
        "launchReference": actual_id,
        "configuration": safe,
        "registryPublication": "NOT_PERFORMED",
        "status": "PROJECTED_IMPORTED_CONTENT_MATCH",
    }
