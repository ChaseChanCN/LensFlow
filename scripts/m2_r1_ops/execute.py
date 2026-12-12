"""Approved upgrade steps only. No automatic database downgrade or provider enablement."""
# ruff: noqa: F821

import signal
import stat
import sys
import tarfile
import time

RECOVERY = "lf_m2r1_restore_454afae5932b_02"
ADMIN_EMAIL = "staging-admin@lensflow.icu"
API_TAG = "lensflow-m2-auth:" + SOURCE


def extract_regular_files(path):
    with tarfile.open(path) as archive:
        names = set()
        for item in archive:
            require(
                item.isfile()
                and not item.name.startswith(("/", "\\"))
                and "\\" not in item.name
                and ":" not in item.name
                and ".." not in item.name.split("/")
                and item.name not in names,
                "UNSAFE_RELEASE_MEMBER",
            )
            names.add(item.name)
            target = RELEASE / item.name
            # Both packages have an ARTIFACTS.sha256; keep separate copies, no overwrite.
            if item.name == "ARTIFACTS.sha256":
                target = RELEASE / (path.stem + "-ARTIFACTS.sha256")
            if target.exists():
                require(
                    target.is_file()
                    and not target.is_symlink()
                    and target.stat().st_size == item.size,
                    "EXISTING_RELEASE_MEMBER_NOT_EXPECTED",
                )
                with archive.extractfile(item) as source:
                    digest = hashlib.file_digest(source, "sha256").hexdigest()
                require(sha(target) == digest, "EXISTING_RELEASE_MEMBER_SHA_MISMATCH")
                continue
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with archive.extractfile(item) as source, target.open("xb") as output:
                while block := source.read(1048576):
                    output.write(block)
            os.chmod(
                target, 0o644 if item.name == "provision_staging_admin.py" else 0o600
            )


def validate_staged_paths():
    expected = {
        "prewrite-baseline.json",
        "lensflow-m2-r1-release.tar",
        "m2-r1-L3-01-operations.tar",
        "m2-r1-L3-02-scope.tar",
        "private-backup",
    }
    for archive_name in ("lensflow-m2-r1-release.tar", "m2-r1-L3-01-operations.tar"):
        path = RELEASE / archive_name
        with tarfile.open(path) as archive:
            for item in archive:
                require(
                    item.isfile()
                    and not item.name.startswith(("/", "\\"))
                    and ".." not in item.name.split("/")
                    and "\\" not in item.name
                    and ":" not in item.name,
                    "UNSAFE_RELEASE_MEMBER",
                )
                target = (
                    path.stem + "-ARTIFACTS.sha256"
                    if item.name == "ARTIFACTS.sha256"
                    else item.name
                )
                expected.add(target)
                for parent in Path(target).parents:
                    if parent.as_posix() != ".":
                        expected.add(parent.as_posix())
    actual = {p.relative_to(RELEASE).as_posix() for p in RELEASE.rglob("*")}
    require(actual <= expected, "UNKNOWN_STAGED_CONTENT_PRESERVED")


def compose(args, data=None, timeout=120):
    return docker(
        [
            "compose",
            "--project-name",
            NS,
            "--env-file",
            str(ROOT / ".env"),
            "-f",
            str(ROOT / "docker-compose.yml"),
            "-f",
            str(RELEASE / "compose.m2-r1.override.json"),
        ]
        + args,
        data=data,
        timeout=timeout,
    )


def canonical_constraint(value):
    # PostgreSQL pg_dump/reparse distributes varchar[] -> text[] casts into elements.
    # Only this exact, literal-only equivalent form is normalized; values remain intact.
    pattern = r"\(ARRAY\[((?:'(?:''|[^'])*'::character varying(?:, )?)+)\]\)::text\[\]"

    def distribute(match):
        items = re.findall(r"'(?:''|[^'])*'::character varying", match.group(1))
        return "ARRAY[" + ", ".join("(" + item + ")::text" for item in items) + "]"

    return re.sub(pattern, distribute, value)


def constraint_signature(rows):
    return sorted(
        json.dumps({**row, "def": canonical_constraint(row["def"])}, sort_keys=True)
        for row in rows
    )


def snapshot_database(cid, database, original_users_only=False):
    rows = query_json(
        cid,
        database,
        "SELECT json_build_object('tables',(SELECT json_agg(tablename ORDER BY tablename) FROM pg_tables "
        "WHERE schemaname='public'),'constraints',(SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json) "
        "FROM (SELECT c.conrelid::regclass::text AS table_name,c.conname,pg_get_constraintdef(c.oid) AS def "
        "FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace WHERE n.nspname='public') x))",
    )
    result = {"constraints": rows["constraints"], "tables": {}}
    schema = query_json(
        cid,
        database,
        "SELECT json_build_object('columns',(SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json) FROM "
        "(SELECT c.relname table_name,a.attnum,a.attname,format_type(a.atttypid,a.atttypmod) type,"
        "a.attnotnull,pg_get_expr(d.adbin,d.adrelid) default_expr FROM pg_attribute a "
        "JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace "
        "LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum "
        "WHERE n.nspname='public' AND c.relkind IN ('r','p') AND a.attnum>0 AND NOT a.attisdropped) x),"
        "'indexes',(SELECT coalesce(json_agg(x ORDER BY x::text),'[]'::json) FROM "
        "(SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public') x))",
    )
    result.update(schema)
    for table in rows["tables"]:
        require(
            re.fullmatch(r"[a-z_][a-z0-9_]*", table), "UNEXPECTED_SCHEMA_IDENTIFIER"
        )
        if table in {"alembic_version", "revoked_access_tokens"}:
            continue
        where = (
            " WHERE email IS DISTINCT FROM 'staging-admin@lensflow.icu'"
            if table == "users" and original_users_only
            else ""
        )
        result["tables"][table] = query_json(
            cid,
            database,
            "SELECT json_build_object('count',count(*),'digest',md5(coalesce(string_agg(h,'' ORDER BY h),''))) "
            'FROM (SELECT md5(row_to_json(t)::text) h FROM public."'
            + table
            + '" t'
            + where
            + ") s",
        )
    return result


def same_business_rows(before, after):
    require(before["tables"] == after["tables"], "ORIGINAL_TABLE_ROWS_CHANGED")
    require(
        set(constraint_signature(before["constraints"]))
        <= set(constraint_signature(after["constraints"])),
        "ORIGINAL_CONSTRAINT_CHANGED",
    )
    for kind in ("columns", "indexes"):
        left = {json.dumps(row, sort_keys=True) for row in before[kind]}
        right = {json.dumps(row, sort_keys=True) for row in after[kind]}
        require(left <= right, "ORIGINAL_SCHEMA_CHANGED_" + kind)


def auth_request(
    path, password=None, token=None, method="GET", base="http://127.0.0.1:47115"
):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = (
        json.dumps({"email": ADMIN_EMAIL, "password": password}).encode()
        if password
        else None
    )
    req = urllib.request.Request(base + path, data=body, headers=headers, method=method)
    try:
        with HTTP_OPENER.open(req, timeout=10) as response:
            raw = response.read(32769)
            require(len(raw) <= 32768, "AUTH_RESPONSE_BUDGET")
            return response.status, json.loads(raw)
    except urllib.error.HTTPError as error:
        return error.code, None


def main_execute():
    os.umask(0o077)
    state = {
        "phase": "PREWRITE",
        "apiStopped": False,
        "migrationAttempted": False,
        "adminCreated": False,
        "revocationWritten": False,
        "apiReplaced": False,
    }
    private = RELEASE / "private-backup/l3-04"
    try:
        signal.signal(
            signal.SIGALRM,
            lambda *_: (_ for _ in ()).throw(RuntimeError("EXECUTION_REMOTE_DEADLINE")),
        )
        signal.alarm(1750)
        secret_raw = sys.stdin.buffer.read(2049)
        require(len(secret_raw) <= 2048, "PRIVATE_PAYLOAD_BUDGET")
        secret = json.loads(secret_raw)
        require(
            set(secret) == {"confirmEmail", "password"}
            and secret["confirmEmail"] == ADMIN_EMAIL
            and re.fullmatch(r"[A-Za-z0-9_-]{32,64}", secret["password"]),
            "PRIVATE_PAYLOAD_INVALID",
        )
        baseline = old_admission()
        meta = RELEASE.lstat()
        require(
            stat.S_ISDIR(meta.st_mode)
            and meta.st_uid == 0
            and not meta.st_mode & 0o077,
            "STAGED_DIRECTORY_NOT_PRIVATE_ROOT_OWNED",
        )
        for staged_file in RELEASE.rglob("*"):
            meta = staged_file.lstat()
            require(
                (stat.S_ISREG(meta.st_mode) or stat.S_ISDIR(meta.st_mode))
                and meta.st_uid == 0
                and not meta.st_mode & 0o022,
                "STAGED_FILE_NOT_SAFE_REGULAR_FILE",
            )
        original = json.loads((RELEASE / "prewrite-baseline.json").read_text())
        require(
            sha(RELEASE / "m2-r1-L3-02-scope.tar")
            == "6606d073dc97ff8360db1baa8c8f8723e288a0a8ecd05ed2a747c89d13176cb9",
            "SCOPE_ARCHIVE_SHA_CHANGED",
        )
        raw_changes = container_differences(
            original["containers"], baseline["containers"]
        )
        current_rows = canonical_containers(baseline["containers"])
        old_rows = canonical_containers(original["containers"])
        differences, restart_fields = compare_after_authorized_api_restart(
            old_rows, current_rows
        )
        emit(
            "PREWRITE_METADATA_COMPARISON",
            rawDifferenceFields=raw_changes,
            normalizedDifferenceFields=differences,
            allValuesPreserved=True,
        )
        emit(
            "AUTHORIZED_OLD_API_RESTART_METADATA",
            runtimeFieldsRebased=restart_fields,
            sameContainerImageOwnerNetworkRequired=True,
        )
        require(not differences, "MEANINGFUL_CONTAINER_METADATA_CHANGED")
        baseline["containers"] = current_rows
        require(
            sha(RELEASE / "lensflow-m2-r1-release.tar")
            == "9faa677bd14ee73dccfedf9a83945c5032a11027480c9f0e8145254d9d708523",
            "RELEASE_ARCHIVE_SHA_CHANGED",
        )
        require(
            sha(RELEASE / "m2-r1-L3-01-operations.tar")
            == "5067ae96b66ddcdf6edf13630226987c3dd3b97b964c17130c2edefc4dcbb1d8",
            "OPERATIONS_ARCHIVE_SHA_CHANGED",
        )
        validate_staged_paths()
        extract_regular_files(RELEASE / "lensflow-m2-r1-release.tar")
        extract_regular_files(RELEASE / "m2-r1-L3-01-operations.tar")
        release = json.loads((RELEASE / "release.json").read_text())
        require(
            release["sourceSHA256"] == SOURCE
            and sha(RELEASE / "lensflow-m2-api.docker.tar")
            == release["imageArchiveSHA256"],
            "API_ARCHIVE_IDENTITY_CHANGED",
        )
        require(
            sha(RELEASE / "compose.m2-r1.override.json") == release["overrideSHA256"],
            "OVERRIDE_CHANGED",
        )
        require(
            sha(RELEASE / "provision_staging_admin.py")
            == "587e4629f083e44c234961313e99804fdda3bba4e1efb2ab86e33e75cf38a6d8",
            "ACCOUNT_HELPER_CHANGED",
        )
        # The exact image was already imported in L3-03. Do not load or pull again.
        image = selected(
            API_TAG,
            [
                ".Id",
                '(index .Config.Labels "org.lensflow.source.sha256")',
                ".RootFS.Layers",
                ".Architecture",
                ".Os",
            ],
            image=True,
        )
        require(
            image[0] in {release["imageID"], release["configDigest"]}
            and image[1] == SOURCE
            and image[2] == release["rootfsDiffIds"]
            and image[3:] == ["amd64", "linux"],
            "IMPORTED_IMAGE_IDENTITY_MISMATCH",
        )
        emit(
            "REMOTE_IMAGE_REUSE_VERIFIED",
            imageID=image[0],
            sourceSHA256=SOURCE,
            reimported=False,
        )
        private.parent.mkdir(mode=0o700, exist_ok=True)
        require(
            not any(private.parent.iterdir()), "PREVIOUS_PRIVATE_BACKUP_CONTENT_UNKNOWN"
        )
        require(
            psql(
                OLD_IDS["db"],
                "postgres",
                "SELECT count(*) FROM pg_database WHERE datname='" + RECOVERY + "';",
            )
            == "0",
            "RECOVERY_DATABASE_ALREADY_EXISTS",
        )
        private.mkdir(mode=0o700)
        os.chmod(private, 0o700)
        state["phase"] = "API_MAINTENANCE"
        docker(["stop", "--time", "25", OLD_IDS["api"]], timeout=40)
        state["apiStopped"] = True
        stopped_at = time.monotonic()
        dbid = OLD_IDS["db"]
        before = snapshot_database(dbid, NS + "_app")
        private_json(private / "before.json", before)
        absent = psql(
            dbid,
            "postgres",
            "SELECT count(*) FROM pg_database WHERE datname='" + RECOVERY + "';",
        )
        require(absent == "0", "RECOVERY_DATABASE_ALREADY_EXISTS")
        backup = private / "before.dump"
        with backup.open("xb") as output:
            docker(
                [
                    "exec",
                    dbid,
                    "pg_dump",
                    "-U",
                    NS + "_admin",
                    "-d",
                    NS + "_app",
                    "--format=custom",
                    "--no-owner",
                    "--no-acl",
                ],
                output=output,
                timeout=120,
            )
        os.chmod(backup, 0o600)
        require(0 < backup.stat().st_size <= 128 * 1024**2, "BACKUP_SIZE_BUDGET")
        docker(
            [
                "exec",
                dbid,
                "createdb",
                "-U",
                NS + "_admin",
                "--owner=" + NS + "_admin",
                "--template=template0",
                RECOVERY,
            ]
        )
        docker(
            [
                "exec",
                "-i",
                dbid,
                "pg_restore",
                "-U",
                NS + "_admin",
                "-d",
                RECOVERY,
                "--no-owner",
                "--no-acl",
                "--single-transaction",
                "--exit-on-error",
            ],
            data=backup.read_bytes(),
            timeout=120,
        )
        restored = snapshot_database(dbid, RECOVERY)
        require(
            before["tables"] == restored["tables"]
            and before["columns"] == restored["columns"]
            and before["indexes"] == restored["indexes"]
            and constraint_signature(before["constraints"])
            == constraint_signature(restored["constraints"]),
            "BACKUP_RESTORE_CONTENT_OR_CONSTRAINT_MISMATCH",
        )
        recovery_revision = psql(
            dbid, RECOVERY, "SELECT version_num FROM alembic_version;"
        )
        require(recovery_revision == "d0f2a4b6c878", "BACKUP_RESTORE_REVISION_MISMATCH")
        psql(
            dbid,
            "postgres",
            'ALTER DATABASE "' + RECOVERY + '" ALLOW_CONNECTIONS false;',
        )
        emit(
            "REMOTE_BACKUP_RESTORE_VERIFIED",
            recoveryDatabase=RECOVERY,
            backupBytes=backup.stat().st_size,
            backupSHA256=sha(backup),
            originalDataCompared=True,
        )
        require(time.monotonic() - stopped_at < 600, "MAINTENANCE_WINDOW_INSUFFICIENT")
        state["phase"] = "MIGRATION"
        migration_code = (
            "from scripts.staging_v2.runtime import verify_source;verify_source('"
            + SOURCE
            + "');"
            "from app.core.config import settings;from app.core.staging import validate_staging;validate_staging(settings);"
            "from app.core.database import engine;from sqlalchemy import text;"
            'c=engine.connect();r=c.execute(text("SELECT current_database(),current_user,rolsuper,'
            '(SELECT version_num FROM alembic_version) FROM pg_roles WHERE rolname=current_user")).one();'
            "assert tuple(r)==('"
            + NS
            + "_app','"
            + NS
            + "_app',False,'d0f2a4b6c878');c.close();"
            "from alembic import command;from alembic.config import Config;command.upgrade(Config('/app/backend/alembic.ini'),'e1a3b5c7d989');"
            "print('M2_MIGRATION_VERIFIED')"
        )
        state["migrationAttempted"] = True
        out = compose(
            [
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "--name",
                NS + "_m2r1_migrate02",
                "-e",
                "PGOPTIONS=-c lock_timeout=5000 -c statement_timeout=30000",
                "--entrypoint",
                "python",
                "api",
                "-c",
                migration_code,
            ]
        )
        require(b"M2_MIGRATION_VERIFIED" in out, "MIGRATION_FRAME_MISSING")
        verify = query_json(
            dbid,
            NS + "_app",
            "SELECT json_build_object('revision',(SELECT version_num FROM alembic_version),"
            "'revocations',to_regclass('public.revoked_access_tokens') IS NOT NULL,"
            "'index',to_regclass('public.ix_revoked_access_tokens_expires_at') IS NOT NULL)",
        )
        require(
            verify == {"revision": "e1a3b5c7d989", "revocations": True, "index": True},
            "MIGRATED_SCHEMA_NOT_VERIFIED",
        )
        same_business_rows(before, snapshot_database(dbid, NS + "_app"))
        emit(
            "REMOTE_POSTGRES_VERIFIED",
            revision="e1a3b5c7d989",
            existingRowsUnchanged=True,
        )
        state["phase"] = "ACCOUNT_CREATION"
        out = compose(
            [
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "--name",
                NS + "_m2r1_admin02",
                "-e",
                "M2_R1_ACCOUNT_APPROVED=" + ADMIN_EMAIL,
                "--volume",
                str(RELEASE / "provision_staging_admin.py") + ":/opt/m2-admin.py:ro",
                "--entrypoint",
                "python",
                "api",
                "/opt/m2-admin.py",
            ],
            data=secret_raw,
        )
        admin = json.loads(out)
        require(
            admin.get("status") == "ONE_STAGING_ADMIN_CREATED",
            "ADMIN_CREATION_NOT_VERIFIED",
        )
        state["adminCreated"] = True
        same_business_rows(
            before, snapshot_database(dbid, NS + "_app", original_users_only=True)
        )
        count = query_json(
            dbid, NS + "_app", "SELECT json_build_object('count',count(*)) FROM users"
        )
        require(
            count["count"] == before["tables"]["users"]["count"] + 1,
            "USER_COUNT_NOT_EXACTLY_ONE_NEW",
        )
        emit(
            "REMOTE_STAGING_ADMIN_CREATED",
            userID=admin["userID"],
            existingAccountsUnchanged=True,
        )
        state["phase"] = "API_REPLACEMENT"
        compose(["up", "-d", "--no-deps", "--no-build", "--pull", "never", "api"])
        state["apiReplaced"] = True
        apiid = compose(["ps", "-aq", "api"]).decode().strip()
        require(re.fullmatch(r"[0-9a-f]{64}", apiid), "NEW_API_ID_MISSING")
        for _ in range(30):
            status = selected(
                apiid,
                [
                    ".State.Status",
                    ".State.Health.Status",
                    ".State.OOMKilled",
                    ".RestartCount",
                ],
            )
            require(
                status[0] == "running" and not status[2] and status[3] == 0,
                "NEW_API_NOT_RUNNING",
            )
            if status[1] == "healthy":
                break
            time.sleep(4)
        require(status[1] == "healthy", "NEW_API_HEALTH_TIMEOUT")
        docker(["exec", OLD_IDS["proxy"], "nginx", "-t"])
        docker(["exec", OLD_IDS["proxy"], "nginx", "-s", "reload"])
        time.sleep(12)
        rows = canonical_containers(containers())
        require(
            rows["api"]["imageID"] == image[0]
            and rows["db"]["id"] == OLD_IDS["db"]
            and rows["proxy"]["id"] == OLD_IDS["proxy"],
            "NEW_RUNTIME_IDENTITY_MISMATCH",
        )
        for svc in rows:
            old = baseline["containers"][svc]
            for field in (
                "owner",
                "user",
                "memory",
                "swap",
                "cpu",
                "pids",
                "ports",
                "mounts",
                "logging",
            ):
                require(
                    rows[svc][field] == old[field],
                    "PRESERVED_RUNTIME_FIELD_CHANGED_" + field,
                )
            require(
                set(rows[svc]["networks"]) == set(old["networks"]),
                "RUNTIME_NETWORKS_CHANGED",
            )
        require(
            sha(ROOT / "docker-compose.yml") == COMPOSE_SHA, "ORIGINAL_COMPOSE_MODIFIED"
        )
        emit(
            "REMOTE_FASTAPI_VERIFIED",
            imageID=image[0],
            user="10001:10001",
            sourceSHA256=SOURCE,
        )
        state["phase"] = "AUTH_ACCEPTANCE"
        code, login = auth_request(
            "/api/v1/auth/login", password=secret["password"], method="POST"
        )
        require(
            code == 200
            and login["user"]["role"] == "admin"
            and login["user"]["email"] == ADMIN_EMAIL,
            "ADMIN_LOGIN_FAILED",
        )
        token = login["access_token"]
        public_me = []
        for base in ("http://127.0.0.1:47115", "https://lensflow.icu"):
            code, me = auth_request("/api/v1/auth/me", token=token, base=base)
            require(
                code == 200 and me["id"] == admin["userID"], "AUTH_ME_IDENTITY_MISMATCH"
            )
            public_me.append(code)
        code, _ = auth_request("/api/v1/auth/logout", token=token, method="POST")
        require(code == 200, "LOGOUT_FAILED")
        state["revocationWritten"] = True
        for base in ("http://127.0.0.1:47115", "https://lensflow.icu"):
            code, _ = auth_request("/api/v1/auth/me", token=token, base=base)
            require(code == 401, "REVOKED_TOKEN_ACCEPTED")
            for path, expected in (
                ("/health", 200),
                ("/ready", 200),
                ("/api/v1/auth/me", 401),
            ):
                http_status(base, path, expected)
        emit(
            "REMOTE_PROXY_VERIFIED",
            loopback="127.0.0.1:47115",
            publicHTTPS="https://lensflow.icu",
            login=200,
            me=public_me,
            logout=200,
            revokedToken=401,
            providersEnabled=False,
        )
        state["phase"] = "OBSERVATION"
        samples = []
        for index in range(4):
            if index:
                time.sleep(20)
            rows = canonical_containers(containers())
            host = host_snapshot()
            require(
                host["listeners"] == baseline["host"]["listeners"],
                "PROTECTED_LISTENERS_CHANGED",
            )
            require(
                all(
                    host["units"][u]["ActiveState"]
                    == baseline["host"]["units"][u]["ActiveState"]
                    and host["units"][u]["MainPID"]
                    == baseline["host"]["units"][u]["MainPID"]
                    for u in UNITS
                ),
                "PROTECTED_UNIT_CHANGED",
            )
            stats = docker(
                ["stats", "--no-stream", "--format", "{{json .}}"]
                + [r["id"] for r in rows.values()]
            ).decode()
            samples.append(
                {
                    "availableMemoryBytes": host["availableMemoryBytes"],
                    "availableDiskBytes": host["availableDiskBytes"],
                    "containers": [json.loads(line) for line in stats.splitlines()],
                }
            )
        require(time.monotonic() - stopped_at < 1200, "API_MAINTENANCE_WINDOW_EXCEEDED")
        state["phase"] = "VERIFIED"
        state["status"] = "SERVER_M2_AUTH_STAGING_VERIFIED"
        state["containers"] = rows
        state["samples"] = samples
        private_json(RELEASE / "upgrade-result.json", state)
        emit(
            "SERVER_M2_AUTH_STAGING_VERIFIED",
            revision="e1a3b5c7d989",
            adminUserID=admin["userID"],
            apiContainerID=apiid,
            recoveryDatabase=RECOVERY,
            observationSeconds=60,
            availableMemoryBytes=samples[-1]["availableMemoryBytes"],
            availableDiskBytes=samples[-1]["availableDiskBytes"],
        )
    except Exception as error:  # noqa: BLE001 -- redact all private SQL/auth exception details
        state["errorCode"] = (
            str(error) if type(error) is RuntimeError else type(error).__name__
        )
        if (
            state["apiStopped"]
            and not state["migrationAttempted"]
            and not state["adminCreated"]
        ):
            try:
                require(
                    psql(
                        OLD_IDS["db"],
                        NS + "_app",
                        "SELECT version_num FROM alembic_version;",
                    )
                    == "d0f2a4b6c878",
                    "OLD_REVISION_NOT_CONFIRMED",
                )
                docker(["start", OLD_IDS["api"]])
                state["oldApiRestartRequested"] = True
            except Exception:  # noqa: BLE001 -- safety action failure remains explicit
                state["oldApiRestartRequested"] = False
        elif state["apiReplaced"]:
            try:
                cid = compose(["ps", "-aq", "api"]).decode().strip()
                require(re.fullmatch(r"[0-9a-f]{64}", cid), "OWNED_API_ID_REQUIRED")
                docker(["stop", "--time", "25", cid], timeout=40)
                state["newApiStoppedForSafety"] = True
            except Exception:  # noqa: BLE001 -- never fall back to unknown resources
                state["newApiStoppedForSafety"] = False
        emit("UPGRADE_STOPPED", **state)
        raise SystemExit(2)


main_execute()
