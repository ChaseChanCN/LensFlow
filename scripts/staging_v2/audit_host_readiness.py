"""Pure technical admission analysis. Input assertions are not authorization or provenance."""

import math


def assess(data):
    # Collector authentication/provenance must be checked independently by the operator.
    reasons = []
    if data.get("captureTrusted") is not True:
        reasons.append("TRUSTED_POST_ROLLBACK_CAPTURE_REQUIRED")
    if data.get("identityVerified") is not True:
        reasons.append("INDEPENDENT_HOST_IDENTITY_REQUIRED")
    if data.get("rollbackScopeVerified") is not True:
        reasons.append("ROLLBACK_SCOPE_NOT_VERIFIED")
    if data.get("dataTimelineConsistent") is not True:
        reasons.append("ROLLBACK_CONSISTENCY_BLOCKED")
    services = data.get("services", {})
    if any(
        services.get(s) != "VERIFIED_HEALTHY"
        for s in ("web", "proxy", "mysql", "mail", "ssh")
    ):
        reasons.append("EXISTING_SERVICE_BLOCKER")
    r = data.get("resources", {})
    keys = (
        "totalMiB",
        "availableMiB",
        "originalPeakMiB",
        "daemonReserveMiB",
        "marginMiB",
        "imageImportPeakMiB",
        "imageImportDiskMiB",
        "diskFreeMiB",
        "inodeFreePercent",
        "swapUsedMiB",
        "swapInDelta",
        "swapOutDelta",
        "memoryPSI",
        "cpuPercent",
        "ioWaitPercent",
        "cpuPSI",
        "ioPSI",
        "ageSeconds",
        "windowSeconds",
    )
    valid = all(
        type(r.get(k)) in (int, float) and math.isfinite(r[k]) and r[k] >= 0
        for k in keys
    )
    if not valid or data.get("originalPeakVerified") is not True:
        reasons.append("RESOURCE_BASELINE_REQUIRED")
    else:
        # tmpfs is charged within cgroup caps, not added twice. Swap is never capacity.
        peak = max(448, r["imageImportPeakMiB"])
        if (
            r["ageSeconds"] > 300
            or r["windowSeconds"] < 900
            or r["daemonReserveMiB"] < 128
            or r["marginMiB"] < 256
            or r["availableMiB"] > r["totalMiB"]
            or r["originalPeakMiB"] > r["totalMiB"]
            or r["originalPeakMiB"] + r["daemonReserveMiB"] + r["marginMiB"] + peak
            > r["totalMiB"]
            or peak + r["daemonReserveMiB"] + r["marginMiB"] > r["availableMiB"]
            or r["swapUsedMiB"]
            or r["swapInDelta"]
            or r["swapOutDelta"]
            or r["memoryPSI"]
            or r["cpuPSI"] > 5
            or r["ioPSI"] > 5
            or r["cpuPercent"] > 50
            or r["ioWaitPercent"] > 5
            or r["inodeFreePercent"] < 10
            or r["diskFreeMiB"] < r["imageImportDiskMiB"] + 2048
        ):
            reasons.append("DEPLOYMENT_RESOURCE_BLOCKED")
    if data.get("ownershipVerified") is not True or data.get("portsUnused") is not True:
        reasons.append("RESOURCE_OWNERSHIP_OR_PORT_REQUIRED")
    return {
        "technicalReviewPassed": not reasons,
        "reasons": reasons,
        "deploymentAuthorized": False,
        "remoteLoadTests": "DISABLED",
        "warning": "Projected JSON cannot establish authority, host identity, or trusted capture",
    }
