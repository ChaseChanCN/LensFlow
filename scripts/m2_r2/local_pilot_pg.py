"""Only the new pilot reservations, actual local PG16 and the new API image.

No S1 stack, migration, remote connection, real provider, existing DB or volume.
Private random DB password exists only in an owned temporary directory.
"""

import json
import secrets
import subprocess
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.m2_r2.build_release import PREFIX

ROOT = Path(__file__).resolve().parents[2]
PG_IMAGE = "sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36"
RELEASE = ROOT / "artifacts/m2-r2/20261102-124439-933d83ab28e1/release.json"
CODE = r'''
import json,sys
from concurrent.futures import ThreadPoolExecutor
from app.core.config import settings
from app.core.database import engine,SessionLocal
from app.core.exceptions import AppException
from app.models.sms_auth import SmsRateBucket
from app.models.wechat_auth import WechatRateBucket
from app.services.auth_pilot import reserve
settings.app_env='staging'
phase=sys.argv[1]
if phase=='first':
    SmsRateBucket.__table__.create(engine)
    WechatRateBucket.__table__.create(engine)
def attempt(channel):
    with SessionLocal() as db:
        try:
            reserve(db,channel);db.commit();return 'reserved'
        except AppException as error:
            db.rollback()
            assert error.code=='AUTH_PILOT_BUDGET_EXHAUSTED'
            return 'limited'
results={}
if phase=='first':
    for channel,limit in [('sms',4),('wechat-phone',2)]:
        with ThreadPoolExecutor(max_workers=8) as pool:
            replies=list(pool.map(attempt,[channel]*16))
        assert replies.count('reserved')==limit
        assert replies.count('limited')==16-limit
        results[channel]={'reserved':limit,'limited':16-limit}
else:
    assert attempt('sms')=='limited'
    assert attempt('wechat-phone')=='limited'
with SessionLocal() as db:
    assert db.query(SmsRateBucket).one().count==4
    assert db.query(WechatRateBucket).one().count==2
engine.dispose()
print('M2_R2_PG_RESULT '+json.dumps({
    'phase':phase,'status':'REAL_POSTGRES_PILOT_VERIFIED','results':results
}))
'''


def main():
    release = json.loads(RELEASE.read_text())
    assert release["status"] == "LOCAL_M2_R2_API_PATCH_VERIFIED"
    nonce = secrets.token_hex(8)
    prefix = "lf_m2r2_" + nonce
    label = "org.lensflow.m2r2.local-pilot=" + nonce
    names = {"network": prefix + "_net", "volume": prefix + "_data", "container": prefix + "_pg"}
    made = set()
    folder = ROOT / "docs/handoff/m2-r2-evidence" / prefix
    folder.mkdir(exist_ok=False)
    report = {"status": "NOT_VERIFIED", "remoteUsed": False, "providerCalls": 0,
              "sourceSHA256": release["sourceSHA256"], "imageID": release["imageID"],
              "resources": names, "checks": [], "cleanup": {}}

    def run(args, *, data=None, timeout=60):
        r = subprocess.run(PREFIX + args, input=data, capture_output=True,
                           timeout=timeout, check=False)
        if r.returncode:
            report["failedOperation"] = {"command": args[:4], "exitCode": r.returncode,
                                         "stderr": r.stderr.decode(errors="replace")[:2000]}
            raise RuntimeError("LOCAL_PILOT_DOCKER_OPERATION_FAILED")
        return r.stdout

    def ready():
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            r = subprocess.run(PREFIX + ["exec", names["container"], "pg_isready", "-U", "pilot"],
                               capture_output=True, timeout=5, check=False)
            if not r.returncode:
                return
            time.sleep(0.3)
        raise RuntimeError("ISOLATED_PG_NOT_READY")

    try:
        assert json.loads(run(["image", "inspect", release["imageTag"]]))[0]["Id"] == release["imageID"]
        run(["image", "inspect", PG_IMAGE])
        run(["network", "create", "--internal", "--label", label, names["network"]])
        made.add("network")
        run(["volume", "create", "--label", label, names["volume"]])
        made.add("volume")
        with tempfile.TemporaryDirectory(prefix=prefix) as private:
            env = Path(private) / "private.env"
            password = secrets.token_urlsafe(32)
            now = datetime.now(UTC)
            values = {
                "POSTGRES_USER": "pilot", "POSTGRES_DB": "pilot", "POSTGRES_PASSWORD": password,
                "APP_ENV": "test", "APP_DEBUG": "false",
                "DB_TYPE": "postgresql", "DB_PG_HOST": names["container"],
                "DB_PG_USER": "pilot", "DB_PG_NAME": "pilot", "DB_PG_PASSWORD": password,
                "DB_PG_DRIVER": "psycopg2", "SMS_ENABLED": "true", "WECHAT_AUTH_ENABLED": "true",
                "SMS_CODE_PEPPER": "s" * 64, "WECHAT_AUTH_PEPPER": "w" * 64,
                "STAGING_PROFILE": "auth-m2-r1", "STAGING_AUTH_PILOT_ID": "m2r2-" + nonce,
                "STAGING_AUTH_PILOT_STARTED_AT": (now-timedelta(minutes=1)).isoformat(),
                "STAGING_AUTH_PILOT_EXPIRES_AT": (now+timedelta(hours=1)).isoformat(),
                "STAGING_AUTH_PILOT_PHONES": "+8613800138000",
                "STAGING_AUTH_PILOT_OPENIDS": "a" * 64,
                "STAGING_AUTH_PILOT_SMS_LIMIT": "4",
                "STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT": "2",
                "STAGING_AUTH_PILOT_WECHAT_REQUEST_LIMIT": "20",
            }
            env.write_text("".join(k + "=" + v + "\n" for k, v in values.items()), encoding="utf-8")
            run(["create", "--pull=never", "--name", names["container"], "--label", label,
                 "--network", names["network"], "--env-file", str(env),
                 "--mount", "type=volume,source="+names["volume"]+",destination=/var/lib/postgresql/data",
                 "--memory", "384m", "--cpus", "0.5", "--pids-limit", "64",
                 "--log-driver", "local", "--log-opt", "max-size=1m", "--log-opt", "max-file=2",
                 PG_IMAGE, "postgres", "-c", "max_connections=30", "-c", "shared_buffers=32MB"])
            made.add("container")
            run(["start", names["container"]])
            ready()
            for phase in ["first", "after-restart"]:
                if phase == "after-restart":
                    run(["restart", names["container"]])
                    ready()
                body = run(["run", "--rm", "-i", "--pull=never", "--label", label,
                            "--name", prefix + "_client_" + phase, "--network", names["network"],
                            "--read-only", "--tmpfs", "/tmp:size=16m", "--memory", "256m",
                            "--cpus", "1", "--pids-limit", "96", "--env-file", str(env),
                            "--entrypoint", "python", release["imageTag"], "-", phase],
                           data=CODE.encode(), timeout=90)
                frames = [line[16:] for line in body.decode().splitlines()
                          if line.startswith("M2_R2_PG_RESULT ")]
                assert len(frames) == 1
                report["checks"].append(json.loads(frames[0]))
        report["temporaryCredentialsRemoved"] = not Path(private).exists()
        report["status"] = "REAL_POSTGRES_PILOT_VERIFIED"
    except (AssertionError, RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
        report["failure"] = str(error) if type(error) is RuntimeError else type(error).__name__
    finally:
        # A timed-out docker client does not imply its container stopped.
        for phase in ["first", "after-restart"]:
            name = prefix + "_client_" + phase
            try:
                ids = run(["ps", "-aq", "--filter", "name=^/"+name+"$",
                           "--filter", "label="+label]).decode().splitlines()
                assert len(ids) <= 1
                if ids:
                    row = json.loads(run(["inspect", ids[0]]))[0]
                    assert row["Name"] == "/" + name
                    assert row["Config"]["Labels"].get("org.lensflow.m2r2.local-pilot") == nonce
                    run(["rm", "-f", ids[0]])
                report["cleanup"]["client-"+phase] = "OWNED_RESOURCE_ABSENT"
            except (AssertionError, RuntimeError, OSError, ValueError, subprocess.SubprocessError):
                report["cleanup"]["client-"+phase] = "NOT_VERIFIED"
                report["status"] = "NOT_VERIFIED"
        for kind in ["container", "volume", "network"]:
            if kind not in made:
                continue
            try:
                row = json.loads(run([kind, "inspect", names[kind]]))[0]
                labels = row["Config"]["Labels"] if kind == "container" else row["Labels"]
                assert labels.get("org.lensflow.m2r2.local-pilot") == nonce
                run(["rm", "-f", names[kind]] if kind == "container"
                    else [kind, "rm", names[kind]])
                report["cleanup"][kind] = "OWNED_RESOURCE_REMOVED"
            except (AssertionError, RuntimeError, OSError, ValueError, subprocess.SubprocessError):
                report["cleanup"][kind] = "NOT_VERIFIED_NO_UNKNOWN_RESOURCE_DELETED"
                report["status"] = "NOT_VERIFIED"
        (folder / "result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps({"folder": str(folder), **report}, indent=2))
    return 0 if report["status"] == "REAL_POSTGRES_PILOT_VERIFIED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
