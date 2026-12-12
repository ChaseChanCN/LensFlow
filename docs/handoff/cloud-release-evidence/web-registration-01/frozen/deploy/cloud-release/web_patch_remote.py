"""Static-only own-site patch; existing API/PG/configuration stay unchanged."""

import json
import os
import re
import signal
import stat
from datetime import UTC, datetime


def main(plan, action, guard, web, shared):
    os.umask(0o077)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(RuntimeError('WEB_PATCH_DEADLINE')))
    signal.alarm(300)
    report = {'status':'NOT_VERIFIED','webPublished':False,'apiChanged':False,'databaseChanged':False,
              'authConfigurationChanged':False,'providerCalls':0,'automaticRollback':False}
    root = shared.release_root(plan)
    try:
        shared.require(datetime.now(UTC) < datetime.fromisoformat(plan['expiresAt']), 'WEB_PATCH_WINDOW_EXPIRED')
        guard.host_guard(plan['hostGuard'])
        wplan = shared.web_plan(plan,web)
        web._index(wplan,wplan.old_index_sha256,wplan.old_index_bytes)
        if action == 'initialize':
            shared.require(not root.exists() and not root.is_symlink(),'WEB_PATCH_DIRECTORY_EXISTS')
            root.mkdir(mode=0o700)
            report.update(status='CUTOVER_PRIVATE_RELEASE_CREATED',releaseDirectory=str(root))
        else:
            shared.require(action=='apply' and root.resolve()==root and root.stat().st_uid==0
                           and stat.S_IMODE(root.stat().st_mode)==0o700,'WEB_PATCH_RELEASE_CHANGED')
            from pathlib import Path
            shared.require(guard.digest(Path('/www/server/panel/vhost/nginx/lensflow.icu.conf'))==plan['siteConfigSHA256'],
                           'WEB_PATCH_OWN_SITE_ROUTE_CHANGED')
            report['stage']=web.stage(wplan,root/'lensflow-cloud-web.tar')
            report['web']=web.publish(wplan)
            report['webPublished']=True
            report.update(shared.public_http(plan))
            guard.host_guard(plan['hostGuard'])
            report.update(status='WEB_REGISTRATION_PATCH_DEPLOYED' if report['publicIndexMatchesRelease'] else
                          'WEB_PATCH_DEPLOYED_PUBLIC_CDN_NOT_VERIFIED',originalServicesVerified=True,
                          webSourceSHA256=plan['webSourceSHA256'],apiImageID=plan['imageID'])
            shared.private_json_new(root/'web-patch-result.json',report)
    except Exception as error:  # noqa: BLE001 - do not export private subprocess/config details.
        report['reason']=str(error) if type(error) is RuntimeError and re.fullmatch(r'[A-Z0-9_]+',str(error)) else type(error).__name__
    finally:
        signal.alarm(0)
    print('CLOUD_CUTOVER_RESULT '+json.dumps(report),flush=True)
