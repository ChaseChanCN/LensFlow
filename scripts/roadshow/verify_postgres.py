"""Additive tenant migration rehearsal in a NEW local PG16, never an existing DB.

Uses the installed PG image and previous API image only as a Python runtime,
mounting the current backend read-only. Does not build/deploy the S1 stack.
"""

import json
import secrets
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCKER = [r"C:\Program Files\Docker\Docker\resources\bin\docker.exe", "--host", "npipe:////./pipe/dockerDesktopLinuxEngine"]
PG = "sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36"
RUNTIME = "sha256:370d25e9d9011025f351c499f517187e63bded0b72874941c8dab5b1cb29f420"

CODE = r'''
import hashlib,json,sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta
from sqlalchemy import text,inspect
from sqlalchemy.exc import IntegrityError
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from app.core.database import engine,SessionLocal
from app.core.security import create_access_token
from app.models.company import Company,CompanyMembership
from app.models.user import User
from app.schemas.company import ReviewCompany
from app.services.companies import review_company
from app.core.exceptions import ConflictException
from app.main import app
phase=sys.argv[1]
config=Config('/workspace/alembic.ini')
checks=[]
def check(value,label):
    assert value,label
    checks.append(label)
def snapshot(conn):
    return {table:[tuple(str(v) for v in row) for row in conn.execute(text(sql))] for table,sql in {
      'users':'SELECT id,email,password_hash,name,role,phone,is_active,created_at,updated_at FROM users ORDER BY id',
      'booking':'SELECT id,client_id,photographer_id,shoot_type,contact_info,status,created_at,updated_at FROM bookings ORDER BY id',
      'identity':'SELECT phone,user_id,verified_at FROM phone_identities ORDER BY phone',
      'wechat':'SELECT * FROM wechat_identities ORDER BY appid,openid_digest',
      'revoked':'SELECT * FROM revoked_access_tokens ORDER BY token_digest',
    }.items()}
if phase=='migration':
    command.upgrade(config,'e1a3b5c7d989')
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users(id,name,role,is_active) VALUES(4,'synthetic platform','admin',true),(5,'synthetic preserved customer','client',true),(10,'founder A','photographer',true),(11,'founder B','photographer',true)"))
        conn.execute(text("INSERT INTO bookings(id,client_id,shoot_type,contact_info,status) VALUES(2,5,'historical','synthetic only','pending')"))
        conn.execute(text("INSERT INTO orders(id,booking_id,client_id,photographer_id,status) VALUES(2,2,5,10,'CONFIRMED')"))
        conn.execute(text("INSERT INTO phone_identities(phone,user_id,verified_at) VALUES('+8613800138000',5,CURRENT_TIMESTAMP)"))
        conn.execute(text("INSERT INTO wechat_identities(appid,openid_digest,user_id,created_at,consented_at,consent_version) VALUES('wx0123456789abcdef',:digest,5,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP,'test-only')"),{'digest':'b'*64})
        conn.execute(text("INSERT INTO revoked_access_tokens(token_digest,user_id,expires_at,revoked_at) VALUES(:digest,5,CURRENT_TIMESTAMP+interval '1 day',CURRENT_TIMESTAMP)"),{'digest':'a'*64})
        before=snapshot(conn)
    command.upgrade(config,'head')
    with engine.connect() as conn:
        check(snapshot(conn)==before,'Historical User5/Booking2, phone/WeChat identities and revocation bytes unchanged')
        check(conn.scalar(text('SELECT company_id FROM bookings WHERE id=2')) is None,'Historical booking tenant remains NULL')
        check(conn.scalar(text('SELECT company_id FROM orders WHERE id=2')) is None,'Historical order tenant remains NULL')
        check(conn.scalar(text('SELECT version_num FROM alembic_version'))=='f2b4c6d8e090','Real Alembic e1 to f2 migration')
        check(conn.scalar(text('SHOW server_version')).startswith('16.'),'Actual PostgreSQL16')
    indexes=inspect(engine).get_indexes('company_memberships')
    check(any(i['name']=='uq_membership_live_user' and i['unique'] for i in indexes),'Real partial unique live membership index')
    with SessionLocal() as db:
        a=Company(name='Tenant A',normalized_name='tenant a',founder_user_id=10,status='pending')
        b=Company(name='Tenant B',normalized_name='tenant b',founder_user_id=11,status='approved')
        db.add_all([a,b]);db.flush()
        db.add_all([CompanyMembership(company_id=a.id,user_id=10,role='company_admin',status='pending',is_bookable=False),CompanyMembership(company_id=b.id,user_id=11,role='company_admin',status='active',is_bookable=False)])
        db.commit();aid,bid=a.id,b.id
    def approve(_):
        with SessionLocal() as db:
            try:
                review_company(db,db.get(User,4),aid,ReviewCompany(status='approved',expected_status='pending'))
                return 'approved'
            except ConflictException:
                db.rollback();return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(approve,range(2)))
    check(sorted(results)==['approved','conflict'],'Concurrent platform approval commits once')
    with SessionLocal() as db:
        check(db.query(CompanyMembership).filter_by(company_id=aid,status='active',role='company_admin').count()==1,'Founder activated atomically')
        db.add(CompanyMembership(company_id=bid,user_id=10,role='staff',status='pending',is_bookable=False))
        try:
            db.commit();raise AssertionError('Live membership uniqueness missing')
        except IntegrityError:
            db.rollback();checks.append('Concurrent-compatible one live membership enforced by PostgreSQL')
    with TestClient(app) as client:
        ah={'Authorization':'Bearer '+create_access_token('10')}
        ch={'Authorization':'Bearer '+create_access_token('5')}
        check(client.get('/api/v1/bookings/2',headers=ch).status_code==200,'Preserved customer still reads historical booking')
        check(client.get('/api/v1/bookings/2',headers=ah).status_code==403,'Company admin cannot claim unassigned historical booking')
        check(client.post('/api/v1/bookings',headers=ch,json={'company_id':aid,'shoot_type':'portrait','contact_info':'synthetic'}).status_code==201,'Real PostgreSQL company booking HTTP write')
        check(client.get('/api/v1/platform/companies',headers=ah).status_code==403,'Company admin does not inherit platform role')
    try:
        command.downgrade(config,'e1a3b5c7d989')
        raise AssertionError('Populated tenant downgrade permitted')
    except RuntimeError as error:
        check('Company data exists' in str(error),'Unsafe populated downgrade rejected')
else:
    with engine.connect() as conn:
        check(conn.scalar(text('SELECT version_num FROM alembic_version'))=='f2b4c6d8e090','Migration survives PG restart')
        check(conn.scalar(text('SELECT count(*) FROM company_memberships WHERE status=\'active\''))==2,'Memberships survive PG restart')
        check(conn.scalar(text('SELECT count(*) FROM revoked_access_tokens'))==1,'Existing revocation survives PG restart')
engine.dispose()
print('ROADSHOW_PG_RESULT '+json.dumps({'phase':phase,'checks':checks}))
'''


def main():
    nonce = secrets.token_hex(8)
    prefix = "lf_roadshow_" + nonce
    label = "org.lensflow.roadshow.local=" + nonce
    names = {kind: prefix + "_" + kind for kind in ("pg", "net", "data")}
    report = {"status": "NOT_VERIFIED", "remoteUsed": False, "realProviderCalls": 0,
              "pgImage": PG, "runtimeImage": RUNTIME, "currentSourceReadOnlyMount": True,
              "resources": names, "phases": [], "cleanup": {}}
    out = ROOT / "docs/handoff/roadshow-evidence"
    out.mkdir(parents=True, exist_ok=True)
    made = set()

    def run(args, *, data=None, timeout=90):
        result = subprocess.run(DOCKER + args, input=data, capture_output=True, timeout=timeout)
        if result.returncode:
            # No command/env/password in evidence. Migration stderr has no credentials.
            report["error"] = result.stderr.decode(errors="replace")[-2500:]
            raise RuntimeError("OWNED_LOCAL_PG_OPERATION_FAILED")
        return result.stdout.decode()

    def owned(kind):
        command = ["inspect", names[kind]] if kind == "pg" else ["network" if kind == "net" else "volume", "inspect", names[kind]]
        metadata = json.loads(run(command))[0]
        labels = metadata.get("Config", {}).get("Labels", {}) if kind == "pg" else metadata.get("Labels", {})
        if labels.get("org.lensflow.roadshow.local") != nonce:
            raise RuntimeError("LOCAL_RESOURCE_OWNERSHIP_CHANGED")

    try:
        run(["image", "inspect", PG, RUNTIME])
        run(["network", "create", "--internal", "--label", label, names["net"]]); made.add("net")
        run(["volume", "create", "--label", label, names["data"]]); made.add("data")
        with tempfile.TemporaryDirectory(prefix=prefix) as temporary:
            env = Path(temporary) / "private.env"
            secret = secrets.token_urlsafe(32)
            values = {"POSTGRES_USER": "roadshow", "POSTGRES_DB": "roadshow", "POSTGRES_PASSWORD": secret,
                      "DB_TYPE": "postgresql", "DB_PG_HOST": names["pg"], "DB_PG_DRIVER": "psycopg2",
                      "DB_PG_USER": "roadshow", "DB_PG_PASSWORD": secret, "DB_PG_NAME": "roadshow",
                      "APP_ENV": "test", "APP_DEBUG": "false", "JWT_SECRET_KEY": secrets.token_hex(48),
                      "SMS_ENABLED": "false", "WECHAT_AUTH_ENABLED": "false", "BARK_DEVICE_KEY": "",
                      "WECHAT_WORK_WEBHOOK_URL": "", "STORAGE_LOCAL_PATH": "/tmp/uploads",
                      "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "/workspace"}
            env.write_text("".join(f"{key}={value}\n" for key, value in values.items()), encoding="utf-8")
            run(["create", "--pull=never", "--name", names["pg"], "--label", label,
                 "--network", names["net"], "--env-file", str(env),
                 "--mount", f"type=volume,source={names['data']},destination=/var/lib/postgresql/data",
                 "--memory", "384m", "--cpus", "0.5", "--pids-limit", "64", PG,
                 "postgres", "-c", "max_connections=30", "-c", "shared_buffers=32MB"]); made.add("pg")
            run(["start", names["pg"]])

            def ready():
                deadline = time.monotonic() + 40
                while time.monotonic() < deadline:
                    result = subprocess.run(DOCKER + ["exec", names["pg"], "pg_isready", "-U", "roadshow"], capture_output=True, timeout=5)
                    if result.returncode == 0:
                        return
                    time.sleep(.3)
                raise RuntimeError("OWNED_PG_NOT_READY")

            ready()
            for phase in ("migration", "after-restart"):
                if phase == "after-restart":
                    owned("pg"); run(["restart", names["pg"]]); ready()
                output = run(["run", "--rm", "-i", "--pull=never", "--label", label, "--network", names["net"],
                              "--env-file", str(env), "--read-only", "--tmpfs", "/tmp:rw,nosuid,size=96m,uid=10001,gid=10001",
                              "--mount", f"type=bind,source={ROOT / 'backend'},destination=/workspace,readonly",
                              "--workdir", "/workspace", "--memory", "512m", "--cpus", "0.7", "--pids-limit", "96",
                              "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--entrypoint", "python", RUNTIME,
                              "-", phase], data=CODE.encode(), timeout=120)
                frame = [line for line in output.splitlines() if line.startswith("ROADSHOW_PG_RESULT ")]
                if len(frame) != 1:
                    report["error"] = "PG_RESULT_FRAME_MISSING"
                    raise RuntimeError("PG_RESULT_FRAME_MISSING")
                report["phases"].append(json.loads(frame[0].split(" ", 1)[1]))
            report["status"] = "REAL_POSTGRES_VERIFIED"
    finally:
        for kind in ("pg", "data", "net"):
            if kind in made:
                owned(kind)
                run(["rm", "-f", names[kind]] if kind == "pg" else ["volume" if kind == "data" else "network", "rm", names[kind]])
                report["cleanup"][kind] = True
        (out / f"postgres-{nonce}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        if report["status"] == "REAL_POSTGRES_VERIFIED":
            (out / "postgres-migration.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"status": report["status"], "checks": sum(len(p["checks"]) for p in report["phases"]), "cleanup": report["cleanup"]}))


if __name__ == "__main__":
    main()
