"""Two bounded stages under ROADSHOW-L3-01, concatenated with frozen R1 guards.

No daemon/global cleanup, unrelated files, public Web publication or paid calls.
Only structured redacted events leave the remote process.
"""
# ruff: noqa: F821

import signal
import stat
import sys
import time
from datetime import UTC, datetime

TARGET_SOURCE = "589647a432244b48bb89761b57e09271dd2756ad44ef6b7d38b92f2566ea8420"
TARGET_TAG = "lensflow-roadshow:" + TARGET_SOURCE
TARGET_CONFIG = "sha256:8bf8182188ae89b314f957678610ae27a2a897c6625af82a98a032493d83882f"
TARGET_MANIFEST = "sha256:5a9a6e5ec9b002efd1507d6c2e9927f4f0f91dc93e405cab140b59cbc618a1bd"
ARCHIVE_SHA = "520d950fef89884ee00fdf911722980c3a7f64fd0352149f35b770197cdd0201"
ARCHIVE_SIZE = 165709824
SCOPE_SHA = "f87d3b9a98aae537333ec235adb68b6860dc473c2de2a4d39d8a3880600820cc"
TEMPLATE_SHA = "2170cf58a9cedebb1b52be9ef3ce8c53f928cf3f8874ecdb5e0882ecfcb11f4d"
CURRENT_SOURCE = "933d83ab28e1122e7b283b0dc584a5a18f621355a2faffffcc94cdbe19024f1f"
CURRENT_API = "sha256:7fa1c4e3e2e06b7b2cd48462c6ed951f52b278d2ff2b002a4d8190e603882069"
EXPECTED_IDS = {
    "api": "85ccdf46a05bc280c1efbae450e6261206a7737e2f948db8096019e0ba9813e8",
    "db": "ee9a29a39194bab79e239cf5f38a7d678c18ac15e69e3f57dceec7d958ad9507",
    "proxy": "8ea3ebdae1647d5cd083fb7e3429be867536bdb6dca3d2a985de0b111ab366dd",
}
R1_OVERRIDE = ROOT / "releases/m2-r1-454afae5932b-02/compose.m2-r1.override.json"
R2_OVERRIDE = ROOT / "releases/m2-r2-933d83ab28e1-01/compose.private-pilot.json"
R1_SHA = "e97d32c4add43efa2b0e551238c2c5a76a6a5d4cd5587b78742183701af27197"
NEW_RELEASE = ROOT / "releases/roadshow-589647a43224-01"
NEW_OVERRIDE = NEW_RELEASE / "compose.roadshow.private.json"
RECOVERY = "lf_roadshow_restore_589647a43224_01"
APP_DATABASE = NS + "_app"
ADMIN_EMAIL = "staging-admin@lensflow.icu"


def event(name, **values):
    print("ROADSHOW_EVENT " + json.dumps({"event": name, **values}, separators=(",", ":")), flush=True)


def receive_packet(limit=8192):
    header = sys.stdin.buffer.readline(32)
    require(re.fullmatch(rb"[0-9]{1,6}\n", header), "PACKET_LENGTH_INVALID")
    length = int(header)
    require(0 < length <= limit, "PACKET_BUDGET")
    raw = sys.stdin.buffer.read(length)
    require(len(raw) == length, "PACKET_TRUNCATED")
    return json.loads(raw)


def grant_window(packet, remaining=0):
    start, end = [datetime.fromisoformat(packet[key]) for key in ("issuedAt", "expiresAt")]
    require(start.utcoffset() == end.utcoffset() == __import__("datetime").timedelta(0), "UTC_GRANT_REQUIRED")
    now = datetime.now(UTC)
    require(start <= now < end and 0 < (end - start).total_seconds() <= 14400
            and (end - now).total_seconds() >= remaining, "NEW_APPROVAL_WINDOW_CLOSED")
    require(packet["scopeSHA256"] == SCOPE_SHA
            and re.fullmatch(r"roadshow-[a-f0-9]{16}", packet["pilotId"]), "EXACT_APPROVAL_REQUIRED")
    return end


def regular_private(path, *, private=False):
    meta = Path(path).lstat()
    require(stat.S_ISREG(meta.st_mode) and meta.st_uid == 0
            and not meta.st_mode & (0o077 if private else 0o022), "UNSAFE_PROJECT_FILE")


def config_hashes():
    values = {}
    for path in (ROOT / "docker-compose.yml", ROOT / ".env", R1_OVERRIDE, R2_OVERRIDE):
        regular_private(path)
        values[str(path)] = sha(path)
    require(values[str(ROOT / "docker-compose.yml")] == COMPOSE_SHA, "ORIGINAL_COMPOSE_CHANGED")
    require(values[str(R1_OVERRIDE)] == R1_SHA, "R1_OVERRIDE_CHANGED")
    return values


def checked_http():
    for base in ("http://127.0.0.1:47115", "https://lensflow.icu"):
        for path, code in (("/health", 200), ("/ready", 200), ("/api/v1/auth/me", 401)):
            http_status(base, path, code)


def controlled_fingerprints(dbid):
    return query_json(dbid, APP_DATABASE,
        "SELECT json_build_object('database',current_database(),"
        "'version',current_setting('server_version_num')::int,"
        "'revision',(SELECT version_num FROM alembic_version),'databaseBytes',pg_database_size(current_database()),"
        "'adminAvailable',EXISTS(SELECT 1 FROM users WHERE id=4 AND email='staging-admin@lensflow.icu' AND role='admin' AND is_active),"
        "'customer5',EXISTS(SELECT 1 FROM users WHERE id=5 AND role='client' AND is_active),"
        "'booking2Owned',EXISTS(SELECT 1 FROM bookings WHERE id=2 AND client_id=5),"
        "'user5Digest',(SELECT md5(to_jsonb(t)::text) FROM users t WHERE id=5),"
        "'booking2Digest',(SELECT md5((to_jsonb(t)-'company_id')::text) FROM bookings t WHERE id=2),"
        "'phoneDigest',(SELECT md5(coalesce(string_agg(h,'' ORDER BY h),'')) FROM (SELECT md5(to_jsonb(t)::text) h FROM phone_identities t) s),"
        "'wechatDigest',(SELECT md5(coalesce(string_agg(h,'' ORDER BY h),'')) FROM (SELECT md5(to_jsonb(t)::text) h FROM wechat_identities t) s),"
        "'revocationDigest',(SELECT md5(coalesce(string_agg(h,'' ORDER BY h),'')) FROM (SELECT md5(to_jsonb(t)::text) h FROM revoked_access_tokens t) s))")


def admission():
    host = host_snapshot()
    require(docker(["info", "--format", "{{.ID}}"]).decode().strip() == ENGINE, "ENGINE_CHANGED")
    hashes = config_hashes()
    rows = canonical_containers(containers())
    require(all(rows[key]["id"] == value for key, value in EXPECTED_IDS.items()), "CURRENT_CONTAINER_CHANGED")
    require(rows["api"]["imageID"] == CURRENT_API, "CURRENT_API_IMAGE_CHANGED")
    source = selected(CURRENT_API, ['(index .Config.Labels "org.lensflow.source.sha256")'], image=True)[0]
    require(source == CURRENT_SOURCE, "CURRENT_API_SOURCE_CHANGED")
    require(set(rows["api"]["networks"]) == {NS + "_isolated", NS + "_edge"}, "CURRENT_API_NETWORK_CHANGED")
    configured = selected(rows["api"]["id"], ['(index .Config.Labels "com.docker.compose.project.config_files")'])[0]
    require([part.strip() for part in configured.split(",")] == [str(ROOT / "docker-compose.yml"), str(R1_OVERRIDE), str(R2_OVERRIDE)], "THREE_LAYER_COMPOSE_REQUIRED")
    db = controlled_fingerprints(rows["db"]["id"])
    require(db["database"] == APP_DATABASE and 160000 <= db["version"] < 170000
            and db["revision"] == "e1a3b5c7d989" and db["adminAvailable"]
            and db["customer5"] and db["booking2Owned"], "DATABASE_OR_CONTROLLED_IDENTITY_CHANGED")
    require(host["availableMemoryBytes"] >= 2 * 1024**3, "RAM_ADMISSION_FAILED")
    require(host["availableDiskBytes"] >= max(3 * 1024**3, 2 * ARCHIVE_SIZE + 3 * db["databaseBytes"] + 2 * 1024**3), "DISK_ADMISSION_FAILED")
    require(psql(rows["db"]["id"], "postgres", "SELECT count(*) FROM pg_database WHERE datname='" + RECOVERY + "'") == "0", "RECOVERY_DATABASE_CONFLICT")
    checked_http()
    return {"host": host, "containers": rows, "database": db, "configHashes": hashes}


def compose(args, *, updated=False, **kwargs):
    files = ["compose", "--project-name", NS, "--env-file", str(ROOT / ".env"),
             "-f", str(ROOT / "docker-compose.yml"), "-f", str(R1_OVERRIDE), "-f", str(R2_OVERRIDE)]
    if updated:
        files += ["-f", str(NEW_OVERRIDE)]
    return docker(files + args, **kwargs)


def receive_file(name, expected_size, digest):
    header = receive_packet(1024)
    require(header == {"name": name, "size": expected_size, "sha256": digest}, "UPLOAD_FILE_HEADER_CHANGED")
    remaining = expected_size
    with (NEW_RELEASE / name).open("xb") as stream:
        while remaining:
            block = sys.stdin.buffer.read(min(1048576, remaining))
            require(block, "UPLOAD_TRUNCATED")
            stream.write(block)
            remaining -= len(block)
    require(sha(NEW_RELEASE / name) == digest, "UPLOADED_SHA_MISMATCH")


def upload_stage(packet):
    grant_window(packet, remaining=900)
    before = admission()
    for parent in (ROOT, ROOT / "releases"):
        meta = parent.lstat()
        require(stat.S_ISDIR(meta.st_mode) and meta.st_uid == 0 and not meta.st_mode & 0o022, "RELEASE_PARENT_UNSAFE")
    require(not NEW_RELEASE.exists() and not NEW_RELEASE.is_symlink(), "NEW_RELEASE_CONFLICT")
    NEW_RELEASE.mkdir(mode=0o700)
    private_json(NEW_RELEASE / "prewrite-baseline.json", before)
    private_json(NEW_RELEASE / "approval-receipt.json", {key: packet[key] for key in (
        "issuedAt", "expiresAt", "scopeSHA256", "pilotId")})
    event("READY_FOR_UPLOAD", availableMemoryBytes=before["host"]["availableMemoryBytes"],
          availableDiskBytes=before["host"]["availableDiskBytes"])
    for name, size, digest in UPLOAD_FILES:
        receive_file(name, size, digest)
    receipt = {"status": "UPLOAD_VERIFIED", "sourceSHA256": TARGET_SOURCE,
               "files": [{"name": n, "bytes": s, "sha256": h} for n, s, h in UPLOAD_FILES]}
    private_json(NEW_RELEASE / "upload-receipt.json", receipt)
    require(config_hashes() == before["configHashes"], "ORIGINAL_CONFIG_CHANGED_DURING_UPLOAD")
    event("UPLOAD_VERIFIED", sourceSHA256=TARGET_SOURCE, releaseDirectory=str(NEW_RELEASE),
          imageImported=False, apiStopped=False, migrationExecuted=False)


def database_snapshot(dbid, database):
    catalog = query_json(dbid, database,
        "SELECT json_build_object('tables',(SELECT json_agg(tablename ORDER BY tablename) FROM pg_tables WHERE schemaname='public'),"
        "'columns',(SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json) FROM (SELECT c.relname table_name,a.attnum,a.attname,"
        "format_type(a.atttypid,a.atttypmod) type,a.attnotnull,pg_get_expr(d.adbin,d.adrelid) default_expr FROM pg_attribute a "
        "JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum "
        "WHERE n.nspname='public' AND c.relkind IN ('r','p') AND a.attnum>0 AND NOT a.attisdropped) x),"
        "'indexes',(SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json) FROM (SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public') x),"
        "'constraints',(SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json) FROM (SELECT c.conrelid::regclass::text AS table_name,c.conname,pg_get_constraintdef(c.oid) AS def "
        "FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace WHERE n.nspname='public') x))")
    require(0 < len(catalog["tables"]) <= 100, "SCHEMA_TABLE_BUDGET")
    result = {key: value for key, value in catalog.items() if key != "tables"}
    result["tables"] = {}
    for table in catalog["tables"]:
        require(re.fullmatch(r"[a-z_][a-z0-9_]*", table), "SCHEMA_IDENTIFIER_INVALID")
        if table == "alembic_version":
            continue
        expression = "to_jsonb(t)-'company_id'" if table in ("bookings", "orders") else "to_jsonb(t)"
        result["tables"][table] = query_json(dbid, database,
            "SELECT json_build_object('count',count(*),'digest',md5(coalesce(string_agg(h,'' ORDER BY h),''))) "
            'FROM (SELECT md5((' + expression + ')::text) h FROM public."' + table + '" t) s')
    return result


def schema_signature(rows, constraints=False):
    return {json.dumps({**row, "def": canonical_constraint(row["def"])} if constraints else row,
                       sort_keys=True) for row in rows}


def render_overlay(packet):
    require(re.fullmatch(r"\+861[3-9]\d{9}", packet["businessPhone"])
            and re.fullmatch(r"\+861[3-9]\d{9}", packet["clientPhone"])
            and packet["businessPhone"] != packet["clientPhone"], "DISTINCT_PRIVATE_PARTICIPANTS_REQUIRED")
    require(re.fullmatch(r"[a-f0-9]{64}", packet["subjectDigest"]), "EXISTING_C_SUBJECT_REQUIRED")
    values = {
        "ROADSHOW_AUTH_APPROVED": "true", "ROADSHOW_GRANT_ID": packet["pilotId"],
        "ROADSHOW_STARTED_AT": packet["issuedAt"], "ROADSHOW_EXPIRES_AT": packet["expiresAt"],
        "ROADSHOW_PRIVATE_PHONES": packet["clientPhone"] + "," + packet["businessPhone"],
        "ROADSHOW_PRIVATE_B_PHONE": packet["businessPhone"],
        "ROADSHOW_PRIVATE_OPENID_DIGEST": packet["subjectDigest"],
    }
    delta = json.loads((NEW_RELEASE / "compose.template.json").read_text())
    require(sha(NEW_RELEASE / "compose.template.json") == TEMPLATE_SHA, "TEMPLATE_SHA_CHANGED")
    for key, value in delta["services"]["api"]["environment"].items():
        match = re.fullmatch(r"\$\{([A-Z_]+):\?[^}]+\}", value)
        if match:
            delta["services"]["api"]["environment"][key] = values[match[1]]
    return delta


def compare_overlay(old, new, delta):
    for key in ("db", "proxy"):
        require(old["services"][key] == new["services"][key], "NON_API_COMPOSE_CHANGED")
    for key in ("networks", "volumes"):
        require(old[key] == new[key], "NETWORK_OR_VOLUME_DEFINITION_CHANGED")
    left, right = old["services"]["api"], new["services"]["api"]
    require(set(left) == set(right), "API_COMPOSE_FIELDS_CHANGED")
    for key in left:
        if key not in ("image", "environment"):
            require(left[key] == right[key], "API_RUNTIME_BOUNDARY_CHANGED")
    allowed = set(delta["services"]["api"]["environment"])
    require(set(right["environment"]) - set(left["environment"]) <= allowed, "UNAPPROVED_ENV_ADDITION")
    for key, value in left["environment"].items():
        if key not in allowed:
            require(right["environment"].get(key) == value, "PRESERVED_ENV_CHANGED")
    require(left["environment"]["JWT_SECRET_KEY"] == right["environment"]["JWT_SECRET_KEY"]
            and left["environment"]["SMS_CODE_PEPPER"] == right["environment"]["SMS_CODE_PEPPER"]
            and left["environment"]["WECHAT_AUTH_PEPPER"] == right["environment"]["WECHAT_AUTH_PEPPER"], "JWT_OR_IDENTITY_PEPPER_CHANGED")


def verify_actual_preserved_environment(config):
    # Only in the approved execution stage: compare selected hashes in memory,
    # never export raw container Env, identity peppers or provider credentials.
    keys = {"JWT_SECRET_KEY": "jwt_secret_key", "SMS_CODE_PEPPER": "sms_code_pepper",
            "WECHAT_AUTH_PEPPER": "wechat_auth_pepper", "DB_PG_PASSWORD": "db_pg_password",
            "SMS_ACCESS_KEY_ID": "sms_access_key_id", "SMS_ACCESS_KEY_SECRET": "sms_access_key_secret",
            "WECHAT_APP_SECRET": "wechat_app_secret"}
    code = ("import hashlib,json;from app.core.config import settings;"
            "keys=" + repr(keys) + ";print(json.dumps({k:hashlib.sha256(str(getattr(settings,v)).encode()).hexdigest() for k,v in keys.items()}))")
    actual = json.loads(docker(["exec", EXPECTED_IDS["api"], "python", "-c", code]))
    expected = {key: hashlib.sha256(config["services"]["api"]["environment"][key].encode()).hexdigest() for key in keys}
    require(actual == expected, "ACTUAL_RUNTIME_SECRET_DIFFERS_FROM_PRESERVED_COMPOSE")


def auth_call(path, *, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request("http://127.0.0.1:47115" + path,
        data=json.dumps(body).encode() if body is not None else None, headers=headers,
        method="POST" if body is not None else "GET")
    try:
        with HTTP_OPENER.open(request, timeout=10) as response:
            raw = response.read(65537)
            require(len(raw) <= 65536, "AUTH_RESPONSE_BUDGET")
            return response.status, json.loads(raw)
    except urllib.error.HTTPError as error:
        return error.code, None


def execute_stage(packet, state):
    grant_window(packet, remaining=1800)
    regular_private(NEW_RELEASE / "upload-receipt.json", private=True)
    receipt = json.loads((NEW_RELEASE / "upload-receipt.json").read_text())
    require(receipt["status"] == "UPLOAD_VERIFIED" and receipt["sourceSHA256"] == TARGET_SOURCE, "UPLOAD_NOT_VERIFIED")
    require({path.name for path in NEW_RELEASE.iterdir()} == {name for name, _, _ in UPLOAD_FILES}
            | {"prewrite-baseline.json", "approval-receipt.json", "upload-receipt.json"}, "UNKNOWN_RELEASE_CONTENT")
    for name, size, digest in UPLOAD_FILES:
        path = NEW_RELEASE / name
        regular_private(path, private=True)
        require(path.stat().st_size == size and sha(path) == digest, "STAGED_CONTENT_CHANGED")
    before = admission()
    recorded = json.loads((NEW_RELEASE / "prewrite-baseline.json").read_text())
    require(not container_differences(recorded["containers"], before["containers"]), "PREWRITE_CONTAINER_DRIFT")
    require(recorded["configHashes"] == before["configHashes"], "PREWRITE_CONFIG_DRIFT")
    for key in ("units", "listeners"):
        require(recorded["host"][key] == before["host"][key], "PREWRITE_HOST_DRIFT")
    for key in ("user5Digest", "booking2Digest", "phoneDigest", "wechatDigest", "revocationDigest"):
        require(recorded["database"][key] == before["database"][key], "CONTROLLED_IDENTITY_OR_DATA_DRIFT")
    state["before"] = before
    image = json.loads((NEW_RELEASE / "image-release.json").read_text())
    docker(["load", "--input", str(NEW_RELEASE / "api.docker.tar")], timeout=180)
    imported = selected(TARGET_TAG, [".Id", '(index .Config.Labels "org.lensflow.source.sha256")', ".RootFS.Layers", ".Architecture", ".Os", ".Config.User"], image=True)
    require(imported[0] in (TARGET_CONFIG, TARGET_MANIFEST) and imported[1] == TARGET_SOURCE
            and imported[2] == image["rootfsDiffIds"] and imported[3:] == ["amd64", "linux", "10001:10001"], "IMPORTED_IMAGE_IDENTITY_CHANGED")
    event("REMOTE_IMAGE_IMPORTED", sourceSHA256=TARGET_SOURCE, imageID=imported[0])
    delta = render_overlay(packet)
    private_json(NEW_OVERRIDE, delta)
    old_config = json.loads(compose(["config", "--format", "json"]))
    new_config = json.loads(compose(["config", "--format", "json"], updated=True))
    compare_overlay(old_config, new_config, delta)
    verify_actual_preserved_environment(old_config)
    code = ("from scripts.staging_v2.runtime import verify_source;verify_source('" + TARGET_SOURCE + "');"
            "from app.core.config import settings;from app.core.staging import validate_staging;"
            "validate_staging(settings);print('ROADSHOW_PRIVATE_CONFIG_VERIFIED')")
    checked = compose(["run", "--rm", "--no-deps", "-T", "--name", NS + "_roadshow_validate01", "--entrypoint", "python", "api", "-c", code], updated=True)
    require(b"ROADSHOW_PRIVATE_CONFIG_VERIFIED" in checked, "NEW_CONFIG_NOT_VERIFIED")
    require(not container_differences(before["containers"], canonical_containers(containers())), "CONTAINER_CHANGED_BEFORE_MAINTENANCE")
    private = NEW_RELEASE / "private-backup"
    private.mkdir(mode=0o700)
    state["apiStopped"] = True
    docker(["stop", "--time", "25", EXPECTED_IDS["api"]], timeout=40)
    dbid = EXPECTED_IDS["db"]
    original = database_snapshot(dbid, APP_DATABASE)
    private_json(private / "before.json", original)
    backup = private / "before-e1.dump"
    with backup.open("xb") as stream:
        docker(["exec", dbid, "pg_dump", "-U", NS + "_admin", "-d", APP_DATABASE,
                "--format=custom", "--no-owner", "--no-acl"], output=stream, timeout=120)
    require(0 < backup.stat().st_size <= 128 * 1024**2, "BACKUP_SIZE_BUDGET")
    listing = docker(["exec", "-i", dbid, "pg_restore", "--list"], data=backup.read_bytes())
    require(all(table.encode() in listing for table in ("revoked_access_tokens", "wechat_identities", "phone_identities", "bookings")), "BACKUP_IDENTITY_TABLE_MISSING")
    require(psql(dbid, "postgres", "SELECT count(*) FROM pg_database WHERE datname='" + RECOVERY + "'") == "0", "RESTORE_DB_CONFLICT")
    docker(["exec", dbid, "createdb", "-U", NS + "_admin", "--owner=" + NS + "_admin", "--template=template0", RECOVERY])
    docker(["exec", "-i", dbid, "pg_restore", "-U", NS + "_admin", "-d", RECOVERY,
            "--no-owner", "--no-acl", "--single-transaction", "--exit-on-error"], data=backup.read_bytes(), timeout=120)
    restored = database_snapshot(dbid, RECOVERY)
    require(original["tables"] == restored["tables"], "BACKUP_DATA_MISMATCH")
    require(original["columns"] == restored["columns"] and original["indexes"] == restored["indexes"]
            and schema_signature(original["constraints"], True) == schema_signature(restored["constraints"], True), "BACKUP_SCHEMA_MISMATCH")
    require(psql(dbid, RECOVERY, "SELECT version_num FROM alembic_version") == "e1a3b5c7d989", "RESTORED_REVISION_CHANGED")
    psql(dbid, "postgres", 'ALTER DATABASE "' + RECOVERY + '" ALLOW_CONNECTIONS false')
    event("REMOTE_BACKUP_RESTORE_VERIFIED", backupBytes=backup.stat().st_size, backupSHA256=sha(backup), recoveryDatabase=RECOVERY)
    grant_window(packet, remaining=600)
    migration = ("from scripts.staging_v2.runtime import verify_source;verify_source('" + TARGET_SOURCE + "');"
        "from app.core.database import engine;from sqlalchemy import text;"
        "c=engine.connect();r=c.execute(text(\"SELECT current_database(),current_user,rolsuper,(SELECT version_num FROM alembic_version) FROM pg_roles WHERE rolname=current_user\")).one();"
        "assert tuple(r)==('" + APP_DATABASE + "','" + APP_DATABASE + "',False,'e1a3b5c7d989');c.close();"
        "from alembic import command;from alembic.config import Config;command.upgrade(Config('/app/backend/alembic.ini'),'f2b4c6d8e090');print('ROADSHOW_MIGRATION_VERIFIED')")
    state["migrationAttempted"] = True
    output = compose(["run", "--rm", "--no-deps", "-T", "--name", NS + "_roadshow_migrate01",
                      "-e", "PGOPTIONS=-c lock_timeout=5000 -c statement_timeout=30000",
                      "--entrypoint", "python", "api", "-c", migration], updated=True)
    require(b"ROADSHOW_MIGRATION_VERIFIED" in output, "MIGRATION_RESULT_FRAME_MISSING")
    after_db = database_snapshot(dbid, APP_DATABASE)
    for table, digest in original["tables"].items():
        require(after_db["tables"].get(table) == digest, "HISTORICAL_ROWS_CHANGED")
    require(set(after_db["tables"]) - set(original["tables"]) == {"companies", "company_memberships", "company_reviews"}, "UNEXPECTED_TABLE_DELTA")
    require(all(after_db["tables"][key]["count"] == 0 for key in ("companies", "company_memberships", "company_reviews")), "UNAPPROVED_SEED_OR_BACKFILL")
    for kind in ("columns", "indexes", "constraints"):
        require(schema_signature(original[kind], kind == "constraints") <= schema_signature(after_db[kind], kind == "constraints"), "HISTORICAL_SCHEMA_CHANGED")
    require(psql(dbid, APP_DATABASE, "SELECT version_num FROM alembic_version") == "f2b4c6d8e090", "REVISION_NOT_F2")
    require(psql(dbid, APP_DATABASE, "SELECT (SELECT count(*) FROM bookings WHERE company_id IS NOT NULL)+(SELECT count(*) FROM orders WHERE company_id IS NOT NULL)") == "0", "LEGACY_TENANT_BACKFILL_DETECTED")
    event("REMOTE_POSTGRES_VERIFIED", revision="f2b4c6d8e090", historicalRowsUnchanged=True, existingIdentitiesUnchanged=True, historicalCompanyIdsNull=True)
    state["apiSwitchAttempted"] = True
    compose(["up", "-d", "--no-deps", "--pull", "never", "api"], updated=True, timeout=120)
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        current = compose(["ps", "-q", "api"], updated=True).decode().strip()
        if current and selected(current, [".State.Status", ".State.Health.Status", ".State.OOMKilled"]) == ["running", "healthy", False]:
            break
        time.sleep(2)
    else:
        raise RuntimeError("NEW_API_NOT_HEALTHY")
    docker(["exec", EXPECTED_IDS["proxy"], "nginx", "-t"])
    docker(["exec", EXPECTED_IDS["proxy"], "nginx", "-s", "reload"])
    state["proxyReloaded"] = True
    checked_http()
    after = canonical_containers(containers())
    require(after["api"]["imageID"] == TARGET_CONFIG, "RUNNING_PLATFORM_IMAGE_MISMATCH")
    require(all(after[key] == before["containers"][key] for key in ("db", "proxy")), "DB_OR_PROXY_RUNTIME_CHANGED")
    require(set(after["api"]["networks"]) == set(before["containers"]["api"]["networks"]), "API_NETWORK_CHANGED")
    status, directory = auth_call("/api/v1/companies")
    require(status == 200 and directory == [], "NEW_PUBLIC_DIRECTORY_NOT_EMPTY")
    status, login = auth_call("/api/v1/auth/login", body={"email": ADMIN_EMAIL, "password": packet["adminPassword"]})
    require(status == 200 and login["user"]["id"] == 4 and login["user"]["role"] == "admin", "EXISTING_ADMIN_LOGIN_FAILED")
    token = login["access_token"]
    try:
        status, me = auth_call("/api/v1/auth/me", token=token)
        require(status == 200 and me["id"] == 4, "ADMIN_SESSION_FAILED")
        status, business = auth_call("/api/v1/business/session", token=token)
        require(status == 200 and business["company"] is None and business["membership"] is None, "PLATFORM_COMPANY_ROLE_BOUNDARY_FAILED")
    finally:
        logout_status, _ = auth_call("/api/v1/auth/logout", body={}, token=token)
    require(logout_status == 200 and auth_call("/api/v1/auth/me", token=token)[0] == 401, "DURABLE_LOGOUT_FAILED")
    event("REMOTE_API_PROXY_AUTH_VERIFIED", companyDirectoryEmpty=True, existingAdminVerified=True, oldTokenRejected=True, realProviderCalls=0)
    samples = []
    for _ in range(4):
        sample = docker(["stats", "--no-stream", "--format", "{{json .}}", after["api"]["id"]]).decode().strip()
        samples.append(json.loads(sample))
        time.sleep(5)
    last = host_snapshot()
    require(last["units"] == before["host"]["units"] and last["listeners"] == before["host"]["listeners"], "PROTECTED_HOST_STATE_CHANGED")
    require(config_hashes() == before["configHashes"], "PRESERVED_CONFIG_CHANGED")
    final = canonical_containers(containers())
    require(not container_differences(after, final), "OBSERVATION_CONTAINER_CHANGED")
    result = {"status": "ROADSHOW_API_DEPLOYED", "sourceSHA256": TARGET_SOURCE, "revision": "f2b4c6d8e090",
              "apiContainerID": final["api"]["id"], "imageID": final["api"]["imageID"],
              "expiresAt": packet["expiresAt"], "samples": samples,
              "remainingMemoryBytes": last["availableMemoryBytes"], "remainingDiskBytes": last["availableDiskBytes"],
              "smsLimit": 2, "wechatRequestLimit": 20, "wechatPhoneLimit": 0,
              "realBIdentityVerified": False, "realCompanyBookingVerified": False,
              "webPublished": False, "originalServicesUnchanged": True}
    private_json(NEW_RELEASE / "deployment-result.json", result)
    event("ROADSHOW_API_DEPLOYED", **result)


def remote_main():
    os.umask(0o077)
    state = {"apiStopped": False, "migrationAttempted": False, "apiSwitchAttempted": False, "proxyReloaded": False}
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(RuntimeError("REMOTE_STAGE_DEADLINE")))
    signal.alarm(880 if STAGE == "upload" else 1760)
    try:
        event("READY_FOR_APPROVED_PACKET", stage=STAGE)
        packet = receive_packet()
        if STAGE == "upload":
            upload_stage(packet)
        else:
            execute_stage(packet, state)
    except Exception as error:
        recovered, stopped = False, False
        if state["apiStopped"] and not state["migrationAttempted"]:
            try:
                identity = selected(EXPECTED_IDS["api"], [".Image", '(index .Config.Labels "lensflow.s1.owner")'])
                require(identity == [CURRENT_API, state["before"]["containers"]["api"]["owner"]], "OLD_API_RECOVERY_IDENTITY_CHANGED")
                require(psql(EXPECTED_IDS["db"], APP_DATABASE, "SELECT version_num FROM alembic_version") == "e1a3b5c7d989", "OLD_API_RECOVERY_REVISION_CHANGED")
                docker(["start", EXPECTED_IDS["api"]])
                recovered = True
            except Exception:
                event("PREMIGRATION_RECOVERY_NOT_CONFIRMED", unknownResourcesUntouched=True)
        elif state["migrationAttempted"]:
            try:
                ids = docker(["ps", "-aq", "--filter", "label=com.docker.compose.project=" + NS,
                              "--filter", "label=com.docker.compose.service=api"]).decode().splitlines()
                for cid in ids:
                    row = selected(cid, [".Image", '(index .Config.Labels "lensflow.s1.owner")'])
                    if row == [TARGET_CONFIG, state["before"]["containers"]["api"]["owner"]]:
                        docker(["stop", "--time", "20", cid]); stopped = True
            except Exception:
                event("STOPLOSS_OWNERSHIP_NOT_CONFIRMED", unknownResourcesUntouched=True)
        event("ROADSHOW_STAGE_STOPPED", stage=STAGE,
              failure=str(error) if type(error) is RuntimeError else type(error).__name__,
              apiStopped=state["apiStopped"], migrationAttempted=state["migrationAttempted"],
              apiSwitchAttempted=state["apiSwitchAttempted"], oldApiRestarted=recovered,
              ownedNewApiStopRequested=stopped, automaticRetry=False)
        raise SystemExit(2) from None


if __name__ == "__main__":
    remote_main()
