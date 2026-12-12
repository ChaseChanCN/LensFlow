"""Versioned pure system-Engine baseline policy; no Docker, SSH or cleanup actions."""

import copy
import hashlib
import json
import re

from scripts.staging_v2.common import Refused

KINDS = ("containers", "networks", "volumes")
IDENTITY = (
    "ID",
    "DockerRootDir",
    "Driver",
    "CgroupDriver",
    "OSType",
    "Architecture",
    "ServerVersion",
)


def fingerprint(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def resource_id(kind, row):
    value = row.get("name") if kind == "volumes" else row.get("id")
    if not isinstance(value, str) or not value:
        raise Refused("SYSTEM_RESOURCE_ID_MISSING")
    return value


def resources(observation):
    if (
        observation.get("inventoryComplete") is not True
        or observation.get("systemEngineVerified") is not True
    ):
        raise Refused("SYSTEM_ENGINE_INVENTORY_INCOMPLETE")
    result = {}
    for kind in KINDS:
        component = observation.get(kind, {})
        rows = component.get("records")
        if (
            component.get("status") != "COMPLETE"
            or component.get("truncated") is not False
            or not isinstance(rows, list)
            or type(component.get("count")) is not int
            or component["count"] != len(rows)
        ):
            raise Refused("SYSTEM_RESOURCE_LIST_INCOMPLETE")
        result[kind] = {resource_id(kind, row): copy.deepcopy(row) for row in rows}
        if len(result[kind]) != len(rows):
            raise Refused("SYSTEM_RESOURCE_ID_DUPLICATED")
    return result


def new_baseline(observation, engine_id, namespace, owner, protected):
    """Protect exact pre-existing IDs; unknown resources need explicit protection."""
    if not re.fullmatch(r"lensflow_s1_[a-f0-9]{16}", namespace) or not re.fullmatch(
        r"s1-owned:[a-f0-9]{64}", owner
    ):
        raise Refused("NEW_SYSTEM_ENGINE_NAMESPACE_REQUIRED")
    current = resources(observation)
    info = observation.get("engine", {}).get("info", {})
    if (
        info.get("ID") != engine_id
        or not engine_id
        or any(k not in info for k in IDENTITY)
    ):
        raise Refused("SYSTEM_ENGINE_IDENTITY_MISMATCH")
    if info["OSType"] != "linux" or info["Architecture"] not in {"amd64", "x86_64"}:
        raise Refused("SYSTEM_ENGINE_PLATFORM_MISMATCH")
    if set(protected) != set(KINDS):
        raise Refused("EXACT_PROTECTED_RESOURCE_SETS_REQUIRED")
    for kind, rows in current.items():
        allowed = set(protected[kind])
        if not allowed.issubset(rows):
            raise Refused("PROTECTED_RESOURCE_NOT_FOUND")
        for identity, row in rows.items():
            names = row.get("names", []) + [row.get("name", "")]
            if row.get("project") == namespace or any(
                name.lstrip("/").startswith(namespace) for name in names
            ):
                raise Refused("SYSTEM_NAMESPACE_COLLISION")
            default_network = kind == "networks" and row.get("name") in {
                "bridge",
                "host",
                "none",
            }
            if not default_network and identity not in allowed:
                raise Refused("UNAPPROVED_EXISTING_SYSTEM_RESOURCE")
    return {
        "format": "LENSFLOW_SYSTEM_ENGINE_BASELINE_V1",
        "namespace": namespace,
        "owner": owner,
        "engine": {k: info[k] for k in IDENTITY},
        "resources": current,
        "resourceFingerprint": fingerprint(current),
        "deploymentAuthorized": False,
        "cleanupAllowed": False,
    }


def compare_baseline(baseline, observation, verified_owned=None):
    """Caller must verify owned image/labels/limits/cgroup before supplying IDs."""
    current = resources(observation)
    info = observation.get("engine", {}).get("info", {})
    if any(info.get(k) != v for k, v in baseline["engine"].items()):
        raise Refused("SYSTEM_ENGINE_BASELINE_CHANGED")
    owned = verified_owned or {k: [] for k in KINDS}
    if set(owned) != set(KINDS):
        raise Refused("EXACT_VERIFIED_OWNED_ID_SETS_REQUIRED")
    for kind in KINDS:
        expected = baseline["resources"][kind]
        allowed = set(owned[kind])
        if allowed.intersection(expected) or not allowed.issubset(current[kind]):
            raise Refused("OWNED_IDS_OVERLAP_OR_MISSING")
        if set(current[kind]) != set(expected) | allowed:
            raise Refused("UNEXPECTED_SYSTEM_RESOURCE")
        if any(current[kind][key] != value for key, value in expected.items()):
            raise Refused("PROTECTED_SYSTEM_RESOURCE_CHANGED")
    return {
        "status": "SYSTEM_ENGINE_BASELINE_PRESERVED",
        "cleanupAllowed": False,
        "deploymentAuthorized": False,
    }
