"""One approved time-only renewal. No quota reset, image operations or migration."""
# ruff: noqa: F821

import signal
import stat
import sys
import time
from datetime import UTC, datetime, timedelta

CURRENT = "e736f4490b2da42ca339421820297b4ce059612bf570531047e6c10c1efb9fee"
IMAGE = "sha256:8bf8182188ae89b314f957678610ae27a2a897c6625af82a98a032493d83882f"
SOURCE_ID = "589647a432244b48bb89761b57e09271dd2756ad44ef6b7d38b92f2566ea8420"
PILOT = "roadshow-35ba45d1b87ff3b6"
CONFIGS = [ROOT / "docker-compose.yml",
           ROOT / "releases/m2-r1-454afae5932b-02/compose.m2-r1.override.json",
           ROOT / "releases/m2-r2-933d83ab28e1-01/compose.private-pilot.json",
           ROOT / "releases/roadshow-589647a43224-01/compose.roadshow.private.json"]
NEW = ROOT / "releases/roadshow-auth-window-01"
DELTA = NEW / "compose.auth-window.json"
LIMITS = {"sms": 2, "wechat-request": 20, "wechat-phone": 0}


def event(name, **values):
    print("ROADSHOW_WINDOW_EVENT " + json.dumps({"event": name, **values}), flush=True)


def compose(args, updated=False):
    command = ["compose", "--project-name", NS, "--env-file", str(ROOT / ".env")]
    for path in CONFIGS + ([DELTA] if updated else []):
        command += ["-f", str(path)]
    return docker(command + args, timeout=120)


def verify_window(packet):
    start, end = [datetime.fromisoformat(packet[k]) for k in ("issuedAt", "expiresAt")]
    now = datetime.now(UTC)
    require(start.utcoffset() == end.utcoffset() == timedelta(0)
            and start <= now < end and 600 < (end - now).total_seconds()
            and 0 < (end - start).total_seconds() <= 14400, "FRESH_BOUNDED_UTC_APPROVAL_REQUIRED")
    require(packet["scopeSHA256"] == RENEW_SCOPE_SHA, "EXACT_RENEWAL_SCOPE_REQUIRED")
    return end


def delta_for(packet):
    return {"services": {"api": {"environment": {
        "STAGING_AUTH_PILOT_STARTED_AT": packet["issuedAt"],
        "STAGING_AUTH_PILOT_EXPIRES_AT": packet["expiresAt"],
    }}}}


def compare_config(old, new, delta):
    expected = json.loads(json.dumps(old))
    expected["services"]["api"]["environment"].update(delta["services"]["api"]["environment"])
    require(expected == new, "TIME_ONLY_COMPOSE_DELTA_REQUIRED")


def runtime(cid):
    code = r'''
import hashlib,hmac,json
from sqlalchemy import text
from app.core.config import settings as s
from app.core.database import SessionLocal
from app.models.sms_auth import SmsRateBucket
from app.models.wechat_auth import WechatRateBucket
names={'JWT_SECRET_KEY':'jwt_secret_key','SMS_CODE_PEPPER':'sms_code_pepper',
 'WECHAT_AUTH_PEPPER':'wechat_auth_pepper','DB_PG_PASSWORD':'db_pg_password',
 'SMS_ACCESS_KEY_ID':'sms_access_key_id','SMS_ACCESS_KEY_SECRET':'sms_access_key_secret',
 'WECHAT_APP_SECRET':'wechat_app_secret','STAGING_AUTH_PILOT_PHONES':'staging_auth_pilot_phones',
 'STAGING_AUTH_ROADSHOW_BUSINESS_PHONES':'staging_auth_roadshow_business_phones',
 'STAGING_AUTH_PILOT_OPENIDS':'staging_auth_pilot_openids'}
result={'pilotId':s.staging_auth_pilot_id,'startedAt':s.staging_auth_pilot_started_at,
 'expiresAt':s.staging_auth_pilot_expires_at,'limits':{'sms':s.staging_auth_pilot_sms_limit,
 'wechat-request':s.staging_auth_pilot_wechat_request_limit,'wechat-phone':s.staging_auth_pilot_wechat_phone_limit},
 'hashes':{key:hashlib.sha256(str(getattr(s,attr)).encode()).hexdigest() for key,attr in names.items()},'quota':{}}
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 for kind,model,pepper in [('sms',SmsRateBucket,s.sms_code_pepper),('wechat-request',WechatRateBucket,s.wechat_auth_pepper),('wechat-phone',WechatRateBucket,s.wechat_auth_pepper)]:
  key=hmac.new(pepper.encode(),('pilot'+chr(0)+s.staging_auth_pilot_id+chr(0)+kind).encode(),hashlib.sha256).hexdigest()
  row=db.get(model,key)
  result['quota'][kind]={'used':row.count if row else 0,'retainedUntil':row.expires_at.isoformat()+'+00:00' if row else None}
print(json.dumps(result))
'''
    return json.loads(docker(["exec", cid, "python", "-c", code]))


def verify_quota(info, end, before=None):
    require(info["pilotId"] == PILOT and info["limits"] == LIMITS, "PILOT_OR_LIMIT_CHANGED")
    for kind, limit in LIMITS.items():
        row = info["quota"][kind]
        require(type(row["used"]) is int and 0 <= row["used"] <= limit, "QUOTA_OUTSIDE_APPROVED_LIMIT")
        if row["retainedUntil"]:
            require(datetime.fromisoformat(row["retainedUntil"]) > end, "QUOTA_RETENTION_TOO_SHORT_NO_RESET_ALLOWED")
        if before:
            require(row["used"] >= before["quota"][kind]["used"], "CUMULATIVE_QUOTA_RESET_DETECTED")


def checks_http():
    for base in ("http://127.0.0.1:47115", "https://lensflow.icu"):
        for path, status in (("/health", 200), ("/ready", 200), ("/api/v1/auth/me", 401), ("/api/v1/companies", 200)):
            http_status(base, path, status)


def main_window():
    os.umask(0o077)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(RuntimeError("RENEWAL_DEADLINE")))
    signal.alarm(570)
    switch_attempted = False
    before = None
    try:
        event("READY_FOR_RENEWAL_APPROVAL")
        header = sys.stdin.buffer.readline(32)
        require(re.fullmatch(rb"[0-9]{1,5}\n", header), "APPROVAL_LENGTH_INVALID")
        size = int(header)
        require(0 < size <= 2048, "APPROVAL_PACKET_BUDGET")
        raw = sys.stdin.buffer.read(size)
        require(len(raw) == size, "APPROVAL_PACKET_TRUNCATED")
        packet = json.loads(raw)
        end = verify_window(packet)
        host = host_snapshot()
        require(docker(["info", "--format", "{{.ID}}"]).decode().strip() == ENGINE, "ENGINE_CHANGED")
        before = canonical_containers(containers())
        require(before["api"]["id"] == CURRENT and before["api"]["imageID"] == IMAGE, "CURRENT_API_CHANGED")
        require(before["db"]["id"] == "ee9a29a39194bab79e239cf5f38a7d678c18ac15e69e3f57dceec7d958ad9507"
                and before["proxy"]["id"] == "8ea3ebdae1647d5cd083fb7e3429be867536bdb6dca3d2a985de0b111ab366dd", "PRESERVED_CONTAINER_CHANGED")
        require(selected(IMAGE, ['(index .Config.Labels "org.lensflow.source.sha256")'], image=True)[0] == SOURCE_ID, "IMAGE_SOURCE_CHANGED")
        require(psql(before["db"]["id"], NS + "_app", "SELECT version_num FROM alembic_version") == "f2b4c6d8e090", "REVISION_CHANGED")
        config_paths = selected(CURRENT, ['(index .Config.Labels "com.docker.compose.project.config_files")'])[0]
        require([p.strip() for p in config_paths.split(",")] == [str(p) for p in CONFIGS], "FOUR_LAYER_COMPOSE_REQUIRED")
        hashes = {}
        for path in CONFIGS + [ROOT / ".env"]:
            meta = path.lstat()
            require(stat.S_ISREG(meta.st_mode) and meta.st_uid == 0 and not meta.st_mode & 0o022, "PRESERVED_FILE_UNSAFE")
            hashes[str(path)] = sha(path)
        info = runtime(CURRENT)
        verify_quota(info, end)
        old_config = json.loads(compose(["config", "--format", "json"]))
        old_env = old_config["services"]["api"]["environment"]
        require(info["hashes"] == {key: hashlib.sha256(old_env[key].encode()).hexdigest() for key in info["hashes"]}, "RUNTIME_COMPOSE_SECRET_OR_ALLOWLIST_DRIFT")
        require(old_env["STAGING_AUTH_PILOT_ID"] == PILOT, "PILOT_ID_CHANGED")
        require(host["availableMemoryBytes"] >= 2 * 1024**3 and host["availableDiskBytes"] >= 3 * 1024**3, "RESOURCE_GATE_FAILED")
        checks_http()
        require(not NEW.exists() and not NEW.is_symlink(), "RENEWAL_DIRECTORY_CONFLICT")
        NEW.mkdir(mode=0o700)
        delta = delta_for(packet)
        private_json(DELTA, delta)
        private_json(NEW / "before.json", {"configHashes": hashes, "quota": info["quota"], "host": host})
        new_config = json.loads(compose(["config", "--format", "json"], updated=True))
        compare_config(old_config, new_config, delta)
        validation = ("from app.core.config import settings;from app.core.staging import validate_staging;"
                      "validate_staging(settings);from app.core.auth_pilot import require_window;"
                      "assert require_window(settings);print('RENEWAL_CONFIG_VERIFIED')")
        checked = compose(["run", "--rm", "--no-deps", "-T", "--name", NS + "_auth_window_validate01", "--entrypoint", "python", "api", "-c", validation], updated=True)
        require(b"RENEWAL_CONFIG_VERIFIED" in checked, "NEW_WINDOW_NOT_VERIFIED")
        verify_window(packet)
        switch_attempted = True
        compose(["up", "-d", "--no-deps", "--pull", "never", "api"], updated=True)
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            cid = compose(["ps", "-q", "api"], updated=True).decode().strip()
            if cid and selected(cid, [".State.Status", ".State.Health.Status", ".State.OOMKilled"]) == ["running", "healthy", False]:
                break
            time.sleep(2)
        else:
            raise RuntimeError("RENEWED_API_NOT_HEALTHY")
        docker(["exec", before["proxy"]["id"], "nginx", "-t"])
        docker(["exec", before["proxy"]["id"], "nginx", "-s", "reload"])
        checks_http()
        after = canonical_containers(containers())
        require(after["api"]["imageID"] == IMAGE and after["api"]["id"] != CURRENT, "UNEXPECTED_API_IDENTITY")
        for service in ("db", "proxy"):
            require(before[service] == after[service], "OTHER_CONTAINER_CHANGED")
        for key in ("project", "owner", "imageID", "user", "memory", "swap", "cpu", "pids", "ports", "mounts", "logging"):
            require(before["api"][key] == after["api"][key], "API_BOUNDARY_CHANGED")
        require(set(before["api"]["networks"]) == set(after["api"]["networks"]), "NETWORK_SET_CHANGED")
        for name, value in after["api"]["networks"].items():
            require(value["NetworkID"] == before["api"]["networks"][name]["NetworkID"], "NETWORK_ID_CHANGED")
        current = runtime(after["api"]["id"])
        verify_quota(current, end, before=info)
        require(current["hashes"] == info["hashes"] and current["startedAt"] == packet["issuedAt"]
                and current["expiresAt"] == packet["expiresAt"], "PRESERVED_RUNTIME_OR_WINDOW_CHANGED")
        require(all(sha(Path(path)) == digest for path, digest in hashes.items()), "OLD_CONFIG_CHANGED")
        final_host = host_snapshot()
        require(host["units"] == final_host["units"] and host["listeners"] == final_host["listeners"], "PROTECTED_HOST_CHANGED")
        result = {"status": "AUTH_WINDOW_RENEWED", "pilotId": PILOT, "expiresAt": packet["expiresAt"],
                  "apiContainerID": after["api"]["id"], "imageID": IMAGE, "sourceSHA256": SOURCE_ID,
                  "limits": LIMITS, "beforeUsed": {k: v["used"] for k, v in info["quota"].items()},
                  "afterUsed": {k: v["used"] for k, v in current["quota"].items()},
                  "quotaReset": False, "migrationExecuted": False, "providerCallsByOperator": 0,
                  "originalServicesUnchanged": True}
        private_json(NEW / "result.json", result)
        event("AUTH_WINDOW_RENEWED", **result)
    except Exception as error:
        stopped = False
        if switch_attempted and before:
            try:
                ids = docker(["ps", "-aq", "--filter", "label=com.docker.compose.project=" + NS,
                              "--filter", "label=com.docker.compose.service=api"]).decode().splitlines()
                for cid in ids:
                    if cid == CURRENT:
                        continue
                    row = selected(cid, [".Image", '(index .Config.Labels "lensflow.s1.owner")', '(index .Config.Labels "com.docker.compose.project.config_files")'])
                    if row[0] == IMAGE and row[1] == before["api"]["owner"] and str(DELTA) in row[2].split(","):
                        docker(["stop", "--time", "20", cid]); stopped = True
            except Exception:
                event("STOPLOSS_OWNERSHIP_NOT_CONFIRMED", unknownResourcesUntouched=True)
        event("AUTH_WINDOW_RENEWAL_STOPPED", failure=str(error) if type(error) is RuntimeError else type(error).__name__,
              apiRecreateAttempted=switch_attempted, ownedNewApiStopRequested=stopped, automaticRetry=False)
        raise SystemExit(2) from None


if __name__ == "__main__":
    main_window()
