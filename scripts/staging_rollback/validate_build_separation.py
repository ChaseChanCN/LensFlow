"""Check a future artifact plan only; do not build, pull, upload, or deploy."""

from scripts.staging_recovery.common import SHA

from .common import cli
from .verify_source_lineage import valid_member


def validate(data):
    if data.get("builderLocation") not in {"LOCAL_ISOLATED_BUILDER", "DEDICATED_BUILDER"}:
        return {"ok": False, "status": "SHARED_HOST_BUILD_FORBIDDEN"}
    if (
        data.get("network") != "none"
        or data.get("dependencyManifestVerified") is not True
        or data.get("automaticPull") is not False
        or data.get("requestedActions")
    ):
        return {"ok": False, "status": "BUILD_PLAN_REQUIRES_REVIEW"}
    if (
        not isinstance(data.get("contextFiles"), list)
        or not data["contextFiles"]
        or any(not isinstance(name, str) or not valid_member(name) for name in data["contextFiles"])
    ):
        return {"ok": False, "status": "UNSAFE_BUILD_CONTEXT"}
    if (
        data.get("sourceAlgorithm") not in {"LEGACY_S1_FOUR_DIRECTORIES", "S1R_CAPSULE_SOURCE_V1"}
        or not SHA.fullmatch(str(data.get("sourceSHA", "")))
        or not SHA.fullmatch(str(data.get("archiveSHA256", "")))
    ):
        return {"ok": False, "status": "ARTIFACT_LINEAGE_REQUIRED"}
    if data["sourceAlgorithm"] == "LEGACY_S1_FOUR_DIRECTORIES" and data.get(
        "legacyOrdering"
    ) not in {"POSIX_PATH_ORDER", "WINDOWS_PATH_ORDER"}:
        return {"ok": False, "status": "LEGACY_ORDERING_REQUIRED"}
    return {
        "ok": True,
        "status": "OFFLINE_BUILD_PLAN_INPUT_VALIDATED",
        "buildExecuted": False,
        "uploadAllowed": False,
        "deploymentAuthorized": False,
        "oldCandidateDirectDeploymentAllowed": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(validate))
