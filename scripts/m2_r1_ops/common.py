"""Selected metadata and guards for the approved, existing M2-R1 Staging."""

import hashlib
import ipaddress
import json
import os
import re
import socket
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

NS = "lensflow_s1_de6826c95049bd23"
ROOT = Path("/opt/lensflow-staging-v3")
RELEASE = ROOT / "releases/m2-r1-454afae5932b-02"
ENGINE = "12711407-d20e-43a0-817e-81d4f2a255e7"
SOURCE = "454afae5932b7da529c138672dacbbeb83b9946252b9ca964feccfc0ddccef33"
OLD_SOURCE = "0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6"
COMPOSE_SHA = "73811c036c930968cf7a0d3d8f3cb308eabf0e41103be6ab2c90f25ca9e5e05f"
OLD_IDS = {
    "proxy": "8ea3ebdae1647d5cd083fb7e3429be867536bdb6dca3d2a985de0b111ab366dd",
    "api": "2a7c3e6a2373683a17cf042db327e1490a505e86a6f2f0f8000c53ea7bf204d1",
    "db": "ee9a29a39194bab79e239cf5f38a7d678c18ac15e69e3f57dceec7d958ad9507",
}
OLD_API = "sha256:68f0cfd2e011373603b26d35869e975e451c4052e387b2cbbea5984b793d1840"
DOCKER = ["/usr/bin/docker", "--host", "unix:///run/docker.sock"]
UNITS = [
    "nginx.service",
    "mysqld.service",
    "postfix.service",
    "dovecot.service",
    "ssh.service",
    "docker.service",
    "containerd.service",
]
PORTS = {22, 25, 80, 443, 143, 465, 587, 993, 3306, 47115}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


HTTP_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def require(value, code):
    if not value:
        raise RuntimeError(code)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(args, *, data=None, timeout=20, output=None):
    input_args = {"input": data} if data is not None else {"stdin": subprocess.DEVNULL}
    result = subprocess.run(
        args,
        **input_args,
        stdout=output or subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    require(result.returncode == 0, "APPROVED_COMMAND_FAILED")
    if output is not None:
        return b""
    require(len(result.stdout) < 1048576, "COMMAND_OUTPUT_BUDGET")
    return result.stdout


def docker(args, **kwargs):
    return run(DOCKER + args, **kwargs)


def selected(cid, fields, image=False):
    template = "\n".join("{{json " + f + "}}" for f in fields)
    args = (["image", "inspect"] if image else ["inspect"]) + [
        "--format",
        template,
        cid,
    ]
    rows = docker(args).decode().splitlines()
    require(len(rows) == len(fields), "SELECTED_METADATA_INCOMPLETE")
    return [json.loads(row) for row in rows]


def psql(cid, database, sql):
    out = docker(
        [
            "exec",
            cid,
            "psql",
            "-X",
            "-q",
            "-w",
            "-U",
            NS + "_admin",
            "-d",
            database,
            "-At",
            "--set",
            "ON_ERROR_STOP=1",
            "-c",
            sql,
        ]
    )
    return out.decode().strip()


def query_json(cid, database, sql):
    out = psql(
        cid,
        database,
        "BEGIN READ ONLY; SET LOCAL statement_timeout='5s'; " + sql + ";COMMIT;",
    )
    return json.loads(out)


def emit(event, **data):
    print(
        "M2_R1_EVENT " + json.dumps({"event": event, **data}, separators=(",", ":")),
        flush=True,
    )


def private_json(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        os.chmod(path, 0o600)
        json.dump(value, stream, indent=2)


def http_status(base, path, expected):
    try:
        with HTTP_OPENER.open(base + path, timeout=10) as response:
            code = response.status
    except urllib.error.HTTPError as error:
        code = error.code
    require(code == expected, "HTTP_STATUS_NOT_EXPECTED")
    return code


def host_snapshot():
    require(
        socket.gethostname() == "iZ7xvc6kgcbss4vkj304raZ" and os.geteuid() == 0,
        "EXACT_HOST_AND_ROOT_REQUIRED",
    )
    result = {"units": {}, "listeners": []}
    for unit in UNITS:
        text = run(
            [
                "/usr/bin/systemctl",
                "show",
                unit,
                "--property=LoadState,ActiveState,SubState,MainPID",
            ]
        ).decode()
        row = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
        require(
            row.get("LoadState") == "loaded" and row.get("ActiveState") == "active",
            "PROTECTED_UNIT_NOT_ACTIVE_" + unit.replace(".", "_"),
        )
        result["units"][unit] = row
    text = run(["/usr/bin/ss", "-H", "-lnt"]).decode()
    for line in text.splitlines():
        fields = line.split()
        if (
            len(fields) >= 4
            and fields[3].rsplit(":", 1)[-1].isdigit()
            and int(fields[3].rsplit(":", 1)[-1]) in PORTS
        ):
            result["listeners"].append(fields[3])
    require(
        PORTS <= {int(p.rsplit(":", 1)[-1]) for p in result["listeners"]},
        "PROTECTED_LISTENER_MISSING",
    )
    result["listeners"].sort()
    memory = Path("/proc/meminfo").read_text()
    result["availableMemoryBytes"] = (
        int(re.search(r"MemAvailable:\s+(\d+)", memory)[1]) * 1024
    )
    disk = os.statvfs(ROOT)
    result["availableDiskBytes"] = disk.f_bavail * disk.f_frsize
    return result


def containers():
    ids = (
        docker(
            [
                "ps",
                "-aq",
                "--no-trunc",
                "--filter",
                "label=com.docker.compose.project=" + NS,
            ]
        )
        .decode()
        .splitlines()
    )
    require(len(ids) == 3, "EXACT_THREE_PROJECT_CONTAINERS_REQUIRED")
    rows = {}
    names = [
        "id",
        "service",
        "project",
        "owner",
        "imageID",
        "state",
        "health",
        "oom",
        "restarts",
        "user",
        "memory",
        "swap",
        "cpu",
        "pids",
        "ports",
        "mounts",
        "networks",
        "logging",
    ]
    fields = [
        ".Id",
        '(index .Config.Labels "com.docker.compose.service")',
        '(index .Config.Labels "com.docker.compose.project")',
        '(index .Config.Labels "lensflow.s1.owner")',
        ".Image",
        ".State.Status",
        ".State.Health.Status",
        ".State.OOMKilled",
        ".RestartCount",
        ".Config.User",
        ".HostConfig.Memory",
        ".HostConfig.MemorySwap",
        ".HostConfig.NanoCpus",
        ".HostConfig.PidsLimit",
        ".NetworkSettings.Ports",
        ".Mounts",
        ".NetworkSettings.Networks",
        ".HostConfig.LogConfig",
    ]
    limits = {
        "api": (768 * 1024**2, 1000000000, 96),
        "db": (512 * 1024**2, 500000000, 96),
        "proxy": (64 * 1024**2, 250000000, 48),
    }
    for cid in ids:
        row = dict(zip(names, selected(cid, fields), strict=True))
        svc = row["service"]
        require(
            svc in limits and svc not in rows and row["project"] == NS,
            "PROJECT_SERVICE_IDENTITY",
        )
        require(
            row["state"] == "running"
            and row["health"] == "healthy"
            and not row["oom"]
            and row["restarts"] == 0,
            "EXISTING_CONTAINER_NOT_HEALTHY",
        )
        require(
            re.fullmatch(r"s1-owned:[a-f0-9]{64}", row["owner"] or ""),
            "OWNER_LABEL_REQUIRED",
        )
        memory, cpu, pids = limits[svc]
        require(
            0 < row["memory"] <= memory
            and row["swap"] == row["memory"]
            and 0 < row["cpu"] <= cpu
            and 0 < row["pids"] <= pids,
            "CONTAINER_LIMITS_NOT_BOUNDED",
        )
        require(
            row["user"] == ("70:70" if svc == "db" else "10001:10001"),
            "CONTAINER_USER_CHANGED",
        )
        logs = row["logging"]
        require(
            logs.get("Type") == "json-file"
            and logs.get("Config", {}).get("max-size") == "5m"
            and logs.get("Config", {}).get("max-file") == "3",
            "LOG_LIMITS_CHANGED",
        )
        bound = {k: v for k, v in (row["ports"] or {}).items() if v}
        require(
            bound
            == (
                {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "47115"}]}
                if svc == "proxy"
                else {}
            ),
            "PRIVATE_PORT_BOUNDARY_CHANGED",
        )
        for mount in row["mounts"]:
            require(
                (
                    mount["Type"] == "volume"
                    and mount.get("Name", "").startswith(NS + "_")
                )
                or (
                    mount["Type"] == "bind"
                    and mount["Source"].startswith(str(ROOT) + "/")
                ),
                "UNKNOWN_MOUNT_OWNERSHIP",
            )
        require(
            all(n.startswith(NS + "_") for n in row["networks"]),
            "UNKNOWN_NETWORK_OWNERSHIP",
        )
        rows[svc] = row
    require(len({r["owner"] for r in rows.values()}) == 1, "PROJECT_OWNER_MISMATCH")
    return rows


def canonical_containers(rows):
    """Preserve every value, normalize only unordered Docker collection ordering."""
    result = json.loads(json.dumps(rows))
    for row in result.values():
        row["mounts"] = sorted(
            row["mounts"], key=lambda item: json.dumps(item, sort_keys=True)
        )
        for network in row["networks"].values():
            for field in ("Aliases", "DNSNames"):
                if isinstance(network.get(field), list):
                    network[field] = sorted(network[field])
    return result


def container_differences(before, after):
    changes = []
    for service in sorted(set(before) | set(after)):
        left, right = before.get(service, {}), after.get(service, {})
        for field in sorted(set(left) | set(right)):
            if left.get(field) != right.get(field):
                changes.append(service + "." + field)
    return changes


def compare_after_authorized_api_restart(before, after):
    """Allow only runtime endpoint/IP/MAC of the SAME API after approved stop/start."""
    adjusted = json.loads(json.dumps(after))
    allowed = []
    left, right = before["api"], adjusted["api"]
    identity = ("id", "imageID", "owner", "project")
    if all(left[k] == right[k] for k in identity) and set(left["networks"]) == set(
        right["networks"]
    ):
        for name, network in right["networks"].items():
            original = left["networks"][name]
            if original.get("NetworkID") != network.get(
                "NetworkID"
            ) or not re.fullmatch(r"[0-9a-f]{64}", original.get("NetworkID", "")):
                continue
            for field in ("EndpointID", "IPAddress", "MacAddress"):
                if original.get(field) == network.get(field):
                    continue
                value = network.get(field, "")
                if field == "EndpointID":
                    require(
                        re.fullmatch(r"[0-9a-f]{64}", value), "RESTART_ENDPOINT_INVALID"
                    )
                elif field == "IPAddress":
                    subnet = ipaddress.ip_network(
                        (network["Gateway"], network["IPPrefixLen"]), strict=False
                    )
                    require(
                        ipaddress.ip_address(value) in subnet,
                        "RESTART_IP_OUTSIDE_EXISTING_NETWORK",
                    )
                else:
                    require(
                        re.fullmatch(r"[0-9a-f]{2}(?::[0-9a-f]{2}){5}", value),
                        "RESTART_MAC_INVALID",
                    )
                allowed.append("api.networks." + name + "." + field)
                network[field] = original.get(field)
    return container_differences(before, adjusted), sorted(allowed)


def old_admission():
    host = host_snapshot()
    require(
        docker(["info", "--format", "{{.ID}}"]).decode().strip() == ENGINE,
        "ENGINE_CHANGED",
    )
    require(sha(ROOT / "docker-compose.yml") == COMPOSE_SHA, "ORIGINAL_COMPOSE_CHANGED")
    rows = containers()
    require(
        all(rows[s]["id"] == cid for s, cid in OLD_IDS.items()),
        "FROZEN_CONTAINER_ID_CHANGED",
    )
    require(rows["api"]["imageID"] == OLD_API, "OLD_API_IMAGE_CHANGED")
    source = selected(
        OLD_API, ['(index .Config.Labels "org.lensflow.source.sha256")'], image=True
    )[0]
    require(source == OLD_SOURCE, "OLD_API_SOURCE_CHANGED")
    db = query_json(
        rows["db"]["id"],
        NS + "_app",
        "SELECT json_build_object('database',current_database(),'version',current_setting('server_version_num')::int,"
        "'revision',(SELECT version_num FROM alembic_version),'databaseBytes',pg_database_size(current_database()),"
        "'targetEmailExists',EXISTS(SELECT 1 FROM users WHERE email='staging-admin@lensflow.icu'))",
    )
    require(
        db["database"] == NS + "_app"
        and 160000 <= db["version"] < 170000
        and db["revision"] == "d0f2a4b6c878"
        and db["targetEmailExists"] is False,
        "OLD_DATABASE_OR_TARGET_ACCOUNT_CHANGED",
    )
    require(host["availableMemoryBytes"] >= 2 * 1024**3, "RAM_ADMISSION_FAILED")
    require(
        host["availableDiskBytes"]
        >= 2 * (166 * 1024**2) + 3 * db["databaseBytes"] + 2 * 1024**3,
        "DISK_ADMISSION_FAILED",
    )
    for base in ("http://127.0.0.1:47115", "https://lensflow.icu"):
        for path, expected in (
            ("/health", 200),
            ("/ready", 200),
            ("/api/v1/auth/me", 401),
        ):
            http_status(base, path, expected)
    return {"host": host, "containers": rows, "database": db}
