"""Operation 02 Linux-path regression plus the unchanged remote safety suite.

The real failed operation 01 plan remains read-only evidence. Every check here
is pure or uses the historical suite's fake drivers and temporary fixtures.
"""

import copy as _copy
import hashlib as _hashlib
import importlib.util as _importlib_util
import json as _json
import sys as _sys
import types as _types
from datetime import UTC as _UTC
from datetime import datetime as _datetime
from datetime import timedelta as _timedelta
from pathlib import Path as _Path
from pathlib import PurePosixPath as _PurePosixPath

import pytest

_ROOT = _Path(__file__).resolve().parents[3]
_FAILED_DIRECTORY = _ROOT / "docs/handoff/cloud-release-evidence/auth-continuous-01"
_SOURCE_01 = _ROOT / "deploy/auth-continuous/remote_operator.py"
_SOURCE_02 = _ROOT / "deploy/auth-continuous/remote_operator_02.py"


def _load_module(name, path):
    spec = _importlib_util.spec_from_file_location(name, path)
    value = _importlib_util.module_from_spec(spec)
    _sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


_remote_02 = _load_module("continuous_linux_operator_02_test", _SOURCE_02)
# Reuse each historical remote safety test and its pytest marks/fixtures with a
# separate module globals dictionary, so operation 01 tests remain untouched.
_historical = _load_module("continuous_safety_suite_for_02", _Path(__file__).with_name("test_remote_operator.py"))
_historical.remote = _remote_02
for _name, _value in tuple(vars(_historical).items()):
    if _name.startswith("test_") or _name in {"plan", "old_config"}:
        globals()[_name] = _value


def _failed_plan():
    return _json.loads((_FAILED_DIRECTORY / "plan.json").read_bytes())


def _runtime_plan(remote):
    value = _copy.deepcopy(remote)
    current = _datetime.now(_UTC)
    value.update(issuedAt=current.isoformat(), expiresAt=(current + _timedelta(hours=4)).isoformat(),
                 operationStartedAt=current.isoformat())
    return value, current


def _correct_plan():
    value = _copy.deepcopy(_failed_plan()["remote"])
    window = _json.loads((_ROOT / "docs/handoff/cloud-release-evidence/wechat-window-01/plan.json").read_bytes())
    # These seven exact POSIX paths and hashes were already accepted remotely.
    value["composeLayers"] = _copy.deepcopy(window["remote"]["composeLayers"])
    value["composeLayers"].append({
        "path": "/opt/lensflow-staging-v3/releases/cloud-wechat-window-01/compose.wechat-window.json",
        "sha256": _remote_02.expected_eighth_sha(value["priorWindow"]),
    })
    return value


def test_02_serialized_constants_are_linux_paths_on_windows_too():
    assert _remote_02.SEVENTH == "/opt/lensflow-staging-v3/releases/cloud-0727129dfe1b-5d741b05/compose.cloud-auth-5d741b0580506080.json"
    assert _remote_02.EIGHTH == "/opt/lensflow-staging-v3/releases/cloud-wechat-window-01/compose.wechat-window.json"
    for value in (_remote_02.SEVENTH, _remote_02.EIGHTH):
        assert value == _PurePosixPath(value).as_posix()
        assert "\\" not in value


@pytest.mark.parametrize("index", [6, 7])
def test_real_frozen_01_backslash_is_rejected_locally_before_admission(index):
    bad = _correct_plan()
    original = _failed_plan()["remote"]["composeLayers"][index]["path"]
    assert "\\" in original, "Regression must use the actual failed frozen producer value"
    bad["composeLayers"][index]["path"] = original
    bad, current = _runtime_plan(bad)
    with pytest.raises(RuntimeError, match="CONTINUOUS_LINUX_COMPOSE_PATH_REQUIRED"):
        _remote_02.validate_plan(bad, _historical.projection, now=current)

    def forbidden_admission(*args):
        pytest.fail("Bad Linux metadata must fail before host_guard")

    with pytest.raises(RuntimeError, match="CONTINUOUS_LINUX_COMPOSE_PATH_REQUIRED"):
        _remote_02.initialize(bad, _types.SimpleNamespace(host_guard=forbidden_admission), _historical.projection)


def test_full_frozen_01_plan_is_rejected_without_time_or_host_access():
    bad = _failed_plan()["remote"]  # Deliberately has no runtime/grant timestamps.
    with pytest.raises(RuntimeError, match="CONTINUOUS_LINUX_COMPOSE_PATH_REQUIRED"):
        _remote_02.validate_linux_paths(bad, _historical.projection)
    with pytest.raises(RuntimeError, match="CONTINUOUS_LINUX_COMPOSE_PATH_REQUIRED"):
        _remote_02.validate_plan(bad, _historical.projection)


def test_receipt_paths_validate_identically_with_native_and_posix_projection():
    good, current = _runtime_plan(_correct_plan())
    linux_projection = _types.SimpleNamespace(LAYERS=tuple(
        _PurePosixPath(path).as_posix() for path in _historical.projection.LAYERS))
    assert _remote_02.validate_linux_paths(good, _historical.projection) is True
    assert _remote_02.validate_linux_paths(good, linux_projection) is True
    assert _remote_02.validate_plan(good, _historical.projection, now=current) == \
        _remote_02.validate_plan(good, linux_projection, now=current)
    assert [row["path"] for row in good["composeLayers"]] == [
        *_historical.projection.LAYERS, _remote_02.SEVENTH, _remote_02.EIGHTH]


@pytest.mark.parametrize("bad_path", [
    "relative/compose.json", r"C:\releases\compose.json", r"\opt\compose.json",
    "/opt//compose.json", "/opt/./compose.json", "/opt/release/../compose.json",
    "//opt/compose.json", "/opt/compose.json/", "/opt/compose.json\n", "/opt/compose.json\x00", "",
])
def test_noncanonical_linux_paths_fail_the_first_pure_gate(bad_path):
    bad = _correct_plan()
    bad["composeLayers"][0]["path"] = bad_path
    with pytest.raises(RuntimeError, match="CONTINUOUS_LINUX_COMPOSE_PATH_REQUIRED"):
        _remote_02.validate_plan(bad, _historical.projection)


def test_path_contract_also_checks_projection_and_immutable_local_constants():
    bad_projection = _types.SimpleNamespace(LAYERS=(r"\opt\compose.json", *_historical.projection.LAYERS[1:]))
    with pytest.raises(RuntimeError, match="CONTINUOUS_LINUX_COMPOSE_PATH_REQUIRED"):
        _remote_02.validate_linux_paths(_correct_plan(), bad_projection)


def test_operation_01_operator_is_still_equal_to_its_frozen_binding():
    plan = _failed_plan()
    expected = plan["bindings"]["deploy/auth-continuous/remote_operator.py"]
    assert _hashlib.sha256(_SOURCE_01.read_bytes()).hexdigest() == expected
