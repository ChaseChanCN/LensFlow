"""Image-local V2 verification, single-worker entrypoint and new-empty-DB migration."""

import argparse
import os
import sys

from .build_manifest import manifest, verify
from .common import ROOT, SHA, Refused, canonical, load


def verify_source(expected):
    if not isinstance(expected, str) or not SHA.fullmatch(expected):
        raise Refused("EXPECTED_SOURCE_REQUIRED")
    embedded = load(ROOT / "lensflow-source-manifest-v2.json")
    verify(embedded)
    if embedded["sourceSHA256"] != expected or manifest(ROOT) != embedded:
        raise Refused("IMAGE_SOURCE_MISMATCH")


def new_database(identity, objects, expected_name, marker):
    # OID is recorded from the current database; never reuse the historical 16385.
    if (
        len(identity) != 6
        or type(identity[0]) is not int
        or identity[0] <= 0
        or identity[1:4] != (expected_name, expected_name, expected_name)
        or identity[4] != marker
        or identity[5] is not False
        or objects
    ):
        raise Refused("NEW_DATABASE_IDENTITY_OR_EMPTY_CHECK_FAILED")


def migrate(settings):
    from alembic import command
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from sqlalchemy import create_engine, text
    from sqlalchemy.pool import NullPool

    engine = create_engine(
        settings.sync_database_url,
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )
    with engine.connect() as db:
        # Keep this session lock until Alembic finishes using a separate connection.
        if db.scalar(text("SELECT pg_try_advisory_lock(1179866950, 2)")) is not True:
            raise Refused("MIGRATION_LOCK_BUSY")
        db.execute(text("SET statement_timeout = '5s'"))
        identity = tuple(
            db.execute(
                text(
                    "SELECT d.oid,d.datname,pg_get_userbyid(d.datdba),current_user,"
                    "shobj_description(d.oid,'pg_database'),r.rolsuper FROM pg_database d "
                    "JOIN pg_roles r ON r.rolname=current_user WHERE d.datname=current_database()"
                )
            ).one()
        )
        objects = db.scalar(
            text(
                "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname NOT IN ('pg_catalog','information_schema') "
                "AND n.nspname NOT LIKE 'pg_toast%'"
            )
        )
        new_database(
            identity, objects, settings.db_pg_name, os.environ["S1_OWNER_MARKER"]
        )
        config = Config("/app/backend/alembic.ini")
        config.set_main_option("script_location", "/app/backend/alembic")
        scripts = ScriptDirectory.from_config(config)
        command.upgrade(config, "head")
        actual = db.scalar(text("SELECT version_num FROM alembic_version"))
        if actual != scripts.get_current_head():
            raise Refused("MIGRATION_HEAD_MISMATCH")
        print(
            canonical(
                {"status": "VERIFIED_MIGRATION", "currentDatabaseOID": identity[0]}
            ).decode()
        )
    engine.dispose()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("operation", choices=["verify", "serve", "migrate"])
    p.add_argument("--expected-source")
    args = p.parse_args()
    try:
        verify_source(args.expected_source or os.environ.get("LENSFLOW_SOURCE_SHA256"))
        if args.operation == "verify":
            print("VERIFIED_IMAGE_SOURCE_V2")
            return 0
        from app.core.config import settings
        from app.core.staging import validate_staging

        validate_staging(settings)
        if os.environ.get("S1_WORKERS") != "1":
            raise Refused("SINGLE_WORKER_REQUIRED")
        if args.operation == "migrate":
            migrate(settings)
        else:
            os.execv(
                sys.executable,
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "app.main:app",
                    "--host",
                    "0.0.0.0",
                    "--port",
                    "8000",
                    "--workers",
                    "1",
                    "--no-access-log",
                    "--no-proxy-headers",
                    "--timeout-graceful-shutdown",
                    "20",
                ],
            )
        return 0
    except Exception as exc:  # noqa: BLE001 -- redact all unexpected DB/config exceptions
        print(str(exc) if isinstance(exc, Refused) else "RUNTIME_OPERATION_FAILED")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
