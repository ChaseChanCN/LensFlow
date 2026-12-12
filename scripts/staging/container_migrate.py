"""Explicit S1 migration after exact database ownership verification."""

import json
import os
import sys

sys.path.insert(0, "/app")
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.core.config import settings
from app.core.staging import validate_staging
from sqlalchemy import create_engine, inspect, text

validate_staging(settings)
engine = create_engine(settings.sync_database_url, hide_parameters=True)
with engine.connect() as db:
    identity = db.execute(
        text(
            "SELECT d.oid,d.datname,pg_get_userbyid(d.datdba),current_user,shobj_description(d.oid,'pg_database') FROM pg_database d WHERE d.datname=current_database()"  # noqa: E501 -- keep SQL/protocol literal intact
        )
    ).one()
    if (
        identity[1] != settings.db_pg_name
        or identity[2] != settings.db_pg_user
        or identity[3] != settings.db_pg_user
        or identity[4] != os.environ["S1_OWNER_MARKER"]
    ):
        raise SystemExit("MIGRATION_BLOCKED: PostgreSQL ownership mismatch")
    tables = inspect(db).get_table_names()
    current = (
        db.scalar(text("SELECT version_num FROM alembic_version"))
        if "alembic_version" in tables
        else None
    )
    if tables and current is None:
        raise SystemExit("MIGRATION_BLOCKED: unknown nonempty database")
config = Config("/app/alembic.ini")
config.set_main_option("script_location", "/app/alembic")
scripts = ScriptDirectory.from_config(config)
if current and scripts.get_revision(current) is None:
    raise SystemExit("MIGRATION_BLOCKED: unknown revision")
command.upgrade(config, "head")
with engine.connect() as db:
    assert (
        db.scalar(text("SELECT version_num FROM alembic_version"))
        == scripts.get_current_head()
    )
print(
    json.dumps(
        {
            "status": "VERIFIED_MIGRATION",
            "from": current,
            "to": scripts.get_current_head(),
            "databaseOID": identity[0],
            "ownershipVerified": True,
            "tables": len(inspect(engine).get_table_names()),
            "sourceSHA": os.environ.get("S1_SOURCE_SHA", "recorded-by-controller"),
        }
    )
)
