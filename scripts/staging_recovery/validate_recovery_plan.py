"""Offline policy validator, not an authorization source or remote executor."""

from datetime import datetime, timezone

from .analyze_resource_budget import analyze as analyze_budget
from .common import BASE, HOST, NAMESPACE, SHA, cli
from .validate_resource_identity import CONTAINERS, validate, validate_log_path

READ = {
    "host_summary",
    "existing_services_summary",
    "container_state",
    "database_catalog",
    "bounded_log",
}
RECOVER = {"stop_owned_audit_container", "start_owned_service", "restore_new_scratch"}
DEPLOY = {
    "deploy_owned_source",
    "build_owned_image",
    "recreate_owned_service",
    "migrate_owned_db",
    "configure_public_https",
}


def deny(reason):
    return {"ok": False, "allowed": False, "reason": reason, "remoteExecuted": False}


def validate_plan(data, now=None):
    now = now or datetime.now(timezone.utc)
    operation = data.get("operation")
    if operation not in READ | RECOVER | DEPLOY:
        return deny("OPERATION_NOT_ALLOWLISTED")
    if data.get("host") != HOST:
        return deny("UNEXPECTED_HOST")
    if any(key in data for key in ("command", "shell", "script", "argv", "exec")):
        return deny("ARBITRARY_COMMAND_FORBIDDEN")
    if data.get("mode") not in {"READ_ONLY_DIAGNOSTICS", "SCOPED_RECOVERY", "DEPLOYMENT"}:
        return deny("EXPLICIT_MODE_REQUIRED")
    if data["mode"] == "READ_ONLY_DIAGNOSTICS" and operation not in READ:
        return deny("READ_ONLY_REFUSES_WRITE")
    required_mode = (
        "READ_ONLY_DIAGNOSTICS"
        if operation in READ
        else ("SCOPED_RECOVERY" if operation in RECOVER else "DEPLOYMENT")
    )
    # Levels do not inherit one another's grants.
    grant = data.get("authorization", {})
    if (
        grant.get("level") != required_mode
        or data["mode"] != required_mode
        or grant.get("confirmedByHuman") is not True
        or not grant.get("reference")
        or grant.get("host") != HOST
        or grant.get("operation") != operation
        or grant.get("resource") != data.get("resource")
        or not data.get("resource")
    ):
        return deny("EXPLICIT_SCOPED_AUTHORIZATION_REQUIRED")
    try:
        issued = datetime.fromisoformat(grant["issuedAt"])
        expires = datetime.fromisoformat(grant["expiresAt"])
        valid = (
            issued.tzinfo is not None
            and expires.tzinfo is not None
            and issued <= now < expires
            and (expires - issued).total_seconds() <= 3600
        )
    except (KeyError, TypeError, ValueError):
        valid = False
    if not valid:
        return deny("EXPIRED_OR_INVALID_AUTHORIZATION")
    ssh = data.get("ssh", {})
    if (
        ssh.get("host") != HOST
        or ssh.get("port") != 22
        or not ssh.get("username")
        or ssh.get("hostFingerprint") != "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"
        or ssh.get("hostKeyIndependentlyVerified") is not True
    ):
        return deny("SSH_CONFIGURATION_OR_HOST_KEY_REQUIRED")
    for key in ("connectTimeoutSeconds", "bannerTimeoutSeconds", "commandTimeoutSeconds"):
        if type(ssh.get(key)) is not int or not 1 <= ssh[key] <= 10:
            return deny("BOUNDED_SSH_TIMEOUT_REQUIRED")
    if ssh.get("maxAttempts") != 1 or ssh.get("maxSessions") != 1:
        return deny("SSH_RETRY_OR_PARALLELISM_DENIED")
    if data.get("previousBannerTimeout") is True:
        return deny("BANNER_TIMEOUT_STOP_USE_CONSOLE")
    resource = data["resource"]
    valid_resource = (
        (operation in {"host_summary", "existing_services_summary"} and resource == HOST)
        or (operation == "bounded_log" and validate_log_path(resource))
        or (operation == "database_catalog" and resource == NAMESPACE + "_app")
        or (operation == "container_state" and resource in CONTAINERS)
        or (operation == "stop_owned_audit_container" and resource == NAMESPACE + "-pg16-audit-01")
        or (
            operation in {"start_owned_service", "recreate_owned_service"}
            and resource in {NAMESPACE + "-" + s + "-1" for s in ("db", "api", "proxy")}
        )
        or (operation == "restore_new_scratch" and resource == NAMESPACE + "_recovery_scratch")
        or (
            operation in {"deploy_owned_source", "build_owned_image", "migrate_owned_db"}
            and resource == NAMESPACE
        )
        or (operation == "configure_public_https" and resource == "lensflow.icu")
    )
    if not valid_resource:
        return deny("RESOURCE_NOT_ALLOWLISTED")
    if operation not in {"host_summary", "existing_services_summary"}:
        if not validate(data.get("identity", {}))["ok"]:
            return deny("RESOURCE_IDENTITY_REQUIRED")
    if operation in RECOVER | DEPLOY:
        if (
            data.get("existingServicesVerified") is not True
            or data.get("remoteState") != "VERIFIED_READ_ONLY"
            or not analyze_budget(data.get("resourceMeasurements", {})).get("allowed")
        ):
            return deny("REMOTE_STATE_AND_RESOURCE_BASELINE_REQUIRED")
        if (
            not data.get("risk")
            or not data.get("rollback")
            or data.get("backup", {}).get("complete") is not True
            or data["backup"].get("currentStateCaptured") is not True
            or not SHA.fullmatch(str(data["backup"].get("sha256", "")))
            or data["backup"].get("restoreVerified") is not True
        ):
            return deny("COMPLETE_BACKUP_RISK_AND_ROLLBACK_REQUIRED")
        if operation in DEPLOY and not SHA.fullmatch(str(data.get("currentRemoteSourceSHA", ""))):
            return deny("CURRENT_REMOTE_VERSION_REQUIRED")
        if operation == "restore_new_scratch" and data.get("scratchVerifiedEmptyOwned") is not True:
            return deny("EMPTY_OWNED_SCRATCH_REQUIRED")
        if (
            operation == "configure_public_https"
            and data.get("publicPrerequisitesVerified") is not True
        ):
            return deny("PUBLIC_HTTPS_PREREQUISITES_REQUIRED")
    return {
        "ok": True,
        "allowed": True,
        "status": "OFFLINE_PLAN_CHECK_ONLY",
        "authorizationActuallyVerified": False,
        "remoteExecuted": False,
        "executionCapability": "ABSENT",
        "base": BASE,
    }


if __name__ == "__main__":
    raise SystemExit(cli(validate_plan, needs_input=True))
