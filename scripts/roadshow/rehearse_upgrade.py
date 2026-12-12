"""Exact new operator snapshot/restore/migration logic in a NEW local PG16.

Uses only the frozen Roadshow API and existing PG image. No proxy/full S1 stack,
external provider, SSH or existing database. All rows are explicitly synthetic.
"""

import base64
import json
import secrets
import subprocess
import tempfile
import time
import zlib
from pathlib import Path

from scripts.roadshow.launch_approved import ROOT, remote_source
from scripts.roadshow.verify_postgres import DOCKER, PG

NS = "lensflow_s1_de6826c95049bd23"
DATABASE = NS + "_app"
ADMIN = NS + "_admin"
API = "lensflow-roadshow:589647a432244b48bb89761b57e09271dd2756ad44ef6b7d38b92f2566ea8420"


def main():
    nonce = secrets.token_hex(8)
    prefix = "lf_roadshow_rehearsal_" + nonce
    label = "org.lensflow.roadshow.rehearsal=" + nonce
    names = {key: prefix + "_" + key for key in ("pg", "net", "data")}
    made = set()
    proof = {"status": "NOT_VERIFIED", "remoteUsed": False, "providerCalls": 0,
             "resources": names, "checks": [], "cleanup": {}}
    out = ROOT / "docs/handoff/roadshow-evidence/deployment-01"
    packed = base64.b64encode(zlib.compress(remote_source("execute").encode())).decode()
    code = "REMOTE_PACKED=" + repr(packed) + "\n" + r'''
import ast,base64,json,sys,zlib
from sqlalchemy import create_engine,text
from app.core.database import engine
from alembic import command
from alembic.config import Config
phase=sys.argv[1]
source=zlib.decompress(base64.b64decode(REMOTE_PACKED)).decode()
operator={'__name__':'local_exact_operator_rehearsal'}
exec(compile(source,'approved_roadshow_operator','exec'),operator)
def query_json(cid,database,sql):
    private=create_engine(engine.url.set(database=database),hide_parameters=True)
    try:
        with private.connect() as connection:
            connection.execute(text('BEGIN READ ONLY'))
            connection.execute(text("SET LOCAL statement_timeout='15000ms'"))
            return connection.execute(text(sql)).scalar_one()
    finally:
        private.dispose()
operator['query_json']=query_json
if phase=='seed':
    command.upgrade(Config('/app/backend/alembic.ini'),'e1a3b5c7d989')
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO users(id,name,role,is_active) VALUES(4,'Synthetic platform','admin',true),(5,'Synthetic preserved customer','client',true),(10,'Synthetic photographer','photographer',true)"))
        connection.execute(text("INSERT INTO bookings(id,client_id,shoot_type,contact_info,status) VALUES(2,5,'synthetic','synthetic only','pending')"))
        connection.execute(text("INSERT INTO orders(id,booking_id,client_id,photographer_id,status) VALUES(2,2,5,10,'CONFIRMED')"))
        connection.execute(text("INSERT INTO phone_identities(phone,user_id,verified_at) VALUES('+8613800138000',5,CURRENT_TIMESTAMP)"))
        connection.execute(text("INSERT INTO wechat_identities(appid,openid_digest,user_id,created_at,consented_at,consent_version) VALUES('wx0123456789abcdef',:digest,5,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP,'synthetic')"),{'digest':'b'*64})
        connection.execute(text("INSERT INTO revoked_access_tokens(token_digest,user_id,expires_at,revoked_at) VALUES(:digest,5,CURRENT_TIMESTAMP+interval '1 day',CURRENT_TIMESTAMP)"),{'digest':'a'*64})
if phase=='migrate':
    tree=ast.parse(source)
    function=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='execute_stage')
    assignment=next(n for n in ast.walk(function) if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='migration' for t in n.targets))
    exact_migration=eval(compile(ast.Expression(assignment.value),'exact_approved_migration','eval'),operator)
    exec(compile(exact_migration,'exact_approved_migration','exec'),{'__name__':'__main__'})
snapshot=operator['database_snapshot']('synthetic-local',engine.url.database)
with engine.connect() as connection:
    revision=connection.scalar(text('SELECT version_num FROM alembic_version'))
engine.dispose()
print('ROADSHOW_REHEARSAL_RESULT '+json.dumps({'revision':revision,'snapshot':snapshot}))
'''

    def run(args, *, data=None, timeout=90):
        result = subprocess.run(DOCKER + args, input=data, capture_output=True, timeout=timeout)
        if result.returncode:
            proof["error"] = result.stderr.decode(errors="replace")[-2000:]
            raise RuntimeError("LOCAL_EXACT_REHEARSAL_FAILED")
        return result.stdout

    def owned(key):
        args = ["inspect", names[key]] if key == "pg" else ["volume" if key == "data" else "network", "inspect", names[key]]
        row = json.loads(run(args))[0]
        labels = row["Config"]["Labels"] if key == "pg" else row["Labels"]
        assert labels.get("org.lensflow.roadshow.rehearsal") == nonce

    try:
        run(["image", "inspect", PG, API])
        run(["network", "create", "--internal", "--label", label, names["net"]]); made.add("net")
        run(["volume", "create", "--label", label, names["data"]]); made.add("data")
        with tempfile.TemporaryDirectory(prefix=prefix) as temporary:
            folder = Path(temporary)
            admin_password, app_password = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            env = folder / "private.env"
            values = {"POSTGRES_USER": ADMIN, "POSTGRES_DB": DATABASE, "POSTGRES_PASSWORD": admin_password,
                      "DB_TYPE": "postgresql", "DB_PG_HOST": names["pg"], "DB_PG_DRIVER": "psycopg2",
                      "DB_PG_USER": DATABASE, "DB_PG_PASSWORD": app_password, "DB_PG_NAME": DATABASE,
                      "APP_ENV": "test", "APP_DEBUG": "false", "JWT_SECRET_KEY": secrets.token_hex(48),
                      "SMS_ENABLED": "false", "WECHAT_AUTH_ENABLED": "false", "BARK_DEVICE_KEY": "",
                      "WECHAT_WORK_WEBHOOK_URL": "", "STORAGE_LOCAL_PATH": "/tmp/uploads"}
            env.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")
            run(["create", "--pull=never", "--name", names["pg"], "--label", label,
                 "--network", names["net"], "--env-file", str(env),
                 "--mount", f"type=volume,source={names['data']},destination=/var/lib/postgresql/data",
                 "--memory", "384m", "--cpus", "0.5", "--pids-limit", "64", PG,
                 "postgres", "-c", "max_connections=30", "-c", "shared_buffers=32MB"]); made.add("pg")
            run(["start", names["pg"]])
            for attempt in range(100):
                ready = subprocess.run(DOCKER + ["exec", names["pg"], "pg_isready", "-U", ADMIN], capture_output=True, timeout=5)
                if ready.returncode == 0:
                    break
                time.sleep(.2)
            else:
                raise RuntimeError("OWNED_PG_NOT_READY")
            bootstrap = f'CREATE ROLE "{DATABASE}" LOGIN PASSWORD \'{app_password}\'; ALTER DATABASE "{DATABASE}" OWNER TO "{DATABASE}";'
            run(["exec", "-i", names["pg"], "psql", "-X", "-q", "-U", ADMIN, "-d", DATABASE, "-v", "ON_ERROR_STOP=1"], data=bootstrap.encode())

            def api(phase, database=DATABASE):
                raw = run(["run", "--rm", "-i", "--pull=never", "--network", names["net"], "--label", label,
                           "--env-file", str(env), "-e", "DB_PG_NAME=" + database, "--read-only",
                           "--tmpfs", "/tmp:rw,nosuid,size=96m,uid=10001,gid=10001",
                           "--memory", "512m", "--cpus", "0.7", "--pids-limit", "96", "--cap-drop", "ALL",
                           "--security-opt", "no-new-privileges", "--entrypoint", "python", API, "-", phase], data=code.encode(), timeout=120)
                frames = [line for line in raw.decode().splitlines() if line.startswith("ROADSHOW_REHEARSAL_RESULT ")]
                assert len(frames) == 1
                return json.loads(frames[0].split(" ", 1)[1])

            original = api("seed")
            assert original["revision"] == "e1a3b5c7d989"
            proof["checks"].append("Exact operator snapshot on actual e1 data, including existing revocations")
            backup = run(["exec", names["pg"], "pg_dump", "-U", ADMIN, "-d", DATABASE,
                          "--format=custom", "--no-owner", "--no-acl"])
            assert 0 < len(backup) < 128 * 1024**2
            listing = run(["exec", "-i", names["pg"], "pg_restore", "--list"], data=backup)
            assert all(table in listing for table in (b"phone_identities", b"wechat_identities", b"revoked_access_tokens"))
            recovery = "roadshow_local_restore"
            run(["exec", names["pg"], "createdb", "-U", ADMIN, "--owner=" + DATABASE, "--template=template0", recovery])
            run(["exec", "-i", names["pg"], "pg_restore", "-U", ADMIN, "-d", recovery,
                 "--role=" + DATABASE, "--no-owner", "--no-acl", "--single-transaction", "--exit-on-error"], data=backup)
            restored = api("snapshot", recovery)
            assert original["snapshot"]["tables"] == restored["snapshot"]["tables"]
            context = {"__name__": "local_comparison"}
            exec(compile(remote_source("execute"), "exact_operator", "exec"), context)
            for kind in ("columns", "indexes", "constraints"):
                assert context["schema_signature"](original["snapshot"][kind], kind == "constraints") == context["schema_signature"](restored["snapshot"][kind], kind == "constraints")
            proof["checks"].append("Actual custom pg_dump/restore, exact operator schema/row comparison")
            migrated = api("migrate")
            assert migrated["revision"] == "f2b4c6d8e090"
            proof["checks"].append("Exact approved migration string runs as non-superuser application role in frozen API image")
            for table, summary in original["snapshot"]["tables"].items():
                assert migrated["snapshot"]["tables"][table] == summary
            for kind in ("columns", "indexes", "constraints"):
                assert context["schema_signature"](original["snapshot"][kind], kind == "constraints") <= context["schema_signature"](migrated["snapshot"][kind], kind == "constraints")
            proof["checks"].append("All old rows/schema/phone/WeChat/revocations remain, only nullable tenant additions")
            assert set(migrated["snapshot"]["tables"]) - set(original["snapshot"]["tables"]) == {"companies", "company_memberships", "company_reviews"}
            assert all(migrated["snapshot"]["tables"][key]["count"] == 0 for key in ("companies", "company_memberships", "company_reviews"))
            proof["checks"].append("No company seeding or automatic historical assignment")
            proof["backupBytes"] = len(backup)
            proof["status"] = "EXACT_NEW_OPERATOR_REAL_PG_REHEARSED"
    finally:
        for key in ("pg", "data", "net"):
            if key in made:
                owned(key)
                run(["rm", "-f", names[key]] if key == "pg" else ["volume" if key == "data" else "network", "rm", names[key]])
                proof["cleanup"][key] = True
        (out / ("local-rehearsal-" + nonce + ".json")).write_text(json.dumps(proof, indent=2), encoding="utf-8")
    print(json.dumps({"status": proof["status"], "checks": len(proof["checks"]), "cleanup": proof["cleanup"]}))


if __name__ == "__main__":
    main()
