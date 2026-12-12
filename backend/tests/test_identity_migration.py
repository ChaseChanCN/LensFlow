"""Identity migration data preservation and fail-closed rollback acceptance."""

import sqlite3
from contextlib import closing
from io import StringIO

import pytest
from alembic.config import Config
from sqlalchemy import create_engine

from alembic import command
from app.core.config import settings
from app.services.schema_readiness import schema_ready

OLD = "f2b4c6d8e090"
HEAD = "f3c4a7b9d10e"


def migration_database(tmp_path, monkeypatch):
    target = tmp_path / "identity-migration.sqlite"
    monkeypatch.setattr(settings, "db_type", "sqlite")
    monkeypatch.setattr(settings, "db_sqlite_path", target.as_posix())
    config = Config("alembic.ini")
    command.upgrade(config, OLD)
    with closing(sqlite3.connect(target)) as db, db:
        for user_id in range(1, 6):
            db.execute(
                "INSERT INTO users(id,name,role,is_active) VALUES(?,?,'photographer',1)",
                (user_id, "MIGRATION_FIXTURE"),
            )
        db.execute(
            "INSERT INTO companies(id,name,normalized_name,status,founder_user_id) "
            "VALUES(1,'migration','migration','approved',1)"
        )
        for user_id, role, bookable in (
            (1, "company_admin", 1),
            (2, "photographer", 1),
            (3, "photographer", 0),
            (4, "staff", 0),
        ):
            db.execute(
                "INSERT INTO company_memberships(company_id,user_id,role,status,is_bookable) "
                "VALUES(1,?,?,'active',?)",
                (user_id, role, bookable),
            )
        db.execute(
            "INSERT INTO phone_identities VALUES('+8613900000005',5,CURRENT_TIMESTAMP)"
        )
        db.execute(
            "INSERT INTO sms_challenges(id,phone,purpose,code_digest,state,attempts,"
            "created_at,expires_at) VALUES('challenge','+8613900000005','login',?,"
            "'sent',0,CURRENT_TIMESTAMP,datetime('now','+1 hour'))",
            ("d" * 64,),
        )
    return target, config


def test_identity_upgrade_backfills_independent_capability_and_preserves_users(
    tmp_path, monkeypatch
):
    target, config = migration_database(tmp_path, monkeypatch)
    with closing(sqlite3.connect(target)) as db:
        users = db.execute("SELECT * FROM users ORDER BY id").fetchall()
    command.upgrade(config, HEAD)
    verifier = create_engine("sqlite:///" + target.as_posix())
    try:
        assert schema_ready(verifier)
    finally:
        verifier.dispose()
    with closing(sqlite3.connect(target)) as db, db:
        assert db.execute("SELECT * FROM users ORDER BY id").fetchall() == users
        assert db.execute(
            "SELECT user_id,role,is_photographer,is_bookable "
            "FROM company_memberships ORDER BY user_id"
        ).fetchall() == [
            (1, "company_admin", 0, 0),
            (2, "photographer", 1, 1),
            (3, "photographer", 1, 0),
            (4, "staff", 0, 0),
        ]
        assert db.execute("SELECT verification_method FROM phone_identities").fetchone() == (
            "trusted_migration",
        )
        assert db.execute("SELECT verification_method FROM sms_challenges").fetchone() == (
            "sms",
        )
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE company_memberships SET is_bookable=1 WHERE user_id=1")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE company_memberships SET is_photographer=1 WHERE user_id=4")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE phone_identities SET verification_method='unknown'")
        db.execute(
            "UPDATE company_memberships SET is_photographer=1,is_bookable=1 WHERE user_id=1"
        )
        assert db.execute(
            "SELECT role,is_photographer,is_bookable FROM company_memberships WHERE user_id=1"
        ).fetchone() == ("company_admin", 1, 1)


@pytest.mark.parametrize("protected_data", ["email_identity", "fixture_phone", "fixture_sms"])
def test_identity_downgrade_preserves_login_identity_and_fixture_provenance(
    tmp_path, monkeypatch, protected_data
):
    target, config = migration_database(tmp_path, monkeypatch)
    command.upgrade(config, HEAD)
    with closing(sqlite3.connect(target)) as db, db:
        if protected_data == "email_identity":
            db.execute(
                "INSERT INTO email_identities VALUES('email','bound@example.invalid',"
                "5,CURRENT_TIMESTAMP)"
            )
        elif protected_data == "fixture_phone":
            db.execute(
                "UPDATE phone_identities SET verification_method='controlled_fixture'"
            )
        else:
            db.execute("UPDATE sms_challenges SET verification_method='controlled_fixture'")
        schema = db.execute(
            "SELECT name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    with pytest.raises(RuntimeError, match="operator-reviewed data restore"):
        command.downgrade(config, OLD)
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (HEAD,)
        assert db.execute(
            "SELECT name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall() == schema
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        if protected_data == "fixture_sms":
            assert db.execute(
                "SELECT verification_method,consumed_at FROM sms_challenges"
            ).fetchone() == ("controlled_fixture", None)


def test_empty_identity_downgrade_and_reupgrade_preserves_old_business(tmp_path, monkeypatch):
    target, config = migration_database(tmp_path, monkeypatch)
    with closing(sqlite3.connect(target)) as db:
        users = db.execute("SELECT * FROM users ORDER BY id").fetchall()
    command.upgrade(config, HEAD)
    command.downgrade(config, OLD)
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT * FROM users ORDER BY id").fetchall() == users
        assert "verification_method" not in {
            row[1] for row in db.execute("PRAGMA table_info(sms_challenges)")
        }
    command.upgrade(config, HEAD)
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT * FROM users ORDER BY id").fetchall() == users
        assert db.execute("SELECT verification_method FROM sms_challenges").fetchone() == (
            "sms",
        )
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_identity_postgresql_offline_upgrade_ddl(monkeypatch):
    monkeypatch.setattr(settings, "db_type", "postgresql")
    output = StringIO()
    config = Config("alembic.ini", output_buffer=output)
    command.upgrade(config, OLD + ":" + HEAD, sql=True)
    sql = output.getvalue()
    assert "ALTER TABLE sms_challenges ADD COLUMN verification_method" in sql
    assert "ALTER TABLE company_memberships ADD COLUMN is_photographer" in sql
    assert "ck_membership_bookable_photographer" in sql
    assert "ck_membership_photographer_role" in sql
    assert "ck_phone_verification_method" in sql
    for table in ("email_identities", "email_verification_challenges", "email_rate_buckets"):
        assert "CREATE TABLE " + table in sql
