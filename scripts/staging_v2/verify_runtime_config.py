"""Audit resolved Compose JSON/YAML without writing its environment to evidence."""

import re

from .common import Refused

PINS = {
    "db": "postgres:16-alpine@sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36",
    "proxy": "nginx:stable-alpine@sha256:47928bf67eb62a1863cb08d9ecb52d3e704304ba614eaee17884204677702951",
}


def audit(config):
    services = config.get("services", {})
    if set(services) != {"api", "db", "proxy", "migrate"}:
        raise Refused("SERVICE_SET_INVALID")
    for name, s in services.items():
        budget = {
            "api": (256, 0.5, 64),
            "migrate": (256, 0.5, 64),
            "db": (160, 0.5, 64),
            "proxy": (32, 0.25, 32),
        }[name]
        memory = lambda v: (
            int(str(v)[:-1]) * 1048576 if str(v).endswith("m") else int(v)
        )
        if (
            memory(s.get("mem_limit", 0)) != budget[0] * 1048576
            or memory(s.get("memswap_limit", 0)) != budget[0] * 1048576
            or float(s.get("cpus", 0)) != budget[1]
            or s.get("pids_limit") != budget[2]
            or s.get("restart") != "no"
            or s.get("read_only") is not True
            or s.get("cap_drop") != ["ALL"]
            or s.get("security_opt") != ["no-new-privileges:true"]
            or s.get("user") != ("70:70" if name == "db" else "10001:10001")
            or s.get("pull_policy") != "never"
            or s.get("platform") != "linux/amd64"
        ):
            raise Refused("RUNTIME_LIMIT_OR_HARDENING_MISMATCH")
        if any(
            k in s
            for k in (
                "build",
                "privileged",
                "network_mode",
                "pid",
                "devices",
                "cap_add",
            )
        ):
            raise Refused("HOST_OR_BUILD_ACCESS_REFUSED")
        if s.get("logging") != {
            "driver": "json-file",
            "options": {"max-size": "2m", "max-file": "2"},
        }:
            raise Refused("LOG_ROTATION_REQUIRED")
        if name != "migrate" and s.get("healthcheck", {}).get("interval") != "30s":
            raise Refused("BOUNDED_HEALTHCHECK_REQUIRED")
        image = s.get("image", "")
        if name in PINS and image != PINS[name]:
            raise Refused("BASE_IMAGE_NOT_PINNED")
        if name in {"api", "migrate"} and not re.fullmatch(
            r"(?:sha256:[a-f0-9]{64}|[a-z0-9./:_-]+@sha256:[a-f0-9]{64})", image
        ):
            raise Refused("IMMUTABLE_API_IMAGE_REQUIRED")
        if name != "proxy" and s.get("ports"):
            raise Refused("UNEXPECTED_PORT_PUBLICATION")
        mounts = {
            "api": [
                "media:/srv/lensflow/media",
                "thumbnail_cache:/srv/lensflow/media.lensflow-cache",
            ],
            "migrate": [
                "media:/srv/lensflow/media",
                "thumbnail_cache:/srv/lensflow/media.lensflow-cache",
            ],
            "db": [
                "pgdata:/var/lib/postgresql/data",
                "./init-db.sh:/docker-entrypoint-initdb.d/10-s1.sh:ro",
            ],
            "proxy": ["./proxy/nginx.conf:/etc/nginx/nginx.conf:ro"],
        }
        if s.get("volumes") != mounts[name] or s.get("networks") != (
            ["isolated", "edge"] if name == "proxy" else ["isolated"]
        ):
            raise Refused("VOLUME_OR_NETWORK_ESCAPE")
    proxy_ports = services["proxy"].get("ports", [])
    if (
        len(proxy_ports) != 1
        or not isinstance(proxy_ports[0], str)
        or not re.fullmatch(r"127\.0\.0\.1:([1-9][0-9]{3,4}):8080", proxy_ports[0])
    ):
        raise Refused("LOOPBACK_PORT_REQUIRED")
    port = int(proxy_ports[0].split(":")[1])
    if not 1024 <= port <= 65535 or port == 3306:
        raise Refused("PORT_OUT_OF_SCOPE")
    for name in ("api", "migrate"):
        env = services[name].get("environment", {})
        namespace = env.get("S1_NAMESPACE", "")
        if (
            not re.fullmatch(r"lensflow_s1_[a-f0-9]{16}", namespace)
            or namespace == "lensflow_s1_7559cb5ce249331c"
            or env.get("DB_PG_NAME") != namespace + "_app"
            or env.get("DB_PG_USER") != namespace + "_app"
            or env.get("DB_PG_HOST") != "db"
            or not re.fullmatch(
                r"s1-owned:[a-f0-9]{64}", env.get("S1_OWNER_MARKER", "")
            )
            or not re.fullmatch(r"[a-f0-9]{64}", env.get("LENSFLOW_SOURCE_SHA256", ""))
        ):
            raise Refused("NEW_DATABASE_NAMESPACE_REQUIRED")
        if any(
            env.get(k) != v
            for k, v in {
                "APP_ENV": "staging",
                "APP_DEBUG": "false",
                "DB_POOL_SIZE": "2",
                "DB_MAX_OVERFLOW": "0",
                "S1_WORKERS": "1",
                "SMS_ENABLED": "false",
                "WECHAT_AUTH_ENABLED": "false",
                "NOTIFICATIONS_ENABLED": "false",
                "AUTH_LEGACY_PASSWORD_ENABLED": "false",
                "CORS_ORIGINS": "",
                "OBS_AK": "",
                "OBS_SK": "",
                "OBS_BUCKET": "",
                "WECHAT_APP_SECRET": "",
            }.items()
        ):
            raise Refused("EXTERNAL_CHANNEL_OR_POOL_MISMATCH")
    if services["api"]["environment"] != services["migrate"]["environment"]:
        raise Refused("MIGRATION_ENVIRONMENT_MISMATCH")
    if config.get("networks", {}).get("isolated", {}).get("internal") is not True:
        raise Refused("INTERNAL_DATABASE_NETWORK_REQUIRED")
    return {
        "status": "VERIFIED_STATIC_COMPOSE_POLICY",
        "steadyStateCapsMiB": 448,
        "connectionPool": {"size": 2, "maxOverflow": 0, "maximumPerWorker": 2},
        "migrationOverlapsApiAllowed": False,
        "deploymentAuthorized": False,
        "resolvedValuesPersisted": False,
        "port": port,
        "notVerified": [
            "Docker Compose parser",
            "runtime limits",
            "PG UID/volume initialization",
        ],
    }
