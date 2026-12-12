"""Pure/fake-host switch contracts. No Docker, SSH, providers or live data."""

import copy
import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("api_switch_tests", ROOT / "deploy/cloud-release/api_switch.py")
switch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(switch)


def environment():
    now = datetime.now(UTC)
    phones = "+8613800001001,+8613800001002,+8613800001003"
    return {
        "LENSFLOW_SOURCE_SHA256": switch.SOURCE, "STAGING_AUTH_SOURCE_SHA256": switch.SOURCE,
        "AUTH_DUAL_CUSTOMER_SOURCE_SHA256": switch.SOURCE, "AUTH_DUAL_CUSTOMER_USER_IDS": "5",
        "STAGING_AUTH_CLOUD_RELEASE_ADMIN_USER_IDS": "5", "STAGING_AUTH_CLOUD_RELEASE_ENABLED": "true",
        "STAGING_AUTH_CLOUD_RELEASE_BUSINESS_PHONES": phones, "SMS_REAL_SEND_ALLOWLIST": phones,
        "STAGING_AUTH_PILOT_PHONES": phones, "STAGING_AUTH_ROADSHOW_BUSINESS_PHONES": "",
        "STAGING_AUTH_PILOT_ID": "cloudrelease-" + "a" * 16,
        "STAGING_AUTH_PILOT_STARTED_AT": (now-timedelta(minutes=1)).isoformat(),
        "STAGING_AUTH_PILOT_EXPIRES_AT": (now+timedelta(hours=1)).isoformat(),
        "STAGING_AUTH_PILOT_SMS_LIMIT": "5", "STAGING_AUTH_PILOT_WECHAT_REQUEST_LIMIT": "20",
        "STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT": "0",
    }


def configurations():
    old = {"name": switch.PROJECT, "services": {
        "api": {"image": switch.OLD_IMAGE, "environment": {"JWT_SECRET_KEY": "synthetic-private-only",
                 "DB_PG_NAME": switch.PROJECT + "_app", "LENSFLOW_SOURCE_SHA256": "old"},
                "mem_limit": "768m", "ports": []},
        "db": {"image": "retained-pg", "volumes": ["own-pg:/data"]},
        "proxy": {"image": "retained-proxy", "ports": ["127.0.0.1:47115:80"]}},
        "networks": {"private": {"internal": True}}}
    new = copy.deepcopy(old)
    new["services"]["api"]["image"] = switch.IMAGE
    new["services"]["api"]["environment"].update(environment())
    return old, new


def metadata():
    rows = copy.deepcopy(json.loads((ROOT / "docs/handoff/cloud-release-evidence/preflight-01/result.json").read_text())["sections"]["containers"]["project"])
    for row in rows.values():
        row["running"] = True
        row["security"] = {"privileged": False, "readonlyRootfs": True, "capAdd": None,
                           "capDrop": ["ALL"], "securityOpt": ["no-new-privileges:true"]}
        row["networks"] = {name: {"NetworkID": item["NetworkID"]} for name, item in row["networks"].items()}
    return rows


def plan(tmp_path):
    rows = metadata()
    host = {"containerIDs": {service: row["id"] for service, row in rows.items()},
            "imageIDs": {service: row["imageID"] for service, row in rows.items()}}
    return {"releaseDirectory": "cloud-0727129dfe1b-1234abcd", "nonce": "c" * 16, "administratorID": 5,
            "environment": environment(), "composeLayers": [], "baseline": rows, "hostGuard": host,
            "adminAccessGate": {"status": "OWNED_COPY_ADMIN_REQUEST_LAYER_VERIFIED", "sourceSHA256": switch.SOURCE,
                                "receiptSHA256": "f" * 64, "database": "lf_cr_restore_" + "b"*16,
                                "comment": "lensflow-cloud-release:" + "b"*32},
            "liveReady": {"sourceF3": True, "administratorPrepared": True, "oldAPIQuiesced": True},
            "deltaPath": str(tmp_path / "compose.cloud-auth.json")}


def after(before, target):
    rows = copy.deepcopy(before)
    rows["api"].update(id="f" * 64, imageID=switch.IMAGE, state="running", running=True)
    rows["api"]["composeFiles"] = ",".join([*switch.LAYERS, target["deltaPath"]])
    return rows


def test_exact_delta_preserves_private_values_without_output():
    old, new = configurations()
    env = {key: new["services"]["api"]["environment"][key] for key in switch.ENVIRONMENT_KEYS}
    switch.compare_config(old, new, switch.IMAGE, env)
    assert old["services"]["api"]["environment"]["JWT_SECRET_KEY"] == "synthetic-private-only"


@pytest.mark.parametrize("change", ["jwt", "db", "volume", "port", "memory", "network", "extra-service"])
def test_compose_changes_outside_exact_delta_fail_closed(change):
    old, new = configurations()
    env = {key: new["services"]["api"]["environment"][key] for key in switch.ENVIRONMENT_KEYS}
    if change == "jwt":
        new["services"]["api"]["environment"]["JWT_SECRET_KEY"] = "changed-private-value"
    elif change == "db":
        new["services"]["db"]["image"] = "new-pg-not-authorized"
    elif change == "volume":
        new["services"]["db"]["volumes"] = []
    elif change == "port":
        new["services"]["proxy"]["ports"] = ["0.0.0.0:47115:80"]
    elif change == "memory":
        new["services"]["api"]["mem_limit"] = "4g"
    elif change == "network":
        new["networks"]["private"]["internal"] = False
    else:
        new["services"]["other-project"] = {}
    with pytest.raises(RuntimeError, match="ONLY_REVIEWED") as error:
        switch.compare_config(old, new, switch.IMAGE, env)
    assert "private" not in str(error.value)


@pytest.mark.parametrize("key,value", [("JWT_SECRET_KEY", "bad"), ("APP_ENV", "test"),
    ("STAGING_AUTH_PILOT_SMS_LIMIT", "6"), ("STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT", "1"),
    ("STAGING_AUTH_CLOUD_RELEASE_ENABLED", "false"), ("AUTH_DUAL_CUSTOMER_USER_IDS", "4"),
    ("STAGING_AUTH_ROADSHOW_BUSINESS_PHONES", "+8613800001002"),
    ("SMS_REAL_SEND_ALLOWLIST", "+8613800009999"), ("STAGING_AUTH_PILOT_ID", "roadshow-" + "a"*16),
    ("LENSFLOW_SOURCE_SHA256", "b"*64)])
def test_expanded_or_unbound_environment_rejected(key, value):
    env = environment()
    env[key] = value
    with pytest.raises(RuntimeError):
        switch.validate_environment(env, 5)


def test_authorized_environment_passes_and_expired_window_fails():
    env = environment()
    switch.validate_environment(env, 5)
    env["STAGING_AUTH_PILOT_EXPIRES_AT"] = (datetime.now(UTC)-timedelta(seconds=1)).isoformat()
    with pytest.raises(RuntimeError, match="WINDOW"):
        switch.validate_environment(env, 5)


@pytest.mark.parametrize("field,value", [("memory", 2**32), ("swap", -1), ("cpu", 1), ("pids", 4096),
    ("user", "0"), ("owner", "unknown-owner"), ("ports", {"8000/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8000"}]})])
def test_api_boundary_changes_rejected(tmp_path, field, value):
    p = plan(tmp_path)
    before = metadata()
    before["api"]["running"] = False
    current = after(before, p)
    current["api"][field] = value
    with pytest.raises(RuntimeError, match="BOUNDARY"):
        switch.compare_boundaries(before, current, p)


def test_db_proxy_network_and_unknown_container_changes_rejected(tmp_path):
    p = plan(tmp_path)
    before = metadata()
    current = after(before, p)
    current["db"]["restarts"] = 1
    with pytest.raises(RuntimeError, match="DB_OR_PROXY"):
        switch.compare_boundaries(before, current, p)
    current = after(before, p)
    next(iter(current["api"]["networks"].values()))["NetworkID"] = "other-id"
    with pytest.raises(RuntimeError, match="NETWORK"):
        switch.compare_boundaries(before, current, p)
    current = after(before, p)
    current["other-project"] = {}
    with pytest.raises(RuntimeError, match="CONTAINER_SET"):
        switch.compare_boundaries(before, current, p)


def test_only_runtime_api_state_changes_allowed_and_stopped_baseline_passes(tmp_path):
    p = plan(tmp_path)
    before = metadata()
    baseline = copy.deepcopy(before)
    before["api"].update(running=False, state="exited")
    switch.compare_baseline(before, baseline, before["api"]["id"])
    switch.compare_boundaries(before, after(before, p), p)
    with pytest.raises(RuntimeError, match="RUNNING_STATE"):
        switch.compare_baseline(baseline, baseline, baseline["api"]["id"])


def test_quiesced_proxy_dependency_unhealthy_is_allowed_only_while_api_stopped():
    baseline = metadata()
    actual = copy.deepcopy(baseline)
    actual["api"].update(running=False, state="exited")
    actual["proxy"]["health"] = "unhealthy"
    switch.compare_baseline(actual, baseline, actual["api"]["id"])
    actual["api"].update(running=True, state="running")
    with pytest.raises(RuntimeError, match="SWITCH_PRESERVED_PROXY_UNHEALTHY"):
        switch.compare_baseline(actual, baseline, actual["api"]["id"], quiesced=False)


@pytest.mark.parametrize("service,field,value", [
    ("db", "health", "unhealthy"), ("db", "oom", True), ("db", "restarts", 1),
    ("proxy", "running", False), ("proxy", "state", "exited"), ("proxy", "oom", True),
    ("proxy", "restarts", 1), ("proxy", "health", "starting"), ("proxy", "health", None),
])
def test_quiescence_never_hides_db_or_proxy_runtime_failures(service, field, value):
    baseline = metadata()
    actual = copy.deepcopy(baseline)
    actual["api"].update(running=False, state="exited")
    actual[service][field] = value
    with pytest.raises(RuntimeError, match="SWITCH_PRESERVED_" + service.upper() + "_UNHEALTHY"):
        switch.compare_baseline(actual, baseline, actual["api"]["id"])


@pytest.mark.parametrize("health", ["healthy", "unhealthy"])
def test_proxy_health_transition_only_and_final_gate_requires_actual_healthy(tmp_path, health):
    p = plan(tmp_path)
    before = metadata()
    before["api"].update(running=False, state="exited")
    before["proxy"]["health"] = "unhealthy"
    current = after(before, p)
    current["proxy"]["health"] = health
    switch.compare_boundaries(before, current, p)
    if health == "healthy":
        switch.compare_boundaries(before, current, p, require_proxy_healthy=True)
    else:
        with pytest.raises(RuntimeError, match="SWITCH_PRESERVED_PROXY_UNHEALTHY"):
            switch.compare_boundaries(before, current, p, require_proxy_healthy=True)


@pytest.mark.parametrize("field,value", [("id", "d"*64), ("owner", "other-owner"),
    ("memory", 2**32), ("restarts", 1), ("ports", {"80/tcp": [{"HostIp": "0.0.0.0", "HostPort": "47115"}]}),
    ("networks", {"foreign": {"NetworkID": "unowned-network"}})])
def test_proxy_dependency_exception_never_ignores_other_boundaries(tmp_path, field, value):
    p = plan(tmp_path)
    before = metadata()
    before["proxy"]["health"] = "unhealthy"
    current = after(before, p)
    current["proxy"]["health"] = "healthy"
    current["proxy"][field] = value
    with pytest.raises(RuntimeError, match="SWITCH_PROXY_BOUNDARY_CHANGED"):
        switch.compare_boundaries(before, current, p)


def test_proxy_wait_observes_existing_container_recover_without_restart(monkeypatch):
    before = metadata()["proxy"]
    before["health"] = "unhealthy"
    healthy = copy.deepcopy(before)
    healthy["health"] = "healthy"
    states = iter([before, healthy])
    selected = []
    monkeypatch.setattr(switch, "_selected", lambda guard, cid: selected.append(cid) or next(states))
    clock = iter([0, 0, 1])
    monkeypatch.setattr(switch, "time", SimpleNamespace(monotonic=lambda: next(clock), sleep=lambda *_: None))
    switch._wait_proxy_healthy(None, before["id"], before)
    assert selected == [before["id"], before["id"]]


def test_proxy_wait_times_out_at_45_seconds_instead_of_accepting_http_alone(monkeypatch):
    before = metadata()["proxy"]
    before["health"] = "unhealthy"
    selected = []
    monkeypatch.setattr(switch, "_selected", lambda guard, cid: selected.append(cid) or before)
    clock = iter([0, 0, 44, 45])
    monkeypatch.setattr(switch, "time", SimpleNamespace(monotonic=lambda: next(clock), sleep=lambda *_: None))
    with pytest.raises(RuntimeError, match="SWITCH_PROXY_HEALTH_TIMEOUT"):
        switch._wait_proxy_healthy(None, before["id"], before)
    assert selected == [before["id"], before["id"]]


def test_proxy_wait_stops_immediately_on_owner_change(monkeypatch):
    before = metadata()["proxy"]
    before["health"] = "unhealthy"
    changed = copy.deepcopy(before)
    changed["owner"] = "unknown-owner"
    monkeypatch.setattr(switch, "_selected", lambda *_: changed)
    with pytest.raises(RuntimeError, match="SWITCH_PROXY_BOUNDARY_CHANGED"):
        switch._wait_proxy_healthy(None, before["id"], before)


def test_baseline_runtime_omitted_unbound_port_matches_persistent_exposure():
    baseline = metadata()
    actual = copy.deepcopy(baseline)
    assert baseline["db"]["ports"] == {}
    actual["db"]["ports"] = {"5432/tcp": None}
    switch.compare_baseline(actual, baseline, baseline["api"]["id"], quiesced=False)


@pytest.mark.parametrize("binding", [[], [{"HostIp": "127.0.0.1", "HostPort": "5432"}],
                                    [{"HostIp": "0.0.0.0", "HostPort": "5432"}]])
def test_baseline_port_normalization_never_hides_a_new_binding(binding):
    baseline = metadata()
    actual = copy.deepcopy(baseline)
    actual["db"]["ports"] = {"5432/tcp": binding}
    with pytest.raises(RuntimeError, match="SWITCH_EXISTING_BOUNDARY_CHANGED_DB_PORTS"):
        switch.compare_baseline(actual, baseline, baseline["api"]["id"], quiesced=False)


def test_unknown_new_api_is_never_stopped(tmp_path, monkeypatch):
    p = plan(tmp_path)
    candidate = "e" * 64
    commands = []

    def run(args, **_):
        commands.append(args)
        return candidate

    row = after(metadata(), p)["api"]
    row["owner"] = "other-owner"
    monkeypatch.setattr(switch, "_selected", lambda *_: row)
    guard = SimpleNamespace(DOCKER=["docker"], run=run)
    assert switch.stop_owned_new_api(p, guard) == []
    assert not any("stop" in command for command in commands)


def test_stoploss_only_exact_new_owned_api_not_old_or_unknown(tmp_path, monkeypatch):
    p = plan(tmp_path)
    old = p["hostGuard"]["containerIDs"]["api"]
    owned, unknown = "e" * 64, "d" * 64
    rows = {owned: after(metadata(), p)["api"], unknown: after(metadata(), p)["api"]}
    rows[unknown] = copy.deepcopy(rows[unknown])
    rows[unknown]["composeFiles"] = ",".join(switch.LAYERS)
    commands = []

    def run(args, **_):
        commands.append(args)
        return f"{old}\n{owned}\n{unknown}" if "ps" in args else ""

    monkeypatch.setattr(switch, "_selected", lambda guard, cid: rows[cid])
    assert switch.stop_owned_new_api(p, SimpleNamespace(DOCKER=["docker"], run=run)) == [owned]
    stops = [command[-1] for command in commands if "stop" in command]
    assert stops == [owned]


def test_preexisting_validator_env_is_not_deleted_on_exclusive_create_conflict(tmp_path):
    p = plan(tmp_path)
    path = tmp_path / ("validator-" + p["nonce"] + ".env")
    path.write_text("existing private content")
    guard = SimpleNamespace(DOCKER=["docker"], run=lambda *_args, **_kwargs: "")
    with pytest.raises(FileExistsError):
        switch._static_validation(p, guard, {})
    assert path.read_text() == "existing private content"


@pytest.mark.parametrize("paths", [list(switch.LAYERS) + ["/other-project/compose.yml"],
                                  ["/other-project/compose.yml", *switch.LAYERS[1:]],
                                  list(switch.LAYERS[:-1])])
def test_unknown_missing_or_extra_compose_paths_refused_before_read(paths, monkeypatch):
    reads = []
    monkeypatch.setattr(switch, "_private_file", lambda path: reads.append(path))
    target = {"composeLayers": [{"path": path, "sha256": "a"*64} for path in paths]}
    with pytest.raises(RuntimeError, match="SIX_COMPOSE_LAYERS"):
        switch._layers(target)
    assert reads == []


def test_changed_existing_compose_sha_is_not_rewritten_or_ignored(monkeypatch):
    reads = []
    monkeypatch.setattr(switch, "_private_file", lambda path: reads.append(path))
    monkeypatch.setattr(switch, "_sha", lambda path: "b"*64)
    target = {"composeLayers": [{"path": path, "sha256": "a"*64} for path in switch.LAYERS]}
    with pytest.raises(RuntimeError, match="OLD_COMPOSE_CHANGED"):
        switch._layers(target)
    assert reads == [switch.LAYERS[0]]


def test_failed_new_api_health_stops_exact_owned_api_and_never_rolls_back(tmp_path, monkeypatch):
    p = plan(tmp_path)
    before = metadata()
    before["api"].update(running=False, state="exited")
    current = after(before, p)
    monkeypatch.setattr(switch, "_plan", lambda value: value)
    monkeypatch.setattr(switch, "_host_services", lambda *_: None)
    monkeypatch.setattr(switch, "_layers", lambda *_: {"old.env": "a"*64})
    monkeypatch.setattr(switch, "_sha", lambda path: "b"*64 if str(path) == p["deltaPath"] else "a"*64)
    monkeypatch.setattr(switch, "_source_ready", lambda *_: None)
    monkeypatch.setattr(switch, "_image", lambda *_: None)
    monkeypatch.setattr(switch, "_containers", lambda _g, _p, api_id=None: current if api_id else before)
    monkeypatch.setattr(switch, "_compose", lambda _g, _d, args: "f"*64 if args[:2] == ["ps", "-q"] else "")
    monkeypatch.setattr(switch, "_selected", lambda *_: current["api"])
    monkeypatch.setattr(switch, "_health", lambda: (_ for _ in ()).throw(RuntimeError("SWITCH_HTTP_HEALTH_FAILED")))
    commands = []
    guard = SimpleNamespace(DOCKER=["docker"], run=lambda args, **kwargs: commands.append(args) or ("f"*64 if "ps" in args else ""))
    prepared = {"prepared": True, "staticConfigVerified": True, "copyReadinessSQLVerified": True, "bindingSHA256": switch._binding(p),
                "deltaPath": p["deltaPath"], "deltaSHA256": "b"*64, "hashes": {"old.env": "a"*64}}
    result = switch.apply(p, guard, prepared)
    assert result["status"] == "API_SWITCH_NOT_VERIFIED" and result["reason"] == "SWITCH_HTTP_HEALTH_FAILED"
    assert result["ownedNewAPIStopped"] == ["f"*64]
    assert result["automaticRollback"] is False and result["oldAPIResumed"] is False
    assert not any("start" in command or "down" in command or "rm" in command for command in commands)


def test_apply_allows_quiesced_proxy_then_waits_after_reload_and_http_before_acceptance(tmp_path, monkeypatch):
    p = plan(tmp_path)
    before = metadata()
    before["api"].update(running=False, state="exited")
    before["proxy"]["health"] = "unhealthy"
    current = after(before, p)
    events = []
    monkeypatch.setattr(switch, "_plan", lambda value: value)
    monkeypatch.setattr(switch, "_host_services", lambda *_: None)
    monkeypatch.setattr(switch, "_layers", lambda *_: {"old.env": "a"*64})
    monkeypatch.setattr(switch, "_sha", lambda path: "b"*64 if str(path) == p["deltaPath"] else "a"*64)
    monkeypatch.setattr(switch, "_source_ready", lambda *_: None)
    monkeypatch.setattr(switch, "_image", lambda *_: None)
    monkeypatch.setattr(switch, "_containers", lambda _g, _p, api_id=None: current if api_id else before)
    monkeypatch.setattr(switch, "_compose", lambda _g, _d, args: "f"*64 if args[:2] == ["ps", "-q"] else "")
    monkeypatch.setattr(switch, "_selected", lambda *_: current["api"])
    monkeypatch.setattr(switch, "_health", lambda: events.append("http200") or [])

    def wait(_guard, proxy_id, original):
        assert proxy_id == before["proxy"]["id"] and original["health"] == "unhealthy"
        events.append("proxy-healthy")
        current["proxy"]["health"] = "healthy"

    monkeypatch.setattr(switch, "_wait_proxy_healthy", wait)

    def run(args, **_kwargs):
        if args[-2:] == ["nginx", "-t"]:
            events.append("nginx-check")
        elif args[-3:] == ["nginx", "-s", "reload"]:
            events.append("nginx-reload")
        return ""

    def final_guard(_plan):
        assert current["proxy"]["health"] == "healthy"
        events.append("final-host")

    guard = SimpleNamespace(DOCKER=["docker"], run=run, host_guard=final_guard)
    prepared = {"prepared": True, "staticConfigVerified": True, "copyReadinessSQLVerified": True,
                "bindingSHA256": switch._binding(p), "deltaPath": p["deltaPath"],
                "deltaSHA256": "b"*64, "hashes": {"old.env": "a"*64}}
    result = switch.apply(p, guard, prepared)
    assert result["status"] == "CLOUD_API_SWITCH_VERIFIED"
    assert events == ["nginx-check", "nginx-reload", "http200", "proxy-healthy", "final-host"]


def test_live_flags_and_context_are_required_before_any_switch(tmp_path, monkeypatch):
    p = plan(tmp_path)
    monkeypatch.setattr(switch, "_plan", lambda value: value)
    p["liveReady"]["sourceF3"] = False
    with pytest.raises(RuntimeError, match="LIVE_GATES"):
        switch.apply(p, None, {})
    p["liveReady"]["sourceF3"] = True
    with pytest.raises(RuntimeError, match="PREPARED_CONFIG"):
        switch.apply(p, None, {})


def test_prepared_binding_allows_only_live_gate_transition(tmp_path):
    p = plan(tmp_path)
    saved = switch._binding(p)
    p["liveReady"] = {"sourceF3": False, "administratorPrepared": False, "oldAPIQuiesced": False}
    assert switch._binding(p) == saved
    p["environment"]["SMS_REAL_SEND_ALLOWLIST"] += ",+8613800009999"
    assert switch._binding(p) != saved


@pytest.mark.parametrize("uid", [True, 0, -1, "5", 5.0, None, 2**31])
def test_readiness_sql_identifier_cannot_be_injected_or_boolean(uid):
    with pytest.raises(RuntimeError, match="ADMINISTRATOR_ID"):
        switch.admin_ready_sql(uid)


def test_same_readiness_sql_builder_used_for_verified_copy_and_source(tmp_path):
    p = plan(tmp_path)
    commands = []

    def run(args):
        commands.append(args)
        database = args[args.index("-d") + 1]
        return json.dumps({"database": database, "role": switch.PROJECT + "_app",
                           "comment": p["adminAccessGate"]["comment"], "revision": "f3c4a7b9d10e",
                           "administratorReady": True})

    guard = SimpleNamespace(DOCKER=["docker"], run=run)
    switch._copy_ready(p, guard)
    switch._source_ready(p, guard)
    assert [args[args.index("-d")+1] for args in commands] == [p["adminAccessGate"]["database"], switch.PROJECT + "_app"]
    assert commands[0][-1] == commands[1][-1] == switch.admin_ready_sql(5)
    sql = commands[0][-1]
    assert "SELECT1" not in sql and sql.count("SELECT 1") == 2
    assert sql.startswith("BEGIN READ ONLY;") and sql.endswith(";COMMIT;")
    assert "u.id=5 AND u.role='admin'" in sql and "NOT EXISTS(SELECT 1 FROM company_memberships" in sql


@pytest.mark.parametrize("field,value", [("database", "other-project"), ("role", "postgres"),
                                         ("revision", "f2b4c6d8e090"), ("administratorReady", False),
                                         ("comment", "unowned-copy")])
def test_copy_readiness_refuses_wrong_identity_schema_owner_or_admin(tmp_path, field, value):
    p = plan(tmp_path)
    result = {"database": p["adminAccessGate"]["database"], "role": switch.PROJECT + "_app",
              "comment": p["adminAccessGate"]["comment"], "revision": "f3c4a7b9d10e", "administratorReady": True}
    result[field] = value
    guard = SimpleNamespace(DOCKER=["docker"], run=lambda args: json.dumps(result))
    with pytest.raises(RuntimeError):
        switch._copy_ready(p, guard)


def test_prepare_executes_copy_readiness_before_returning_permission_to_quiesce(tmp_path, monkeypatch):
    p = plan(tmp_path)
    old, updated = configurations()
    old["services"]["api"]["environment"]["LENSFLOW_SOURCE_SHA256"] = "32e5191f538f06bff24a249acaaee7eea4675db9a0383962665c77898c4b5781"
    updated = copy.deepcopy(old)
    updated["services"]["api"]["image"] = switch.IMAGE
    updated["services"]["api"]["environment"].update(p["environment"])
    events = []
    monkeypatch.setattr(switch, "_plan", lambda value: value)
    monkeypatch.setattr(switch, "_containers", lambda *_: metadata())
    monkeypatch.setattr(switch, "_layers", lambda *_: {"old.env": "a"*64})
    monkeypatch.setattr(switch, "_sha", lambda path: "a"*64)
    monkeypatch.setattr(switch, "_image", lambda *_: events.append("image"))
    monkeypatch.setattr(switch, "_compose", lambda _g, delta, _args: json.dumps(old if delta is None else updated))
    monkeypatch.setattr(switch, "_write_private", lambda *_: events.append("override"))
    monkeypatch.setattr(switch, "_static_validation", lambda *_: events.append("static"))
    monkeypatch.setattr(switch, "_copy_ready", lambda *_: events.append("copy-query"))
    guard = SimpleNamespace(host_guard=lambda *_: events.append("host"))
    prepared = switch.prepare_override(p, guard)
    assert events == ["host", "image", "override", "static", "copy-query", "host"]
    assert prepared["copyReadinessSQLVerified"] is True


def test_no_global_cleanup_provider_calls_or_old_api_resume_implemented():
    source = (ROOT / "deploy/cloud-release/api_switch.py").read_text(encoding="utf-8")
    assert "command.upgrade" not in source and "send_code(" not in source
    assert '"down"' not in source and '"prune"' not in source and '"start"' not in source
    assert '"--no-deps"' in source and '"--pull", "never"' in source
