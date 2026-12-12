"""One disposable PostgreSQL16 only. No API/Nginx deployment or real providers.

Creates and deletes only freshly generated, owner-labelled local Docker objects.
Passwords and synthetic database dumps stay in a TemporaryDirectory, never logs.
"""

import hashlib
import json
import os
import secrets
import socket
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier

ROOT = Path(__file__).resolve().parents[2]
DOCKER = r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"
PREFIX = [DOCKER, "--host", "npipe:////./pipe/dockerDesktopLinuxEngine"]
IMAGE = "sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36"


def main():
    import psycopg2
    from psycopg2 import sql

    ns = "lf_m2r1_" + secrets.token_hex(8)
    marker = secrets.token_hex(32)
    volume, network, name = ns + "_pgdata", ns + "_net", ns + "_db"
    out = ROOT / "docs/handoff/m2-r1-evidence" / ns
    out.mkdir(exist_ok=False)
    proof = {
        "status": "NOT_VERIFIED",
        "namespace": ns,
        "checks": [],
        "remoteUsed": False,
        "realProviderCalls": False,
        "commands": [],
        "cleanup": {},
    }
    objects = []
    private = tempfile.TemporaryDirectory(prefix="lensflow-m2-r1-pg-")
    folder = Path(private.name)
    cid = None

    def check(condition, label):
        if not condition:
            raise RuntimeError(label)
        proof["checks"].append(label)

    def docker(args, *, data=None, timeout=60):
        start = time.monotonic()
        r = subprocess.run(PREFIX + args, input=data, capture_output=True, timeout=timeout)
        proof["commands"].append(
            {"argv": args, "exitCode": r.returncode, "seconds": round(time.monotonic() - start, 3)}
        )
        if r.returncode:
            raise RuntimeError("OWNED_DOCKER_OPERATION_FAILED")
        return r.stdout

    def assert_owner(kind, identity):
        field = ".Config.Labels" if kind == "container" else ".Labels"
        labels = json.loads(
            docker([kind, "inspect", "--format", "{{json " + field + "}}", identity])
        )
        check(labels.get("lensflow.m2r1.owner") == marker, "OWNED_" + kind.upper() + "_VERIFIED")

    try:
        check(
            docker(["image", "inspect", IMAGE, "--format", "{{.Id}}"]).decode().strip() == IMAGE,
            "EXISTING_PINNED_PG_IMAGE_NO_PULL",
        )
        docker(["network", "create", "--label", "lensflow.m2r1.owner=" + marker, network])
        objects.append(("network", network))
        docker(["volume", "create", "--label", "lensflow.m2r1.owner=" + marker, volume])
        objects.append(("volume", volume))
        admin, role, database, restored = ns + "_admin", ns + "_app", ns + "_app", ns + "_restore"
        password, app_password = secrets.token_hex(32), secrets.token_hex(32)
        envfile = folder / "postgres.env"
        envfile.write_text(
            f"POSTGRES_USER={admin}\nPOSTGRES_PASSWORD={password}\nPOSTGRES_DB=postgres\n"
            "POSTGRES_INITDB_ARGS=--encoding=UTF8 --locale=C --auth-host=scram-sha-256\n"
        )
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        cid = (
            docker(
                [
                    "run",
                    "--pull=never",
                    "-d",
                    "--name",
                    name,
                    "--network",
                    network,
                    "--label",
                    "lensflow.m2r1.owner=" + marker,
                    "--env-file",
                    str(envfile),
                    "--publish",
                    f"127.0.0.1:{port}:5432",
                    "--mount",
                    f"type=volume,src={volume},dst=/var/lib/postgresql/data",
                    "--read-only",
                    "--user",
                    "70:70",
                    "--cap-drop",
                    "ALL",
                    "--security-opt",
                    "no-new-privileges:true",
                    "--tmpfs",
                    "/tmp:rw,noexec,nosuid,size=32m,uid=70,gid=70",
                    "--tmpfs",
                    "/var/run/postgresql:rw,noexec,nosuid,size=4m,uid=70,gid=70",
                    "--memory",
                    "512m",
                    "--memory-swap",
                    "512m",
                    "--cpus",
                    "0.5",
                    "--pids-limit",
                    "96",
                    "--log-opt",
                    "max-size=5m",
                    "--log-opt",
                    "max-file=2",
                    IMAGE,
                    "postgres",
                    "-c",
                    "max_connections=20",
                    "-c",
                    "shared_buffers=128MB",
                    "-c",
                    "log_statement=none",
                    "-c",
                    "log_min_error_statement=panic",
                ]
            )
            .decode()
            .strip()
        )
        objects.append(("container", cid))
        binding = json.loads(
            docker(
                [
                    "container",
                    "inspect",
                    "--format",
                    '{{json (index .NetworkSettings.Ports "5432/tcp")}}',
                    cid,
                ]
            )
        )
        check(
            binding == [{"HostIp": "127.0.0.1", "HostPort": str(port)}],
            "POSTGRES_PORT_BOUND_TO_LOOPBACK_ONLY",
        )

        def connect(db="postgres", app=False):
            return psycopg2.connect(
                host="127.0.0.1",
                port=port,
                dbname=db,
                user=role if app else admin,
                password=app_password if app else password,
                connect_timeout=2,
            )

        def wait_ready():
            for _ in range(45):
                try:
                    with connect() as c:
                        with c.cursor() as cur:
                            cur.execute("SELECT current_setting('server_version_num')::int")
                            version = cur.fetchone()[0]
                            check(160000 <= version < 170000, "REAL_POSTGRESQL16_CONNECTED")
                            return
                except psycopg2.OperationalError:
                    time.sleep(1)
            raise RuntimeError("POSTGRES16_READY_TIMEOUT")

        wait_ready()
        c = connect()
        try:
            c.autocommit = True
            with c.cursor() as cur:
                cur.execute(
                    sql.SQL(
                        "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB "
                        "NOCREATEROLE NOREPLICATION PASSWORD %s"
                    ).format(sql.Identifier(role)),
                    (app_password,),
                )
                cur.execute(
                    sql.SQL(
                        "CREATE DATABASE {} OWNER {} ENCODING 'UTF8' "
                        "TEMPLATE template0 LC_COLLATE 'C' LC_CTYPE 'C'"
                    ).format(sql.Identifier(database), sql.Identifier(role))
                )
                cur.execute(
                    sql.SQL(
                        "CREATE DATABASE {} OWNER {} ENCODING 'UTF8' "
                        "TEMPLATE template0 LC_COLLATE 'C' LC_CTYPE 'C'"
                    ).format(sql.Identifier(restored), sql.Identifier(admin))
                )
                cur.execute(
                    sql.SQL("REVOKE CONNECT ON DATABASE {} FROM PUBLIC").format(
                        sql.Identifier(restored)
                    )
                )
                cur.execute(
                    sql.SQL("COMMENT ON DATABASE {} IS %s").format(sql.Identifier(database)),
                    (marker,),
                )
        finally:
            c.close()
        os.environ.update(
            {
                "APP_ENV": "test",
                "APP_DEBUG": "false",
                "DB_TYPE": "postgresql",
                "DB_PG_HOST": "127.0.0.1",
                "DB_PG_PORT": str(port),
                "DB_PG_USER": role,
                "DB_PG_PASSWORD": app_password,
                "DB_PG_NAME": database,
                "DB_POOL_SIZE": "2",
                "DB_MAX_OVERFLOW": "0",
                "DB_POOL_TIMEOUT_SECONDS": "1",
                "JWT_SECRET_KEY": secrets.token_hex(48),
                "AUTH_LEGACY_PASSWORD_ENABLED": "false",
                "SMS_ENABLED": "true",
                "SMS_PROVIDER": "mock",
                "SMS_CODE_PEPPER": secrets.token_hex(40),
                "WECHAT_AUTH_ENABLED": "false",
                "NOTIFICATIONS_ENABLED": "false",
                "BARK_DEVICE_KEY": "",
                "WECHAT_WORK_WEBHOOK_URL": "",
                "STORAGE_TYPE": "local",
                "STORAGE_LOCAL_PATH": str(folder / "media"),
            }
        )
        from alembic.config import Config
        from fastapi.testclient import TestClient
        from jose import jwt
        from sqlalchemy import inspect, text
        from sqlalchemy.exc import TimeoutError as PoolTimeout

        from alembic import command
        from app.core.config import settings
        from app.core.database import SessionLocal, engine
        from app.core.exceptions import UnauthorizedException
        from app.core.security import create_access_token, hash_password
        from app.main import app
        from app.models.sms_auth import PhoneIdentity
        from app.models.user import User
        from app.models.wechat_auth import WechatIdentity
        from app.schemas.sms_auth import SmsLoginRequest
        from app.services import sms_auth, sms_provider
        from app.services.customer_workflow import utcnow

        check(
            engine.url.database == database and database.startswith(ns),
            "OWNED_DATABASE_TARGET_CONFIRMED",
        )
        config = Config(str(ROOT / "backend/alembic.ini"))
        config.set_main_option("script_location", str(ROOT / "backend/alembic"))
        command.upgrade(config, "d0f2a4b6c878")
        with SessionLocal() as db:
            db.add_all(
                [
                    User(
                        id=101,
                        name="Synthetic administrator",
                        email="admin@example.com",
                        role="admin",
                        password_hash=hash_password("test-admin-password"),
                    ),
                    User(
                        id=102,
                        name="Synthetic customer",
                        email="client@example.com",
                        role="client",
                        password_hash=hash_password("test-client-password"),
                    ),
                ]
            )
            db.flush()
            db.add(PhoneIdentity(phone="+8613800138000", user_id=102, verified_at=utcnow()))
            db.add(
                WechatIdentity(
                    appid="wx0123456789abcdef",
                    openid_digest="a" * 64,
                    user_id=102,
                    created_at=utcnow(),
                    consented_at=utcnow(),
                    consent_version="client-account-v1",
                )
            )
            db.commit()

        def fingerprint(dbname):
            with connect(dbname) as c:
                with c.cursor() as cur:
                    values = []
                    for table, order in [
                        ("users", "id"),
                        ("phone_identities", "phone"),
                        ("wechat_identities", "appid,openid_digest"),
                    ]:
                        cur.execute(
                            sql.SQL("SELECT * FROM {} ORDER BY " + order).format(
                                sql.Identifier(table)
                            )
                        )
                        values.append(cur.fetchall())
                    return hashlib.sha256(repr(values).encode()).hexdigest()

        before = fingerprint(database)
        backup = docker(
            [
                "exec",
                cid,
                "pg_dump",
                "-U",
                admin,
                "-d",
                database,
                "--format=custom",
                "--no-owner",
                "--no-acl",
            ]
        )
        check(backup.startswith(b"PGDMP"), "REAL_PG_CUSTOM_BACKUP_CREATED")
        (folder / "pre-upgrade.dump").write_bytes(backup)
        docker(
            [
                "exec",
                "-i",
                cid,
                "pg_restore",
                "-U",
                admin,
                "-d",
                restored,
                "--no-owner",
                "--no-acl",
                "--exit-on-error",
            ],
            data=backup,
        )
        check(fingerprint(restored) == before, "REAL_BACKUP_RESTORED_TO_SEPARATE_DATABASE")
        proof["backup"] = {
            "bytes": len(backup),
            "sha256": hashlib.sha256(backup).hexdigest(),
            "containsSyntheticDataOnly": True,
        }
        command.upgrade(config, "e1a3b5c7d989")
        check(fingerprint(database) == before, "OLD_USERS_AND_IDENTITIES_UNCHANGED")
        check(
            "revoked_access_tokens" in inspect(engine).get_table_names(), "REVOCATION_TABLE_CREATED"
        )
        check(
            any(
                i["column_names"] == ["expires_at"]
                for i in inspect(engine).get_indexes("revoked_access_tokens")
            ),
            "REVOCATION_EXPIRY_INDEX_CREATED",
        )
        with engine.connect() as connection:
            identity = connection.execute(
                text(
                    "SELECT current_database(),current_user,version(),"
                    "pg_encoding_to_char(encoding),datcollate,datctype "
                    "FROM pg_database WHERE datname=current_database()"
                )
            ).one()
            flags = connection.execute(
                text(
                    "SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication "
                    "FROM pg_roles WHERE rolname=current_user"
                )
            ).one()
            check(
                tuple(flags) == (False, False, False, False), "APPLICATION_ROLE_IS_NOT_PRIVILEGED"
            )
            proof["database"] = {
                "name": identity[0],
                "role": identity[1],
                "version": identity[2],
                "encoding": identity[3],
                "collation": identity[4],
                "ctype": identity[5],
            }
        legacy = jwt.encode(
            {"sub": "102", "exp": datetime.now(UTC) + timedelta(minutes=10)},
            settings.jwt_secret_key,
            algorithm="HS256",
        )
        second = create_access_token("102")
        with TestClient(app) as client:
            settings.sms_enabled = False
            check(
                client.post(
                    "/api/v1/auth/login",
                    json={"email": "admin@example.com", "password": "test-admin-password"},
                ).status_code
                == 200,
                "EXISTING_ADMIN_PASSWORD_LOGIN_WITH_SMS_UNAVAILABLE_COMPATIBILITY",
            )
            check(
                client.post(
                    "/api/v1/auth/login",
                    json={"email": "client@example.com", "password": "test-client-password"},
                ).status_code
                == 403,
                "ORDINARY_PASSWORD_COMPATIBILITY_REMAINS_DISABLED",
            )
            check(
                client.get(
                    "/api/v1/auth/me", headers={"Authorization": "Bearer " + legacy}
                ).status_code
                == 200,
                "OLD_JWT_WITHOUT_JTI_IAT_ACCEPTED",
            )
            check(
                client.post(
                    "/api/v1/auth/logout", headers={"Authorization": "Bearer " + legacy}
                ).status_code
                == 200,
                "OLD_JWT_LOGOUT_PERSISTED",
            )
            check(
                client.get(
                    "/api/v1/auth/me", headers={"Authorization": "Bearer " + legacy}
                ).status_code
                == 401,
                "LOGGED_OUT_JWT_REJECTED",
            )
            settings.sms_enabled = True
            response = client.post(
                "/api/v1/auth/sms/codes", json={"phone": "+8613800138000", "purpose": "login"}
            )
            check(response.status_code == 202, "MOCK_CHALLENGE_STORED_IN_REAL_PG")
            challenge_id = response.json()["challenge_id"]
            code = sms_provider.mock.take_for_test(challenge_id).code
        barrier = Barrier(2)

        def consume():
            with SessionLocal() as db:
                barrier.wait()
                try:
                    sms_auth.login(
                        db,
                        SmsLoginRequest(
                            phone="+8613800138000", challenge_id=challenge_id, code=code
                        ),
                    )
                    return "accepted"
                except UnauthorizedException:
                    return "rejected"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: consume(), range(2)))
        check(sorted(outcomes) == ["accepted", "rejected"], "CONCURRENT_OTP_CONSUMPTION_ONE_WINNER")
        a, b = engine.connect(), engine.connect()
        try:
            try:
                engine.connect()
                raise RuntimeError("POOL_DID_NOT_ENFORCE_LIMIT")
            except PoolTimeout:
                check(True, "POOL_SIZE_TWO_ZERO_OVERFLOW_TIMEOUT_VERIFIED")
        finally:
            a.close()
            b.close()
        engine.dispose()
        assert_owner("container", cid)
        docker(["restart", "--time", "10", cid], timeout=45)
        wait_ready()
        with TestClient(app) as client:
            check(
                client.get(
                    "/api/v1/auth/me", headers={"Authorization": "Bearer " + legacy}
                ).status_code
                == 401,
                "REVOCATION_SURVIVES_POSTGRES_RESTART",
            )
            check(
                client.get(
                    "/api/v1/auth/me", headers={"Authorization": "Bearer " + second}
                ).status_code
                == 200,
                "OTHER_SESSION_SURVIVES_RESTART",
            )
        try:
            command.downgrade(config, "d0f2a4b6c878")
            raise RuntimeError("UNSAFE_DOWNGRADE_WAS_NOT_REFUSED")
        except RuntimeError as error:
            check(
                "refusing unsafe downgrade" in str(error), "LIVE_REVOCATIONS_BLOCK_UNSAFE_DOWNGRADE"
            )
        check(
            fingerprint(database) == before,
            "OLD_DATA_UNCHANGED_AFTER_MIGRATION_RESTART_ROLLBACK_REFUSAL",
        )
        # A separate restored database exercises the safe no-live-revocation rollback.
        saved = (settings.db_pg_name, settings.db_pg_user, settings.db_pg_password)
        settings.db_pg_name, settings.db_pg_user, settings.db_pg_password = (
            restored,
            admin,
            password,
        )
        try:
            command.upgrade(config, "e1a3b5c7d989")
            command.downgrade(config, "d0f2a4b6c878")
            check(fingerprint(restored) == before, "SAFE_ROLLBACK_ON_RESTORED_COPY_PRESERVES_DATA")
        finally:
            settings.db_pg_name, settings.db_pg_user, settings.db_pg_password = saved
            engine.dispose()
        proof["status"] = "REAL_POSTGRES_VERIFIED"
    except Exception as error:
        proof["failure"] = str(error) if type(error) is RuntimeError else type(error).__name__
    finally:
        for kind, identity in reversed(objects):
            try:
                assert_owner(kind, identity)
                if kind == "container":
                    docker(["stop", "--time", "10", identity], timeout=30)
                docker([kind, "rm", identity])
                proof["cleanup"][kind] = "OWNED_RESOURCE_REMOVED"
            except Exception:
                proof["cleanup"][kind] = "NOT_VERIFIED_NO_UNKNOWN_RESOURCE_REMOVAL"
        private.cleanup()
        proof["temporaryPrivateDirectoryRemoved"] = not folder.exists()
        (out / "result.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
        print(
            json.dumps(
                {
                    "status": proof["status"],
                    "checks": len(proof["checks"]),
                    "failure": proof.get("failure"),
                    "evidence": str(out),
                }
            )
        )
    return 0 if proof["status"] == "REAL_POSTGRES_VERIFIED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
