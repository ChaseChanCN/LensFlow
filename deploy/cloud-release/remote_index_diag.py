"""Fixed read-only schema projection; PARAMS and PREFLIGHT_NONCE are caller-bound."""

import json
import os
import re
import signal
import socket
import subprocess
from datetime import UTC, datetime

DOCKER = ["/usr/bin/docker", "--host", "unix:///run/docker.sock"]
PARAMS = globals().get("PARAMS", {})
PREFLIGHT_NONCE = globals().get("PREFLIGHT_NONCE", "UNBOUND")


def require(value, code):
    if not value:
        raise RuntimeError(code)


def command(args):
    result = subprocess.run(
        args, stdin=subprocess.DEVNULL, capture_output=True, timeout=20, check=False
    )
    require(result.returncode == 0, "READONLY_INDEX_COMMAND_FAILED")
    require(len(result.stdout) <= 256 * 1024, "INDEX_OUTPUT_BUDGET")
    return result.stdout.decode().strip()


def catalog(database):
    sql = """SELECT json_build_object(
      'database',current_database(),'role',current_user,'owner',pg_get_userbyid(d.datdba),
      'comment',shobj_description(d.oid,'pg_database'),'revision',(SELECT version_num FROM alembic_version),
      'indexes',(SELECT json_agg(x ORDER BY x.table_name,x.name) FROM (
        SELECT t.relname table_name,i.relname name,pg_get_indexdef(ix.indexrelid) definition,
          ix.indisunique is_unique,ix.indisvalid valid,ix.indisready ready
        FROM pg_index ix JOIN pg_class i ON i.oid=ix.indexrelid JOIN pg_class t ON t.oid=ix.indrelid
        JOIN pg_namespace n ON n.oid=t.relnamespace WHERE n.nspname='public') x))
        FROM pg_database d WHERE d.datname=current_database()"""
    wrapped = (
        "BEGIN READ ONLY;SET LOCAL statement_timeout='10s';SET LOCAL lock_timeout='1s';"
        + sql
        + ";COMMIT;"
    )
    result = json.loads(
        command(
            DOCKER
            + [
                "exec",
                PARAMS["dbCID"],
                "psql",
                "-X",
                "-q",
                "-w",
                "-U",
                PARAMS["role"],
                "-d",
                database,
                "-At",
                "--set",
                "ON_ERROR_STOP=1",
                "-c",
                wrapped,
            ]
        )
    )
    require(
        result["database"] == database
        and result["owner"] == PARAMS["role"]
        and result["role"] == PARAMS["role"]
        and result["revision"] == "f2b4c6d8e090",
        "DATABASE_OR_REVISION_NOT_AS_EXPECTED",
    )
    if database == PARAMS["restore"]:
        require(
            result["comment"] == PARAMS["comment"], "RESTORE_OWNERSHIP_NOT_CONFIRMED"
        )
    return {(row["table_name"], row["name"]): row for row in result["indexes"]}


def main():
    report = {
        "schemaVersion": 1,
        "nonce": PREFLIGHT_NONCE,
        "remoteStateWrites": 0,
        "deploymentAuthorized": False,
        "status": "NOT_VERIFIED",
        "observedAt": datetime.now(UTC).isoformat(),
    }
    signal.signal(
        signal.SIGALRM,
        lambda *_: (_ for _ in ()).throw(RuntimeError("INDEX_DIAG_TIMEOUT")),
    )
    signal.alarm(60)
    try:
        require(
            os.geteuid() == 0 and socket.gethostname() == "iZ7xvc6kgcbss4vkj304raZ",
            "HOST_IDENTITY_CHANGED",
        )
        require(
            command(DOCKER + ["info", "--format", "{{.ID}}"])
            == "12711407-d20e-43a0-817e-81d4f2a255e7",
            "ENGINE_ID_CHANGED",
        )
        require(
            command(
                DOCKER
                + [
                    "inspect",
                    "--format",
                    '{{.Image}}\n{{index .Config.Labels "com.docker.compose.project"}}',
                    PARAMS["dbCID"],
                ]
            ).splitlines()
            == [PARAMS["dbImage"], "lensflow_s1_de6826c95049bd23"],
            "PG_CONTAINER_IDENTITY_CHANGED",
        )
        require(
            PARAMS["source"] == "lensflow_s1_de6826c95049bd23_app"
            and PARAMS["role"] == PARAMS["source"]
            and re.fullmatch(r"lf_cr_restore_[a-f0-9]{16}", PARAMS["restore"]),
            "DATABASE_SCOPE_CHANGED",
        )
        source = catalog(PARAMS["source"])
        copy = catalog(PARAMS["restore"])
        differences = []
        for key in sorted(source.keys() | copy.keys()):
            if source.get(key) != copy.get(key):
                differences.append(
                    {
                        "table": key[0],
                        "name": key[1],
                        "source": source.get(key),
                        "restored": copy.get(key),
                    }
                )
        report.update(
            status="READONLY_VERIFIED",
            sourceIndexCount=len(source),
            restoredIndexCount=len(copy),
            differences=differences,
            sourceMigrated=False,
            restoreMigrated=False,
            acceptancePassed=False,
        )
    except Exception as error:  # noqa: BLE001 - keep DB/OS errors private.
        value = str(error)
        report["reason"] = (
            value
            if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", value)
            else type(error).__name__
        )
    finally:
        signal.alarm(0)
    print(
        "CLOUD_RELEASE_PREFLIGHT " + json.dumps(report, separators=(",", ":")),
        flush=True,
    )


if __name__ == "__main__":
    main()
