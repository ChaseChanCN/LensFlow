"""Exact scoped container/volume identity; no deletion capability."""

import re

from .common import Refused, checked_digest, owned


def container(item, namespace, owner, image_id):
    owned(item.get("labels", {}), namespace, owner)
    if (
        not re.fullmatch(r"[a-f0-9]{64}", item.get("id", ""))
        or item.get("image") != checked_digest(image_id)
        or item.get("oomKilled") is not False
        or item.get("restartCount") != 0
        or item.get("state") not in {"created", "running", "exited"}
    ):
        raise Refused("CONTAINER_ID_IMAGE_OR_HEALTH_MISMATCH")
    return {
        "status": "PROJECTED_EXACT_CONTAINER_MATCH",
        "stopOrDeleteAuthorized": False,
    }


def volume(item, namespace, owner):
    if (
        item.get("name")
        not in {namespace + "_" + n for n in ("pgdata", "media", "thumbnail_cache")}
        or item.get("labels", {}).get("lensflow.s1.owner") != owner
        or item.get("labels", {}).get("com.docker.compose.project") != namespace
        or item.get("isLink") is not False
        or item.get("existingBeforeDeployment") is not False
    ):
        raise Refused("VOLUME_OWNERSHIP_OR_FRESHNESS_MISMATCH")
    return {"status": "PROJECTED_NEW_VOLUME_MATCH", "cleanupAllowed": False}
