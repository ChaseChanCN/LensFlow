"""Fixed read-only M2 release admission. Requires a fresh approved SSH scope.

No files are written. No Env/logs/config bodies/passwords/customer rows exported.
Container exec is limited to one explicit PostgreSQL READ ONLY transaction.
"""

import hashlib
import json
import os
import signal
import socket
import stat
import subprocess

NS = "lensflow_s1_de6826c95049bd23"
HOST = "iZ7xvc6kgcbss4vkj304raZ"
ENGINE = "12711407-d20e-43a0-817e-81d4f2a255e7"
ROOT = "/opt/lensflow-staging-v3"
DOCKER = ["/usr/bin/docker", "--host", "unix:///run/docker.sock"]
OLD_SOURCE = "0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6"
OLD_IDS = {
    "sha256:68f0cfd2e011373603b26d35869e975e451c4052e387b2cbbea5984b793d1840",
    "sha256:8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0",
}
SQL = """BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SELECT json_build_object('database',current_database(),'role',current_user,
 'version',current_setting('server_version_num')::int,
 'revision',(SELECT version_num FROM alembic_version),
 'active_admin_with_password',(SELECT count(*) FROM users WHERE role='admin'
    AND is_active AND email IS NOT NULL AND password_hash LIKE '$2%'),
 'database_bytes',pg_database_size(current_database()),
 'connections',(SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()));
COMMIT;"""


def assess(value):
    problems = []
    if value.get("engineID") != ENGINE:
        problems.append("ENGINE_ID_CHANGED")
    rows = value.get("containers", [])
    if len(rows) != 3 or {r.get("service") for r in rows} != {"db", "api", "proxy"}:
        problems.append("EXACT_EXISTING_PROJECT_SERVICES_REQUIRED")
    for row in rows:
        if (
            row.get("project") != NS
            or row.get("state") != "running"
            or row.get("health") != "healthy"
        ):
            problems.append("EXISTING_PROJECT_NOT_HEALTHY")
        if row.get("oomKilled") or row.get("restartCount"):
            problems.append("EXISTING_PROJECT_OOM_OR_RESTART")
        if row.get("service") == "api" and (
            row.get("imageID") not in OLD_IDS or row.get("source") != OLD_SOURCE
        ):
            problems.append("CURRENT_API_IDENTITY_NOT_FROZEN_BASE")
    db = value.get("postgres", {})
    if (
        not 160000 <= db.get("version", 0) < 170000
        or db.get("revision") != "d0f2a4b6c878"
    ):
        problems.append("DATABASE_VERSION_OR_REVISION_CHANGED")
    if not db.get("active_admin_with_password"):
        problems.append("NO_EXISTING_ADMIN_PASSWORD_COMPATIBILITY")
    if db.get("database") != NS + "_app":
        problems.append("DATABASE_IDENTITY_CHANGED")
    return sorted(set(problems))


def main():
    result = {
        "remoteStateWrites": 0,
        "deploymentAuthorized": False,
        "status": "NOT_VERIFIED",
        "nonce": "__NONCE__",
    }

    def call(args):
        r = subprocess.run(
            args,
            capture_output=True,
            timeout=8,
            check=False,
            env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "C", "LC_ALL": "C"},
        )
        if r.returncode or len(r.stdout) > 65536:
            raise RuntimeError("READONLY_QUERY_FAILED_OR_TRUNCATED")
        return r.stdout.decode().strip()

    try:
        signal.signal(
            signal.SIGALRM,
            lambda *_: (_ for _ in ()).throw(RuntimeError("READONLY_DEADLINE")),
        )
        signal.alarm(60)
        if socket.gethostname() != HOST or os.geteuid() != 0:
            raise RuntimeError("EXACT_HOST_AND_ROOT_REQUIRED")
        result["engineID"] = call(DOCKER + ["info", "--format", "{{.ID}}"])
        compose = ROOT + "/docker-compose.yml"
        meta = os.lstat(compose)
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != 0 or meta.st_size > 1048576:
            raise RuntimeError("COMPOSE_PATH_NOT_SAFE_REGULAR_FILE")
        with open(compose, "rb") as stream:
            result["composeSHA256"] = hashlib.file_digest(stream, "sha256").hexdigest()
        ids = call(
            DOCKER
            + [
                "ps",
                "-aq",
                "--no-trunc",
                "--filter",
                "label=com.docker.compose.project=" + NS,
            ]
        ).splitlines()
        if len(ids) > 8:
            raise RuntimeError("PROJECT_LIST_BUDGET")
        result["containers"] = []
        fields = [
            ".Id",
            '(index .Config.Labels "com.docker.compose.service")',
            '(index .Config.Labels "com.docker.compose.project")',
            ".Image",
            ".State.Status",
            ".State.Health.Status",
            ".State.OOMKilled",
            ".RestartCount",
        ]
        for cid in ids:
            template = "\n".join("{{json " + field + "}}" for field in fields)
            values = [
                json.loads(s)
                for s in call(
                    DOCKER + ["inspect", "--format", template, cid]
                ).splitlines()
            ]
            row = dict(
                zip(
                    [
                        "id",
                        "service",
                        "project",
                        "imageID",
                        "state",
                        "health",
                        "oomKilled",
                        "restartCount",
                    ],
                    values,
                    strict=True,
                )
            )
            if row["service"] == "api":
                row["source"] = json.loads(
                    call(
                        DOCKER
                        + [
                            "image",
                            "inspect",
                            "--format",
                            '{{json (index .Config.Labels "org.lensflow.source.sha256")}}',
                            row["imageID"],
                        ]
                    )
                )
            result["containers"].append(row)
        dbs = [r for r in result["containers"] if r["service"] == "db"]
        if len(dbs) != 1:
            raise RuntimeError("EXACT_DB_CONTAINER_REQUIRED")
        data = call(
            DOCKER
            + [
                "exec",
                dbs[0]["id"],
                "psql",
                "-X",
                "-w",
                "-U",
                NS + "_admin",
                "-d",
                NS + "_app",
                "-At",
                "--set",
                "ON_ERROR_STOP=1",
                "-c",
                SQL,
            ]
        )
        result["postgres"] = json.loads(
            next(line for line in data.splitlines() if line.startswith("{"))
        )
        result["problems"] = assess(result)
        result["status"] = (
            "READONLY_PREFLIGHT_VERIFIED"
            if not result["problems"]
            else "ADMISSION_BLOCKED"
        )
    except Exception as error:
        result["errorCode"] = (
            str(error) if type(error) is RuntimeError else type(error).__name__
        )
    finally:
        signal.alarm(0)
    print("M2_R1_PREFLIGHT " + json.dumps(result, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
