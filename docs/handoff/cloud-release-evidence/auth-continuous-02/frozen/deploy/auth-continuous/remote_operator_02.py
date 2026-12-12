"""Operation 02: OS-independent Linux contract for the bounded API increment.

Import is inert. Only a freshly approved caller may invoke initialize/apply.
Old files, secret values, DB, proxy identity, dependencies and daemon stay intact.
Diagnostics and full Compose data remain private on the admitted remote host.
"""

import copy
import hashlib
import json
import os
import re
import signal
import stat
import subprocess
import tarfile
import time
import types
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath

ROOT = Path("/opt/lensflow-staging-v3")
PROJECT = "lensflow_s1_de6826c95049bd23"
BASE_IMAGE = "sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0"
CURRENT_API = "df95db1bf6d6bd4b105d1ebca47c5ace4229d058b79f8e7add26fead862d0ba3"
PRIOR_SOURCE = "0727129dfe1b0f6d3e44506bc23aa4ccf4aec56b0c7af0b9065ff15fdd493d93"
OWNER = "s1-owned:716a8c96d9042d781b20281c7bf910815541c29f634a812b7285442b9907dd33"
REVISION = "f3c4a7b9d10e"
SEVENTH = "/opt/lensflow-staging-v3/releases/cloud-0727129dfe1b-5d741b05/compose.cloud-auth-5d741b0580506080.json"
SEVENTH_SHA = "d70ce4e818ec267be89d6b3af8dba9429633e4ebbf3fb89cd076ff0bbaab50d8"
EIGHTH = "/opt/lensflow-staging-v3/releases/cloud-wechat-window-01/compose.wechat-window.json"
PRIOR_WINDOW = {"issuedAt": "2026-11-13T03:29:39+00:00", "expiresAt": "2026-11-13T07:29:39+00:00", "smsUsed": 3}
SOURCE_KEYS = ("LENSFLOW_SOURCE_SHA256", "STAGING_AUTH_SOURCE_SHA256", "AUTH_DUAL_CUSTOMER_SOURCE_SHA256")
CONTINUOUS_KEYS = frozenset({"AUTH_CONTINUOUS_ENABLED", "AUTH_CONTINUOUS_SOURCE_SHA256",
    "AUTH_CONTINUOUS_AUDIENCE", "AUTH_CONTINUOUS_DAILY_BUDGET", "AUTH_CONTINUOUS_ADMIN_USER_IDS"})
ENVIRONMENT_KEYS = frozenset(SOURCE_KEYS) | CONTINUOUS_KEYS
MAX_SECONDS = 1200
STOPLOSS_SECONDS = 60
PREFIX = "CLOUD_AUTH_CONTINUOUS_RESULT "


def require(value, code):
    if not value:
        raise RuntimeError(code)


def utc(raw):
    value = datetime.fromisoformat(raw)
    require(value.tzinfo is not None and value.utcoffset() == timedelta(0), "CONTINUOUS_ABSOLUTE_UTC_REQUIRED")
    return value


def prior_delta(window):
    require(window == PRIOR_WINDOW, "CONTINUOUS_PRIOR_WINDOW_RECEIPT_CHANGED")
    return {"services": {"api": {"environment": {
        "STAGING_AUTH_PILOT_STARTED_AT": window["issuedAt"],
        "STAGING_AUTH_PILOT_EXPIRES_AT": window["expiresAt"],
        "STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT": "1",
        "STAGING_AUTH_PILOT_SMS_LIMIT": str(window["smsUsed"]),
    }}}}


def expected_eighth_sha(window):
    # Match the existing writer exactly; hash freshly read remote bytes later.
    return hashlib.sha256(json.dumps(prior_delta(window), indent=2).encode()).hexdigest()


def environment_delta(source):
    require(isinstance(source, str) and re.fullmatch(r"[a-f0-9]{64}", source), "CONTINUOUS_SOURCE_FORMAT")
    return {**{key: source for key in SOURCE_KEYS},
        "AUTH_CONTINUOUS_ENABLED": "true", "AUTH_CONTINUOUS_SOURCE_SHA256": source,
        "AUTH_CONTINUOUS_AUDIENCE": "public-cn", "AUTH_CONTINUOUS_DAILY_BUDGET": "unlimited",
        "AUTH_CONTINUOUS_ADMIN_USER_IDS": "5"}


def linux_path(value):
    """Validate serialized Linux metadata without host filesystem operations."""
    require(isinstance(value, str) and value and "\\" not in value
            and not any(ord(char) < 32 or ord(char) == 127 for char in value),
            "CONTINUOUS_LINUX_COMPOSE_PATH_REQUIRED")
    path = PurePosixPath(value)
    require(path.is_absolute() and path.root == "/" and path.as_posix() == value
            and ".." not in path.parts, "CONTINUOUS_LINUX_COMPOSE_PATH_REQUIRED")
    return value


def validate_linux_paths(plan, projection):
    """First pure gate: reject bad producers before admission or any writes."""
    rows = plan.get("composeLayers")
    require(isinstance(rows, list) and len(rows) == 8
            and all(isinstance(row, dict) and "path" in row for row in rows),
            "CONTINUOUS_LINUX_COMPOSE_PATH_REQUIRED")
    for row in rows:
        linux_path(row["path"])
    expected = [*projection.LAYERS, SEVENTH, EIGHTH]
    for value in expected:
        linux_path(value)
    return True


def validate_plan(plan, projection, *, now=None, reserve=STOPLOSS_SECONDS):
    validate_linux_paths(plan, projection)
    now = datetime.now(UTC) if now is None else now
    start, end, began = (utc(plan[key]) for key in ("issuedAt", "expiresAt", "operationStartedAt"))
    deadline = min(end, began + timedelta(seconds=MAX_SECONDS)) - timedelta(seconds=reserve)
    require(timedelta(0) < end - start <= timedelta(hours=4) and start <= began <= now < end
            and now < deadline,
            "CONTINUOUS_DEPLOYMENT_WINDOW_OR_TOTAL_TIMEOUT")
    require(re.fullmatch(r"[a-f0-9]{16}", plan["nonce"])
            and plan["releaseDirectory"] == "cloud-continuous-" + plan["sourceSHA256"][:12] + "-" + plan["nonce"][:8],
            "CONTINUOUS_RELEASE_NAMESPACE")
    require(plan["baseImageID"] == BASE_IMAGE and plan["currentAPI"] == CURRENT_API
            and plan["priorSourceSHA256"] == PRIOR_SOURCE and plan["owner"] == OWNER,
            "CONTINUOUS_CURRENT_RELEASE_IDENTITY_CHANGED")
    require(all(isinstance(plan[key], str) and re.fullmatch(r"[a-f0-9]{64}", plan[key])
                for key in ("sourceSHA256", "operatorSHA256", "dockerfileSHA256", "releaseSHA256",
                            "contextSHA256", "inputsSHA256", "siteConfigSHA256"))
            and plan["sourceSHA256"] != PRIOR_SOURCE, "CONTINUOUS_FROZEN_SHA_FORMAT")
    require(type(plan["contextBytes"]) is int and 0 < plan["contextBytes"] <= 20 * 1024**2
            and type(plan["inputsBytes"]) is int and 0 < plan["inputsBytes"] <= 2 * 1024**2,
            "CONTINUOUS_UPLOAD_BUDGET")
    host = plan["hostGuard"]
    require(set(host["containerIDs"]) == set(host["imageIDs"]) == {"api", "db", "proxy"}
            and host["containerIDs"]["api"] == CURRENT_API and host["imageIDs"]["api"] == BASE_IMAGE,
            "CONTINUOUS_HOST_GUARD_CURRENT_API_CHANGED")
    rows = plan["composeLayers"]
    require(isinstance(rows, list) and [r["path"] for r in rows] == [*projection.LAYERS, SEVENTH, EIGHTH]
            and all(set(r) == {"path", "sha256"} and re.fullmatch(r"[a-f0-9]{64}", r["sha256"]) for r in rows)
            and rows[-2]["sha256"] == SEVENTH_SHA
            and rows[-1]["sha256"] == expected_eighth_sha(plan["priorWindow"]),
            "CONTINUOUS_EXACT_EIGHT_LAYER_LINEAGE_REQUIRED")
    return deadline


def release_path(plan):
    parent = ROOT / "releases"
    require(parent.resolve() == parent and parent.is_dir() and parent.stat().st_uid == 0,
            "CONTINUOUS_RELEASE_PARENT_UNTRUSTED")
    target = parent / plan["releaseDirectory"]
    require(target.parent == parent, "CONTINUOUS_RELEASE_PATH_ESCAPE")
    return target


def private_directory(target):
    metadata = target.lstat()
    require(target.resolve() == target and stat.S_ISDIR(metadata.st_mode) and metadata.st_uid == 0
            and stat.S_IMODE(metadata.st_mode) == 0o700, "CONTINUOUS_PRIVATE_RELEASE_REQUIRED")


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        os.fchmod(stream.fileno(), 0o600)
        json.dump(value, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())


def compose(guard, plan, args, delta=None):
    command = ["compose", "--project-name", PROJECT, "--env-file", str(ROOT / ".env")]
    for row in plan["composeLayers"]:
        command += ["-f", row["path"]]
    if delta is not None:
        command += ["-f", str(delta)]
    return guard.run(guard.DOCKER + command + args, timeout=120)


def layers(plan, guard, projection):
    paths = [Path(row["path"]) for row in plan["composeLayers"]] + [ROOT / ".env"]
    for path in paths:
        projection._private_file(path)
    hashes = {str(path): guard.digest(path) for path in paths}
    require(all(hashes[row["path"]] == row["sha256"] for row in plan["composeLayers"]),
            "CONTINUOUS_ORIGINAL_COMPOSE_CHANGED")
    hashes.update(environment_files(plan, guard, projection))
    route = Path("/www/server/panel/vhost/nginx/lensflow.icu.conf")
    projection._private_file(route)
    require(guard.digest(route) == plan["siteConfigSHA256"], "CONTINUOUS_SITE_ROUTE_CHANGED")
    return hashes | {str(route): plan["siteConfigSHA256"]}


def environment_files(plan, guard, projection):
    # The eight approved source files are already admitted and hash-checked.
    # Avoid reading any additional path unless those exact files declare it.
    declared = any(re.search(r"(?<![A-Za-z0-9_])[\"']?env_file[\"']?\s*:",
                            Path(row["path"]).read_text()) for row in plan["composeLayers"])
    if not declared:
        return {}
    config = json.loads(compose(guard, plan, ["config", "--no-env-resolution", "--format", "json"]))
    allowed = {ROOT, *(Path(row["path"]).parent for row in plan["composeLayers"])}
    result = {}
    for service in config.get("services", {}).values():
        for entry in service.get("env_file", []):
            name = entry if isinstance(entry, str) else entry.get("path")
            require(isinstance(name, str), "CONTINUOUS_DECLARED_ENV_FILE_INVALID")
            path = Path(name)
            require(path.is_absolute() and path.parent in allowed and path.resolve() == path,
                    "CONTINUOUS_DECLARED_ENV_FILE_OUTSIDE_OWNED_LAYERS")
            projection._private_file(path)
            result[str(path)] = guard.digest(path)
    return result


def containers(plan, guard, projection, api_id=None):
    ids = dict(plan["hostGuard"]["containerIDs"])
    if api_id is not None:
        ids["api"] = api_id
    actual = set(guard.run(guard.DOCKER + ["ps", "-aq", "--no-trunc"]).splitlines())
    require(actual == set(ids.values()), "CONTINUOUS_UNKNOWN_CONTAINER_RESOURCE")
    rows = {name: projection._selected(guard, cid) for name, cid in ids.items()}
    for name, row in rows.items():
        require(row["project"] == PROJECT and row["service"] == name and row["owner"] == OWNER
                and row["running"] is True and row["state"] == "running" and row["health"] == "healthy"
                and row["oom"] is False and row["restarts"] == 0, "CONTINUOUS_CONTAINER_IDENTITY_OR_HEALTH_CHANGED")
    return rows


def compare_config(old, new, image, delta):
    require(set(delta) == ENVIRONMENT_KEYS and delta == environment_delta(delta["LENSFLOW_SOURCE_SHA256"]),
            "CONTINUOUS_EXACT_EIGHT_ENVIRONMENT_FIELDS_REQUIRED")
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", image) and image != BASE_IMAGE,
            "CONTINUOUS_NEW_IMAGE_REQUIRED")
    expected = copy.deepcopy(old)
    require(set(expected["services"]) == {"api", "db", "proxy"}, "CONTINUOUS_SERVICE_SET_CHANGED")
    expected["services"]["api"]["image"] = image
    expected["services"]["api"]["environment"].update(delta)
    require(expected == new, "CONTINUOUS_ONLY_API_IMAGE_AND_EIGHT_ENVIRONMENT_FIELDS_ALLOWED")


def old_environment(env):
    require(all(env.get(key) == PRIOR_SOURCE for key in SOURCE_KEYS)
            and env.get("AUTH_DUAL_CUSTOMER_USER_IDS") == "5"
            and env.get("STAGING_AUTH_CLOUD_RELEASE_ADMIN_USER_IDS") == "5"
            and env.get("STAGING_AUTH_PILOT_SMS_LIMIT") == "3"
            and env.get("STAGING_AUTH_PILOT_WECHAT_REQUEST_LIMIT") == "20"
            and env.get("STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT") == "1"
            and env.get("STAGING_AUTH_PILOT_STARTED_AT") == PRIOR_WINDOW["issuedAt"]
            and env.get("STAGING_AUTH_PILOT_EXPIRES_AT") == PRIOR_WINDOW["expiresAt"]
            and not CONTINUOUS_KEYS.intersection(env), "CONTINUOUS_PRIOR_AUTH_ENVIRONMENT_CHANGED")


def compare_containers(before, after, plan, image, delta):
    for service in ("db", "proxy"):
        require(before[service] == after[service], "CONTINUOUS_PRESERVED_CONTAINER_CHANGED")
    old, new = before["api"], after["api"]
    require(new["id"] != old["id"] and new["imageID"] == image, "CONTINUOUS_NEW_API_IDENTITY_CHANGED")
    for key in ("name", "service", "project", "owner", "user", "memory", "swap", "cpu", "pids",
                "ports", "mounts", "logging", "security", "networks"):
        require(new[key] == old[key], "CONTINUOUS_API_RESOURCE_OR_SECURITY_BOUNDARY_CHANGED")
    require(old["composeFiles"].split(",") == [r["path"] for r in plan["composeLayers"]]
            and new["composeFiles"].split(",") == [r["path"] for r in plan["composeLayers"]] + [str(delta)],
            "CONTINUOUS_API_COMPOSE_LINEAGE_CHANGED")


def revision(plan, guard):
    value = guard.run(guard.DOCKER + ["exec", plan["hostGuard"]["containerIDs"]["db"], "psql", "-X", "-q", "-w",
        "-U", PROJECT + "_app", "-d", PROJECT + "_app", "-At", "--set", "ON_ERROR_STOP=1", "-c",
        "BEGIN READ ONLY;SET LOCAL statement_timeout='5s';SELECT version_num FROM alembic_version;COMMIT;"])
    require(value == REVISION, "CONTINUOUS_DATABASE_REVISION_CHANGED")


def verify_upload(plan, guard, projection, target):
    private_directory(target)
    archive, inputs_path = target / "context.tar", target / "build-inputs.json"
    for path, size, digest in ((archive, plan["contextBytes"], plan["contextSHA256"]),
                               (inputs_path, plan["inputsBytes"], plan["inputsSHA256"])):
        projection._private_file(path)
        require(path.stat().st_size == size and guard.digest(path) == digest, "CONTINUOUS_UPLOADED_BYTES_CHANGED")
    inputs = json.loads(inputs_path.read_text())
    require(isinstance(inputs, list) and 1 <= len(inputs) <= 3005, "CONTINUOUS_INPUT_COUNT")
    names = []
    for row in inputs:
        require(set(row) == {"path", "bytes", "sha256"} and type(row["bytes"]) is int
                and 0 <= row["bytes"] <= 8 * 1024**2 and re.fullmatch(r"[a-f0-9]{64}", row["sha256"]),
                "CONTINUOUS_INPUT_RECORD")
        names.append(row["path"])
    require(len({name.casefold() for name in names}) == len(names), "CONTINUOUS_INPUT_DUPLICATE")
    expected = {"Dockerfile": plan["dockerfileSHA256"], "backend/scripts/create_admin.py": plan["operatorSHA256"]}
    require(all(any(r["path"] == name and r["sha256"] == digest for r in inputs) for name, digest in expected.items()),
            "CONTINUOUS_SUPPLEMENTAL_IDENTITY_CHANGED")
    context = target / "context"
    context.mkdir(mode=0o700)
    with tarfile.open(archive, "r:") as package:
        members = package.getmembers()
        require([m.name for m in members] == names and sum(m.size for m in members) <= 20 * 1024**2,
                "CONTINUOUS_CONTEXT_MEMBER_LIST_OR_BUDGET")
        for member, row in zip(members, inputs, strict=True):
            name = guard.validate_member(member, row)
            output = context.joinpath(*name.parts)
            require(output.resolve().is_relative_to(context), "CONTINUOUS_CONTEXT_PATH_ESCAPE")
            output.parent.mkdir(parents=True, exist_ok=True)
            with package.extractfile(member) as stream:
                body = stream.read()
            require(hashlib.sha256(body).hexdigest() == row["sha256"], "CONTINUOUS_CONTEXT_MEMBER_SHA")
            with output.open("xb") as stream:
                stream.write(body)
    # The image's existing V2 runtime independently checks all source records.
    manifest = json.loads((context / "lensflow-source-manifest-v2.json").read_bytes())
    require(manifest.get("sourceSHA256") == plan["sourceSHA256"], "CONTINUOUS_EMBEDDED_SOURCE_CHANGED")
    return context


def image_verifier(plan, guard, image, suffix, code):
    name = "lf_ca_" + plan["nonce"] + "_" + suffix
    require(not guard.run(guard.DOCKER + ["ps", "-aq", "--filter", "name=^/" + name + "$"]),
            "CONTINUOUS_VERIFIER_NAME_CONFLICT")
    try:
        return guard.run(guard.DOCKER + ["run", "--rm", "--pull=never", "--no-healthcheck", "--name", name,
            "--label", "lensflow.auth.continuous=" + plan["releaseSHA256"], "--network", "none", "--read-only",
            "--memory", "256m", "--cpus", "0.5", "--pids-limit", "32", "--entrypoint", "python", image, "-c", code], timeout=45)
    finally:
        candidate = guard.run(guard.DOCKER + ["ps", "-aq", "--no-trunc", "--filter", "name=^/" + name + "$"], timeout=5)
        if candidate:
            require(re.fullmatch(r"[a-f0-9]{64}", candidate), "CONTINUOUS_VERIFIER_ID_AMBIGUOUS")
            identity = guard.run(guard.DOCKER + ["inspect", "--format",
                '{{.Image}}\n{{index .Config.Labels "lensflow.auth.continuous"}}', candidate], timeout=5).splitlines()
            require(identity == [image, plan["releaseSHA256"]], "CONTINUOUS_VERIFIER_OWNERSHIP_UNKNOWN")
            guard.run(guard.DOCKER + ["stop", "--time", "2", candidate], timeout=6)


def build(plan, guard, projection, target):
    context = verify_upload(plan, guard, projection, target)
    require(json.loads(guard.run(guard.DOCKER + ["image", "inspect", "--format", "{{json .Id}}", BASE_IMAGE])) == BASE_IMAGE,
            "CONTINUOUS_CACHED_BASE_IMAGE_CHANGED")
    base_tag = "lensflow-continuous-base:" + plan["releaseSHA256"]
    new_tag = "lensflow-continuous-auth:" + plan["releaseSHA256"]
    for tag in (base_tag, new_tag):
        require(not guard.run(guard.DOCKER + ["image", "ls", "--filter", "reference=" + tag, "--format", "{{.ID}}"]),
                "CONTINUOUS_RELEASE_TAG_CONFLICT")
    guard.run(guard.DOCKER + ["image", "tag", BASE_IMAGE, base_tag])
    with (target / "build.log").open("xb") as log:
        os.fchmod(log.fileno(), 0o600)
        result = subprocess.run(guard.DOCKER + ["build", "--pull=false", "--network=none", "--memory=1g", "--memory-swap=1g",
            "--rm=true", "--force-rm=true",
            "--cpu-period=100000", "--cpu-quota=100000", "--build-arg", "BASE_IMAGE=" + base_tag,
            "--build-arg", "LENSFLOW_SOURCE_SHA256=" + plan["sourceSHA256"], "--build-arg",
            "OPERATOR_SHA256=" + plan["operatorSHA256"], "-t", new_tag, str(context)],
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            env=dict(os.environ, DOCKER_BUILDKIT="0"), timeout=360, check=False)
    require(result.returncode == 0, "CONTINUOUS_BUILD_FAILED_PRIVATE_LOG_RETAINED")
    values = guard.run(guard.DOCKER + ["image", "inspect", "--format",
        "{{json .Id}}\n{{json .Config.User}}\n{{json .Config.Labels}}", new_tag]).splitlines()
    image, user, labels = [json.loads(v) for v in values]
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", image) and image != BASE_IMAGE and user == "10001:10001"
            and labels.get("org.lensflow.source.sha256") == plan["sourceSHA256"]
            and labels.get("org.lensflow.operator.sha256") == plan["operatorSHA256"]
            and labels.get("org.lensflow.release") == "continuous-auth", "CONTINUOUS_BUILT_IMAGE_IDENTITY_CHANGED")
    packages = ("import importlib.metadata,json;print(json.dumps(sorted((d.metadata['Name'].lower(),d.version) "
                "for d in importlib.metadata.distributions()),separators=(',',':')))")
    before = image_verifier(plan, guard, BASE_IMAGE, "deps_old", packages)
    after = image_verifier(plan, guard, image, "deps_new", packages)
    require(before == after, "CONTINUOUS_DEPENDENCY_SET_CHANGED")
    code = ("from scripts.staging_v2.runtime import verify_source;verify_source(" + repr(plan["sourceSHA256"]) + ");"
        "import hashlib,pathlib;assert hashlib.sha256(pathlib.Path('/app/backend/operators/create_admin.py').read_bytes()).hexdigest()=="
        + repr(plan["operatorSHA256"]) + ";print('CONTINUOUS_RUNTIME_SOURCE_VERIFIED')")
    require(image_verifier(plan, guard, image, "source", code).splitlines()[-1:] == ["CONTINUOUS_RUNTIME_SOURCE_VERIFIED"],
            "CONTINUOUS_RUNTIME_SOURCE_NOT_VERIFIED")
    return image, new_tag, hashlib.sha256(before.encode()).hexdigest()


def static_validation(plan, guard, projection, image, environment, delta):
    # Reuse the reviewed helper while binding ONLY the two release identities in
    # a copied namespace. Its historical module/file constants remain intact.
    namespace = dict(projection._static_validation.__globals__, SOURCE=plan["sourceSHA256"], IMAGE=image)
    validator = types.FunctionType(projection._static_validation.__code__, namespace)
    validator({**plan, "deltaPath": str(delta)}, guard, environment)


def runtime_matches(guard, cid, environment):
    # Full-environment aggregate only: no individual low-entropy phone hash or
    # secret value enters argv, output, evidence, or any new host-side file.
    require(isinstance(environment, dict) and all(isinstance(k, str) and isinstance(v, str)
        for k, v in environment.items()), "CONTINUOUS_ENVIRONMENT_PROJECTION_INVALID")
    expected = hashlib.sha256(json.dumps(environment, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    code = ("import hashlib,json,os;keys=" + repr(sorted(environment)) + ";"
        "actual={k:os.environ.get(k) for k in keys};"
        "assert hashlib.sha256(json.dumps(actual,sort_keys=True,separators=(',',':')).encode()).hexdigest()==" + repr(expected)
        + ";print('CONTINUOUS_ENVIRONMENT_MATCHED')")
    require(guard.run(guard.DOCKER + ["exec", cid, "python", "-c", code], timeout=20).splitlines()[-1:]
            == ["CONTINUOUS_ENVIRONMENT_MATCHED"], "CONTINUOUS_RUNTIME_ENVIRONMENT_MISMATCH")


def runtime_environment(plan, guard, cid, environment):
    runtime_matches(guard, cid, environment)
    code = ("from scripts.staging_v2.runtime import verify_source;verify_source(" + repr(plan["sourceSHA256"]) + ");"
        "from app.core.config import settings as s;"
        "assert s.auth_continuous_enabled is True;"
        "assert s.auth_continuous_source_sha256==" + repr(plan["sourceSHA256"]) + ";"
        "assert s.auth_continuous_audience=='public-cn';assert s.auth_continuous_daily_budget=='unlimited';"
        "assert s.auth_continuous_admin_user_ids=='5';print('CONTINUOUS_RUNTIME_ENVIRONMENT_VERIFIED')")
    require(guard.run(guard.DOCKER + ["exec", cid, "python", "-c", code], timeout=20).splitlines()[-1:]
            == ["CONTINUOUS_RUNTIME_ENVIRONMENT_VERIFIED"], "CONTINUOUS_RUNTIME_ENVIRONMENT_NOT_VERIFIED")


def stop_owned_new(plan, guard, projection, image, delta):
    candidates = guard.run(guard.DOCKER + ["ps", "-aq", "--no-trunc", "--filter",
        "label=com.docker.compose.project=" + PROJECT, "--filter", "label=com.docker.compose.service=api"], timeout=15).splitlines()
    candidates = [cid for cid in candidates if cid != CURRENT_API]
    require(len(candidates) == 1 and re.fullmatch(r"[a-f0-9]{64}", candidates[0]),
            "CONTINUOUS_STOPLOSS_ID_AMBIGUOUS")
    cid = candidates[0]
    row = projection._selected(guard, cid)  # Mature projection has one bounded 15s inspect.
    require(row["imageID"] == image and row["project"] == PROJECT and row["service"] == "api"
            and row["owner"] == OWNER and row["composeFiles"].split(",")
            == [r["path"] for r in plan["composeLayers"]] + [str(delta)],
            "CONTINUOUS_STOPLOSS_OWNERSHIP_UNKNOWN")
    guard.run(guard.DOCKER + ["stop", "--time", "20", cid], timeout=30)
    return [cid]


def initialize(plan, guard, projection):
    validate_plan(plan, projection)
    guard.host_guard(plan["hostGuard"])
    before = containers(plan, guard, projection)
    require(before["api"]["composeFiles"].split(",") == [r["path"] for r in plan["composeLayers"]],
            "CONTINUOUS_EXISTING_COMPOSE_LINEAGE_CHANGED")
    layers(plan, guard, projection)
    target = release_path(plan)
    require(not target.exists() and not target.is_symlink(), "CONTINUOUS_NEW_RELEASE_DIRECTORY_REQUIRED")
    target.mkdir(mode=0o700)
    private_directory(target)
    return {"status": "CONTINUOUS_PRIVATE_DIRECTORY_CREATED", "releaseDirectory": str(target),
            "apiRecreated": False, "imageBuilt": False}


def apply(plan, guard, projection):
    validate_plan(plan, projection)
    attempted = False
    image = None
    target = release_path(plan)
    delta = target / "compose.continuous-auth.json"
    report = {"status": "NOT_VERIFIED", "providerCallsByOperator": 0, "migrationExecuted": False,
        "databaseWritesByOperator": 0, "accountWritesByOperator": 0, "automaticRollback": False,
        "automaticRetry": False, "apiRecreated": False}
    try:
        guard.host_guard(plan["hostGuard"])
        before = containers(plan, guard, projection)
        require(before["api"]["composeFiles"].split(",") == [row["path"] for row in plan["composeLayers"]],
                "CONTINUOUS_EXISTING_COMPOSE_LINEAGE_CHANGED")
        hashes = layers(plan, guard, projection)
        revision(plan, guard)
        projection._health()
        old = json.loads(compose(guard, plan, ["config", "--format", "json"]))
        require(old["services"]["api"]["image"] == BASE_IMAGE, "CONTINUOUS_OLD_COMPOSE_IMAGE_CHANGED")
        old_environment(old["services"]["api"]["environment"])
        runtime_matches(guard, CURRENT_API, old["services"]["api"]["environment"])
        image, tag, dependencies = build(plan, guard, projection, target)
        report.update(imageBuilt=True, imageID=image, imageTag=tag, dependencySHA256=dependencies)
        validate_plan(plan, projection)
        guard.host_guard(plan["hostGuard"])
        require(containers(plan, guard, projection) == before, "CONTINUOUS_BASELINE_CHANGED_DURING_BUILD")
        changes = environment_delta(plan["sourceSHA256"])
        # Full original config and all secret-bearing values stay in this new
        # 0700 directory. Original files are never rewritten or unlinked.
        write_new(target / "original-compose.private.json", old)
        write_new(target / "original-metadata.private.json", {"hashes": hashes, "containers": before})
        write_new(delta, {"services": {"api": {"image": image, "environment": changes}}})
        new = json.loads(compose(guard, plan, ["config", "--format", "json"], delta))
        compare_config(old, new, image, changes)
        static_validation(plan, guard, projection, image, new["services"]["api"]["environment"], delta)
        validate_plan(plan, projection)
        guard.host_guard(plan["hostGuard"])
        require(containers(plan, guard, projection) == before, "CONTINUOUS_BASELINE_CHANGED_BEFORE_SWITCH")
        require(all(guard.digest(Path(path)) == digest for path, digest in hashes.items()), "CONTINUOUS_OLD_CONFIG_CHANGED_BEFORE_SWITCH")
        revision(plan, guard)
        runtime_matches(guard, CURRENT_API, old["services"]["api"]["environment"])
        attempted = True
        compose(guard, plan, ["up", "-d", "--no-deps", "--pull", "never", "api"], delta)
        deadline = time.monotonic() + 90
        cid = None
        while time.monotonic() < deadline:
            cid = compose(guard, plan, ["ps", "-q", "api"], delta)
            if re.fullmatch(r"[a-f0-9]{64}", cid):
                row = projection._selected(guard, cid)
                if row["imageID"] == image and row["running"] is True and row["state"] == "running" and row["health"] == "healthy" and row["oom"] is False:
                    break
            time.sleep(2)
        else:
            raise RuntimeError("CONTINUOUS_NEW_API_HEALTH_TIMEOUT")
        guard.run(guard.DOCKER + ["exec", before["proxy"]["id"], "nginx", "-t"])
        guard.run(guard.DOCKER + ["exec", before["proxy"]["id"], "nginx", "-s", "reload"])
        projection._wait_proxy_healthy(guard, before["proxy"]["id"], before["proxy"])
        after = containers(plan, guard, projection, cid)
        compare_containers(before, after, plan, image, delta)
        runtime_environment(plan, guard, cid, new["services"]["api"]["environment"])
        revision(plan, guard)
        require(all(guard.digest(Path(path)) == digest for path, digest in hashes.items()), "CONTINUOUS_ORIGINAL_CONFIG_CHANGED")
        projection._host_services(plan, guard)
        projection._health()
        report.update(status="CONTINUOUS_AUTH_API_DEPLOYED", apiRecreated=True, apiContainerID=cid,
            sourceSHA256=plan["sourceSHA256"], baseImageID=BASE_IMAGE, databaseRevision=REVISION,
            sourceRuntimeVerified=True, dependencySetUnchanged=True, originalServicesVerified=True,
            originalConfigVerified=True, continuousRuntimeExpiresAt=None,
            audience="public-cn", dailyBudget="unlimited", administratorID=5,
            containers={name: {key: row[key] for key in ("id", "imageID", "state", "health", "oom", "restarts", "memory", "cpu", "pids")}
                        for name, row in after.items()})
        write_new(target / "result.json", report)
    except Exception as error:  # noqa: BLE001 - never export secret-bearing subprocess diagnostics.
        report.update(status="NOT_VERIFIED", apiRecreateAttempted=attempted,
            reason=str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__)
        if attempted and image:
            try:
                signal.alarm(STOPLOSS_SECONDS)
                report["ownedNewApiStopped"] = stop_owned_new(plan, guard, projection, image, delta)
            except Exception:  # noqa: BLE001 - unknown ownership is a hard stop.
                report["ownedNewApiStopped"] = []
                report["stoplossOwnershipNotConfirmed"] = True
        return report
    return report


def main(plan, action, guard, projection):
    started = time.monotonic()
    report = {"status": "NOT_VERIFIED", "nonce": plan.get("nonce"), "automaticRetry": False,
              "providerCallsByOperator": 0, "migrationExecuted": False, "databaseWritesByOperator": 0}
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(RuntimeError("CONTINUOUS_REMOTE_TOTAL_TIMEOUT")))
    try:
        end = validate_plan(plan, projection)
        remaining = int((end - datetime.now(UTC)).total_seconds())
        require(remaining > 0, "CONTINUOUS_REMOTE_TOTAL_TIMEOUT")
        signal.alarm(remaining)
        if action == "initialize":
            report.update(initialize(plan, guard, projection))
        elif action == "apply":
            report.update(apply(plan, guard, projection))
        else:
            raise RuntimeError("CONTINUOUS_ACTION_INVALID")
    except Exception as error:  # noqa: BLE001 - controlled public errors only.
        report.update(status="NOT_VERIFIED", reason=str(error) if type(error) is RuntimeError
            and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__)
    finally:
        signal.alarm(0)
    report["seconds"] = round(time.monotonic() - started, 3)
    print(PREFIX + json.dumps(report), flush=True)
