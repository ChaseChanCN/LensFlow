"""Negative operator admission tests; no SSH, real provider or Docker calls."""

import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def operator():
    code = "\n".join((ROOT/path).read_text(encoding="utf-8") for path in (
        "scripts/m2_r1_ops/common.py", "scripts/m2_r2/overlay.py", "deploy/m2-r2/remote_pilot.py"))
    ns = {"__name__": "operator_under_test"}
    exec(compile(code, "reviewed-operator", "exec"), ns)  # noqa: S102 -- fixed local operator under test
    events, calls = [], []
    ns["os"] = SimpleNamespace(umask=lambda _: None)
    ns["signal"] = SimpleNamespace(SIGALRM=14, signal=lambda *a: None, alarm=lambda *a: None)
    ns["host_snapshot"] = lambda: {"availableMemoryBytes": 4*1024**3, "availableDiskBytes": 5*1024**3}
    ns["sha"] = lambda path: ns["COMPOSE_SHA"] if str(path).endswith("docker-compose.yml") else (
        ns["R1_OVERRIDE_SHA"] if str(path).endswith("compose.m2-r1.override.json") else "private-env-hash")
    rows = {key: {"id": value, "owner": "s1-owned:"+"a"*64, "imageID": ns["R1_API"]}
            for key, value in ns["EXPECTED"].items()}
    ns["containers"] = lambda: rows
    ns["canonical_containers"] = lambda value: value
    ns["query_json"] = lambda *args: {"revision": "e1a3b5c7d989", "phoneIdentities": 0,
                                      "wechatIdentities": 0, "activeSms": 0}
    ns["checked_readiness"] = lambda: None
    ns["event"] = lambda name, **data: events.append({"event": name, **data})

    def docker(args, **kwargs):
        calls.append(args)
        if args[0] == "info":
            return ns["ENGINE"].encode()
        if args[:2] == ["network", "inspect"]:
            return json.dumps([{"Driver": "bridge", "Internal": False,
                "Labels": {"lensflow.s1.owner": rows["api"]["owner"]}}]).encode()
        pytest.fail("Unapproved Docker operation in prewrite test")

    ns["docker"] = docker
    return ns, rows, events, calls


def stopped(ns, events, expected):
    with pytest.raises(SystemExit) as error:
        ns["main"]()
    assert error.value.code == 2
    assert events[-1]["event"] == "PILOT_STOPPED"
    assert events[-1]["failure"] == expected
    assert events[-1]["apiSwitchAttempted"] is False


def test_low_memory_stops_before_upload_or_writes(operator):
    ns, _, events, _ = operator
    ns["host_snapshot"] = lambda: {"availableMemoryBytes": 1, "availableDiskBytes": 5*1024**3}
    stopped(ns, events, "RESOURCES_NOT_ADMITTED")


def test_foreign_container_stops_before_provider_config(operator):
    ns, rows, events, _ = operator
    rows["api"]["id"] = "foreign-container"
    stopped(ns, events, "R1_CONTAINER_CHANGED")


def test_old_revision_is_not_migrated_by_this_operator(operator):
    ns, _, events, _ = operator
    ns["query_json"] = lambda *args: {"revision": "d0f2a4b6c878"}
    stopped(ns, events, "M2_R1_SCHEMA_REQUIRED_NO_MIGRATION")


def test_existing_release_directory_never_overwritten(operator):
    ns, _, events, _ = operator
    ns["NEW_RELEASE"] = SimpleNamespace(exists=lambda: True)
    stopped(ns, events, "NEW_RELEASE_CONFLICT")


def test_missing_edge_owner_never_relaxed(operator):
    ns, _, events, calls = operator
    original = ns["docker"]

    def docker(args, **kwargs):
        if args[:2] == ["network", "inspect"]:
            return json.dumps([{"Driver": "bridge", "Internal": False, "Labels": {}}]).encode()
        return original(args, **kwargs)

    ns["docker"] = docker
    stopped(ns, events, "EXISTING_PROJECT_EDGE_NOT_VERIFIED")
    assert not any(args[0] in {"load", "run", "compose", "stop"} for args in calls)


def test_truncated_private_input_rejected_without_interpreting_it(operator):
    ns, _, _, _ = operator
    ns["sys"] = SimpleNamespace(stdin=SimpleNamespace(buffer=io.BytesIO(b"{}")))
    with pytest.raises(RuntimeError, match="PRIVATE_INPUT_TRUNCATED"):
        ns["receive"](10)
