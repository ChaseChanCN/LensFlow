"""Adapt actual Compose JSON to the existing V2 policy, without persisting secrets."""

from pathlib import Path

from .common import ROOT, Refused, path_under
from .verify_runtime_config import audit


def normalize(config):
    if not isinstance(config, dict) or set(config.get("services", {})) != {
        "api",
        "db",
        "proxy",
        "migrate",
    }:
        raise Refused("COMPOSE_SERVICE_SET_INVALID")
    output = {**config, "services": {}}
    for name, original in config["services"].items():
        service = dict(original)
        if service.get("privileged") is False:
            service.pop("privileged")
        networks = service.get("networks")
        if isinstance(networks, dict):
            allowed_networks = ["isolated", "edge"] if name == "proxy" else ["isolated"]
            if set(networks) != set(allowed_networks):
                raise Refused("UNEXPECTED_COMPOSE_NETWORK")
            service["networks"] = allowed_networks
        volumes = []
        for mount in service.get("volumes", []):
            if not isinstance(mount, dict):
                raise Refused("ACTUAL_COMPOSE_VOLUME_OBJECT_REQUIRED")
            if mount.get("type") == "volume":
                if mount.get("source") not in {"pgdata", "media", "thumbnail_cache"}:
                    raise Refused("UNEXPECTED_NAMED_VOLUME")
                source = mount["source"]
            elif mount.get("type") == "bind":
                source = Path(mount.get("source", ""))
                expected = {
                    ROOT / "deploy/staging-v2/init-db.sh": "./init-db.sh",
                    ROOT / "deploy/staging-v2/proxy/nginx.conf": "./proxy/nginx.conf",
                }
                for approved in expected:
                    path_under(ROOT, approved.relative_to(ROOT).as_posix())
                if (
                    not source.is_absolute()
                    or source.resolve() not in {p.resolve() for p in expected}
                    or not mount.get("read_only")
                ):
                    raise Refused("HOST_BIND_OUTSIDE_APPROVED_CONFIG")
                source = next(
                    v for p, v in expected.items() if p.resolve() == source.resolve()
                )
            else:
                raise Refused("UNSUPPORTED_COMPOSE_MOUNT")
            volumes.append(
                str(source)
                + ":"
                + mount["target"]
                + (":ro" if mount.get("read_only") else "")
            )
        service["volumes"] = volumes
        ports = []
        for item in service.get("ports", []):
            if (
                not isinstance(item, dict)
                or item.get("host_ip") != "127.0.0.1"
                or item.get("protocol", "tcp") != "tcp"
            ):
                raise Refused("LOOPBACK_TCP_PORT_REQUIRED")
            ports.append(f"127.0.0.1:{item['published']}:{item['target']}")
        if ports:
            service["ports"] = ports
        for item in service.get("tmpfs", []):
            if (
                not isinstance(item, str)
                or "noexec" not in item
                or "nosuid" not in item
                or "size=" not in item
            ):
                raise Refused("BOUNDED_TMPFS_FLAGS_REQUIRED")
        output["services"][name] = service
    return output


def check(config, image_id, source):
    import yaml

    declared = yaml.safe_load(
        (ROOT / "deploy/staging-v2/compose.staging.yml").read_text()
    )
    normalized = normalize(config)
    result = audit(normalized)
    for name in ("api", "migrate"):
        service = normalized["services"][name]
        if (
            service["image"] != image_id
            or service["environment"]["LENSFLOW_SOURCE_SHA256"] != source
        ):
            raise Refused("COMPOSE_IMAGE_SOURCE_MISMATCH")
        if set(service["environment"]) != set(
            declared["services"][name]["environment"]
        ):
            raise Refused("UNREVIEWED_COMPOSE_ENVIRONMENT")
    db = normalized["services"]["db"]
    if set(db["environment"]) != set(declared["services"]["db"]["environment"]):
        raise Refused("UNREVIEWED_POSTGRES_ENVIRONMENT")
    if db.get("command") != declared["services"]["db"]["command"]:
        raise Refused("POSTGRES_COMMAND_CHANGED")
    return {
        **result,
        "status": "COMPOSE_RESOLVED_JSON_POLICY_PASSED",
        "actualComposeParser": False,
        "sourceSHA256": source,
        "apiImageId": image_id,
        "environmentNames": sorted(normalized["services"]["api"]["environment"]),
        "notVerified": [
            "runtime permissions and volume initialization",
            "shared-server resource capacity",
        ],
    }
