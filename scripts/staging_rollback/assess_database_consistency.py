"""Reuse bounded R2 catalog rules, without treating historical OID as current proof."""

from scripts.staging_recovery.r2.project_remote_evidence import pg

from .common import capture_valid, cli


def assess(data, now=None):
    if not capture_valid(data, now):
        return {
            "ok": False,
            "status": "POST_ROLLBACK_DATABASE_NOT_VERIFIED",
            "dataIntegrity": "NOT_VERIFIED",
            "restoreAllowed": False,
        }
    if data.get("serviceRecoveryPointsMatched") is not True:
        return {
            "ok": False,
            "status": "DATA_TIMELINE_REVIEW_REQUIRED",
            "stopDeploymentPreparation": True,
            "restoreAllowed": False,
        }
    result = pg(data.get("catalog", {}))
    return {
        "ok": result.get("ok", False),
        "status": result["status"],
        "catalogInput": result,
        "backupStatus": "INPUT_REFERENCE_ONLY"
        if data.get("backupPresent") is True
        else "BACKUP_NOT_VERIFIED",
        "restoreAllowed": False,
        "migrationAllowed": False,
        "liveVerification": False,
        "historicalOIDAloneAccepted": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(assess))
