"""Called only inside the freshly owned local S1 E2E database context."""

import hashlib
import os
import secrets
import subprocess


def verify_backup(admin, app_url, namespace, marker, output, pg_bin):
    from sqlalchemy import create_engine, text

    name = namespace + "_restore_" + secrets.token_hex(4)
    quote = admin.dialect.identifier_preparer.quote
    backup = output / "synthetic.dump"
    env = {**os.environ, "PGPASSWORD": app_url.password}
    cmd = [
        str(pg_bin / "pg_dump.exe"),
        "-h",
        app_url.host,
        "-p",
        str(app_url.port),
        "-U",
        app_url.username,
        "-d",
        app_url.database,
        "-Fc",
        "--no-owner",
        "--no-acl",
        "-f",
        str(backup),
    ]
    r = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert r.returncode == 0, "S1 backup failed"
    identity = None
    restored = None
    tables = [
        "users",
        "bookings",
        "orders",
        "photos",
        "selection_submissions",
        "retouch_tasks",
        "deliveries",
    ]
    try:
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as db:
            db.exec_driver_sql(
                "CREATE DATABASE "
                + quote(name)
                + " OWNER "
                + quote(app_url.username)
                + " TEMPLATE template0"
            )
            db.exec_driver_sql(
                "COMMENT ON DATABASE " + quote(name) + " IS %s", (marker,)
            )
            identity = db.execute(
                text(
                    "SELECT oid,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') FROM pg_database WHERE datname=:name"  # noqa: E501 -- keep SQL/protocol literal intact
                ),
                {"name": name},
            ).one()
            assert identity[1:] == (app_url.username, marker)
        restored = create_engine(app_url.set(database=name), hide_parameters=True)
        with restored.connect() as db:
            assert (
                db.scalar(
                    text("SELECT count(*) FROM pg_tables WHERE schemaname='public'")
                )
                == 0
            )
        restore = [
            str(pg_bin / "pg_restore.exe"),
            "-h",
            app_url.host,
            "-p",
            str(app_url.port),
            "-U",
            app_url.username,
            "-d",
            name,
            "--no-owner",
            "--no-acl",
            "--exit-on-error",
            str(backup),
        ]
        r = subprocess.run(
            restore, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        assert r.returncode == 0, "Scratch restore failed"
        source = create_engine(app_url, hide_parameters=True)
        with source.connect() as a, restored.connect() as b:
            counts = {t: a.scalar(text("SELECT count(*) FROM " + t)) for t in tables}
            assert {
                t: b.scalar(text("SELECT count(*) FROM " + t)) for t in tables
            } == counts
            assert (
                b.scalar(text("SELECT version_num FROM alembic_version"))
                == "c9d1e3f5a767"
            )
        source.dispose()
        result = {
            "status": "PASS",
            "bytes": backup.stat().st_size,
            "sha256": hashlib.sha256(backup.read_bytes()).hexdigest(),
            "counts": counts,
            "restoreToFreshDB": True,
            "sourceDatabaseUntouched": True,
            "scratchOID": identity[0],
        }
    finally:
        if restored is not None:
            restored.dispose()
        if identity is not None:
            with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as db:
                actual = db.execute(
                    text(
                        "SELECT oid,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') FROM pg_database WHERE datname=:name"  # noqa: E501 -- keep SQL/protocol literal intact
                    ),
                    {"name": name},
                ).one()
                assert actual == identity
                db.exec_driver_sql("DROP DATABASE " + quote(name))
    result["scratchCleaned"] = True
    return result
