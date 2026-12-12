"""Combine technical gates. This program never grants authorization or executes changes."""

from .audit_host_readiness import assess


def review(host, build, ownership=False, source_verified=False):
    host_result = assess(host)
    reasons = list(host_result["reasons"])
    if (
        build.get("status") != "LOCAL_BUILD_READY"
        or build.get("imageSourceCheckExitCode") != 0
    ):
        reasons.append("VERIFIED_LOCAL_IMAGE_REQUIRED")
    if not source_verified:
        reasons.append("SOURCE_CONTEXT_VERIFICATION_REQUIRED")
    if not ownership:
        reasons.append("EXCLUSIVE_RESOURCE_VERIFICATION_REQUIRED")
    return {
        "status": "TECHNICAL_REVIEW_PASSED"
        if not reasons
        else "REMOTE_PREFLIGHT_BLOCKED",
        "reasons": reasons,
        "deploymentAuthorized": False,
        "executionPerformed": False,
        "automaticCleanupAllowed": False,
    }
