"""System Engine V1 local acceptance. Existing resources are protected; no SSH or daemon control.

Versioned fork of local_runtime; historical sealed tool remains unchanged.
"""

import argparse
import json
import secrets
import socket
import tempfile
import time

import httpx

from scripts.staging_v2.build_release import Engine, host_memory, resource_gate
from scripts.staging_v2.common import (
    ROOT,
    Refused,
    canonical,
    file_sha,
    load,
    path_under,
    write_new,
)
from scripts.staging_v2.verify_image import verify_image

from .business import run as business_run
from .policy import COMPOSE, NGINX, PG, check, owns, validate_environment
from .system_engine_adapter import Adapter, snapshot
from .system_engine_policy import KINDS, resource_id

# Fixed operator code, no payload or credential is interpolated into argv.
IDENTITY = """
import json,os
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.staging import validate_staging
from sqlalchemy import text
validate_staging(settings)
with SessionLocal() as db:
 row=db.execute(text("SELECT current_database(),current_user,pg_get_userbyid(datdba),shobj_description(oid,'pg_database'),pg_encoding_to_char(encoding),datcollate,datctype FROM pg_database WHERE datname=current_database()" )).one()
 assert tuple(row[:4])==(settings.db_pg_name,settings.db_pg_user,settings.db_pg_user,os.environ['S1_OWNER_MARKER'])
 revision=db.scalar(text('SELECT version_num FROM alembic_version'))
 active=db.scalar(text("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()"))
 print(json.dumps({'database':row[0],'user':row[1],'owner':row[2],'ownerMarkerVerified':True,'encoding':row[4],'collation':row[5],'ctype':row[6],'revision':revision,'activeDatabaseConnections':active}))
"""
SEED = """
import json,sys
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.core.staging import validate_staging
from app.models.user import User
from app.services.staging_synthetic_auth import synthetic_accounts,database_identity
from sqlalchemy import func,select
payload=json.load(sys.stdin)
owned=validate_staging(settings)
expected=synthetic_accounts(owned['namespace'])
with SessionLocal() as db:
 assert database_identity(db)==(settings.db_pg_name,settings.db_pg_user,settings.db_pg_user,payload['owner'],False)
 assert db.scalar(select(func.count()).select_from(User))==0
 assert {v['email']:v['role'] for v in payload['accounts'].values()}==expected
 for row in payload['accounts'].values():
  assert 32<=len(row['password'])<=128
  db.add(User(email=row['email'],role=row['role'],name='SYNTHETIC_S1_V3',password_hash=hash_password(row['password'])))
 db.commit()
 print(json.dumps({'status':'SEEDED_FOUR_OWNED_SYNTHETIC_ACCOUNTS','passwordsPersistedToEvidence':False}))
"""
HASH_SOURCES = """
import hashlib,json,sys
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.staging import validate_staging
from app.models.photo import Photo
from app.models.order import Order
from app.models.user import User
from app.services.storage import get_storage
from app.services.staging_synthetic_auth import synthetic_accounts,database_identity
payload=json.load(sys.stdin)
owned=validate_staging(settings)
ids=payload['photo_ids']
assert len(ids)==2 and len(set(ids))==2 and all(type(i) is int and i>0 for i in ids)
result=[]
with SessionLocal() as db:
 assert database_identity(db)==(settings.db_pg_name,settings.db_pg_user,settings.db_pg_user,payload['owner'],False)
 for photo_id in ids:
  photo=db.get(Photo,photo_id);order=db.get(Order,photo.order_id);user=db.get(User,order.photographer_id)
  assert synthetic_accounts(owned['namespace']).get(user.email)=='photographer'
  digest=hashlib.sha256();size=0
  with get_storage().open_read(photo.storage_key) as stream:
   while chunk:=stream.read(65536):
    size+=len(chunk);assert size<=2*1024*1024;digest.update(chunk)
  result.append({'photo_id':photo_id,'bytes':size,'sha256':digest.hexdigest()})
 print(json.dumps(result))
"""


def prepare(args):
    folder = path_under(ROOT, args.private_dir)
    if not args.private_dir.startswith(".agentwork/staging-deploy-v3/"):
        raise Refused("PRIVATE_RUNTIME_DIRECTORY_REQUIRED")
    folder.mkdir(parents=True, exist_ok=False)
    namespace = "lensflow_s1_" + secrets.token_hex(8)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", args.port or 0))
        port = listener.getsockname()[1]
    env = {
        "S1_NAMESPACE": namespace,
        "S1_OWNER_MARKER": "s1-owned:" + secrets.token_hex(32),
        "S1_DB_PASSWORD": secrets.token_hex(32),
        "S1_ADMIN_PASSWORD": secrets.token_hex(32),
        "S1_JWT": secrets.token_hex(48),
        "S1_API_IMAGE": args.image,
        "S1_PG_IMAGE": args.postgres_image,
        "S1_NGINX_IMAGE": args.nginx_image,
        "LENSFLOW_SOURCE_SHA256": args.source,
        "S1_HTTP_PORT": str(port),
        "S1_SYNTHETIC_EXPIRES_AT": args.expires_at,
    }
    validate_environment(env)
    accounts = {
        key: {
            "email": f"{key}.{namespace}@example.com",
            "role": "client" if key.endswith("client") else "photographer",
            "password": secrets.token_hex(24),
        }
        for key in ["photographer", "client", "other-photographer", "other-client"]
    }
    write_new(
        folder / "runtime-private.json", {"environment": env, "accounts": accounts}
    )
    scope = {
        "namespace": namespace,
        "owner": env["S1_OWNER_MARKER"],
        "sourceSHA256": args.source,
        "apiImage": args.image,
        "postgresImage": args.postgres_image,
        "nginxImage": args.nginx_image,
        "loopbackPort": port,
        "syntheticLoginExpiresAt": env["S1_SYNTHETIC_EXPIRES_AT"],
        "composeSHA256": file_sha(COMPOSE),
        "steadyMemoryMiB": 1344,
        "migrationBeforeAPI": True,
        "writes": "new exclusive PostgreSQL roles/database/three volumes/two networks; four synthetic accounts and bounded JPEG business",
        "remoteConnections": False,
        "secretsInEvidence": False,
    }
    write_new(folder / "scope.json", scope)
    return scope


def operator(engine, compose, env, program, payload=None):
    with tempfile.TemporaryFile() as stream:
        stream.write(canonical(payload or {}))
        stream.seek(0)
        result = engine.run(
            compose + ["exec", "-T", "api", "python", "-c", program],
            env_extra=env,
            data=stream,
            timeout=45,
        )
    if result.returncode:
        raise Refused("OWNED_CONTAINER_OPERATOR_FAILED")
    try:
        return json.loads(result.stdout)
    except (ValueError, UnicodeError):
        raise Refused("OWNED_OPERATOR_RESPONSE_INVALID") from None


def states(engine, compose, env):
    listed = engine.run(compose + ["ps", "-aq"], env_extra=env, timeout=20)
    if listed.returncode:
        raise Refused("OWNED_CONTAINER_LIST_FAILED")
    values = {}
    fields = [
        ".Config.Labels",
        ".Config.Image",
        ".Config.User",
        ".State.Status",
        ".State.Health.Status",
        ".State.OOMKilled",
        ".RestartCount",
        ".HostConfig.Memory",
        ".HostConfig.MemorySwap",
        ".HostConfig.NanoCpus",
        ".HostConfig.PidsLimit",
        ".HostConfig.RestartPolicy.Name",
    ]
    for cid in listed.stdout.decode().split():
        inspected = engine.run(
            [
                "inspect",
                "--format",
                "\n".join("{{json " + key + "}}" for key in fields),
                cid,
            ],
            timeout=20,
        )
        if inspected.returncode:
            raise Refused("OWNED_CONTAINER_INSPECTION_FAILED")
        row = [json.loads(line) for line in inspected.stdout.decode().splitlines()]
        owns(row[0], env)
        service = row[0].get("com.docker.compose.service")
        if service not in {"db", "api", "proxy"} or row[5] or row[6]:
            raise Refused("CONTAINER_OOM_RESTART_OR_UNEXPECTED_SERVICE")
        values[service] = dict(
            zip(
                [
                    "imageReference",
                    "user",
                    "state",
                    "health",
                    "oomKilled",
                    "restartCount",
                    "memoryLimitBytes",
                    "memorySwapLimitBytes",
                    "nanoCpus",
                    "pidsLimit",
                    "restartPolicy",
                ],
                row[1:],
            )
        )
    return values


def stop_owned(engine, compose, env):
    listed = engine.run(compose + ["ps", "-aq"], env_extra=env, timeout=20)
    if listed.returncode:
        raise Refused("OWNED_STOP_LIST_FAILED")
    ids = []
    for cid in listed.stdout.decode().split():
        checked = engine.run(
            ["inspect", "--format", "{{json .Config.Labels}}", cid], timeout=20
        )
        if checked.returncode:
            raise Refused("OWNED_STOP_INSPECTION_FAILED")
        owns(json.loads(checked.stdout), env)
        ids.append(cid)
    if (
        ids
        and engine.run(
            ["stop", "--time", "20"] + ids, log="owned-stop.log", timeout=75
        ).returncode
    ):
        raise Refused("OWNED_STOP_FAILED")
    return {
        "stoppedContainerIds": ids,
        "ownershipCheckedImmediatelyBeforeStop": True,
        "volumesDeleted": False,
    }


def execute(args):
    private = path_under(ROOT, args.private_dir)
    if not args.private_dir.startswith(".agentwork/staging-deploy-v3/"):
        raise Refused("PRIVATE_RUNTIME_DIRECTORY_REQUIRED")
    config = load(private / "runtime-private.json")
    env, accounts = config["environment"], config["accounts"]
    validate_environment(env)
    scope = load(private / "scope.json")
    if (
        scope["composeSHA256"] != file_sha(COMPOSE)
        or scope["namespace"] != env["S1_NAMESPACE"]
        or scope["apiImage"] != env["S1_API_IMAGE"]
        or scope["sourceSHA256"] != env["LENSFLOW_SOURCE_SHA256"]
        or scope["owner"] != env["S1_OWNER_MARKER"]
        or scope["postgresImage"] != env["S1_PG_IMAGE"]
        or scope["nginxImage"] != env["S1_NGINX_IMAGE"]
        or scope["loopbackPort"] != int(env["S1_HTTP_PORT"])
        or scope["syntheticLoginExpiresAt"] != env["S1_SYNTHETIC_EXPIRES_AT"]
    ):
        raise Refused("SEALED_LOCAL_SCOPE_CHANGED")
    if not args.output.startswith("artifacts/staging-deploy-v3/"):
        raise Refused("NEW_V3_OUTPUT_DIRECTORY_REQUIRED")
    out = path_under(ROOT, args.output)
    out.mkdir(parents=True, exist_ok=False)
    engine = Engine(args.docker, args.endpoint, out)
    compose = ["compose", "--project-name", env["S1_NAMESPACE"], "-f", str(COMPOSE)]
    started, accepted = False, False
    adapter = None
    requests = []
    report = {"status": "DEPLOYMENT_PARTIAL", "scope": scope, "remoteUsed": False}
    try:
        report["engine"] = engine.confirm_local_linux()
        original = snapshot(engine)
        # Local-only baseline protects every existing object; never imports this
        # auto-accept behavior into a remote approval or server resource policy.
        protected = {
            k: [resource_id(k, r) for r in original[k]["records"]] for k in KINDS
        }

        def admission():
            resource_gate(
                __import__("shutil").disk_usage(ROOT).free, host_memory()["available"]
            )

        adapter = Adapter(
            engine, env, original["engine"]["info"]["ID"], protected, admission
        )
        write_new(out / "system-engine-baseline.json", adapter.baseline)
        resource_gate(
            __import__("shutil").disk_usage(ROOT).free, host_memory()["available"]
        )
        report["image"] = verify_image(
            engine.inspect(env["S1_API_IMAGE"]), env["LENSFLOW_SOURCE_SHA256"]
        )
        for key in ["S1_PG_IMAGE", "S1_NGINX_IMAGE"]:
            item = engine.inspect(env[key])[0]
            if item.get("Os") != "linux" or item.get("Architecture") != "amd64":
                raise Refused("PINNED_BASE_PLATFORM_MISMATCH")
        parsed = engine.run(
            compose + ["--profile", "tools", "config", "--format", "json"],
            env_extra=env,
            timeout=30,
        )
        if parsed.returncode:
            raise Refused("ACTUAL_V3_COMPOSE_PARSE_FAILED")
        report["compose"] = check(json.loads(parsed.stdout), env)
        existing = engine.run(compose + ["ps", "-aq"], env_extra=env, timeout=20)
        volumes = engine.run(["volume", "ls", "--format", "{{.Name}}"], timeout=20)
        networks = engine.run(["network", "ls", "--format", "{{.Name}}"], timeout=20)
        if (
            existing.returncode
            or volumes.returncode
            or networks.returncode
            or existing.stdout.strip()
            or any(
                name.startswith(env["S1_NAMESPACE"] + "_")
                for name in (volumes.stdout + networks.stdout).decode().splitlines()
            )
        ):
            raise Refused("NEW_NAMESPACE_VOLUME_NETWORK_COLLISION")

        def checkpoint(label, required):
            for _ in range(25):
                current = states(engine, compose, env)
                if all(current.get(s, {}).get("health") == "healthy" for s in required):
                    adapter.checkpoint(label)
                    write_new(out / (label + "-containers.json"), current)
                    ids = engine.run(compose + ["ps", "-q"], env_extra=env, timeout=20)
                    stats = engine.run(
                        ["stats", "--no-stream", "--format", "{{json .}}"]
                        + ids.stdout.decode().split(),
                        timeout=30,
                    )
                    if stats.returncode == 0:
                        write_new(
                            out / (label + "-stats.json"),
                            [
                                json.loads(line)
                                for line in stats.stdout.decode().splitlines()
                            ],
                        )
                    return current
                time.sleep(2)
            raise Refused("BOUNDED_V3_HEALTH_TIMEOUT")

        started = True
        for service in ["db", "api", "proxy"]:
            if service == "api":
                migrated = engine.run(
                    compose
                    + [
                        "--profile",
                        "tools",
                        "run",
                        "--rm",
                        "--no-deps",
                        "--pull",
                        "never",
                        "migrate",
                    ],
                    env_extra=env,
                    timeout=120,
                )
                if migrated.returncode:
                    raise Refused("ACTUAL_V3_EMPTY_DATABASE_MIGRATION_FAILED")
                proof = [
                    json.loads(line)
                    for line in migrated.stdout.decode().splitlines()
                    if line.startswith(
                        ('{"currentDatabaseOID"', '{"status":"VERIFIED_MIGRATION"')
                    )
                ]
                if not proof:
                    raise Refused("MIGRATION_PROOF_REQUIRED")
                report["migration"] = proof
                adapter.checkpoint("migration")
            result = engine.run(
                compose
                + ["up", "-d", "--no-deps", "--no-build", "--pull", "never", service],
                env_extra=env,
                log=f"start-{service}.log",
                timeout=90,
            )
            if result.returncode:
                raise Refused("OWNED_V3_SERVICE_START_FAILED")
            checkpoint(
                service,
                ["db"]
                + (["api"] if service in {"api", "proxy"} else [])
                + (["proxy"] if service == "proxy" else []),
            )
        report["database"] = operator(engine, compose, env, IDENTITY)
        verified = engine.run(
            compose
            + [
                "exec",
                "-T",
                "api",
                "python",
                "-m",
                "scripts.staging_v2.runtime",
                "verify",
                "--expected-source",
                env["LENSFLOW_SOURCE_SHA256"],
            ],
            env_extra=env,
            timeout=45,
        )
        if (
            verified.returncode
            or verified.stdout.strip() != b"VERIFIED_IMAGE_SOURCE_V2"
        ):
            raise Refused("CURRENT_IMAGE_SOURCE_RUNTIME_MISMATCH")
        report["seed"] = operator(
            engine,
            compose,
            env,
            SEED,
            {"owner": env["S1_OWNER_MARKER"], "accounts": accounts},
        )

        def observe(response):
            response.read()
            requests.append(
                {
                    "method": response.request.method,
                    "route": response.request.url.path,
                    "status": response.status_code,
                    "bytes": len(response.content),
                }
            )

        with httpx.Client(
            base_url=f"http://127.0.0.1:{env['S1_HTTP_PORT']}",
            timeout=15,
            trust_env=False,
            follow_redirects=False,
            limits=httpx.Limits(max_connections=1),
            event_hooks={"response": [observe]},
        ) as client:
            report["business"] = business_run(
                client,
                accounts,
                lambda ids: operator(
                    engine,
                    compose,
                    env,
                    HASH_SOURCES,
                    {"photo_ids": ids, "owner": env["S1_OWNER_MARKER"]},
                ),
                allow_synthetic_delivery=args.allow_synthetic_delivery,
            )
        report["finalContainers"] = checkpoint("final", ["db", "api", "proxy"])
        report["finalDatabase"] = operator(engine, compose, env, IDENTITY)
        adapter.checkpoint("business-complete")
        report["systemEngineChecks"] = adapter.checks
        report["protectedResourcesPreserved"] = True
        report["status"] = "VERIFIED_LOCAL_SYSTEM_ENGINE_POSTGRES_V3_E2E"
        report["keptRunning"] = bool(args.keep_running)
        accepted = True
    except Exception as exc:  # noqa: BLE001 -- redact unknown Docker/HTTP exceptions at the evidence boundary
        report["reason"] = (
            str(exc) if isinstance(exc, Refused) else "LOCAL_V3_OPERATION_FAILED"
        )
    finally:
        report["httpObservations"] = requests
        if started and not (accepted and args.keep_running):
            try:
                report["cleanup"] = adapter.stop_owned()
                adapter.checkpoint("after-scoped-stop", cleanup=True)
                report["systemEngineChecks"] = adapter.checks
            except Refused as exc:
                report["cleanup"] = {"status": str(exc), "volumesDeleted": False}
        write_new(
            out / "commands.json",
            {"commands": engine.records, "environmentValuesPersisted": False},
        )
        write_new(out / "result.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    prep = commands.add_parser(
        "prepare", help="Create only a new private local configuration; no Docker calls"
    )
    prep.add_argument("--private-dir", required=True)
    prep.add_argument("--image", required=True)
    prep.add_argument("--source", required=True)
    prep.add_argument("--postgres-image", default=PG)
    prep.add_argument("--nginx-image", default=NGINX)
    prep.add_argument("--expires-at", required=True)
    prep.add_argument("--port", type=int)
    run = commands.add_parser("run", help="Explicitly execute this private local scope")
    run.add_argument("--private-dir", required=True)
    run.add_argument("--docker", required=True)
    run.add_argument("--endpoint", required=True)
    run.add_argument("--output", required=True)
    run.add_argument("--allow-synthetic-delivery", action="store_true")
    run.add_argument("--keep-running", action="store_true")
    args = parser.parse_args()
    result = prepare(args) if args.operation == "prepare" else execute(args)
    print(canonical(result).decode(), end="")
    return (
        0
        if args.operation == "prepare"
        or result["status"] == "VERIFIED_LOCAL_SYSTEM_ENGINE_POSTGRES_V3_E2E"
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
