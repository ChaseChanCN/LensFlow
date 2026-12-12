"""Bounded API-only patch. Concatenated with reviewed common metadata helpers.

No migration, account update, provider call, auth-window change or public Web.
"""
# ruff: noqa: F821

import signal
import stat
import sys
import time
from datetime import UTC, datetime, timedelta

CURRENT = "c0d94cfda7de02a2c8dd54fbf4abdff35a55111c5d38c5cf23e43d3899edd8a9"
OLD_IMAGE = "sha256:8bf8182188ae89b314f957678610ae27a2a897c6625af82a98a032493d83882f"
OLD_SHA = "589647a432244b48bb89761b57e09271dd2756ad44ef6b7d38b92f2566ea8420"
CONFIGS = [ROOT / "docker-compose.yml",
           ROOT / "releases/m2-r1-454afae5932b-02/compose.m2-r1.override.json",
           ROOT / "releases/m2-r2-933d83ab28e1-01/compose.private-pilot.json",
           ROOT / "releases/roadshow-589647a43224-01/compose.roadshow.private.json",
           ROOT / "releases/roadshow-auth-window-01/compose.auth-window.json"]
NEW = ROOT / "releases/roadshow-bookability-32e5191f538f-01"
DELTA = NEW / "compose.api-patch.json"
ROUTE = "/api/v1/company/members/1/bookability"


def event(name, **values):
    print("ROADSHOW_PATCH_EVENT " + json.dumps({"event": name, **values}), flush=True)


def verify_approval(packet):
    start, end = [datetime.fromisoformat(packet[k]) for k in ("issuedAt", "expiresAt")]
    require(start.utcoffset() == end.utcoffset() == timedelta(0)
            and start <= datetime.now(UTC) < end
            and 0 < (end - start).total_seconds() <= 14400
            and (end - datetime.now(UTC)).total_seconds() > 900,
            "FRESH_BOUNDED_PATCH_APPROVAL_REQUIRED")
    require(packet["scopeSHA256"] == PATCH_SCOPE_SHA, "EXACT_PATCH_SCOPE_REQUIRED")


def compose(args, updated=False):
    command = ["compose", "--project-name", NS, "--env-file", str(ROOT / ".env")]
    for path in CONFIGS + ([DELTA] if updated else []):
        command += ["-f", str(path)]
    return docker(command + args, timeout=120)


def patch_delta():
    return {"services": {"api": {"image": PATCH["imageTag"], "environment": {
        "LENSFLOW_SOURCE_SHA256": PATCH["sourceSHA256"],
        "STAGING_AUTH_SOURCE_SHA256": PATCH["sourceSHA256"],
    }}}}


def compare_patch_config(old, new):
    expected = json.loads(json.dumps(old))
    expected["services"]["api"]["image"] = PATCH["imageTag"]
    expected["services"]["api"]["environment"].update(
        patch_delta()["services"]["api"]["environment"])
    require(expected == new, "ONLY_IMAGE_AND_TWO_SOURCE_FIELDS_MAY_CHANGE")


def checks_http(patch=False):
    for base in ("http://127.0.0.1:47115", "https://lensflow.icu"):
        for path, status in (("/health", 200), ("/ready", 200),
                             ("/api/v1/auth/me", 401), ("/api/v1/companies", 200)):
            http_status(base, path, status)
        if patch:
            request = urllib.request.Request(base + ROUTE, method="PATCH",
                data=b'{"is_bookable":true}', headers={"Content-Type": "application/json"})
            try:
                with HTTP_OPENER.open(request, timeout=10) as response:
                    status = response.status
            except urllib.error.HTTPError as error:
                status = error.code
            require(status == 401, "NEW_ENDPOINT_MUST_REQUIRE_AUTHENTICATION")


def main_patch():
    os.umask(0o077)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(RuntimeError("PATCH_DEADLINE")))
    signal.alarm(870)
    switched = False
    before = None
    try:
        event("READY_FOR_PATCH_APPROVAL")
        header = sys.stdin.buffer.readline(32)
        require(re.fullmatch(rb"[0-9]{1,5}\n", header), "PACKET_HEADER_INVALID")
        size = int(header)
        require(0 < size <= 2048, "PACKET_TOO_LARGE")
        raw = sys.stdin.buffer.read(size)
        require(len(raw) == size, "TRUNCATED_APPROVAL")
        packet = json.loads(raw)
        verify_approval(packet)
        host = host_snapshot()
        require(host["availableMemoryBytes"] >= 2 * 1024**3
                and host["availableDiskBytes"] >= 3 * 1024**3, "HOST_RESOURCE_GATE")
        require(docker(["info", "--format", "{{.ID}}"]).decode().strip() == ENGINE, "ENGINE_CHANGED")
        before = canonical_containers(containers())
        require(before["api"]["id"] == CURRENT and before["api"]["imageID"] == OLD_IMAGE,
                "CURRENT_API_CHANGED")
        require(before["db"]["id"] == OLD_IDS["db"]
                and before["proxy"]["id"] == OLD_IDS["proxy"], "PRESERVED_CONTAINER_CHANGED")
        require(selected(OLD_IMAGE, ['(index .Config.Labels "org.lensflow.source.sha256")'], image=True)[0]
                == OLD_SHA, "CURRENT_SOURCE_CHANGED")
        require(psql(before["db"]["id"], NS + "_app",
                     "BEGIN READ ONLY; SELECT version_num FROM alembic_version; COMMIT;")
                == "f2b4c6d8e090", "REVISION_CHANGED")
        config_files = selected(CURRENT, ['(index .Config.Labels "com.docker.compose.project.config_files")'])[0]
        require([p.strip() for p in config_files.split(",")] == [str(p) for p in CONFIGS],
                "FIVE_EXISTING_COMPOSE_LAYERS_REQUIRED")
        hashes = {}
        for path in CONFIGS + [ROOT / ".env"]:
            meta = path.lstat()
            require(stat.S_ISREG(meta.st_mode) and meta.st_uid == 0 and not meta.st_mode & 0o022,
                    "PRESERVED_CONFIG_UNSAFE")
            hashes[str(path)] = sha(path)
        config = json.loads(compose(["config", "--format", "json"]))
        require(config["services"]["api"]["environment"]["LENSFLOW_SOURCE_SHA256"] == OLD_SHA,
                "CURRENT_COMPOSE_SOURCE_CHANGED")
        checks_http()
        require(not NEW.exists() and not NEW.is_symlink(), "PATCH_DIRECTORY_CONFLICT")
        require(not docker(["image", "ls", "--quiet", "--no-trunc", PATCH["imageTag"]]).strip(),
                "TARGET_IMAGE_TAG_CONFLICT")
        NEW.mkdir(mode=0o700)
        private_json(NEW / "before.json", {"configHashes": hashes, "host": host, "api": before["api"]})
        archive = NEW / "api.docker.tar"
        event("READY_FOR_PATCH_ARCHIVE", bytes=PATCH["imageArchiveBytes"])
        remaining = PATCH["imageArchiveBytes"]
        digest = hashlib.sha256()
        with archive.open("xb") as stream:
            while remaining:
                block = sys.stdin.buffer.read(min(65536, remaining))
                require(bool(block), "TRUNCATED_IMAGE_ARCHIVE")
                stream.write(block)
                digest.update(block)
                remaining -= len(block)
        require(digest.hexdigest() == PATCH["imageArchiveSHA256"], "ARCHIVE_SHA_MISMATCH")
        docker(["image", "load", "--input", str(archive)], timeout=240)
        identity = selected(PATCH["imageTag"], [".Id", ".Config.User",
            '(index .Config.Labels "org.lensflow.source.sha256")'], image=True)
        require(identity == [PATCH["configDigest"], "10001:10001", PATCH["sourceSHA256"]],
                "LOADED_IMAGE_IDENTITY_MISMATCH")
        verify = docker(["run", "--rm", "--pull=never", "--network", "none", "--read-only",
            "--memory", "256m", "--cpus", "0.5", "--pids-limit", "32", "--entrypoint", "python",
            PATCH["imageTag"], "-m", "scripts.staging_v2.runtime", "verify",
            "--expected-source", PATCH["sourceSHA256"]], timeout=60)
        require(bool(verify), "IMAGE_RUNTIME_VERIFICATION_EMPTY")
        private_json(DELTA, patch_delta())
        compare_patch_config(config, json.loads(compose(["config", "--format", "json"], updated=True)))
        require(canonical_containers(containers()) == before, "CONTAINERS_CHANGED_BEFORE_SWITCH")
        require(all(sha(Path(p)) == h for p, h in hashes.items()), "CONFIG_CHANGED_BEFORE_SWITCH")
        switched = True
        compose(["up", "-d", "--no-deps", "--pull", "never", "api"], updated=True)
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            cid = compose(["ps", "-q", "api"], updated=True).decode().strip()
            if cid and selected(cid, [".State.Status", ".State.Health.Status", ".State.OOMKilled"]) == ["running", "healthy", False]:
                break
            time.sleep(2)
        else:
            raise RuntimeError("PATCH_API_NOT_HEALTHY")
        docker(["exec", before["proxy"]["id"], "nginx", "-t"])
        docker(["exec", before["proxy"]["id"], "nginx", "-s", "reload"])
        checks_http(patch=True)
        after = canonical_containers(containers())
        require(after["api"]["imageID"] == PATCH["configDigest"], "PATCH_IMAGE_CHANGED")
        for service in ("db", "proxy"):
            require(after[service] == before[service], "PRESERVED_CONTAINER_CHANGED")
        for key in ("project", "owner", "user", "memory", "swap", "cpu", "pids", "ports", "mounts", "logging"):
            require(after["api"][key] == before["api"][key], "API_BOUNDARY_CHANGED")
        require(set(after["api"]["networks"]) == set(before["api"]["networks"]), "API_NETWORKS_CHANGED")
        for name in after["api"]["networks"]:
            require(after["api"]["networks"][name]["NetworkID"]
                    == before["api"]["networks"][name]["NetworkID"], "NETWORK_ID_CHANGED")
        require(all(sha(Path(p)) == h for p, h in hashes.items()), "PRESERVED_CONFIG_CHANGED")
        final_host = host_snapshot()
        require(host["units"] == final_host["units"] and host["listeners"] == final_host["listeners"],
                "ORIGINAL_SERVICES_CHANGED")
        result = {"status": "BOOKABILITY_API_PATCH_DEPLOYED", "apiContainerID": after["api"]["id"],
                  "sourceSHA256": PATCH["sourceSHA256"], "imageID": PATCH["configDigest"],
                  "migrationExecuted": False, "providerCalls": 0, "memberSettingsWritten": False,
                  "authConfigurationChanged": False, "originalServicesUnchanged": True}
        private_json(NEW / "result.json", result)
        event("BOOKABILITY_API_PATCH_DEPLOYED", **result)
    except Exception as error:
        stopped = False
        if switched and before:
            try:
                ids = docker(["ps", "-aq", "--filter", "label=com.docker.compose.project=" + NS,
                              "--filter", "label=com.docker.compose.service=api"]).decode().splitlines()
                for cid in ids:
                    if cid == CURRENT:
                        continue
                    row = selected(cid, [".Image", '(index .Config.Labels "lensflow.s1.owner")',
                        '(index .Config.Labels "com.docker.compose.project.config_files")'])
                    if row[0] == PATCH["configDigest"] and row[1] == before["api"]["owner"] and str(DELTA) in row[2].split(","):
                        docker(["stop", "--time", "20", cid])
                        stopped = True
            except Exception:
                event("STOPLOSS_OWNERSHIP_NOT_CONFIRMED", unknownResourcesUntouched=True)
        event("BOOKABILITY_PATCH_STOPPED", failure=str(error) if type(error) is RuntimeError else type(error).__name__,
              recreateAttempted=switched, ownedNewApiStopRequested=stopped, automaticRetry=False)
        raise SystemExit(2) from None


if __name__ == "__main__":
    main_patch()
