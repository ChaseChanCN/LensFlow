"""Synthetic offline regression. No provider, remote host, container or database."""

import copy
import hashlib
import json
import socket
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest
import yaml

from scripts.staging_recovery import common
from scripts.staging_recovery.analyze_resource_budget import analyze
from scripts.staging_recovery.audit_frozen_evidence import check_manifest
from scripts.staging_recovery.build_incident_timeline import build
from scripts.staging_recovery.check_release_lineage import classify
from scripts.staging_recovery.common import (
    BASE,
    CANDIDATE,
    DEPLOYED,
    HOST,
    NAMESPACE,
    OWNER,
    Refused,
)
from scripts.staging_recovery.inspect_configuration import validate_override
from scripts.staging_recovery.redact_diagnostics import redact
from scripts.staging_recovery.validate_recovery_plan import validate_plan
from scripts.staging_recovery.validate_resource_identity import validate, validate_log_path


@pytest.fixture(autouse=True)
def no_remote_or_process(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network/process execution forbidden in S1-R tests")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)


def identity():
    return {
        "host": HOST,
        "base": BASE,
        "binary": BASE + "/docker/docker",
        "socket": "unix://" + BASE + "/docker.sock",
        "namespace": NAMESPACE,
        "owner": OWNER,
        "directoryMarker": "SYNTHETIC_S1_EXCLUSIVE_20261024",
        "container": NAMESPACE + "-pg16-audit-01",
        "baseIsSymlink": False,
        "socketVerified": True,
        "logPath": BASE + "/pg16-audit.log",
        "database": {
            "name": NAMESPACE + "_app",
            "owner": NAMESPACE + "_app",
            "oid": 16385,
            "marker": OWNER,
            "revision": "c9d1e3f5a767",
        },
        "volumes": [
            {
                "name": NAMESPACE + "_" + name,
                "owner": OWNER,
                "namespace": NAMESPACE,
                "mountpoint": BASE + "/data/volumes/" + NAMESPACE + "_" + name + "/_data",
                "isSymlink": False,
            }
            for name in ("pgdata", "media", "thumbnail_cache")
        ],
    }


def budget():
    return {
        "host_total_mib": 4096,
        "baseline_peak_mib": 1024,
        "baseline_verified": True,
        "swap_mib": 1024,
        "daemon_kernel_reserve_mib": 256,
        "peak_margin_mib": 512,
        "measurement_age_seconds": 30,
        "measurement_window_seconds": 1800,
        "available_mib": 2800,
        "swap_used_mib": 0,
        "cpu_busy_percent": 15,
        "io_wait_percent": 1,
        "memory_pressure_percent": 0,
        "disk_free_mib": 8000,
        "inode_free_percent": 80,
        "test_concurrency": 1,
        "containers_mib": {"api": 256, "pg": 160, "proxy": 32},
    }


NOW = datetime(2026, 10, 24, 4, tzinfo=timezone.utc)


def plan(operation="container_state", mode="READ_ONLY_DIAGNOSTICS"):
    resource = NAMESPACE + "-pg16-audit-01"
    return {
        "operation": operation,
        "host": HOST,
        "mode": mode,
        "resource": resource,
        "authorization": {
            "level": mode,
            "confirmedByHuman": True,
            "reference": "SYNTHETIC",
            "host": HOST,
            "operation": operation,
            "resource": resource,
            "issuedAt": (NOW - timedelta(minutes=1)).isoformat(),
            "expiresAt": (NOW + timedelta(minutes=10)).isoformat(),
        },
        "ssh": {
            "host": HOST,
            "port": 22,
            "username": "SYNTHETIC_OPERATOR",
            "hostFingerprint": "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw",
            "hostKeyIndependentlyVerified": True,
            "connectTimeoutSeconds": 5,
            "bannerTimeoutSeconds": 5,
            "commandTimeoutSeconds": 5,
            "maxAttempts": 1,
            "maxSessions": 1,
        },
        "identity": identity(),
    }


def test_frozen_manifest_valid(tmp_path):
    file = tmp_path / "evidence.json"
    file.write_bytes(b"synthetic")
    entry = {
        "file": "evidence.json",
        "bytes": 9,
        "sha256": hashlib.sha256(b"synthetic").hexdigest(),
    }
    assert check_manifest(tmp_path, [entry])["ok"]
    file.write_bytes(b"modified!")
    assert check_manifest(tmp_path, [entry])["failures"][0]["reason"] == "HASH_MISMATCH"
    file.unlink()
    assert check_manifest(tmp_path, [entry])["failures"][0]["reason"] == "MISSING"


@pytest.mark.parametrize(
    "path",
    [
        "../x",
        "/etc/passwd",
        "C:/private",
        "a/../../x",
        ".env",
        "a/.env.staging",
        "a/key.pfx",
        "a/key.pem",
        "a/key.key",
        ".runtime/env",
        ".git/config",
        "a\\b",
    ],
)
def test_unsafe_input_refused(tmp_path, path):
    with pytest.raises(Refused):
        common.public_path(tmp_path, path)


def test_link_refused(tmp_path):
    target = tmp_path / "normal"
    target.write_text("synthetic")
    link = tmp_path / "link.json"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("OS does not permit test symlink creation")
    with pytest.raises(Refused):
        common.public_path(tmp_path, "link.json")


def test_output_append_only_and_historical_refused(tmp_path):
    path = common.NEW + "/synthetic.json"
    common.write_new(tmp_path, path, {"ok": True})
    with pytest.raises(FileExistsError):
        common.write_new(tmp_path, path, {})
    with pytest.raises(Refused):
        common.write_new(tmp_path, common.OLD + "/overwrite.json", {})


@pytest.mark.parametrize(
    "sha,status",
    [
        (DEPLOYED, "HISTORICAL_PRE_REBOOT_ONLY"),
        (CANDIDATE, "LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED"),
        ("a" * 64, "LOCAL_CANDIDATE_UNVERIFIED"),
        (None, "CURRENT_VERSION_UNKNOWN"),
    ],
)
def test_lineage_never_claims_current(sha, status):
    result = classify(sha, claim_current=True)
    assert result["status"] == status and not result["ok"]


def test_good_identity_stays_local():
    result = validate(identity())
    assert result["ok"] and not result["remoteOwnershipVerified"]
    assert not result["databaseIntegrityVerified"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("owner", "other"),
        ("namespace", "production"),
        ("socket", "unix:///var/run/docker.sock"),
        ("binary", "/usr/bin/docker"),
        ("container", "mysql"),
        ("host", "127.0.0.1"),
        ("baseIsSymlink", True),
        ("socketVerified", False),
        ("directoryMarker", "other"),
    ],
)
def test_wrong_resource_refused(field, value):
    data = identity()
    data[field] = value
    assert not validate(data)["ok"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("oid", 16386),
        ("oid", "16385"),
        ("owner", "root"),
        ("marker", "other"),
        ("revision", "unknown"),
    ],
)
def test_wrong_database_refused(field, value):
    data = identity()
    data["database"][field] = value
    assert not validate(data)["ok"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("owner", "other"),
        ("namespace", "other"),
        ("mountpoint", "/var/lib/mysql"),
        ("isSymlink", True),
    ],
)
def test_wrong_volume_refused(field, value):
    data = identity()
    data["volumes"][0][field] = value
    assert not validate(data)["ok"]


@pytest.mark.parametrize(
    "path",
    [
        "/etc/shadow",
        BASE + "/../mail.log",
        BASE + "/.env",
        BASE + "/pg16-audit.log; id",
        BASE + "//pg16-audit.log",
    ],
)
def test_unsafe_log_refused(path):
    assert not validate_log_path(path)


def test_readonly_plan_has_no_executor():
    result = validate_plan(plan(), NOW)
    assert result["allowed"] and result["executionCapability"] == "ABSENT"
    assert not result["authorizationActuallyVerified"]


@pytest.mark.parametrize(
    "operation",
    [
        "stop_owned_audit_container",
        "start_owned_service",
        "deploy_owned_source",
        "migrate_owned_db",
        "restore_new_scratch",
    ],
)
def test_readonly_cannot_write(operation):
    assert validate_plan(plan(operation), NOW)["reason"] == "READ_ONLY_REFUSES_WRITE"


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("authorization", {}, "EXPLICIT_SCOPED_AUTHORIZATION_REQUIRED"),
        ("ssh", {}, "SSH_CONFIGURATION_OR_HOST_KEY_REQUIRED"),
        ("host", "example.org", "UNEXPECTED_HOST"),
        ("previousBannerTimeout", True, "BANNER_TIMEOUT_STOP_USE_CONSOLE"),
        ("command", "docker stop anything", "ARBITRARY_COMMAND_FORBIDDEN"),
        ("operation", "docker prune", "OPERATION_NOT_ALLOWLISTED"),
    ],
)
def test_diagnostics_gates(field, value, reason):
    data = plan()
    data[field] = value
    assert validate_plan(data, NOW)["reason"] == reason


@pytest.mark.parametrize(
    "field,value",
    [
        ("expiresAt", "2020-01-01T00:00:00+00:00"),
        ("expiresAt", "invalid"),
        ("level", "DEPLOYMENT"),
        ("resource", "another-container"),
        ("confirmedByHuman", False),
    ],
)
def test_bad_authorization_refused(field, value):
    data = plan()
    data["authorization"][field] = value
    assert not validate_plan(data, NOW)["allowed"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("maxAttempts", 2),
        ("maxSessions", 2),
        ("commandTimeoutSeconds", 60),
        ("bannerTimeoutSeconds", 0),
        ("hostKeyIndependentlyVerified", False),
        ("hostFingerprint", "other"),
    ],
)
def test_ssh_bounds(field, value):
    data = plan()
    data["ssh"][field] = value
    assert not validate_plan(data, NOW)["allowed"]


def test_recovery_unknown_state_and_incomplete_backup():
    data = plan("stop_owned_audit_container", "SCOPED_RECOVERY")
    assert validate_plan(data, NOW)["reason"] == "REMOTE_STATE_AND_RESOURCE_BASELINE_REQUIRED"
    data.update(
        existingServicesVerified=True,
        remoteState="VERIFIED_READ_ONLY",
        resourceMeasurements=budget(),
    )
    assert validate_plan(data, NOW)["reason"] == "COMPLETE_BACKUP_RISK_AND_ROLLBACK_REQUIRED"


def test_deployment_requires_known_running_version():
    data = plan("deploy_owned_source", "DEPLOYMENT")
    data["resource"] = data["authorization"]["resource"] = NAMESPACE
    data.update(
        existingServicesVerified=True,
        remoteState="VERIFIED_READ_ONLY",
        resourceMeasurements=budget(),
        risk="synthetic risk",
        rollback="synthetic rollback",
        backup={
            "complete": True,
            "currentStateCaptured": True,
            "sha256": "a" * 64,
            "restoreVerified": True,
        },
    )
    assert validate_plan(data, NOW)["reason"] == "CURRENT_REMOTE_VERSION_REQUIRED"


@pytest.mark.parametrize(
    "key",
    [
        "baseline_peak_mib",
        "baseline_verified",
        "available_mib",
        "measurement_window_seconds",
        "daemon_kernel_reserve_mib",
    ],
)
def test_missing_baseline_refuses(key):
    data = budget()
    del data[key]
    result = analyze(data)
    assert result["status"] == "RESOURCE_BASELINE_REQUIRED" and not result["allowed"]
    assert result["safeConcurrency"] is None


@pytest.mark.parametrize(
    "change",
    [
        {"host_total_mib": 1613, "available_mib": 590},
        {"test_concurrency": 2},
        {"swap_used_mib": 1},
        {"measurement_age_seconds": 301},
        {"cpu_busy_percent": 99},
        {"io_wait_percent": 10},
        {"memory_pressure_percent": 1},
        {"disk_free_mib": 20},
        {"inode_free_percent": 1},
        {"peak_margin_mib": 0},
        {"baseline_peak_mib": float("nan")},
        {"host_total_mib": float("inf")},
        {"containers_mib": {"api": -1}},
        {"measurement_window_seconds": 1},
    ],
)
def test_unsafe_budget_refuses(change):
    data = budget()
    data.update(change)
    assert not analyze(data)["allowed"]


def test_swap_is_not_memory_capacity():
    data = budget()
    first = analyze(data)
    data["swap_mib"] = 100000
    second = analyze(data)
    assert first["plannedEnvelopeMiB"] == second["plannedEnvelopeMiB"]
    assert first["allowed"] and first["remoteLoadTests"] == "REMOTE_LOAD_TESTS_DISABLED"


@pytest.mark.parametrize(
    "value,forbidden",
    [
        ({"password": "synthetic-sensitive"}, "synthetic-sensitive"),
        ({"phone_code": "synthetic-phone-code"}, "synthetic-phone-code"),
        ({"proof_token": "synthetic-proof"}, "synthetic-proof"),
        ({"raw": "arbitrary-provider-data"}, "arbitrary-provider-data"),
        ("Bearer synthetic-bearer", "synthetic-bearer"),
        ("MediaGrant synthetic-grant", "synthetic-grant"),
        ("eyJabc.defgh.ijkl", "eyJabc.defgh.ijkl"),
        ("postgresql://user:synthetic-pass@host/db", "synthetic-pass"),
        ("phone_code=synthetic-code", "synthetic-code"),
        ("-----BEGIN PRIVATE KEY-----\nsynthetic-key\n-----END PRIVATE KEY-----", "synthetic-key"),
        ("13800000000", "13800000000"),
    ],
)
def test_credentials_redacted(value, forbidden):
    assert forbidden not in json.dumps(redact(value))


def test_configuration_override_preserves_security():
    base = yaml.safe_load((common.ROOT / "deploy/staging/compose.staging.yml").read_text())
    patch = yaml.safe_load(
        (common.ROOT / "deploy/staging-recovery/compose.low-resource.override.yml").read_text()
    )
    result = validate_override(base, patch)
    assert result["ok"]
    for name in ("api", "db", "proxy"):
        for key in ("ports", "volumes", "networks", "labels", "read_only", "user", "cap_drop"):
            assert result["combined"]["services"][name].get(key) == base["services"][name].get(key)
    bad = copy.deepcopy(patch)
    bad["services"]["proxy"]["ports"] = ["0.0.0.0:443:8080"]
    assert not validate_override(base, bad)["ok"]


def test_timeline_unknown_times_not_fabricated():
    result = build(common.ROOT)
    events = {item["id"]: item for item in result["events"]}
    assert events["user-reboot"]["time"] == "TIME_NOT_VERIFIED"
    assert events["tls"]["time"] == "TIME_NOT_VERIFIED"
    assert events["ssh-timeout"]["time"] == "2026-10-23T18:38:34.512040+00:00"
    assert result["rootCause"] == "NOT_VERIFIED"


def test_cli_refuses_remote_and_overwrite(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["offline", "--remote"])
    with pytest.raises(SystemExit) as exc:
        common.cli(lambda root: {"ok": True})
    assert exc.value.code == 2
    monkeypatch.setattr(sys, "argv", ["offline", "--output", common.OLD + "/existing.json"])
    assert common.cli(lambda root: {"ok": True}) == 2
    assert "OUTPUT_MUST_BE_NEW_RECOVERY_EVIDENCE" in capsys.readouterr().out


def test_supplied_budget_status_cannot_bypass_measurements():
    data = plan("stop_owned_audit_container", "SCOPED_RECOVERY")
    data.update(
        existingServicesVerified=True,
        remoteState="VERIFIED_READ_ONLY",
        resourceBudget={"status": "LOW_LOAD_REVIEW_ONLY"},
    )
    assert validate_plan(data, NOW)["reason"] == "REMOTE_STATE_AND_RESOURCE_BASELINE_REQUIRED"


@pytest.mark.parametrize("text", ['{"ok":true,"ok":false}', '{"number":NaN}'])
def test_ambiguous_json_input_rejected(tmp_path, text):
    (tmp_path / "input.json").write_text(text)
    with pytest.raises(Refused):
        common.load(tmp_path, "input.json")


def test_link_guard_simulated_without_os_privilege(tmp_path, monkeypatch):
    target = tmp_path / "link.json"
    original = type(target).is_symlink
    monkeypatch.setattr(
        type(target), "is_symlink", lambda value: value == target or original(value)
    )
    with pytest.raises(Refused):
        common.public_path(tmp_path, "link.json")


@pytest.mark.parametrize(
    "role,field,value",
    [
        ("api", "healthcheck", {"test": ["CMD-SHELL", "arbitrary-shell"]}),
        ("db", "command", ["postgres", "-c", "fsync=off"]),
        ("api", "environment", {"WECHAT_AUTH_ENABLED": "true"}),
        ("proxy", "mem_limit", "unlimited"),
        ("api", "logging", {"driver": "none"}),
        ("proxy", "restart", "always"),
    ],
)
def test_candidate_cannot_weaken_config(role, field, value):
    base = yaml.safe_load((common.ROOT / "deploy/staging/compose.staging.yml").read_text())
    patch = yaml.safe_load(
        (common.ROOT / "deploy/staging-recovery/compose.low-resource.override.yml").read_text()
    )
    patch["services"][role][field] = value
    assert not validate_override(base, patch)["ok"]


@pytest.mark.parametrize("data", [[], None, {"authorization": "SYNTHETIC_SENSITIVE"}])
def test_cli_malformed_input_fails_closed(tmp_path, monkeypatch, capsys, data):
    (tmp_path / "input.json").write_text(json.dumps(data))
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["offline", "--input", "input.json"])
    assert common.cli(validate_plan, needs_input=True) == 2
    result = json.loads(capsys.readouterr().out)
    assert not result["ok"]
    assert "SYNTHETIC_SENSITIVE" not in json.dumps(result)


@pytest.mark.parametrize(
    "key", ["accessToken", "JWT_SECRET_KEY", "privateKey", "appSecret", "apiKey"]
)
def test_sensitive_key_variants(key):
    assert "synthetic-sensitive" not in json.dumps(redact({key: "synthetic-sensitive"}))


def test_phone_like_digits_in_sha_not_redacted():
    sha = "a" * 20 + "13800000000" + "b" * 33
    assert redact({"sha256": sha}) == {"sha256": sha}
    assert redact({"accessToken": sha})["accessToken"] == "[REDACTED]"


def test_output_exists_prevents_analyzer_side_effect(tmp_path, monkeypatch, capsys):
    relative = common.NEW + "/existing.json"
    common.write_new(tmp_path, relative, {})
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["offline", "--output", relative])
    called = []
    assert common.cli(lambda root: called.append(True)) == 2
    assert not called and "OUTPUT_EXISTS" in capsys.readouterr().out
