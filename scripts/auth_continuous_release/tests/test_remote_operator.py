"""Pure/fake-driver safety rehearsal; never connects or invokes Docker."""

import copy
import importlib.util
import json
import sys
import tarfile
import types
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


remote = load("continuous_remote_test", ROOT / "deploy/auth-continuous/remote_operator.py")
projection = load("continuous_switch_test", ROOT / "deploy/cloud-release/api_switch.py")
guard_module = load("continuous_guard_test", ROOT / "deploy/cloud-release/remote_build.py")
NOW = datetime(2026, 11, 13, 10, tzinfo=UTC)
NEW_IMAGE = "sha256:" + "a" * 64


@pytest.fixture
def plan():
    value = {key: "1" * 64 for key in ("sourceSHA256", "operatorSHA256", "dockerfileSHA256", "releaseSHA256",
        "contextSHA256", "inputsSHA256", "siteConfigSHA256")}
    value.update(issuedAt=NOW.isoformat(), expiresAt=(NOW + timedelta(hours=4)).isoformat(),
        operationStartedAt=NOW.isoformat(), nonce="d" * 16, releaseDirectory="cloud-continuous-" + "1" * 12 + "-" + "d" * 8,
        currentAPI=remote.CURRENT_API, baseImageID=remote.BASE_IMAGE, priorSourceSHA256=remote.PRIOR_SOURCE,
        owner=remote.OWNER, priorWindow=dict(remote.PRIOR_WINDOW), contextBytes=10240, inputsBytes=1024,
        hostGuard={"containerIDs": {"api": remote.CURRENT_API, "db": "b" * 64, "proxy": "c" * 64},
                   "imageIDs": {"api": remote.BASE_IMAGE, "db": "sha256:" + "b" * 64, "proxy": "sha256:" + "c" * 64}},
        composeLayers=[{"path": p, "sha256": "2" * 64} for p in projection.LAYERS]
            + [{"path": remote.SEVENTH, "sha256": remote.SEVENTH_SHA},
               {"path": remote.EIGHTH, "sha256": remote.expected_eighth_sha(remote.PRIOR_WINDOW)}])
    return value


def test_exact_current_lineage_and_runtime_has_no_expiry(plan):
    assert remote.validate_plan(plan, projection, now=NOW) == NOW + timedelta(seconds=1140)
    delta = remote.environment_delta(plan["sourceSHA256"])
    assert set(delta) == remote.ENVIRONMENT_KEYS
    assert len(delta) == 8 and delta["AUTH_CONTINUOUS_DAILY_BUDGET"] == "unlimited"
    assert not any("EXPIRES" in key or "LIMIT" in key for key in delta)
    expected = {"services": {"api": {"environment": {
        "STAGING_AUTH_PILOT_STARTED_AT": "2026-11-13T03:29:39+00:00",
        "STAGING_AUTH_PILOT_EXPIRES_AT": "2026-11-13T07:29:39+00:00",
        "STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT": "1", "STAGING_AUTH_PILOT_SMS_LIMIT": "3"}}}}
    assert remote.prior_delta(plan["priorWindow"]) == expected


@pytest.mark.parametrize("field,value", [
    ("currentAPI", "f" * 64), ("baseImageID", "sha256:" + "f" * 64),
    ("priorSourceSHA256", "f" * 64), ("owner", "unknown"),
    ("contextBytes", 21 * 1024**2), ("inputsBytes", 3 * 1024**2),
    ("releaseDirectory", "../../escape"), ("nonce", "unknown"), ("sourceSHA256", remote.PRIOR_SOURCE),
])
def test_other_release_identity_and_unbounded_payload_are_refused(plan, field, value):
    plan[field] = value
    with pytest.raises(RuntimeError):
        remote.validate_plan(plan, projection, now=NOW)


@pytest.mark.parametrize("seconds", [1140, 1200, 14400])
def test_total_timeout_reserves_stoploss_even_with_valid_grant(plan, seconds):
    with pytest.raises(RuntimeError, match="WINDOW_OR_TOTAL_TIMEOUT"):
        remote.validate_plan(plan, projection, now=NOW + timedelta(seconds=seconds))


def test_operation_deadline_always_reserves_time_inside_grant(plan):
    plan["expiresAt"] = (NOW + timedelta(seconds=600)).isoformat()
    assert remote.validate_plan(plan, projection, now=NOW) == NOW + timedelta(seconds=540)
    with pytest.raises(RuntimeError, match="WINDOW_OR_TOTAL_TIMEOUT"):
        remote.validate_plan(plan, projection, now=NOW + timedelta(seconds=540))


def test_previous_grant_is_only_prior_config_evidence(plan):
    plan["issuedAt"] = remote.PRIOR_WINDOW["issuedAt"]
    plan["expiresAt"] = remote.PRIOR_WINDOW["expiresAt"]
    with pytest.raises(RuntimeError, match="WINDOW_OR_TOTAL_TIMEOUT"):
        remote.validate_plan(plan, projection, now=NOW)


@pytest.mark.parametrize("change", ["ninth", "last_sha", "last_path", "old_sms", "old_deadline"])
def test_eight_layer_exact_hash_and_historical_receipt_required(plan, change):
    if change == "ninth":
        plan["composeLayers"].append({"path": "/other", "sha256": "3" * 64})
    elif change == "last_sha":
        plan["composeLayers"][-1]["sha256"] = "3" * 64
    elif change == "last_path":
        plan["composeLayers"][-1]["path"] = "/other"
    elif change == "old_sms":
        plan["priorWindow"]["smsUsed"] = 0
    else:
        plan["priorWindow"]["expiresAt"] = NOW.isoformat()
    with pytest.raises(RuntimeError):
        remote.validate_plan(plan, projection, now=NOW)


@pytest.fixture
def old_config():
    return {"name": remote.PROJECT, "services": {"api": {"image": remote.BASE_IMAGE,
        "environment": {"JWT_SECRET_KEY": "fixture-secret", "SMS_CODE_PEPPER": "fixture-pepper",
            "AUTH_DUAL_CUSTOMER_USER_IDS": "5", "STAGING_AUTH_PILOT_SMS_LIMIT": "3", "SMS_REAL_SEND_ALLOWLIST": "fixture"},
        "depends_on": {"db": {"condition": "service_healthy"}}, "ports": ["47115:8000"]},
        "db": {"image": "db-pinned", "environment": {"POSTGRES_PASSWORD": "fixture"}},
        "proxy": {"image": "proxy-pinned", "ports": ["47115:80"]}}, "volumes": {"preserved": {}}}


def new_config(old, changes):
    new = copy.deepcopy(old)
    new["services"]["api"]["image"] = NEW_IMAGE
    new["services"]["api"]["environment"].update(changes)
    return new


def test_only_image_and_eight_keys_change_with_all_secrets_and_pilot_preserved(plan, old_config):
    changes = remote.environment_delta(plan["sourceSHA256"])
    new = new_config(old_config, changes)
    remote.compare_config(old_config, new, NEW_IMAGE, changes)
    assert new["services"]["api"]["environment"]["JWT_SECRET_KEY"] == "fixture-secret"
    assert new["services"]["api"]["environment"]["STAGING_AUTH_PILOT_SMS_LIMIT"] == "3"


@pytest.mark.parametrize("change", ["jwt", "pepper", "dual_uid", "pilot_limit", "allowlist", "port", "db", "proxy", "volume"])
def test_any_secret_pilot_dependency_resource_delta_fails(plan, old_config, change):
    changes = remote.environment_delta(plan["sourceSHA256"])
    new = new_config(old_config, changes)
    keys = {"jwt": "JWT_SECRET_KEY", "pepper": "SMS_CODE_PEPPER", "dual_uid": "AUTH_DUAL_CUSTOMER_USER_IDS",
            "pilot_limit": "STAGING_AUTH_PILOT_SMS_LIMIT", "allowlist": "SMS_REAL_SEND_ALLOWLIST"}
    if change in keys:
        new["services"]["api"]["environment"][keys[change]] = "changed"
    elif change == "port":
        new["services"]["api"]["ports"] = ["80:8000"]
    elif change == "volume":
        new["volumes"] = {}
    else:
        new["services"][change]["image"] = "changed"
    with pytest.raises(RuntimeError, match="ONLY_API_IMAGE_AND_EIGHT"):
        remote.compare_config(old_config, new, NEW_IMAGE, changes)


def test_static_helper_rebinds_only_copy_of_historical_globals(plan, monkeypatch):
    seen = {}
    namespace = {"SOURCE": "old-source", "IMAGE": "old-image", "seen": seen}
    exec(  # noqa: S102 - fixed synthetic helper verifies isolated globals rebinding.
        "def helper(plan,guard,environment): seen.update(source=SOURCE,image=IMAGE,delta=plan['deltaPath'])",
        namespace,
    )
    fake = types.SimpleNamespace(_static_validation=namespace["helper"])
    remote.static_validation(plan, None, fake, NEW_IMAGE, {}, Path("/private/delta.json"))
    assert seen == {"source": plan["sourceSHA256"], "image": NEW_IMAGE, "delta": str(Path("/private/delta.json"))}
    assert namespace["SOURCE"] == "old-source" and namespace["IMAGE"] == "old-image"


@pytest.mark.parametrize("kind", ["../escape", "/absolute", "path\\escape", "private.env", "symlink", "hardlink"])
def test_mature_tar_member_gate_refuses_escape_and_links(kind):
    item = tarfile.TarInfo(kind)
    if kind in {"symlink", "hardlink"}:
        item.type = tarfile.SYMTYPE if kind == "symlink" else tarfile.LNKTYPE
        item.linkname = "/etc/shadow"
    if kind == "private.env":
        item.name = ".env.private"
    with pytest.raises(RuntimeError, match="UNSAFE_MEMBER"):
        guard_module.validate_member(item, {"bytes": 0})


def test_owned_stoploss_never_stops_old_or_unknown_api(plan):
    calls = []
    delta = Path("/private/new-delta.json")
    ids = [remote.CURRENT_API, "a" * 64]

    def run(args, timeout=15):
        calls.append(args)
        return "\n".join(ids) if "ps" in args else ""

    good = {"imageID": NEW_IMAGE, "project": remote.PROJECT, "service": "api", "owner": remote.OWNER,
            "composeFiles": ",".join([r["path"] for r in plan["composeLayers"]] + [str(delta)])}
    fake = types.SimpleNamespace(_selected=lambda guard, cid: good)
    guard = types.SimpleNamespace(run=run, DOCKER=["docker"])
    assert remote.stop_owned_new(plan, guard, fake, NEW_IMAGE, delta) == [ids[1]]
    assert [args[-1] for args in calls if "stop" in args] == [ids[1]]


@pytest.mark.parametrize("case", ["none", "multiple", "unknown_owner", "wrong_image", "wrong_lineage"])
def test_stoploss_refuses_ambiguity_before_any_stop(plan, case):
    calls = []
    delta = Path("/private/new-delta.json")
    candidates = [remote.CURRENT_API] if case == "none" else [remote.CURRENT_API, "a" * 64]
    if case == "multiple":
        candidates.append("b" * 64)
    row = {"imageID": NEW_IMAGE, "project": remote.PROJECT, "service": "api", "owner": remote.OWNER,
        "composeFiles": ",".join([r["path"] for r in plan["composeLayers"]] + [str(delta)])}
    if case == "unknown_owner":
        row["owner"] = "unknown"
    elif case == "wrong_image":
        row["imageID"] = remote.BASE_IMAGE
    elif case == "wrong_lineage":
        row["composeFiles"] = "other"

    def run(args, timeout=15):
        calls.append((args, timeout))
        return "\n".join(candidates)

    fake = types.SimpleNamespace(_selected=lambda guard, cid: (calls.append(("inspect", 15)) or row))
    with pytest.raises(RuntimeError, match="STOPLOSS"):
        remote.stop_owned_new(plan, types.SimpleNamespace(run=run, DOCKER=["docker"]), fake, NEW_IMAGE, delta)
    assert not any("stop" in args for args, _ in calls)
    assert sum(seconds for _, seconds in calls) <= 30


def test_runtime_environment_transmits_only_aggregate_hash_and_keys():
    calls = []
    environment = {"JWT_SECRET_KEY": "fixture-high-entropy-secret", "SMS_CODE_PEPPER": "fixture-distinct-secret",
        "SMS_REAL_SEND_ALLOWLIST": "+8615800001234"}

    def run(args, timeout=15):
        calls.append((args, timeout))
        return "CONTINUOUS_ENVIRONMENT_MATCHED"

    remote.runtime_matches(types.SimpleNamespace(run=run, DOCKER=["docker"]), remote.CURRENT_API, environment)
    assert calls[0][0][:5] == ["docker", "exec", remote.CURRENT_API, "python", "-c"]
    code = calls[0][0][-1]
    assert all(secret not in code for secret in environment.values())
    assert all(key in code for key in environment)
    assert calls[0][1] == 20


def test_runtime_environment_mismatch_is_a_hard_gate():
    guard = types.SimpleNamespace(DOCKER=["docker"], run=lambda *a, **k: "")
    with pytest.raises(RuntimeError, match="ENVIRONMENT_MISMATCH"):
        remote.runtime_matches(guard, remote.CURRENT_API, {"JWT_SECRET_KEY": "fixture-secret"})


def test_build_is_offline_resource_bounded_and_only_cleans_owned_intermediates(plan, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(remote, "verify_upload", lambda *a: tmp_path)
    monkeypatch.setattr(remote.os, "fchmod", lambda *a: None, raising=False)
    labels = {"org.lensflow.source.sha256": plan["sourceSHA256"],
        "org.lensflow.operator.sha256": plan["operatorSHA256"], "org.lensflow.release": "continuous-auth"}

    def run(args, timeout=15):
        calls.append((args, {"timeout": timeout}))
        if args[-1] == remote.BASE_IMAGE and "inspect" in args:
            return json.dumps(remote.BASE_IMAGE)
        if "inspect" in args:
            return "\n".join(json.dumps(v) for v in (NEW_IMAGE, "10001:10001", labels))
        return ""

    def process(args, **kwargs):
        calls.append((args, kwargs))
        return types.SimpleNamespace(returncode=0)

    monkeypatch.setattr(remote.subprocess, "run", process)
    monkeypatch.setattr(remote, "image_verifier", lambda plan, guard, image, suffix, code:
        "CONTINUOUS_RUNTIME_SOURCE_VERIFIED" if suffix == "source" else "[]")
    image, tag, dependencies = remote.build(plan, types.SimpleNamespace(run=run, DOCKER=["docker"]), projection, tmp_path)
    assert image == NEW_IMAGE and tag.startswith("lensflow-continuous-auth:") and len(dependencies) == 64
    builds = [(args, kwargs) for args, kwargs in calls if "build" in args]
    assert len(builds) == 1
    args, kwargs = builds[0]
    assert {"--pull=false", "--network=none", "--memory=1g", "--memory-swap=1g", "--rm=true", "--force-rm=true",
        "--cpu-period=100000", "--cpu-quota=100000"}.issubset(args)
    assert kwargs["stdin"] == remote.subprocess.DEVNULL and kwargs["timeout"] == 360
    assert kwargs["env"]["DOCKER_BUILDKIT"] == "0"
    assert not any("prune" in args or "pull" in args for args, _ in calls)


def test_initialize_host_rejection_creates_nothing(plan, tmp_path, monkeypatch):
    monkeypatch.setattr(remote, "validate_plan", lambda *a, **k: None)
    monkeypatch.setattr(remote, "ROOT", tmp_path)
    calls = []

    def rejected(value):
        calls.append("host_guard")
        raise RuntimeError("HOST_IDENTITY_CHANGED")

    with pytest.raises(RuntimeError, match="HOST_IDENTITY_CHANGED"):
        remote.initialize(plan, types.SimpleNamespace(host_guard=rejected), projection)
    assert calls == ["host_guard"] and not list(tmp_path.iterdir())


def test_apply_switch_failure_stops_only_owned_new_and_never_rolls_back(plan, old_config, tmp_path, monkeypatch):
    events = []
    target = tmp_path / "release"
    target.mkdir()
    rows = {name: {"id": plan["hostGuard"]["containerIDs"][name],
                  "composeFiles": ",".join(r["path"] for r in plan["composeLayers"])} for name in ("api", "db", "proxy")}
    monkeypatch.setattr(remote, "validate_plan", lambda *a, **k: None)
    monkeypatch.setattr(remote, "release_path", lambda *a: target)
    monkeypatch.setattr(remote, "containers", lambda *a, **k: copy.deepcopy(rows))
    monkeypatch.setattr(remote, "layers", lambda *a: {})
    monkeypatch.setattr(remote, "revision", lambda *a: events.append("read_only_revision"))
    monkeypatch.setattr(remote, "old_environment", lambda *a: None)
    monkeypatch.setattr(remote, "runtime_matches", lambda *a: events.append("runtime_matches"))
    monkeypatch.setattr(remote, "build", lambda *a: (events.append("build") or (NEW_IMAGE, "new-tag", "digest")))
    monkeypatch.setattr(remote, "static_validation", lambda *a: events.append("static_validate"))
    monkeypatch.setattr(remote.signal, "alarm", lambda *a: events.append("reserve_stoploss"), raising=False)
    monkeypatch.setattr(remote, "write_new", lambda path, value: path.write_text(json.dumps(value), encoding="utf-8"))
    monkeypatch.setattr(remote, "stop_owned_new", lambda *a: (events.append("owned_new_stop") or ["a" * 64]))
    changes = remote.environment_delta(plan["sourceSHA256"])

    def compose(guard, value, args, delta=None):
        if args[0] == "config":
            return json.dumps(old_config if delta is None else new_config(old_config, changes))
        events.append(tuple(args))
        raise RuntimeError("COMMAND_FAILED")

    monkeypatch.setattr(remote, "compose", compose)
    fake = types.SimpleNamespace(_health=lambda: events.append("read_only_health"))
    guard = types.SimpleNamespace(host_guard=lambda value: events.append("host_guard"))
    result = remote.apply(plan, guard, fake)
    assert result["status"] == "NOT_VERIFIED" and result["apiRecreateAttempted"] is True
    assert result["ownedNewApiStopped"] == ["a" * 64] and result["automaticRollback"] is False
    assert events.count("owned_new_stop") == 1
    assert events.count("runtime_matches") == 2
    assert events.index("static_validate") < events.index(("up", "-d", "--no-deps", "--pull", "never", "api"))
    assert events[-1] == "owned_new_stop"
    assert not (target / "result.json").exists()


def test_failure_before_switch_performs_no_service_stop(plan, tmp_path, monkeypatch):
    events = []
    monkeypatch.setattr(remote, "validate_plan", lambda *a, **k: None)
    monkeypatch.setattr(remote, "release_path", lambda *a: tmp_path)
    monkeypatch.setattr(remote, "stop_owned_new", lambda *a: events.append("unexpected_stop"))

    def rejected(value):
        raise RuntimeError("HOST_IDENTITY_CHANGED")

    result = remote.apply(plan, types.SimpleNamespace(host_guard=rejected), projection)
    assert result["status"] == "NOT_VERIFIED" and result["apiRecreateAttempted"] is False
    assert not events
    assert not list(tmp_path.iterdir())


def test_no_undeclared_environment_path_is_read(plan, tmp_path, monkeypatch):
    one = tmp_path / "compose.json"
    one.write_text('{"services":{"api":{"environment":{"SAFE":"value"}}}}', encoding="utf-8")
    plan["composeLayers"] = [{"path": str(one), "sha256": "1" * 64}]
    monkeypatch.setattr(remote, "compose", lambda *a, **k: pytest.fail("No env_file lookup is needed"))
    assert remote.environment_files(plan, None, projection) == {}
