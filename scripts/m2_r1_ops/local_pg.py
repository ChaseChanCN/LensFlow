"""Real native-psql/backup/migration/admin rehearsal: one isolated local PG only.

No remote connection, proxy, full S1 stack, dependency install or image rebuild.
"""

import ast
import json
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

from scripts.m2_r1_ops import common

ROOT = Path(__file__).resolve().parents[2]
PREFIX = [
    r"C:\Program Files\Docker\Docker\resources\bin\docker.exe",
    "--host",
    "npipe:////./pipe/dockerDesktopLinuxEngine",
]
PG_IMAGE = "sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36"
API_IMAGE = "lensflow-m2-auth:" + common.SOURCE


def main():
    nonce = secrets.token_hex(8)
    name, network = "lf_m2sql_" + nonce, "lf_m2sql_net_" + nonce
    marker = "lensflow.m2.sql-rehearsal=" + nonce
    out = ROOT / "docs/handoff/m2-r1-evidence" / name
    out.mkdir(exist_ok=False)
    proof = {
        "status": "NOT_VERIFIED",
        "checks": [],
        "cleanup": {},
        "remoteUsed": False,
        "sourceSHA256": common.SOURCE,
        "namespace": name,
    }
    common.DOCKER = PREFIX
    ns = common.NS  # The same DB/role names inside a NEW local, isolated cluster.
    cid = None
    net_created = False
    private = tempfile.TemporaryDirectory(prefix=name + "-")
    folder = Path(private.name)
    redact_values = []

    def run(args, data=None, timeout=120):
        kwargs = {"input": data} if data is not None else {"stdin": subprocess.DEVNULL}
        result = subprocess.run(
            PREFIX + args, **kwargs, capture_output=True, timeout=timeout, check=False
        )
        if result.returncode:
            detail = result.stderr.decode(errors="replace")
            for value in redact_values:
                detail = detail.replace(value, "[SYNTHETIC_SECRET_REDACTED]")
            (out / "synthetic-command-error.txt").write_text(
                detail[-12000:], encoding="utf-8"
            )
            raise RuntimeError("LOCAL_OWNED_COMMAND_FAILED")
        return result.stdout

    def check(value, label):
        if not value:
            raise RuntimeError(label)
        proof["checks"].append(label)
        print(json.dumps({"check": label}), flush=True)

    def api(args, data=None, extra=()):
        return run(
            [
                "run",
                "--rm",
                "--pull=never",
                "--label",
                marker,
                "--network",
                network,
                "--read-only",
                "--tmpfs",
                "/tmp:rw,nosuid,size=64m,uid=10001,gid=10001",
                "--memory",
                "512m",
                "--cpus",
                "0.5",
                "--pids-limit",
                "96",
                "--env-file",
                str(folder / "api.env"),
                *extra,
                "--entrypoint",
                "python",
                API_IMAGE,
                *args,
            ],
            data=data,
        )

    try:
        run(["image", "inspect", PG_IMAGE, "--format", "{{.Id}}"])
        run(["image", "inspect", API_IMAGE, "--format", "{{.Id}}"])
        run(["network", "create", "--internal", "--label", marker, network])
        net_created = True
        pg_pass, app_pass, jwt_key = (
            secrets.token_urlsafe(40),
            secrets.token_urlsafe(40),
            secrets.token_urlsafe(64),
        )
        redact_values.extend([pg_pass, app_pass, jwt_key])
        (folder / "pg.env").write_text(
            f"POSTGRES_USER={ns}_admin\nPOSTGRES_PASSWORD={pg_pass}\nPOSTGRES_DB=postgres\n",
            encoding="utf-8",
        )
        settings = {
            "APP_ENV": "staging",
            "APP_DEBUG": "false",
            "STAGING_PROFILE": "auth-m2-r1",
            "S1_NAMESPACE": ns,
            "S1_OWNER_MARKER": "s1-owned:" + secrets.token_hex(32),
            "S1_WORKERS": "1",
            "LENSFLOW_SOURCE_SHA256": common.SOURCE,
            "STAGING_AUTH_SOURCE_SHA256": common.SOURCE,
            "DB_TYPE": "postgresql",
            "DB_PG_DRIVER": "psycopg2",
            "DB_PG_HOST": "db",
            "DB_PG_PORT": "5432",
            "DB_PG_NAME": ns + "_app",
            "DB_PG_USER": ns + "_app",
            "DB_PG_PASSWORD": app_pass,
            "JWT_SECRET_KEY": jwt_key,
            "STORAGE_TYPE": "local",
            "STORAGE_LOCAL_PATH": "/srv/lensflow/media",
            "SMS_ENABLED": "false",
            "SMS_PROVIDER": "aliyun",
            "AUTH_LEGACY_PASSWORD_ENABLED": "false",
            "STAGING_SYNTHETIC_LOGIN_ENABLED": "false",
            "WECHAT_AUTH_ENABLED": "false",
            "NOTIFICATIONS_ENABLED": "false",
            "CORS_ORIGINS": "",
            "M2_R1_ACCOUNT_APPROVED": "staging-admin@lensflow.icu",
        }
        (folder / "api.env").write_text(
            "".join(f"{k}={v}\n" for k, v in settings.items()), encoding="utf-8"
        )
        cid = (
            run(
                [
                    "run",
                    "-d",
                    "--pull=never",
                    "--name",
                    name,
                    "--label",
                    marker,
                    "--network",
                    network,
                    "--network-alias",
                    "db",
                    "--env-file",
                    str(folder / "pg.env"),
                    "--memory",
                    "512m",
                    "--cpus",
                    "0.5",
                    "--pids-limit",
                    "96",
                    "--read-only",
                    "--tmpfs",
                    "/var/lib/postgresql/data:rw,size=256m",
                    "--tmpfs",
                    "/var/run/postgresql:rw,size=4m",
                    "--tmpfs",
                    "/tmp:rw,size=32m",
                    PG_IMAGE,
                    "postgres",
                    "-c",
                    "max_connections=20",
                    "-c",
                    "shared_buffers=64MB",
                    "-c",
                    "log_statement=none",
                    "-c",
                    "log_min_error_statement=panic",
                ]
            )
            .decode()
            .strip()
        )
        for _ in range(40):
            ready = subprocess.run(
                PREFIX
                + ["exec", cid, "pg_isready", "-U", ns + "_admin", "-d", "postgres"],
                capture_output=True,
                stdin=subprocess.DEVNULL,
                check=False,
            )
            if ready.returncode == 0:
                break
            time.sleep(1)
        check(ready.returncode == 0, "ISOLATED_POSTGRES16_READY_NO_HOST_PORT")
        sql = f"CREATE ROLE \"{ns}_app\" LOGIN PASSWORD '{app_pass}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;"
        run(
            [
                "exec",
                "-i",
                cid,
                "psql",
                "-X",
                "-q",
                "-U",
                ns + "_admin",
                "-d",
                "postgres",
                "-v",
                "ON_ERROR_STOP=1",
            ],
            data=sql.encode(),
        )
        run(
            [
                "exec",
                cid,
                "createdb",
                "-U",
                ns + "_admin",
                "--owner=" + ns + "_app",
                ns + "_app",
            ]
        )
        simple_sql = "SELECT json_build_object('rows',json_agg(t)) FROM (VALUES(1,'synthetic'),(2,'synthetic')) t(id,label)"
        raw = common.psql(
            cid, ns + "_app", "BEGIN READ ONLY; " + simple_sql + ";COMMIT;"
        )
        try:
            json.loads(next(line for line in raw.splitlines() if line.startswith("{")))
            reproduced = False
        except json.JSONDecodeError:
            reproduced = True
        check(
            reproduced and len(raw.splitlines()) > 1,
            "ORIGINAL_LINE_JSON_BUG_REPRODUCED_WITH_REAL_PSQL",
        )
        check(
            len(common.query_json(cid, ns + "_app", simple_sql)["rows"]) == 2,
            "QUIET_FULL_JSON_PARSER_VERIFIED_WITH_REAL_PSQL",
        )
        api(["-m", "alembic", "upgrade", "d0f2a4b6c878"])
        api(
            [
                "-c",
                (
                    "from app.core.database import SessionLocal;from app.models.user import User;"
                    "db=SessionLocal();db.add_all([User(email='synthetic@example.test',name='Synthetic\\nUser',role='client'),"
                    "User(email='photographer@example.test',name='Synthetic Photographer',role='photographer')]);db.commit();db.close()"
                ),
            ]
        )
        node = ast.parse(
            (ROOT / "scripts/m2_r1_ops/execute.py").read_text(encoding="utf-8")
        )
        node.body = [
            n
            for n in node.body
            if not isinstance(n, ast.Expr) or not isinstance(n.value, ast.Call)
        ]
        scope = dict(common.__dict__)
        exec(compile(node, "owned-local-operator", "exec"), scope)  # noqa: S102 -- bound local definitions only
        before = scope["snapshot_database"](cid, ns + "_app")
        check(
            before["tables"]["users"]["count"] == 2,
            "EXACT_DEPLOYMENT_NATIVE_SCHEMA_SNAPSHOT_VERIFIED",
        )
        backup = run(
            [
                "exec",
                cid,
                "pg_dump",
                "-U",
                ns + "_admin",
                "-d",
                ns + "_app",
                "--format=custom",
                "--no-owner",
                "--no-acl",
            ]
        )
        restored = "lf_m2sql_restore_" + nonce
        run(
            [
                "exec",
                cid,
                "createdb",
                "-U",
                ns + "_admin",
                "--owner=" + ns + "_admin",
                restored,
            ]
        )
        run(
            [
                "exec",
                "-i",
                cid,
                "pg_restore",
                "-U",
                ns + "_admin",
                "-d",
                restored,
                "--single-transaction",
                "--no-owner",
                "--no-acl",
                "--exit-on-error",
            ],
            data=backup,
        )
        restored_snapshot = scope["snapshot_database"](cid, restored)
        (out / "synthetic-before.json").write_text(
            json.dumps(before, indent=2), encoding="utf-8"
        )
        (out / "synthetic-restored.json").write_text(
            json.dumps(restored_snapshot, indent=2), encoding="utf-8"
        )
        proof["restoreComparison"] = {
            "tablesMatch": before["tables"] == restored_snapshot["tables"],
            "constraintsMatch": scope["constraint_signature"](before["constraints"])
            == scope["constraint_signature"](restored_snapshot["constraints"]),
            "columnsMatch": before["columns"] == restored_snapshot["columns"],
            "indexesMatch": before["indexes"] == restored_snapshot["indexes"],
        }
        check(
            all(proof["restoreComparison"].values()),
            "EXACT_DEPLOYMENT_BACKUP_RESTORE_ALL_TABLES_AND_CONSTRAINTS_MATCH",
        )
        common.psql(
            cid,
            "postgres",
            'ALTER DATABASE "' + restored + '" ALLOW_CONNECTIONS false;',
        )
        check(
            common.psql(
                cid,
                "postgres",
                "SELECT NOT datallowconn FROM pg_database WHERE datname='"
                + restored
                + "';",
            )
            == "t",
            "RECOVERY_DATABASE_CLOSED_WITHOUT_DROPPING",
        )
        assignment = next(
            n
            for n in ast.walk(node)
            if isinstance(n, ast.Assign)
            and any(
                isinstance(t, ast.Name) and t.id == "migration_code" for t in n.targets
            )
        )
        code = eval(
            compile(ast.Expression(assignment.value), "migration-expression", "eval"),
            scope,
        )
        check(
            b"M2_MIGRATION_VERIFIED" in api(["-c", code]),
            "EXACT_IMAGE_MIGRATION_PAYLOAD_PG_APP_ROLE_VERIFIED",
        )
        scope["same_business_rows"](
            before, scope["snapshot_database"](cid, ns + "_app")
        )
        check(True, "EXISTING_ROWS_AND_SCHEMA_UNCHANGED_AFTER_REAL_MIGRATION")
        secret = secrets.token_urlsafe(32)
        redact_values.append(secret)
        body = json.dumps(
            {"confirmEmail": "staging-admin@lensflow.icu", "password": secret}
        ).encode()
        output = api(
            ["/opt/m2-admin.py"],
            data=body,
            extra=[
                "-i",
                "--volume",
                str(ROOT / "deploy/m2-r1/provision_staging_admin.py")
                + ":/opt/m2-admin.py:ro",
            ],
        )
        check(
            json.loads(output)["status"] == "ONE_STAGING_ADMIN_CREATED",
            "EXACT_OPERATOR_HELPER_VERIFIED_IN_NEW_IMAGE_AND_REAL_PG",
        )
        check(
            before["tables"]
            == scope["snapshot_database"](cid, ns + "_app", original_users_only=True)[
                "tables"
            ],
            "EXISTING_ROWS_UNCHANGED_AFTER_REAL_ADMIN_INSERT",
        )
        check(
            common.query_json(
                cid, ns + "_app", "SELECT json_build_object('n',count(*)) FROM users"
            )["n"]
            == 3,
            "EXACTLY_ONE_NEW_ADMIN_NO_ACCOUNT_PROMOTION",
        )
        auth = (
            "import sys,json;from fastapi.testclient import TestClient;from app.main import app;"
            "p=json.load(sys.stdin);c=TestClient(app);"
            "r=c.post('/api/v1/auth/login',json={'email':p['confirmEmail'],'password':p['password']});"
            "assert r.status_code==200; t=r.json()['access_token'];h={'Authorization':'Bearer '+t};"
            "assert c.get('/api/v1/auth/me',headers=h).status_code==200;"
            "assert c.post('/api/v1/auth/logout',headers=h).status_code==200;"
            "assert c.get('/api/v1/auth/me',headers=h).status_code==401;print('AUTH_SEQUENCE_VERIFIED')"
        )
        check(
            b"AUTH_SEQUENCE_VERIFIED" in api(["-c", auth], data=body, extra=["-i"]),
            "NEW_IMAGE_REAL_PG_LOGIN_ME_LOGOUT_REVOKED_401_VERIFIED",
        )
        proof["status"] = "REAL_PG_DEPLOYMENT_OPERATOR_REHEARSAL_VERIFIED"
    except Exception as error:  # noqa: BLE001 -- no raw SQL/config/secret output
        proof["errorCode"] = (
            str(error) if type(error) is RuntimeError else type(error).__name__
        )
    finally:
        if cid:
            try:
                owner = json.loads(
                    run(
                        [
                            "inspect",
                            cid,
                            "--format",
                            '{{json (index .Config.Labels "lensflow.m2.sql-rehearsal")}}',
                        ]
                    )
                )
                if owner == nonce:
                    run(["stop", "--time", "10", cid], timeout=25)
                    run(["rm", cid])
                    proof["cleanup"]["container"] = "OWNED_RESOURCE_REMOVED"
            except Exception:  # noqa: BLE001 -- unknown resources are never removed
                proof["cleanup"]["container"] = "NOT_VERIFIED"
        if net_created:
            try:
                owner = json.loads(
                    run(
                        [
                            "network",
                            "inspect",
                            network,
                            "--format",
                            '{{json (index .Labels "lensflow.m2.sql-rehearsal")}}',
                        ]
                    )
                )
                if owner == nonce:
                    run(["network", "rm", network])
                    proof["cleanup"]["network"] = "OWNED_RESOURCE_REMOVED"
            except Exception:  # noqa: BLE001 -- no global cleanup
                proof["cleanup"]["network"] = "NOT_VERIFIED"
        private.cleanup()
        proof["privateDirectoryRemoved"] = not folder.exists()
        (out / "result.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
        print(
            json.dumps(
                {
                    "status": proof["status"],
                    "checks": len(proof["checks"]),
                    "errorCode": proof.get("errorCode"),
                    "path": str(out),
                }
            ),
            flush=True,
        )
    return (
        0 if proof["status"] == "REAL_PG_DEPLOYMENT_OPERATOR_REHEARSAL_VERIFIED" else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
