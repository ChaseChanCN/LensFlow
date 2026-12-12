"""Quiesced source f2->f3 transition after a fresh, retained PG restore rehearsal.

Importing performs no I/O. A fresh caller freezes this module and every supplied
helper, plan and evidence hash. No SSH, image build, Compose change, provider
call, credential creation, password reset, provenance rewrite or DB rollback.
The successful result intentionally leaves the old API STOPPED for a separate
approved API replacement. Never invoke the old source-only rehearsal main().
"""

import hashlib
import json
import os
import re
import stat
import subprocess
import textwrap
import time
from datetime import UTC, datetime
from pathlib import Path

SOURCE_DB = "lensflow_s1_de6826c95049bd23_app"
SOURCE_SHA = "0727129dfe1b0f6d3e44506bc23aa4ccf4aec56b0c7af0b9065ff15fdd493d93"
IMAGE = "sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0"
SHA = re.compile(r"[a-f0-9]{64}")


def require(value, code):
    if not value:
        raise RuntimeError(code)


def utc(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.tzinfo is not None and parsed.utcoffset().total_seconds() == 0, "LIVE_ABSOLUTE_UTC_REQUIRED")
    return parsed


def validate_plan(plan, pg, proof_module):
    require(isinstance(plan, dict), "LIVE_PLAN_REQUIRED")
    p = plan["pg"]
    target = pg.Plan(**p["pgPlan"])
    target.validate()
    require(p["imageID"] == target.image_id == IMAGE and p["sourceSHA256"] == target.source_sha256 == SOURCE_SHA,
            "LIVE_FROZEN_IMAGE_OR_SOURCE_CHANGED")
    require(p["nonce"] == target.restore_database.removeprefix("lf_cr_restore_")
            and re.fullmatch(r"[a-f0-9]{16}", p["nonce"]), "LIVE_FRESH_RESTORE_NAMESPACE")
    require(target.source_database == target.app_role == SOURCE_DB
            and p["adminRole"] == "lensflow_s1_de6826c95049bd23_admin"
            and target.restore_database != plan["cloneGate"]["database"], "LIVE_DATABASE_SCOPE_CHANGED")
    release = Path(target.private_release_root)
    require(re.fullmatch(r"cloud-[a-f0-9]{12}-[a-f0-9]{8}", p["directory"])
            and release == Path("/opt/lensflow-staging-v3/releases") / p["directory"]
            and Path(target.backup_path) == release / "private-backup" / ("pg-" + p["nonce"]) / "source.dump",
            "LIVE_PRIVATE_BACKUP_SCOPE_CHANGED")
    require(SHA.fullmatch(plan["operatorSHA256"]), "LIVE_OPERATOR_SHA_REQUIRED")
    require(isinstance(plan.get("phoneProofSource"), str) and 0 < len(plan["phoneProofSource"].encode()) <= 65536
            and hashlib.sha256(plan["phoneProofSource"].encode()).hexdigest() == plan.get("phoneProofSourceSHA256"),
            "LIVE_PHONE_PROOF_SOURCE_CHANGED")
    try:
        compile(plan["phoneProofSource"], "frozen-phone-proof", "exec")
    except SyntaxError:
        raise RuntimeError("LIVE_PHONE_PROOF_SOURCE_INVALID") from None
    proof_module.validate_proof(plan["proof"])
    gate = plan["cloneGate"]
    require(set(gate) == {"resultRaw", "eventRaw", "resultSHA256", "eventSHA256", "database", "comment",
                          "userID", "phoneSHA256", "sourceSHA256"}, "LIVE_CLONE_GATE_FIELDS")
    require(re.fullmatch(r"lf_cr_restore_[a-f0-9]{16}", gate["database"])
            and re.fullmatch(r"lensflow-cloud-release:[a-f0-9]{32}", gate["comment"])
            and gate["sourceSHA256"] == SOURCE_SHA and gate["userID"] == plan["proof"]["userID"]
            and type(gate["userID"]) is int and gate["phoneSHA256"] == plan["proof"]["phoneSHA256"],
            "LIVE_CLONE_GATE_IDENTITY_CHANGED")
    for key, digest_key in (("resultRaw", "resultSHA256"), ("eventRaw", "eventSHA256")):
        require(isinstance(gate[key], str) and len(gate[key].encode()) <= 16384
                and hashlib.sha256(gate[key].encode()).hexdigest() == gate[digest_key], "LIVE_CLONE_GATE_SHA_MISMATCH")
    result, event = json.loads(gate["resultRaw"]), json.loads(gate["eventRaw"])
    require(result.get("status") == "OWNED_COPY_ADMIN_REQUEST_LAYER_VERIFIED"
            and result.get("connectionClosed") is True and result.get("sourcePromoted") is False
            and result.get("sourceMigrated") is False and result.get("servicesReplaced") is False,
            "LIVE_CLONE_GATE_NOT_VERIFIED")
    require(event.get("operation") == "authenticate" and event.get("result", {}).get("ok") is True,
            "LIVE_CLONE_AUTH_EVENT_MISSING")
    auth = event["result"]["data"]
    require(auth.get("database") == gate["database"] and auth.get("source") == SOURCE_SHA
            and auth.get("user_id") == auth.get("me_user_id") == gate["userID"] and auth.get("role") == "admin"
            and auth.get("phone_trusted") is True and auth.get("originalServicesVerified") is True
            and auth.get("temporaryEnvRemoved") is True, "LIVE_CLONE_AUTH_IDENTITY_OR_CLEANUP")
    expected = {"password_login_status": 200, "me_status": 200, "platform_companies_status": 200,
                "company_members_status": 403, "orders_list_status": 200, "order_detail_status": 403,
                "logout_status": 200, "old_token_status": 401, "relogin_status": 200, "relogin_logout_status": 200}
    require(all(type(auth.get(k)) is int and auth[k] == v for k, v in expected.items()), "LIVE_CLONE_AUTH_SEQUENCE_INCOMPLETE")
    require(600 <= (utc(plan["expiresAt"]) - datetime.now(UTC)).total_seconds() <= 14400,
            "LIVE_OPERATION_WINDOW_INSUFFICIENT")
    return target


def _private_folder(plan, target):
    release = Path(target.private_release_root)
    require(release.resolve() == release and release.is_dir() and release.stat().st_uid == 0
            and stat.S_IMODE(release.stat().st_mode) == 0o700, "LIVE_RELEASE_NOT_PRIVATE")
    parent = release / "private-backup"
    require(parent.resolve() == parent and parent.is_dir() and parent.stat().st_uid == 0
            and stat.S_IMODE(parent.stat().st_mode) == 0o700, "LIVE_BACKUP_PARENT_UNTRUSTED")
    folder = Path(target.backup_path).parent
    require(not folder.exists() and not folder.is_symlink(), "LIVE_BACKUP_NAMESPACE_CONFLICT")
    folder.mkdir(mode=0o700)
    return folder


def _admit_remote(plan, guard):
    p = plan["pg"]
    guard.host_guard(p["hostGuard"])
    network = guard.run(guard.DOCKER + ["network", "inspect", "--format",
        '{{.Id}}\n{{.Internal}}\n{{index .Labels "lensflow.s1.owner"}}\n{{index .Labels "com.docker.compose.project"}}',
        p["isolatedNetwork"]]).splitlines()
    require(network == [p["isolatedNetworkID"], "true", p["resourceOwner"], "lensflow_s1_de6826c95049bd23"],
            "LIVE_INTERNAL_NETWORK_CHANGED")
    image = guard.run(guard.DOCKER + ["image", "inspect", "--format",
        '{{.Id}}\n{{index .Config.Labels "org.lensflow.source.sha256"}}\n{{index .Config.Labels "org.lensflow.operator.sha256"}}', p["imageID"]]).splitlines()
    require(image == [IMAGE, SOURCE_SHA, plan["operatorSHA256"]], "LIVE_IMAGE_OR_OPERATOR_CHANGED")


def source_ddl_permissions_sql():
    """Read only booleans/counts; a --no-owner restore cannot prove source DDL rights."""
    targets = ("FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
               "WHERE n.nspname='public' AND c.relkind IN ('r','p') "
               "AND c.relname IN ('company_memberships','phone_identities','sms_challenges')")
    return (
        "/* lf:source-ddl-permissions */ SELECT json_build_object("
        "'database',current_database(),'role',current_user,"
        "'canCreateInPublic',has_schema_privilege(current_user,'public','CREATE'),"
        "'existingAlterTableCount',(SELECT count(*) " + targets + "),"
        "'canAlterExistingTables',COALESCE((SELECT bool_and(pg_has_role(current_user,c.relowner,'USAGE')) "
        + targets + "),FALSE),"
        "'canReferenceUsersID',has_column_privilege(current_user,'public.users','id','REFERENCES'))"
    )


def require_source_ddl_permissions(value):
    require(isinstance(value, dict) and value.get("database") == SOURCE_DB
            and value.get("role") == SOURCE_DB
            and value.get("canCreateInPublic") is True
            and type(value.get("existingAlterTableCount")) is int and value["existingAlterTableCount"] == 3
            and value.get("canAlterExistingTables") is True
            and value.get("canReferenceUsersID") is True,
            "LIVE_SOURCE_DDL_PRIVILEGES_NOT_VERIFIED")


def _remove_owned(path, identity):
    if identity is None:
        return
    current = path.lstat()
    require(not path.is_symlink() and stat.S_ISREG(current.st_mode)
            and (current.st_dev, current.st_ino) == identity, "LIVE_ENV_OWNERSHIP_CHANGED_NO_DELETE")
    path.unlink()


def _stop_owned_helper(name, plan, guard):
    cid = guard.run(guard.DOCKER + ["ps", "-aq", "--no-trunc", "--filter", "name=^/" + name + "$"], timeout=5)
    if not cid:
        return
    require(re.fullmatch(r"[a-f0-9]{64}", cid), "LIVE_HELPER_AMBIGUOUS")
    labels = guard.run(guard.DOCKER + ["inspect", "--format",
        '{{.Image}}\n{{index .Config.Labels "lensflow.cloud.live-step"}}', cid], timeout=5).splitlines()
    require(labels == [IMAGE, plan["pg"]["nonce"]], "LIVE_UNKNOWN_HELPER_NOT_STOPPED")
    guard.run(guard.DOCKER + ["stop", "--time", "2", cid], timeout=6)
    end = time.monotonic() + 5
    while time.monotonic() < end:
        if not guard.run(guard.DOCKER + ["ps", "-aq", "--filter", "name=^/" + name + "$"], timeout=2):
            return
        time.sleep(0.2)
    raise RuntimeError("LIVE_HELPER_NOT_REMOVED")


def _oneoff(plan, io, guard, action, database, code):
    require(action in {"copy-migrate", "password-compare", "source-migrate", "admin-grant"}, "LIVE_ACTION_NOT_ALLOWED")
    allowed = {io.pg_plan.source_database, io.pg_plan.restore_database}
    require(database in allowed and (utc(plan["expiresAt"]) - datetime.now(UTC)).total_seconds() >= 160,
            "LIVE_ONEOFF_TARGET_OR_DEADLINE")
    name = "lf_cr_live_" + plan["pg"]["nonce"] + "_" + action
    require(not guard.run(guard.DOCKER + ["ps", "-aq", "--filter", "name=^/" + name + "$"]), "LIVE_HELPER_NAME_CONFLICT")
    environment = {**io.db_environment, "DB_PG_NAME": database, "APP_ENV": "staging", "APP_DEBUG": "false",
        "LENSFLOW_SOURCE_SHA256": SOURCE_SHA, "SMS_ENABLED": "false", "WECHAT_AUTH_ENABLED": "false",
        "EMAIL_ENABLED": "false", "NOTIFICATIONS_ENABLED": "false", "SMS_ACCESS_KEY_ID": "",
        "SMS_ACCESS_KEY_SECRET": "", "SMS_SECURITY_TOKEN": "", "WECHAT_APP_SECRET": "",
        "EMAIL_SMTP_PASSWORD": "", "EMAIL_SMTP_USERNAME": "", "AUTH_LEGACY_PASSWORD_ENABLED": "false",
        "STAGING_SYNTHETIC_LOGIN_ENABLED": "false", "PYTHONDONTWRITEBYTECODE": "1",
        "PGOPTIONS": "-c statement_timeout=60000 -c lock_timeout=3000"}
    path = Path(io.pg_plan.backup_path).parent / (action + ".env")
    identity = None
    try:
        with path.open("x", encoding="utf-8") as stream:
            metadata = os.fstat(stream.fileno())
            identity = (metadata.st_dev, metadata.st_ino)
            os.chmod(path, 0o600)
            for key, value in environment.items():
                require(isinstance(value, str) and not any(c in value for c in "\r\n\0"), "LIVE_ENV_INVALID")
                stream.write(key + "=" + value + "\n")
        environment = None
        bootstrap = ("import json,re,logging,signal\nfrom datetime import UTC,datetime\n"
            "logging.disable(logging.CRITICAL)\n"
            "remaining=(datetime.fromisoformat(" + repr(plan["expiresAt"]) + ")-datetime.now(UTC)).total_seconds()\n"
            "assert remaining>0\nsignal.setitimer(signal.ITIMER_REAL,min(110,remaining))\n"
            "try:\n" + textwrap.indent(code, " ")
            + "\nexcept Exception as e:\n code=str(e) if type(e) is RuntimeError and re.fullmatch(r'[A-Z0-9_]{1,80}',str(e)) else 'LIVE_CHILD_OPERATION_FAILED'\n print('LIVE_STEP '+json.dumps({'errorCode':code}),flush=True)\n")
        try:
            result = subprocess.run(guard.DOCKER + ["run", "--rm", "--pull=never", "--no-healthcheck",
                "--name", name, "--label", "lensflow.cloud.live-step=" + plan["pg"]["nonce"],
                "--network", plan["pg"]["isolatedNetwork"], "--read-only", "--memory", "512m", "--cpus", "1",
                "--pids-limit", "64", "--env-file", str(path), "--entrypoint", "python", IMAGE, "-c", bootstrap],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=False)
        finally:
            _stop_owned_helper(name, plan, guard)
        require(result.returncode == 0 and len(result.stdout) <= 16384, "LIVE_ONEOFF_FAILED")
        frames = [line[len(b"LIVE_STEP "):] for line in result.stdout.splitlines() if line.startswith(b"LIVE_STEP ")]
        require(len(frames) == 1, "LIVE_ONEOFF_RECEIPT_MISSING")
        value = json.loads(frames[0])
        if "errorCode" in value:
            require(re.fullmatch(r"[A-Z0-9_]{1,80}", value["errorCode"]), "LIVE_CHILD_ERROR_FORMAT")
            raise RuntimeError(value["errorCode"])
        return value
    finally:
        _remove_owned(path, identity)
        environment = None


def _migration_code(target, *, source=False):
    expected = {"database": target.source_database if source else target.restore_database,
                "role": target.app_role, "source": SOURCE_SHA, "image": IMAGE}
    if not source:
        expected["comment"] = target.database_comment
    return ("p=" + repr(expected) + "\n"
        "from sqlalchemy import create_engine,text\nfrom sqlalchemy.pool import NullPool\n"
        "from alembic import command\nfrom alembic.config import Config\n"
        "from scripts.staging_v2.runtime import verify_source\nverify_source(p['source'])\n"
        "from app.core.config import settings\nfrom app.services.schema_readiness import schema_ready\n"
        "assert settings.app_env=='staging' and settings.db_pg_name==p['database'] and settings.db_pg_user==p['role']\n"
        "engine=create_engine(settings.sync_database_url,poolclass=NullPool,hide_parameters=True)\n"
        "with engine.connect() as c:\n"
        " identity=c.execute(text(\"SELECT current_database(),current_user,shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()\")).one()\n"
        " assert identity[0]==p['database'] and identity[1]==p['role']\n"
        + (" assert identity[2]==p['comment']\n" if not source else "")
        + " assert c.scalar(text('SELECT pg_try_advisory_lock(1179866950,3)')) is True\n"
        " before=c.scalar(text('SELECT version_num FROM alembic_version'));assert before=='f2b4c6d8e090'\n c.commit()\n"
        " cfg=Config('/app/backend/alembic.ini');cfg.set_main_option('script_location','/app/backend/alembic')\n"
        " command.upgrade(cfg,'f3c4a7b9d10e')\n"
        " after=c.scalar(text('SELECT version_num FROM alembic_version'));assert after=='f3c4a7b9d10e'\n"
        " ready=schema_ready(engine);assert ready is True\n"
        "print('LIVE_STEP '+json.dumps({'database':p['database'],'role':p['role'],'source_sha256':p['source'],'image_id':p['image'],'before_revision':before,'after_revision':after,'schema_ready':ready}))\nengine.dispose()\n")


def _password_compare_code(plan):
    gate = plan["cloneGate"]
    bound = {"database": gate["database"], "comment": gate["comment"], "userID": gate["userID"], "phoneSHA256": gate["phoneSHA256"]}
    return ("p=" + repr(bound) + "\n"
        "import hmac,hashlib\nfrom sqlalchemy import create_engine,text\nfrom sqlalchemy.engine import make_url\nfrom sqlalchemy.pool import NullPool\n"
        "from app.core.config import settings\nfrom scripts.staging_v2.runtime import verify_source\nverify_source(" + repr(SOURCE_SHA) + ")\n"
        "assert settings.db_pg_name==" + repr(SOURCE_DB) + "\n"
        "def capture(database,role,revision,comment=None):\n"
        " engine=create_engine(make_url(settings.sync_database_url).set(database=database),poolclass=NullPool,hide_parameters=True)\n"
        " with engine.connect() as c:\n"
        "  c.execute(text('SET TRANSACTION READ ONLY'));c.execute(text(\"SET LOCAL statement_timeout='5s'\"))\n"
        "  identity=c.execute(text(\"SELECT current_database(),current_user,shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()\")).one()\n"
        "  assert identity[0]==database and identity[1]==" + repr(SOURCE_DB) + " and (comment is None or identity[2]==comment)\n"
        "  assert c.scalar(text('SELECT version_num FROM alembic_version'))==revision\n"
        "  row=c.execute(text('SELECT u.password_hash,u.phone,p.phone,u.role,u.is_active FROM users u JOIN phone_identities p ON p.user_id=u.id WHERE u.id=:uid'),{'uid':p['userID']}).one()\n"
        "  assert row[3]==role and row[4] is True and row[1]==row[2] and hashlib.sha256(row[2].encode()).hexdigest()==p['phoneSHA256']\n"
        " engine.dispose();return row[0]\n"
        "a=capture(" + repr(SOURCE_DB) + ",'client','f2b4c6d8e090')\n"
        "b=capture(p['database'],'admin','f3c4a7b9d10e',p['comment'])\n"
        "assert isinstance(a,str) and isinstance(b,str) and hmac.compare_digest(a,b)\na=b=None\n"
        "print('LIVE_STEP '+json.dumps({'passwordMatchesVerifiedCopy':True,'userID':p['userID']}))\n")


def _grant_code(plan, proof_source):
    return ("import sys,types,hashlib,importlib.util\n"
        "P=types.ModuleType('lf_live_proof');sys.modules[P.__name__]=P\nexec(" + repr(proof_source) + ",P.__dict__)\n"
        "proof=" + repr(plan["proof"]) + "\n"
        "from scripts.staging_v2.runtime import verify_source\nverify_source(" + repr(SOURCE_SHA) + ")\n"
        "from app.core.database import SessionLocal\nfrom app.models.sms_auth import PhoneIdentity\n"
        "path='/app/backend/operators/create_admin.py'\nassert hashlib.sha256(open(path,'rb').read()).hexdigest()==" + repr(plan["operatorSHA256"]) + "\n"
        "spec=importlib.util.spec_from_file_location('lf_verified_cli',path);op=importlib.util.module_from_spec(spec);spec.loader.exec_module(op)\n"
        "with SessionLocal() as db:\n"
        " receipt=P.validate_and_record(db,proof,expected_database=" + repr(SOURCE_DB) + ",source_writes_quiesced=True)\n"
        " identity=db.query(PhoneIdentity).filter_by(user_id=proof['userID']).one()\n"
        " user=op.provision_admin(db,op.AdminInput(phone=identity.phone))\n"
        " assert user.id==proof['userID'] and user.role=='admin'\n"
        "print('LIVE_STEP '+json.dumps({'administratorPrepared':True,'userID':proof['userID'],'proofSHA256':proof['proofSHA256'],'provenanceUnchanged':True,'passwordUnchanged':True}))\n")


def prepare_and_migrate(plan, guard, pg, runner, proof_module):
    """Return a coarse stop-state receipt; caller alone replaces the API afterward.

    The caller must catch no exception by automatically resuming the old API.
    All failures after sourceMigrationAttempted leave it stopped for forward repair.
    """
    io = before = initial_catalog = None
    source_attempted = False
    report = {"status": "NOT_VERIFIED", "sourceMigrationAttempted": False, "sourceF3": False,
              "adminPrepared": False, "oldApiQuiesced": False, "servicesReplaced": False, "providerCalls": 0}
    try:
        target = validate_plan(plan, pg, proof_module)
        for code in (_password_compare_code(plan), _migration_code(target), _migration_code(target, source=True),
                     _grant_code(plan, plan["phoneProofSource"])):
            compile(code, "frozen-live-oneoff", "exec")
        _admit_remote(plan, guard)
        _private_folder(plan, target)
        runner.GUARD, runner.PG = guard, pg

        class QuiescedIO(runner.RealIO):
            def resume_api(self):
                # Existing create_owned_restore calls this hook. The live
                # transition keeps the exact old API stopped until replacement.
                require(self.source_writes_quiesced(), "LIVE_QUIESCENCE_LOST")

            def migrate_frozen_image(self, image_id, source_sha256, overrides):
                require(image_id == IMAGE and source_sha256 == SOURCE_SHA
                        and overrides["DB_PG_NAME"] == self.pg_plan.restore_database, "LIVE_COPY_TARGET_CHANGED")
                value = _oneoff(plan, self, guard, "copy-migrate", self.pg_plan.restore_database,
                                _migration_code(self.pg_plan))
                self.stages["migration"] = value
                return value

        io = QuiescedIO(plan["pg"], target)
        initial_catalog = io.query_json(target.source_database, pg.catalog_sql())
        pg.validate_catalog(initial_catalog, target, target.source_database, pg.F2)
        # Restoring --no-owner assigns copy tables to app_role. Check the real
        # source's ownership/inherited ownership and CREATE/REFERENCES rights
        # before stopping its API or entering a source-migration attempt.
        require_source_ddl_permissions(io.query_json(target.source_database, source_ddl_permissions_sql()))
        report["sourceDDLPrivilegesVerified"] = True
        io.capture_private_connection()
        io.stop_api()
        require(io.source_writes_quiesced(), "LIVE_OLD_API_NOT_STOPPED")
        before = pg.capture(io, target, target.source_database, pg.F2)
        matched = _oneoff(plan, io, guard, "password-compare", target.source_database, _password_compare_code(plan))
        require(matched == {"passwordMatchesVerifiedCopy": True, "userID": plan["proof"]["userID"]},
                "LIVE_PASSWORD_DIFFERS_FROM_VERIFIED_COPY")
        rehearsal = pg.rehearse(target, io, schema_only=True)
        require(rehearsal.get("status") == "SCHEMA_RESTORE_VERIFIED_ADMIN_ACCESS_NOT_VERIFIED"
                and rehearsal.get("source_migrated") is False, "LIVE_FRESH_RESTORE_NOT_VERIFIED")
        report.update(backup=rehearsal["backup"], restoreDatabase=target.restore_database,
                      freshRestoreVerified=True, originalTableCount=rehearsal.get("original_table_count"),
                      foreignKeysChecked=rehearsal.get("foreign_keys_checked"))
        require(io.source_writes_quiesced(), "LIVE_QUIESCENCE_LOST")
        stable = pg.capture(io, target, target.source_database, pg.F2)
        pg.compare_restored(before, stable)
        # From this point an uncertain command may have committed DDL. Never
        # auto-start the old Auth image, even if the child produces no receipt.
        source_attempted = True
        report["sourceMigrationAttempted"] = True
        migrated = _oneoff(plan, io, guard, "source-migrate", target.source_database,
                           _migration_code(target, source=True))
        require(migrated.get("database") == target.source_database and migrated.get("before_revision") == pg.F2
                and migrated.get("role") == target.app_role and migrated.get("source_sha256") == SOURCE_SHA
                and migrated.get("image_id") == IMAGE and migrated.get("after_revision") == pg.F3
                and migrated.get("schema_ready") is True,
                "LIVE_SOURCE_MIGRATION_RECEIPT_INVALID")
        report["sourceF3"] = True
        projection = {}
        for column in before.catalog["columns"]:
            projection.setdefault(column["table_name"], []).append(column["column_name"])
        after = pg.capture(io, target, target.source_database, pg.F3, projection=projection)
        pg.compare_migrated(before, after, io.query_json(target.source_database, pg.f3_features_sql()), require_admin=False)
        require(io.source_writes_quiesced(), "LIVE_OLD_API_RESTARTED_BEFORE_GRANT")
        # Root supplies this module's frozen source instead of importing a new
        # product dependency or modifying the image source manifest.
        proof_source = plan["phoneProofSource"]
        require(hashlib.sha256(proof_source.encode()).hexdigest() == plan["phoneProofSourceSHA256"], "LIVE_PHONE_PROOF_SOURCE_CHANGED")
        admin = _oneoff(plan, io, guard, "admin-grant", target.source_database, _grant_code(plan, proof_source))
        require(admin.get("administratorPrepared") is True and admin.get("userID") == plan["proof"]["userID"]
                and admin.get("proofSHA256") == plan["proof"]["proofSHA256"]
                and admin.get("provenanceUnchanged") is True and admin.get("passwordUnchanged") is True,
                "LIVE_ADMIN_GRANT_NOT_VERIFIED")
        require(io.source_writes_quiesced(), "LIVE_OLD_API_QUIESCENCE_LOST_AFTER_GRANT")
        report.update(status="SOURCE_F3_ADMIN_PREPARED_OLD_API_QUIESCED", sourceF3=True, adminPrepared=True,
                      oldApiQuiesced=True, administratorUserID=plan["proof"]["userID"], backup=rehearsal["backup"],
                      restoreDatabase=target.restore_database, freshRestoreVerified=True,
                      cloneGateResultSHA256=plan["cloneGate"]["resultSHA256"], proofSHA256=plan["proof"]["proofSHA256"])
    except Exception as error:  # noqa: BLE001 - never expose SQL, env or private row details.
        report["reason"] = str(error) if type(error) in {RuntimeError, getattr(pg, "RehearsalError", RuntimeError)} and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
        if io is not None and io.stopped:
            if source_attempted:
                try:
                    report["oldApiQuiesced"] = bool(io.source_writes_quiesced())
                except Exception:  # noqa: BLE001 - uncertainty cannot authorize any restart.
                    report["oldApiQuiesced"] = False
                report["recoveryRequired"] = "FORWARD_REPAIR_REQUIRED_NO_OLD_AUTH_RESTART"
            else:
                try:
                    if before is not None:
                        pg.compare_restored(before, pg.capture(io, io.pg_plan, io.pg_plan.source_database, pg.F2))
                    else:
                        current = io.query_json(io.pg_plan.source_database, pg.catalog_sql())
                        require(current == initial_catalog, "LIVE_PRE_MIGRATION_SCHEMA_CHANGED")
                    runner.RealIO.resume_api(io)
                    guard.host_guard(plan["pg"]["hostGuard"])
                    report["originalApiResumed"] = True
                except Exception:  # noqa: BLE001 - preserve uncertainty, never widen recovery.
                    report["recoveryRequired"] = "ORIGINAL_API_OR_F2_BASELINE_RECHECK_REQUIRED"
    finally:
        if io is not None:
            io.db_environment = None
            report["stages"] = io.stages
        report["sourceMigrationAttempted"] = source_attempted
    return report
