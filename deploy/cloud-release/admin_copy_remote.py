"""One owned recovery copy: genuine proof + existing CLI + holder password test.

Modules/PLAN are frozen by the local driver. No source migration, providers,
source role updates or service replacement. Stdin is never logged or persisted.
"""

import hashlib
import json
import os
import re
import secrets
import signal
import stat
import subprocess
import sys
import textwrap
import time
from datetime import UTC, datetime
from pathlib import Path


def remove_owned_env(path, identity):
    if identity is None:
        return False
    metadata = path.lstat()
    if path.is_symlink() or not stat.S_ISREG(metadata.st_mode) or (metadata.st_dev, metadata.st_ino) != identity:
        raise RuntimeError("COPY_ENV_OWNERSHIP_CHANGED_NO_DELETE")
    path.unlink()
    return True


def main(plan, guard, pg_runner, proof_module, auth_source, proof_source):
    require = guard.require
    env_path = None
    env_owned = None
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(RuntimeError("COPY_GATE_EXPIRED")))
    remaining = (datetime.fromisoformat(plan["expiresAt"]) - datetime.now(UTC)).total_seconds()
    require(0 < remaining <= 3600, "COPY_GATE_EXPIRED")
    signal.setitimer(signal.ITIMER_REAL, remaining)
    try:
        guard.host_guard(plan["pg"]["hostGuard"])
        pg_runner.GUARD = guard
        # RealIO query and private DB connection helpers are reused, not a new DB layer.
        pg_runner.PG = proof_module  # Only RealIO's query/capture helpers are used here.
        target = plan["pg"]["pgPlan"]
        io = pg_runner.RealIO(plan["pg"], type("CopyPlan", (), target)())
        backup = Path(target["backup_path"])
        require(backup.is_file() and not backup.is_symlink() and backup.stat().st_uid == 0
                and backup.resolve() == backup and stat.S_IMODE(backup.parent.stat().st_mode) == 0o700
                and stat.S_IMODE(backup.stat().st_mode) == 0o600
                and guard.digest(backup) == plan["backupSHA256"], "COPY_BACKUP_CHANGED")
        identity = io.query_json(target["restore_database"],
            "SELECT json_build_object('database',current_database(),'role',current_user,'revision',(SELECT version_num FROM alembic_version),'comment',shobj_description(oid,'pg_database')) FROM pg_database WHERE datname=current_database()")
        require(identity == {"database": target["restore_database"], "role": target["app_role"],
                            "revision": "f3c4a7b9d10e", "comment": "lensflow-cloud-release:" + target["owner_marker"]},
                "OWNED_F3_COPY_REQUIRED")
        image = guard.run(guard.DOCKER + ["image", "inspect", "--format", '{{.Id}}\n{{index .Config.Labels "org.lensflow.source.sha256"}}', plan["pg"]["imageID"]]).splitlines()
        require(image == [plan["pg"]["imageID"], plan["pg"]["sourceSHA256"]], "COPY_IMAGE_CHANGED")
        network = guard.run(guard.DOCKER + ["network", "inspect", "--format", '{{.Id}}\n{{.Internal}}\n{{index .Labels "lensflow.s1.owner"}}', plan["pg"]["isolatedNetwork"]]).splitlines()
        require(network == [plan["pg"]["isolatedNetworkID"], "true", plan["pg"]["resourceOwner"]], "COPY_NETWORK_CHANGED")
        io.capture_private_connection()
        clone_key = secrets.token_urlsafe(64)
        environment = {**io.db_environment, "DB_PG_NAME": target["restore_database"],
                       "APP_ENV": "staging", "APP_DEBUG": "false", "JWT_SECRET_KEY": clone_key,
                       "AUTH_LEGACY_PASSWORD_ENABLED": "false", "STAGING_SYNTHETIC_LOGIN_ENABLED": "false",
                       "SMS_ENABLED": "false", "WECHAT_AUTH_ENABLED": "false", "EMAIL_ENABLED": "false",
                       "NOTIFICATIONS_ENABLED": "false", "PYTHONDONTWRITEBYTECODE": "1",
                       "LENSFLOW_SOURCE_SHA256": plan["pg"]["sourceSHA256"],
                       "PGOPTIONS": "-c statement_timeout=10000 -c lock_timeout=3000"}
        env_path = backup.parent / ("admin-copy-" + plan["nonce"] + ".env")
        with env_path.open("x", encoding="utf-8") as stream:
            metadata = os.fstat(stream.fileno())
            env_owned = (metadata.st_dev, metadata.st_ino)
            os.chmod(env_path, 0o600)
            for key, value in environment.items():
                require(isinstance(value, str) and not any(c in value for c in "\n\r\0"), "COPY_ENV_FORMAT")
                stream.write(key + "=" + value + "\n")
        params = {"database": target["restore_database"], "role": target["app_role"],
                  "comment": identity["comment"], "source": plan["pg"]["sourceSHA256"],
                  "user_id": plan["proof"]["userID"], "phone_sha256": plan["proof"]["phoneSHA256"],
                  "clone_jwt_sha256": hashlib.sha256(clone_key.encode()).hexdigest()}
        clone_key = environment = io.db_environment = None

        def operation(kind, body, number):
            require((datetime.fromisoformat(plan["expiresAt"]) - datetime.now(UTC)).total_seconds() >= 120, "COPY_GATE_EXPIRED")
            name = "lf_cr_auth_" + plan["nonce"] + "_" + str(number)
            require(not guard.run(guard.DOCKER + ["ps", "-aq", "--filter", "name=^/" + name + "$"]), "COPY_HELPER_NAME_CONFLICT")
            bootstrap = (
                "import sys,json,types,logging,hashlib,importlib.util,signal\nfrom datetime import UTC,datetime\n"
                "logging.disable(logging.CRITICAL)\n"
                "remaining=(datetime.fromisoformat(" + repr(plan["expiresAt"]) + ")-datetime.now(UTC)).total_seconds()\n"
                "assert remaining>0\nsignal.setitimer(signal.ITIMER_REAL,min(60,remaining))\n"
                "PARAMS=" + repr(params) + "\nPROOF=" + repr(plan["proof"]) + "\n"
            )
            if kind == "setup" and plan.get("resumePreparedCopy") is True:
                bootstrap += "P=types.ModuleType('lf_phone_proof');sys.modules[P.__name__]=P\nexec(" + repr(proof_source) + ",P.__dict__)\n"
                bootstrap += "A=types.ModuleType('lf_copy_auth');sys.modules[A.__name__]=A\nexec(" + repr(auth_source) + ",A.__dict__)\n"
                bootstrap += "result=A.resume_existing_copy(PARAMS,PROOF,P," + repr(plan["resumeReceipt"]) + ")\nprint('COPY_RESULT '+json.dumps(result))\n"
            elif kind == "setup":
                bootstrap += "P=types.ModuleType('lf_phone_proof');sys.modules[P.__name__]=P\nexec(" + repr(proof_source) + ",P.__dict__)\n"
                bootstrap += (
                    "from scripts.staging_v2.runtime import verify_source\nverify_source(PARAMS['source'])\n"
                    "from app.core.database import SessionLocal\nfrom app.models.sms_auth import PhoneIdentity\n"
                    "path='/app/backend/operators/create_admin.py'\n"
                    "assert hashlib.sha256(open(path,'rb').read()).hexdigest()==" + repr(plan["operatorSHA256"]) + "\n"
                    "spec=importlib.util.spec_from_file_location('lf_existing_admin',path);op=importlib.util.module_from_spec(spec);spec.loader.exec_module(op)\n"
                    "with SessionLocal() as db:\n"
                    " receipt=P.validate_and_record(db,PROOF,expected_database=PARAMS['database'])\n"
                    " identity=db.query(PhoneIdentity).filter_by(user_id=PARAMS['user_id']).one()\n"
                    " user=op.provision_admin(db,op.AdminInput(phone=identity.phone))\n"
                    " assert user.id==PARAMS['user_id'] and user.role=='admin'\n"
                    "print('COPY_RESULT '+json.dumps({'copyAdministratorPrepared':True,'sourcePromoted':False,'proofSHA256':PROOF['proofSHA256']}))\n"
                )
            else:
                bootstrap += "A=types.ModuleType('lf_copy_auth');sys.modules[A.__name__]=A\nexec(" + repr(auth_source) + ",A.__dict__)\n"
                bootstrap += "body=json.loads(sys.stdin.buffer.read(4097));assert set(body)=={'password'}\nresult=A.request_sequence(PARAMS,body['password']);body=None\nprint('COPY_RESULT '+json.dumps(result))\n"
            bootstrap = ("import json,re\ntry:\n" + textwrap.indent(bootstrap, " ")
                         + "\nexcept Exception as e:\n code=str(e) if type(e) is RuntimeError and re.fullmatch(r'[A-Z0-9_]{1,80}',str(e)) else 'COPY_OPERATION_FAILED'\n print('COPY_RESULT '+json.dumps({'errorCode':code}))\n")
            try:
                result = subprocess.run(guard.DOCKER + ["run", "--rm", "--pull=never", "--no-healthcheck", "--name", name,
                    "--label", "lensflow.cloud.copy-auth=" + plan["nonce"], "--network", plan["pg"]["isolatedNetwork"],
                    "--read-only", "--memory", "512m", "--cpus", "1", "--pids-limit", "64", "--env-file", str(env_path),
                    "-i", "--entrypoint", "python", plan["pg"]["imageID"], "-c", bootstrap],
                    input=json.dumps(body).encode(), capture_output=True, timeout=75, check=False)
            finally:
                body = None
                # --rm is not proof of exit on timeout. Confirm exact owned
                # name/image/nonce before stopping any remaining helper.
                remaining_id = guard.run(guard.DOCKER + ["ps", "-aq", "--no-trunc", "--filter", "name=^/" + name + "$"], timeout=5)
                if remaining_id:
                    require(re.fullmatch(r"[a-f0-9]{64}", remaining_id), "COPY_HELPER_ID_AMBIGUOUS")
                    owned = guard.run(guard.DOCKER + ["inspect", "--format", '{{.Image}}\n{{index .Config.Labels "lensflow.cloud.copy-auth"}}', remaining_id], timeout=5).splitlines()
                    require(owned == [plan["pg"]["imageID"], plan["nonce"]], "COPY_HELPER_OWNERSHIP_UNKNOWN_NO_STOP")
                    guard.run(guard.DOCKER + ["stop", "--time", "2", remaining_id], timeout=6)
                    end = time.monotonic() + 5
                    while time.monotonic() < end:
                        if not guard.run(guard.DOCKER + ["ps", "-aq", "--filter", "name=^/" + name + "$"], timeout=2):
                            break
                        time.sleep(0.2)
                    else:
                        raise RuntimeError("COPY_HELPER_NOT_REMOVED")
            require(result.returncode == 0 and len(result.stdout) <= 32768, "COPY_OPERATION_FAILED")
            frames = [line[12:] for line in result.stdout.splitlines() if line.startswith(b"COPY_RESULT ")]
            require(len(frames) == 1, "COPY_RECEIPT_MISSING")
            value = json.loads(frames[0])
            if "errorCode" in value:
                require(re.fullmatch(r"[A-Z0-9_]{1,80}", value["errorCode"]), "COPY_ERROR_FORMAT")
                raise RuntimeError(value["errorCode"])
            return value

        setup = operation("setup", {}, 0)
        calls = 0
        for _ in range(8):
            request = sys.stdin.buffer.readline(4097)
            if not request:
                break
            try:
                require(len(request) <= 4096 and request.endswith(b"\n"), "COPY_INPUT_BUDGET")
                body = json.loads(request)
                require(isinstance(body, dict), "COPY_INPUT_INVALID")
                if body == {"op": "status"}:
                    data = {"ready": True, "maskedPhone": "+86158****2836", "copy": params["database"],
                            "sourcePromoted": False, "expiresAt": plan["expiresAt"], **setup}
                else:
                    require(set(body) == {"op", "password"} and body["op"] == "authenticate"
                            and isinstance(body["password"], str) and 8 <= len(body["password"])
                            and len(body["password"].encode()) <= 72 and "\0" not in body["password"], "COPY_INPUT_INVALID")
                    calls += 1
                    require(calls <= 3, "COPY_LOGIN_ATTEMPTS_EXHAUSTED")
                    data = operation("authenticate", {"password": body["password"]}, calls)
                    # The success receipt is terminal: cleanup and original-host
                    # verification must finish before the local UI may say pass.
                    remove_owned_env(env_path, env_owned)
                    env_path = None
                    env_owned = None
                    guard.host_guard(plan["pg"]["hostGuard"])
                    data.update(originalServicesVerified=True, temporaryEnvRemoved=True)
                    signal.setitimer(signal.ITIMER_REAL, 0)
                print(json.dumps({"ok": True, "data": data}), flush=True)
                if body.get("op") == "authenticate":
                    body = request = None
                    break
            except Exception as error:  # noqa: BLE001 - never export SQL/HTTP/secret diagnostics.
                code = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else "COPY_GATE_FAILED"
                print(json.dumps({"ok": False, "code": code}), flush=True)
            finally:
                body = request = None
    except Exception as error:  # noqa: BLE001 - public error codes only.
        code = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else "COPY_SETUP_FAILED"
        print(json.dumps({"ok": False, "code": code}), flush=True)
    finally:
        if env_path is not None and env_owned is not None:
            remove_owned_env(env_path, env_owned)
        signal.setitimer(signal.ITIMER_REAL, 0)
