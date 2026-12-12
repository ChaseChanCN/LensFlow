"""Two-worker staging HTTP, explicit owned PostgreSQL and synthetic media only."""

import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", required=True)
    args = p.parse_args()
    assert args.run.replace("-", "").isalnum()
    out = ROOT / "docs/staging/evidence" / args.run
    out.mkdir(exist_ok=False)
    local = ROOT / ".cache" / args.run
    source = local / "backend"
    source.mkdir(parents=True, exist_ok=False)
    for name in ["app", "alembic"]:
        shutil.copytree(
            ROOT / "backend" / name,
            source / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    for name in ["alembic.ini", "pyproject.toml"]:
        shutil.copy2(ROOT / "backend" / name, source / name)
    sys.path[:0] = [str(source), str(ROOT / ".cache/s1-pg-libs")]
    import httpx
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import URL
    from sqlalchemy.pool import NullPool

    owner = json.loads((ROOT / ".cache/s1/postgres/owner.json").read_text())
    assert owner["host"] == "127.0.0.1" and owner["user"] == "s1_" + owner["marker"]
    assert Path(owner["data"]).resolve() == (ROOT / ".cache/s1/postgres/data").resolve()
    admin_url = URL.create(
        "postgresql+psycopg2",
        host=owner["host"],
        port=owner["port"],
        username=owner["user"],
        password=owner["password"],
        database="postgres",
    )
    admin = create_engine(
        admin_url,
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={"options": "-c statement_timeout=60000 -c lock_timeout=5000"},
    )
    ns = "lensflow_s1_" + secrets.token_hex(8)
    name = ns + "_app"
    marker = "s1-owned:" + secrets.token_hex(32)
    password = secrets.token_hex(32)
    workspace = local / ns
    (workspace / "media").mkdir(parents=True)
    (workspace / "media.lensflow-cache").mkdir()
    (workspace / "owner.json").write_text(
        json.dumps({"namespace": ns, "marker": marker})
    )
    quote = admin.dialect.identifier_preparer.quote
    identity = None
    proc = None
    processes = []
    engine = None
    result = {"status": "FAILED", "run": args.run}
    try:
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as db:
            db.exec_driver_sql(
                f"CREATE ROLE {quote(name)} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %s",
                (password,),
            )
            db.exec_driver_sql(
                f"CREATE DATABASE {quote(name)} OWNER {quote(name)} TEMPLATE template0 ENCODING 'UTF8'"  # noqa: E501 -- keep SQL/protocol literal intact
            )
            db.exec_driver_sql(f"COMMENT ON DATABASE {quote(name)} IS %s", (marker,))
            identity = db.execute(
                text(
                    "SELECT oid,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') FROM pg_database WHERE datname=:name"  # noqa: E501 -- keep SQL/protocol literal intact
                ),
                {"name": name},
            ).one()
            assert identity[1:] == (name, marker)
        env = {
            "APP_ENV": "staging",
            "APP_DEBUG": "false",
            "DB_TYPE": "postgresql",
            "DB_PG_DRIVER": "psycopg2",
            "DB_PG_HOST": owner["host"],
            "DB_PG_PORT": str(owner["port"]),
            "DB_PG_USER": name,
            "DB_PG_NAME": name,
            "DB_PG_PASSWORD": password,
            "DB_POOL_SIZE": "2",
            "DB_MAX_OVERFLOW": "1",
            "DB_POOL_TIMEOUT_SECONDS": "5",
            "JWT_SECRET_KEY": secrets.token_hex(48),
            "SMS_ENABLED": "false",
            "WECHAT_AUTH_ENABLED": "false",
            "WECHAT_APP_SECRET": "",
            "WECHAT_AUTH_PEPPER": "",
            "BARK_DEVICE_KEY": "",
            "WECHAT_WORK_WEBHOOK_URL": "",
            "AUTH_LEGACY_PASSWORD_ENABLED": "false",
            "NOTIFICATIONS_ENABLED": "false",
            "CORS_ORIGINS": "",
            "STORAGE_TYPE": "local",
            "STORAGE_LOCAL_PATH": str(workspace / "media"),
            "S1_NAMESPACE": ns,
            "S1_OWNER_MARKER": marker,
            "S1_LOCAL_WORKSPACE": str(workspace),
            "PYTHONPATH": os.pathsep.join(
                [str(source), str(ROOT / ".cache/s1-pg-libs")]
            ),
        }
        os.environ.update(env)
        os.chdir(source)
        from alembic import command
        from alembic.config import Config
        from app.core.config import settings
        from app.core.database import SessionLocal, engine
        from app.core.security import create_access_token, hash_password
        from app.core.staging import validate_staging
        from app.models.user import User

        validate_staging(settings)
        config = Config(str(source / "alembic.ini"))
        command.upgrade(config, "head")
        with SessionLocal() as db:
            users = [
                User(
                    email=f"synthetic-{i}@test.invalid",
                    name=f"SYNTHETIC_S1_{i}",
                    role=role,
                    password_hash=hash_password(secrets.token_urlsafe(24)),
                )
                for i, role in enumerate(["photographer", "client", "client"])
            ]
            db.add_all(users)
            db.commit()
            ids = [u.id for u in users]
            headers = [
                {
                    "Authorization": "Bearer "
                    + create_access_token(str(u.id), extra={"role": u.role})
                }
                for u in users
            ]
            assert (
                db.scalar(
                    text("SELECT rolsuper FROM pg_roles WHERE rolname=current_user")
                )
                is False
            )
        log = (out / "server.log").open("w", encoding="utf-8")
        urls = []
        for _ in range(2):
            with socket.socket() as s:
                s.bind(("127.0.0.1", 0))
                port = s.getsockname()[1]
            urls.append(f"http://127.0.0.1:{port}")
            cmd = [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--workers",
                "1",
                "--no-access-log",
                "--no-proxy-headers",
                "--timeout-graceful-shutdown",
                "10",
            ]
            proc = subprocess.Popen(
                cmd,
                cwd=source,
                env={**os.environ, **env},
                stdout=log,
                stderr=subprocess.STDOUT,
                **(
                    {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
                    if os.name == "nt"
                    else {"start_new_session": True}
                ),
            )
            processes.append(proc)

        class BothProcesses:
            def __init__(self):
                self.clients = [
                    httpx.Client(
                        base_url=u, timeout=20, follow_redirects=False, trust_env=False
                    )
                    for u in urls
                ]
                self.next = 0

            def request(self, method, path, **kwargs):
                client = self.clients[self.next % 2]
                self.next += 1
                return client.request(method, path, **kwargs)

            def get(self, path, **kwargs):
                return self.request("GET", path, **kwargs)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                for client in self.clients:
                    client.close()

        with BothProcesses() as http:
            deadline = time.monotonic() + 35
            while True:
                try:
                    if all(c.get("/ready").status_code == 200 for c in http.clients):
                        break
                except httpx.TransportError:
                    pass
                if (
                    any(p.poll() is not None for p in processes)
                    or time.monotonic() > deadline
                ):
                    raise RuntimeError("S1 worker readiness failed")
                time.sleep(0.1)
            from workflow import workflow

            result = workflow(http, ids, headers)
            # New independent TCP connections exercise both workers; the domain
            # workflow itself is never automatically retried.
            from concurrent.futures import ThreadPoolExecutor

            def healthy(index):
                return httpx.get(
                    urls[index % 2] + "/health",
                    timeout=5,
                    trust_env=False,
                    headers={"Connection": "close"},
                ).status_code

            with ThreadPoolExecutor(max_workers=4) as pool:
                probes = list(pool.map(healthy, range(16)))
            assert all(x == 200 for x in probes)
            result["independentHealthConnections"] = len(probes)
            result["actualTCP"] = True
            result["workersRequested"] = 2
            result["processTopology"] = (
                "two independent one-worker FastAPI services; requests alternate, same owned PostgreSQL"  # noqa: E501 -- keep SQL/protocol literal intact
            )
            result["environment"] = "staging"
            result["database"] = {
                "engine": db.bind.dialect.name,
                "name": name,
                "oid": identity[0],
                "roleSuperuser": False,
                "revision": "c9d1e3f5a767",
            }
            # Real revocation at request time, not a delayed client-side flag.
            with SessionLocal() as db:
                user = db.get(User, ids[1])
                user.is_active = False
                db.commit()
            assert http.get("/api/v1/auth/me", headers=headers[1]).status_code == 401
            result["disabledIdentityRejected"] = True
        log.flush()
        contents = (out / "server.log").read_text(encoding="utf-8")
        observed = {
            json.loads(line)["process_id"]
            for line in contents.splitlines()
            if line.startswith("{") and "S1" not in line and '"endpoint"' in line
        }
        result["observedRequestWorkerPIDs"] = sorted(observed)
        assert len(observed) == 2, "Both independent workers must actually serve HTTP"
        assert all(
            value not in contents
            for value in [
                password,
                env["JWT_SECRET_KEY"],
                *[h["Authorization"] for h in headers],
            ]
        )
        result["logCredentialScan"] = "PASS"
        from local_backup_check import verify_backup

        backup_url = admin_url.set(database=name, username=name, password=password)
        result["backupRestore"] = verify_backup(
            admin,
            backup_url,
            ns,
            marker,
            local,
            Path("C:/Program Files/PostgreSQL/18/bin"),
        )
    except BaseException as error:
        result.update(
            {
                "status": "FAILED",
                "errorType": type(error).__name__,
                "message": str(error)
                if isinstance(error, AssertionError)
                else "S1 execution failed; review sanitized server log",
            }
        )
    finally:
        for proc in processes:
            import psutil

            try:
                owned = [
                    psutil.Process(proc.pid),
                    *psutil.Process(proc.pid).children(recursive=True),
                ]
                for child in reversed(owned):
                    try:
                        child.terminate()
                    except psutil.NoSuchProcess:
                        pass
                _, alive = psutil.wait_procs(owned, timeout=10)
                for child in alive:
                    child.kill()
                proc.wait(timeout=10)
            except psutil.NoSuchProcess:
                pass
        if processes:
            log.close()
        if engine is not None:
            from sqlalchemy.orm import close_all_sessions

            close_all_sessions()
            engine.dispose()
        if identity is not None:
            with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as db:
                actual = db.execute(
                    text(
                        "SELECT oid,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') FROM pg_database WHERE datname=:name"  # noqa: E501 -- keep SQL/protocol literal intact
                    ),
                    {"name": name},
                ).one()
                assert actual == identity, "Refuse cleanup: ownership drift"
                db.execute(
                    text(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datid=:oid AND pid<>pg_backend_pid()"  # noqa: E501 -- keep SQL/protocol literal intact
                    ),
                    {"oid": identity[0]},
                )
                db.exec_driver_sql("DROP DATABASE " + quote(name))
                db.exec_driver_sql("DROP ROLE " + quote(name))
            result["databaseCleaned"] = True
        admin.dispose()
        (out / "result.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(
        json.dumps({k: v for k, v in result.items() if k not in {"requests", "media"}})
    )
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
