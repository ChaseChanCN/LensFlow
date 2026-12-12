"""Synthetic rollback and placement inputs; no server, database or Docker calls."""

import hashlib
import io
import socket
import subprocess
import sys
import tarfile
from datetime import timedelta

import pytest

from scripts.staging_recovery.common import BASE, NAMESPACE, OWNER, ROOT
from scripts.staging_recovery.r2.tests.test_readonly_evidence import pg_record
from scripts.staging_recovery.tests.test_safety import NOW, budget
from scripts.staging_rollback import common
from scripts.staging_rollback.assess_database_consistency import assess as database
from scripts.staging_rollback.assess_staging_placement import assess as placement
from scripts.staging_rollback.audit_rollback_scope import audit
from scripts.staging_rollback.compare_pre_post_rollback import authorization_status, compare
from scripts.staging_rollback.inspect_expected_residue import inspect
from scripts.staging_rollback.validate_build_separation import validate as build
from scripts.staging_rollback.validate_legacy_services import validate as services
from scripts.staging_rollback.verify_source_lineage import (
    inspect_archive,
    source_hash,
    valid_member,
    verify,
)


@pytest.fixture(autouse=True)
def forbid_remote(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("RB tests cannot connect or execute")

    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)


def record():
    return {
        "capture": {
            "source": "SYNTHETIC",
            "collectedAt": NOW.isoformat(),
            "rollbackCompletedAt": (NOW - timedelta(hours=1)).isoformat(),
            "targetReference": "i-synthetic-new",
            "postRollbackIdentityConfirmed": True,
        }
    }


def rollback():
    result = record()
    point = (NOW - timedelta(days=1)).isoformat()
    result.update(
        userReportedRollback=True,
        postSnapshotWritesPreserved=True,
        scope={
            "type": "all_disks_snapshot",
            "receiptId": "synthetic-receipt",
            "diskInventoryComplete": True,
            "snapshotCreatedAt": point,
            "instanceBefore": "i-synthetic-new",
            "instanceAfter": "i-synthetic-new",
            "publicIpBefore": "192.0.2.1",
            "publicIpAfter": "192.0.2.1",
            "hostKeyBefore": "SYNTHETIC_KEY_A",
            "hostKeyAfter": "SYNTHETIC_KEY_A",
            "hostKeyIndependentlyVerified": True,
            "disks": [
                {"id": "d-system", "role": "system", "rolledBack": True, "stateAsOf": point},
                {"id": "d-data", "role": "data", "rolledBack": True, "stateAsOf": point},
            ],
        },
        serviceRecoveryPoints={"website": point, "mysql": point, "mail": point},
    )
    return result


def healthy():
    result = record()
    result["services"] = {
        name: {"identity": "synthetic-" + name, "health": "VERIFIED_HEALTHY", "userConfirmed": True}
        for name in ("website", "mysql", "mail", "ssh")
    }
    result["services"]["website"].update(
        httpsChecked=True, responseChecked=True, keyFunctionChecked=True
    )
    return result


def resource():
    result = record()
    result["capture"]["source"] = "CONSOLE_EXPORT"
    result["measurements"] = budget()
    return result


def residue(target=BASE, exists=False):
    result = record()
    result.update(
        checkedScope=[target],
        observations=[{"target": target, "exists": exists, "owner": OWNER, "symlink": False}],
    )
    return result


def build_plan():
    return {
        "builderLocation": "LOCAL_ISOLATED_BUILDER",
        "network": "none",
        "dependencyManifestVerified": True,
        "automaticPull": False,
        "sourceAlgorithm": "LEGACY_S1_FOUR_DIRECTORIES",
        "legacyOrdering": "WINDOWS_PATH_ORDER",
        "sourceSHA": "a" * 64,
        "archiveSHA256": "b" * 64,
        "contextFiles": ["backend/app/main.py", "deploy/staging/.env.staging.example"],
    }


def test_user_report_not_verified_scope():
    result = audit({"userReportedRollback": True}, NOW)
    assert result["userReportedRollback"] and result["status"] == "ROLLBACK_SCOPE_NOT_VERIFIED"


def test_complete_scope_is_only_input_validation():
    result = audit(rollback(), NOW)
    assert result["ok"] and not result["liveVerification"]
    assert not result["stopDeploymentPreparation"]


@pytest.mark.parametrize(
    "field,value", [("type", "unknown"), ("diskInventoryComplete", False), ("receiptId", None)]
)
def test_scope_missing_fields(field, value):
    data = rollback()
    data["scope"][field] = value
    assert not audit(data, NOW)["ok"]


def test_system_only_and_unrolled_data_disk():
    data = rollback()
    data["scope"]["type"] = "system_disk_snapshot"
    data["scope"]["disks"][1].update(rolledBack=False, stateAsOf=NOW.isoformat())
    result = audit(data, NOW)
    assert result["partialDiskRollback"] and result["stopDeploymentPreparation"]
    assert "MIXED_DISK_RECOVERY_POINTS" in result["risks"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("hostKeyAfter", "SYNTHETIC_KEY_B"),
        ("instanceAfter", "i-changed"),
        ("publicIpAfter", "192.0.2.2"),
    ],
)
def test_changed_identity_not_automatically_trusted(field, value):
    data = rollback()
    data["scope"][field] = value
    data["scope"]["hostKeyIndependentlyVerified"] = False
    result = audit(data, NOW)
    assert result["identityChangedInInput"] and result["stopDeploymentPreparation"]


def test_snapshot_after_execution_refused():
    data = rollback()
    data["scope"]["snapshotCreatedAt"] = NOW.isoformat()
    assert audit(data, NOW)["status"] == "ROLLBACK_TIME_INCONSISTENT"


def test_database_and_website_recovery_points_differ():
    data = rollback()
    data["serviceRecoveryPoints"]["mysql"] = (NOW - timedelta(days=2)).isoformat()
    result = audit(data, NOW)
    assert "SERVICE_DATA_RECOVERY_POINT_MISMATCH" in result["risks"]
    assert result["stopDeploymentPreparation"] and not result["actualDataLossConfirmed"]
    assert (
        placement({"rollbackEvidence": data}, NOW)["nextAction"] == "COMPLETE_REMOTE_BASELINE_FIRST"
    )


def test_snapshot_new_writes_not_silently_preserved():
    data = rollback()
    data["postSnapshotWritesPreserved"] = False
    assert audit(data, NOW)["stopDeploymentPreparation"]


@pytest.mark.parametrize("name", ["website", "mail", "mysql", "ssh"])
def test_unhealthy_original_service_has_priority(name):
    data = healthy()
    data["services"][name]["health"] = "DEGRADED"
    result = services(data, NOW)
    assert result["status"] == "EXISTING_SERVICES_RECOVERY_PRIORITY"
    assert (
        placement({"serviceEvidence": data}, NOW)["nextAction"]
        == "PRIORITIZE_EXISTING_SERVICE_RECOVERY"
    )


@pytest.mark.parametrize(
    "field,value", [("identity", ""), ("health", "unknown"), ("userConfirmed", False)]
)
def test_service_identity_and_confirmation_required(field, value):
    data = healthy()
    data["services"]["mysql"][field] = value
    assert not services(data, NOW)["ok"]


def test_no_real_health_data_not_pass():
    assert not services({}, NOW)["ok"]
    data = healthy()
    data["services"]["website"]["keyFunctionChecked"] = False
    assert not services(data, NOW)["ok"]


@pytest.mark.parametrize(
    "change",
    [
        {"host_total_mib": 1613, "available_mib": 590},
        {"baseline_peak_mib": None},
        {"swap_used_mib": 1},
        {"cpu_busy_percent": 99},
        {"io_wait_percent": 30},
        {"disk_free_mib": 5},
        {"daemon_kernel_reserve_mib": None},
        {"measurement_window_seconds": 1},
    ],
)
def test_unsafe_postrollback_resource_denied(change):
    data = resource()
    data["measurements"].update(change)
    assert not compare(data, NOW)["ok"]


def test_missing_or_old_resource_not_reused():
    assert compare({}, NOW)["status"] == "REMOTE_BASELINE_NOT_VERIFIED"
    data = resource()
    data["capture"]["collectedAt"] = (NOW - timedelta(minutes=10)).isoformat()
    assert not compare(data, NOW)["ok"]
    assert compare(resource(), NOW)["remoteLoadTests"] == "REMOTE_STAGING_LOAD_TESTS_DISABLED"


def test_json_never_new_remote_authorization():
    result = authorization_status({"authorized": True, "level": 3})
    assert result["status"] == "REMOTE_READONLY_AUTHORIZATION_REQUIRED"
    assert not result["postRollbackGrant"] and not result["oldHostKeyReused"]


def test_absent_residue_bounded_not_global():
    result = inspect(residue(), NOW)
    assert result["status"] == "CLEAN_ROLLBACK_OBSERVED"
    assert not result["globalAbsenceProven"] and not result["cleanupAuthorized"]
    assert result["unexaminedHistoricalTargets"]


def test_partial_residue_and_socket_absence():
    result = inspect(residue(exists=True), NOW)
    assert result["status"] == "PARTIAL_ROLLBACK_RESIDUE" and not result["cleanupAuthorized"]
    result = inspect(residue(BASE + "/docker.sock", False), NOW)
    assert not result["defaultDockerFallbackAllowed"] and not result["globalAbsenceProven"]


@pytest.mark.parametrize("field,value", [("owner", "other"), ("symlink", True), ("exists", None)])
def test_unknown_or_wrong_residue_identity(field, value):
    data = residue(exists=True)
    data["observations"][0][field] = value
    assert not inspect(data, NOW)["ok"]


def test_container_state_unknown_and_volume_residue():
    data = residue(NAMESPACE + "-pg16-audit-01", True)
    assert inspect(data, NOW)["status"] == "ROLLBACK_RESIDUE_UNKNOWN"
    target = NAMESPACE + "_pgdata"
    data = residue(target, True)
    data["observations"][0].update(
        mountpoint=BASE + "/data/volumes/" + target + "/_data", composeProject=NAMESPACE
    )
    assert inspect(data, NOW)["status"] == "PARTIAL_ROLLBACK_RESIDUE"
    data["observations"][0]["mountpoint"] = "/unknown"
    assert not inspect(data, NOW)["ok"]


def test_postrollback_database_not_inferred_and_never_restored():
    assert not database({}, NOW)["ok"]
    data = record()
    data.update(
        serviceRecoveryPointsMatched=True, catalog=pg_record()["payload"], backupPresent=False
    )
    result = database(data, NOW)
    assert result["ok"] and result["backupStatus"] == "BACKUP_NOT_VERIFIED"
    assert not result["restoreAllowed"] and not result["migrationAllowed"]
    assert not result["historicalOIDAloneAccepted"]


@pytest.mark.parametrize(
    "field,value", [("oid", 999), ("owner", "other"), ("marker", "other"), ("revision", "other")]
)
def test_database_identity_mismatch(field, value):
    data = record()
    data.update(serviceRecoveryPointsMatched=True, catalog=pg_record()["payload"])
    data["catalog"]["identity"]["database"][field] = value
    assert not database(data, NOW)["ok"]


def test_wal_and_data_time_difference_stop():
    data = record()
    data.update(serviceRecoveryPointsMatched=True, catalog=pg_record()["payload"])
    data["catalog"]["walErrorObserved"] = True
    assert not database(data, NOW)["ok"]
    data["serviceRecoveryPointsMatched"] = False
    assert database(data, NOW)["stopDeploymentPreparation"]


def test_local_and_dedicated_suitability_are_plans_only():
    result = placement({}, NOW)
    assert result["nextAction"] == "LOCAL_STAGING_ONLY" and not result["deploymentAuthorized"]
    assert not result["options"]["C"]["deployAllowed"]
    result = placement({"needsPersistentDeviceHTTPS": True}, NOW)
    assert result["nextAction"] == "PREPARE_DEDICATED_STAGING"
    assert not result["cloudCreationAllowed"] and not result["dnsOrAcmeAllowed"]


@pytest.mark.parametrize("action", ["create_cloud", "dns", "acme", "deploy", "cleanup", "run_pg16"])
def test_action_json_cannot_authorize_cloud_or_deployment(action):
    result = placement({"requestedActions": [action], "authorized": True}, NOW)
    assert not result["ok"] and not result["deploymentAuthorized"]


def test_source_archives_recompute_and_current_files_preserved():
    result = verify(ROOT)
    assert result["ok"] and result["currentLegacyMatchesB"]
    assert result["versions"]["A"]["matchingOrdering"] == ["POSIX_PATH_ORDER"]
    assert result["versions"]["B"]["matchingOrdering"] == ["WINDOWS_PATH_ORDER"]
    assert not result["legacyCandidateDirectCrossPlatformDeploymentAllowed"]


def test_legacy_hash_platform_dependency_and_capsule_separation():
    contents = {"deploy/staging/Dockerfile": b"synthetic", "deploy/staging/a.py": b"source"}
    posix = source_hash(contents, "LEGACY_S1_FOUR_DIRECTORIES", "POSIX_PATH_ORDER")
    windows = source_hash(contents, "LEGACY_S1_FOUR_DIRECTORIES", "WINDOWS_PATH_ORDER")
    assert posix != windows
    assert source_hash(contents, "S1R_CAPSULE_SOURCE_V1") == source_hash(
        contents, "S1R_CAPSULE_SOURCE_V1", "WINDOWS_PATH_ORDER"
    )
    with pytest.raises(ValueError):
        source_hash(contents, "unknown")


@pytest.mark.parametrize(
    "name",
    [
        "../x",
        "/etc/passwd",
        "deploy/.env.staging",
        "a/key.pfx",
        "a/private.pem",
        "a/.env/secret.json",
        "a/.runtime/env",
    ],
)
def test_private_paths_not_build_inputs(name):
    assert not valid_member(name)
    data = build_plan()
    data["contextFiles"].append(name)
    assert not build(data)["ok"]


def test_build_on_shared_forbidden_and_legacy_order_required():
    data = build_plan()
    assert build(data)["ok"] and not build(data)["oldCandidateDirectDeploymentAllowed"]
    data["builderLocation"] = "SHARED_PRODUCTION_HOST"
    assert not build(data)["ok"]
    data = build_plan()
    del data["legacyOrdering"]
    assert build(data)["status"] == "LEGACY_ORDERING_REQUIRED"
    data = build_plan()
    data["automaticPull"] = True
    assert not build(data)["ok"]


def test_snapshot_skips_runtime_env_and_private_files(tmp_path, monkeypatch):
    (tmp_path / "public.py").write_text("synthetic")
    (tmp_path / ".env").write_text("SYNTHETIC_SENTINEL")
    (tmp_path / "key.pfx").write_text("SYNTHETIC_SENTINEL")
    (tmp_path / ".runtime").mkdir()
    (tmp_path / ".runtime/env").write_text("SYNTHETIC_SENTINEL")
    monkeypatch.setattr(common, "git", lambda *args: "SYNTHETIC")
    assert [item["file"] for item in common.snapshot(tmp_path)["files"]] == ["public.py"]


def test_output_create_only_redaction_and_no_legacy_overwrite(tmp_path):
    path = common.OUT + "/result.json"
    common.write_new(tmp_path, path, {"status": "SYNTHETIC"})
    with pytest.raises(FileExistsError):
        common.write_new(tmp_path, path, {})
    with pytest.raises(ValueError):
        common.write_new(tmp_path, common.OUT + "/private.json", {"accessToken": "synthetic"})
    with pytest.raises(ValueError):
        common.write_new(tmp_path, "docs/staging/evidence/old.json", {})


def test_cli_no_remote_mode_or_arbitrary_credential_path(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["rb", "--input", "private.json"])
    assert common.cli(audit) == 2
    assert "RB_PROJECTED_INPUT_PATH_REQUIRED" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["rb", "--input", common.OUT + "/x.json", "--remote"])
    with pytest.raises(SystemExit) as error:
        common.cli(audit)
    assert error.value.code == 2


def test_declared_snapshot_differs_from_restored_disk_points():
    data = rollback()
    data["scope"]["snapshotCreatedAt"] = (NOW - timedelta(days=2)).isoformat()
    assert "SNAPSHOT_RECOVERY_POINT_MISMATCH" in audit(data, NOW)["risks"]


def test_missing_recovery_points_or_write_preservation_block_preparation():
    data = rollback()
    del data["postSnapshotWritesPreserved"]
    del data["serviceRecoveryPoints"]["mail"]
    result = audit(data, NOW)
    assert result["stopDeploymentPreparation"]
    assert "SERVICE_RECOVERY_POINTS_NOT_VERIFIED" in result["risks"]


@pytest.mark.parametrize("wrong", ["source", "archive"])
def test_mismatched_source_or_archive_hash_refused(tmp_path, wrong):
    content = b"SYNTHETIC_SOURCE"
    name = "backend/app/main.py"
    path = tmp_path / "source.tar.gz"
    with tarfile.open(path, "w:gz") as archive:
        item = tarfile.TarInfo(name)
        item.size = len(content)
        archive.addfile(item, io.BytesIO(content))
    record = {
        "file": "source.tar.gz",
        "bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "sourceSHA": source_hash({name: content}, "LEGACY_S1_FOUR_DIRECTORIES"),
    }
    record["sourceSHA" if wrong == "source" else "sha256"] = "0" * 64
    assert not inspect_archive(tmp_path, record, "LEGACY_S1_FOUR_DIRECTORIES")["ok"]
