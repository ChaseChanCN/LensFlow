"""Synthetic arithmetic, classification and authorization safety checks."""

import ast
from datetime import UTC, datetime, timedelta

import pytest

from scripts.staging_host_capacity.model import (
    datum,
    memory_model,
    number,
    quote_ready,
    recommendation,
    storage_model,
)
from scripts.staging_host_capacity.probe_plan import (
    FINGERPRINT,
    HOST,
    OPERATIONS,
    authorize,
    plan,
    template_sha,
)
from scripts.staging_host_capacity.readonly_program import PROGRAM
from scripts.staging_v2.common import Refused


@pytest.mark.parametrize("value", [-1, True, None, float("inf"), float("nan"), "4096"])
def test_invalid_capacity_never_becomes_measurement(value):
    with pytest.raises(ValueError):
        number(value, "TEST")


def test_headroom_gap_is_not_upgrade_size_and_rss_is_not_double_counted():
    result = memory_model(1613.0859375, 617.02734375)
    assert result["minimumObservedHeadroomShortfallMiB"]["value"] == 214.97265625
    assert result["observedPressureFootprintMiB"]["value"] == 996.05859375
    assert not result["processRssAddedAgain"] and not result["swapCountsAsRam"]
    assert not result["oldDeploymentPermitted"]
    assert result["productionPeak"] is None


def test_assumptions_remain_assumptions_even_when_8g_has_margin():
    result = memory_model(1613, 617)
    assert result["options"]["existing_4c8g"]["marginAtPlanningHighMiB"] > 0
    components = {x["name"]: x for x in result["dedicated"]["components"]}
    assert components["os_and_base_services"]["classification"] == "ASSUMED"
    assert components["lensflow_container_caps"]["classification"] == "DERIVED"
    assert (
        result["options"]["dedicated_2c4g"]["classification"]
        == "CONDITIONALLY_SUITABLE"
    )


@pytest.mark.parametrize("total,available", [(0, 0), (1, 2), (1, -1)])
def test_invalid_memory_relation(total, available):
    with pytest.raises(ValueError):
        memory_model(total, available)


def test_unknown_value_cannot_be_reported_measured():
    assert datum(None, "MiB", "UNKNOWN", "missing")["value"] is None
    with pytest.raises(ValueError):
        datum(0, "MiB", "UNKNOWN", "missing")


def test_archives_are_not_runtime_disk_and_no_automatic_cleanup():
    result = storage_model(474315776, 900000000, 8081833984, 41882943488)
    assert result["incrementalSharedGiB"] > result["sharedCurrentFreeGiB"]
    assert not result["layerPayloadIsFilesystemUsage"]
    assert not result["automaticCleanupAllowed"] and not result["verifiedStorageBudget"]
    assert result["mysqlMailWebsiteSizes"] is None


def test_public_catalog_and_missing_quote_are_not_account_price():
    assert not quote_ready({})
    assert not quote_ready({"source": "PUBLIC_CATALOG", "compute": 0})


def test_recommendation_is_never_purchase_or_deployment_authority():
    result = recommendation(
        services_verified=True, peaks_verified=True, spec_eligible=True
    )
    assert not result["purchaseAuthorized"] and not result["resizeAuthorized"]
    assert not result["deploymentAuthorized"]
    assert result["lowestVerifiedCost"] == "PRICE_NOT_VERIFIED"


def receipt():
    now = datetime.now(UTC)
    return {
        "phase": "S1_HOST_CAPACITY",
        "level": 1,
        "host": HOST,
        "user": "root",
        "port": 22,
        "fingerprint": FINGERPRINT,
        "maxConnections": 1,
        "connectionsUsed": 0,
        "maxRemotePrograms": 1,
        "maxPasswordInputs": 1,
        "clientLimitSeconds": 90,
        "operations": OPERATIONS,
        "programTemplateSHA256": template_sha(),
        "issuedAt": now.isoformat(),
        "expiresAt": (now + timedelta(minutes=20)).isoformat(),
        "humanReference": "synthetic-direct-human",
    }


def test_json_is_not_human_authorization_and_old_scope_is_not_new_scope():
    with pytest.raises(Refused):
        authorize(receipt(), None)
    authorize(receipt(), "synthetic-direct-human")


@pytest.mark.parametrize(
    "key,value",
    [
        ("phase", "S1_SSH_READONLY"),
        ("level", True),
        ("connectionsUsed", 1),
        ("maxConnections", 2),
        ("maxPasswordInputs", 2),
        ("maxRemotePrograms", 2),
        ("clientLimitSeconds", 300),
        ("host", "other"),
        ("fingerprint", "old"),
        ("programTemplateSHA256", "changed"),
        ("authorized", True),
        ("command", "reboot"),
        ("operations", ["deploy"]),
        ("expiresAt", "2026-01-01T00:00:00+00:00"),
    ],
)
def test_wrong_grant_refused(key, value):
    value_receipt = receipt()
    value_receipt[key] = value
    with pytest.raises(Refused):
        authorize(value_receipt, "synthetic-direct-human")


def test_plan_preserves_native_host_key_pinning_and_no_secret_argument(tmp_path):
    pin = tmp_path / "public-known-hosts"
    pin.write_text("synthetic-public-key")
    args, source = plan(pin, "a" * 32)
    assert "StrictHostKeyChecking=yes" in args and "ConnectionAttempts=1" in args
    assert "HostKeyAlgorithms=ssh-ed25519" in args and "-F" not in args
    assert args[-2] == "root@8.138.5.87"
    compile(source, "<capacity-plan>", "exec")
    assert "range(1,13)" in source and "index*5" in source
    assert not any(
        s in PROGRAM
        for s in ["write_text", "shell=True", "sshd_config", "docker.sock", "requests."]
    )
    assert "'deploymentAdmitted']=False" in source
    assert "smaps_rollup" in source and "2048" in source and "matched>32" in source


def test_nonce_injection_refused(tmp_path):
    with pytest.raises(Refused):
        plan(tmp_path / "x", "injected")


def sample_value():
    return {
        "memoryKiB": {"MemAvailable": 600 * 1024},
        "swapIn": 0,
        "swapOut": 0,
        "oomKill": 0,
        "ticks": [100, 0, 0, 100, 0, 0, 0, 0],
        "psi": {"memory": {"full": {"avg10": 0}}, "io": {"full": {"avg10": 0}}},
    }


def danger_helper():
    # Compile exactly one pure function; no Linux imports or probe entry block.
    node = next(
        x
        for x in ast.parse(PROGRAM).body
        if isinstance(x, ast.FunctionDef) and x.name == "danger"
    )
    module = ast.Module(body=[node], type_ignores=[])
    scope = {}
    exec(compile(module, "<fixed-danger-helper>", "exec"), scope)  # noqa: S102 -- fixed synthetic helper only
    return scope["danger"]


@pytest.mark.parametrize(
    "change,reason",
    [
        ("low_memory", "AVAILABLE_BELOW_READONLY_EMERGENCY_128MIB"),
        ("swapIn", "SWAPIN_ACTIVITY"),
        ("swapOut", "SWAPOUT_ACTIVITY"),
        ("oomKill", "OOMKILL_ACTIVITY"),
        ("cpu", "CPU_BUSY_AT_LEAST_95_PERCENT"),
        ("memory", "MEMORY_PRESSURE"),
        ("io", "IO_PRESSURE"),
    ],
)
def test_fixed_program_stops_on_pressure_without_running_remote(change, reason):
    # Define helpers only. Never execute the identity/probe entry block.
    danger = danger_helper()
    a, b = sample_value(), sample_value()
    b["ticks"] = [150, 0, 0, 150, 0, 0, 0, 0]
    if change == "low_memory":
        b["memoryKiB"]["MemAvailable"] = 100 * 1024
    elif change in {"swapIn", "swapOut", "oomKill"}:
        b[change] = 1
    elif change == "cpu":
        b["ticks"] = [200, 0, 0, 100, 0, 0, 0, 0]
    else:
        b["psi"][change]["full"]["avg10"] = 20
    assert reason in danger(a, b)


def test_readonly_emergency_threshold_does_not_admit_old_host():
    danger = danger_helper()
    a, b = sample_value(), sample_value()
    b["ticks"] = [150, 0, 0, 150, 0, 0, 0, 0]
    assert danger(a, b) == []
    assert (
        memory_model(1613, 600)["minimumObservedHeadroomShortfallMiB"]["value"] == 232
    )
    assert not memory_model(1613, 600)["oldDeploymentPermitted"]
