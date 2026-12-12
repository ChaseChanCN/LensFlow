"""Sealed remote executor. Data validation is not human authorization; native caller owns H."""

import copy
import hashlib
import importlib
import ipaddress
import json
import os
import re
import secrets
import select
import signal
import stat
import subprocess
import sys
import tarfile
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

SOURCE = "0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6"
CANDIDATE_SHA = "1f32d4eabc1fc2bf3a99e11b2c64d384d620f4ce99f2e9082ab0a64f22d3dbc6"
CANDIDATE_BYTES = 428165120
FORMAT = "LENSFLOW_REMOTE_DEPLOYMENT_SCOPE_V3"
SYSTEMD = Path("/etc/systemd/system")
OPS = frozenset(
    [
        "scripts/staging_deploy_v3/" + name + ".py"
        for name in [
            "__init__",
            "remote_guard",
            "remote_runtime",
            "daemon_launcher",
            "business_driver",
            "business",
        ]
    ]
    + [
        "scripts/staging_v2/" + name + ".py"
        for name in [
            "__init__",
            "common",
            "image_archive",
            "build_manifest",
            "smoke_test",
            "run_bounded_e2e",
        ]
    ]
)
PAYLOAD = frozenset(
    [
        "images/" + name + ".docker.tar"
        for name in ["lensflow-api", "postgres16", "nginx"]
    ]
    + [
        "host/docker-29.9.2.tgz",
        "host/docker-compose",
        "MANIFEST.json",
        "README.md",
        "CHECKSUMS.sha256",
    ]
    + [
        "config/" + name
        for name in [
            "deploy/staging-v3/compose.local.yml",
            "deploy/staging-v2/init-db.sh",
            "deploy/staging-v2/proxy/nginx.conf",
            "deploy/staging-v2/build/Dockerfile",
            "deploy/staging-v2/build/requirements.lock",
        ]
    ]
    + [
        "evidence/" + name
        for name in [
            "build-result.json",
            "source-manifest-v2.json",
            "docker-static-download.json",
            "docker-static-elf.json",
            "compose-iso-provenance.json",
        ]
    ]
)
ROLES = ("photographer", "client", "other-photographer", "other-client")
LIMITS = {
    "api": (768, 1.0, 96),
    "migrate": (768, 1.0, 96),
    "db": (512, 0.5, 96),
    "proxy": (64, 0.25, 48),
}
BUSINESS_CONTRACT = {
    "allowSyntheticDelivery": True,
    "maxOrders": 3,
    "maxOriginalPhotos": 3,
    "photoWidth": 640,
    "photoHeight": 360,
}
WATCH_POLL_SECONDS = 15
WATCH_EVENT_BYTES = 6144


class RemoteRefused(ValueError):
    pass


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            value.update(chunk)
    return value.hexdigest()


def encode(value):
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def member_path(name):
    p = PurePosixPath(name)
    if (
        not name
        or p.is_absolute()
        or p.as_posix() != name
        or "\\" in name
        or ":" in name
        or any(
            part in {".", ".."}
            or part.startswith(".env")
            or part.endswith((".key", ".pem", ".db", ".sqlite", ".jpg"))
            for part in p.parts
        )
    ):
        raise RemoteRefused("UNSAFE_ARCHIVE_MEMBER")
    return p


def validate_scope(scope):
    guard = scope.get("guardScope", {})
    if scope.get("format") != FORMAT or set(guard) != {
        "namespace",
        "owner",
        "root",
        "loopbackPort",
        "subnets",
    }:
        raise RemoteRefused("EXACT_SCOPE_SCHEMA_REQUIRED")
    if (
        scope.get("allowSyntheticDelivery") is not True
        or scope.get("businessContract") != BUSINESS_CONTRACT
    ):
        raise RemoteRefused("EXACT_APPROVED_SYNTHETIC_BUSINESS_CONTRACT_REQUIRED")
    ns = guard["namespace"]
    if (
        not re.fullmatch(r"lensflow_s1_[a-f0-9]{16}", ns)
        or not re.fullmatch(r"s1-owned:[a-f0-9]{64}", guard["owner"])
        or guard["root"] != "/opt/lensflow-staging-v3"
        or guard["loopbackPort"] != 47115
    ):
        raise RemoteRefused("EXACT_REMOTE_TARGET_REQUIRED")
    if (
        scope.get("unitName") != "lensflow-v3-" + ns[-16:] + ".service"
        or scope.get("sliceName") != "lensflowv3" + ns[-16:] + ".slice"
    ):
        raise RemoteRefused("EXACT_NEW_UNIT_NAMES_REQUIRED")
    if (
        scope.get("sourceSHA256") != SOURCE
        or scope.get("candidate") != {"bytes": CANDIDATE_BYTES, "sha256": CANDIDATE_SHA}
        or not re.fullmatch(r"[a-f0-9]{64}", scope.get("candidateManifestSHA256", ""))
    ):
        raise RemoteRefused("FROZEN_CANDIDATE_SCOPE_REQUIRED")
    if not re.fullmatch(r"[a-f0-9]{32}", scope.get("nonce", "")) or scope.get(
        "mode"
    ) not in {"deploy", "watch"}:
        raise RemoteRefused("SESSION_NONCE_AND_MODE_REQUIRED")
    seconds = scope.get("maxSessionSeconds")
    if type(seconds) is not int or not 1 <= seconds <= (
        1800 if scope["mode"] == "deploy" else 3600
    ):
        raise RemoteRefused("BOUNDED_SESSION_REQUIRED")
    try:
        deadline_text = scope["windowExpiresUTC"]
        if not deadline_text.endswith(("Z", "+00:00")):
            raise ValueError()
        if deadline_text.endswith("Z"):
            deadline_text = deadline_text[:-1] + "+00:00"
        deadline = datetime.fromisoformat(deadline_text)
        remaining = (deadline - datetime.now(timezone.utc)).total_seconds()  # noqa: UP017 -- target host Python may be 3.10
        if deadline.utcoffset().total_seconds() != 0 or not 0 < remaining <= 4 * 3600:
            raise ValueError()
        nets = [ipaddress.ip_network(value, strict=True) for value in guard["subnets"]]
        if (
            len(nets) != 2
            or any(net.version != 4 or net.prefixlen != 28 for net in nets)
            or nets[0].overlaps(nets[1])
        ):
            raise ValueError()
    except (ValueError, KeyError, TypeError, AttributeError):
        raise RemoteRefused("BOUNDED_UTC_WINDOW_AND_TWO_SUBNETS_REQUIRED") from None
    operations = scope.get("operations", {})
    if (
        not re.fullmatch(r"[a-f0-9]{64}", operations.get("sha256", ""))
        or type(operations.get("bytes")) is not int
        or not 0 < operations["bytes"] <= 4 * 1024**2
    ):
        raise RemoteRefused("SEALED_OPERATIONS_REQUIRED")
    files = operations.get("files", [])
    if (
        len(files) != 12
        or {row.get("path") for row in files} != OPS
        or any(
            type(row.get("bytes")) is not int
            or not 0 <= row["bytes"] <= 512 * 1024
            or not re.fullmatch(r"[a-f0-9]{64}", row.get("sha256", ""))
            or row.get("mode") not in {0o644, 0o755}
            for row in files
        )
    ):
        raise RemoteRefused("EXACT_TWELVE_OPERATION_FILES_REQUIRED")
    if set(scope.get("images", {})) != {"lensflow-api", "postgres16", "nginx"} or any(
        not re.fullmatch(r"sha256:[a-f0-9]{64}", image.get("configDigest", ""))
        or not re.fullmatch(r"sha256:[a-f0-9]{64}", image.get("localEngineImageId", ""))
        or not isinstance(image.get("rootfsDiffIds"), list)
        or not image["rootfsDiffIds"]
        or any(
            not re.fullmatch(r"sha256:[a-f0-9]{64}", value)
            for value in image["rootfsDiffIds"]
        )
        for image in scope.get("images", {}).values()
    ):
        raise RemoteRefused("THREE_APPROVED_IMAGES_REQUIRED")
    bounded = min(seconds, max(1, int(remaining)))
    if scope["mode"] == "deploy" and bounded < 120:
        raise RemoteRefused("DEPLOYMENT_WINDOW_TOO_SHORT_FOR_BOUNDED_CLEANUP")
    return bounded


def new_file(path, data, mode=0o600):
    if path.is_symlink():
        raise RemoteRefused("OUTPUT_LINK_REFUSED")
    fd = os.open(
        str(path),
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        mode,
    )
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def receive(stream, path, size, expected):
    fd = os.open(
        str(path),
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
        0o600,
    )
    value, remaining = hashlib.sha256(), size
    with os.fdopen(fd, "wb") as output:
        while remaining:
            data = stream.read(min(65536, remaining))
            if not data:
                raise RemoteRefused("TRUNCATED_STREAM")
            remaining -= len(data)
            output.write(data)
            value.update(data)
    if value.hexdigest() != expected:
        raise RemoteRefused("RECEIVED_ARCHIVE_SHA_MISMATCH")


def extract_files(archive_path, destination, expected, *, mandatory_modes=False):
    seen = set()
    with tarfile.open(archive_path, "r:") as archive:
        for item in archive:
            member_path(item.name)
            if (
                item.name not in expected
                or item.name in seen
                or item.type not in {tarfile.REGTYPE, tarfile.AREGTYPE}
            ):
                raise RemoteRefused("ARCHIVE_ALLOWLIST_OR_REGULAR_FILE_MISMATCH")
            record = expected[item.name]
            if item.size != record["bytes"] or (
                mandatory_modes and item.mode != record["mode"]
            ):
                raise RemoteRefused("ARCHIVE_MEMBER_SIZE_OR_MODE_MISMATCH")
            target = destination
            for part in PurePosixPath(item.name).parts[:-1]:
                target = target / part
                if target.is_symlink():
                    raise RemoteRefused("EXTRACTION_PARENT_LINK_REFUSED")
                target.mkdir(mode=0o700, exist_ok=True)
            target = destination / item.name
            with archive.extractfile(item) as source:
                receive(source, target, item.size, record["sha256"])
            os.chmod(target, record.get("mode", 0o600))
            seen.add(item.name)
    if seen != set(expected):
        raise RemoteRefused("ARCHIVE_MEMBER_MISSING")


def candidate_records(path, scope):
    with tarfile.open(path, "r:") as archive:
        members = archive.getmembers()
        if (
            len(members) != 18
            or {item.name for item in members} != PAYLOAD
            or any(
                item.type not in {tarfile.REGTYPE, tarfile.AREGTYPE} for item in members
            )
        ):
            raise RemoteRefused("EXACT_CANDIDATE_MEMBERS_REQUIRED")
        raw = archive.extractfile("MANIFEST.json").read(1024 * 1024)
        if hashlib.sha256(raw).hexdigest() != scope["candidateManifestSHA256"]:
            raise RemoteRefused("CANDIDATE_MANIFEST_SHA_MISMATCH")
        value = json.loads(raw)
        if (
            value["sourceSHA256"] != SOURCE
            or value["format"] != "LENSFLOW_STAGING_RELEASE_CANDIDATE_V1"
        ):
            raise RemoteRefused("CANDIDATE_SOURCE_MISMATCH")
        for key, image in scope["images"].items():
            packaged = value["images"][key]
            if any(
                packaged.get(field) != image.get(field)
                for field in ["configDigest", "rootfsDiffIds", "localEngineImageId"]
            ):
                raise RemoteRefused("APPROVED_IMAGE_IDENTITY_MISMATCH")
        records = copy.deepcopy(value["payloadFiles"])
        for name in ["MANIFEST.json", "README.md", "CHECKSUMS.sha256"]:
            data = archive.extractfile(name).read(1024 * 1024)
            records[name] = {
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        if set(records) != PAYLOAD:
            raise RemoteRefused("MANIFEST_PAYLOAD_SET_MISMATCH")
        for item in members:
            if item.mode not in {0o644, 0o755}:
                raise RemoteRefused("CANDIDATE_PUBLIC_FILE_MODE_MISMATCH")
            records[item.name]["mode"] = item.mode
    return records, value


def unit_text(scope, python):
    root = scope["guardScope"]["root"]
    if not re.fullmatch(r"/usr/bin/python3(?:\.[0-9]+)?", python):
        raise RemoteRefused("SYSTEM_PYTHON_PATH_REQUIRED")
    header = "# LensFlow owner " + scope["guardScope"]["owner"] + "\n"
    slice_text = (
        header
        + "[Unit]\nDescription=LensFlow V3 dedicated resource slice\n[Slice]\nMemoryMax=3221225472\nMemorySwapMax=0\nCPUQuota=200%\nTasksMax=512\n"
    )
    service = (
        header
        + f"[Unit]\nDescription=LensFlow V3 dedicated Docker\nAfter=network.target\nStartLimitIntervalSec=300\nStartLimitBurst=3\n[Service]\nType=simple\nExecStart={python} {root}/tools/scripts/staging_deploy_v3/daemon_launcher.py --scope-file {root}/deployment-identity.json\nRestart=on-failure\nRestartSec=5\nSlice={scope['sliceName']}\nMemoryMax=805306368\nMemorySwapMax=0\nCPUQuota=50%\nTasksMax=256\nDelegate=yes\nKillMode=control-group\nTimeoutStopSec=30\nUMask=0077\nStandardOutput=null\nStandardError=null\n[Install]\nWantedBy=multi-user.target\n"
    )
    return service.encode(), slice_text.encode()


def runtime_credentials(scope, mappings):
    guard, ns = scope["guardScope"], scope["guardScope"]["namespace"]
    env = {
        "S1_NAMESPACE": ns,
        "S1_OWNER_MARKER": guard["owner"],
        "S1_DB_PASSWORD": secrets.token_hex(32),
        "S1_ADMIN_PASSWORD": secrets.token_hex(32),
        "S1_JWT": secrets.token_hex(48),
        "S1_API_IMAGE": mappings["lensflow-api"],
        "S1_PG_IMAGE": mappings["postgres16"],
        "S1_NGINX_IMAGE": mappings["nginx"],
        "S1_HTTP_PORT": str(guard["loopbackPort"]),
        "LENSFLOW_SOURCE_SHA256": SOURCE,
        "S1_SYNTHETIC_EXPIRES_AT": scope["windowExpiresUTC"],
    }
    accounts = {
        key: {
            "email": key + "." + ns + "@example.com",
            "role": "client" if key.endswith("client") else "photographer",
            "password": secrets.token_hex(24),
        }
        for key in ROLES
    }
    return {"environment": env, "accounts": accounts}


def render_values(value, env):
    if isinstance(value, dict):
        return {key: render_values(item, env) for key, item in value.items()}
    if isinstance(value, list):
        return [render_values(item, env) for item in value]
    if isinstance(value, str):
        value = re.sub(
            r"\$\{([A-Z0-9_]+):\?[^}]*\}", lambda match: env[match[1]], value
        )
        if "${" in value:
            raise RemoteRefused("UNKNOWN_COMPOSE_INTERPOLATION")
    return value


def compose_policy(config, scope, env):
    guard, ns = scope["guardScope"], scope["guardScope"]["namespace"]
    if set(config.get("services", {})) != set(LIMITS) or config.get("name") != ns:
        raise RemoteRefused("EXACT_COMPOSE_SERVICE_SET_REQUIRED")
    for name, (memory, cpu, pids) in LIMITS.items():
        service = config["services"][name]
        if set(service) & {
            "build",
            "privileged",
            "cap_add",
            "network_mode",
            "pid",
            "ipc",
            "devices",
            "volumes_from",
            "extra_hosts",
            "env_file",
        }:
            raise RemoteRefused("UNAPPROVED_COMPOSE_CAPABILITY")
        if (
            int(service["mem_limit"]) != memory * 1024**2
            or int(service["memswap_limit"]) != memory * 1024**2
            or float(service["cpus"]) != cpu
            or service["pids_limit"] != pids
            or service["read_only"] is not True
            or service["pull_policy"] != "never"
            or service["platform"] != "linux/amd64"
            or service["cap_drop"] != ["ALL"]
            or service["security_opt"] != ["no-new-privileges:true"]
            or service["user"] != ("70:70" if name == "db" else "10001:10001")
        ):
            raise RemoteRefused("CONTAINER_HARDENING_OR_RESOURCE_MISMATCH")
        expected_image = (
            env["S1_API_IMAGE"]
            if name in {"api", "migrate"}
            else env["S1_PG_IMAGE"]
            if name == "db"
            else env["S1_NGINX_IMAGE"]
        )
        if service["image"] != expected_image:
            raise RemoteRefused("MAPPED_IMAGE_REQUIRED")
        expected_networks = {"isolated", "edge"} if name == "proxy" else {"isolated"}
        if set(service["networks"]) != expected_networks:
            raise RemoteRefused("DEDICATED_NETWORK_REQUIRED")
        for mount in service.get("volumes", []):
            if mount["type"] == "bind":
                approved = {
                    str(
                        Path(guard["root"])
                        / "bundle/config/deploy/staging-v2/init-db.sh"
                    ),
                    str(
                        Path(guard["root"])
                        / "bundle/config/deploy/staging-v2/proxy/nginx.conf"
                    ),
                }
                if (
                    mount["source"] not in approved
                    or mount.get("read_only") is not True
                ):
                    raise RemoteRefused("UNAPPROVED_REMOTE_BIND")
            elif mount["type"] != "volume" or mount["source"] not in {
                "pgdata",
                "media",
                "thumbnail_cache",
            }:
                raise RemoteRefused("DEDICATED_VOLUME_REQUIRED")
        ports = service.get("ports", [])
        if name == "proxy":
            if (
                len(ports) != 1
                or ports[0].get("host_ip") != "127.0.0.1"
                or str(ports[0].get("published")) != str(guard["loopbackPort"])
                or ports[0].get("target") != 8080
            ):
                raise RemoteRefused("LOOPBACK_PROXY_ONLY")
        elif ports:
            raise RemoteRefused("UNEXPECTED_PORT_PUBLICATION")
        if name in {"api", "migrate"}:
            settings = service["environment"]
            required = {
                "APP_ENV": "staging",
                "AUTH_LEGACY_PASSWORD_ENABLED": "false",
                "SMS_ENABLED": "false",
                "WECHAT_AUTH_ENABLED": "false",
                "NOTIFICATIONS_ENABLED": "false",
                "CORS_ORIGINS": "",
                "S1_WORKERS": "1",
                "DB_POOL_SIZE": "2",
                "DB_MAX_OVERFLOW": "0",
                "DB_PG_NAME": ns + "_app",
                "DB_PG_USER": ns + "_app",
                "DB_PG_HOST": "db",
                "STAGING_SYNTHETIC_LOGIN_ENABLED": "true",
                "STAGING_SYNTHETIC_LOGIN_EXPIRES_AT": scope["windowExpiresUTC"],
            }
            if any(str(settings.get(key)) != value for key, value in required.items()):
                raise RemoteRefused("EXACT_OWNED_APP_SETTINGS_REQUIRED")
    if set(config.get("volumes", {})) != {"pgdata", "media", "thumbnail_cache"} or set(
        config.get("networks", {})
    ) != {"isolated", "edge"}:
        raise RemoteRefused("EXACT_RESOURCE_SET_REQUIRED")
    for kind in ["volumes", "networks"]:
        for name, record in config[kind].items():
            if (
                record.get("external")
                or record.get("name") != ns + "_" + name
                or record.get("labels", {}).get("lensflow.s1.owner") != guard["owner"]
            ):
                raise RemoteRefused("RESOURCE_NAME_OR_OWNER_MISMATCH")
    for index, name in enumerate(["isolated", "edge"]):
        record = config["networks"][name]
        if bool(record.get("internal")) != (name == "isolated") or record.get(
            "ipam", {}
        ).get("config") != [{"subnet": guard["subnets"][index]}]:
            raise RemoteRefused("EXACT_APPROVED_IPAM_REQUIRED")


class Runner:
    def __init__(self, scope, emit):
        self.scope, self.emit = scope, emit
        self.root = Path(scope["guardScope"]["root"])
        self.started = time.monotonic()
        self.prefix = [
            (self.root / "engine/bin/docker").as_posix(),
            "--host",
            "unix://" + (self.root / "engine/docker.sock").as_posix(),
            "--config",
            (self.root / "engine/cli").as_posix(),
        ]
        self.environment = {
            "PATH": str(self.root / "engine/bin") + ":/usr/sbin:/usr/bin:/sbin:/bin",
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
        }
        self.guard = importlib.import_module("remote_guard")
        self.baseline = None
        self.compose = None
        self.mappings = {}
        self.command_count = 0
        self.cleaning = False

    def run(self, args, data=None, timeout=60, prefix=None):
        operating_budget = self.scope["maxSessionSeconds"] - (
            90 if self.scope["mode"] == "deploy" else 0
        )
        remaining = operating_budget - (time.monotonic() - self.started)
        if self.cleaning:
            remaining = 90 - (time.monotonic() - self.cleanup_started)
        if remaining <= 0:
            raise RemoteRefused("SESSION_TIME_LIMIT")
        result = subprocess.run(
            (self.prefix if prefix is None else prefix) + args,
            input=data,
            capture_output=True,
            env=self.environment,
            shell=False,
            check=False,
            timeout=min(timeout, remaining),
        )
        self.command_count += 1
        if result.returncode:
            raise RemoteRefused("OWNED_COMMAND_FAILED")
        if len(result.stdout) > 2 * 1024**2 or len(result.stderr) > 2 * 1024**2:
            raise RemoteRefused("COMMAND_OUTPUT_BUDGET")
        return result.stdout

    def host(self, args, timeout=60):
        return self.run(args, prefix=[], timeout=timeout)

    def checkpoint(self, stage):
        after = self.guard.snapshot(self.scope["guardScope"])
        self.guard.compare(self.baseline, after, self.scope["guardScope"])
        if stage != "watch":
            self.emit(
                "public",
                {
                    "stage": stage,
                    "guard": after,
                    "commandsCompleted": self.command_count,
                },
            )
        return after

    def compose_run(self, args, timeout=120):
        return self.run(
            [
                "compose",
                "--project-name",
                self.scope["guardScope"]["namespace"],
                "--project-directory",
                str(self.root / "bundle/config/deploy/staging-v3"),
                "-f",
                "-",
                "--profile",
                "tools",
            ]
            + args,
            encode(self.compose),
            timeout,
        )

    def containers(self, healthy=False, *, cleanup=False):
        ns = self.scope["guardScope"]["namespace"]
        ids = self.run(["ps", "-aq"]).decode().split()
        output = []
        for cid in ids:
            fields = [
                ".Config.Labels",
                ".Config.Image",
                ".Image",
                ".State.Status",
                ".State.OOMKilled",
                ".RestartCount",
                ".State.Pid",
                ".HostConfig.Memory",
                ".HostConfig.MemorySwap",
                ".HostConfig.NanoCpus",
                ".HostConfig.PidsLimit",
                ".Config.User",
            ]
            raw = self.run(
                [
                    "inspect",
                    "--format",
                    "\n".join("{{json " + value + "}}" for value in fields),
                    cid,
                ]
            )
            row = [json.loads(line) for line in raw.decode().splitlines()]
            labels = row[0]
            service = labels.get("com.docker.compose.service")
            key = (
                "lensflow-api"
                if service in {"api", "migrate", "operator"}
                else "postgres16"
                if service == "db"
                else "nginx"
                if service == "proxy"
                else None
            )
            if (
                key is None
                or labels.get("com.docker.compose.project") != ns
                or labels.get("lensflow.s1.owner") != self.scope["guardScope"]["owner"]
                or labels.get("lensflow.v2.source") != SOURCE
                or labels.get("lensflow.deploy.generation") != "v3"
                or row[1] != self.mappings[key]
                or row[2]
                not in {self.mappings[key], self.scope["images"][key]["configDigest"]}
            ):
                raise RemoteRefused("CONTAINER_OWNER_IMAGE_OOM_OR_RESTART_MISMATCH")
            if not cleanup and (row[4] or row[5]):
                raise RemoteRefused("CONTAINER_OWNER_IMAGE_OOM_OR_RESTART_MISMATCH")
            limits = (256, 0.5, 64) if service == "operator" else LIMITS[service]
            if not cleanup and (
                row[7] != limits[0] * 1024**2
                or row[8] != limits[0] * 1024**2
                or row[9] != int(limits[1] * 1_000_000_000)
                or row[10] != limits[2]
                or row[11] != ("70:70" if service == "db" else "10001:10001")
            ):
                raise RemoteRefused("ACTUAL_CONTAINER_RESOURCE_OR_USER_MISMATCH")
            if healthy and row[3] != "running":
                raise RemoteRefused("OWNED_SERVICE_NOT_RUNNING")
            if (
                healthy
                and json.loads(
                    self.run(
                        ["inspect", "--format", "{{json .State.Health.Status}}", cid]
                    )
                )
                != "healthy"
            ):
                raise RemoteRefused("OWNED_SERVICE_NOT_HEALTHY")
            if row[6] > 0:
                self.guard.verify_container_cgroup(row[6], self.scope["guardScope"])
            output.append(
                {
                    "id": cid,
                    "service": service,
                    "imageReference": row[1],
                    "imageId": row[2],
                    "state": row[3],
                    "oomKilled": row[4],
                    "restartCount": row[5],
                    "pid": row[6],
                    "memory": row[7],
                    "memorySwap": row[8],
                    "nanoCpus": row[9],
                    "pidsLimit": row[10],
                    "user": row[11],
                }
            )
        services = [row["service"] for row in output]
        if not cleanup and len(services) != len(set(services)):
            raise RemoteRefused("DUPLICATE_OWNED_SERVICE_EXCEEDS_SCOPE")
        return output

    def wait_health(self, required):
        for _ in range(25):
            records = self.containers()
            if {row["service"] for row in records} - set(required):
                raise RemoteRefused("UNEXPECTED_OWNED_SERVICE_AT_PHASE")
            found = {}
            for row in records:
                if row["service"] in required:
                    found[row["service"]] = json.loads(
                        self.run(
                            [
                                "inspect",
                                "--format",
                                "{{json .State.Health.Status}}",
                                row["id"],
                            ]
                        )
                    )
            if (
                len(records) == len(required)
                and all(found.get(name) == "healthy" for name in required)
                and all(row["state"] == "running" for row in records)
            ):
                return records
            time.sleep(2)
        raise RemoteRefused("BOUNDED_HEALTH_TIMEOUT_NO_FIREWALL_WORKAROUND")

    def stop_own(self):
        result = {"volumesDeleted": False, "otherProjectsTouched": False}
        self.cleaning, self.cleanup_started = True, time.monotonic()
        try:
            owner_path = self.root / "owner.json"
            metadata = owner_path.lstat()
            if (
                owner_path.is_symlink()
                or not stat.S_ISREG(metadata.st_mode)
                or metadata.st_uid != 0
                or stat.S_IMODE(metadata.st_mode) != 0o600
                or json.loads(owner_path.read_text())
                != {
                    key: self.scope["guardScope"][key] for key in ["namespace", "owner"]
                }
            ):
                raise ValueError()
        except (OSError, ValueError):
            return {
                **result,
                "rootOwnershipVerified": False,
                "stopCommandsExecuted": False,
            }
        stopped = self.root / "safety-stopped.json"
        try:
            if not stopped.exists() and not stopped.is_symlink():
                new_file(
                    stopped,
                    encode(
                        {
                            "namespace": self.scope["guardScope"]["namespace"],
                            "owner": self.scope["guardScope"]["owner"],
                            "status": "SAFETY_STOPPED_REVIEW_REQUIRED",
                        }
                    ),
                )
        except OSError:
            result["persistentRestartBlockWrite"] = "NOT_CONFIRMED"
        result["persistentRestartBlock"] = (
            stopped.is_file() and not stopped.is_symlink()
        )
        try:
            if (self.root / "deployment-state.json").is_file():
                state = json.loads((self.root / "deployment-state.json").read_text())
                mappings = state["mappings"]
                if set(mappings) != set(self.scope["images"]) or any(
                    not re.fullmatch(r"sha256:[a-f0-9]{64}", value)
                    for value in mappings.values()
                ):
                    raise RemoteRefused("PERSISTED_IMAGE_MAPPING_INVALID")
                self.mappings = mappings
            rows = self.containers(cleanup=True)
            if rows:
                self.run(
                    ["stop", "--time", "20"] + [row["id"] for row in rows], timeout=90
                )
            result["stoppedContainers"] = [row["id"] for row in rows]
        except Exception as error:  # noqa: BLE001 -- failed identity checks never broaden the stop target
            result["containerStop"] = "NOT_CONFIRMED"
            if isinstance(error, (RemoteRefused, self.guard.GuardRefused)) and str(
                error
            ) in {
                "CONTAINER_OWNER_IMAGE_OOM_OR_RESTART_MISMATCH",
                "GUARD_CONTAINER_CGROUP_INVALID",
            }:
                result["ownUnitControl"] = "REFUSED_OBSERVED_FOREIGN_CONTAINER"
                return result
        units = SYSTEMD
        unit, slice_path = (
            units / self.scope["unitName"],
            units / self.scope["sliceName"],
        )
        expected = unit_text(self.scope, sys.executable)
        owned_units = all(
            path.is_file()
            and not path.is_symlink()
            and path.stat().st_uid == 0
            and stat.S_IMODE(path.stat().st_mode) == 0o600
            and digest(path) == hashlib.sha256(data).hexdigest()
            for path, data in [(unit, expected[0]), (slice_path, expected[1])]
        )
        link = units / "multi-user.target.wants" / self.scope["unitName"]
        safe_link = not (link.exists() or link.is_symlink()) or (
            link.is_symlink() and link.resolve() == unit
        )
        if owned_units and safe_link:
            try:
                self.host(
                    ["/usr/bin/systemctl", "stop", self.scope["unitName"]], timeout=45
                )
                result["ownUnitStopped"] = True
                self.host(
                    ["/usr/bin/systemctl", "disable", self.scope["unitName"]],
                    timeout=15,
                )
                result["ownUnitDisabled"] = not (link.exists() or link.is_symlink())
            except Exception:  # noqa: BLE001 -- no global or fallback service action
                result.setdefault("ownUnitStopped", False)
                result.setdefault("ownUnitDisabled", False)
        else:
            result["ownUnitControl"] = "NOT_CONFIRMED_OWNER_AND_FULL_SHA"
        return result


def install_binaries(runner, manifest):
    root = runner.root
    files = {row["name"]: row for row in manifest["hostEngine"]["binaryFiles"]}
    if set(files) != {
        "containerd",
        "runc",
        "containerd-shim-runc-v2",
        "docker",
        "docker-proxy",
        "ctr",
        "dockerd",
        "docker-init",
    }:
        raise RemoteRefused("EXACT_STATIC_BINARY_SET_REQUIRED")
    tgz = root / "bundle/host/docker-29.9.2.tgz"
    if digest(tgz) != manifest["hostEngine"]["archiveSHA256"]:
        raise RemoteRefused("STATIC_TGZ_SHA_MISMATCH")
    seen = set()
    with tarfile.open(tgz, "r:gz") as archive:
        for item in archive:
            if item.isdir() and item.name.rstrip("/") == "docker":
                continue
            name = item.name.removeprefix("docker/")
            if (
                name not in files
                or name in seen
                or item.type not in {tarfile.REGTYPE, tarfile.AREGTYPE}
                or item.size != files[name]["bytes"]
            ):
                raise RemoteRefused("STATIC_TGZ_MEMBER_MISMATCH")
            with archive.extractfile(item) as source:
                receive(
                    source, root / "engine/bin" / name, item.size, files[name]["sha256"]
                )
            os.chmod(root / "engine/bin" / name, 0o755)
            seen.add(name)
    if seen != set(files):
        raise RemoteRefused("STATIC_BINARY_MISSING")
    plugin = root / "bundle/host/docker-compose"
    if (
        digest(plugin) != manifest["composePlugin"]["sha256"]
        or plugin.stat().st_size != manifest["composePlugin"]["bytes"]
    ):
        raise RemoteRefused("COMPOSE_PLUGIN_SHA_MISMATCH")
    new_file(root / "engine/bin/docker-compose", plugin.read_bytes(), 0o755)
    new_file(
        root / "engine/cli/config.json",
        encode({"cliPluginsExtraDirs": [str(root / "engine/bin")]}),
    )
    new_file(
        root / "engine/daemon.json",
        encode(
            {"log-driver": "json-file", "log-opts": {"max-size": "5m", "max-file": "3"}}
        ),
    )


def load_images(runner, manifest):
    from scripts.staging_v2.image_archive import verify_archive

    for key, expected in runner.scope["images"].items():
        path = runner.root / "bundle/images" / (key + ".docker.tar")
        verify_archive(
            path,
            expected["configDigest"],
            SOURCE if key == "lensflow-api" else None,
            expected_rootfs=expected["rootfsDiffIds"],
        )
        runner.run(["image", "load", "--input", str(path)], timeout=180)
    ids = set(runner.run(["image", "ls", "-aq", "--no-trunc"]).decode().split())
    if len(ids) != 3:
        raise RemoteRefused("ONLY_THREE_IMPORTED_IMAGES_EXPECTED")
    for index, image in enumerate(sorted(ids)):
        inspected = json.loads(runner.run(["image", "inspect", image]))[0]
        if inspected.get("Os") != "linux" or inspected.get("Architecture") != "amd64":
            raise RemoteRefused("IMPORTED_IMAGE_PLATFORM_MISMATCH")
        saved = runner.root / "verification" / (str(index) + ".docker.tar")
        runner.run(["image", "save", "--output", str(saved), image], timeout=180)
        parsed = verify_archive(saved)
        matches = [
            key
            for key, expected in runner.scope["images"].items()
            if expected["configDigest"] == parsed["configDigest"]
            and expected["rootfsDiffIds"] == parsed["rootfsDiffIds"]
        ]
        if len(matches) != 1:
            raise RemoteRefused("IMPORTED_CONFIG_DIFFID_MAPPING_MISMATCH")
        key = matches[0]
        if key == "lensflow-api":
            verify_archive(
                saved,
                runner.scope["images"][key]["configDigest"],
                SOURCE,
                expected_rootfs=runner.scope["images"][key]["rootfsDiffIds"],
            )
        runner.mappings[key] = image
    if set(runner.mappings) != set(runner.scope["images"]):
        raise RemoteRefused("IMPORTED_MAPPING_INCOMPLETE")
    new_file(
        runner.root / "deployment-state.json",
        encode(
            {"mappings": runner.mappings, "sourceSHA256": SOURCE, "accepted": False}
        ),
    )
    runner.emit(
        "public",
        {
            "stage": "verified-import-config-diffids",
            "mappings": runner.mappings,
            "sourceSHA256": SOURCE,
        },
    )


def deploy(runner, stream):
    scope, root = runner.scope, runner.root
    runner.baseline = runner.guard.initial_check(scope["guardScope"])
    if os.geteuid() != 0 or root.exists() or root.is_symlink():
        raise RemoteRefused("NEW_ROOT_ONLY_REQUIRED")
    units = SYSTEMD
    for path in [
        units / scope["unitName"],
        units / scope["sliceName"],
        units / "multi-user.target.wants" / scope["unitName"],
    ]:
        if path.exists() or path.is_symlink():
            raise RemoteRefused("NEW_UNIT_AND_ENABLE_PATHS_REQUIRED")
    root.mkdir(mode=0o700)
    new_file(
        root / "owner.json",
        encode({key: scope["guardScope"][key] for key in ["namespace", "owner"]}),
    )
    new_file(root / "deployment-identity.json", encode(scope))
    for name in [
        "archives",
        "bundle",
        "tools",
        "engine",
        "private",
        "verification",
        "logs",
    ]:
        (root / name).mkdir(mode=0o700)
    (root / "engine/cli").mkdir(mode=0o700)
    (root / "engine/bin").mkdir(mode=0o700)
    new_file(root / "verification/host-baseline.json", encode(runner.baseline))
    runner.emit("ready", {"nonce": scope["nonce"]})
    candidate = root / "archives/candidate.tar"
    receive(
        stream, candidate, scope["candidate"]["bytes"], scope["candidate"]["sha256"]
    )
    operations = root / "archives/operations.tar"
    receive(
        stream, operations, scope["operations"]["bytes"], scope["operations"]["sha256"]
    )
    records, packaged = candidate_records(candidate, scope)
    extract_files(candidate, root / "bundle", records)
    extract_files(
        operations,
        root / "tools",
        {row["path"]: row for row in scope["operations"]["files"]},
        mandatory_modes=True,
    )
    # Host ancestors remain 0700. Only the readonly, public leaf bind is readable
    # inside the nonroot operator container; no private directory is mounted.
    os.chmod(root / "tools/scripts/staging_deploy_v3", 0o755)
    sys.path.insert(0, str(root / "tools"))
    runner.checkpoint("received-and-extracted-approved-files")
    install_binaries(runner, packaged)
    service, slice_data = unit_text(scope, sys.executable)
    new_file(SYSTEMD / scope["unitName"], service)
    new_file(SYSTEMD / scope["sliceName"], slice_data)
    runner.host(["/usr/bin/systemctl", "daemon-reload"])
    runner.host(["/usr/bin/systemctl", "start", scope["unitName"]])
    for _ in range(30):
        if (root / "engine/docker.sock").exists():
            try:
                info = json.loads(
                    runner.run(["info", "--format", "{{json .}}"], timeout=10)
                )
                if (
                    info.get("DockerRootDir") != str(root / "engine/data")
                    or info.get("OSType") != "linux"
                    or info.get("Architecture") not in {"amd64", "x86_64"}
                ):
                    raise RemoteRefused("EXACT_NEW_DAEMON_REQUIRED")
                break
            except RemoteRefused as error:
                if str(error) != "OWNED_COMMAND_FAILED":
                    raise
        time.sleep(1)
    else:
        raise RemoteRefused("NEW_DAEMON_START_FAILED_NO_FALLBACK")
    runner.checkpoint("own-daemon-only")
    load_images(runner, packaged)
    runner.checkpoint("images-imported")
    private = runtime_credentials(scope, runner.mappings)
    template = root / "bundle/config/deploy/staging-v3/compose.local.yml"
    raw = runner.run(
        [
            "compose",
            "--project-name",
            scope["guardScope"]["namespace"],
            "--profile",
            "tools",
            "-f",
            str(template),
            "config",
            "--no-interpolate",
            "--format",
            "json",
        ]
    )
    config = render_values(json.loads(raw), private["environment"])
    for index, name in enumerate(["isolated", "edge"]):
        config["networks"][name]["ipam"] = {
            "driver": "default",
            "config": [{"subnet": scope["guardScope"]["subnets"][index]}],
        }
    runner.compose = config
    resolved = json.loads(runner.compose_run(["config", "--format", "json"]))
    compose_policy(resolved, scope, private["environment"])
    settings = resolved["services"]["api"]["environment"]
    new_file(root / "private/runtime.json", encode({**private, "settings": settings}))
    runner.emit("private", private)
    runner.compose_run(["up", "-d", "--no-build", "--no-deps", "--pull", "never", "db"])
    runner.wait_health(["db"])
    runner.checkpoint("postgres-running")
    migration = runner.compose_run(
        ["run", "--rm", "--no-deps", "--pull", "never", "migrate"], timeout=120
    )
    proofs = [
        json.loads(line)
        for line in migration.decode().splitlines()
        if line.startswith(('{"currentDatabaseOID"', '{"status":"VERIFIED_MIGRATION"'))
    ]
    if not proofs:
        raise RemoteRefused("REAL_EMPTY_DATABASE_MIGRATION_PROOF_REQUIRED")
    runner.emit("public", {"stage": "verified-migration", "proof": proofs})
    runner.checkpoint("migration-completed")
    for service, required in [
        ("api", ["db", "api"]),
        ("proxy", ["db", "api", "proxy"]),
    ]:
        runner.compose_run(
            ["up", "-d", "--no-build", "--no-deps", "--pull", "never", service]
        )
        runner.wait_health(required)
        runner.checkpoint(service + "-healthy")
    ns = scope["guardScope"]["namespace"]
    args = [
        "run",
        "--rm",
        "-i",
        "--network",
        ns + "_isolated",
        "--user",
        "10001:10001",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges:true",
        "--memory",
        "256m",
        "--memory-swap",
        "256m",
        "--cpus",
        "0.5",
        "--pids-limit",
        "64",
    ]
    for key, value in {
        "com.docker.compose.project": ns,
        "com.docker.compose.service": "operator",
        "lensflow.s1.owner": scope["guardScope"]["owner"],
        "lensflow.v2.source": SOURCE,
        "lensflow.deploy.generation": "v3",
    }.items():
        args += ["--label", key + "=" + value]
    args += [
        "--mount",
        "type=volume,source=" + ns + "_media,target=/srv/lensflow/media,readonly",
        "--mount",
        "type=bind,source="
        + str(root / "tools/scripts/staging_deploy_v3")
        + ",target=/app/scripts/staging_deploy_v3,readonly",
        runner.mappings["lensflow-api"],
        "python",
        "/app/scripts/staging_deploy_v3/business_driver.py",
    ]
    payload = {
        "settings": settings,
        "accounts": private["accounts"],
        "scopeEnvironment": {
            "S1_NAMESPACE": ns,
            "S1_OWNER_MARKER": scope["guardScope"]["owner"],
            "S1_WORKERS": "1",
            "LENSFLOW_SOURCE_SHA256": SOURCE,
        },
        "allowSyntheticDelivery": scope["allowSyntheticDelivery"],
    }
    business = json.loads(runner.run(args, encode(payload), timeout=360))
    if business.get("status") != "VERIFIED_V3_LOCAL_BOUNDED_E2E":
        raise RemoteRefused("REAL_REMOTE_BOUNDED_E2E_FAILED")
    new_file(root / "verification/business.json", encode(business))
    runner.emit("public", {"stage": "real-pg-api-nginx-business", "business": business})
    final = runner.wait_health(["db", "api", "proxy"])
    runner.checkpoint("final-business-health")
    link = SYSTEMD / "multi-user.target.wants" / scope["unitName"]
    if link.exists() or link.is_symlink():
        raise RemoteRefused("OWN_ENABLE_LINK_ALREADY_EXISTS")
    runner.host(["/usr/bin/systemctl", "enable", scope["unitName"]])
    if not link.is_symlink() or link.resolve() != SYSTEMD / scope["unitName"]:
        raise RemoteRefused("EXACT_OWN_ENABLE_LINK_REQUIRED")
    new_file(
        root / "accepted.json",
        encode(
            {
                "sourceSHA256": SOURCE,
                "mappings": runner.mappings,
                "containers": final,
                "namespace": ns,
            }
        ),
    )
    runner.checkpoint("own-persistence-configured")
    return {
        "status": "VERIFIED_REMOTE_BOUNDED_E2E",
        "sourceSHA256": SOURCE,
        "mappings": runner.mappings,
        "containers": final,
        "wholeServerRestartExecuted": False,
    }


def watch_event(scope, snapshot, records):
    """Project an already validated snapshot within the native watch wire budget."""
    resources = snapshot["resources"]
    event = {
        "stage": "watch-own-health",
        "containers": records,
        "guard": {
            "observedAtUTC": snapshot["observedAtUTC"],
            "snapshotSHA256": hashlib.sha256(encode(snapshot)).hexdigest(),
            "minMemAvailableBytes": min(
                sample["memAvailableBytes"] for sample in resources["samples"]
            ),
            "diskAvailableBytes": resources["diskAvailableBytes"],
            "cpuBusyPercent": resources["cpuBusyPercent"],
            "latest": {
                key: resources["samples"][-1][key]
                for key in ("oomKill", "swapIn", "swapOut", "swapUsedBytes")
            },
        },
    }
    wire = b"LENSFLOW_V3_FRAME " + encode(
        {"nonce": scope["nonce"], "kind": "public", "value": event}
    )
    if len(wire) > WATCH_EVENT_BYTES:
        raise RemoteRefused("WATCH_EVENT_OUTPUT_BUDGET")
    return event


def watch(runner, stream):
    root = runner.root
    accepted = json.loads((root / "accepted.json").read_text())
    owner = json.loads((root / "owner.json").read_text())
    if (
        owner
        != {key: runner.scope["guardScope"][key] for key in ["namespace", "owner"]}
        or accepted["sourceSHA256"] != SOURCE
    ):
        raise RemoteRefused("ACCEPTED_OWN_DEPLOYMENT_REQUIRED")
    runner.mappings = accepted["mappings"]
    initial = json.loads((root / "verification/host-baseline.json").read_text())
    runner.baseline = initial
    runner.emit("ready", {"nonce": runner.scope["nonce"], "mode": "watch"})
    while time.monotonic() - runner.started < runner.scope["maxSessionSeconds"]:
        try:
            snapshot = runner.checkpoint("watch")
            records = runner.containers(healthy=True)
        except RemoteRefused as error:
            if str(error) == "SESSION_TIME_LIMIT":
                return {
                    "status": "VERIFIED_REMOTE_WATCH_COMPLETED",
                    "endReason": "WATCH_TIME_LIMIT_SERVICES_RETAINED",
                }
            raise
        if {row["service"] for row in records} != {"api", "db", "proxy"}:
            raise RemoteRefused("WATCH_EXPECTS_THREE_SERVICES")
        runner.emit("public", watch_event(runner.scope, snapshot, records))
        remaining = max(
            0, runner.scope["maxSessionSeconds"] - (time.monotonic() - runner.started)
        )
        readable, _, _ = select.select(
            [stream], [], [], min(WATCH_POLL_SECONDS, remaining)
        )
        if readable:
            if stream.read(1):
                raise RemoteRefused("WATCH_UNEXPECTED_STDIN_DATA")
            return {
                "status": "VERIFIED_REMOTE_WATCH_COMPLETED",
                "endReason": "WATCH_NORMAL_EOF_SERVICES_RETAINED",
            }
    return {
        "status": "VERIFIED_REMOTE_WATCH_COMPLETED",
        "endReason": "WATCH_TIME_LIMIT_SERVICES_RETAINED",
    }


def main(scope, stream, emit):
    seconds = validate_scope(scope)
    scope = {**scope, "maxSessionSeconds": seconds}
    runner = Runner(scope, emit)

    def interrupted(_signal, _frame):
        raise RemoteRefused("DEPLOYMENT_SESSION_INTERRUPTED")

    if scope["mode"] == "deploy":
        signal.signal(signal.SIGALRM, interrupted)
        signal.signal(signal.SIGHUP, interrupted)
        signal.alarm(max(1, seconds - 90))
    try:
        if scope["mode"] == "deploy":
            # The baseline is persisted only under the newly owned root, never elsewhere.
            result = deploy(runner, stream)
        else:
            result = watch(runner, stream)
        emit("result", result)
    except Exception as error:  # noqa: BLE001 -- public evidence never includes raw SQL/command errors
        if scope["mode"] == "watch" and isinstance(
            error, (BrokenPipeError, ConnectionResetError)
        ):
            # A normal native tunnel disconnect is not a resource/health failure.
            return
        if scope["mode"] == "deploy":
            signal.alarm(0)
            signal.signal(signal.SIGHUP, signal.SIG_IGN)
        try:
            cleanup = (
                runner.stop_own() if runner.root.exists() else {"ownRootCreated": False}
            )
        except Exception:  # noqa: BLE001 -- cleanup diagnostics must not leak; never broaden targets
            cleanup = {
                "status": "SAFE_STOP_NOT_CONFIRMED_REVIEW_REQUIRED",
                "volumesDeleted": False,
                "otherProjectsTouched": False,
            }
        emit(
            "result",
            {
                "status": "SAFETY_STOPPED",
                "reason": str(error)
                if isinstance(error, (RemoteRefused, runner.guard.GuardRefused))
                and re.fullmatch(r"[A-Z][A-Z0-9_]{1,119}", str(error))
                else "REMOTE_OPERATION_REFUSED",
                "cleanup": cleanup,
            },
        )
    finally:
        if scope["mode"] == "deploy":
            signal.alarm(0)
