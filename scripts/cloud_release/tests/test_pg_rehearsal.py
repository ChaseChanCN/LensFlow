"""Schema-only acceptance cannot authorize source migration or administrator access.

These are local contracts and simulated failures, not real PostgreSQL results.
"""

import importlib.util
import json
import subprocess
import sys
from copy import deepcopy
from types import SimpleNamespace

import pytest

from scripts.cloud_release import rehearse_pg as cli


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


pg = module("pg_rehearsal_test_library", cli.SOURCES["PG"])
runner = module("pg_rehearsal_test_runner", cli.SOURCES["RUNNER"])


@pytest.fixture
def plan():
    release = "/opt/lensflow-staging-v3/releases/cloud-" + "a" * 12 + "-" + "b" * 8
    return pg.Plan(
        source_database="source_app",
        restore_database="lf_cr_restore_" + "a" * 16,
        app_role="source_app",
        owner_marker="b" * 32,
        image_id="sha256:" + "c" * 64,
        source_sha256="d" * 64,
        private_release_root=release,
        backup_path=release + "/private-backup/pg-test/source.dump",
    )


def snapshots():
    rows = {"revoked_access_tokens": {"count": 8, "sha256": "a" * 64}}
    catalog = {
        "identity": {"encoding": "UTF8", "collation": "C", "ctype": "C"},
        "columns": [{"table_name": "users", "column_name": "id"}],
        "indexes": [],
        "constraints": [],
        "foreign_keys": [],
        "sequences": [],
    }
    before = pg.Snapshot(catalog, deepcopy(rows), deepcopy(rows))
    after = deepcopy(before)
    after.catalog["columns"] += [
        {"table_name": t, "column_name": c} for t, c in pg.NEW_COLUMNS
    ]
    after.catalog["columns"] += [
        {"table_name": t, "column_name": "id"} for t in pg.NEW_TABLES
    ]
    after.catalog["constraints"] += [
        {"table_name": t, "name": n, "definition": "CHECK (true)"}
        for t, n in pg.NEW_CONSTRAINTS
    ]
    after.catalog["indexes"] += [
        {
            "table_name": t,
            "name": n,
            "definition": "CREATE INDEX " + n + " ON " + t + " (id)",
        }
        for t, n in pg.NEW_INDEXES
    ]
    after.catalog["foreign_keys"] += [
        {
            "table_name": t,
            "columns": ["user_id"],
            "ref_table": "users",
            "ref_columns": ["id"],
        }
        for t in ("email_identities", "email_verification_challenges")
    ]
    features = {
        "membership_backfill_errors": 0,
        "phone_source_errors": 0,
        "sms_source_errors": 0,
        "new_email_rows": 0,
        "admin_password_phone_candidates": 0,
    }
    return before, after, features


def test_strict_default_still_rejects_missing_admin_and_changed_revocations():
    before, after, features = snapshots()
    with pytest.raises(pg.RehearsalError, match="NO_ADMIN_PASSWORD_PHONE_CANDIDATE"):
        pg.compare_migrated(before, after, features)
    pg.compare_migrated(before, after, features, require_admin=False)
    after.rows["revoked_access_tokens"]["count"] = 7
    with pytest.raises(pg.RehearsalError, match="LEGACY_ROWS"):
        pg.compare_migrated(before, after, features, require_admin=False)


def test_schema_only_receipt_is_explicitly_not_release_ready(plan, monkeypatch):
    before, after, features = snapshots()
    monkeypatch.setattr(
        pg,
        "capture",
        lambda _io, _plan, _db, rev, **_kw: before if rev == pg.F2 else after,
    )

    class IO:
        def source_writes_quiesced(self):
            return True

        def query_json(self, db, sql):
            if "restore-admission" in sql:
                return {"exists": False}
            if "restore-identity" in sql:
                return {
                    "database": plan.restore_database,
                    "owner": plan.app_role,
                    "comment": plan.database_comment,
                    **before.catalog["identity"],
                }
            if "f3-features" in sql:
                return features
            raise AssertionError("Unexpected query")

        def dump_custom(self, source, dest):
            return {
                "path": dest,
                "magic": "PGDMP",
                "bytes": 99,
                "sha256": "e" * 64,
                "mode": 0o600,
                "parent_mode": 0o700,
                "regular": True,
                "symlink": False,
            }

        def create_owned_restore(self, sql):
            assert all("DROP" not in s for s in sql)

        def restore_custom(self, db, path, flags):
            assert db == plan.restore_database and "--single-transaction" in flags

        def migrate_frozen_image(self, image, source, overrides):
            assert overrides["DB_PG_NAME"] == plan.restore_database
            return {
                "database": plan.restore_database,
                "role": plan.app_role,
                "image_id": image,
                "source_sha256": source,
                "before_revision": pg.F2,
                "after_revision": pg.F3,
                "schema_ready": True,
            }

        def constraint_probes_rolled_back(self, db):
            return {
                "database": db,
                "rolled_back": True,
                "sqlstates": pg.PROBE_SQLSTATES,
            }

        def verify_administrator_access(self, db):
            raise AssertionError("Schema-only must not claim admin access")

    receipt = pg.rehearse(plan, IO(), schema_only=True)
    assert receipt["status"] == "SCHEMA_RESTORE_VERIFIED_ADMIN_ACCESS_NOT_VERIFIED"
    assert (
        receipt["release_ready"] is False
        and receipt["administrator_access_verified"] is False
    )
    assert receipt["source_migrated"] is False and receipt["restore_retained"] is True
    with pytest.raises(pg.RehearsalError, match="NO_ADMIN"):
        pg.rehearse(plan, IO())


def test_source_target_and_unsafe_identifiers_are_rejected(plan):
    values = plan.__dict__
    with pytest.raises(pg.RehearsalError):
        pg.Plan(**{**values, "restore_database": plan.source_database}).validate()
    with pytest.raises(pg.RehearsalError):
        pg.Plan(**{**values, "app_role": "app;DROP DATABASE other"}).validate()
    with pytest.raises(pg.RehearsalError):
        pg.Plan(
            **{**values, "backup_path": "/www/wwwroot/lensflow.icu/public.dump"}
        ).validate()


def test_uncertain_api_stop_is_recovered_on_the_exact_original_container(monkeypatch):
    commands = []
    plan = {
        "hostGuard": {
            "containerIDs": {"api": "own-api", "db": "own-db"},
            "imageIDs": {"api": "sha256:original"},
        }
    }
    io = runner.RealIO(plan, SimpleNamespace())

    def command(args, **_kw):
        commands.append(args)
        if "stop" in args:
            raise subprocess.TimeoutExpired(args, 30)
        if "{{.Image}}" in args:
            return "sha256:original"
        if "{{.State.Health.Status}}" in args:
            return "healthy"
        return "own-api"

    monkeypatch.setattr(runner, "run", command)
    monkeypatch.setattr(runner, "http_health", lambda: None)
    with pytest.raises(subprocess.TimeoutExpired):
        io.stop_api()
    assert io.stopped
    io.resume_api()
    assert not io.stopped and io.stages["originalAPIResumed"] is True
    assert sum("start" in call for call in commands) == 1
    assert all(call[-1] == "own-api" for call in commands)


@pytest.mark.parametrize(
    "extra",
    [
        {"sourceMigrated": True},
        {"servicesReplaced": True},
        {"releaseReady": True},
        {"Env": ["secret"]},
        {"stages": {"DB_PG_PASSWORD": "secret"}},
    ],
)
def test_receipts_cannot_claim_live_migration_or_leak_env(extra):
    result = {
        "status": "NOT_VERIFIED",
        "sourceMigrated": False,
        "servicesReplaced": False,
        "releaseReady": False,
        **extra,
    }
    with pytest.raises(RuntimeError):
        cli.parse(cli.PREFIX + json.dumps(result).encode())


def test_remote_payload_compiles_without_evaluating_or_connecting():
    command = cli.remote_command({"remote": {"scope": "test-only"}})
    assert command.startswith("/usr/bin/python3 -c ") and len(command) <= 32700


def test_observed_index_literal_cast_rewrite_is_exact_and_does_not_hide_predicate_changes():
    prefix = "CREATE UNIQUE INDEX uq_membership_live_user ON public.company_memberships USING btree (user_id) WHERE ((status)::text = ANY "
    old = (
        prefix
        + "((ARRAY['pending'::character varying, 'active'::character varying])::text[]))"
    )
    restored = (
        prefix
        + "(ARRAY[('pending'::character varying)::text, ('active'::character varying)::text]))"
    )
    assert pg.canonical_constraint(old) == restored
    assert pg.canonical_constraint(old) != restored.replace("'active'", "'rejected'")
    row = {
        "table_name": "company_memberships",
        "name": "uq_membership_live_user",
        "definition": old,
        "is_unique": True,
        "valid": True,
        "ready": True,
    }
    normalized = {**row, "definition": restored}
    assert pg._signatures([row], constraint=True) == pg._signatures(
        [normalized], constraint=True
    )
    assert pg._signatures([row], constraint=True) != pg._signatures(
        [{**normalized, "is_unique": False}], constraint=True
    )


@pytest.mark.parametrize("copy_changed", [False, True])
def test_resume_reuses_only_equal_copy_without_new_dump_or_database(
    plan, monkeypatch, copy_changed
):
    before, _, _ = snapshots()
    copy = deepcopy(before)
    if copy_changed:
        copy.rows["revoked_access_tokens"]["count"] = 7
    monkeypatch.setattr(
        pg,
        "capture",
        lambda _io, _plan, db, rev, **kw: (
            copy if db == plan.restore_database else before
        ),
    )
    completed = []

    class IO:
        def source_writes_quiesced(self):
            return True

        def query_json(self, db, sql):
            return {
                "database": plan.restore_database,
                "owner": plan.app_role,
                "comment": plan.database_comment,
            }

        def resume_api(self):
            completed.append("original-api-resumed")

        def dump_custom(self, *args):
            raise AssertionError("Must not dump again")

        def create_owned_restore(self, *args):
            raise AssertionError("Must not create another DB")

        def restore_custom(self, *args):
            raise AssertionError("Must not overwrite restore")

    def finish(_plan, _io, _before, _backup, **options):
        assert options["schema_only"] is True and completed == ["original-api-resumed"]
        return {"release_ready": False, "source_migrated": False}

    monkeypatch.setattr(pg, "_finish_copy", finish)
    backup = {
        "path": plan.backup_path,
        "magic": "PGDMP",
        "bytes": 99,
        "sha256": "a" * 64,
        "mode": 0o600,
        "parent_mode": 0o700,
    }
    if copy_changed:
        with pytest.raises(pg.RehearsalError, match="RESTORED_ROWS_DIFFER"):
            pg.resume_schema(plan, IO(), backup)
        assert completed == []
    else:
        result = pg.resume_schema(plan, IO(), backup)
        assert (
            result["existing_restore_reused"]
            and not result["release_ready"]
            and not result["source_migrated"]
        )
