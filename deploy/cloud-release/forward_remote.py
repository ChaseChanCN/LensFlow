"""Complete a verified f3 transition without repeating migration or role grant."""

import copy
import json
import re
import signal
import stat
from datetime import UTC, datetime
from pathlib import Path


def require(value, code):
    if not value:
        raise RuntimeError(code)


def proof_sql(plan):
    uid = plan["administratorID"]
    phone_sha = plan["phoneSHA256s"][0]
    proof_sha = plan["migration"]["proof"]["proofSHA256"]
    require(type(uid) is int and uid > 0 and re.fullmatch(r"[a-f0-9]{64}", phone_sha)
            and re.fullmatch(r"[a-f0-9]{64}", proof_sha), "FORWARD_PROOF_BINDING_INVALID")
    return (
        "BEGIN READ ONLY;SET LOCAL statement_timeout='5s';SELECT json_build_object("
        "'phoneMatches',EXISTS(SELECT 1 FROM phone_identities WHERE user_id=" + str(uid)
        + " AND encode(sha256(convert_to(phone,'UTF8')),'hex')='" + phone_sha + "'),"
        "'proofCount',(SELECT count(*) FROM audit_logs WHERE user_id=" + str(uid)
        + " AND entity_type='user' AND entity_id=" + str(uid)
        + " AND action='operator.real_phone_proof_recovered'"
        " AND payload::jsonb->>'proofSHA256'='" + proof_sha + "'),"
        "'grantCount',(SELECT count(*) FROM audit_logs WHERE user_id=" + str(uid)
        + " AND entity_type='user' AND entity_id=" + str(uid)
        + " AND action='operator.platform_admin_granted'));COMMIT;"
    )


def verify_site_route(plan, guard):
    path = Path('/www/server/panel/vhost/nginx/lensflow.icu.conf')
    require(guard.digest(path) == plan['siteConfigSHA256'], 'FORWARD_OWN_SITE_ROUTE_CHANGED')


def main(plan, guard, switch, web, original):
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(RuntimeError("FORWARD_DEADLINE")))
    signal.alarm(600)
    report = {"status": "NOT_VERIFIED", "sourceMigrated": True, "sourcePromoted": True,
              "migrationRepeated": False, "administratorGrantRepeated": False,
              "apiDeployed": False, "webPublished": False, "automaticRollback": False}
    root = original.release_root(plan)
    try:
        now = datetime.now(UTC)
        require(now < datetime.fromisoformat(plan["expiresAt"]), "FORWARD_ORIGINAL_AUTH_WINDOW_EXPIRED")
        require(root.is_dir() and root.resolve() == root and root.stat().st_uid == 0
                and stat.S_IMODE(root.stat().st_mode) == 0o700, "FORWARD_RELEASE_NOT_OWNED")
        backup = plan["completedMigration"]["backup"]
        path = Path(backup["path"])
        metadata = path.lstat()
        require(path.resolve() == path and path.is_relative_to(root / "private-backup")
                and stat.S_ISREG(metadata.st_mode) and metadata.st_uid == 0
                and stat.S_IMODE(metadata.st_mode) == 0o600 and metadata.st_size == backup["bytes"]
                and guard.digest(path) == backup["sha256"], "FORWARD_VERIFIED_BACKUP_CHANGED")
        memory = re.search(r"^MemAvailable:\s+(\d+) kB$", Path('/proc/meminfo').read_text(), re.MULTILINE)
        require(memory and int(memory[1])*1024 >= 2*1024**3, "FORWARD_MEMORY_ADMISSION")
        import os
        disk = os.statvfs(root)
        require(disk.f_bavail * disk.f_frsize >= 10*1024**3, "FORWARD_DISK_ADMISSION")
        delta = root / ("compose.cloud-auth-" + plan["nonce"] + ".json")
        metadata = switch._private_file(delta)
        require(stat.S_IMODE(metadata.st_mode) == 0o600 and metadata.st_size <= 16384,
                "FORWARD_PRIVATE_OVERRIDE_INVALID")
        saved = json.loads(delta.read_bytes())
        env = saved["services"]["api"]["environment"]
        expected = original.environment(plan, env["STAGING_AUTH_PILOT_PHONES"].split(','))
        require(saved == {"services": {"api": {"image": plan["imageID"], "environment": expected}}},
                "FORWARD_OVERRIDE_SCOPE_CHANGED")
        target = switch._plan({**plan["apiSwitch"], "environment": env,
            "liveReady": {"sourceF3": True, "administratorPrepared": True, "oldAPIQuiesced": True}})
        report['stage'] = 'EXISTING_SERVICE_AND_SOURCE_CHECK'
        switch._host_services(target, guard)
        before = switch._containers(guard, target)
        report["beforeServices"] = {key: {field: row[field] for field in
            ("id", "state", "running", "health", "oom", "restarts", "imageID")} for key,row in before.items()}
        switch.compare_baseline(before, target["baseline"], target["hostGuard"]["containerIDs"]["api"])
        require(before["api"]["state"] == "exited" and before["api"]["oom"] is False
                and before["api"]["restarts"] == 0, "FORWARD_OLD_API_STATE_CHANGED")
        hashes = switch._layers(target)
        switch._image(guard)
        switch._source_ready(target, guard)
        value = json.loads(guard.run(guard.DOCKER + ["exec", target["hostGuard"]["containerIDs"]["db"],
            "psql", "-X", "-q", "-w", "-U", switch.PROJECT+"_app", "-d", switch.PROJECT+"_app",
            "-At", "--set", "ON_ERROR_STOP=1", "-c", proof_sql(plan)]))
        require(value == {"phoneMatches": True, "proofCount": 1, "grantCount": 1},
                "FORWARD_EXISTING_REAL_ADMIN_PROOF_CHANGED")
        report['stage'] = 'EXISTING_OVERRIDE_AND_STATIC_CONFIG_CHECK'
        old = json.loads(switch._compose(guard, None, ["config", "--format", "json"]))
        updated = json.loads(switch._compose(guard, delta, ["config", "--format", "json"]))
        switch.compare_config(old, updated, plan["imageID"], env)
        switch._static_validation(target, guard, updated["services"]["api"]["environment"])
        old = updated = env = expected = saved = None
        report['stage'] = 'EXISTING_PRIVATE_WEB_AND_SITE_CHECK'
        wplan = original.web_plan(plan, web)
        web._staged(wplan)
        web._index(wplan, wplan.old_index_sha256, wplan.old_index_bytes)
        web._asset_destinations(wplan, observe_root_replacements=True)
        verify_site_route(plan, guard)
        prepared = {"prepared": True, "staticConfigVerified": True, "copyReadinessSQLVerified": True,
                    "bindingSHA256": switch._binding(target), "deltaPath": str(delta),
                    "deltaSHA256": switch._sha(delta), "hashes": hashes}
        report['stage'] = 'API_SWITCH'
        report["api"] = switch.apply(target, guard, prepared)
        require(report["api"].get("status") == "CLOUD_API_SWITCH_VERIFIED", "FORWARD_API_SWITCH_NOT_VERIFIED")
        report["apiDeployed"] = True
        report['stage'] = 'WEB_PUBLISH'
        report["web"] = web.publish(wplan)
        report["webPublished"] = True
        report['stage'] = 'PUBLIC_HTTP_AND_ORIGINAL_SERVICE_CHECK'
        report.update(original.public_http(plan))
        final = copy.deepcopy(plan["hostGuard"])
        final["containerIDs"]["api"] = report["api"]["apiContainerID"]
        final["imageIDs"]["api"] = plan["imageID"]
        guard.host_guard(final)
        report.update(status="CLOUD_API_AND_WEB_DEPLOYED" if report["publicIndexMatchesRelease"] else
                      "CLOUD_DEPLOYED_PUBLIC_CDN_INDEX_NOT_VERIFIED", originalServicesVerified=True,
                      sourceSHA256=plan["sourceSHA256"], imageID=plan["imageID"],
                      webSourceSHA256=plan["webSourceSHA256"], authWindowExpiresAt=plan["expiresAt"])
    except Exception as error:  # noqa: BLE001 - never export config/SQL/provider details.
        report["reason"] = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
        report["recoveryRequired"] = "FORWARD_REPAIR_NO_AUTOMATIC_OLD_AUTH_ROLLBACK"
    finally:
        signal.alarm(0)
    original.private_json_new(root / ("forward-result-" + plan['forwardNonce'] + '.json'), report)
    print("CLOUD_CUTOVER_RESULT " + json.dumps(report), flush=True)
