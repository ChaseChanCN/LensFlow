"""Compare a bounded projected inventory against a new exact expected namespace."""

import re

from .common import Refused


def verify_ownership(expected, inventory):
    ns, marker = expected.get("namespace", ""), expected.get("marker", "")
    if (
        not re.fullmatch(r"lensflow_s1_[a-f0-9]{16}", ns)
        or ns == "lensflow_s1_7559cb5ce249331c"
        or not re.fullmatch(r"s1-owned:[a-f0-9]{64}", marker)
        or expected.get("base") != "/opt/lensflow-staging-v2"
        or expected.get("socket") != "/opt/lensflow-staging-v2/docker.sock"
    ):
        raise Refused("NEW_EXCLUSIVE_TARGET_REQUIRED")
    if (
        inventory.get("baseIsLink") is not False
        or inventory.get("daemonDataRoot") != expected["base"] + "/docker-data"
        or inventory.get("daemonSocket") != expected["socket"]
        or inventory.get("marker") != marker
    ):
        raise Refused("DAEMON_OR_PATH_IDENTITY_MISMATCH")
    resources = inventory.get("resources")
    if not isinstance(resources, list) or len(resources) > 16:
        raise Refused("BOUNDED_INVENTORY_REQUIRED")
    allowed = {f"{ns}-{s}-1" for s in ("db", "api", "proxy")}
    allowed |= {
        f"{ns}_{s}" for s in ("pgdata", "media", "thumbnail_cache", "isolated", "edge")
    }
    seen = set()
    for item in resources:
        if (
            item.get("name") not in allowed
            or item["name"] in seen
            or item.get("owner") != marker
            or item.get("state") not in {"running", "stopped", "present"}
            or item.get("mountIsLink") is not False
        ):
            raise Refused("RESOURCE_IDENTITY_MISMATCH")
        mount = item.get("mountpoint")
        if (
            mount is not None
            and mount
            != expected["base"] + "/docker-data/volumes/" + item["name"] + "/_data"
        ):
            raise Refused("VOLUME_MOUNTPOINT_MISMATCH")
        seen.add(item["name"])
    return {
        "status": "PROJECTED_OWNERSHIP_MATCH_ONLY",
        "resources": len(resources),
        "cleanupAllowed": False,
        "deploymentAuthorized": False,
    }
