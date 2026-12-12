"""Reuse the existing conservative budget; observations are not human authority."""

import math

from scripts.staging_v2.audit_host_readiness import assess


def admission(data):
    review = assess(data)
    reasons = list(review["reasons"])
    r = data.get("resources", {})
    available = r.get("availableMiB")
    if type(available) in (int, float) and math.isfinite(available) and available < 832:
        reasons.append("HOST_BELOW_832_MIB_MINIMUM")
    if data.get("additionalPostgresInstances", 0) or data.get(
        "remoteLoadTestRequested"
    ):
        reasons.append("EXTRA_PG_OR_REMOTE_LOAD_TEST_REFUSED")
    if data.get("importTransientSpaceVerified") is not True:
        reasons.append("IMPORT_TEMPORARY_DISK_BUDGET_REQUIRED")
    if data.get("dockerDaemonOverheadVerified") is not True:
        reasons.append("DOCKER_DAEMON_BUDGET_REQUIRED")
    return {
        "status": "PROJECTED_RESOURCE_ADMISSION_MATCH"
        if not reasons
        else "HOST_RESOURCE_ADMISSION_FAILED",
        "reasons": sorted(set(reasons)),
        "minimumAvailableMiB": 832,
        "applicationSteadyCapsMiB": 448,
        "deploymentAuthorized": False,
        "captureProvenanceMustBeVerifiedSeparately": True,
        "sharedHostLoadTests": "DISABLED",
    }
