"""Read-only system Engine inventory. Importing performs no collection."""

import datetime
import http.client
import ipaddress
import json
import os
import platform
import re
import signal
import socket
import stat
import time

FRAME = "LENSFLOW_V3_ENGINE_RESOURCES "
SCOPE = "S1_V3_SYSTEM_ENGINE_RESOURCE_INVENTORY"
TARGET = "lensflow_s1_0c7fcf11b75cf206"
SOCKET = "/run/docker.sock"
FIELDS = {
    "info": (
        "ID",
        "ServerVersion",
        "DockerRootDir",
        "Driver",
        "CgroupDriver",
        "OSType",
        "Architecture",
        "Containers",
        "ContainersRunning",
        "ContainersStopped",
        "Images",
        "NCPU",
        "MemTotal",
    ),
    "version": ("Version", "ApiVersion", "MinAPIVersion", "Os", "Arch"),
}
ENDPOINTS = {"/version", "/info", "/containers/json?all=1", "/networks", "/volumes"}
MAX_BODY = 1048576
MAX_RECORDS = 128
IMPORT_RESERVE = 8 * 1024**3


class Refused(Exception):
    pass


class Deadline(BaseException):
    pass


def text(value):
    if isinstance(value, str) and (
        "-----BEGIN" in value
        or re.search(r"(?i)bearer\s|eyJ[A-Za-z0-9_-]{15,}\.", value)
    ):
        raise Refused("SENSITIVE_METADATA_REFUSED")
    if (
        not isinstance(value, str)
        or len(value) > 512
        or any(ord(c) < 32 for c in value)
    ):
        raise Refused("INVALID_METADATA_FIELD")
    return value


def labels(row):
    raw = row.get("Labels")
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise Refused("INVALID_RESOURCE_LABELS")
    return {
        "project": text(raw["com.docker.compose.project"])
        if "com.docker.compose.project" in raw
        else None,
        "owner": text(raw["lensflow.s1.owner"]) if "lensflow.s1.owner" in raw else None,
    }


class UnixHTTP(http.client.HTTPConnection):
    def __init__(self):
        super().__init__("localhost", timeout=3)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(3)
        self.sock.connect(SOCKET)


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Refused("DUPLICATE_JSON_FIELD")
        result[key] = value
    return result


def get(endpoint, api=None):
    if endpoint not in ENDPOINTS or (
        api is not None and not re.fullmatch(r"1\.[0-9]{1,3}", api)
    ):
        raise Refused("READONLY_ENDPOINT_REFUSED")
    connection = UnixHTTP()
    try:
        connection.request("GET", ("/v" + api if api else "") + endpoint)
        response = connection.getresponse()
        if response.status != 200:
            raise Refused(
                "ENGINE_PERMISSION_DENIED"
                if response.status in {401, 403}
                else "ENGINE_HTTP_FAILED"
            )
        if response.getheader("Content-Encoding", "identity") != "identity":
            raise Refused("ENCODED_RESPONSE_REFUSED")
        body = response.read(MAX_BODY + 1)
        if len(body) > MAX_BODY:
            raise Refused("ENGINE_RESPONSE_TRUNCATED")
        return json.loads(
            body,
            object_pairs_hook=unique,
            parse_constant=lambda _: (_ for _ in ()).throw(Refused("NONFINITE_JSON")),
        )
    except PermissionError:
        raise Refused("ENGINE_PERMISSION_DENIED") from None
    except (OSError, http.client.HTTPException, ValueError):
        raise Refused("ENGINE_QUERY_FAILED") from None
    finally:
        connection.close()


def selected(raw, fields):
    if not isinstance(raw, dict):
        raise Refused("INVALID_ENGINE_METADATA")
    result = {}
    for key in fields:
        if key not in raw:
            continue
        value = raw[key]
        if type(value) is int and 0 <= value < 2**63:
            result[key] = value
        else:
            result[key] = text(value)
    return result


def project(kind, raw):
    if kind == "volumes":
        if not isinstance(raw, dict) or "Volumes" not in raw:
            raise Refused("MISSING_VOLUME_LIST")
        warnings = raw.get("Warnings")
        if warnings:
            raise Refused("VOLUME_LIST_HAS_WARNINGS")
        raw = raw["Volumes"]
        if raw is None:
            raw = []  # Docker's explicit Volumes:null represents no volumes.
    if not isinstance(raw, list):
        raise Refused("MISSING_RESOURCE_LIST")
    result = {
        "status": "COMPLETE",
        "count": len(raw),
        "truncated": len(raw) > MAX_RECORDS,
        "records": [],
    }
    if result["truncated"]:
        result["status"] = "TRUNCATED"
    seen = set()
    for item in raw[:MAX_RECORDS]:
        if not isinstance(item, dict):
            raise Refused("INVALID_RESOURCE_RECORD")
        row = labels(item)
        if kind == "containers":
            if not isinstance(item.get("Names"), list) or len(item["Names"]) > 16:
                raise Refused("INVALID_CONTAINER_NAMES")
            row.update(
                id=text(item["Id"]),
                names=[text(n) for n in item["Names"]],
                state=text(item["State"]),
                imageID=text(item["ImageID"]),
            )
            identity = row["id"]
        elif kind == "networks":
            row.update(
                id=text(item["Id"]),
                name=text(item["Name"]),
                driver=text(item["Driver"]),
                subnets=[],
            )
            if not isinstance(item.get("IPAM"), dict) or "Config" not in item["IPAM"]:
                raise Refused("MISSING_NETWORK_IPAM")
            config = item["IPAM"]["Config"]
            if config is not None and not isinstance(config, list):
                raise Refused("INVALID_NETWORK_IPAM")
            for entry in config or []:
                if "Subnet" in entry:
                    row["subnets"].append(
                        str(ipaddress.ip_network(entry["Subnet"], strict=False))
                    )
            identity = row["id"]
        else:
            row.update(name=text(item["Name"]), driver=text(item["Driver"]))
            identity = row["name"]
        if identity in seen:
            raise Refused("DUPLICATE_RESOURCE_ID")
        seen.add(identity)
        result["records"].append(row)
    return result


def initial():
    return {
        "scope": SCOPE,
        "nonce": "__NONCE__",
        "status": "PARTIAL_ENGINE_INVENTORY",
        "remoteStateWrites": 0,
        "automaticRetry": False,
        "oldPreflightReused": False,
        "elapsedSeconds": 0.0,
        "identity": {},
        "targetNamespace": TARGET,
        "engine": {},
        "disk": {},
        "containers": {},
        "networks": {},
        "volumes": {},
        "namespaceConflict": "UNKNOWN",
        "inventoryComplete": False,
        "writeAdmission": "NOT_AUTHORIZED",
        "systemEngineVerified": False,
    }


def collect(result):
    result["identity"] = {
        "hostname": platform.node(),
        "uid": os.geteuid(),
        "architecture": platform.machine(),
        "observedAtUTC": datetime.datetime.now(datetime.UTC).isoformat(),
    }
    if (
        result["identity"]["hostname"] != "iZ7xvc6kgcbss4vkj304raZ"
        or result["identity"]["uid"] != 0
        or result["identity"]["architecture"] != "x86_64"
    ):
        raise Refused("HOST_IDENTITY_MISMATCH")
    try:
        meta = os.lstat(SOCKET)
    except PermissionError:
        raise Refused("SYSTEM_SOCKET_PERMISSION_DENIED") from None
    except OSError:
        raise Refused("SYSTEM_SOCKET_UNAVAILABLE") from None
    if not stat.S_ISSOCK(meta.st_mode) or meta.st_uid != 0:
        raise Refused("SYSTEM_SOCKET_IDENTITY_REFUSED")
    version = get("/version")
    result["engine"]["version"] = selected(version, FIELDS["version"])
    api = version.get("ApiVersion")
    if not isinstance(api, str) or not re.fullmatch(r"1\.[0-9]{1,3}", api):
        raise Refused("ENGINE_API_VERSION_UNKNOWN")
    info = get("/info", api)
    result["engine"]["info"] = selected(info, FIELDS["info"])
    missing = [key for key in FIELDS["info"] if key not in result["engine"]["info"]]
    result["engine"]["missingFields"] = missing
    result["systemEngineVerified"] = (
        not missing
        and bool(info.get("ID"))
        and info.get("OSType") == "linux"
        and info.get("Architecture") in {"x86_64", "amd64"}
        and version.get("Os") == "linux"
        and version.get("Arch") == "amd64"
    )
    root = info.get("DockerRootDir")
    if not isinstance(root, str) or not root.startswith("/") or "\x00" in root:
        raise Refused("ENGINE_STORAGE_ROOT_UNKNOWN")
    for kind, path in (("deploymentFilesystem", "/opt"), ("engineFilesystem", root)):
        try:
            disk = os.statvfs(path)
            free = disk.f_bavail * disk.f_frsize
            result["disk"][kind] = {
                "path": path,
                "availableBytes": free,
                "requiredReserveBytes": IMPORT_RESERVE,
                "meetsPlanningReserve": free >= IMPORT_RESERVE,
                "device": os.stat(path).st_dev,
            }
        except OSError:
            result["disk"][kind] = {
                "status": "NOT_VERIFIED",
                "errorCode": "DISK_METADATA_UNAVAILABLE",
            }
    for kind, endpoint in (
        ("containers", "/containers/json?all=1"),
        ("networks", "/networks"),
        ("volumes", "/volumes"),
    ):
        try:
            result[kind] = project(kind, get(endpoint, api))
        except Exception as error:  # noqa: BLE001 -- component failures are projected to fixed codes
            result[kind] = {
                "status": "NOT_VERIFIED",
                "count": None,
                "truncated": isinstance(error, Refused)
                and str(error) == "ENGINE_RESPONSE_TRUNCATED",
                "records": [],
                "errorCode": str(error)
                if isinstance(error, Refused)
                else "RESOURCE_PROJECTION_FAILED",
            }
    complete = result["systemEngineVerified"] and all(
        result[k].get("status") == "COMPLETE"
        for k in ("containers", "networks", "volumes")
    )
    if complete:
        if result["containers"]["count"] != info["Containers"]:
            result["errorCode"] = "ENGINE_RESOURCE_COUNT_CHANGED"
            return
        rows = [
            r
            for k in ("containers", "networks", "volumes")
            for r in result[k]["records"]
        ]
        result["namespaceConflict"] = any(
            r.get("project") == TARGET
            or any(n.lstrip("/").startswith(TARGET) for n in r.get("names", []))
            or r.get("name", "").startswith(TARGET)
            for r in rows
        )
        result["unknownOwnershipCount"] = sum(
            1
            for r in rows
            if not r.get("owner")
            and not r.get("project")
            and r.get("name") not in {"bridge", "host", "none"}
        )
        result["inventoryComplete"] = True
        result["status"] = "ENGINE_RESOURCE_INVENTORY_VERIFIED"


def main():
    start = time.monotonic()
    result = initial()

    def alarm(*_):
        raise Deadline()

    try:
        signal.signal(signal.SIGALRM, alarm)
        signal.alarm(60)
        collect(result)
    except Deadline:
        result["errorCode"] = "INVENTORY_TIME_LIMIT"
    except Exception as error:  # noqa: BLE001 -- component failures are projected to fixed codes
        result["errorCode"] = (
            str(error) if isinstance(error, Refused) else "INVENTORY_COLLECTION_FAILED"
        )
    finally:
        signal.alarm(0)
        result["elapsedSeconds"] = round(time.monotonic() - start, 3)
        encoded = json.dumps(result, separators=(",", ":"), allow_nan=False)
        if len(encoded.encode()) > 65536:
            identity = result["identity"]
            result = initial()
            result["identity"] = identity
            result["errorCode"] = "PROJECTED_OUTPUT_TRUNCATED"
            encoded = json.dumps(result, separators=(",", ":"))
        print(FRAME + encoded, flush=True)


if __name__ == "__main__":
    main()

# LOCAL_ONLY
from pathlib import Path

PROGRAM = Path(__file__).read_text(encoding="utf-8").split("# LOCAL_ONLY")[0]
