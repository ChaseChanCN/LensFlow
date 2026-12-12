"""Pure fixtures: no real host commands, connections, databases or services."""

import copy
import json
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.staging_deploy_v3 import remote_guard as guard


@pytest.fixture
def scope():
    return {
        "namespace": "lensflow_s1_0123456789abcdef",
        "owner": "s1-owned:" + "a" * 64,
        "root": guard.ROOT,
        "loopbackPort": 47115,
        "subnets": ["172.30.240.0/28", "172.30.240.16/28"],
    }


def sample():
    pressure = {"some": {"avg10": 0.0, "avg60": 0.0, "avg300": 0.0, "total": 100}}
    return {
        "memTotalBytes": 15 * guard.GIB,
        "memAvailableBytes": 10 * guard.GIB,
        "swapTotalBytes": guard.GIB,
        "swapUsedBytes": 0,
        "swapIn": 0,
        "swapOut": 0,
        "oomKill": 3,
        "cpuTotalTicks": 1000,
        "cpuIdleTicks": 900,
        "cpuCount": 4,
        "psi": {kind: copy.deepcopy(pressure) for kind in ("cpu", "memory", "io")},
    }


def absent_docker_units():
    return {
        name: {
            "Id": name,
            "LoadState": "not-found",
            "ActiveState": "inactive",
            "SubState": "dead",
        }
        for name in sorted(guard.DOCKER_UNIT_IDS)
    }


def unit_output(records):
    return "\n\n".join(
        "\n".join(f"{key}={value}" for key, value in row.items()) for row in records
    )


@pytest.mark.parametrize(
    "field,value", [("cpuCount", 3), ("memTotalBytes", 11 * guard.GIB)]
)
def test_upgraded_capacity_cannot_silently_regress(before, scope, field, value):
    before["resources"]["samples"][0][field] = value
    if field == "memTotalBytes":
        before["resources"]["samples"][0]["memAvailableBytes"] = 10 * guard.GIB
    with pytest.raises(guard.GuardRefused, match="CAPACITY_MISMATCH"):
        guard.check_snapshot(before, scope)


def test_sustained_cpu_saturation_blocks_new_deployment(before, scope):
    before["resources"]["cpuBusyPercent"] = 85
    with pytest.raises(guard.GuardRefused, match="CPU_PRESSURE"):
        guard.check_snapshot(before, scope)


@pytest.mark.parametrize(
    "kind,mode,threshold",
    [("memory", "some", 1), ("cpu", "some", 20), ("io", "full", 10)],
)
def test_pressure_thresholds_block_even_with_free_memory(
    before, scope, kind, mode, threshold
):
    row = copy.deepcopy(before["resources"]["samples"][0]["psi"][kind]["some"])
    row["avg10"] = threshold
    before["resources"]["samples"][0]["psi"][kind][mode] = row
    with pytest.raises(guard.GuardRefused, match="PSI_PRESSURE"):
        guard.check_snapshot(before, scope)


@pytest.fixture
def before(scope):
    return {
        "format": "LENSFLOW_V3_READONLY_HOST_GUARD_V1",
        "scopeSHA256": guard.validate_scope(scope)["scopeSHA256"],
        "observedAtUTC": "2026-10-31T00:00:00+00:00",
        "identity": {
            "hostname": guard.EXPECTED_HOST,
            "uid": 0,
            "architecture": "x86_64",
            "osId": "ubuntu",
            "osVersion": "24.04",
            "bootId": "bd0a6396-67e4-4228-ab46-04ae9b6048d7",
        },
        "resources": {
            "samples": [sample(), sample()],
            "sampleElapsedSeconds": 1.01,
            "cpuBusyPercent": 2.5,
            "diskTotalBytes": 78 * guard.GIB,
            "diskAvailableBytes": 44 * guard.GIB,
        },
        "kernel": {
            "release": "6.8.0-test",
            "cgroupV2": True,
            "controllers": ["cpu", "memory", "pids"],
            "overlay": True,
            "seccompActions": ["allow", "errno", "kill_process"],
        },
        "rootPath": {
            "parentSafe": True,
            "exists": False,
            "safe": False,
            "ownerMatches": False,
        },
        "services": {
            name: {
                "Id": min(ids),
                "LoadState": "loaded",
                "ActiveState": "active",
                "SubState": "exited" if name == "postfix" else "running",
                "NRestarts": 0,
            }
            for name, ids in guard.SERVICE_IDS.items()
        },
        "dockerUnits": absent_docker_units(),
        "listeners": {
            **{str(p): ["0.0.0.0", "::"] for p in guard.CRITICAL_PORTS},
            "47115": [],
        },
        "networks": ["127.0.0.0/8", "10.10.0.0/24"],
        "dockerProcesses": [],
        "dockerSockets": {"foreignCount": 0, "ownedCount": 0, "expectedPresent": False},
        "firewallSHA256": {"iptables": "b" * 64},
        "forwarding": {"ipv4": "0", "ipv6": "0"},
        "mysqlSQL": "NOT_VERIFIED_ACCEPTED_EXTERNAL_SERVICE",
        "remoteStateWrites": 0,
        "rawOutputPersisted": False,
    }


@pytest.fixture
def after(before, scope):
    value = copy.deepcopy(before)
    value["rootPath"] = {
        "parentSafe": True,
        "exists": True,
        "safe": True,
        "ownerMatches": True,
    }
    value["listeners"]["47115"] = ["127.0.0.1"]
    value["networks"] += [*scope["subnets"], "172.30.240.1/32", "172.30.240.15/32"]
    value["dockerProcesses"] = [
        {"name": "dockerd", "pid": 1234, "owned": True},
        {"name": "containerd", "pid": 1235, "owned": True},
    ]
    value["dockerSockets"] = {
        "foreignCount": 0,
        "ownedCount": 2,
        "expectedPresent": True,
    }
    return value


def refuses(code, function, *args, **kwargs):
    with pytest.raises(guard.GuardRefused, match="^" + code + "$"):
        function(*args, **kwargs)


def test_valid_before_and_after_are_pure(before, after, scope, monkeypatch):
    monkeypatch.setattr(
        guard, "snapshot", lambda *_: pytest.fail("pure checks must not collect")
    )
    assert guard.check_snapshot(before, scope)["phase"] == "initial"
    assert guard.compare(before, after, scope)["existingServicesUnchanged"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("root", "/opt/other"),
        ("root", guard.ROOT + "/"),
        ("loopbackPort", 47116),
        ("loopbackPort", True),
        ("namespace", "production"),
        ("owner", "root"),
    ],
)
def test_scope_is_exact(scope, field, value):
    scope[field] = value
    refuses("GUARD_SCOPE_INVALID", guard.validate_scope, scope)


@pytest.mark.parametrize(
    "subnets",
    [
        ["172.30.240.0/27", "172.30.240.32/28"],
        ["172.30.240.1/28", "172.30.240.16/28"],
        ["172.30.240.0/28", "172.30.240.0/28"],
        ["8.8.8.0/28", "172.30.240.16/28"],
        ["::/28", "172.30.240.16/28"],
    ],
)
def test_subnet_scope_is_two_disjoint_private_ipv4_28(scope, subnets):
    scope["subnets"] = subnets
    refuses("GUARD_SUBNET_INVALID", guard.validate_scope, scope)


def test_extra_scope_key_rejected(scope):
    scope["password"] = "never-a-real-secret"
    refuses("GUARD_SCOPE_INVALID", guard.validate_scope, scope)


@pytest.mark.parametrize(
    "field,value",
    [
        ("hostname", "other-host"),
        ("uid", 1000),
        ("architecture", "aarch64"),
        ("osVersion", "22.04"),
        ("osId", "debian"),
        ("bootId", "invalid"),
    ],
)
def test_host_pin(before, scope, field, value):
    before["identity"][field] = value
    refuses("GUARD_HOST_IDENTITY_MISMATCH", guard.check_snapshot, before, scope)


@pytest.mark.parametrize(
    "metric,value",
    [
        ("memAvailableBytes", float("nan")),
        ("memAvailableBytes", float("inf")),
        ("memAvailableBytes", True),
        ("memAvailableBytes", "10000000000"),
        ("memAvailableBytes", -1),
        ("swapUsedBytes", -1),
        ("oomKill", float("inf")),
    ],
)
def test_resource_metrics_are_finite_unsigned_integers(before, scope, metric, value):
    before["resources"]["samples"][0][metric] = value
    refuses("GUARD_METRIC_INVALID", guard.check_snapshot, before, scope)


@pytest.mark.parametrize(
    "key,value",
    [
        ("diskAvailableBytes", float("nan")),
        ("diskAvailableBytes", float("inf")),
        ("diskAvailableBytes", True),
        ("cpuBusyPercent", float("nan")),
        ("sampleElapsedSeconds", float("inf")),
        ("sampleElapsedSeconds", 5.01),
    ],
)
def test_disk_cpu_and_window_finite(before, scope, key, value):
    before["resources"][key] = value
    refuses("GUARD_METRIC_INVALID", guard.check_snapshot, before, scope)


def test_initial_and_runtime_headroom_thresholds(before, after, scope):
    for sample in before["resources"]["samples"]:
        sample["memAvailableBytes"] = 4 * guard.GIB
    before["resources"]["diskAvailableBytes"] = 20 * guard.GIB
    guard.check_snapshot(before, scope)
    for sample in after["resources"]["samples"]:
        sample["memAvailableBytes"] = 2 * guard.GIB
    after["resources"]["diskAvailableBytes"] = 12 * guard.GIB
    guard.compare(before, after, scope)
    after["resources"]["samples"][0]["memAvailableBytes"] -= 1
    refuses("GUARD_MEMORY_HEADROOM_LOW", guard.compare, before, after, scope)


@pytest.mark.parametrize("phase,minimum", [("initial", 20), ("runtime", 12)])
def test_disk_low_refuses(before, after, scope, phase, minimum):
    value = before if phase == "initial" else after
    value["resources"]["diskAvailableBytes"] = minimum * guard.GIB - 1
    refuses("GUARD_DISK_HEADROOM_LOW", guard.check_snapshot, value, scope, phase=phase)


@pytest.mark.parametrize("field", ["oomKill", "swapIn", "swapOut", "swapUsedBytes"])
def test_new_oom_or_swap_refuses(before, after, scope, field):
    for row in after["resources"]["samples"]:
        row[field] += 1
    refuses("GUARD_OOM_OR_SWAP_CHANGED", guard.compare, before, after, scope)


def test_counter_change_inside_one_snapshot_refuses(before, scope):
    before["resources"]["samples"][1]["oomKill"] += 1
    refuses("GUARD_OOM_OR_SWAP_CHANGED", guard.check_snapshot, before, scope)


@pytest.mark.parametrize(
    "subnet", ["172.30.0.0/16", "172.30.240.5/32", "172.30.240.0/28"]
)
def test_initial_route_or_address_overlap_refuses(before, scope, subnet):
    before["networks"].append(subnet)
    refuses("GUARD_SUBNET_OVERLAP", guard.check_snapshot, before, scope)


def test_runtime_allows_own_subnet_local_routes_but_not_other_network_changes(
    before, after, scope
):
    guard.compare(before, after, scope)
    after["networks"].append("10.20.0.0/24")
    refuses("GUARD_EXISTING_NETWORK_CHANGED", guard.compare, before, after, scope)


def test_postfix_active_exited_requires_smtp_listener(before, scope):
    assert before["services"]["postfix"]["SubState"] == "exited"
    guard.check_snapshot(before, scope)
    before["listeners"]["25"] = []
    refuses("GUARD_CRITICAL_LISTENER_MISSING", guard.check_snapshot, before, scope)


@pytest.mark.parametrize("service", ["nginx", "mysql", "postfix", "dovecot", "ssh"])
def test_service_must_remain_active(before, after, scope, service):
    after["services"][service]["ActiveState"] = "inactive"
    refuses("GUARD_SERVICE_UNHEALTHY", guard.compare, before, after, scope)


def test_service_restart_or_listener_binding_change_refuses(before, after, scope):
    after["services"]["nginx"]["NRestarts"] += 1
    refuses("GUARD_EXISTING_SERVICE_CHANGED", guard.compare, before, after, scope)
    after["services"]["nginx"]["NRestarts"] -= 1
    after["listeners"]["443"] = ["127.0.0.1"]
    refuses("GUARD_EXISTING_LISTENER_CHANGED", guard.compare, before, after, scope)


def test_initial_port_busy_and_runtime_public_binding_refuse(before, after, scope):
    before["listeners"]["47115"] = ["127.0.0.1"]
    refuses("GUARD_LOOPBACK_PORT_BUSY", guard.check_snapshot, before, scope)
    after["listeners"]["47115"] = ["0.0.0.0"]
    refuses(
        "GUARD_LOOPBACK_BINDING_INVALID",
        guard.check_snapshot,
        after,
        scope,
        phase="runtime",
    )


@pytest.mark.parametrize("stage", ["mkdir", "daemon", "proxy"])
def test_intermediate_runtime_stages_are_not_business_readiness_checks(
    before, after, scope, stage
):
    if stage == "mkdir":
        after["dockerProcesses"] = []
        after["dockerSockets"] = {
            "foreignCount": 0,
            "ownedCount": 0,
            "expectedPresent": False,
        }
    if stage != "proxy":
        after["listeners"]["47115"] = []
    guard.compare(before, after, scope)


@pytest.mark.parametrize("field", ["exists", "safe", "ownerMatches", "parentSafe"])
def test_runtime_root_ownership(before, after, scope, field):
    after["rootPath"][field] = False
    code = (
        "GUARD_ROOT_PARENT_UNSAFE"
        if field == "parentSafe"
        else "GUARD_ROOT_OWNERSHIP_MISMATCH"
    )
    refuses(code, guard.compare, before, after, scope)


def test_initial_existing_root_or_daemon_refused(before, scope):
    before["rootPath"]["exists"] = True
    refuses("GUARD_ROOT_NOT_NEW", guard.check_snapshot, before, scope)
    before["rootPath"]["exists"] = False
    before["dockerProcesses"] = [{"name": "dockerd", "pid": 1234, "owned": False}]
    refuses("GUARD_FOREIGN_DOCKER_RESOURCE", guard.check_snapshot, before, scope)


@pytest.mark.parametrize("resource", ["socket", "process", "unit", "duplicate"])
def test_foreign_docker_refused(before, after, scope, resource):
    if resource == "socket":
        after["dockerSockets"]["foreignCount"] = 1
    elif resource == "process":
        after["dockerProcesses"][0]["owned"] = False
    elif resource == "unit":
        after["dockerUnits"]["docker.service"]["ActiveState"] = "active"
    else:
        after["dockerProcesses"].append({"name": "dockerd", "pid": 1236, "owned": True})
    code = (
        "GUARD_FOREIGN_DOCKER_UNIT"
        if resource == "unit"
        else "GUARD_FOREIGN_DOCKER_RESOURCE"
    )
    refuses(code, guard.compare, before, after, scope)


def test_firewall_and_forwarding_unchanged(before, after, scope):
    after["firewallSHA256"]["iptables"] = "c" * 64
    refuses("GUARD_FIREWALL_CHANGED", guard.compare, before, after, scope)
    after["firewallSHA256"] = copy.deepcopy(before["firewallSHA256"])
    after["forwarding"]["ipv4"] = "1"
    refuses("GUARD_FORWARDING_CHANGED", guard.compare, before, after, scope)


def test_at_least_one_firewall_hash_required(before, scope):
    before["firewallSHA256"] = {}
    refuses("GUARD_FIREWALL_UNAVAILABLE", guard.check_snapshot, before, scope)


def test_firewall_fallback_requires_at_least_one_parseable_view(monkeypatch):
    monkeypatch.setattr(
        guard,
        "_command",
        lambda key, **_: "" if key == "iptables" else '{"nftables":[]}',
    )
    assert set(guard._firewall()) == {"nft"}
    monkeypatch.setattr(guard, "_command", lambda *_, **__: None)
    refuses("GUARD_FIREWALL_UNAVAILABLE", guard._firewall)


def test_iptables_counters_and_timestamp_comments_normalized_without_hiding_rules():
    a = "# Generated at old time\n*filter\n:INPUT ACCEPT [4:200]\n-A INPUT -c 5 300 -j ACCEPT\nCOMMIT\n"
    b = (
        a.replace("old time", "new time")
        .replace("[4:200]", "[88:900]")
        .replace("-c 5 300", "-c 9 700")
    )
    assert guard.firewall_hash(a, "iptables") == guard.firewall_hash(b, "iptables")
    assert guard.firewall_hash(a, "iptables") != guard.firewall_hash(
        b.replace("-j ACCEPT", "-j DROP"), "iptables"
    )


def test_iptables_literal_comment_or_string_is_not_a_counter():
    a = '*filter\n:INPUT ACCEPT [0:0]\n-A INPUT -m comment --comment "[1:2]" -j ACCEPT\nCOMMIT\n'
    assert guard.firewall_hash(a, "iptables") != guard.firewall_hash(
        a.replace("[1:2]", "[3:4]"), "iptables"
    )


def test_nft_only_counter_values_and_metadata_normalized():
    a = {
        "nftables": [
            {"metainfo": {"timestamp": "old"}},
            {
                "rule": {
                    "handle": 1,
                    "expr": [
                        {"counter": {"packets": 1, "bytes": 20}},
                        {"quota": {"bytes": 1000}},
                    ],
                    "comment": "unchanged",
                }
            },
        ]
    }
    b = copy.deepcopy(a)
    b["nftables"][0]["metainfo"]["timestamp"] = "new"
    b["nftables"][1]["rule"]["handle"] = 9
    b["nftables"][1]["rule"]["expr"][0]["counter"] = {"packets": 9, "bytes": 400}
    assert guard.firewall_hash(json.dumps(a), "nft") == guard.firewall_hash(
        json.dumps(b), "nft"
    )
    b["nftables"][1]["rule"]["expr"][1]["quota"]["bytes"] = 2000
    assert guard.firewall_hash(json.dumps(a), "nft") != guard.firewall_hash(
        json.dumps(b), "nft"
    )


@pytest.mark.parametrize(
    "text,kind", [("", "iptables"), ("{}", "nft"), ("not json", "nft")]
)
def test_unknown_firewall_format_fails_closed(text, kind):
    refuses("GUARD_FIREWALL_FORMAT", guard.firewall_hash, text, kind)


def test_unit_projection_and_mysql_alias():
    rows = []
    for name, ids in guard.SERVICE_IDS.items():
        rows.append(
            f"Id={min(ids)}\nLoadState=loaded\nActiveState=active\n"
            f"SubState={'exited' if name == 'postfix' else 'running'}\nNRestarts=0"
        )
    value = guard.parse_units("\n\n".join(rows))
    assert value["postfix"]["SubState"] == "exited"
    assert set(value) == set(guard.SERVICE_IDS)


def test_protected_service_counter_remains_mandatory(before):
    del before["services"]["nginx"]["NRestarts"]
    refuses(
        "GUARD_UNIT_FORMAT",
        guard.parse_units,
        unit_output(before["services"].values()),
    )


def test_absent_docker_units_need_no_service_restart_counter(before, scope):
    rows = absent_docker_units()
    parsed = guard.parse_units(unit_output(rows.values()), services=False)
    assert parsed == rows and all("NRestarts" not in row for row in parsed.values())
    before["dockerUnits"] = parsed
    assert guard.check_snapshot(before, scope)["phase"] == "initial"
    rows["docker.service"]["NRestarts"] = "7"
    parsed = guard.parse_units(unit_output(rows.values()), services=False)
    assert parsed["docker.service"]["NRestarts"] == 7
    assert "NRestarts" not in parsed["docker.socket"]


@pytest.mark.parametrize("services", [True, False])
@pytest.mark.parametrize("counter", ["", "-1", "1.5", "unknown"])
def test_present_restart_counters_must_be_numeric(before, services, counter):
    rows = before["services"] if services else absent_docker_units()
    next(iter(rows.values()))["NRestarts"] = counter
    refuses(
        "GUARD_UNIT_FORMAT",
        guard.parse_units,
        unit_output(rows.values()),
        services=services,
    )


@pytest.mark.parametrize("services", [True, False])
@pytest.mark.parametrize(
    "invalid",
    [
        "empty",
        "partial",
        "duplicate-block",
        "duplicate-key",
        "unknown-field",
        "unknown-id",
        "raw-line",
    ],
)
def test_unit_parser_rejects_incomplete_or_ambiguous_output(before, services, invalid):
    rows = list((before["services"] if services else absent_docker_units()).values())
    if invalid == "empty":
        rows = []
    elif invalid == "partial":
        rows.pop()
    elif invalid == "duplicate-block":
        rows.append(copy.deepcopy(rows[0]))
    elif invalid == "unknown-field":
        rows[0]["Unexpected"] = "value"
    elif invalid == "unknown-id":
        rows[0]["Id"] = "another.service"
    text = unit_output(rows)
    if invalid == "duplicate-key":
        text = text.replace("LoadState=", "Id=" + rows[0]["Id"] + "\nLoadState=", 1)
    elif invalid == "raw-line":
        text += "\nignored-diagnostic-must-refuse"
    refuses("GUARD_UNIT_FORMAT", guard.parse_units, text, services=services)


@pytest.mark.parametrize("services", [True, False])
@pytest.mark.parametrize("field", guard.UNIT_CORE_FIELDS)
def test_unit_parser_requires_every_core_field(before, services, field):
    rows = before["services"] if services else absent_docker_units()
    del next(iter(rows.values()))[field]
    refuses(
        "GUARD_UNIT_FORMAT",
        guard.parse_units,
        unit_output(rows.values()),
        services=services,
    )


@pytest.mark.parametrize("services", [True, False])
@pytest.mark.parametrize("field", guard.UNIT_CORE_FIELDS[1:])
@pytest.mark.parametrize("value", ["", " ", "inactive ", "bad=value"])
def test_unit_parser_refuses_malformed_state_values(before, services, field, value):
    rows = before["services"] if services else absent_docker_units()
    next(iter(rows.values()))[field] = value
    refuses(
        "GUARD_UNIT_FORMAT",
        guard.parse_units,
        unit_output(rows.values()),
        services=services,
    )


@pytest.mark.parametrize("name", sorted(guard.DOCKER_UNIT_IDS))
@pytest.mark.parametrize(
    "load,active,sub",
    [
        ("loaded", "inactive", "dead"),
        ("masked", "inactive", "dead"),
        ("error", "inactive", "dead"),
        ("not-found", "active", "listening"),
        ("not-found", "activating", "start"),
        ("not-found", "reloading", "reload"),
        ("not-found", "deactivating", "stop"),
        ("not-found", "failed", "failed"),
        ("not-found", "inactive", "unknown"),
    ],
)
def test_only_explicit_absent_docker_units_are_admitted(
    before, scope, name, load, active, sub
):
    rows = absent_docker_units()
    rows[name].update(LoadState=load, ActiveState=active, SubState=sub)
    before["dockerUnits"] = guard.parse_units(
        unit_output(rows.values()), services=False
    )
    refuses("GUARD_FOREIGN_DOCKER_UNIT", guard.check_snapshot, before, scope)


@pytest.mark.parametrize(
    "invalid",
    [
        "missing",
        "empty",
        "partial",
        "wrong-id",
        "extra-field",
        "missing-core",
        "bad-counter",
    ],
)
def test_snapshot_requires_complete_well_formed_docker_unit_projection(
    before, scope, invalid
):
    rows = before["dockerUnits"]
    if invalid == "missing":
        del before["dockerUnits"]
    elif invalid == "empty":
        rows.clear()
    elif invalid == "partial":
        rows.pop("docker.socket")
    elif invalid == "wrong-id":
        rows["docker.socket"]["Id"] = "docker.service"
    elif invalid == "extra-field":
        rows["docker.socket"]["Unexpected"] = "value"
    elif invalid == "missing-core":
        del rows["docker.socket"]["SubState"]
    else:
        rows["docker.socket"]["NRestarts"] = None
    refuses("GUARD_DOCKER_UNIT_FORMAT", guard.check_snapshot, before, scope)


@pytest.mark.parametrize(
    "failed_stage,error_code",
    [
        ("services", "GUARD_PROTECTED_SERVICE_UNIT_FORMAT"),
        ("docker_units", "GUARD_DOCKER_UNIT_FORMAT"),
    ],
)
def test_snapshot_unit_parser_failure_has_only_fixed_stage_context(
    before, scope, monkeypatch, failed_stage, error_code
):
    calls = []

    def command(key, **kwargs):
        calls.append((key, kwargs))
        assert key in {"services", "docker_units"}
        if key == failed_stage:
            return "Id=never-publish-raw-secret-value"
        return unit_output(before["services"].values())

    monkeypatch.setattr(guard.platform, "system", lambda: "Linux")
    monkeypatch.setattr(guard, "_identity", lambda: before["identity"])
    monkeypatch.setattr(guard, "_resource_snapshot", lambda: before["resources"])
    monkeypatch.setattr(guard, "_kernel", lambda: before["kernel"])
    monkeypatch.setattr(guard, "_root_metadata", lambda *_: before["rootPath"])
    monkeypatch.setattr(guard, "_command", command)
    refuses(error_code, guard.snapshot, scope)
    assert calls[-1] == (
        failed_stage,
        {"accept_nonzero": failed_stage == "docker_units"},
    )


def test_unit_collection_command_failure_is_not_hidden_as_parser_failure(monkeypatch):
    monkeypatch.setattr(
        guard,
        "_command",
        lambda *_, **__: (_ for _ in ()).throw(
            guard.GuardRefused("GUARD_COMMAND_FAILED")
        ),
    )
    refuses("GUARD_COMMAND_FAILED", guard._unit_snapshot, services=False)


def test_listener_projection_drops_noncritical_ports():
    value = guard.parse_listeners(
        "LISTEN 0 128 0.0.0.0:22 0.0.0.0:*\n"
        "LISTEN 0 128 [::]:443 [::]:*\n"
        "LISTEN 0 128 127.0.0.1:9999 0.0.0.0:*\n"
    )
    assert value["22"] == ["0.0.0.0"] and value["443"] == ["::"]
    assert "9999" not in value


def test_network_projection_skips_default_route_but_keeps_connected_and_local_addresses():
    value = guard.parse_networks(
        '[{"dst":"default","gateway":"10.0.0.1"},{"dst":"10.0.0.0/24"}]',
        '[{"addr_info":[{"family":"inet","local":"10.0.0.2","prefixlen":24}]}]',
    )
    assert value == ["10.0.0.0/24"]


@pytest.mark.parametrize(
    "text",
    [
        "some avg10=nan avg60=0 avg300=0 total=0",
        "some avg10=inf avg60=0 avg300=0 total=0",
    ],
)
def test_psi_nan_infinity_refused(text):
    refuses("GUARD_METRIC_INVALID", guard._pressure, text)


def test_initial_check_uses_snapshot_without_extra_io(before, scope, monkeypatch):
    monkeypatch.setattr(guard, "snapshot", lambda value: copy.deepcopy(before))
    assert guard.initial_check(scope) == before


def test_container_cgroup_is_only_proven_after_executor_ownership_validation(
    scope, monkeypatch
):
    monkeypatch.setattr(
        guard,
        "_root_metadata",
        lambda _: {
            "exists": True,
            "safe": True,
            "ownerMatches": True,
        },
    )
    monkeypatch.setattr(
        guard, "_read", lambda *_: f"0::/{guard._slice(scope)}/docker-abc.scope\n"
    )
    assert guard.verify_container_cgroup(4321, scope) == {
        "pid": 4321,
        "ownedSlice": True,
        "daemonUnit": False,
    }
    monkeypatch.setattr(guard, "_read", lambda *_: "0::/system.slice/other.service\n")
    refuses(
        "GUARD_CONTAINER_CGROUP_INVALID", guard.verify_container_cgroup, 4321, scope
    )


def test_command_catalog_is_read_only_and_contains_no_business_requests():
    source = Path(guard.__file__).read_text(encoding="utf-8")
    for paths, args in guard.COMMANDS.values():
        assert all(path.startswith(("/usr/", "/bin/", "/sbin/")) for path in paths)
        assert not {
            "start",
            "stop",
            "reload",
            "restart",
            "flush",
            "delete",
            "add",
            "SQL",
        } & set(args)
    assert "shell=True" not in source
    assert "requests." not in source and "urllib" not in source
    assert (
        "capture_output=True" not in source
    )  # output is bounded while reading, not afterward.


@pytest.mark.parametrize("name", ["dockerd", "containerd"])
def test_exact_process_path_and_unit_identity(scope, name):
    base = scope["root"] + "/engine/"
    executable = base + "bin/" + name
    argv = [executable]
    if name == "dockerd":
        argv += [
            "--host=unix://" + base + "docker.sock",
            "--data-root",
            base + "data",
            "--exec-root=" + base + "exec",
            "--pidfile=" + base + "dockerd.pid",
        ]
    else:
        argv += ["--config", base + "exec/containerd/containerd.toml"]
    cgroup = f"0::/{guard._slice(scope)}/{guard._unit(scope)}\n"
    assert guard.process_owned(name, executable, argv, cgroup, scope)
    assert not guard.process_owned(name, "/usr/bin/" + name, argv, cgroup, scope)
    assert not guard.process_owned(
        name, executable, argv, "0::/system.slice/other.service\n", scope
    )
    changed = [x.replace(base + "data", "/var/lib/docker") for x in argv]
    if name == "dockerd":
        assert not guard.process_owned(name, executable, changed, cgroup, scope)
    else:
        changed[-1] = base + "exec/../../production/config.toml"
        assert not guard.process_owned(name, executable, changed, cgroup, scope)


def test_duplicate_containerd_config_not_accepted(scope):
    base = scope["root"] + "/engine/"
    argv = [
        base + "bin/containerd",
        "--config",
        base + "exec/containerd/containerd.toml",
        "--config=/etc/other-config.toml",
    ]
    cgroup = f"0::/{guard._slice(scope)}/{guard._unit(scope)}\n"
    refuses(
        "GUARD_DAEMON_FLAGS_INVALID",
        guard.process_owned,
        "containerd",
        argv[0],
        argv,
        cgroup,
        scope,
    )


@pytest.mark.parametrize(
    "bad_child", ["engine", "engine/data", "engine/exec", "engine/docker.sock"]
)
def test_symlink_in_owned_engine_tree_refuses(scope, monkeypatch, bad_child):
    def meta(path, *_, **__):
        name = str(path).replace("\\", "/")
        mode = stat.S_IFDIR | 0o755
        if name == scope["root"] + "/" + bad_child:
            mode = stat.S_IFLNK | 0o777
        elif name.endswith("/owner.json"):
            mode = stat.S_IFREG | 0o600
        return SimpleNamespace(st_mode=mode, st_uid=0)

    monkeypatch.setattr(guard.os, "lstat", meta)
    monkeypatch.setattr(
        guard,
        "_read",
        lambda *_: json.dumps(
            {
                "namespace": scope["namespace"],
                "owner": scope["owner"],
            }
        ),
    )
    assert guard._root_metadata(scope)["safe"] is False


@pytest.mark.parametrize(
    "mutation",
    [
        lambda x: x.update(resources=None),
        lambda x: x.update(networks=None),
        lambda x: x.update(dockerProcesses=[None]),
        lambda x: x.update(services=None),
    ],
)
def test_malformed_fixture_never_exposes_python_or_sensitive_errors(
    before, scope, mutation
):
    mutation(before)
    with pytest.raises(guard.GuardRefused) as error:
        guard.check_snapshot(before, scope)
    assert str(error.value).startswith("GUARD_")
    assert "NoneType" not in str(error.value)


def test_command_uses_fixed_argv_minimal_env_and_bounded_streams(monkeypatch):
    calls = []

    class Stream:
        def __init__(self, number):
            self.number = number

        def fileno(self):
            return self.number

        def close(self):
            pass

    class Process:
        stdout, stderr = Stream(10), Stream(11)
        pid, returncode = 12345, 0

        def wait(self, timeout):
            assert 0 < timeout <= 3
            return 0

        def poll(self):
            return 0

    class Selector:
        def __init__(self):
            self.values = {}

        def register(self, stream, event, name):
            self.values[stream] = SimpleNamespace(fileobj=stream, data=name)

        def get_map(self):
            return self.values

        def select(self, timeout):
            assert 0 <= timeout <= 0.1
            return [(x, 0) for x in list(self.values.values())]

        def unregister(self, stream):
            del self.values[stream]

        def close(self):
            pass

    def popen(argv, **kwargs):
        calls.append((argv, kwargs))
        return Process()

    chunks = {10: [b"LISTEN 0 128 127.0.0.1:22 0.0.0.0:*\n", b""], 11: [b""]}
    monkeypatch.setattr(guard.os.path, "isfile", lambda _: True)
    monkeypatch.setattr(guard.os, "access", lambda *_: True)
    monkeypatch.setattr(guard.subprocess, "Popen", popen)
    monkeypatch.setattr(guard.selectors, "DefaultSelector", Selector)
    monkeypatch.setattr(guard.os, "read", lambda fd, _: chunks[fd].pop(0))
    value = guard._command("listeners")
    assert value.startswith("LISTEN")
    argv, kwargs = calls[0]
    assert argv == ["/usr/bin/ss", "-H", "-lnt"]
    assert kwargs["env"] == guard.ENV
    assert kwargs["stdin"] == guard.subprocess.DEVNULL
    assert kwargs["cwd"] == "/" and kwargs["start_new_session"] is True
    assert "shell" not in kwargs
