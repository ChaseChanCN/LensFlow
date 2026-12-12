"""No SSH, provider or Docker: fail-closed tests for the new approved operator."""

import copy
import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.roadshow.launch_approved import ROOT, remote_source


@pytest.fixture
def operator(tmp_path):
    context = {"__name__": "isolated_operator_test"}
    exec(compile(remote_source("execute"), "approved_operator_test", "exec"), context)
    context["NEW_RELEASE"] = tmp_path
    (tmp_path / "compose.template.json").write_bytes((ROOT / "deploy/roadshow/compose.override.template.json").read_bytes())
    return context


@pytest.fixture
def packet(operator):
    now = datetime.now(UTC)
    return {"issuedAt": (now - timedelta(minutes=1)).isoformat(),
            "expiresAt": (now + timedelta(hours=1)).isoformat(),
            "scopeSHA256": operator["SCOPE_SHA"], "pilotId": "roadshow-0123456789abcdef",
            "clientPhone": "+8613800138000", "businessPhone": "+8613900139000",
            "subjectDigest": "a" * 64}


def test_grant_accepts_only_current_exact_scope(operator, packet):
    assert operator["grant_window"](packet) > datetime.now(UTC)


@pytest.mark.parametrize("change", [
    {"scopeSHA256": "0" * 64}, {"pilotId": "m2r2-0123456789abcdef"},
    {"expiresAt": "2000-01-01T00:00:00+00:00"},
    {"issuedAt": "2000-01-01T00:00:00+00:00"},
    {"issuedAt": "2000-01-01T00:00:00"},
])
def test_bad_grants_fail_without_remote_action(operator, packet, change):
    with pytest.raises(RuntimeError):
        operator["grant_window"]({**packet, **change})


def test_insufficient_window_cannot_enter_execution(operator, packet):
    packet["expiresAt"] = (datetime.now(UTC) + timedelta(minutes=5)).isoformat()
    with pytest.raises(RuntimeError):
        operator["grant_window"](packet, remaining=1800)


def test_overlay_limits_are_exact_and_does_not_contain_credentials(operator, packet):
    delta = operator["render_overlay"](packet)
    assert set(delta) == {"services"} and set(delta["services"]) == {"api"}
    api = delta["services"]["api"]
    assert set(api) == {"image", "environment"}
    assert api["image"] == operator["TARGET_TAG"]
    env = api["environment"]
    assert env["STAGING_AUTH_PILOT_SMS_LIMIT"] == "2"
    assert env["STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT"] == "0"
    assert env["STAGING_AUTH_PILOT_WECHAT_REQUEST_LIMIT"] == "20"
    assert env["STAGING_AUTH_ROADSHOW_BUSINESS_PHONES"] == packet["businessPhone"]
    assert not any(key in env for key in ("JWT_SECRET_KEY", "SMS_CODE_PEPPER", "WECHAT_AUTH_PEPPER", "SMS_ACCESS_KEY_SECRET"))


@pytest.mark.parametrize("change", [{"businessPhone": "+8613800138000"},
                                    {"businessPhone": "+14155550000"},
                                    {"subjectDigest": "invalid"}])
def test_wrong_participants_do_not_render(operator, packet, change):
    with pytest.raises(RuntimeError):
        operator["render_overlay"]({**packet, **change})


def configs(operator, packet):
    delta = operator["render_overlay"](packet)
    old = {"services": {"api": {"image": operator["CURRENT_API"], "environment": {
        "JWT_SECRET_KEY": "synthetic-jwt", "SMS_CODE_PEPPER": "synthetic-sms",
        "WECHAT_AUTH_PEPPER": "synthetic-wechat", "DB_PG_PASSWORD": "synthetic-db"},
        "networks": {"isolated": {}, "edge": {}}, "mem_limit": 768 * 1024**2,
        "ports": [], "volumes": ["owned-media:/srv/lensflow/media"]},
        "db": {"image": "fixed-pg"}, "proxy": {"image": "fixed-proxy"}},
        "networks": {"isolated": {}, "edge": {}}, "volumes": {"owned-data": {}}}
    new = copy.deepcopy(old)
    new["services"]["api"]["image"] = delta["services"]["api"]["image"]
    new["services"]["api"]["environment"].update(delta["services"]["api"]["environment"])
    return old, new, delta


def test_minimal_api_delta_preserves_every_other_value(operator, packet):
    operator["compare_overlay"](*configs(operator, packet))


@pytest.mark.parametrize("where,key,value", [
    ("api", "ports", ["8080:8080"]), ("api", "mem_limit", 0),
    ("api", "networks", {"foreign-network": {}}), ("db", "image", "foreign-pg"),
    ("proxy", "image", "foreign-proxy"),
])
def test_runtime_boundary_mutation_is_rejected(operator, packet, where, key, value):
    old, new, delta = configs(operator, packet)
    new["services"][where][key] = value
    with pytest.raises(RuntimeError):
        operator["compare_overlay"](old, new, delta)


@pytest.mark.parametrize("key", ["JWT_SECRET_KEY", "SMS_CODE_PEPPER", "WECHAT_AUTH_PEPPER", "DB_PG_PASSWORD"])
def test_secret_rotation_cannot_hide_in_new_override(operator, packet, key):
    old, new, delta = configs(operator, packet)
    new["services"]["api"]["environment"][key] = "different"
    with pytest.raises(RuntimeError):
        operator["compare_overlay"](old, new, delta)


def test_snapshot_includes_revocations_and_normalizes_only_new_tenant_column(operator):
    queries = []

    def query(dbid, database, sql):
        queries.append(sql)
        if "pg_tables" in sql:
            return {"tables": ["users", "bookings", "orders", "revoked_access_tokens", "alembic_version"],
                    "columns": [], "indexes": [], "constraints": []}
        return {"count": 1, "digest": "synthetic"}

    operator["query_json"] = query
    snapshot = operator["database_snapshot"]("synthetic", "synthetic")
    assert set(snapshot["tables"]) == {"users", "bookings", "orders", "revoked_access_tokens"}
    assert sum("to_jsonb(t)-'company_id'" in sql for sql in queries) == 2
    assert any('public."revoked_access_tokens"' in sql for sql in queries)


def test_packet_budget_refuses_oversized_header(operator):
    operator["sys"] = SimpleNamespace(stdin=SimpleNamespace(buffer=io.BytesIO(b"999999\n")))
    with pytest.raises(RuntimeError):
        operator["receive_packet"]()


def test_rollback_policy_has_no_automatic_database_restore_or_downgrade():
    source = (ROOT / "deploy/roadshow/remote_upgrade.py").read_text(encoding="utf-8")
    # The only restore target is the newly named recovery database; no DROP or
    # force-reset subprocess may appear in the deliberately fixed program.
    assert "command.downgrade" not in source
    assert '"dropdb"' not in source and '"prune"' not in source
    assert '"createdb"' in source and '"--single-transaction"' in source
