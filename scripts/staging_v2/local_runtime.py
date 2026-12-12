"""Opt-in owned local runtime. Never contacts SSH, global services or remote engines."""

import json
import secrets
import socket
import time

from .build_release import Engine
from .common import ROOT, Refused, file_sha, write_new
from .compose_check import check


def environment(source, image):
    ns = "lensflow_s1_" + secrets.token_hex(8)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    return {
        "S1_NAMESPACE": ns,
        "S1_OWNER_MARKER": "s1-owned:" + secrets.token_hex(32),
        "S1_DB_PASSWORD": secrets.token_hex(32),
        "S1_ADMIN_PASSWORD": secrets.token_hex(32),
        "S1_JWT": secrets.token_hex(48),
        "S1_API_IMAGE": image,
        "LENSFLOW_SOURCE_SHA256": source,
        "S1_HTTP_PORT": str(port),
    }


def run(engine: Engine, source, image):
    env = environment(source, image)
    compose = [
        "compose",
        "--project-name",
        env["S1_NAMESPACE"],
        "-f",
        str(ROOT / "deploy/staging-v2/compose.staging.yml"),
    ]
    # Overlay is identical to base limits; ensure actual parser accepts both.
    compose += ["-f", str(ROOT / "deploy/staging-v2/compose.low-resource.yml")]
    version = engine.run(["compose", "version", "--short"], timeout=30)
    if version.returncode != 0:
        raise Refused("ACTUAL_COMPOSE_CLI_UNAVAILABLE")
    resolved = engine.run(
        compose + ["--profile", "tools", "config", "--format", "json"],
        env_extra=env,
        timeout=30,
    )
    if resolved.returncode != 0:
        raise Refused("ACTUAL_COMPOSE_PARSER_FAILED")
    parsed = json.loads(resolved.stdout)
    result = check(parsed, image, source)
    # New random namespace must not collide with any existing project or named volume.
    existing = engine.run(
        [
            "ps",
            "-aq",
            "--filter",
            "label=com.docker.compose.project=" + env["S1_NAMESPACE"],
        ],
        timeout=30,
    )
    if existing.returncode or existing.stdout.strip():
        raise Refused("LOCAL_NAMESPACE_ALREADY_EXISTS")
    volumes = engine.run(["volume", "ls", "--format", "{{.Name}}"], timeout=30)
    if volumes.returncode or any(
        name.startswith(env["S1_NAMESPACE"] + "_")
        for name in volumes.stdout.decode().splitlines()
    ):
        raise Refused("LOCAL_VOLUME_COLLISION")
    write_new(
        engine.out / "compose-validation.json",
        {
            **result,
            "status": "VERIFIED_COMPOSE",
            "actualComposeParser": True,
            "composeVersion": version.stdout.decode().strip(),
            "namespace": env["S1_NAMESPACE"],
            "baseSHA256": file_sha(ROOT / "deploy/staging-v2/compose.staging.yml"),
            "overlaySHA256": file_sha(
                ROOT / "deploy/staging-v2/compose.low-resource.yml"
            ),
        },
    )
    observations = []
    started = False

    def states(required):
        listed = engine.run(compose + ["ps", "-aq"], env_extra=env, timeout=30)
        if listed.returncode:
            raise Refused("OWNED_CONTAINER_LIST_FAILED")
        ids = listed.stdout.decode().split()
        result = {}
        for container in ids:
            fields = (
                "{{json .Config.Labels}}",
                "{{json .State.OOMKilled}}",
                "{{json .RestartCount}}",
                "{{json .State.Status}}",
                "{{json .State.Health.Status}}",
            )
            observed = engine.run(
                ["inspect", "--format", "\n".join(fields), container], timeout=30
            )
            if observed.returncode:
                raise Refused("OWNED_CONTAINER_STATE_FAILED")
            labels, oom, restarts, state, health = [
                json.loads(s) for s in observed.stdout.decode().splitlines()
            ]
            service = labels.get("com.docker.compose.service")
            if (
                labels.get("lensflow.s1.owner") != env["S1_OWNER_MARKER"]
                or labels.get("com.docker.compose.project") != env["S1_NAMESPACE"]
            ):
                raise Refused("LOCAL_CONTAINER_OWNERSHIP_MISMATCH")
            if oom or restarts or state != "running":
                raise Refused("LOCAL_CONTAINER_STOP_OOM_OR_RESTART")
            result[service] = health
        observations.append(result)
        write_new(
            engine.out / f"runtime-health-{len(observations):02d}.json",
            {
                "namespace": env["S1_NAMESPACE"],
                "sourceSHA256": source,
                "serviceHealth": result,
                "oomOrRestartObserved": False,
            },
        )
        return all(result.get(s) == "healthy" for s in required)

    def wait(required):
        for _ in range(12):
            if states(required):
                return
            time.sleep(5)
        raise Refused("BOUNDED_LOCAL_HEALTH_TIMEOUT")

    try:
        started = True
        pg = engine.run(
            compose + ["up", "-d", "--no-deps", "--no-build", "--pull", "never", "db"],
            env_extra=env,
            log="runtime-db.log",
        )
        if pg.returncode:
            raise Refused("LOCAL_POSTGRES_START_FAILED")
        wait(["db"])
        migration = engine.run(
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
        )
        if migration.returncode:
            raise Refused("ACTUAL_POSTGRES_MIGRATION_FAILED")
        # Migration stdout is deliberately the safe runtime projection, not a DSN.
        lines = migration.stdout.decode().splitlines()
        marker = [
            json.loads(s)
            for s in lines
            if s.startswith(('{"currentDatabaseOID"', '{"status":"VERIFIED_MIGRATION"'))
        ]
        if not marker:
            raise Refused("MIGRATION_PROOF_MISSING")
        write_new(
            engine.out / "pg-migration.json",
            {
                "status": "VERIFIED_MIGRATION",
                "namespace": env["S1_NAMESPACE"],
                "sourceSHA256": source,
                "exitCode": migration.returncode,
                "proof": marker,
                "revisionAssertedAgainstPackagedAlembicHead": True,
            },
        )
        for service, required in (
            ("api", ["db", "api"]),
            ("proxy", ["db", "api", "proxy"]),
        ):
            start = engine.run(
                compose
                + ["up", "-d", "--no-deps", "--no-build", "--pull", "never", service],
                env_extra=env,
                log="runtime-" + service + ".log",
            )
            if start.returncode:
                raise Refused("LOCAL_SERVICE_START_FAILED")
            wait(required)
        e2e = engine.run(
            compose
            + [
                "run",
                "--rm",
                "--no-deps",
                "--pull",
                "never",
                "api",
                "python",
                "-m",
                "scripts.staging_v2.container_e2e",
            ],
            env_extra=env,
            timeout=180,
        )
        if e2e.returncode:
            try:
                failure = json.loads(e2e.stdout)
                if failure.get("status") == "LOCAL_E2E_FAILED":
                    write_new(engine.out / "local-e2e-failure.json", failure)
            except (ValueError, KeyError):
                pass
            raise Refused("ACTUAL_LOCAL_BACKEND_E2E_FAILED")
        business = json.loads(e2e.stdout)
        wait(["db", "api", "proxy"])
        result = {
            "status": "VERIFIED_LOCAL_RUNTIME",
            "namespace": env["S1_NAMESPACE"],
            "sourceSHA256": source,
            "imageId": image,
            "migration": marker,
            "business": business,
            "containerObservations": observations,
            "loopbackPort": int(env["S1_HTTP_PORT"]),
            "secretValuesPersisted": False,
        }
        write_new(engine.out / "local-runtime.json", result)
        return result
    finally:
        if started:
            # Scope checked against labels before every stop; never delete volumes or other projects.
            listed = engine.run(compose + ["ps", "-aq"], env_extra=env, timeout=30)
            if listed.returncode == 0:
                owned = []
                for container in listed.stdout.decode().split():
                    labels = engine.run(
                        ["inspect", "--format", "{{json .Config.Labels}}", container],
                        timeout=30,
                    )
                    if labels.returncode == 0:
                        actual = json.loads(labels.stdout)
                        if (
                            actual.get("lensflow.s1.owner") == env["S1_OWNER_MARKER"]
                            and actual.get("com.docker.compose.project")
                            == env["S1_NAMESPACE"]
                        ):
                            owned.append(container)
                if owned:
                    stopped = engine.run(
                        ["stop", "--time", "20"] + owned,
                        log="owned-stop.log",
                        timeout=90,
                    )
                    write_new(
                        engine.out / "owned-stop.json",
                        {
                            "namespace": env["S1_NAMESPACE"],
                            "owner": env["S1_OWNER_MARKER"],
                            "exactContainerIds": owned,
                            "ownerAndProjectCheckedBeforeStop": True,
                            "exitCode": stopped.returncode,
                            "volumesDeleted": False,
                        },
                    )
