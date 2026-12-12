"""Keep approved service identities, technical observations and user confirmation separate."""

import re

from .common import capture_valid, cli


def validate(data, now=None):
    if not capture_valid(data, now):
        return {"ok": False, "status": "NOT_VERIFIED", "liveVerification": False}
    services = data.get("services", {})
    required = {"website", "mysql", "mail", "ssh"}
    if not isinstance(services, dict) or set(services) != required:
        return {"ok": False, "status": "EXISTING_SERVICE_IDENTITIES_REQUIRED"}
    missing, unhealthy = [], []
    for name, item in services.items():
        if (
            not isinstance(item, dict)
            or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", str(item.get("identity", "")))
            or item.get("health")
            not in {"VERIFIED_HEALTHY", "DEGRADED", "UNAVAILABLE", "NOT_VERIFIED"}
        ):
            return {"ok": False, "status": "EXISTING_SERVICE_IDENTITIES_REQUIRED"}
        if item["health"] in {"DEGRADED", "UNAVAILABLE"}:
            unhealthy.append(name)
        if item["health"] != "VERIFIED_HEALTHY" or item.get("userConfirmed") is not True:
            missing.append(name)
        if name == "website" and any(
            item.get(key) is not True
            for key in ("httpsChecked", "responseChecked", "keyFunctionChecked")
        ):
            missing.append(name)
    return {
        "ok": not missing,
        "status": "EXISTING_SERVICES_RECOVERY_PRIORITY"
        if unhealthy
        else "HEALTHY_SERVICE_INPUT_ONLY"
        if not missing
        else "NOT_VERIFIED",
        "unhealthyInInput": unhealthy,
        "missingConfirmation": sorted(set(missing)),
        "stopStagingPreparation": bool(missing),
        "liveVerification": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(validate))
