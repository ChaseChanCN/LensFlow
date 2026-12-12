"""User-reported rollback is not proof of restored disks, data or host identity."""

from scripts.staging_recovery.r2.common import instant

from .common import capture_valid, cli


def audit(data, now=None):
    base = {
        "userReportedRollback": data.get("userReportedRollback") is True,
        "liveVerification": False,
        "remoteAuthorizationProven": False,
    }
    if not capture_valid(data, now):
        return {**base, "ok": False, "status": "ROLLBACK_SCOPE_NOT_VERIFIED"}
    scope = data.get("scope", {})
    kind = scope.get("type")
    if (
        kind not in {"system_disk_snapshot", "all_disks_snapshot", "os_reinstall"}
        or not scope.get("receiptId")
        or scope.get("diskInventoryComplete") is not True
    ):
        return {**base, "ok": False, "status": "ROLLBACK_SCOPE_NOT_VERIFIED"}
    try:
        executed = instant(data["capture"]["rollbackCompletedAt"])
        snapshot = instant(scope["snapshotCreatedAt"]) if kind != "os_reinstall" else None
        if snapshot is not None and snapshot > executed:
            return {**base, "ok": False, "status": "ROLLBACK_TIME_INCONSISTENT"}
        disks = scope.get("disks", [])
        if (
            not isinstance(disks, list)
            or not disks
            or len(disks) > 16
            or len({disk.get("id") for disk in disks}) != len(disks)
            or not any(disk.get("role") == "system" for disk in disks)
        ):
            return {**base, "ok": False, "status": "DISK_SCOPE_REQUIRED"}
        points = []
        partial = False
        snapshot_mismatch = False
        for disk in disks:
            if (
                not disk.get("id")
                or disk.get("role") not in {"system", "data"}
                or type(disk.get("rolledBack")) is not bool
            ):
                return {**base, "ok": False, "status": "DISK_SCOPE_REQUIRED"}
            point = instant(disk.get("stateAsOf"))
            if point > instant(data["capture"]["collectedAt"]):
                return {**base, "ok": False, "status": "ROLLBACK_TIME_INCONSISTENT"}
            points.append(point)
            partial = partial or disk["rolledBack"] is False
            snapshot_mismatch = snapshot_mismatch or (
                disk["rolledBack"] and snapshot is not None and point != snapshot
            )
        epochs = data.get("serviceRecoveryPoints", {})
        service_points = [instant(value) for value in epochs.values()]
    except (ValueError, KeyError):
        return {**base, "ok": False, "status": "ROLLBACK_TIME_NOT_VERIFIED"}
    risks = []
    if partial:
        risks.append("DISKS_NOT_ALL_ROLLED_BACK")
    if len(set(points)) > 1:
        risks.append("MIXED_DISK_RECOVERY_POINTS")
    if snapshot_mismatch:
        risks.append("SNAPSHOT_RECOVERY_POINT_MISMATCH")
    if not {"website", "mysql", "mail"}.issubset(epochs):
        risks.append("SERVICE_RECOVERY_POINTS_NOT_VERIFIED")
    if len(set(service_points)) > 1:
        risks.append("SERVICE_DATA_RECOVERY_POINT_MISMATCH")
    if data.get("postSnapshotWritesPreserved") is False:
        risks.append("POST_SNAPSHOT_WRITES_POTENTIALLY_REVERTED")
    elif data.get("postSnapshotWritesPreserved") is not True:
        risks.append("POST_SNAPSHOT_WRITES_NOT_VERIFIED")
    keys = (scope.get("hostKeyBefore"), scope.get("hostKeyAfter"))
    identity_missing = (
        not all(keys)
        or not scope.get("instanceBefore")
        or not scope.get("instanceAfter")
        or not scope.get("publicIpBefore")
        or not scope.get("publicIpAfter")
    )
    changed = keys[0] != keys[1] or scope.get("instanceBefore") != scope.get("instanceAfter")
    changed = changed or scope.get("publicIpBefore") != scope.get("publicIpAfter")
    if identity_missing or scope.get("hostKeyIndependentlyVerified") is not True:
        risks.append("POST_ROLLBACK_HOST_IDENTITY_RECONFIRMATION_REQUIRED")
    return {
        **base,
        "ok": True,
        "status": "ROLLBACK_SCOPE_INPUT_VALIDATED",
        "rollbackType": kind,
        "diskCount": len(disks),
        "partialDiskRollback": partial,
        "identityChangedInInput": changed,
        "risks": risks,
        "stopDeploymentPreparation": bool(risks),
        "dataPreservation": "INPUT_ASSERTION_ONLY"
        if data.get("postSnapshotWritesPreserved") is True
        else "NOT_VERIFIED",
        "actualDataLossConfirmed": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(audit))
