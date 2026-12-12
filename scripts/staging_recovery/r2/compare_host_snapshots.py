"""Fresh evidence inputs remain distinct from the historical 590MiB snapshot."""

from ..analyze_resource_budget import analyze
from .common import cli
from .validate_observation_provenance import validate


def compare(data, now=None):
    current = data.get("current", {})
    info = validate(current, now)
    if not info.get("ok") or not info.get("usableAsFreshMeasurement"):
        return {
            "ok": False,
            "status": "RESOURCE_BASELINE_REQUIRED",
            "provenance": info,
            "remoteLoadTests": "REMOTE_LOAD_TESTS_DISABLED",
            "safeConcurrency": None,
        }
    if current.get("kind") not in {"host", "console"}:
        return {"ok": False, "status": "HOST_MEASUREMENT_REQUIRED"}
    result = analyze(current.get("payload", {}))
    return {
        "ok": result.get("ok", False) and result.get("allowed", False),
        "status": result["status"],
        "resourceBudget": result,
        "historicalSnapshotSubstituted": False,
        "liveVerification": False,
        "provenance": info,
        "scope": "LOCAL_RESOURCE_INPUT_REVIEW_ONLY",
        "deploymentAuthorized": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(compare))
