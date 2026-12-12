"""API-only pilot operator, concatenated with frozen R1 metadata guards and overlay.py.

No migration, user creation, JWT changes, global cleanup or service lifecycle changes.
Single fresh approval required. Runtime credentials are never emitted as events.
"""
# ruff: noqa: F821

import signal
import sys
import time
from datetime import UTC, datetime

R1_OVERRIDE = ROOT / "releases/m2-r1-454afae5932b-02/compose.m2-r1.override.json"
R1_OVERRIDE_SHA = "e97d32c4add43efa2b0e551238c2c5a76a6a5d4cd5587b78742183701af27197"
R1_API = "sha256:cb38a7e9e525754ecb07b09e0bf63690cc47f45c375055e5f6372152e08a64b2"
EXPECTED = {
    "api": "653ca5e1dc4f894cf9564a34bd03680d3cd41cedaa77fe9baa79fd146e4f032b",
    "db": "ee9a29a39194bab79e239cf5f38a7d678c18ac15e69e3f57dceec7d958ad9507",
    "proxy": "8ea3ebdae1647d5cd083fb7e3429be867536bdb6dca3d2a985de0b111ab366dd",
}
NEW_RELEASE = ROOT / "releases/m2-r2-933d83ab28e1-01"
ARCHIVE_SHA = "b5807dfc8e1a945f9f00776ca3936524432af105b95ff4ceeffaa6d7f7330a7c"
NEW_IDS = {
    "sha256:370d25e9d9011025f351c499f517187e63bded0b72874941c8dab5b1cb29f420",
    "sha256:7fa1c4e3e2e06b7b2cd48462c6ed951f52b278d2ff2b002a4d8190e603882069",
}


def event(name, **data):
    print("M2_R2_EVENT " + json.dumps({"event": name, **data}), flush=True)


def receive(size):
    raw = sys.stdin.buffer.read(size)
    require(len(raw) == size, "PRIVATE_INPUT_TRUNCATED")
    return raw


def compose(args, private=False, **kwargs):
    files = ["compose", "--project-name", NS, "--env-file", str(ROOT/".env"),
             "-f", str(ROOT/"docker-compose.yml"), "-f", str(R1_OVERRIDE)]
    if private:
        files += ["-f", str(NEW_RELEASE/"compose.private-pilot.json")]
    return docker(files + args, **kwargs)


def checked_readiness():
    for base in ("http://127.0.0.1:47115", "https://lensflow.icu"):
        for path, expected in (("/health", 200), ("/ready", 200), ("/api/v1/auth/me", 401)):
            http_status(base, path, expected)


def main():
    os.umask(0o077)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(RuntimeError("PILOT_DEADLINE")))
    signal.alarm(1780)
    switched = False
    try:
        before_host = host_snapshot()
        require(docker(["info", "--format", "{{.ID}}"]).decode().strip() == ENGINE, "ENGINE_CHANGED")
        require(sha(ROOT/"docker-compose.yml") == COMPOSE_SHA, "ORIGINAL_COMPOSE_CHANGED")
        require(sha(R1_OVERRIDE) == R1_OVERRIDE_SHA, "R1_OVERRIDE_CHANGED")
        original_env_sha = sha(ROOT/".env")
        before = canonical_containers(containers())
        require(all(before[k]["id"] == v for k, v in EXPECTED.items()), "R1_CONTAINER_CHANGED")
        require(before["api"]["imageID"] == R1_API, "R1_API_CHANGED")
        network = json.loads(docker(["network", "inspect", NS+"_edge"]))[0]
        require(network["Driver"] == "bridge" and network["Internal"] is False
                and network["Labels"].get("lensflow.s1.owner") == before["api"]["owner"],
                "EXISTING_PROJECT_EDGE_NOT_VERIFIED")
        require(before_host["availableMemoryBytes"] >= 2*1024**3
                and before_host["availableDiskBytes"] >= 3*1024**3, "RESOURCES_NOT_ADMITTED")
        dbid = EXPECTED["db"]
        counts = query_json(dbid, NS+"_app", "SELECT json_build_object("
            "'revision',(SELECT version_num FROM alembic_version),"
            "'phoneIdentities',(SELECT count(*) FROM phone_identities),"
            "'wechatIdentities',(SELECT count(*) FROM wechat_identities),"
            "'activeSms',(SELECT count(*) FROM sms_challenges WHERE expires_at>(now() AT TIME ZONE 'UTC')))")
        require(counts["revision"] == "e1a3b5c7d989", "M2_R1_SCHEMA_REQUIRED_NO_MIGRATION")
        checked_readiness()
        require(not NEW_RELEASE.exists() and not NEW_RELEASE.is_symlink(), "NEW_RELEASE_CONFLICT")
        for parent in (ROOT, ROOT/"releases"):
            require(parent.is_dir() and not parent.is_symlink()
                    and parent.stat().st_uid == 0 and not parent.stat().st_mode & 0o022,
                    "RELEASE_PARENT_UNSAFE")
        event("READY_FOR_APPROVED_INPUT")
        header = sys.stdin.buffer.readline(32)
        require(re.fullmatch(rb"[0-9]{1,6}\n", header), "PRIVATE_PACKET_SIZE_INVALID")
        size = int(header)
        require(0 < size <= 32768, "PRIVATE_PACKET_BUDGET")
        packet = json.loads(receive(size))
        issued, expires = datetime.fromisoformat(packet["issuedAt"]), datetime.fromisoformat(packet["expiresAt"])
        now = datetime.now(UTC)
        require(issued <= now < expires and (expires-issued).total_seconds() <= 14400
                and (expires-now).total_seconds() >= 900, "APPROVAL_WINDOW_CLOSED")
        require(packet["sourceSHA256"] == SOURCE and packet["providerPilotApproved"] is True,
                "EXACT_NEW_PILOT_APPROVAL_REQUIRED")
        # Only the participant's independently verified identity may reach paid phone APIs.
        require(re.fullmatch(r"\+861[3-9]\d{9}", packet["phone"]), "PARTICIPANT_INVALID")
        require(re.fullmatch(r"[a-f0-9]{64}", packet["subjectDigest"]), "SUBJECT_INVALID")
        NEW_RELEASE.mkdir(mode=0o700)
        private_json(NEW_RELEASE/"prewrite.json", {"containers": before, "database": counts,
                     "host": before_host, "originalEnvSHA256": original_env_sha})
        archive = NEW_RELEASE/"api.docker.tar"
        header = sys.stdin.buffer.readline(32)
        require(header == b"165570048\n", "ARCHIVE_LENGTH_CHANGED")
        remaining = 165570048
        with archive.open("xb") as stream:
            while remaining:
                block = receive(min(1048576, remaining))
                stream.write(block)
                remaining -= len(block)
        require(sha(archive) == ARCHIVE_SHA, "ARCHIVE_SHA_CHANGED")
        docker(["load", "--input", str(archive)], timeout=180)
        identity = selected(TAG, [".Id", '(index .Config.Labels "org.lensflow.source.sha256")'], image=True)
        require(identity[0] in NEW_IDS and identity[1] == SOURCE, "IMPORTED_API_IDENTITY_CHANGED")
        event("API_PATCH_IMPORTED", sourceSHA256=SOURCE, imageID=identity[0])
        # Load only the two existing identity peppers, privately in server memory.
        existing = json.loads(docker(["exec", EXPECTED["api"], "python", "-c",
            ("import json;from app.core.config import settings;s=settings;"
             "print(json.dumps({'sms':s.sms_code_pepper,'wechat':s.wechat_auth_pepper}))")]))
        for key, count in (("sms", counts["phoneIdentities"]+counts["activeSms"]),
                           ("wechat", counts["wechatIdentities"])):
            if not existing[key]:
                require(count == 0, "MISSING_PEPPER_WITH_EXISTING_IDENTITIES")
                import secrets
                existing[key] = secrets.token_urlsafe(48)
            require(len(existing[key]) >= 32, "EXISTING_PEPPER_TOO_SHORT_NO_ROTATION")
        delta = build(packet["credentials"], packet["phone"], packet["subjectDigest"],
                      packet["pilotId"], packet["issuedAt"], packet["expiresAt"],
                      existing["sms"], existing["wechat"])
        private_json(NEW_RELEASE/"compose.private-pilot.json", delta)
        old_cfg = json.loads(compose(["config", "--format", "json"]))
        new_cfg = json.loads(compose(["config", "--format", "json"], private=True))
        for svc in ("db", "proxy"):
            require(old_cfg["services"][svc] == new_cfg["services"][svc], "NON_API_COMPOSE_DELTA")
        for key in ("volumes", "networks"):
            require(old_cfg[key] == new_cfg[key], "STORAGE_OR_NETWORK_DEFINITION_CHANGED")
        for key, value in old_cfg["services"]["api"].items():
            if key not in {"image", "environment", "command", "networks"}:
                require(new_cfg["services"]["api"][key] == value, "API_RUNTIME_BOUNDARY_CHANGED")
        verify_code = ("from scripts.staging_v2.runtime import verify_source;verify_source('"+SOURCE+"');"
            "from app.core.config import settings;from app.core.staging import validate_staging;"
            "validate_staging(settings);print('M2_R2_PRIVATE_CONFIG_VERIFIED')")
        checked = compose(["run", "--rm", "--no-deps", "-T", "--name", NS+"_m2r2_validate",
                           "--entrypoint", "python", "api", "-c", verify_code], private=True)
        require(b"M2_R2_PRIVATE_CONFIG_VERIFIED" in checked, "NEW_CONFIGURATION_NOT_VERIFIED")
        backup = NEW_RELEASE/"before-e1.dump"
        with backup.open("xb") as stream:
            docker(["exec", dbid, "pg_dump", "-U", NS+"_admin", "-d", NS+"_app",
                    "--format=custom", "--no-owner", "--no-acl"], output=stream, timeout=120)
        require(0 < backup.stat().st_size <= 128*1024**2, "BACKUP_SIZE_BUDGET")
        listing = docker(["exec", "-i", dbid, "pg_restore", "--list"], data=backup.read_bytes())
        require(b"revoked_access_tokens" in listing, "BACKUP_REVOCATIONS_MISSING")
        event("E1_BACKUP_VERIFIED_NO_MIGRATION", bytes=backup.stat().st_size, sha256=sha(backup))
        require(not container_differences(before, canonical_containers(containers())),
                "PREWRITE_CONTAINER_CHANGED")
        switched = True  # May have stopped/recreated API even if CLI later fails.
        compose(["up", "-d", "--no-deps", "--pull", "never", "api"], private=True, timeout=120)
        deadline = time.monotonic()+90
        while time.monotonic() < deadline:
            cid = compose(["ps", "-q", "api"], private=True).decode().strip()
            if cid:
                status = selected(cid, [".State.Status", ".State.Health.Status", ".State.OOMKilled"])
                if status == ["running", "healthy", False]:
                    break
            time.sleep(2)
        else:
            raise RuntimeError("NEW_API_NOT_HEALTHY")
        docker(["exec", EXPECTED["proxy"], "nginx", "-t"])
        docker(["exec", EXPECTED["proxy"], "nginx", "-s", "reload"])
        checked_readiness()
        after = canonical_containers(containers())
        require(after["api"]["imageID"] in NEW_IDS and set(after["api"]["networks"])
                == {NS+"_isolated", NS+"_edge"}, "NEW_API_NETWORK_OR_IMAGE_CHANGED")
        require(all(before[k] == after[k] for k in ("db", "proxy")), "DB_OR_PROXY_CHANGED")
        samples = []
        for _ in range(6):
            samples.append(docker(["stats", "--no-stream", "--format", "{{json .}}", after["api"]["id"]]).decode().strip())
            time.sleep(8)
        last = host_snapshot()
        require(last["units"] == before_host["units"]
                and last["listeners"] == before_host["listeners"], "PROTECTED_HOST_CHANGED")
        require(sha(ROOT/".env") == original_env_sha and sha(ROOT/"docker-compose.yml") == COMPOSE_SHA
                and sha(R1_OVERRIDE) == R1_OVERRIDE_SHA, "ORIGINAL_CONFIG_CHANGED")
        result = {"status": "M2_R2_BOUNDED_PILOT_ACTIVE", "sourceSHA256": SOURCE,
                  "apiContainerID": after["api"]["id"], "imageID": after["api"]["imageID"],
                  "revision": "e1a3b5c7d989", "migrationExecuted": False,
                  "expiresAt": packet["expiresAt"], "samples": samples,
                  "remainingMemoryBytes": last["availableMemoryBytes"],
                  "remainingDiskBytes": last["availableDiskBytes"],
                  "realIdentityLoginVerified": False}
        private_json(NEW_RELEASE/"result.json", result)
        event("BOUNDED_PILOT_ACTIVE", **result)
    except Exception as error:  # noqa: BLE001 -- never emit secrets, raw config or upstream errors
        stopped = False
        if switched:
            try:
                for cid in docker(["ps", "-aq", "--filter", "label=com.docker.compose.project="+NS,
                                   "--filter", "label=com.docker.compose.service=api"]).decode().splitlines():
                    row = selected(cid, [".Image", '(index .Config.Labels "lensflow.s1.owner")'])
                    if row[0] in NEW_IDS and row[1] == before["api"]["owner"]:
                        docker(["stop", "--time", "20", cid])
                        stopped = True
            except Exception:  # noqa: BLE001 -- do not touch an unverified resource
                event("STOPLOSS_OWNERSHIP_NOT_VERIFIED", unknownResourcesUntouched=True)
        event("PILOT_STOPPED", failure=str(error) if type(error) is RuntimeError else type(error).__name__,
              newApiStopRequested=stopped, apiSwitchAttempted=switched, automaticRollback=False)
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
