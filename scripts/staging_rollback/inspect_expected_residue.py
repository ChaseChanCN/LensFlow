"""Bounded supplied observations only; absence is never global cleanup proof."""

from scripts.staging_recovery.common import BASE, NAMESPACE, OWNER
from scripts.staging_recovery.validate_resource_identity import CONTAINERS

from .common import capture_valid, cli

EXPECTED = {BASE, BASE + "/docker/docker", BASE + "/docker.sock", BASE + "/data"}
EXPECTED |= CONTAINERS | {NAMESPACE + "_" + name for name in ("pgdata", "media", "thumbnail_cache")}


def inspect(data, now=None):
    unknown = {
        "ok": False,
        "status": "ROLLBACK_RESIDUE_UNKNOWN",
        "liveVerification": False,
        "cleanupAuthorized": False,
        "globalAbsenceProven": False,
    }
    if not capture_valid(data, now):
        return unknown
    approved = data.get("checkedScope", [])
    rows = data.get("observations", [])
    if (
        not isinstance(approved, list)
        or not approved
        or len(approved) > len(EXPECTED)
        or any(not isinstance(name, str) or name not in EXPECTED for name in approved)
        or len(set(approved)) != len(approved)
        or not isinstance(rows, list)
        or len(rows) != len(approved)
    ):
        return unknown
    if {item.get("target") for item in rows} != set(approved):
        return unknown
    present = []
    for item in rows:
        if type(item.get("exists")) is not bool:
            return unknown
        if item.get("symlink") is True:
            return {**unknown, "status": "RESIDUE_IDENTITY_MISMATCH", "stop": True}
        if item["exists"]:
            present.append(item["target"])
            if item.get("owner") != OWNER:
                return {**unknown, "status": "RESIDUE_IDENTITY_MISMATCH", "stop": True}
            if item["target"] in CONTAINERS and item.get("state") not in {
                "running",
                "exited",
                "created",
                "paused",
            }:
                return unknown
            if item["target"].startswith(NAMESPACE + "_"):
                expected = BASE + "/data/volumes/" + item["target"] + "/_data"
                if item.get("mountpoint") != expected or item.get("composeProject") != NAMESPACE:
                    return {**unknown, "status": "RESIDUE_IDENTITY_MISMATCH", "stop": True}
    return {
        "ok": True,
        "status": "PARTIAL_ROLLBACK_RESIDUE" if present else "CLEAN_ROLLBACK_OBSERVED",
        "classificationScope": "OFFLINE_INPUT_ONLY_LIMITED_TO_CHECKED_SCOPE",
        "checkedScope": approved,
        "presentInInput": present,
        "unexaminedHistoricalTargets": sorted(EXPECTED - set(approved)),
        "globalAbsenceProven": False,
        "liveVerification": False,
        "cleanupAuthorized": False,
        "defaultDockerFallbackAllowed": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(inspect))
