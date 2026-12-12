"""Exact V3 candidate policy; pure checks never run Docker or discover credentials."""

import re
from datetime import UTC, datetime
from pathlib import Path

import yaml

from scripts.staging_v2.common import ROOT, Refused, file_sha

COMPOSE = ROOT / "deploy/staging-v3/compose.local.yml"
PG = "postgres:16-alpine@sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36"
NGINX = "nginx:stable-alpine@sha256:47928bf67eb62a1863cb08d9ecb52d3e704304ba614eaee17884204677702951"
LIMITS = {
    "api": (768, 1.0, 96),
    "migrate": (768, 1.0, 96),
    "db": (512, 0.5, 96),
    "proxy": (64, 0.25, 48),
}


def memory_bytes(value):
    # Compose v5 emits decimal byte strings; earlier versions emit JSON integers.
    if type(value) not in {str, int} or not re.fullmatch(r"[0-9]{1,12}", str(value)):
        raise Refused("FINITE_MEMORY_BYTE_COUNT_REQUIRED")
    return int(value)


ENV_NAMES = {
    "S1_NAMESPACE",
    "S1_OWNER_MARKER",
    "S1_DB_PASSWORD",
    "S1_ADMIN_PASSWORD",
    "S1_JWT",
    "S1_API_IMAGE",
    "S1_PG_IMAGE",
    "S1_NGINX_IMAGE",
    "S1_HTTP_PORT",
    "LENSFLOW_SOURCE_SHA256",
    "S1_SYNTHETIC_EXPIRES_AT",
}


def expiry(value, now=None, active=True):
    try:
        deadline = datetime.fromisoformat(value)
    except (ValueError, AttributeError, TypeError):
        raise Refused("SYNTHETIC_UTC_DEADLINE_REQUIRED") from None
    if (
        not value.endswith(("Z", "+00:00"))
        or deadline.tzinfo is None
        or deadline.utcoffset().total_seconds() != 0
    ):
        raise Refused("SYNTHETIC_UTC_DEADLINE_REQUIRED")
    remaining = (deadline - (now or datetime.now(UTC))).total_seconds()
    if active and not 0 < remaining <= 4 * 3600:
        raise Refused("SYNTHETIC_WINDOW_OUT_OF_SCOPE")
    return deadline


def validate_environment(env, active=True):
    if set(env) != ENV_NAMES or any(not isinstance(v, str) for v in env.values()):
        raise Refused("EXACT_V3_ENVIRONMENT_REQUIRED")
    if not re.fullmatch(r"lensflow_s1_[0-9a-f]{16}", env["S1_NAMESPACE"]):
        raise Refused("NEW_NAMESPACE_REQUIRED")
    if not re.fullmatch(r"s1-owned:[0-9a-f]{64}", env["S1_OWNER_MARKER"]):
        raise Refused("OWNER_MARKER_REQUIRED")
    if not re.fullmatch(r"[0-9a-f]{64}", env["LENSFLOW_SOURCE_SHA256"]):
        raise Refused("SOURCE_SHA_REQUIRED")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", env["S1_API_IMAGE"]):
        raise Refused("IMMUTABLE_API_IMAGE_REQUIRED")
    for key, reference in [("S1_PG_IMAGE", PG), ("S1_NGINX_IMAGE", NGINX)]:
        if env[key] != reference and not re.fullmatch(r"sha256:[0-9a-f]{64}", env[key]):
            raise Refused("VERIFIED_BASE_IMAGE_REFERENCE_REQUIRED")
    for key, minimum in [
        ("S1_DB_PASSWORD", 64),
        ("S1_ADMIN_PASSWORD", 64),
        ("S1_JWT", 96),
    ]:
        if not re.fullmatch(r"[0-9a-f]{" + str(minimum) + r",128}", env[key]):
            raise Refused("SYNTHETIC_SECRET_FORMAT_REQUIRED")
    if len({env[k] for k in ["S1_DB_PASSWORD", "S1_ADMIN_PASSWORD", "S1_JWT"]}) != 3:
        raise Refused("DISTINCT_SYNTHETIC_SECRETS_REQUIRED")
    if (
        not re.fullmatch(r"[0-9]{4,5}", env["S1_HTTP_PORT"])
        or not 1024 <= int(env["S1_HTTP_PORT"]) <= 65535
    ):
        raise Refused("UNPRIVILEGED_LOOPBACK_PORT_REQUIRED")
    expiry(env["S1_SYNTHETIC_EXPIRES_AT"], active=active)


def declared(env):
    validate_environment(env)
    text = COMPOSE.read_text(encoding="utf-8")
    text = re.sub(r"\$\{([A-Z0-9_]+):\?[^}]*\}", lambda m: env[m[1]], text)
    return yaml.safe_load(text)


def owns(labels, env):
    if not isinstance(labels, dict) or any(
        labels.get(k) != v
        for k, v in {
            "com.docker.compose.project": env["S1_NAMESPACE"],
            "lensflow.s1.owner": env["S1_OWNER_MARKER"],
            "lensflow.v2.source": env["LENSFLOW_SOURCE_SHA256"],
            "lensflow.deploy.generation": "v3",
        }.items()
    ):
        raise Refused("V3_RESOURCE_OWNERSHIP_MISMATCH")


def check(config, env):
    """Validate actual `compose config --format json`, without persisting its secrets."""
    expected = declared(env)
    if config.get("name") != env["S1_NAMESPACE"] or set(
        config.get("services", {})
    ) != set(LIMITS):
        raise Refused("EXACT_COMPOSE_PROJECT_AND_SERVICES_REQUIRED")
    for name, (memory, cpus, pids) in LIMITS.items():
        value = config["services"][name]
        template = expected["services"][name]
        if set(value) - (set(template) | {"command", "entrypoint"}):
            raise Refused("UNREVIEWED_V3_SERVICE_FIELD")
        forbidden = {
            "build",
            "env_file",
            "privileged",
            "network_mode",
            "pid",
            "ipc",
            "devices",
            "device_cgroup_rules",
            "volumes_from",
            "extra_hosts",
            "extends",
            "develop",
            "cap_add",
        }
        if forbidden & set(value):
            raise Refused("UNAPPROVED_CONTAINER_CAPABILITY")
        for key in [
            "image",
            "user",
            "read_only",
            "pull_policy",
            "platform",
            "environment",
            "cap_drop",
            "security_opt",
            "restart",
            "command",
            "entrypoint",
        ]:
            actual = value.get(key)
            wanted = template.get(key)
            if key == "security_opt":
                actual = [v.replace(":", "=", 1) for v in actual or []]
                wanted = [v.replace(":", "=", 1) for v in wanted or []]
            if actual != wanted:
                raise Refused("EXACT_V3_SERVICE_CONFIGURATION_REQUIRED")
        if (
            memory_bytes(value.get("mem_limit")) != memory * 1024**2
            or memory_bytes(value.get("memswap_limit")) != memory * 1024**2
            or float(value.get("cpus", 0)) != cpus
            or value.get("pids_limit") != pids
        ):
            raise Refused("EXACT_V3_RESOURCE_BUDGET_REQUIRED")
        if (
            value.get("logging") != template["logging"]
            or value.get("tmpfs") != template["tmpfs"]
        ):
            raise Refused("BOUNDED_LOG_AND_TMPFS_REQUIRED")
        labels = value.get("labels", {})
        if labels != template["labels"]:
            raise Refused("EXACT_SERVICE_LABELS_REQUIRED")
        networks = value.get("networks", {})
        if set(networks) != set(template["networks"]):
            raise Refused("DEDICATED_NETWORKS_REQUIRED")
        mounts = value.get("volumes", [])
        if len(mounts) != len(template["volumes"]):
            raise Refused("EXACT_V3_MOUNTS_REQUIRED")
        for mount, wanted in zip(mounts, template["volumes"]):
            source, target, *flags = wanted.split(":")
            if mount.get("target") != target or bool(mount.get("read_only")) != (
                flags == ["ro"]
            ):
                raise Refused("V3_VOLUME_TARGET_OR_ACCESS_MISMATCH")
            if source.startswith("../"):
                approved = (COMPOSE.parent / source).resolve()
                if (
                    mount.get("type") != "bind"
                    or Path(mount.get("source", "")).resolve() != approved
                    or not approved.is_relative_to(ROOT.resolve())
                    or approved.is_symlink()
                ):
                    raise Refused("UNAPPROVED_BIND_MOUNT")
            elif mount.get("type") != "volume" or mount.get("source") != source:
                raise Refused("NEW_NAMED_VOLUME_REQUIRED")
        ports = value.get("ports", [])
        if name == "proxy":
            if (
                len(ports) != 1
                or ports[0].get("host_ip") != "127.0.0.1"
                or str(ports[0].get("published")) != env["S1_HTTP_PORT"]
                or ports[0].get("target") != 8080
                or ports[0].get("protocol", "tcp") != "tcp"
            ):
                raise Refused("EXACT_LOOPBACK_PORT_REQUIRED")
        elif ports:
            raise Refused("API_AND_POSTGRES_MUST_NOT_PUBLISH_PORTS")
    for kind in ["volumes", "networks"]:
        if set(config.get(kind, {})) != set(expected[kind]):
            raise Refused("EXACT_RESOURCE_SET_REQUIRED")
        for name, value in config[kind].items():
            if (
                value.get("external")
                or value.get("name") != f"{env['S1_NAMESPACE']}_{name}"
                or value.get("labels") != {"lensflow.s1.owner": env["S1_OWNER_MARKER"]}
            ):
                raise Refused("RESOURCE_COLLISION_OR_OWNER_MISMATCH")
            if kind == "networks" and bool(value.get("internal")) != (
                name == "isolated"
            ):
                raise Refused("POSTGRES_INTERNAL_NETWORK_REQUIRED")
    return {
        "status": "VERIFIED_V3_RESOLVED_COMPOSE",
        "namespace": env["S1_NAMESPACE"],
        "sourceSHA256": env["LENSFLOW_SOURCE_SHA256"],
        "composeSHA256": file_sha(COMPOSE),
        "steadyStateMemoryLimitMiB": 1344,
        "separateMigrationMemoryLimitMiB": 768,
        "workerCount": 1,
        "renderSlots": 1,
        "poolSize": 2,
        "maxOverflow": 0,
        "postgresMaxConnections": 20,
        "loopbackPort": int(env["S1_HTTP_PORT"]),
        "secretValuesPersisted": False,
    }
