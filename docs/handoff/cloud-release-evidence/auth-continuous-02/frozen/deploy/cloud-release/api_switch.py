"""Existing-Project API-only switch after source migration and holder access gate.

Importing performs no I/O. apply(plan, guard) runs only on the admitted host.
It never migrates, creates users, sends providers, rewrites old configuration,
restarts DB/proxy or rolls back to an old Auth image. Compose JSON stays private.
"""

import copy
import hashlib
import json
import os
import re
import socket
import stat
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

PROJECT = "lensflow_s1_de6826c95049bd23"
ROOT = Path("/opt/lensflow-staging-v3")
SOURCE = "0727129dfe1b0f6d3e44506bc23aa4ccf4aec56b0c7af0b9065ff15fdd493d93"
IMAGE = "sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0"
OLD_IMAGE = "sha256:bdeee6cf60007d1becf5b04131e75430ddc055cb239a11f0498913d9e88ae583"
LAYERS = (
    "/opt/lensflow-staging-v3/docker-compose.yml",
    "/opt/lensflow-staging-v3/releases/m2-r1-454afae5932b-02/compose.m2-r1.override.json",
    "/opt/lensflow-staging-v3/releases/m2-r2-933d83ab28e1-01/compose.private-pilot.json",
    "/opt/lensflow-staging-v3/releases/roadshow-589647a43224-01/compose.roadshow.private.json",
    "/opt/lensflow-staging-v3/releases/roadshow-auth-window-01/compose.auth-window.json",
    "/opt/lensflow-staging-v3/releases/roadshow-bookability-32e5191f538f-01/compose.api-patch.json",
)
ENVIRONMENT_KEYS = frozenset({
    "LENSFLOW_SOURCE_SHA256", "STAGING_AUTH_SOURCE_SHA256", "AUTH_DUAL_CUSTOMER_USER_IDS",
    "AUTH_DUAL_CUSTOMER_SOURCE_SHA256", "STAGING_AUTH_CLOUD_RELEASE_ENABLED",
    "STAGING_AUTH_CLOUD_RELEASE_BUSINESS_PHONES", "STAGING_AUTH_CLOUD_RELEASE_ADMIN_USER_IDS",
    "STAGING_AUTH_PILOT_ID", "STAGING_AUTH_PILOT_STARTED_AT", "STAGING_AUTH_PILOT_EXPIRES_AT",
    "STAGING_AUTH_PILOT_PHONES", "STAGING_AUTH_PILOT_SMS_LIMIT", "STAGING_AUTH_ROADSHOW_BUSINESS_PHONES",
    "SMS_REAL_SEND_ALLOWLIST", "STAGING_AUTH_PILOT_WECHAT_REQUEST_LIMIT", "STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT",
})


def require(condition, code):
    if not condition:
        raise RuntimeError(code)


def _sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _utc(value):
    parsed = datetime.fromisoformat(value)
    require(parsed.tzinfo is not None and parsed.utcoffset() == timedelta(0), "SWITCH_ABSOLUTE_UTC_REQUIRED")
    return parsed


def validate_environment(environment, administrator_id, *, now=None):
    require(type(administrator_id) is int and 0 < administrator_id <= 2**31 - 1,
            "SWITCH_ADMINISTRATOR_ID_INVALID")
    require(isinstance(environment, dict) and set(environment) == ENVIRONMENT_KEYS
            and all(isinstance(v, str) and not any(c in v for c in "\r\n\0") for v in environment.values()),
            "SWITCH_ENVIRONMENT_SCOPE_INVALID")
    for name in ("LENSFLOW_SOURCE_SHA256", "STAGING_AUTH_SOURCE_SHA256", "AUTH_DUAL_CUSTOMER_SOURCE_SHA256"):
        require(environment[name] == SOURCE, "SWITCH_SOURCE_ENVIRONMENT_CHANGED")
    require(environment["AUTH_DUAL_CUSTOMER_USER_IDS"] == str(administrator_id)
            and environment["STAGING_AUTH_CLOUD_RELEASE_ADMIN_USER_IDS"] == str(administrator_id)
            and environment["STAGING_AUTH_CLOUD_RELEASE_ENABLED"] == "true"
            and environment["STAGING_AUTH_ROADSHOW_BUSINESS_PHONES"] == "", "SWITCH_ADMIN_SCOPE_CHANGED")
    phones = environment["STAGING_AUTH_PILOT_PHONES"].split(",")
    require(len(phones) == len(set(phones)) == 3 and all(re.fullmatch(r"\+861[3-9][0-9]{9}", p) for p in phones),
            "SWITCH_PHONE_SCOPE_INVALID")
    for name in ("STAGING_AUTH_CLOUD_RELEASE_BUSINESS_PHONES", "SMS_REAL_SEND_ALLOWLIST"):
        require(set(environment[name].split(",")) == set(phones)
                and len(environment[name].split(",")) == 3, "SWITCH_PHONE_SCOPE_CHANGED")
    require(re.fullmatch(r"cloudrelease-[a-f0-9]{16}", environment["STAGING_AUTH_PILOT_ID"])
            and environment["STAGING_AUTH_PILOT_SMS_LIMIT"] in {"1", "2", "3", "4", "5"}
            and environment["STAGING_AUTH_PILOT_WECHAT_REQUEST_LIMIT"] == "20"
            and environment["STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT"] == "0", "SWITCH_PROVIDER_BUDGET_CHANGED")
    start = _utc(environment["STAGING_AUTH_PILOT_STARTED_AT"])
    end = _utc(environment["STAGING_AUTH_PILOT_EXPIRES_AT"])
    current = datetime.now(UTC) if now is None else now
    require(timedelta(0) < end-start <= timedelta(hours=4) and start <= current < end
            and end-current >= timedelta(minutes=5), "SWITCH_AUTH_WINDOW_INVALID")


def compare_config(old, new, image_id, environment):
    """Exact full-Compose equality after the only authorized API delta."""
    require(image_id == IMAGE and isinstance(old, dict) and isinstance(new, dict), "SWITCH_CONFIG_INPUT_INVALID")
    expected = copy.deepcopy(old)
    try:
        require(set(expected["services"]) == {"api", "db", "proxy"}, "SWITCH_PROJECT_SERVICES_CHANGED")
        expected["services"]["api"]["image"] = image_id
        expected["services"]["api"]["environment"].update(environment)
    except (KeyError, TypeError, AttributeError):
        raise RuntimeError("SWITCH_CONFIG_STRUCTURE_INVALID") from None
    require(expected == new, "SWITCH_ONLY_REVIEWED_API_DELTA_ALLOWED")


def network_ids(row):
    return {name: value["NetworkID"] for name, value in row["networks"].items()}


def _preserved_running(row, service, *, allow_dependency_unhealthy=False):
    health = {"healthy", "unhealthy"} if service == "proxy" and allow_dependency_unhealthy else {"healthy"}
    require(row["running"] is True and row["state"] == "running" and row["health"] in health
            and row["oom"] is False and row["restarts"] == 0,
            "SWITCH_PRESERVED_" + service.upper() + "_UNHEALTHY")


def _compare_proxy(before, after, *, require_healthy=False):
    # Its existing healthcheck depends on the deliberately stopped upstream.
    # Only health may vary; every identity/config/resource field stays exact.
    require({k: v for k, v in before.items() if k != "health"}
            == {k: v for k, v in after.items() if k != "health"}, "SWITCH_PROXY_BOUNDARY_CHANGED")
    _preserved_running(before, "proxy", allow_dependency_unhealthy=True)
    _preserved_running(after, "proxy", allow_dependency_unhealthy=not require_healthy)


def compare_baseline(actual, baseline, old_api_id, *, quiesced=True):
    """Existing API is deliberately stopped; runtime endpoint/IP is not identity."""
    require(set(actual) == set(baseline) == {"api", "db", "proxy"}, "SWITCH_CONTAINER_SET_CHANGED")
    fields = ("id", "name", "service", "project", "owner", "imageID", "user", "memory", "swap", "cpu",
              "pids", "ports", "mounts", "logging", "composeFiles")
    for service in actual:
        for field in fields:
            current, previous = actual[service][field], baseline[service][field]
            if field == "ports":
                # The historical snapshot used runtime NetworkSettings.Ports;
                # this projection uses persistent exposure + HostConfig bindings.
                # An absent key and an unbound null expose no host listener.
                # Preserve every non-null binding exactly, including empty lists.
                current = {key: value for key, value in current.items() if value is not None}
                previous = {key: value for key, value in previous.items() if value is not None}
            require(current == previous,
                    "SWITCH_EXISTING_BOUNDARY_CHANGED_" + service.upper() + "_" + field.upper())
        require(network_ids(actual[service]) == network_ids(baseline[service]), "SWITCH_EXISTING_NETWORK_CHANGED")
    require(actual["api"]["id"] == old_api_id and actual["api"]["imageID"] == OLD_IMAGE
            and actual["api"]["running"] is not quiesced, "SWITCH_OLD_API_RUNNING_STATE_INVALID")
    if not quiesced:
        require(actual["api"]["health"] == "healthy" and actual["api"]["oom"] is False
                and actual["api"]["restarts"] == 0, "SWITCH_OLD_API_UNHEALTHY")
    _preserved_running(actual["db"], "db")
    _preserved_running(actual["proxy"], "proxy", allow_dependency_unhealthy=quiesced)


def compare_boundaries(before, after, plan, *, require_proxy_healthy=False):
    require(set(before) == set(after) == {"api", "db", "proxy"}, "SWITCH_CONTAINER_SET_CHANGED")
    require(before["db"] == after["db"], "SWITCH_DB_OR_PROXY_CHANGED")
    _preserved_running(after["db"], "db")
    _compare_proxy(before["proxy"], after["proxy"], require_healthy=require_proxy_healthy)
    old, new = before["api"], after["api"]
    require(new["id"] != old["id"] and new["imageID"] == IMAGE and new["state"] == "running"
            and new["running"] is True and new["health"] == "healthy"
            and new["oom"] is False and new["restarts"] == 0, "SWITCH_NEW_API_NOT_HEALTHY")
    for field in ("name", "service", "project", "owner", "user", "memory", "swap", "cpu", "pids", "ports",
                  "mounts", "logging", "security"):
        require(new[field] == old[field], "SWITCH_API_BOUNDARY_CHANGED")
    require(network_ids(old) == network_ids(new), "SWITCH_API_NETWORK_CHANGED")
    require(new["composeFiles"].split(",") == list(LAYERS) + [str(plan["deltaPath"])],
            "SWITCH_COMPOSE_LINEAGE_CHANGED")


def _wait_proxy_healthy(guard, proxy_id, before, *, timeout=45):
    require(type(timeout) is int and 1 <= timeout <= 45, "SWITCH_PROXY_WAIT_BOUNDARY")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        current = _selected(guard, proxy_id)
        _compare_proxy(before, current)
        if current["health"] == "healthy":
            return
        time.sleep(1)
    raise RuntimeError("SWITCH_PROXY_HEALTH_TIMEOUT")


def _private_file(path):
    path = Path(path)
    metadata = path.lstat()
    require(path.resolve() == path and stat.S_ISREG(metadata.st_mode) and not path.is_symlink()
            and metadata.st_uid == 0 and not metadata.st_mode & 0o022, "SWITCH_CONFIG_FILE_UNTRUSTED")
    return metadata


def _layers(plan):
    rows = plan["composeLayers"]
    require(isinstance(rows, list) and [row["path"] for row in rows] == list(LAYERS), "SWITCH_SIX_COMPOSE_LAYERS_REQUIRED")
    for row in rows:
        require(re.fullmatch(r"[a-f0-9]{64}", row["sha256"]), "SWITCH_LAYER_SHA_FORMAT")
        _private_file(row["path"])
        require(_sha(row["path"]) == row["sha256"], "SWITCH_OLD_COMPOSE_CHANGED")
    _private_file(ROOT / ".env")
    return {str(row["path"]): row["sha256"] for row in rows} | {str(ROOT / ".env"): _sha(ROOT / ".env")}


def _compose(guard, delta, args):
    command = ["compose", "--project-name", PROJECT, "--env-file", str(ROOT / ".env")]
    for path in (*LAYERS, *((str(delta),) if delta is not None else ())):
        command += ["-f", path]
    return guard.run(guard.DOCKER + command + args, timeout=120)


def _selected(guard, cid):
    expressions = [".Id", ".Name", ".Image", ".Config.User", '(index .Config.Labels "com.docker.compose.service")',
        '(index .Config.Labels "com.docker.compose.project")', '(index .Config.Labels "lensflow.s1.owner")',
        ".State.Status", ".State.Running", ".State.Health.Status", ".State.OOMKilled", ".RestartCount",
        ".HostConfig.Memory", ".HostConfig.MemorySwap", ".HostConfig.NanoCpus", ".HostConfig.PidsLimit",
        ".Config.ExposedPorts", ".Mounts", ".NetworkSettings.Networks", ".HostConfig.LogConfig",
        '(index .Config.Labels "com.docker.compose.project.config_files")', ".HostConfig.Privileged",
        ".HostConfig.ReadonlyRootfs", ".HostConfig.CapAdd", ".HostConfig.CapDrop", ".HostConfig.SecurityOpt",
        ".HostConfig.PortBindings"]
    values = guard.run(guard.DOCKER + ["container", "inspect", "--format",
        "\n".join("{{json " + field + "}}" for field in expressions), cid]).splitlines()
    require(len(values) == len(expressions), "SWITCH_CONTAINER_PROJECTION_INCOMPLETE")
    values = [json.loads(value) for value in values]
    keys = ("id", "name", "imageID", "user", "service", "project", "owner", "state", "running", "health", "oom",
            "restarts", "memory", "swap", "cpu", "pids", "ports", "mounts", "networks", "logging", "composeFiles")
    row = dict(zip(keys, values[:21], strict=True))
    row["security"] = dict(zip(("privileged", "readonlyRootfs", "capAdd", "capDrop", "securityOpt"), values[21:26], strict=True))
    # Runtime NetworkSettings.Ports can clear while the old API is stopped.
    # Persistent exposure/bindings retain the exact public-port boundary.
    row["ports"] = {port: None for port in row["ports"] or {}} | (values[26] or {})
    row["mounts"] = sorted(row["mounts"], key=lambda item: (item["Destination"], item["Source"]))
    row["networks"] = {name: {"NetworkID": item["NetworkID"]} for name, item in sorted(row["networks"].items())}
    return row


def _containers(guard, plan, api_id=None):
    ids = dict(plan["hostGuard"]["containerIDs"])
    if api_id:
        ids["api"] = api_id
    actual = set(guard.run(guard.DOCKER + ["ps", "-aq", "--no-trunc"]).splitlines())
    require(actual == set(ids.values()), "SWITCH_UNKNOWN_CONTAINER_RESOURCE")
    return {service: _selected(guard, cid) for service, cid in ids.items()}


def _host_services(plan, guard):
    expected = plan["hostGuard"]
    require(os.geteuid() == 0 and socket.gethostname() == expected["host"] == "iZ7xvc6kgcbss4vkj304raZ",
            "SWITCH_HOST_CHANGED")
    require(guard.run(guard.DOCKER + ["info", "--format", "{{.ID}}"]) == expected["engineID"]
            == "12711407-d20e-43a0-817e-81d4f2a255e7", "SWITCH_ENGINE_CHANGED")
    for name, state in expected["units"].items():
        values = guard.run(["/usr/bin/systemctl", "show", name, "--property=LoadState,ActiveState,SubState,MainPID"])
        require(dict(line.split("=", 1) for line in values.splitlines() if "=" in line) == state,
                "SWITCH_ORIGINAL_SERVICE_CHANGED")
    listeners = sorted({line.split()[3] for line in guard.run(["/usr/bin/ss", "-H", "-lnt"]).splitlines()})
    require(listeners == expected["tcpListeners"], "SWITCH_ORIGINAL_LISTENERS_CHANGED")


def admin_ready_sql(administrator_id):
    """Exactly the same read-only query is rehearsed on copy, then used on source."""
    require(type(administrator_id) is int and 0 < administrator_id <= 2**31 - 1,
            "SWITCH_ADMINISTRATOR_ID_INVALID")
    return (
        "BEGIN READ ONLY;SET LOCAL statement_timeout='5s';"
        "SELECT json_build_object('database',current_database(),'role',current_user,"
        "'comment',(SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()),"
        "'revision',(SELECT version_num FROM alembic_version),'administratorReady',"
        "EXISTS(SELECT 1 FROM users u JOIN phone_identities p ON p.user_id=u.id WHERE u.id="
        + str(administrator_id)
        + " AND u.role='admin' AND u.is_active AND u.password_hash IS NOT NULL AND u.phone=p.phone"
        " AND p.verified_at IS NOT NULL AND p.verification_method IN ('sms','wechat_phone','trusted_migration')"
        " AND NOT EXISTS(SELECT 1 FROM company_memberships m WHERE m.user_id=u.id)));COMMIT;"
    )


def _administrator_ready(plan, guard, database):
    gate_copy = _gate_copy(plan)
    require(database in {PROJECT + "_app", gate_copy}, "SWITCH_READINESS_DATABASE_NOT_ALLOWED")
    value = json.loads(guard.run(guard.DOCKER + ["exec", plan["hostGuard"]["containerIDs"]["db"],
        "psql", "-X", "-q", "-w", "-U", PROJECT + "_app", "-d", database, "-At", "--set", "ON_ERROR_STOP=1", "-c",
        admin_ready_sql(plan["administratorID"])]))
    require(isinstance(value, dict) and value.get("database") == database and value.get("role") == PROJECT + "_app"
            and value.get("revision") == "f3c4a7b9d10e" and value.get("administratorReady") is True,
            "SWITCH_SOURCE_OR_ADMIN_NOT_READY")
    if database == gate_copy:
        require(value.get("comment") == plan["adminAccessGate"]["comment"], "SWITCH_COPY_OWNER_CHANGED")
    return value


def _gate_copy(plan):
    gate = plan["adminAccessGate"]
    require(isinstance(gate.get("database"), str) and re.fullmatch(r"lf_cr_restore_[a-f0-9]{16}", gate["database"])
            and isinstance(gate.get("comment"), str) and re.fullmatch(r"lensflow-cloud-release:[a-f0-9]{32}", gate["comment"]),
            "SWITCH_OWNED_GATE_COPY_REQUIRED")
    return gate["database"]


def _copy_ready(plan, guard):
    _administrator_ready(plan, guard, _gate_copy(plan))


def _source_ready(plan, guard):
    _administrator_ready(plan, guard, PROJECT + "_app")


def stop_owned_new_api(plan, guard):
    """Only a new API bearing exact image/project/owner/override lineage may stop."""
    candidates = guard.run(guard.DOCKER + ["ps", "-aq", "--no-trunc", "--filter", "label=com.docker.compose.project=" + PROJECT,
        "--filter", "label=com.docker.compose.service=api"]).splitlines()
    stopped = []
    for cid in candidates:
        if cid == plan["hostGuard"]["containerIDs"]["api"]:
            continue
        require(re.fullmatch(r"[a-f0-9]{64}", cid), "SWITCH_STOPLOSS_ID_AMBIGUOUS")
        row = _selected(guard, cid)
        if (row["imageID"] == IMAGE and row["project"] == PROJECT and row["service"] == "api"
            and row["owner"] == plan["baseline"]["api"]["owner"]
            and row["composeFiles"].split(",") == list(LAYERS) + [str(plan["deltaPath"])]):
            guard.run(guard.DOCKER + ["stop", "--time", "20", cid], timeout=30)
            stopped.append(cid)
    return stopped


def _health():
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    statuses = {}
    for path, expected in (("/health", 200), ("/ready", 200), ("/api/v1/auth/me", 401)):
        try:
            with opener.open("http://127.0.0.1:47115" + path, timeout=5) as response:
                status, headers = response.status, response.headers
        except urllib.error.HTTPError as error:
            status, headers = error.code, error.headers
        require(status == expected, "SWITCH_HTTP_HEALTH_FAILED")
        if path.endswith("/me"):
            require("no-store" in headers.get("Cache-Control", ""), "SWITCH_AUTH_CACHE_UNSAFE")
        statuses[path] = status
    return statuses


def _plan(plan):
    require(isinstance(plan, dict) and re.fullmatch(r"cloud-[a-f0-9]{12}-[a-f0-9]{8}", plan["releaseDirectory"])
            and re.fullmatch(r"[a-f0-9]{16}", plan["nonce"]), "SWITCH_RELEASE_SCOPE_INVALID")
    validate_environment(plan["environment"], plan["administratorID"])
    gate = plan["adminAccessGate"]
    require(gate["status"] == "OWNED_COPY_ADMIN_REQUEST_LAYER_VERIFIED" and gate["sourceSHA256"] == SOURCE
            and re.fullmatch(r"[a-f0-9]{64}", gate["receiptSHA256"]), "SWITCH_HOLDER_GATE_REQUIRED")
    _gate_copy(plan)
    release = ROOT / "releases" / plan["releaseDirectory"]
    metadata = release.lstat()
    require(release.resolve() == release and stat.S_ISDIR(metadata.st_mode) and metadata.st_uid == 0
            and stat.S_IMODE(metadata.st_mode) == 0o700, "SWITCH_PRIVATE_RELEASE_REQUIRED")
    return dict(plan, deltaPath=str(release / ("compose.cloud-auth-" + plan["nonce"] + ".json")))


def _binding(plan):
    values = copy.deepcopy(plan)
    values.pop("liveReady", None)  # Actual source-DB checks happen only after migration.
    return hashlib.sha256(json.dumps(values, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _write_private(path, value):
    with Path(path).open("x", encoding="utf-8") as stream:
        os.fchmod(stream.fileno(), 0o600)
        json.dump(value, stream)
        stream.flush()
        os.fsync(stream.fileno())


def _image(guard):
    label = guard.run(guard.DOCKER + ["image", "inspect", "--format", '{{.Id}}\n{{.Config.User}}\n{{index .Config.Labels "org.lensflow.source.sha256"}}', IMAGE]).splitlines()
    require(label == [IMAGE, "10001:10001", SOURCE], "SWITCH_FROZEN_IMAGE_CHANGED")


def _static_validation(plan, guard, environment):
    """One owned network-none newimage check; no application lifespan/DB/provider."""
    name = "lf_cr_config_" + plan["nonce"]
    require(not guard.run(guard.DOCKER + ["ps", "-aq", "--filter", "name=^/" + name + "$"]), "SWITCH_VALIDATOR_NAME_CONFLICT")
    path = Path(plan["deltaPath"]).with_name("validator-" + plan["nonce"] + ".env")
    created = False
    owned = None
    try:
        with path.open("x", encoding="utf-8") as stream:
            created = True
            metadata = os.fstat(stream.fileno())
            owned = (metadata.st_dev, metadata.st_ino)
            os.fchmod(stream.fileno(), 0o600)
            for key, value in environment.items():
                require(re.fullmatch(r"[A-Z0-9_]+", key) and isinstance(value, str)
                        and not any(c in value for c in "\r\n\0"), "SWITCH_VALIDATOR_ENV_FORMAT")
                stream.write(key + "=" + value + "\n")
        code = ("import logging,signal;logging.disable(logging.CRITICAL);signal.alarm(40);"
                "from scripts.staging_v2.runtime import verify_source;verify_source(" + repr(SOURCE) + ");"
                "from app.core.config import settings;from app.core.staging import validate_staging;"
                "r=validate_staging(settings);assert r['authProfile']['smsEnabled'] is True;"
                "assert r['authProfile']['wechatEnabled'] is True;print('CLOUD_STATIC_AUTH_CONFIG_VERIFIED')")
        output = guard.run(guard.DOCKER + ["run", "--rm", "--pull=never", "--no-healthcheck", "--name", name,
            "--label", "lensflow.cloud.config=" + plan["nonce"], "--network", "none", "--read-only", "--memory", "256m",
            "--cpus", "0.5", "--pids-limit", "32", "--env-file", str(path), "--entrypoint", "python", IMAGE, "-c", code], timeout=55)
        require(output.splitlines()[-1:] == ["CLOUD_STATIC_AUTH_CONFIG_VERIFIED"], "SWITCH_STATIC_CONFIG_NOT_VERIFIED")
    finally:
        if created:
            metadata = path.lstat()
            require(not path.is_symlink() and stat.S_ISREG(metadata.st_mode)
                    and (metadata.st_dev, metadata.st_ino) == owned, "SWITCH_VALIDATOR_ENV_OWNERSHIP_CHANGED")
            path.unlink()
        candidate = guard.run(guard.DOCKER + ["ps", "-aq", "--no-trunc", "--filter", "name=^/" + name + "$"], timeout=5)
        if candidate:
            require(re.fullmatch(r"[a-f0-9]{64}", candidate), "SWITCH_VALIDATOR_ID_AMBIGUOUS")
            owner = guard.run(guard.DOCKER + ["inspect", "--format", '{{.Image}}\n{{index .Config.Labels "lensflow.cloud.config"}}', candidate], timeout=5).splitlines()
            require(owner == [IMAGE, plan["nonce"]], "SWITCH_VALIDATOR_OWNERSHIP_UNKNOWN")
            guard.run(guard.DOCKER + ["stop", "--time", "2", candidate], timeout=6)
            require(not guard.run(guard.DOCKER + ["ps", "-aq", "--filter", "name=^/" + name + "$"], timeout=5),
                    "SWITCH_VALIDATOR_NOT_REMOVED")


def prepare_override(plan, guard):
    """Before quiescence: create private override and validate its exact config.

    Returned context stays inside the remote driver; it contains no Env body.
    It is required by apply() after source migration and authorized promotion.
    """
    plan = _plan(plan)
    guard.host_guard(plan["hostGuard"])
    before = _containers(guard, plan)
    compare_baseline(before, plan["baseline"], plan["hostGuard"]["containerIDs"]["api"], quiesced=False)
    hashes = _layers(plan)
    _image(guard)
    old = json.loads(_compose(guard, None, ["config", "--format", "json"]))
    require(old["services"]["api"]["environment"]["LENSFLOW_SOURCE_SHA256"]
            == "32e5191f538f06bff24a249acaaee7eea4675db9a0383962665c77898c4b5781", "SWITCH_OLD_SOURCE_CHANGED")
    _write_private(plan["deltaPath"], {"services": {"api": {"image": IMAGE, "environment": plan["environment"]}}})
    updated = json.loads(_compose(guard, plan["deltaPath"], ["config", "--format", "json"]))
    compare_config(old, updated, IMAGE, plan["environment"])
    _static_validation(plan, guard, updated["services"]["api"]["environment"])
    # Execute the exact production-readiness query on the verified real f3 copy
    # while the old API still runs. A new SQL error cannot strand the source.
    _copy_ready(plan, guard)
    old = updated = None
    require(all(_sha(path) == digest for path, digest in hashes.items()), "SWITCH_PRESERVED_CONFIG_CHANGED")
    require(_containers(guard, plan) == before, "SWITCH_CONTAINERS_CHANGED_DURING_PREPARE")
    guard.host_guard(plan["hostGuard"])
    return {"prepared": True, "bindingSHA256": _binding(plan), "deltaPath": plan["deltaPath"],
            "deltaSHA256": _sha(plan["deltaPath"]), "hashes": hashes, "staticConfigVerified": True,
            "copyReadinessSQLVerified": True}


def apply(plan, guard, prepared):
    """Return coarse receipt. Any failure stops only an owned new API, no rollback.

    Required plan: releaseDirectory(name),nonce,administratorID,environment,
    composeLayers(path/SHA),baseline(preflight project metadata),hostGuard,
    adminAccessGate(status/sourceSHA256/receiptSHA256/database/comment),liveReady three flags.
    Caller must already have completed actual backup/restore/source migration.
    """
    attempted = False
    plan = _plan(plan)
    require(plan["liveReady"] == {"sourceF3": True, "administratorPrepared": True, "oldAPIQuiesced": True},
            "SWITCH_LIVE_GATES_REQUIRED")
    require(prepared.get("prepared") is True and prepared.get("staticConfigVerified") is True
            and prepared.get("copyReadinessSQLVerified") is True
            and prepared.get("bindingSHA256") == _binding(plan) and prepared.get("deltaPath") == plan["deltaPath"],
            "SWITCH_PREPARED_CONFIG_CONTEXT_REQUIRED")
    delta = Path(plan["deltaPath"])
    receipt = {"status": "API_SWITCH_NOT_VERIFIED", "sourceMigrationPerformed": False,
               "providerCalls": 0, "automaticRollback": False, "oldAPIResumed": False}
    try:
        _host_services(plan, guard)
        before = _containers(guard, plan)
        compare_baseline(before, plan["baseline"], plan["hostGuard"]["containerIDs"]["api"])
        hashes = _layers(plan)
        require(hashes == prepared["hashes"] and _sha(delta) == prepared["deltaSHA256"], "SWITCH_PREPARED_CONFIG_CHANGED")
        _source_ready(plan, guard)
        _image(guard)
        require(all(_sha(path) == digest for path, digest in hashes.items()), "SWITCH_CONFIG_CHANGED_BEFORE_UP")
        _source_ready(plan, guard)
        current = _containers(guard, plan)
        require(current["api"] == before["api"] and current["db"] == before["db"],
                "SWITCH_CONTAINERS_CHANGED_BEFORE_UP")
        _compare_proxy(before["proxy"], current["proxy"])
        attempted = True
        _compose(guard, delta, ["up", "-d", "--no-deps", "--pull", "never", "api"])
        deadline = time.monotonic() + 90
        api_id = None
        while time.monotonic() < deadline:
            candidate = _compose(guard, delta, ["ps", "-q", "api"]).strip()
            if re.fullmatch(r"[a-f0-9]{64}", candidate):
                row = _selected(guard, candidate)
                if row["running"] and row["health"] == "healthy" and not row["oom"]:
                    api_id = candidate
                    break
            time.sleep(1)
        require(api_id is not None, "SWITCH_API_HEALTH_TIMEOUT")
        after = _containers(guard, plan, api_id)
        compare_boundaries(before, after, plan)
        proxy = plan["hostGuard"]["containerIDs"]["proxy"]
        guard.run(guard.DOCKER + ["exec", proxy, "nginx", "-t"])
        guard.run(guard.DOCKER + ["exec", proxy, "nginx", "-s", "reload"])
        statuses = _health()
        _wait_proxy_healthy(guard, proxy, before["proxy"])
        compare_boundaries(before, _containers(guard, plan, api_id), plan, require_proxy_healthy=True)
        require(all(_sha(path) == digest for path, digest in hashes.items()), "SWITCH_PRESERVED_CONFIG_CHANGED")
        updated_guard = copy.deepcopy(plan["hostGuard"])
        updated_guard["containerIDs"]["api"] = api_id
        updated_guard["imageIDs"]["api"] = IMAGE
        guard.host_guard(updated_guard)
        receipt.update(status="CLOUD_API_SWITCH_VERIFIED", apiContainerID=api_id, imageID=IMAGE, sourceSHA256=SOURCE,
                       composeOverride=str(delta), composeOverrideSHA256=_sha(delta), originalServicesVerified=True,
                       dbAndProxyPreserved=True, httpStatuses=statuses)
    except Exception as error:  # noqa: BLE001 - never export Compose/Env/SQL/HTTP diagnostics.
        code = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
        receipt["reason"] = code
        if attempted:
            try:
                receipt["ownedNewAPIStopped"] = stop_owned_new_api(plan, guard)
            except Exception:  # noqa: BLE001 - unknown resources must remain untouched.
                receipt["stopLossOwnershipUnknown"] = True
        receipt["manualRecoveryRequired"] = True
    return receipt
