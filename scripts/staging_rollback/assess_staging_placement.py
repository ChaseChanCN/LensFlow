"""Plan build/runtime separation; JSON cannot authorize a cloud bill or deployment."""

from .audit_rollback_scope import audit
from .common import capture_valid, cli
from .compare_pre_post_rollback import compare
from .validate_legacy_services import validate


def assess(data, now=None):
    if data.get("requestedActions"):
        return {
            "ok": False,
            "status": "ACTION_NOT_AUTHORIZED",
            "deploymentAuthorized": False,
            "cloudCreationAllowed": False,
            "dnsOrAcmeAllowed": False,
        }
    services = validate(data.get("serviceEvidence", {}), now)
    rollback = audit(data.get("rollbackEvidence", {}), now)
    resources = compare(data.get("resourceEvidence", {}), now)
    if services["status"] == "EXISTING_SERVICES_RECOVERY_PRIORITY":
        choice = "PRIORITIZE_EXISTING_SERVICE_RECOVERY"
    elif rollback.get("stopDeploymentPreparation"):
        choice = "COMPLETE_REMOTE_BASELINE_FIRST"
    elif data.get("needsPersistentDeviceHTTPS") is True:
        choice = "PREPARE_DEDICATED_STAGING"
    else:
        choice = "LOCAL_STAGING_ONLY"
    shared_review = (
        services.get("ok")
        and resources.get("ok")
        and rollback.get("ok")
        and capture_valid(data.get("resourceEvidence", {}), now)
    )
    return {
        "ok": True,
        "status": "PROVISIONAL_ARCHITECTURE_RECOMMENDATION",
        "nextAction": choice,
        "architectureCommitted": False,
        "options": {
            "A": {
                "name": "LOCAL_DEVELOPMENT_STAGING",
                "fit": "PREFERRED_FOR_BUILD_AND_REGRESSION",
                "runtimeValidated": False,
                "publicDeviceHTTPS": "REQUIRES_SEPARATE_SOLUTION",
            },
            "B": {
                "name": "DEDICATED_TEST_STAGING",
                "fit": "PREFERRED_FOR_PERSISTENT_DEVICE_TESTING",
                "available": False,
                "cost": "NOT_QUOTED",
                "purchaseAuthorized": False,
            },
            "C": {
                "name": "SHARED_LOW_RESOURCE_STAGING",
                "fit": "NOT_DEFAULT",
                "inputPrerequisitesForReview": bool(shared_review),
                "deployAllowed": False,
            },
        },
        "buildOnSharedHostAllowed": False,
        "remoteLoadTests": "REMOTE_STAGING_LOAD_TESTS_DISABLED",
        "cloudCreationAllowed": False,
        "dnsOrAcmeAllowed": False,
        "deploymentAuthorized": False,
        "currentRemoteSource": "UNKNOWN_AFTER_ROLLBACK",
        "runtimeStartAuthorizedByThisResult": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(assess))
