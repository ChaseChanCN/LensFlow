"""Own LensFlow application cutover; caller binds all modules and plan SHA.

Private phone values arrive on encrypted stdin after public frozen source.
Only coarse stage receipts leave this process. No automatic database downgrade.
"""

import copy
import hashlib
import json
import os
import re
import signal
import stat
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path


def require(value, code):
    if not value:
        raise RuntimeError(code)


def private_json_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        os.chmod(path, 0o600)
        json.dump(value, stream, ensure_ascii=True, sort_keys=True)
        stream.write("\n")


def release_root(plan):
    name = plan["releaseDirectory"]
    require(re.fullmatch(r"cloud-[a-f0-9]{12}-[a-f0-9]{8}", name), "CUTOVER_RELEASE_NAMESPACE")
    parent = Path("/opt/lensflow-staging-v3/releases")
    require(parent.resolve() == parent and parent.is_dir() and parent.stat().st_uid == 0,
            "CUTOVER_RELEASE_PARENT_CHANGED")
    return parent / name


def web_plan(plan, web):
    values = plan["web"].copy()
    values["entries"] = tuple(web.Entry(**row) for row in values["entries"])
    values["root_replace_paths"] = tuple(values["root_replace_paths"])
    return web.Plan(**values).validate()


def environment(plan, phones):
    require(isinstance(phones, list) and len(phones) == len(set(phones)) == 3
            and all(isinstance(phone, str) and re.fullmatch(r"\+861[3-9][0-9]{9}", phone) for phone in phones),
            "CUTOVER_PRIVATE_PHONE_SCOPE")
    require([hashlib.sha256(phone.encode()).hexdigest() for phone in phones] == plan["phoneSHA256s"],
            "CUTOVER_PRIVATE_PHONE_BINDING")
    csv = ",".join(phones)
    source = plan["sourceSHA256"]
    return {"LENSFLOW_SOURCE_SHA256": source, "STAGING_AUTH_SOURCE_SHA256": source,
            "AUTH_DUAL_CUSTOMER_USER_IDS": str(plan["administratorID"]),
            "AUTH_DUAL_CUSTOMER_SOURCE_SHA256": source, "STAGING_AUTH_CLOUD_RELEASE_ENABLED": "true",
            "STAGING_AUTH_CLOUD_RELEASE_BUSINESS_PHONES": csv,
            "STAGING_AUTH_CLOUD_RELEASE_ADMIN_USER_IDS": str(plan["administratorID"]),
            "STAGING_AUTH_PILOT_ID": plan["authPilotID"], "STAGING_AUTH_PILOT_STARTED_AT": plan["issuedAt"],
            "STAGING_AUTH_PILOT_EXPIRES_AT": plan["expiresAt"], "STAGING_AUTH_PILOT_PHONES": csv,
            "STAGING_AUTH_PILOT_SMS_LIMIT": "5", "STAGING_AUTH_ROADSHOW_BUSINESS_PHONES": "",
            "SMS_REAL_SEND_ALLOWLIST": csv, "STAGING_AUTH_PILOT_WECHAT_REQUEST_LIMIT": "20",
            "STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT": "0"}


def merge_migration_receipt(report, outcome):
    report["migration"] = outcome
    report["sourceMigrationAttempted"] = outcome.get("sourceMigrationAttempted") is True
    report["sourceMigrated"] = (True if outcome.get("sourceF3") is True else None
                                if report["sourceMigrationAttempted"] else False)
    report["sourcePromoted"] = outcome.get("adminPrepared") is True


def public_http(plan):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    rows = []
    for base in ("http://127.0.0.1:47115", "https://lensflow.icu"):
        for route, expected in (("/health", 200), ("/ready", 200), ("/api/v1/auth/me", 401),
                                ("/api/v1/auth/password", 401)):
            request = urllib.request.Request(base + route, headers={"Cache-Control": "no-cache"})
            try:
                response = opener.open(request, timeout=8)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                require(response.status == expected, "CUTOVER_HTTP_STATUS_MISMATCH")
                if route.startswith("/api/"):
                    cache = response.headers.get("Cache-Control", "").lower()
                    require("no-store" in cache and "private" in cache, "CUTOVER_IDENTITY_SHARED_CACHE")
                rows.append({"url": base + route, "status": response.status})
    # A release-specific public fetch distinguishes a stale root CDN cache.
    url = "https://lensflow.icu/?release=" + plan["webSourceSHA256"][:16]
    with opener.open(urllib.request.Request(url, headers={"Cache-Control": "no-cache"}), timeout=10) as response:
        content = response.read(128 * 1024)
        require(response.status == 200, "CUTOVER_PUBLIC_INDEX_UNAVAILABLE")
        actual = hashlib.sha256(content).hexdigest()
    expected_index = next(row["sha256"] for row in plan["web"]["entries"] if row["path"] == "index.html")
    direct = []
    for path in ("/", "/login", "/register"):
        with opener.open(urllib.request.Request("https://lensflow.icu" + path,
                         headers={"Cache-Control": "no-cache", "Accept-Encoding": "identity"}), timeout=10) as response:
            content = response.read(128 * 1024)
            require(response.status == 200, "CUTOVER_PUBLIC_SPA_ROUTE_UNAVAILABLE")
            direct.append({"path": path, "indexMatchesRelease": hashlib.sha256(content).hexdigest() == expected_index})
    assets = []
    require(1 <= len(plan["webSmokeAssets"]) <= 3, "CUTOVER_STATIC_SMOKE_SCOPE")
    for entry in plan["webSmokeAssets"]:
        require(entry in plan["web"]["entries"] and re.fullmatch(r"assets/[A-Za-z0-9._-]+\.(?:js|css)", entry["path"]),
                "CUTOVER_STATIC_SMOKE_PATH")
        with opener.open(urllib.request.Request("https://lensflow.icu/" + entry["path"],
                         headers={"Accept-Encoding": "identity"}), timeout=10) as response:
            content = response.read(entry["bytes"] + 1)
            require(response.status == 200 and len(content) == entry["bytes"]
                    and hashlib.sha256(content).hexdigest() == entry["sha256"], "CUTOVER_PUBLIC_STATIC_ASSET_MISMATCH")
            assets.append({"path": entry["path"], "bytes": len(content), "sha256": entry["sha256"], "status": 200})
    return {"httpStatuses": rows, "publicIndexSHA256": actual,
            "publicIndexMatchesRelease": actual == expected_index and all(row["indexMatchesRelease"] for row in direct),
            "publicSPARoutes": direct, "publicStaticAssets": assets, "tlsVerified": True}


def main(plan, action, guard, pg, pg_runner, proof, live, switch, web):
    os.umask(0o077)
    remaining = (datetime.fromisoformat(plan["expiresAt"]) - datetime.now(UTC)).total_seconds()
    require(600 <= remaining <= 14400, "CUTOVER_WINDOW_EXPIRED_OR_INSUFFICIENT")
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(RuntimeError("CUTOVER_DEADLINE")))
    signal.setitimer(signal.ITIMER_REAL, min(1200, remaining))
    root = release_root(plan)
    report = {"status": "NOT_VERIFIED", "apiDeployed": False, "webPublished": False,
              "sourceMigrated": False, "sourcePromoted": False, "automaticRollback": False}

    def event(stage):
        print("CLOUD_CUTOVER_EVENT " + json.dumps({"stage": stage}), flush=True)

    try:
        guard.host_guard(plan["hostGuard"])
        if action == "initialize":
            wplan = web_plan(plan, web)
            index_meta = web._index(wplan, wplan.old_index_sha256, wplan.old_index_bytes)
            report["siteIndexAdmission"] = {"ownerUID": index_meta.st_uid, "ownerGID": index_meta.st_gid,
                                           "mode": oct(stat.S_IMODE(index_meta.st_mode)),
                                           "bytes": index_meta.st_size, "sha256": wplan.old_index_sha256}
            require(not root.exists() and not root.is_symlink(), "CUTOVER_RELEASE_ALREADY_EXISTS")
            root.mkdir(mode=0o700)
            (root / "private-backup").mkdir(mode=0o700)
            report.update(status="CUTOVER_PRIVATE_RELEASE_CREATED", releaseDirectory=str(root))
        else:
            require(action == "apply" and root.resolve() == root and root.is_dir()
                    and root.stat().st_uid == 0 and stat.S_IMODE(root.stat().st_mode) == 0o700,
                    "CUTOVER_PRIVATE_RELEASE_NOT_OWNED")
            route_config = Path("/www/server/panel/vhost/nginx/lensflow.icu.conf")
            require(route_config.is_file() and not route_config.is_symlink()
                    and guard.digest(route_config) == plan["siteConfigSHA256"], "CUTOVER_OWN_SITE_ROUTE_CHANGED")
            raw = sys.stdin.buffer.readline(1025)
            require(raw and len(raw) <= 1024 and raw.endswith(b"\n"), "CUTOVER_PRIVATE_PACKET_INVALID")
            packet = json.loads(raw)
            require(isinstance(packet, dict) and set(packet) == {"phones"}, "CUTOVER_PRIVATE_PACKET_INVALID")
            env = environment(plan, packet["phones"])
            packet = raw = None
            wplan = web_plan(plan, web)
            stage = web.stage(wplan, root / "lensflow-cloud-web.tar")
            # Resolve static collisions before any source migration, not afterward.
            web._index(wplan, wplan.old_index_sha256, wplan.old_index_bytes)
            web._asset_destinations(wplan, observe_root_replacements=True)
            event("WEB_PRIVATE_STAGE_VERIFIED")
            switch_plan = {**plan["apiSwitch"], "environment": env}
            prepared = switch.prepare_override(switch_plan, guard)
            event("NEW_API_STATIC_CONFIGURATION_VERIFIED")
            outcome = live.prepare_and_migrate(plan["migration"], guard, pg, pg_runner, proof)
            merge_migration_receipt(report, outcome)
            require(outcome.get("sourceF3") is True and outcome.get("adminPrepared") is True
                    and outcome.get("oldApiQuiesced") is True, "CUTOVER_SOURCE_TRANSITION_NOT_VERIFIED")
            report.update(sourceMigrated=True, sourcePromoted=True)
            event("SOURCE_F3_AND_REAL_ADMINISTRATOR_PREPARED")
            switch_plan["liveReady"] = {"sourceF3": True, "administratorPrepared": True, "oldAPIQuiesced": True}
            api = switch.apply(switch_plan, guard, prepared)
            report["api"] = api
            require(api.get("status") == "CLOUD_API_SWITCH_VERIFIED", "CUTOVER_NEW_API_NOT_VERIFIED")
            report["apiDeployed"] = True
            event("NEW_API_RUNNING_ORIGINAL_SERVICES_VERIFIED")
            report["web"] = web.publish(wplan)
            report["webStage"] = stage
            report["webPublished"] = True
            report.update(public_http(plan))
            final_guard = copy.deepcopy(plan["hostGuard"])
            final_guard["containerIDs"]["api"] = api["apiContainerID"]
            final_guard["imageIDs"]["api"] = plan["imageID"]
            guard.host_guard(final_guard)
            report.update(status="CLOUD_API_AND_WEB_DEPLOYED" if report["publicIndexMatchesRelease"] else "CLOUD_DEPLOYED_PUBLIC_CDN_INDEX_NOT_VERIFIED",
                          originalServicesVerified=True, imageID=plan["imageID"], sourceSHA256=plan["sourceSHA256"],
                          webSourceSHA256=plan["webSourceSHA256"], authWindowExpiresAt=plan["expiresAt"],
                          priorSMS=1, maximumAdditionalSMS=5, maximumWechatPhoneExchanges=0)
            private_json_new(root / "cutover-result.json", report)
    except Exception as error:  # noqa: BLE001 - no private configuration/SQL/HTTP bodies exported.
        report["reason"] = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
        # Live module resumes old API only before an unchanged f2 transition;
        # once source f3 is attempted, it deliberately leaves forward recovery.
        if report.get("migration", {}).get("sourceMigrationAttempted"):
            report["recoveryRequired"] = "FORWARD_REPAIR_NO_AUTOMATIC_OLD_AUTH_ROLLBACK"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
    print("CLOUD_CUTOVER_RESULT " + json.dumps(report), flush=True)
