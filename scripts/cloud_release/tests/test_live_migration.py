"""Local contracts/failure paths only; never real PG, Docker, SMS or SSH."""

import hashlib
import importlib.util
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


live = load("live_migration_contracts", "deploy/cloud-release/live_migration.py")
real_pg = load("live_migration_pg_plan", "deploy/cloud-release/pg_rehearsal.py")


@pytest.fixture
def plan():
    nonce = "a" * 16
    release = "/opt/lensflow-staging-v3/releases/cloud-" + "b" * 12 + "-" + "c" * 8
    gate_data = {"database": "lf_cr_restore_" + "d" * 16, "source": live.SOURCE_SHA, "user_id": 5,
        "me_user_id": 5, "role": "admin", "phone_trusted": True, "originalServicesVerified": True,
        "temporaryEnvRemoved": True, "password_login_status": 200, "me_status": 200,
        "platform_companies_status": 200, "company_members_status": 403, "orders_list_status": 200,
        "order_detail_status": 403, "logout_status": 200, "old_token_status": 401, "relogin_status": 200,
        "relogin_logout_status": 200}
    result = json.dumps({"status": "OWNED_COPY_ADMIN_REQUEST_LAYER_VERIFIED", "connectionClosed": True,
                         "sourcePromoted": False, "sourceMigrated": False, "servicesReplaced": False})
    event = json.dumps({"operation": "authenticate", "result": {"ok": True, "data": gate_data}})
    proof_source = "# synthetic source only\n"
    return {"pg": {"imageID": live.IMAGE, "sourceSHA256": live.SOURCE_SHA, "nonce": nonce,
        "directory": "cloud-" + "b" * 12 + "-" + "c" * 8,
        "adminRole": "lensflow_s1_de6826c95049bd23_admin", "hostGuard": {},
        "isolatedNetwork": "lensflow_s1_de6826c95049bd23_isolated", "isolatedNetworkID": "e" * 64,
        "resourceOwner": "s1-owned:" + "f" * 64,
        "pgPlan": {"source_database": live.SOURCE_DB, "restore_database": "lf_cr_restore_" + nonce,
            "app_role": live.SOURCE_DB, "owner_marker": "1" * 32, "image_id": live.IMAGE,
            "source_sha256": live.SOURCE_SHA, "private_release_root": release,
            "backup_path": release + "/private-backup/pg-" + nonce + "/source.dump"}},
        "proof": {"userID": 5, "phoneSHA256": "2" * 64, "proofSHA256": "3" * 64},
        "operatorSHA256": "4" * 64, "expiresAt": (datetime.now(UTC) + timedelta(minutes=30)).isoformat(),
        "phoneProofSource": proof_source, "phoneProofSourceSHA256": hashlib.sha256(proof_source.encode()).hexdigest(),
        "cloneGate": {"resultRaw": result, "eventRaw": event, "resultSHA256": hashlib.sha256(result.encode()).hexdigest(),
            "eventSHA256": hashlib.sha256(event.encode()).hexdigest(), "database": gate_data["database"],
            "comment": "lensflow-cloud-release:" + "5" * 32, "userID": 5, "phoneSHA256": "2" * 64,
            "sourceSHA256": live.SOURCE_SHA}}


PROOF = SimpleNamespace(validate_proof=lambda _: None)


def test_valid_bound_gate_and_all_generated_child_programs_compile(plan):
    target = live.validate_plan(plan, real_pg, PROOF)
    for code in (live._migration_code(target), live._migration_code(target, source=True),
                 live._password_compare_code(plan), live._grant_code(plan, plan["phoneProofSource"])):
        compile(code, "synthetic-oneoff-code", "exec")
    assert "command.upgrade" in live._migration_code(target, source=True)
    assert ".verification_method =" not in live._grant_code(plan, plan["phoneProofSource"])


@pytest.mark.parametrize("change", ["source_image", "source_db", "copy_equals_old", "gate_hash", "gate_failed",
                                   "gate_not_closed", "token_accepted", "no_host_check", "no_env_cleanup", "expired",
                                   "proof_source_hash", "proof_source_syntax"])
def test_invalid_or_incomplete_administrative_gate_refused(plan, change):
    if change == "source_image":
        plan["pg"]["imageID"] = "sha256:" + "a" * 64
    elif change == "source_db":
        plan["pg"]["pgPlan"]["source_database"] = "another_project"
    elif change == "copy_equals_old":
        plan["cloneGate"]["database"] = plan["pg"]["pgPlan"]["restore_database"]
    elif change == "gate_hash":
        plan["cloneGate"]["resultSHA256"] = "0" * 64
    elif change in {"gate_failed", "gate_not_closed"}:
        value = json.loads(plan["cloneGate"]["resultRaw"])
        value["status" if change == "gate_failed" else "connectionClosed"] = "NOT_VERIFIED" if change == "gate_failed" else False
        plan["cloneGate"]["resultRaw"] = json.dumps(value)
        plan["cloneGate"]["resultSHA256"] = hashlib.sha256(plan["cloneGate"]["resultRaw"].encode()).hexdigest()
    elif change in {"token_accepted", "no_host_check", "no_env_cleanup"}:
        value = json.loads(plan["cloneGate"]["eventRaw"])
        key = {"token_accepted": "old_token_status", "no_host_check": "originalServicesVerified", "no_env_cleanup": "temporaryEnvRemoved"}[change]
        value["result"]["data"][key] = 200 if change == "token_accepted" else False
        plan["cloneGate"]["eventRaw"] = json.dumps(value)
        plan["cloneGate"]["eventSHA256"] = hashlib.sha256(plan["cloneGate"]["eventRaw"].encode()).hexdigest()
    elif change == "expired":
        plan["expiresAt"] = datetime.now(UTC).isoformat()
    elif change == "proof_source_hash":
        plan["phoneProofSourceSHA256"] = "0" * 64
    elif change == "proof_source_syntax":
        plan["phoneProofSource"] = "not-valid-python(\n"
        plan["phoneProofSourceSHA256"] = hashlib.sha256(plan["phoneProofSource"].encode()).hexdigest()
    with pytest.raises(RuntimeError):
        live.validate_plan(plan, real_pg, PROOF)


def fake_runtime(monkeypatch, plan, fail=None):
    events = []
    snapshots = SimpleNamespace(catalog={"columns": [{"table_name": "users", "column_name": "id"}]})

    class IO:
        instance = None

        def __init__(self, _, target):
            IO.instance = self
            self.pg_plan, self.stopped, self.stages = target, False, {}
            self.db_environment = {"DB_PG_PASSWORD": "synthetic-only"}

        def query_json(self, _database, sql):
            if sql.startswith("/* lf:source-ddl-permissions */"):
                assert _database == live.SOURCE_DB and not self.stopped
                events.append("source-ddl-gate")
                value = {"database": live.SOURCE_DB, "role": live.SOURCE_DB, "canCreateInPublic": True,
                         "existingAlterTableCount": 3, "canAlterExistingTables": True, "canReferenceUsersID": True}
                if fail == "ddl-schema-create":
                    value["canCreateInPublic"] = False
                elif fail == "ddl-owner":
                    value["canAlterExistingTables"] = False
                elif fail == "ddl-missing-table":
                    value["existingAlterTableCount"] = 2
                elif fail == "ddl-reference":
                    value["canReferenceUsersID"] = False
                return value
            return {"catalog": True} if sql == "catalog" else {}

        def capture_private_connection(self):
            events.append("capture-private")

        def stop_api(self):
            self.stopped = True
            events.append("stop-old")

        def source_writes_quiesced(self):
            return self.stopped

        def resume_api(self):
            self.stopped = False
            events.append("resume-old")

    def rehearse(target, io, *, schema_only):
        assert schema_only and io.source_writes_quiesced()
        io.resume_api()  # Must resolve to the quiescence-preserving override.
        assert io.source_writes_quiesced()
        events.append("fresh-restore")
        if fail == "restore":
            raise RuntimeError("SYNTHETIC_RESTORE_FAILED")
        return {"status": "SCHEMA_RESTORE_VERIFIED_ADMIN_ACCESS_NOT_VERIFIED", "source_migrated": False,
                "backup": {"path": target.backup_path, "sha256": "6" * 64, "bytes": 100}}

    pg = SimpleNamespace(Plan=real_pg.Plan, F2=real_pg.F2, F3=real_pg.F3, RehearsalError=real_pg.RehearsalError,
        catalog_sql=lambda: "catalog", validate_catalog=lambda *_: None, capture=lambda *_a, **_k: snapshots,
        compare_restored=lambda *_: events.append("compare-f2"), rehearse=rehearse,
        f3_features_sql=lambda: "features", compare_migrated=lambda *_a, **_k: events.append("compare-f3"))
    guard = SimpleNamespace(host_guard=lambda _: events.append("host-guard"))
    monkeypatch.setattr(live, "_admit_remote", lambda *_: events.append("remote-admission"))
    monkeypatch.setattr(live, "_private_folder", lambda *_: events.append("private-directory"))

    def oneoff(_plan, io, _guard, action, _database, _code):
        assert io.source_writes_quiesced()
        events.append(action)
        if fail == action:
            raise RuntimeError("SYNTHETIC_STEP_FAILED")
        if action == "password-compare":
            return {"passwordMatchesVerifiedCopy": True, "userID": 5}
        if action == "source-migrate":
            return {"database": live.SOURCE_DB, "before_revision": real_pg.F2,
                    "after_revision": real_pg.F3, "schema_ready": True, "role": live.SOURCE_DB,
                    "source_sha256": live.SOURCE_SHA, "image_id": live.IMAGE}
        if action == "admin-grant":
            return {"administratorPrepared": True, "userID": 5, "proofSHA256": plan["proof"]["proofSHA256"],
                    "provenanceUnchanged": True, "passwordUnchanged": True}
        raise AssertionError("unexpected action")

    monkeypatch.setattr(live, "_oneoff", oneoff)
    return events, pg, guard, SimpleNamespace(RealIO=IO), IO


def test_fresh_restore_precedes_source_migration_and_api_stays_stopped(plan, monkeypatch):
    events, pg, guard, runner, io = fake_runtime(monkeypatch, plan)
    result = live.prepare_and_migrate(plan, guard, pg, runner, PROOF)
    assert result["status"] == "SOURCE_F3_ADMIN_PREPARED_OLD_API_QUIESCED"
    assert result["oldApiQuiesced"] and result["adminPrepared"] and result["sourceF3"]
    assert result["sourceDDLPrivilegesVerified"] is True
    assert events.index("source-ddl-gate") < events.index("capture-private") < events.index("stop-old")
    assert events.index("fresh-restore") < events.index("source-migrate") < events.index("admin-grant")
    assert "resume-old" not in events and io.instance.db_environment is None


@pytest.mark.parametrize("failure", ["ddl-schema-create", "ddl-owner", "ddl-missing-table", "ddl-reference"])
def test_source_ddl_gate_failure_leaves_old_api_running_before_any_stop(plan, monkeypatch, failure):
    events, pg, guard, runner, io = fake_runtime(monkeypatch, plan, failure)
    result = live.prepare_and_migrate(plan, guard, pg, runner, PROOF)
    assert result["status"] == "NOT_VERIFIED"
    assert result["reason"] == "LIVE_SOURCE_DDL_PRIVILEGES_NOT_VERIFIED"
    assert result["sourceMigrationAttempted"] is False and io.instance.stopped is False
    assert "stop-old" not in events and "resume-old" not in events and "capture-private" not in events
    assert "fresh-restore" not in events and "source-migrate" not in events and "admin-grant" not in events


def test_source_ddl_query_is_fixed_read_only_and_projects_no_owner_rows():
    sql = live.source_ddl_permissions_sql()
    assert sql.startswith("/* lf:source-ddl-permissions */ SELECT json_build_object(")
    assert "has_schema_privilege(current_user,'public','CREATE')" in sql
    assert "pg_has_role(current_user,c.relowner,'USAGE')" in sql
    assert "has_column_privilege(current_user,'public.users','id','REFERENCES')" in sql
    assert "company_memberships" in sql and "phone_identities" in sql and "sms_challenges" in sql
    assert "pg_get_userbyid" not in sql and "ALTER TABLE" not in sql and "GRANT " not in sql


@pytest.mark.parametrize("field,value", [("database", "postgres"), ("role", "postgres"),
                                        ("canCreateInPublic", "true"), ("existingAlterTableCount", True),
                                        ("existingAlterTableCount", 0), ("canAlterExistingTables", False),
                                        ("canReferenceUsersID", None)])
def test_source_ddl_projection_rejects_incomplete_or_untrusted_values(field, value):
    projection = {"database": live.SOURCE_DB, "role": live.SOURCE_DB, "canCreateInPublic": True,
                  "existingAlterTableCount": 3, "canAlterExistingTables": True, "canReferenceUsersID": True}
    projection[field] = value
    with pytest.raises(RuntimeError, match="LIVE_SOURCE_DDL_PRIVILEGES_NOT_VERIFIED"):
        live.require_source_ddl_permissions(projection)


@pytest.mark.parametrize("failure", ["password-compare", "restore"])
def test_pre_migration_failure_rechecks_f2_then_resumes_exact_old_api(plan, monkeypatch, failure):
    events, pg, guard, runner, io = fake_runtime(monkeypatch, plan, failure)
    result = live.prepare_and_migrate(plan, guard, pg, runner, PROOF)
    assert result["status"] == "NOT_VERIFIED" and not result["sourceMigrationAttempted"]
    assert result["originalApiResumed"] and "source-migrate" not in events and "admin-grant" not in events
    assert events.index("compare-f2") < events.index("resume-old") and not io.instance.stopped


@pytest.mark.parametrize("failure", ["source-migrate", "admin-grant"])
def test_after_source_attempt_never_auto_resumes_old_auth_or_rolls_back(plan, monkeypatch, failure):
    events, pg, guard, runner, io = fake_runtime(monkeypatch, plan, failure)
    result = live.prepare_and_migrate(plan, guard, pg, runner, PROOF)
    assert result["sourceMigrationAttempted"] and result["oldApiQuiesced"]
    assert result["recoveryRequired"] == "FORWARD_REPAIR_REQUIRED_NO_OLD_AUTH_RESTART"
    assert "resume-old" not in events and io.instance.stopped and io.instance.db_environment is None


def test_owned_env_conflict_does_not_delete_existing_file(tmp_path):
    path = tmp_path / "existing.env"
    path.write_text("synthetic-other-file")
    live._remove_owned(path, None)
    assert path.exists()
    with pytest.raises(RuntimeError, match="OWNERSHIP_CHANGED"):
        live._remove_owned(path, (-1, -1))
    assert path.read_text() == "synthetic-other-file"


def test_unknown_helper_is_not_stopped_or_removed(plan):
    calls = []

    def run(args, **_):
        calls.append(args)
        if "ps" in args:
            return "a" * 64
        return live.IMAGE + "\nforeign-owner"

    guard = SimpleNamespace(DOCKER=["docker"], run=run)
    with pytest.raises(RuntimeError, match="UNKNOWN_HELPER"):
        live._stop_owned_helper("synthetic-own-name", plan, guard)
    assert not any("stop" in call or "rm" in call for call in calls)


def test_module_has_no_downgrade_volume_or_global_cleanup_operations():
    source = (ROOT / "deploy/cloud-release/live_migration.py").read_text(encoding="utf-8")
    assert "command.downgrade" not in source and "DROP DATABASE" not in source and "compose down" not in source
    assert ".verification_method =" not in source and ".password_hash =" not in source
    assert "source_writes_quiesced=True" in source and "provision_admin" in source
