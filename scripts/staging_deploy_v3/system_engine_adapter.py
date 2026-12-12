"""System Engine V1: selected metadata, immutable baseline, scoped container stop.

No SSH, build, pull, prune, service lifecycle or daemon configuration operations.
The caller supplies a bounded CLI and host admission hook for the target runtime.
"""

import json

from scripts.staging_v2.common import Refused

from . import system_engine_policy as policy
from .policy import LIMITS, owns


def selected(cli, args, fields):
    template = "\n".join("{{json " + field + "}}" for field in fields)
    result = cli.run(args + ["--format", template], timeout=20)
    if result.returncode:
        raise Refused("SYSTEM_ENGINE_SELECTED_QUERY_FAILED")
    lines = result.stdout.decode().splitlines()
    if len(lines) != len(fields):
        raise Refused("SYSTEM_ENGINE_SELECTED_QUERY_INCOMPLETE")
    return [json.loads(line) for line in lines]


def listed(cli, args):
    result = cli.run(args, timeout=20)
    if result.returncode:
        raise Refused("SYSTEM_ENGINE_LIST_QUERY_FAILED")
    ids = result.stdout.decode().splitlines()
    if len(ids) > 128 or len(ids) != len(set(ids)):
        raise Refused("SYSTEM_ENGINE_LIST_BUDGET_OR_DUPLICATE")
    return ids


def snapshot(cli):
    fields = policy.IDENTITY + (
        "Containers",
        "ContainersRunning",
        "ContainersStopped",
        "Images",
        "NCPU",
        "MemTotal",
    )
    info = dict(
        zip(fields, selected(cli, ["info"], ["." + k for k in fields]), strict=True)
    )
    result = {
        "systemEngineVerified": True,
        "inventoryComplete": True,
        "engine": {"info": info},
    }
    project = '"com.docker.compose.project"'
    owner = '"lensflow.s1.owner"'
    for kind, args in (
        ("containers", ["container", "ls", "-aq", "--no-trunc"]),
        ("networks", ["network", "ls", "-q", "--no-trunc"]),
        ("volumes", ["volume", "ls", "-q"]),
    ):
        ids = listed(cli, args)
        rows = []
        for identity in ids:
            if kind == "containers":
                v = selected(
                    cli,
                    ["inspect", identity],
                    [
                        ".Id",
                        ".Name",
                        ".State.Status",
                        ".Image",
                        f"(index .Config.Labels {project})",
                        f"(index .Config.Labels {owner})",
                    ],
                )
                row = dict(
                    zip(
                        ("id", "name", "state", "imageID", "project", "owner"),
                        v,
                        strict=True,
                    )
                )
                row["names"] = [row.pop("name")]
            elif kind == "networks":
                v = selected(
                    cli,
                    ["network", "inspect", identity],
                    [
                        ".Id",
                        ".Name",
                        ".Driver",
                        ".IPAM.Config",
                        f"(index .Labels {project})",
                        f"(index .Labels {owner})",
                    ],
                )
                row = dict(
                    zip(
                        ("id", "name", "driver", "ipam", "project", "owner"),
                        v,
                        strict=True,
                    )
                )
                row["subnets"] = [
                    c["Subnet"] for c in row.pop("ipam") or [] if "Subnet" in c
                ]
            else:
                v = selected(
                    cli,
                    ["volume", "inspect", identity],
                    [
                        ".Name",
                        ".Driver",
                        f"(index .Labels {project})",
                        f"(index .Labels {owner})",
                    ],
                )
                row = dict(zip(("name", "driver", "project", "owner"), v, strict=True))
            row["project"] = row["project"] or None
            row["owner"] = row["owner"] or None
            rows.append(row)
        result[kind] = {
            "status": "COMPLETE",
            "count": len(rows),
            "truncated": False,
            "records": rows,
        }
        if set(listed(cli, args)) != set(ids):
            raise Refused("SYSTEM_ENGINE_RESOURCE_LIST_CHANGED")
    if result["containers"]["count"] != info["Containers"]:
        raise Refused("SYSTEM_ENGINE_CONTAINER_COUNT_CHANGED")
    return result


class Adapter:
    def __init__(self, cli, env, engine_id, protected, host_admission):
        self.cli, self.env, self.host_admission = cli, env, host_admission
        host_admission()
        observation = snapshot(cli)
        self.baseline = policy.new_baseline(
            observation,
            engine_id,
            env["S1_NAMESPACE"],
            env["S1_OWNER_MARKER"],
            protected,
        )
        self.checks = []
        self.image_ids = {
            key: selected(cli, ["image", "inspect", env[key]], [".Id"])[0]
            for key in ("S1_API_IMAGE", "S1_PG_IMAGE", "S1_NGINX_IMAGE")
        }

    def verify_container(self, cid, cleanup=False):
        fields = [
            ".Config.Labels",
            ".Config.Image",
            ".Image",
            ".Config.User",
            ".State.Status",
            ".State.OOMKilled",
            ".RestartCount",
            ".HostConfig.Memory",
            ".HostConfig.MemorySwap",
            ".HostConfig.NanoCpus",
            ".HostConfig.PidsLimit",
        ]
        v = selected(self.cli, ["inspect", cid], fields)
        owns(v[0], self.env)
        service = v[0].get("com.docker.compose.service")
        if service not in LIMITS:
            raise Refused("SYSTEM_OWNED_SERVICE_UNEXPECTED")
        image_key = (
            "S1_API_IMAGE"
            if service in {"api", "migrate"}
            else "S1_PG_IMAGE"
            if service == "db"
            else "S1_NGINX_IMAGE"
        )
        if v[1] != self.env[image_key] or v[2] != self.image_ids[image_key]:
            raise Refused("SYSTEM_OWNED_IMAGE_MISMATCH")
        if not cleanup:
            memory, cpu, pids = LIMITS[service]
            if (
                v[3] != ("70:70" if service == "db" else "10001:10001")
                or v[5]
                or v[6]
                or v[7:11] != [memory * 1024**2, memory * 1024**2, int(cpu * 1e9), pids]
            ):
                raise Refused("SYSTEM_OWNED_LIMIT_OOM_RESTART_MISMATCH")
        return service

    def checkpoint(self, label, cleanup=False):
        self.host_admission()
        current = snapshot(self.cli)
        verified = {k: [] for k in policy.KINDS}
        for kind in policy.KINDS:
            for row in current[kind]["records"]:
                if row.get("project") != self.env["S1_NAMESPACE"]:
                    continue
                if row.get("owner") != self.env["S1_OWNER_MARKER"]:
                    raise Refused("SYSTEM_NAMESPACE_OWNER_COLLISION")
                identity = policy.resource_id(kind, row)
                if kind == "containers":
                    self.verify_container(identity, cleanup=cleanup)
                else:
                    allowed = {
                        self.env["S1_NAMESPACE"] + "_" + name
                        for name in (
                            ("isolated", "edge")
                            if kind == "networks"
                            else ("pgdata", "media", "thumbnail_cache")
                        )
                    }
                    if row.get("name") not in allowed:
                        raise Refused("SYSTEM_OWNED_RESOURCE_NAME_UNEXPECTED")
                verified[kind].append(identity)
        proof = policy.compare_baseline(self.baseline, current, verified)
        self.checks.append(
            {
                "stage": label,
                "status": proof["status"],
                "ownedCounts": {k: len(v) for k, v in verified.items()},
            }
        )
        return verified

    def stop_owned(self):
        # Global drift must not prevent stopping already-known, verified own containers.
        current = snapshot(self.cli)
        stopped = []
        for row in current["containers"]["records"]:
            if row.get("project") == self.env["S1_NAMESPACE"]:
                cid = row["id"]
                self.verify_container(cid, cleanup=True)
                result = self.cli.run(["stop", "--time", "20", cid], timeout=30)
                if result.returncode:
                    raise Refused("SYSTEM_OWNED_CONTAINER_STOP_FAILED")
                stopped.append(cid)
        return {
            "stoppedContainerIds": stopped,
            "volumesDeleted": False,
            "systemServicesControlled": False,
        }
