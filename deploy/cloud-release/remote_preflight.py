"""Cloud Release Phase A: bounded, read-only host/Engine/schema projections.

Stdlib only. No side effects on import; never emits command stderr, Env, logs,
configuration bodies, passwords, hashes of identities, or private media.
"""

import hashlib
import json
import os
import re
import signal
import socket
import stat
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

HOST = "iZ7xvc6kgcbss4vkj304raZ"
ENGINE = "12711407-d20e-43a0-817e-81d4f2a255e7"
PROJECT = "lensflow_s1_de6826c95049bd23"
ROOT = Path("/opt/lensflow-staging-v3")
DOCKER = ["/usr/bin/docker", "--host", "unix:///run/docker.sock"]
UNITS = (
    "nginx.service", "mysqld.service", "postfix.service", "dovecot.service",
    "ssh.service", "docker.service", "containerd.service",
)
PUBLIC_PORTS = {22, 25, 80, 443, 143, 465, 587, 993, 3306}
TARGETS = (("158****2836", "+8615819452836"),
           ("134****2836", "+8613431592836"),
           ("159****6554", "+8615976936554"))
MAX_OUTPUT = 512 * 1024
HTTP_PROBES = (
    ("http://127.0.0.1:47115/health", "GET"),
    ("http://127.0.0.1:47115/ready", "GET"),
    ("http://127.0.0.1:47115/api/v1/auth/me", "GET"),
    ("https://lensflow.icu/", "HEAD"),
    ("https://lensflow.icu/health", "GET"),
)


class Blocked(RuntimeError):
    pass


def require(condition, code):
    if not condition:
        raise Blocked(code)


def run(args, timeout=12):
    """Fixed argv only, disconnected stdin; failed output is never exported."""
    try:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=timeout, check=False)
    except subprocess.TimeoutExpired as error:
        raise Blocked("COMMAND_TIMEOUT") from error
    require(result.returncode == 0, "READONLY_COMMAND_FAILED")
    require(len(result.stdout) <= MAX_OUTPUT, "COMMAND_OUTPUT_INCOMPLETE_OR_TOO_LARGE")
    return result.stdout.decode("utf-8", errors="strict").strip()


def docker(args, timeout=12):
    return run(DOCKER + args, timeout)


def selected(kind, identity, fields):
    template = "\n".join("{{json " + field + "}}" for field in fields)
    lines = docker([kind, "inspect", "--format", template, identity]).splitlines()
    require(len(lines) == len(fields), "SELECTED_METADATA_INCOMPLETE")
    return [json.loads(line) for line in lines]


def host_snapshot():
    require(socket.gethostname() == HOST and os.geteuid() == 0, "HOST_IDENTITY_MISMATCH")
    units = {}
    for unit in UNITS:
        lines = run(["/usr/bin/systemctl", "show", unit,
                     "--property=LoadState,ActiveState,SubState,MainPID"]).splitlines()
        value = dict(line.split("=", 1) for line in lines if "=" in line)
        require(set(value) == {"LoadState", "ActiveState", "SubState", "MainPID"},
                "UNIT_METADATA_INCOMPLETE")
        units[unit] = value
    listeners = []
    for line in run(["/usr/bin/ss", "-H", "-lnt"]).splitlines():
        fields = line.split()
        require(len(fields) >= 4, "LISTENER_METADATA_INCOMPLETE")
        listeners.append(fields[3])
    listeners = sorted(set(listeners))
    memory = Path("/proc/meminfo").read_text()
    available = re.search(r"^MemAvailable:\s+(\d+) kB$", memory, re.MULTILINE)
    require(available is not None, "MEMORY_METADATA_UNAVAILABLE")
    disk = os.statvfs(ROOT)
    return {"hostname": HOST, "units": units, "tcpListeners": listeners,
            "availableMemoryBytes": int(available[1]) * 1024,
            "availableDiskBytes": disk.f_bavail * disk.f_frsize}


def services_healthy(snapshot):
    return (all(value["LoadState"] == "loaded" and value["ActiveState"] == "active"
                for value in snapshot["units"].values())
            and PUBLIC_PORTS <= {int(value.rsplit(":", 1)[1])
                                 for value in snapshot["tcpListeners"]
                                 if value.rsplit(":", 1)[-1].isdigit()})


def engine_metadata():
    fields = [".ID", ".ServerVersion", ".Architecture", ".OSType", ".DockerRootDir",
              ".Driver", ".CgroupDriver", ".NCPU", ".MemTotal", ".Containers", ".Images"]
    lines = docker(["info", "--format", "\n".join("{{json " + f + "}}" for f in fields)]).splitlines()
    require(len(lines) == len(fields), "ENGINE_METADATA_INCOMPLETE")
    value = dict(zip(("id", "version", "architecture", "os", "dockerRootDir", "driver",
                      "cgroupDriver", "cpus", "memoryBytes", "containers", "images"),
                     [json.loads(line) for line in lines], strict=True))
    require(value["id"] == ENGINE and value["os"] == "linux"
            and value["architecture"] in ("x86_64", "amd64"), "ENGINE_IDENTITY_MISMATCH")
    docker_root = Path(value["dockerRootDir"])
    require(docker_root.is_absolute() and docker_root.is_dir(), "ENGINE_ROOT_UNAVAILABLE")
    disk = os.statvfs(docker_root)
    value["availableDiskBytes"] = disk.f_bavail * disk.f_frsize
    return value


CONTAINER_FIELDS = [
    ".Id", ".Name", '(index .Config.Labels "com.docker.compose.service")',
    '(index .Config.Labels "com.docker.compose.project")',
    '(index .Config.Labels "lensflow.s1.owner")', ".Image", ".State.Status",
    ".State.Health.Status", ".State.OOMKilled", ".RestartCount", ".Config.User",
    ".HostConfig.Memory", ".HostConfig.MemorySwap", ".HostConfig.NanoCpus",
    ".HostConfig.PidsLimit", ".NetworkSettings.Ports", ".Mounts",
    ".NetworkSettings.Networks", ".HostConfig.LogConfig",
    '(index .Config.Labels "com.docker.compose.project.config_files")',
    '(index .Config.Labels "org.opencontainers.image.revision")',
    '(index .Config.Labels "lensflow.source.sha256")',
]
CONTAINER_NAMES = ("id", "name", "service", "project", "owner", "imageID", "state",
                   "health", "oom", "restarts", "user", "memory", "swap", "cpu", "pids",
                   "ports", "mounts", "networks", "logging", "composeFiles", "revisionLabel",
                   "sourceLabel")


def project_containers():
    ids = docker(["ps", "-aq", "--no-trunc"]).splitlines()
    require(len(ids) <= 100 and all(re.fullmatch(r"[a-f0-9]{64}", x) for x in ids),
            "CONTAINER_LIST_INVALID_OR_TOO_LARGE")
    # Only the four ownership labels of other containers are queried; never Env.
    inventory, owned = [], {}
    for cid in ids:
        owner_fields = [".Id", ".Name", ".Image", ".State.Status",
                        '(index .Config.Labels "com.docker.compose.project")',
                        '(index .Config.Labels "lensflow.s1.owner")']
        values = selected("container", cid, owner_fields)
        inventory.append(dict(zip(("id", "name", "imageID", "state", "project", "owner"),
                                  values, strict=True)))
        if values[4] != PROJECT:
            continue
        row = dict(zip(CONTAINER_NAMES, selected("container", cid, CONTAINER_FIELDS), strict=True))
        service = row["service"]
        require(service in ("db", "api", "proxy") and service not in owned,
                "PROJECT_SERVICE_IDENTITY_AMBIGUOUS")
        require(re.fullmatch(r"s1-owned:[a-f0-9]{64}", row["owner"] or ""),
                "PROJECT_OWNER_UNVERIFIED")
        owned[service] = row
    require(set(owned) == {"db", "api", "proxy"}, "EXACT_THREE_PROJECT_SERVICES_REQUIRED")
    require(len({row["owner"] for row in owned.values()}) == 1, "OWNER_LABEL_CONFLICT")
    for service, row in owned.items():
        limit = {"api": (768 * 1024**2, 10**9, 96),
                 "db": (512 * 1024**2, 5 * 10**8, 96),
                 "proxy": (64 * 1024**2, 25 * 10**7, 48)}[service]
        require(row["state"] == "running" and row["health"] == "healthy"
                and not row["oom"] and row["restarts"] == 0, "PROJECT_CONTAINER_UNHEALTHY")
        require(0 < row["memory"] <= limit[0] and row["swap"] == row["memory"]
                and 0 < row["cpu"] <= limit[1] and 0 < row["pids"] <= limit[2],
                "PROJECT_LIMITS_UNBOUNDED")
        require(row["user"] == ("70:70" if service == "db" else "10001:10001"),
                "PROJECT_NONROOT_USER_CHANGED")
        log = row["logging"]
        require(log.get("Type") == "json-file" and log.get("Config", {}).get("max-size") == "5m"
                and log.get("Config", {}).get("max-file") == "3", "PROJECT_LOG_LIMIT_CHANGED")
        bound = {key: value for key, value in (row["ports"] or {}).items() if value}
        require(bound == ({"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": "47115"}]}
                          if service == "proxy" else {}), "PROJECT_PORT_BOUNDARY_CHANGED")
        for mount in row["mounts"]:
            require((mount["Type"] == "volume" and mount["Name"].startswith(PROJECT + "_"))
                    or (mount["Type"] == "bind" and str(Path(mount["Source"]).resolve()).startswith(str(ROOT) + "/")),
                    "PROJECT_MOUNT_OWNERSHIP_UNKNOWN")
        require(row["networks"] and all(name.startswith(PROJECT + "_") for name in row["networks"]),
                "PROJECT_NETWORK_OWNERSHIP_UNKNOWN")
    return {"totalCount": len(ids), "inventory": inventory, "project": owned}


def safe_file(path, root):
    resolved = Path(path).resolve(strict=True)
    require(resolved.is_relative_to(root.resolve()) and resolved.is_file(), "FILE_ROOT_BOUNDARY")
    metadata = resolved.stat()
    require(stat.S_ISREG(metadata.st_mode) and metadata.st_uid == 0
            and not metadata.st_mode & 0o022, "FILE_OWNERSHIP_OR_MODE_UNSAFE")
    require(metadata.st_size <= 256 * 1024, "CONFIG_SIZE_BUDGET")
    return resolved


def compose_fingerprints(project):
    paths = set()
    for row in project.values():
        require(isinstance(row["composeFiles"], str) and row["composeFiles"],
                "ACTUAL_COMPOSE_LAYERS_UNKNOWN")
        paths.update(row["composeFiles"].split(","))
    require(1 <= len(paths) <= 12, "COMPOSE_LAYER_COUNT_INVALID")
    result = []
    for path in sorted(paths):
        require(Path(path).name != ".env", "ENV_CONTENT_FORBIDDEN")
        resolved = safe_file(path, ROOT)
        result.append({"path": str(resolved), "bytes": resolved.stat().st_size,
                       "sha256": hashlib.sha256(resolved.read_bytes()).hexdigest()})
    return result


def resource_inventory(project):
    names = {"network": set(), "volume": set()}
    for row in project.values():
        names["network"].update(row["networks"])
        names["volume"].update(m["Name"] for m in row["mounts"] if m["Type"] == "volume")
    result = {}
    for kind in ("network", "volume"):
        listed = docker([kind, "ls", "--format", "{{.Name}}"]).splitlines()
        require(len(listed) <= 100 and len(listed) == len(set(listed)), "RESOURCE_LIST_INCOMPLETE")
        require(names[kind] <= set(listed), "PROJECT_RESOURCE_MISSING")
        rows = []
        for name in listed:
            fields = [".Name", ".Driver", '(index .Labels "com.docker.compose.project")',
                      '(index .Labels "lensflow.s1.owner")']
            if kind == "network":
                fields += [".Id", ".Internal", ".IPAM.Config"]
            values = selected(kind, name, fields)
            row = dict(zip(("name", "driver", "project", "owner", "id", "internal", "ipam")
                           if kind == "network" else ("name", "driver", "project", "owner"),
                           values, strict=True))
            if name in names[kind]:
                require(row["project"] == PROJECT and row["owner"] == project["db"]["owner"],
                        "PROJECT_RESOURCE_LABEL_CONFLICT")
            row["protectedExistingResource"] = name == "baota_net"
            rows.append(row)
        result[kind] = {"totalCount": len(listed), "items": rows}
    return result


def query(cid, sql):
    require(not re.search(r"\b(INSERT|UPDATE|DELETE|CREATE|ALTER|DROP|COPY|CALL|DO|GRANT)\b", sql, re.IGNORECASE),
            "NON_READONLY_SQL_FORBIDDEN")
    wrapped = "BEGIN READ ONLY; SET LOCAL statement_timeout='5s'; SET LOCAL lock_timeout='1s'; " + sql + ";COMMIT;"
    text = docker(["exec", cid, "psql", "-X", "-q", "-w", "-U", PROJECT + "_admin",
                   "-d", PROJECT + "_app", "-At", "--set", "ON_ERROR_STOP=1", "-c", wrapped], 15)
    try:
        return json.loads(text)
    except (ValueError, TypeError) as error:
        raise Blocked("READONLY_SQL_JSON_INVALID") from error


def schema_sql():
    return """SELECT json_build_object(
      'version',current_setting('server_version'),'versionNumber',current_setting('server_version_num'),
      'database',current_database(),'role',current_user,'encoding',pg_encoding_to_char(d.encoding),
      'collation',d.datcollate,'ctype',d.datctype,'bytes',pg_database_size(current_database()),
      'connections',(SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()),
      'columns',(SELECT coalesce(json_agg(json_build_object('table',table_name,'column',column_name)
        ORDER BY table_name,ordinal_position),'[]'::json) FROM information_schema.columns
        WHERE table_schema='public'),
      'invalidConstraints',(SELECT count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace
        WHERE n.nspname='public' AND NOT c.convalidated)) FROM pg_database d WHERE d.datname=current_database()"""


def identity_sql(columns):
    """Schema discovery precedes this query; missing tables stay explicitly unknown."""
    tables = set(columns)
    require("users" in tables and {"id", "role", "phone", "password_hash", "is_active"} <= columns["users"],
            "USERS_SCHEMA_UNSUPPORTED")
    has_phone = "phone_identities" in tables
    has_method = has_phone and "verification_method" in columns["phone_identities"]
    has_email = "email_identities" in tables
    has_wechat = "wechat_identities" in tables
    trusted = ("EXISTS(SELECT 1 FROM phone_identities p WHERE p.user_id=u.id AND p.verified_at IS NOT NULL "
               "AND p.verification_method IN ('sms','wechat_phone','trusted_migration'))") if has_method else "NULL::boolean"
    email = ("EXISTS(SELECT 1 FROM email_identities e WHERE e.user_id=u.id AND e.verified_at IS NOT NULL "
             "AND lower(e.email)=lower(u.email))") if has_email else "false"
    verified = "EXISTS(SELECT 1 FROM phone_identities p WHERE p.user_id=u.id AND p.verified_at IS NOT NULL)" if has_phone else "NULL::boolean"
    source = "(SELECT p.verification_method FROM phone_identities p WHERE p.user_id=u.id)" if has_method else "'pre_f3_unclassified'"
    wechat = "EXISTS(SELECT 1 FROM wechat_identities w WHERE w.user_id=u.id)" if has_wechat else "NULL::boolean"
    membership = "'null'::json"
    if "company_memberships" in tables:
        membership = """(SELECT coalesce(json_agg(json_build_object('companyID',m.company_id,'role',m.role,
          'status',m.status,'isPhotographer',to_jsonb(m)->'is_photographer',
          'isBookable',to_jsonb(m)->'is_bookable') ORDER BY m.company_id,m.id),'[]'::json)
          FROM company_memberships m WHERE m.user_id=u.id)"""
    booking = "(SELECT count(*) FROM bookings b WHERE b.client_id=u.id)" if "client_id" in columns.get("bookings", set()) else "NULL::bigint"
    orders = "(SELECT count(*) FROM orders o WHERE o.client_id=u.id)" if "client_id" in columns.get("orders", set()) else "NULL::bigint"
    targets = ",".join(f"('{label}','{phone}')" for label, phone in TARGETS)
    phone_match = "EXISTS(SELECT 1 FROM phone_identities p WHERE p.user_id=u.id AND p.phone=t.phone) OR " if has_phone else ""
    counts = ",".join(f"'{table}',(SELECT count(*) FROM public.\"{table}\")"
                      for table in sorted(tables) if re.fullmatch(r"[a-z][a-z0-9_]{0,62}", table))
    require(len(tables) <= 100, "PUBLIC_TABLE_COUNT_BUDGET")
    revision = "(SELECT json_agg(version_num) FROM alembic_version)" if "alembic_version" in tables else "'null'::json"
    return f"""WITH targets(label,phone) AS (VALUES {targets}) SELECT json_build_object(
      'revision',{revision},'tableCounts',json_build_object({counts}),
      'targets',(SELECT json_agg(json_build_object('maskedLabel',t.label,'matches',
        (SELECT coalesce(json_agg(json_build_object('userID',u.id,'role',u.role,'active',u.is_active,
        'hasPassword',coalesce(length(u.password_hash),0)>0,'phoneIdentityVerified',{verified},
        'phoneIdentityTrusted',{trusted},'source',{source},'memberships',{membership},
        'wechatBound',{wechat},'customerBookingCount',{booking},'customerOrderCount',{orders}) ORDER BY u.id),'[]'::json)
        FROM users u WHERE {phone_match} regexp_replace(coalesce(u.phone,''),'[^0-9]','','g')
          IN (substring(t.phone from 2),substring(t.phone from 4)))) ORDER BY t.label) FROM targets t),
      'legacyAdmins',(SELECT coalesce(json_agg(json_build_object('userID',u.id,
        'newPhonePasswordLoginCandidate',u.is_active AND coalesce(length(u.password_hash),0)>0 AND ({trusted}),
        'newEmailPasswordLoginCandidate',u.is_active AND coalesce(length(u.password_hash),0)>0 AND ({trusted}) AND ({email}))
        ORDER BY u.id),'[]'::json) FROM users u WHERE u.role='admin'))"""


def database_report(project):
    cid = project["db"]["id"]
    metadata = query(cid, schema_sql())
    require(metadata["database"] == PROJECT + "_app" and metadata["role"] == PROJECT + "_admin"
            and int(metadata["versionNumber"]) // 10000 == 16, "PG16_DATABASE_IDENTITY_MISMATCH")
    columns = {}
    for row in metadata["columns"]:
        columns.setdefault(row["table"], set()).add(row["column"])
    identities = query(cid, identity_sql(columns))
    metadata["columns"] = {table: sorted(values) for table, values in columns.items()}
    # Referential probes do not disclose customer rows or content.
    probes = {}
    for child, fk, parent in (("photos", "order_id", "orders"), ("orders", "client_id", "users"),
                              ("bookings", "client_id", "users"),
                              ("company_memberships", "user_id", "users"),
                              ("company_memberships", "company_id", "companies")):
        if fk in columns.get(child, set()) and "id" in columns.get(parent, set()):
            probes[child + "." + fk] = f"(SELECT count(*) FROM {child} c LEFT JOIN {parent} p ON p.id=c.{fk} WHERE c.{fk} IS NOT NULL AND p.id IS NULL)"
    integrity = query(cid, "SELECT json_build_object(" + ",".join(f"'{key}',{value}" for key, value in probes.items()) + ")") if probes else {"status": "NOT_VERIFIED"}
    return {"metadata": metadata, "identityProjection": identities, "orphanCounts": integrity}


def require_database_integrity(report):
    require(report["metadata"]["invalidConstraints"] == 0, "DATABASE_UNVALIDATED_CONSTRAINTS")
    require(report["orphanCounts"] and "status" not in report["orphanCounts"]
            and all(type(count) is int and count == 0 for count in report["orphanCounts"].values()),
            "DATABASE_ORPHANS_OR_INTEGRITY_NOT_VERIFIED")


def require_http_health(probes):
    require(len(probes) == 5
            and [item.get("status") for item in probes] == [200, 200, 401, 200, 200]
            and all(item.get("tlsVerified") is True for item in probes[3:]),
            "LENSFLOW_HTTP_HEALTH_NOT_VERIFIED")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http_probe(url, method="GET"):
    parsed = urllib.parse.urlsplit(url)
    require((url, method) in HTTP_PROBES, "HTTP_TARGET_NOT_ALLOWED")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(url, method=method, headers={"User-Agent": "LensFlow-ReadOnly-Preflight/1"})
    try:
        with opener.open(request, timeout=4) as response:
            return {"url": url, "method": method, "status": response.status,
                    "tlsVerified": parsed.scheme == "https"}
    except urllib.error.HTTPError as error:
        return {"url": url, "method": method, "status": error.code,
                "tlsVerified": parsed.scheme == "https"}
    except (OSError, urllib.error.URLError, TimeoutError):
        return {"url": url, "method": method, "status": "NOT_VERIFIED", "reason": "CONNECTION_OR_TLS_FAILED"}


def safe_route_value(name, value):
    value = value.strip()
    if name == "proxy_pass":
        parsed = urllib.parse.urlsplit(value)
        require(parsed.scheme in ("http", "https") and parsed.hostname and not parsed.username
                and not parsed.password and not parsed.query and not parsed.fragment,
                "ROUTE_VALUE_UNSAFE")
        return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
    require(len(value) <= 256 and re.fullmatch(r"[a-zA-Z0-9_./$:=*\[\]\- ,]+", value) is not None,
            "ROUTE_VALUE_UNSAFE")
    return value


def static_routes():
    candidates = (Path("/www/server/panel/vhost/nginx/lensflow.icu.conf"),
                  Path("/etc/nginx/sites-enabled/lensflow.icu"),
                  Path("/etc/nginx/sites-available/lensflow.icu"))
    result = []
    for path in candidates:
        if not path.exists():
            continue
        resolved = path.resolve(strict=True)
        require(resolved.name in ("lensflow.icu", "lensflow.icu.conf")
                and str(resolved).startswith(("/www/server/panel/vhost/nginx/", "/etc/nginx/")),
                "SITE_CONFIG_BOUNDARY_UNKNOWN")
        metadata = resolved.stat()
        require(stat.S_ISREG(metadata.st_mode) and metadata.st_uid == 0
                and not metadata.st_mode & 0o022 and metadata.st_size <= 65536,
                "SITE_CONFIG_OWNERSHIP_UNSAFE")
        body = resolved.read_text(encoding="utf-8")
        names = re.findall(r"^\s*server_name\s+([^;]+);", body, re.MULTILINE)
        require(names and all(set(value.split()) <= {"lensflow.icu", "www.lensflow.icu"} for value in names),
                "SITE_CONFIG_CONTAINS_OTHER_DOMAINS")
        directives = []
        for match in re.finditer(r"^\s*(listen|server_name|root|alias|proxy_pass|try_files|expires|client_max_body_size)\s+([^;{}]+);", body, re.MULTILINE):
            directives.append({"name": match[1], "value": safe_route_value(match[1], match[2])})
        roots = []
        for directive in directives:
            if directive["name"] != "root" or "$" in directive["value"]:
                continue
            root = Path(directive["value"])
            if not root.is_absolute() or not root.is_dir():
                roots.append({"path": str(root), "status": "NOT_CONFIRMED"})
                continue
            resolved_root = root.resolve()
            entry = {"path": str(resolved_root), "ownerUID": root.stat().st_uid,
                     "mode": oct(stat.S_IMODE(root.stat().st_mode)), "index": "NOT_PRESENT"}
            index = root / "index.html"
            known_root = (resolved_root.is_relative_to(ROOT.resolve())
                          or "lensflow.icu" in resolved_root.parts)
            if not known_root:
                entry["index"] = "NOT_CONFIRMED_OWNERSHIP_NO_CONTENT_READ"
            elif (index.is_file() and index.resolve().is_relative_to(resolved_root)
                  and index.stat().st_size <= 2 * 1024**2):
                entry["index"] = {"bytes": index.stat().st_size,
                                  "sha256": hashlib.sha256(index.read_bytes()).hexdigest()}
            roots.append(entry)
        result.append({"path": str(resolved), "sha256": hashlib.sha256(body.encode()).hexdigest(),
                       "directives": directives, "staticRoots": roots})
    return {"status": "ROUTE_PROJECTION_ONLY" if result else "NOT_CONFIRMED",
            "items": result, "includesFollowed": False, "otherProjectsRead": False}


def main(nonce):
    report = {"schemaVersion": 1, "nonce": nonce, "remoteStateWrites": 0,
              "deploymentAuthorized": False, "status": "NOT_VERIFIED",
              "observedAt": datetime.now(UTC).isoformat(), "sections": {}}
    sections = report["sections"]
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(Blocked("REMOTE_120_SECOND_BUDGET")))
    signal.alarm(120)
    try:
        sections["hostBefore"] = host_snapshot()
        require(services_healthy(sections["hostBefore"]), "PROTECTED_ORIGINAL_SERVICE_UNHEALTHY")
        sections["engine"] = engine_metadata()
        sections["containers"] = project_containers()
        require(sections["engine"]["containers"] == sections["containers"]["totalCount"],
                "ENGINE_CONTAINER_LIST_CHANGED")
        project = sections["containers"]["project"]
        sections["composeLayers"] = compose_fingerprints(project)
        sections["database"] = database_report(project)
        require_database_integrity(sections["database"])
        sections["resources"] = resource_inventory(project)
        sections["http"] = [http_probe(url, method) for url, method in HTTP_PROBES]
        require_http_health(sections["http"])
        try:
            sections["siteRoutes"] = static_routes()
        except (Blocked, OSError, UnicodeError):
            sections["siteRoutes"] = {"status": "NOT_CONFIRMED", "reason": "BOUNDED_SITE_PROJECTION_UNAVAILABLE"}
        sections["hostAfter"] = host_snapshot()
        same = all(sections["hostBefore"][key] == sections["hostAfter"][key]
                   for key in ("hostname", "units", "tcpListeners"))
        require(same and services_healthy(sections["hostAfter"]), "ORIGINAL_SERVICE_BASELINE_CHANGED")
        report["status"] = "READONLY_VERIFIED"
    except Blocked as error:
        report.update(status="ADMISSION_BLOCKED", reason=str(error))
    except Exception as error:  # noqa: BLE001 - sanitize all unexpected collector failures.
        report.update(status="NOT_VERIFIED", reason="COLLECTOR_" + type(error).__name__)
    finally:
        signal.alarm(0)
    print("CLOUD_RELEASE_PREFLIGHT " + json.dumps(report, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main(globals().get("PREFLIGHT_NONCE", "UNBOUND_NO_APPROVAL"))
