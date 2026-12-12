"""Synthetic R2 fixtures only; every network/process entry point fails the test."""

import json
import socket
import subprocess
import sys
from datetime import timedelta

import pytest

from scripts.staging_recovery.audit_frozen_evidence import audit, check_manifest
from scripts.staging_recovery.common import BASE, DEPLOYED, HOST, NAMESPACE, ROOT, load
from scripts.staging_recovery.r2 import build_remote_readonly_report as delivery
from scripts.staging_recovery.r2 import common
from scripts.staging_recovery.r2.assess_incident_hypotheses import assess as hypotheses
from scripts.staging_recovery.r2.authorization_scope import assess as authorize
from scripts.staging_recovery.r2.compare_host_snapshots import compare
from scripts.staging_recovery.r2.project_remote_evidence import project
from scripts.staging_recovery.r2.validate_observation_provenance import validate
from scripts.staging_recovery.tests.test_safety import NOW, budget, identity, plan


@pytest.fixture(autouse=True)
def no_network_or_process(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("R2 cannot connect or execute")

    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)


def observation(kind, payload):
    return {
        "kind": kind,
        "execution": "EXECUTED",
        "provenance": {
            "source": "SYNTHETIC",
            "host": HOST,
            "collectedAt": NOW.isoformat(),
            "windowStart": (NOW - timedelta(minutes=1)).isoformat(),
            "windowEnd": NOW.isoformat(),
            "unit": "mixed",
            "historicalCurve": False,
            "missingWindow": False,
            "exitCode": 0,
        },
        "payload": payload,
    }


def scoped_plan():
    data = plan()
    data["approvedScope"] = {
        "target": HOST,
        "connection": "SSH_SINGLE_BOUNDED_SESSION",
        "resources": [data["resource"]],
        "categories": [data["operation"]],
        "maxCommands": 3,
        "commandsUsed": 0,
        "commandsRequested": 1,
        "outputPolicy": "PROJECTED_REDACTED_ONLY",
    }
    return data


def authorized_input(data):
    return authorize(data, NOW, trusted_human_reference="SYNTHETIC")


def pg_record():
    return observation(
        "postgres",
        {
            "identity": r2_identity(),
            "processRunning": True,
            "acceptingConnections": True,
            "transaction": "BEGIN READ ONLY",
            "statementTimeoutMs": 1000,
            "lockTimeoutMs": 200,
            "queryIds": [
                "database_identity",
                "alembic_revision",
                "required_tables",
                "synthetic_ids",
                "synthetic_relations",
            ],
            "walErrorObserved": False,
            "requiredTablesPresent": True,
            "syntheticRecordsPresent": True,
            "rollbackCompleted": True,
            "connectionClosed": True,
        },
    )


def docker_record():
    return observation(
        "docker",
        {
            "exists": True,
            "containerName": identity()["container"],
            "identity": r2_identity(),
            "state": {
                "id": "a" * 64,
                "status": "running",
                "exitCode": 0,
                "oomKilled": False,
                "restartCount": 0,
                "createdAt": (NOW - timedelta(hours=1)).isoformat(),
                "finishedAt": None,
                "memoryLimitBytes": 256 * 1024 * 1024,
                "cpuQuota": 50000,
                "cpuPeriod": 100000,
                "pidsLimit": 96,
            },
        },
    )


def r2_identity():
    result = identity()
    result["daemonDataRoot"] = BASE + "/data"
    for volume in result["volumes"]:
        volume["composeProject"] = NAMESPACE
    return result


def log_record(events=None):
    return observation(
        "log",
        {
            "sourceClass": "KERNEL",
            "available": True,
            "lines": 2,
            "bytes": 128,
            "readSeconds": 1,
            "redacted": True,
            "events": events or [],
        },
    )


def test_frozen_evidence_and_three_versions_unchanged():
    assert audit(ROOT)["ok"]
    assert check_manifest(
        ROOT, load(ROOT, "docs/staging-recovery/evidence/evidence-sha256.json")["files"]
    )["ok"]


def test_json_cannot_grant_permission():
    result = authorize(scoped_plan(), NOW)
    assert result["reason"] == "REMOTE_AUTHORIZATION_MISSING" and not result["allowed"]


def test_simulated_trusted_context_still_not_executor():
    result = authorized_input(scoped_plan())
    assert result["allowed"] and result["executionCapability"] == "ABSENT"
    assert not result["authorizationActuallyVerified"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("target", "another-host"),
        ("resources", ["other"]),
        ("categories", ["write"]),
        ("connection", "UNBOUNDED"),
        ("outputPolicy", "RAW"),
        ("maxCommands", 0),
        ("commandsUsed", 3),
        ("commandsRequested", 4),
        ("maxCommands", True),
    ],
)
def test_authorization_scope_and_budget_refused(field, value):
    data = scoped_plan()
    data["approvedScope"][field] = value
    assert not authorized_input(data)["allowed"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("host", "other-host"),
        ("operation", "start_owned_service"),
        ("mode", "SCOPED_RECOVERY"),
        ("mode", "DEPLOYMENT"),
        ("previousBannerTimeout", True),
        ("command", "arbitrary command"),
    ],
)
def test_r2_reuses_legacy_denials(field, value):
    data = scoped_plan()
    data[field] = value
    assert not authorized_input(data)["allowed"]


def test_expired_and_untrusted_reference_refused():
    data = scoped_plan()
    data["authorization"]["expiresAt"] = (NOW - timedelta(seconds=1)).isoformat()
    assert not authorized_input(data)["allowed"]
    data = scoped_plan()
    data["authorization"]["reference"] = "FORGED_JSON"
    assert not authorized_input(data)["allowed"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("host", ""),
        ("hostFingerprint", ""),
        ("hostFingerprint", "WRONG"),
        ("hostKeyIndependentlyVerified", False),
        ("maxAttempts", 2),
        ("maxSessions", 2),
        ("bannerTimeoutSeconds", 11),
    ],
)
def test_ssh_refused(field, value):
    data = scoped_plan()
    data["ssh"][field] = value
    assert not authorized_input(data)["allowed"]


@pytest.mark.parametrize(
    "field",
    [
        "source",
        "collectedAt",
        "windowStart",
        "windowEnd",
        "unit",
        "exitCode",
        "historicalCurve",
        "missingWindow",
    ],
)
def test_provenance_missing_fields_not_pass(field):
    data = docker_record()
    del data["provenance"][field]
    assert not validate(data, NOW)["ok"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("exitCode", 1),
        ("exitCode", True),
        ("collectedAt", "2026-10-24T04:00:00"),
        ("collectedAt", (NOW + timedelta(hours=1)).isoformat()),
        ("host", "other"),
        ("source", "UNTRUSTED_FREE_TEXT"),
    ],
)
def test_invalid_provenance_refused(field, value):
    data = docker_record()
    data["provenance"][field] = value
    assert not validate(data, NOW)["ok"]


def test_historical_snapshot_not_current_or_live():
    data = observation("host", budget())
    for key in ("collectedAt", "windowStart", "windowEnd"):
        data["provenance"][key] = (NOW - timedelta(days=1)).isoformat()
    assert not validate(data, NOW)["ok"]
    data["provenance"]["source"] = "HISTORICAL_FROZEN_S1"
    result = validate(data, NOW)
    assert result["ok"] and not result["usableAsFreshMeasurement"]
    assert not compare({"current": data}, NOW)["ok"]


def test_unexecuted_never_pass():
    data = docker_record()
    data["execution"] = "NOT_EXECUTED"
    result = project(data, NOW)
    assert not result["ok"] and result["status"] == "NOT_EXECUTED_REMOTE_FROZEN"


@pytest.mark.parametrize(
    "field,value",
    [
        ("owner", "other"),
        ("namespace", "other"),
        ("socket", "unix:///var/run/docker.sock"),
        ("base", "/var/lib/docker"),
        ("container", "same-name-another-daemon"),
    ],
)
def test_docker_identity_mismatch(field, value):
    data = docker_record()
    data["payload"]["identity"][field] = value
    assert not project(data, NOW)["ok"]


def test_docker_volume_and_missing_container():
    data = docker_record()
    data["payload"]["identity"]["volumes"][0]["owner"] = "other"
    assert not project(data, NOW)["ok"]
    data = docker_record()
    data["payload"]["exists"] = False
    result = project(data, NOW)
    assert not result["cleanupVerified"] and not result["databaseCleanupVerified"]


def test_running_audit_container_never_automatically_stopped():
    result = project(docker_record(), NOW)
    assert result["status"] == "PG16_AUDIT_CONTAINER_RUNNING"
    assert result["stopSuggestedForSeparateLevel2Review"] and not result["remoteExecutedByTool"]


@pytest.mark.parametrize("field", ["Config", "Env", "raw", "authorization", "password"])
def test_raw_inspect_credentials_refused_not_echoed(field):
    data = docker_record()
    data["payload"][field] = {"password": "SYNTHETIC_SENSITIVE"}
    result = project(data, NOW)
    assert not result["ok"] and "SYNTHETIC_SENSITIVE" not in json.dumps(result)


@pytest.mark.parametrize("field", ["exitCode", "oomKilled", "restartCount", "createdAt"])
def test_container_missing_fields_not_success(field):
    data = docker_record()
    del data["payload"]["state"][field]
    assert not project(data, NOW)["ok"]


def test_postgres_catalog_not_full_integrity():
    result = project(pg_record(), NOW)
    assert result["ok"] and result["catalogMatchedInInput"]
    assert result["dataIntegrity"] == "DATA_INTEGRITY_NOT_FULLY_VERIFIED"
    assert not result["liveVerification"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("transaction", "BEGIN"),
        ("statementTimeoutMs", 1001),
        ("lockTimeoutMs", 201),
        ("queryIds", ["DROP DATABASE"]),
        ("queryIds", ["database_identity"] * 6),
        ("queryIds", ["synthetic_ids"]),
        ("acceptingConnections", False),
        ("walErrorObserved", True),
        ("requiredTablesPresent", False),
    ],
)
def test_pg_readonly_query_and_stop_rules(field, value):
    data = pg_record()
    data["payload"][field] = value
    assert not project(data, NOW)["ok"]


@pytest.mark.parametrize(
    "field,value", [("oid", 999), ("owner", "other"), ("marker", "other"), ("revision", "other")]
)
def test_postgres_identity_changes_stop(field, value):
    data = pg_record()
    data["payload"]["identity"]["database"][field] = value
    assert not project(data, NOW)["ok"]


def test_banner_timeout_stops_and_has_no_retry():
    result = project(observation("ssh", {"status": "SSH_BANNER_TIMEOUT"}), NOW)
    assert result["stop"] and not result["retryAllowed"]


@pytest.mark.parametrize(
    "change",
    [
        {"available_mib": 1},
        {"baseline_verified": False},
        {"baseline_peak_mib": None},
        {"swap_used_mib": 1},
        {"disk_free_mib": 1},
        {"io_wait_percent": 90},
        {"measurement_age_seconds": 301},
        {"test_concurrency": 2},
    ],
)
def test_resource_incomplete_or_unsafe_refused(change):
    data = observation("host", budget())
    data["provenance"]["source"] = "CONSOLE_EXPORT"
    data["payload"].update(change)
    assert not compare({"current": data}, NOW)["ok"]


def test_single_snapshot_or_synthetic_not_capacity():
    data = observation("host", {"available_mib": 590})
    data["provenance"]["source"] = "CONSOLE_EXPORT"
    assert compare({"current": data}, NOW)["status"] == "RESOURCE_BASELINE_REQUIRED"
    data = observation("host", budget())
    assert not compare({"current": data}, NOW)["ok"]
    data["provenance"]["source"] = "CONSOLE_EXPORT"
    result = compare({"current": data}, NOW)
    assert result["ok"] and not result["deploymentAuthorized"]
    assert result["resourceBudget"]["remoteLoadTests"] == "REMOTE_LOAD_TESTS_DISABLED"


def test_existing_services_user_and_technical_checks_separate():
    services = {
        name: {"technical": "healthy", "userConfirmed": True}
        for name in ("website", "mail", "mysql", "ssh")
    }
    data = observation("services", services)
    assert project(data, NOW)["ok"]
    data["payload"]["mail"]["userConfirmed"] = False
    assert not project(data, NOW)["ok"]
    data["payload"]["mysql"]["technical"] = "unhealthy"
    result = project(data, NOW)
    assert result["stop"] and result["status"] == "EXISTING_SERVICES_NOT_HEALTHY"


@pytest.mark.parametrize(
    "field,value",
    [
        ("lines", 101),
        ("bytes", 65537),
        ("readSeconds", 6),
        ("redacted", False),
        ("rawLines", "SYNTHETIC_SENSITIVE"),
    ],
)
def test_log_bounds_and_redaction_refused(field, value):
    data = log_record()
    data["payload"][field] = value
    result = project(data, NOW)
    assert not result["ok"] and "SYNTHETIC_SENSITIVE" not in json.dumps(result)


def test_missing_logs_not_no_oom():
    data = log_record()
    data["payload"]["available"] = False
    result = project(data, NOW)
    assert result["status"] == "OOM_EVIDENCE_UNAVAILABLE"
    result = hypotheses({"observations": [data]}, NOW)
    assert result["rootCause"] == "NOT_VERIFIED"
    assert "NO_OOM_OCCURRED" not in json.dumps(result)


def test_oom_input_requires_incident_time_and_never_confirms_root_cause():
    data = log_record([{"kind": "OOM", "time": NOW.isoformat()}])
    result = hypotheses({"observations": [data]}, NOW)
    assert result["hypotheses"]["H1_MEMORY"] == "NOT_VERIFIED"
    result = hypotheses(
        {
            "observations": [data],
            "incidentWindow": {
                "start": (NOW - timedelta(minutes=1)).isoformat(),
                "end": NOW.isoformat(),
            },
        },
        NOW,
    )
    assert result["hypotheses"]["H1_MEMORY"] == "EVIDENCE_SUPPORTS_HYPOTHESIS_IN_INPUT"
    assert not result["actualIncidentCauseConfirmed"]


def test_unrelated_event_outside_source_window_rejected():
    data = log_record([{"kind": "OOM", "time": (NOW - timedelta(days=1)).isoformat()}])
    assert not project(data, NOW)["ok"]


def test_source_label_does_not_prove_running_version():
    payload = {
        "sourceLabel": DEPLOYED,
        "imageId": "sha256:" + "a" * 64,
        "digest": "sha256:" + "b" * 64,
        "manifestSourceSHA": DEPLOYED,
        "manifestImageId": "sha256:" + "a" * 64,
        "manifestDigest": "sha256:" + "b" * 64,
        "manifestSHA256": "c" * 64,
    }
    result = project(observation("version", payload), NOW)
    assert result["ok"] and not result["runningVersionVerified"]
    payload["manifestSourceSHA"] = "d" * 64
    assert project(observation("version", payload), NOW)["status"] == "SOURCE_LABEL_INCONSISTENT"
    assert project(observation("version", {}), NOW)["status"] == "CURRENT_DEPLOYED_VERSION_UNKNOWN"


def test_sensitive_output_refused_and_create_only(tmp_path):
    relative = common.OUT + "/result.json"
    with pytest.raises(ValueError):
        common.write_new(tmp_path, relative, {"accessToken": "synthetic-token"})
    assert not (tmp_path / relative).exists()
    common.write_new(tmp_path, relative, {"status": "SYNTHETIC"})
    with pytest.raises(FileExistsError):
        common.write_new(tmp_path, relative, {})
    with pytest.raises(ValueError):
        common.write_new(tmp_path, "docs/staging/evidence/old.json", {})


def test_cli_cannot_enable_remote_or_arbitrary_input(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["offline", "--input", "data.json", "--remote"])
    with pytest.raises(SystemExit) as error:
        common.cli(authorize)
    assert error.value.code == 2
    monkeypatch.setattr(sys, "argv", ["offline", "--input", "private-credentials.json"])
    assert common.cli(authorize) == 2
    assert "R2_PROJECTED_INPUT_PATH_REQUIRED" in capsys.readouterr().out


@pytest.mark.parametrize("field,value", [("rollbackCompleted", False), ("connectionClosed", False)])
def test_readonly_session_must_close(field, value):
    data = pg_record()
    data["payload"][field] = value
    assert project(data, NOW)["status"] == "READONLY_SESSION_CLOSURE_NOT_VERIFIED"


@pytest.mark.parametrize("field", ["memoryLimitBytes", "cpuQuota", "cpuPeriod", "pidsLimit"])
def test_docker_limits_must_be_observed(field):
    data = docker_record()
    del data["payload"]["state"][field]
    assert not project(data, NOW)["ok"]


def test_unknown_daemon_or_compose_volume_project_refused():
    data = docker_record()
    data["payload"]["identity"]["daemonDataRoot"] = "/var/lib/docker"
    assert not project(data, NOW)["ok"]
    data = docker_record()
    data["payload"]["identity"]["volumes"][0]["composeProject"] = "another-project"
    assert not project(data, NOW)["ok"]


def test_exited_container_requires_exit_time_not_guessed_cleanup():
    data = docker_record()
    data["payload"]["state"]["status"] = "exited"
    assert not project(data, NOW)["ok"]
    data["payload"]["state"]["finishedAt"] = NOW.isoformat()
    result = project(data, NOW)
    assert result["ok"] and not result["cleanupVerified"]


@pytest.mark.parametrize(
    "field,value", [("finishedAt", "SYNTHETIC_PRIVATE_DATA"), ("id", int("1" * 64))]
)
def test_state_fields_cannot_carry_untyped_raw_data(field, value):
    data = docker_record()
    data["payload"]["state"][field] = value
    result = project(data, NOW)
    assert not result["ok"] and "SYNTHETIC_PRIVATE_DATA" not in json.dumps(result)


def test_report_templates_do_not_invent_remote_success(tmp_path, monkeypatch):
    monkeypatch.setattr(delivery, "ROOT", tmp_path)
    monkeypatch.setattr(delivery, "inherited", lambda: {"ok": True, "S1R": {"entries": 89}})
    for folder, count in (("docs/staging", 19), ("docs/staging-recovery", 15)):
        target = tmp_path / folder
        target.mkdir(parents=True)
        for index in range(count):
            (target / f"{index}.md").write_text("SYNTHETIC")
    old = tmp_path / "docs/staging-recovery/evidence"
    old.mkdir()
    (old / "evidence-sha256.json").write_text("SYNTHETIC")
    (old / "resource-input.json").write_text('{"baseline_verified":false}')
    assert delivery.prepare()["remoteOperations"] == 0
    for name in ("host-observations", "docker-resources", "postgres-readonly", "running-version"):
        record = json.loads((tmp_path / common.OUT / (name + ".json")).read_text())
        assert record["status"] == "NOT_EXECUTED_REMOTE_FROZEN"
        assert not record["liveVerification"]


def test_inherited_mismatch_stops_before_new_records(tmp_path, monkeypatch):
    monkeypatch.setattr(delivery, "ROOT", tmp_path)
    monkeypatch.setattr(delivery, "inherited", lambda: {"ok": False})
    with pytest.raises(ValueError, match="FROZEN_EVIDENCE_MISMATCH"):
        delivery.prepare()
    assert not (tmp_path / common.OUT).exists()


def test_seal_rejects_existing_business_source_change(tmp_path, monkeypatch):
    monkeypatch.setattr(delivery, "ROOT", tmp_path)
    monkeypatch.setattr(delivery, "inherited", lambda: {"ok": True})

    def record(root, changed=False):
        return {
            "root": str(root),
            "gitRoot": str(root),
            "commonDir": ".git",
            "head": "same",
            "branch": "same",
            "tracked": "same",
            "worktrees": "same",
            "status": "same",
            "files": [{"file": "backend/app/main.py", "sha256": "new" if changed else "old"}],
        }

    roots = [tmp_path, tmp_path.parent / "LensFlow-Wechat", tmp_path.parent / "LensFlow-HarmonyOS"]
    before = [record(root) for root in roots]
    common.write_new(tmp_path, common.OUT + "/workspace-before.json", before)
    monkeypatch.setattr(delivery, "snapshot", lambda root: record(root, root == tmp_path))
    with pytest.raises(ValueError, match="WORKSPACE_SCOPE_VIOLATION"):
        delivery.seal()
    assert not (tmp_path / common.OUT / "evidence-sha256.json").exists()
