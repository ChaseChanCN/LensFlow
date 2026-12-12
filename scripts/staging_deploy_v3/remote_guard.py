"""Read-only Linux host admission and before/after checks for exact V3 scope.

No SSH, service control, SQL, credentials, business HTTP, configuration writes or
Docker commands are implemented here. ``snapshot`` only exports projected data;
raw command output and process argv stay in memory and are never returned.
"""

import hashlib
import ipaddress
import json
import math
import os
import platform
import re
import selectors
import shlex
import signal
import socket
import stat
import subprocess
import time
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path


class GuardRefused(RuntimeError):
    """A fixed, non-sensitive error code; no subprocess diagnostics escape."""


EXPECTED_HOST = "iZ7xvc6kgcbss4vkj304raZ"
ROOT = "/opt/lensflow-staging-v3"
PORT = 47115
GIB = 1024**3
CRITICAL_PORTS = (22, 25, 80, 143, 443, 993, 3306)
SERVICE_IDS = {
    "nginx": {"nginx.service"},
    "mysql": {"mysqld.service", "mysql.service", "mariadb.service"},
    "postfix": {"postfix.service"},
    "dovecot": {"dovecot.service"},
    "ssh": {"ssh.service", "sshd.service"},
}
DOCKER_UNIT_IDS = frozenset({"docker.service", "docker.socket", "containerd.service"})
UNIT_CORE_FIELDS = ("Id", "LoadState", "ActiveState", "SubState")
ENV = {
    "PATH": "/usr/sbin:/usr/bin:/sbin:/bin",
    "LANG": "C",
    "LC_ALL": "C",
    "HOME": "/nonexistent",
    "SYSTEMD_COLORS": "0",
    "SYSTEMD_PAGER": "cat",
}
COMMANDS = {
    "services": (
        ("/usr/bin/systemctl", "/bin/systemctl"),
        (
            "show",
            "--no-pager",
            "--property=Id,LoadState,ActiveState,SubState,NRestarts",
            "nginx.service",
            "mysqld.service",
            "postfix.service",
            "dovecot.service",
            "ssh.service",
        ),
    ),
    "docker_units": (
        ("/usr/bin/systemctl", "/bin/systemctl"),
        (
            "show",
            "--no-pager",
            "--property=Id,LoadState,ActiveState,SubState,NRestarts",
            "docker.service",
            "docker.socket",
            "containerd.service",
        ),
    ),
    "listeners": (("/usr/bin/ss", "/usr/sbin/ss", "/bin/ss"), ("-H", "-lnt")),
    "routes": (
        ("/usr/sbin/ip", "/usr/bin/ip", "/sbin/ip"),
        ("-j", "-4", "route", "show", "table", "all"),
    ),
    "addresses": (
        ("/usr/sbin/ip", "/usr/bin/ip", "/sbin/ip"),
        ("-j", "address", "show"),
    ),
    "iptables": (("/usr/sbin/iptables-save", "/sbin/iptables-save"), ()),
    "nft": (("/usr/sbin/nft", "/sbin/nft"), ("-j", "list", "ruleset")),
}


def _refuse(code):
    raise GuardRefused(code)


def _fixed_errors(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except GuardRefused:
            raise
        except (
            OSError,
            ValueError,
            TypeError,
            LookupError,
            ArithmeticError,
            AttributeError,
            subprocess.SubprocessError,
        ):
            raise GuardRefused("GUARD_INPUT_OR_COLLECTION_INVALID") from None

    return wrapped


def _digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


@_fixed_errors
def validate_scope(scope):
    if not isinstance(scope, dict) or set(scope) != {
        "namespace",
        "owner",
        "root",
        "loopbackPort",
        "subnets",
    }:
        _refuse("GUARD_SCOPE_INVALID")
    if (
        not isinstance(scope["namespace"], str)
        or not re.fullmatch(r"lensflow_s1_[0-9a-f]{16}", scope["namespace"])
        or not isinstance(scope["owner"], str)
        or not re.fullmatch(r"s1-owned:[0-9a-f]{64}", scope["owner"])
        or scope["root"] != ROOT
        or type(scope["loopbackPort"]) is not int
        or scope["loopbackPort"] != PORT
        or not isinstance(scope["subnets"], list)
        or len(scope["subnets"]) != 2
    ):
        _refuse("GUARD_SCOPE_INVALID")
    allowed = [
        ipaddress.ip_network(x)
        for x in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ]
    try:
        networks = [ipaddress.ip_network(x, strict=True) for x in scope["subnets"]]
    except (TypeError, ValueError):
        _refuse("GUARD_SUBNET_INVALID")
    if any(
        not isinstance(n, ipaddress.IPv4Network)
        or n.prefixlen != 28
        or str(n) != raw
        or not any(n.subnet_of(a) for a in allowed)
        for n, raw in zip(networks, scope["subnets"], strict=True)
    ) or networks[0].overlaps(networks[1]):
        _refuse("GUARD_SUBNET_INVALID")
    return {"scopeSHA256": _digest(scope), "unit": _unit(scope), "slice": _slice(scope)}


def _unit(scope):
    return "lensflow-v3-" + scope["namespace"][-16:] + ".service"


def _slice(scope):
    return "lensflowv3" + scope["namespace"][-16:] + ".slice"


def _read(path, limit=65536):
    try:
        with open(path, "rb") as f:
            data = f.read(limit + 1)
    except OSError:
        _refuse("GUARD_READ_FAILED")
    if len(data) > limit:
        _refuse("GUARD_READ_BUDGET")
    try:
        return data.decode("utf-8", errors="strict")
    except UnicodeError:
        _refuse("GUARD_READ_FORMAT")


def _command(key, *, optional=False, accept_nonzero=False):
    """Fixed argv only, bounded pipes/time, no inherited environment or shell."""
    choices, args = COMMANDS[key]
    binary = next(
        (p for p in choices if os.path.isfile(p) and os.access(p, os.X_OK)), None
    )
    if binary is None:
        if optional:
            return None
        _refuse("GUARD_COMMAND_UNAVAILABLE")
    try:
        proc = subprocess.Popen(
            [binary, *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=ENV,
            cwd="/",
            start_new_session=True,
        )
    except OSError:
        if optional:
            return None
        _refuse("GUARD_COMMAND_FAILED")
    selector = selectors.DefaultSelector()
    data = {"stdout": bytearray(), "stderr": bytearray()}
    deadline = time.monotonic() + 3.0
    try:
        for stream, name in [(proc.stdout, "stdout"), (proc.stderr, "stderr")]:
            selector.register(stream, selectors.EVENT_READ, name)
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                _refuse("GUARD_COMMAND_TIMEOUT")
            for selected, _ in selector.select(min(remaining, 0.1)):
                chunk = os.read(selected.fileobj.fileno(), 8192)
                if chunk:
                    data[selected.data].extend(chunk)
                    if sum(map(len, data.values())) > 2 * 1024**2:
                        _refuse("GUARD_COMMAND_OUTPUT_BUDGET")
                else:
                    selector.unregister(selected.fileobj)
        proc.wait(timeout=max(0.001, deadline - time.monotonic()))
        if proc.returncode and not accept_nonzero:
            if optional:
                return None
            _refuse("GUARD_COMMAND_FAILED")
        return data["stdout"].decode("utf-8", errors="strict")
    except (GuardRefused, subprocess.TimeoutExpired, UnicodeError):
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=1)
        if optional:
            return None
        _refuse("GUARD_COMMAND_BOUNDED_FAILURE")
    finally:
        selector.close()
        proc.stdout.close()
        proc.stderr.close()


def _uint(value, code="GUARD_METRIC_INVALID"):
    if type(value) is not int or not 0 <= value < 2**63:
        _refuse(code)
    return value


def _number(value, low=0, high=100):
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or not low <= value <= high
    ):
        _refuse("GUARD_METRIC_INVALID")
    return value


def _pressure(text):
    output = {}
    try:
        for line in text.splitlines():
            name, *parts = line.split()
            if name not in {"some", "full"} or name in output:
                _refuse("GUARD_PSI_INVALID")
            raw = dict(x.split("=", 1) for x in parts)
            if set(raw) != {"avg10", "avg60", "avg300", "total"}:
                _refuse("GUARD_PSI_INVALID")
            output[name] = {
                k: _number(float(raw[k])) for k in ("avg10", "avg60", "avg300")
            }
            output[name]["total"] = _uint(int(raw["total"]))
    except (ValueError, TypeError):
        _refuse("GUARD_PSI_INVALID")
    if "some" not in output:
        _refuse("GUARD_PSI_INVALID")
    return output


def _sample():
    mem = {}
    for line in _read("/proc/meminfo").splitlines():
        key, _, value = line.partition(":")
        if key in {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"}:
            if not re.fullmatch(r"\s*\d+ kB\s*", value):
                _refuse("GUARD_MEMORY_INVALID")
            mem[key] = int(value.split()[0]) * 1024
    if set(mem) != {"MemTotal", "MemAvailable", "SwapTotal", "SwapFree"}:
        _refuse("GUARD_MEMORY_INVALID")
    vm = {}
    for line in _read("/proc/vmstat", 262144).splitlines():
        fields = line.split()
        if fields and fields[0] in {"pswpin", "pswpout", "oom_kill"}:
            if len(fields) != 2 or not fields[1].isdigit():
                _refuse("GUARD_VMSTAT_INVALID")
            vm[fields[0]] = int(fields[1])
    if set(vm) != {"pswpin", "pswpout", "oom_kill"}:
        _refuse("GUARD_VMSTAT_INVALID")
    stat_lines = _read("/proc/stat", 262144).splitlines()
    cpu = stat_lines[0].split()
    if len(cpu) < 9 or cpu[0] != "cpu" or any(not x.isdigit() for x in cpu[1:]):
        _refuse("GUARD_CPU_INVALID")
    ticks = [
        int(x) for x in cpu[1:9]
    ]  # guest/guest_nice are already included in user/nice.
    return {
        "memTotalBytes": mem["MemTotal"],
        "memAvailableBytes": mem["MemAvailable"],
        "swapTotalBytes": mem["SwapTotal"],
        "swapUsedBytes": mem["SwapTotal"] - mem["SwapFree"],
        "swapIn": vm["pswpin"],
        "swapOut": vm["pswpout"],
        "oomKill": vm["oom_kill"],
        "cpuTotalTicks": sum(ticks),
        "cpuIdleTicks": ticks[3] + ticks[4],
        "cpuCount": sum(bool(re.match(r"cpu\d+ ", x)) for x in stat_lines),
        "psi": {
            name: _pressure(_read("/proc/pressure/" + name, 4096))
            for name in ("cpu", "memory", "io")
        },
    }


def _resource_snapshot():
    start = time.monotonic()
    first = _sample()
    time.sleep(1.0)
    second = _sample()
    elapsed = time.monotonic() - start
    if not 0 < elapsed <= 5:
        _refuse("GUARD_SAMPLE_WINDOW_INVALID")
    total = second["cpuTotalTicks"] - first["cpuTotalTicks"]
    idle = second["cpuIdleTicks"] - first["cpuIdleTicks"]
    if total <= 0 or not 0 <= idle <= total:
        _refuse("GUARD_CPU_INVALID")
    try:
        disk = os.statvfs("/")
    except OSError:
        _refuse("GUARD_DISK_INVALID")
    return {
        "samples": [first, second],
        "sampleElapsedSeconds": round(elapsed, 6),
        "cpuBusyPercent": round((total - idle) / total * 100, 6),
        "diskTotalBytes": disk.f_blocks * disk.f_frsize,
        "diskAvailableBytes": disk.f_bavail * disk.f_frsize,
    }


@_fixed_errors
def parse_units(text, *, services=True):
    records = {}
    for block in re.split(r"\n\s*\n", text.strip()):
        if not block:
            continue
        raw = {}
        for line in block.splitlines():
            key, separator, value = line.partition("=")
            if not separator or key in raw:
                _refuse("GUARD_UNIT_FORMAT")
            raw[key] = value
        required = set(UNIT_CORE_FIELDS) | ({"NRestarts"} if services else set())
        if not required.issubset(raw) or set(raw) - (
            set(UNIT_CORE_FIELDS) | {"NRestarts"}
        ):
            _refuse("GUARD_UNIT_FORMAT")
        if any(
            not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", raw[key])
            for key in UNIT_CORE_FIELDS[1:]
        ) or ("NRestarts" in raw and not re.fullmatch(r"\d+", raw["NRestarts"])):
            _refuse("GUARD_UNIT_FORMAT")
        if services:
            names = [name for name, ids in SERVICE_IDS.items() if raw["Id"] in ids]
            if len(names) != 1:
                _refuse("GUARD_UNIT_FORMAT")
            name = names[0]
        else:
            name = raw["Id"]
            if name not in DOCKER_UNIT_IDS:
                _refuse("GUARD_UNIT_FORMAT")
        if name in records:
            _refuse("GUARD_UNIT_FORMAT")
        records[name] = {key: raw[key] for key in UNIT_CORE_FIELDS}
        if "NRestarts" in raw:
            records[name]["NRestarts"] = int(raw["NRestarts"])
    if set(records) != (set(SERVICE_IDS) if services else DOCKER_UNIT_IDS):
        _refuse("GUARD_UNIT_FORMAT")
    return records


def _unit_snapshot(*, services=True):
    text = _command(
        "services" if services else "docker_units", accept_nonzero=not services
    )
    try:
        return parse_units(text, services=services)
    except GuardRefused:
        code = (
            "GUARD_PROTECTED_SERVICE_UNIT_FORMAT"
            if services
            else "GUARD_DOCKER_UNIT_FORMAT"
        )
        raise GuardRefused(code) from None


@_fixed_errors
def parse_listeners(text):
    ports = {str(p): [] for p in (*CRITICAL_PORTS, PORT)}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < 5 or fields[0] != "LISTEN":
            _refuse("GUARD_LISTENER_FORMAT")
        address, separator, raw_port = fields[3].rpartition(":")
        if not separator or not raw_port.isdigit():
            _refuse("GUARD_LISTENER_FORMAT")
        if raw_port in ports:
            address = address.strip("[]")
            try:
                address = (
                    str(ipaddress.ip_address(address.split("%", 1)[0]))
                    if address != "*"
                    else "*"
                )
            except ValueError:
                _refuse("GUARD_LISTENER_FORMAT")
            ports[raw_port].append(address)
    return {port: sorted(set(addresses)) for port, addresses in ports.items()}


@_fixed_errors
def parse_networks(route_text, address_text):
    try:
        routes, addresses = json.loads(route_text), json.loads(address_text)
        if not isinstance(routes, list) or not isinstance(addresses, list):
            _refuse("GUARD_NETWORK_FORMAT")
        values = set()
        for row in routes:
            dst = row.get("dst")
            if dst and dst != "default":
                values.add(str(ipaddress.ip_network(dst, strict=False)))
        for row in addresses:
            for item in row.get("addr_info", []):
                if item.get("family") == "inet":
                    values.add(
                        str(
                            ipaddress.ip_network(
                                str(item["local"]) + "/" + str(item["prefixlen"]),
                                strict=False,
                            )
                        )
                    )
    except (ValueError, TypeError, KeyError, AttributeError):
        _refuse("GUARD_NETWORK_FORMAT")
    return sorted(values)


@_fixed_errors
def firewall_hash(text, kind):
    """Discard generated comments and counters, preserving rule semantics/order."""
    if kind == "iptables":
        lines = []
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                tokens = shlex.split(line)
            except ValueError:
                _refuse("GUARD_FIREWALL_FORMAT")
            if (
                tokens
                and tokens[0].startswith(":")
                and re.fullmatch(r"\[\d+:\d+\]", tokens[-1])
            ):
                tokens[-1] = "[0:0]"
            for index in range(len(tokens) - 2):
                if (
                    tokens[index] == "-c"
                    and tokens[index + 1].isdigit()
                    and tokens[index + 2].isdigit()
                ):
                    tokens[index + 1 : index + 3] = ["0", "0"]
            lines.append(tokens)
        if (
            not lines
            or not any(x[0].startswith("*") for x in lines)
            or ["COMMIT"] not in lines
        ):
            _refuse("GUARD_FIREWALL_FORMAT")
        normalized = lines
    elif kind == "nft":
        try:
            raw = json.loads(text)
        except (ValueError, TypeError):
            _refuse("GUARD_FIREWALL_FORMAT")
        if (
            not isinstance(raw, dict)
            or set(raw) != {"nftables"}
            or not isinstance(raw["nftables"], list)
        ):
            _refuse("GUARD_FIREWALL_FORMAT")

        def clean(value):
            if isinstance(value, list):
                return [
                    clean(x)
                    for x in value
                    if not (isinstance(x, dict) and "metainfo" in x)
                ]
            if isinstance(value, dict):
                result = {k: clean(v) for k, v in value.items() if k != "handle"}
                if isinstance(result.get("counter"), dict):
                    for key in ("packets", "bytes"):
                        if key in result["counter"]:
                            result["counter"][key] = 0
                return result
            return value

        normalized = clean(raw)
    else:
        _refuse("GUARD_FIREWALL_FORMAT")
    return _digest(normalized)


def _firewall():
    result = {}
    for kind in ("iptables", "nft"):
        text = _command(kind, optional=True)
        if text is not None:
            try:
                result[kind] = firewall_hash(text, kind)
            except GuardRefused:
                continue  # A different successfully parsed view is still required.
    if not result:
        _refuse("GUARD_FIREWALL_UNAVAILABLE")
    return result


def _root_metadata(scope):
    output = {"parentSafe": True, "exists": False, "safe": False, "ownerMatches": False}
    for path in ("/", "/opt"):
        try:
            meta = os.lstat(path)
        except OSError:
            _refuse("GUARD_ROOT_PARENT_UNSAFE")
        if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != 0 or meta.st_mode & 0o022:
            _refuse("GUARD_ROOT_PARENT_UNSAFE")
    root = Path(scope["root"])
    try:
        meta = root.lstat()
    except FileNotFoundError:
        return output
    except OSError:
        _refuse("GUARD_ROOT_UNSAFE")
    output["exists"] = True
    output["safe"] = (
        stat.S_ISDIR(meta.st_mode) and meta.st_uid == 0 and not meta.st_mode & 0o022
    )
    if not output["safe"]:
        return output
    for child in (
        "engine",
        "engine/data",
        "engine/exec",
        "engine/docker.sock",
        "engine/dockerd.pid",
    ):
        try:
            meta = (root / child).lstat()
        except FileNotFoundError:
            continue  # mkdir/extract is an allowed intermediate phase.
        if stat.S_ISLNK(meta.st_mode) or meta.st_uid != 0:
            output["safe"] = False
            return output
        if child in {"engine", "engine/data", "engine/exec"} and (
            not stat.S_ISDIR(meta.st_mode) or meta.st_mode & 0o022
        ):
            output["safe"] = False
            return output
    marker = root / "owner.json"
    try:
        meta = marker.lstat()
        if not stat.S_ISREG(meta.st_mode) or meta.st_uid != 0 or meta.st_mode & 0o022:
            return output
        output["ownerMatches"] = json.loads(_read(marker, 4096)) == {
            "namespace": scope["namespace"],
            "owner": scope["owner"],
        }
    except (OSError, ValueError):
        pass
    return output


def _processes(scope):
    processes = []
    deadline = time.monotonic() + 2
    for proc in Path("/proc").iterdir():
        if time.monotonic() > deadline:
            _refuse("GUARD_PROCESS_SCAN_BUDGET")
        if not proc.name.isdigit():
            continue
        try:
            comm = (proc / "comm").read_text().strip()
        except FileNotFoundError:
            continue
        except OSError:
            _refuse("GUARD_PROCESS_SCAN_FAILED")
        if comm not in {"dockerd", "containerd"}:
            continue
        try:
            argv = _read(proc / "cmdline", 65536).strip("\0").split("\0")
            cgroup = _read(proc / "cgroup", 16384)
            executable = os.readlink(proc / "exe")
        except FileNotFoundError:
            continue
        except OSError:
            _refuse("GUARD_PROCESS_SCAN_FAILED")
        processes.append(
            {
                "name": comm,
                "pid": int(proc.name),
                "owned": process_owned(comm, executable, argv, cgroup, scope),
            }
        )
    return sorted(processes, key=lambda x: x["pid"])


def _cgroup_components(text):
    rows = [line[3:] for line in text.splitlines() if line.startswith("0::/")]
    if len(rows) != 1:
        _refuse("GUARD_CGROUP_FORMAT")
    return set(rows[0].split("/"))


@_fixed_errors
def process_owned(name, executable, argv, cgroup, scope):
    """Pure process identity projection; argv and cgroup text are never exported."""
    validate_scope(scope)
    base = scope["root"] + "/engine/"
    components = _cgroup_components(cgroup)
    if (
        _unit(scope) not in components
        or _slice(scope) not in components
        or not executable.startswith(base)
        or Path(executable).name != name
    ):
        return False
    flags = {}
    i = 1
    while i < len(argv):
        if argv[i].startswith("--"):
            key, sep, value = argv[i].partition("=")
            if not sep and i + 1 < len(argv) and not argv[i + 1].startswith("--"):
                i += 1
                value = argv[i]
            if key in flags:
                _refuse("GUARD_DAEMON_FLAGS_INVALID")
            flags[key] = value
        i += 1
    if name == "dockerd":
        return all(
            flags.get(k) == v
            for k, v in {
                "--host": "unix://" + base + "docker.sock",
                "--data-root": base + "data",
                "--exec-root": base + "exec",
                "--pidfile": base + "dockerd.pid",
            }.items()
        )
    return (
        name == "containerd"
        and flags.get("--config") == base + "exec/containerd/containerd.toml"
    )


def _docker_sockets(scope):
    paths = set()
    for line in _read("/proc/net/unix", 2 * 1024**2).splitlines()[1:]:
        parts = line.split(maxsplit=7)
        if len(parts) == 8:
            path = parts[7]
            if re.search(r"(?:docker|containerd)[^/]*\.sock$", path):
                paths.add(path)
    for path in (
        "/run/docker.sock",
        "/var/run/docker.sock",
        "/run/containerd/containerd.sock",
        scope["root"] + "/engine/docker.sock",
    ):
        if os.path.lexists(path):
            paths.add(path)
    prefix = scope["root"] + "/engine/"
    return {
        "ownedCount": sum(x.startswith(prefix) for x in paths),
        "foreignCount": sum(not x.startswith(prefix) for x in paths),
        "expectedPresent": prefix + "docker.sock" in paths,
    }


def _kernel():
    mounted_v2 = any(
        " - cgroup2 " in line and line.split()[4] == "/sys/fs/cgroup"
        for line in _read("/proc/self/mountinfo", 262144).splitlines()
    )
    controllers = _read("/sys/fs/cgroup/cgroup.controllers", 4096).split()
    actions = _read("/proc/sys/kernel/seccomp/actions_avail", 4096).split()
    return {
        "release": platform.release(),
        "cgroupV2": mounted_v2,
        "controllers": sorted(set(controllers)),
        "overlay": any(
            line.split()[-1:] == ["overlay"]
            for line in _read("/proc/filesystems", 16384).splitlines()
        ),
        "seccompActions": sorted(set(actions)),
    }


def _identity():
    raw = {}
    for line in _read("/etc/os-release", 16384).splitlines():
        key, sep, value = line.partition("=")
        if sep and key in {"ID", "VERSION_ID"}:
            raw[key] = value.strip('"')
    return {
        "hostname": socket.gethostname(),
        "uid": os.geteuid(),
        "architecture": platform.machine(),
        "osId": raw.get("ID"),
        "osVersion": raw.get("VERSION_ID"),
        "bootId": _read("/proc/sys/kernel/random/boot_id", 128).strip(),
    }


@_fixed_errors
def snapshot(scope):
    """Collect two resource samples within five seconds and projected host metadata."""
    validate_scope(scope)
    if platform.system() != "Linux":
        _refuse("GUARD_LINUX_REQUIRED")
    identity = _identity()
    if identity["hostname"] != EXPECTED_HOST or identity["uid"] != 0:
        _refuse("GUARD_HOST_IDENTITY_MISMATCH")
    return {
        "format": "LENSFLOW_V3_READONLY_HOST_GUARD_V1",
        "scopeSHA256": _digest(scope),
        "observedAtUTC": datetime.now(UTC).isoformat(),
        "identity": identity,
        "resources": _resource_snapshot(),
        "kernel": _kernel(),
        "rootPath": _root_metadata(scope),
        "services": _unit_snapshot(),
        "dockerUnits": _unit_snapshot(services=False),
        "listeners": parse_listeners(_command("listeners")),
        "networks": parse_networks(_command("routes"), _command("addresses")),
        "dockerProcesses": _processes(scope),
        "dockerSockets": _docker_sockets(scope),
        "firewallSHA256": _firewall(),
        "forwarding": {
            "ipv4": _read("/proc/sys/net/ipv4/ip_forward", 32).strip(),
            "ipv6": _read("/proc/sys/net/ipv6/conf/all/forwarding", 32).strip(),
        },
        "mysqlSQL": "NOT_VERIFIED_ACCEPTED_EXTERNAL_SERVICE",
        "remoteStateWrites": 0,
        "rawOutputPersisted": False,
    }


def _check_resources(resources, phase):
    samples = resources.get("samples")
    if not isinstance(samples, list) or len(samples) != 2:
        _refuse("GUARD_SAMPLE_COUNT_INVALID")
    _number(resources.get("sampleElapsedSeconds"), 0.001, 5)
    _number(resources.get("cpuBusyPercent"))
    if resources["cpuBusyPercent"] >= 85:
        _refuse("GUARD_CPU_PRESSURE_HIGH")
    for sample in samples:
        for key in (
            "memTotalBytes",
            "memAvailableBytes",
            "swapTotalBytes",
            "swapUsedBytes",
            "swapIn",
            "swapOut",
            "oomKill",
            "cpuTotalTicks",
            "cpuIdleTicks",
            "cpuCount",
        ):
            _uint(sample.get(key))
        if (
            not sample["memTotalBytes"]
            or not sample["cpuCount"]
            or sample["memAvailableBytes"] > sample["memTotalBytes"]
            or sample["swapUsedBytes"] > sample["swapTotalBytes"]
            or sample["cpuIdleTicks"] > sample["cpuTotalTicks"]
        ):
            _refuse("GUARD_METRIC_INVALID")
        if sample["cpuCount"] < 4 or sample["memTotalBytes"] < 12 * GIB:
            _refuse("GUARD_UPGRADED_HOST_CAPACITY_MISMATCH")
        for kind in ("cpu", "memory", "io"):
            rows = sample.get("psi", {}).get(kind, {})
            if not isinstance(rows, dict) or "some" not in rows:
                _refuse("GUARD_PSI_INVALID")
            for row in rows.values():
                for key in ("avg10", "avg60", "avg300"):
                    _number(row.get(key))
                _uint(row.get("total"))
        if (
            sample["psi"]["memory"]["some"]["avg10"] >= 1
            or sample["psi"]["cpu"]["some"]["avg10"] >= 20
            or sample["psi"]["io"].get("full", {}).get("avg10", 0) >= 10
        ):
            _refuse("GUARD_PSI_PRESSURE_HIGH")
        if sample["memAvailableBytes"] < (4 if phase == "initial" else 2) * GIB:
            _refuse("GUARD_MEMORY_HEADROOM_LOW")
    for key in ("oomKill", "swapIn", "swapOut"):
        if samples[1][key] != samples[0][key]:
            _refuse("GUARD_OOM_OR_SWAP_CHANGED")
    if samples[1]["swapUsedBytes"] > samples[0]["swapUsedBytes"]:
        _refuse("GUARD_OOM_OR_SWAP_CHANGED")
    _uint(resources.get("diskTotalBytes"))
    _uint(resources.get("diskAvailableBytes"))
    if resources["diskAvailableBytes"] > resources["diskTotalBytes"]:
        _refuse("GUARD_METRIC_INVALID")
    if resources["diskAvailableBytes"] < (20 if phase == "initial" else 12) * GIB:
        _refuse("GUARD_DISK_HEADROOM_LOW")


@_fixed_errors
def check_snapshot(value, scope, *, phase="initial"):
    """Pure fixture-friendly checks; no collection or external operations."""
    validate_scope(scope)
    if phase not in {"initial", "runtime"}:
        _refuse("GUARD_PHASE_INVALID")
    if (
        not isinstance(value, dict)
        or value.get("scopeSHA256") != _digest(scope)
        or value.get("format") != "LENSFLOW_V3_READONLY_HOST_GUARD_V1"
    ):
        _refuse("GUARD_SNAPSHOT_SCOPE_MISMATCH")
    identity = value.get("identity", {})
    if any(
        identity.get(k) != v
        for k, v in {
            "hostname": EXPECTED_HOST,
            "uid": 0,
            "architecture": "x86_64",
            "osId": "ubuntu",
            "osVersion": "24.04",
        }.items()
    ) or not re.fullmatch(
        r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", str(identity.get("bootId", ""))
    ):
        _refuse("GUARD_HOST_IDENTITY_MISMATCH")
    _check_resources(value.get("resources", {}), phase)
    kernel = value.get("kernel", {})
    if (
        kernel.get("cgroupV2") is not True
        or kernel.get("overlay") is not True
        or not {"memory", "cpu", "pids"}.issubset(set(kernel.get("controllers", [])))
        or not {"kill_process", "errno", "allow"}.issubset(
            set(kernel.get("seccompActions", []))
        )
    ):
        _refuse("GUARD_KERNEL_CAPABILITY_MISSING")
    root = value.get("rootPath", {})
    if root.get("parentSafe") is not True:
        _refuse("GUARD_ROOT_PARENT_UNSAFE")
    if phase == "initial" and root.get("exists") is not False:
        _refuse("GUARD_ROOT_NOT_NEW")
    if phase == "runtime" and any(
        root.get(k) is not True for k in ("exists", "safe", "ownerMatches")
    ):
        _refuse("GUARD_ROOT_OWNERSHIP_MISMATCH")
    services = value.get("services", {})
    if set(services) != set(SERVICE_IDS):
        _refuse("GUARD_SERVICE_MISSING")
    for name, row in services.items():
        if (
            row.get("Id") not in SERVICE_IDS[name]
            or row.get("LoadState") != "loaded"
            or row.get("ActiveState") != "active"
            or row.get("SubState")
            not in ({"running", "exited"} if name == "postfix" else {"running"})
        ):
            _refuse("GUARD_SERVICE_UNHEALTHY")
        _uint(row.get("NRestarts"))
    listeners = value.get("listeners", {})
    if any(not listeners.get(str(port)) for port in CRITICAL_PORTS):
        _refuse("GUARD_CRITICAL_LISTENER_MISSING")
    if phase == "initial" and listeners.get(str(PORT)):
        _refuse("GUARD_LOOPBACK_PORT_BUSY")
    if phase == "runtime" and listeners.get(str(PORT)) not in ([], ["127.0.0.1"]):
        _refuse("GUARD_LOOPBACK_BINDING_INVALID")
    planned = [ipaddress.ip_network(x) for x in scope["subnets"]]
    if not isinstance(value.get("networks"), list) or not value["networks"]:
        _refuse("GUARD_NETWORK_FORMAT")
    try:
        for raw in value.get("networks", []):
            network = ipaddress.ip_network(raw)
            if any(network.overlaps(n) for n in planned) and not (
                phase == "runtime" and any(network.subnet_of(n) for n in planned)
            ):
                _refuse("GUARD_SUBNET_OVERLAP")
    except (ValueError, TypeError):
        _refuse("GUARD_NETWORK_FORMAT")
    processes = value.get("dockerProcesses", [])
    sockets = value.get("dockerSockets", {})
    for key in ("foreignCount", "ownedCount"):
        _uint(sockets.get(key))
    docker_units = value.get("dockerUnits")
    if not isinstance(docker_units, dict) or set(docker_units) != DOCKER_UNIT_IDS:
        _refuse("GUARD_DOCKER_UNIT_FORMAT")
    for name, row in docker_units.items():
        if (
            not isinstance(row, dict)
            or not set(UNIT_CORE_FIELDS).issubset(row)
            or set(row) - (set(UNIT_CORE_FIELDS) | {"NRestarts"})
            or row["Id"] != name
        ):
            _refuse("GUARD_DOCKER_UNIT_FORMAT")
        if "NRestarts" in row:
            _uint(row["NRestarts"], "GUARD_DOCKER_UNIT_FORMAT")
        if any(
            row[key] != expected
            for key, expected in {
                "LoadState": "not-found",
                "ActiveState": "inactive",
                "SubState": "dead",
            }.items()
        ):
            _refuse("GUARD_FOREIGN_DOCKER_UNIT")
    if sockets["foreignCount"] or (
        phase == "initial" and (processes or sockets["ownedCount"])
    ):
        _refuse("GUARD_FOREIGN_DOCKER_RESOURCE")
    if phase == "runtime" and (
        any(p.get("owned") is not True for p in processes)
        or any(p.get("name") not in {"dockerd", "containerd"} for p in processes)
        or [p.get("name") for p in processes].count("dockerd") > 1
        or [p.get("name") for p in processes].count("containerd") > 1
        or (sockets["ownedCount"] and not processes)
    ):
        _refuse("GUARD_FOREIGN_DOCKER_RESOURCE")
    hashes = value.get("firewallSHA256", {})
    if (
        not hashes
        or set(hashes) - {"iptables", "nft"}
        or any(
            not isinstance(x, str) or not re.fullmatch(r"[0-9a-f]{64}", x)
            for x in hashes.values()
        )
    ):
        _refuse("GUARD_FIREWALL_UNAVAILABLE")
    if value.get("forwarding", {}).keys() != {"ipv4", "ipv6"} or any(
        x not in {"0", "1"} for x in value["forwarding"].values()
    ):
        _refuse("GUARD_FORWARDING_INVALID")
    if (
        type(value.get("remoteStateWrites")) is not int
        or value["remoteStateWrites"] != 0
        or value.get("rawOutputPersisted") is not False
    ):
        _refuse("GUARD_SNAPSHOT_INVALID")
    return {
        "status": "VERIFIED_READONLY_HOST_GUARD",
        "phase": phase,
        "scopeSHA256": _digest(scope),
    }


@_fixed_errors
def initial_check(scope):
    value = snapshot(scope)
    check_snapshot(value, scope, phase="initial")
    return value


@_fixed_errors
def compare(original, current, scope):
    """Validate runtime and refuse changes to unrelated services/firewall/forwarding."""
    check_snapshot(original, scope, phase="initial")
    check_snapshot(current, scope, phase="runtime")
    if original["identity"] != current["identity"]:
        _refuse("GUARD_HOST_IDENTITY_CHANGED")
    if original["services"] != current["services"]:
        _refuse("GUARD_EXISTING_SERVICE_CHANGED")
    if any(
        original["listeners"][str(p)] != current["listeners"][str(p)]
        for p in CRITICAL_PORTS
    ):
        _refuse("GUARD_EXISTING_LISTENER_CHANGED")
    if original["firewallSHA256"] != current["firewallSHA256"]:
        _refuse("GUARD_FIREWALL_CHANGED")
    if original["forwarding"] != current["forwarding"]:
        _refuse("GUARD_FORWARDING_CHANGED")
    if original["kernel"] != current["kernel"]:
        _refuse("GUARD_KERNEL_CHANGED")
    for key in ("oomKill", "swapIn", "swapOut"):
        if (
            original["resources"]["samples"][-1][key]
            != current["resources"]["samples"][-1][key]
        ):
            _refuse("GUARD_OOM_OR_SWAP_CHANGED")
    if (
        current["resources"]["samples"][-1]["swapUsedBytes"]
        > original["resources"]["samples"][-1]["swapUsedBytes"]
    ):
        _refuse("GUARD_OOM_OR_SWAP_CHANGED")
    baseline = set(original["networks"])
    planned = [ipaddress.ip_network(x) for x in scope["subnets"]]
    outside = {
        raw
        for raw in current["networks"]
        if not any(ipaddress.ip_network(raw).subnet_of(n) for n in planned)
    }
    if baseline != outside:
        _refuse("GUARD_EXISTING_NETWORK_CHANGED")
    return {
        "status": "VERIFIED_READONLY_BEFORE_AFTER_GUARD",
        "scopeSHA256": _digest(scope),
        "existingServicesUnchanged": True,
        "firewallUnchanged": True,
        "forwardingUnchanged": True,
        "oomAndSwapUnchanged": True,
        "mysqlSQL": "NOT_VERIFIED_ACCEPTED_EXTERNAL_SERVICE",
    }


@_fixed_errors
def verify_container_cgroup(pid, scope):
    """Read only a previously ownership-validated container PID supplied by executor.

    This confirms cgroup placement, not Docker ownership; the executor must first
    verify the exact container/project/owner/image before passing ``State.Pid``.
    """
    validate_scope(scope)
    if type(pid) is not int or not 1 < pid < 2**31:
        _refuse("GUARD_CONTAINER_PID_INVALID")
    owner = _root_metadata(scope)
    if any(owner[k] is not True for k in ("exists", "safe", "ownerMatches")):
        _refuse("GUARD_ROOT_OWNERSHIP_MISMATCH")
    components = _cgroup_components(_read(f"/proc/{pid}/cgroup", 16384))
    if _slice(scope) not in components or _unit(scope) in components:
        _refuse("GUARD_CONTAINER_CGROUP_INVALID")
    return {"pid": pid, "ownedSlice": True, "daemonUnit": False}
