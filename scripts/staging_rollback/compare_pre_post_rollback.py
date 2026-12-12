"""Never reuse the old address, host key or single resource snapshot after rollback."""

from scripts.staging_recovery.analyze_resource_budget import analyze

from .common import capture_valid, cli


def compare(data, now=None):
    if not capture_valid(data, now) or data["capture"]["source"] == "SYNTHETIC":
        return {
            "ok": False,
            "status": "REMOTE_BASELINE_NOT_VERIFIED",
            "resourceStatus": "RESOURCE_BASELINE_REQUIRED",
            "safeConcurrency": None,
            "remoteLoadTests": "REMOTE_STAGING_LOAD_TESTS_DISABLED",
        }
    budget = analyze(data.get("measurements", {}))
    return {
        "ok": budget.get("allowed", False),
        "status": budget["status"],
        "resourceBudget": budget,
        "historicalSnapshotReused": False,
        "liveVerification": False,
        "deploymentAuthorized": False,
        "remoteLoadTests": "REMOTE_STAGING_LOAD_TESTS_DISABLED",
    }


def authorization_status(data):
    # No JSON field is a new human grant; no remote execution exists in RB.
    return {
        "ok": False,
        "status": "REMOTE_READONLY_AUTHORIZATION_REQUIRED",
        "postRollbackGrant": False,
        "oldHostKeyReused": False,
        "oldAddressTreatedAsCurrent": False,
        "connectionAttempts": 0,
    }


if __name__ == "__main__":
    raise SystemExit(cli(compare))
