"""Backup or restore-test only a verified exclusive S1 Compose database."""

import argparse
import hashlib
import json
import re
import secrets
import subprocess
from pathlib import Path

from staging import CONFIG, Refused, preflight, resource_guard


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["backup", "restore-check"])
    p.add_argument("--namespace", required=True)
    p.add_argument("--confirm-owned-namespace", required=True)
    p.add_argument("--manifest")
    args = p.parse_args()
    if args.namespace != args.confirm_owned_namespace:
        raise Refused("Matching exclusive namespace confirmation required")
    folder, env = preflight(args.namespace)
    resource_guard(args.namespace, env)
    prefix = [
        "docker",
        "compose",
        "--project-name",
        args.namespace,
        "--env-file",
        str(folder / "env"),
        "-f",
        str(CONFIG),
        "exec",
        "-T",
        "db",
    ]

    def sql(statement, database="postgres", app=False):
        user = env["S1_DB_USER"] if app else env["S1_ADMIN_USER"]
        r = subprocess.run(
            [
                *prefix,
                "psql",
                "-X",
                "-v",
                "ON_ERROR_STOP=1",
                "-U",
                user,
                "-d",
                database,
                "-At",
                "-c",
                statement,
            ],
            capture_output=True,
            text=True,
        )
        if r.returncode:
            raise Refused(
                "Database maintenance failed; no raw driver detail is emitted"
            )
        return r.stdout.strip()

    def identity(name):
        assert re.fullmatch(r"[a-z0-9_]+", name)
        return json.loads(
            sql(
                "SELECT json_build_object('oid',oid,'owner',pg_get_userbyid(datdba),'marker',shobj_description(oid,'pg_database')) FROM pg_database WHERE datname='"  # noqa: E501 -- keep SQL/protocol literal intact
                + name
                + "'"
            )
        )

    current = identity(env["S1_DB_NAME"])
    if (
        current["owner"] != env["S1_DB_USER"]
        or current["marker"] != env["S1_OWNER_MARKER"]
    ):
        raise Refused("Database ownership mismatch")
    if args.action == "backup":
        backup_dir = folder / "backups"
        backup_dir.mkdir(exist_ok=True, mode=0o700)
        target = backup_dir / (secrets.token_hex(8) + ".dump")
        with target.open("xb") as output:
            r = subprocess.run(
                [
                    *prefix,
                    "pg_dump",
                    "-U",
                    env["S1_DB_USER"],
                    "-d",
                    env["S1_DB_NAME"],
                    "-Fc",
                    "--no-owner",
                    "--no-acl",
                ],
                stdout=output,
                stderr=subprocess.PIPE,
            )
        target.chmod(0o600)
        if r.returncode:
            raise Refused("Backup failed; incomplete file retained for audit")
        result = {
            "status": "PASS",
            "namespace": args.namespace,
            "sourceDatabaseOID": current["oid"],
            "file": target.name,
            "bytes": target.stat().st_size,
            "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "sourceSHA": env["S1_SOURCE_SHA"],
            "contains": "SYNTHETIC_STAGING_DATA_ONLY",
        }
        manifest = target.with_suffix(".json")
        manifest.write_text(json.dumps(result, indent=2))
        print(json.dumps({**result, "manifest": str(manifest)}))
        return 0
    manifest = Path(args.manifest).resolve()
    if (
        not manifest.is_relative_to((folder / "backups").resolve())
        or manifest.is_symlink()
    ):
        raise Refused("Restore manifest must belong to this runtime backup directory")
    backup = json.loads(manifest.read_text())
    source = manifest.parent / backup["file"]
    if (
        backup["namespace"] != args.namespace
        or source.is_symlink()
        or source.parent.resolve() != manifest.parent
        or hashlib.sha256(source.read_bytes()).hexdigest() != backup["sha256"]
    ):
        raise Refused("Backup provenance mismatch")
    name = args.namespace + "_restore_" + secrets.token_hex(4)
    created = None
    try:
        sql(f'CREATE DATABASE "{name}" OWNER "{env["S1_DB_USER"]}" TEMPLATE template0')
        sql(f"COMMENT ON DATABASE \"{name}\" IS '{env['S1_OWNER_MARKER']}'")
        created = identity(name)
        if (
            created["owner"] != env["S1_DB_USER"]
            or created["marker"] != env["S1_OWNER_MARKER"]
        ):
            raise Refused("Scratch database identity mismatch")
        assert (
            sql("SELECT count(*) FROM pg_tables WHERE schemaname='public'", name) == "0"
        )
        with source.open("rb") as input_file:
            r = subprocess.run(
                [
                    *prefix,
                    "pg_restore",
                    "--exit-on-error",
                    "--no-owner",
                    "--no-acl",
                    "--role",
                    env["S1_DB_USER"],
                    "-U",
                    env["S1_ADMIN_USER"],
                    "-d",
                    name,
                ],
                stdin=input_file,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        if r.returncode:
            raise Refused(
                "Scratch restore failed; no existing database was overwritten"
            )
        revision = sql("SELECT version_num FROM alembic_version", name)
        assert revision == "c9d1e3f5a767"
        result = {
            "status": "PASS",
            "action": "RESTORE_TO_NEW_SCRATCH_ONLY",
            "restoredOID": created["oid"],
            "revision": revision,
            "sourceDatabaseUntouched": True,
        }
    finally:
        if created is not None:
            if identity(name) != created:
                raise Refused("Scratch ownership drift; cleanup refused")
            sql(f'DROP DATABASE "{name}"')
    result["scratchCleaned"] = True
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Refused, FileNotFoundError, KeyError, ValueError) as error:
        print(
            json.dumps(
                {
                    "status": "BLOCKED",
                    "message": str(error)
                    if isinstance(error, Refused)
                    else "Invalid runtime/backup input",
                }
            )
        )
        raise SystemExit(2)
