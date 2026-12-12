"""One reviewed existing-image WeChat window; import performs no host I/O.

No provider request, migration, image operation, user write or old-file rewrite.
Full Compose/configuration values stay inside the remote process.
"""

import copy
import hashlib
import json
import os
import re
import signal
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path('/opt/lensflow-staging-v3')
PROJECT = 'lensflow_s1_de6826c95049bd23'
IMAGE = 'sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0'
SOURCE = '0727129dfe1b0f6d3e44506bc23aa4ccf4aec56b0c7af0b9065ff15fdd493d93'
CURRENT = '71d24a2bd1af68c96678ab931060419e85d1d23a9a93de5b311dae6835bc6757'
PILOT = 'cloudrelease-5d741b0580506080'
LAST_LAYER = str(ROOT / 'releases/cloud-0727129dfe1b-5d741b05/compose.cloud-auth-5d741b0580506080.json')
LAST_SHA = 'd70ce4e818ec267be89d6b3af8dba9429633e4ebbf3fb89cd076ff0bbaab50d8'
REVISION = 'f3c4a7b9d10e'
KINDS = ('sms', 'wechat-request', 'wechat-phone')


def require(value, code):
    if not value:
        raise RuntimeError(code)


def utc(raw):
    value = datetime.fromisoformat(raw)
    require(value.utcoffset() == timedelta(0), 'WECHAT_ABSOLUTE_UTC_REQUIRED')
    return value


def validate_plan(plan, switch, now=None):
    now = datetime.now(UTC) if now is None else now
    start, end = utc(plan['issuedAt']), utc(plan['expiresAt'])
    require(start <= now < end - timedelta(seconds=630)
            and timedelta(0) < end - start <= timedelta(hours=4), 'WECHAT_FRESH_WINDOW_REQUIRED')
    require(plan['releaseDirectory'] == 'cloud-wechat-window-01'
            and re.fullmatch(r'[a-f0-9]{16}', plan['nonce']), 'WECHAT_NEW_RELEASE_SCOPE_REQUIRED')
    require(plan['sourceSHA256'] == SOURCE and plan['imageID'] == IMAGE
            and plan['currentAPI'] == CURRENT and plan['pilotId'] == PILOT,
            'WECHAT_FROZEN_IDENTITY_CHANGED')
    rows = plan['composeLayers']
    require([row['path'] for row in rows] == [*switch.LAYERS, LAST_LAYER]
            and rows[-1]['sha256'] == LAST_SHA
            and all(re.fullmatch(r'[a-f0-9]{64}', row['sha256']) for row in rows),
            'WECHAT_SEVEN_LAYER_LINEAGE_REQUIRED')
    require(plan['hostGuard']['containerIDs']['api'] == CURRENT
            and plan['hostGuard']['imageIDs']['api'] == IMAGE, 'WECHAT_CURRENT_API_CHANGED')
    return end


def delta_for(plan, sms_used):
    require(type(sms_used) is int and 1 <= sms_used <= 5, 'WECHAT_EXISTING_SMS_USAGE_REQUIRED')
    return {'services': {'api': {'environment': {
        'STAGING_AUTH_PILOT_STARTED_AT': plan['issuedAt'],
        'STAGING_AUTH_PILOT_EXPIRES_AT': plan['expiresAt'],
        'STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT': '1',
        # The counter is never reset. Setting its limit to its already-reserved
        # count prevents ANY new SMS reservation while retaining valid secrets.
        'STAGING_AUTH_PILOT_SMS_LIMIT': str(sms_used),
    }}}}


def compare_config(old, new, delta):
    require(set(old['services']) == {'api', 'db', 'proxy'}, 'WECHAT_SERVICE_SET_CHANGED')
    expected = copy.deepcopy(old)
    expected['services']['api']['environment'].update(delta['services']['api']['environment'])
    require(expected == new, 'WECHAT_ONLY_FOUR_ENVIRONMENT_FIELDS_ALLOWED')


def environment_contract(env, plan, *, renewed=False, sms_used=None):
    require(env['STAGING_AUTH_PILOT_ID'] == PILOT
            and env['LENSFLOW_SOURCE_SHA256'] == SOURCE
            and env['STAGING_AUTH_SOURCE_SHA256'] == SOURCE
            and env['AUTH_DUAL_CUSTOMER_SOURCE_SHA256'] == SOURCE
            and env['AUTH_DUAL_CUSTOMER_USER_IDS'] == '5'
            and env['STAGING_AUTH_CLOUD_RELEASE_ADMIN_USER_IDS'] == '5'
            and env['STAGING_AUTH_CLOUD_RELEASE_ENABLED'] == 'true'
            and env['STAGING_AUTH_PILOT_WECHAT_REQUEST_LIMIT'] == '20'
            and env['STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT'] == ('1' if renewed else '0')
            and env['STAGING_AUTH_PILOT_SMS_LIMIT'] == (str(sms_used) if renewed else '5'),
            'WECHAT_EXISTING_AUTH_CONTRACT_CHANGED')
    if renewed:
        require(env['STAGING_AUTH_PILOT_STARTED_AT'] == plan['issuedAt']
                and env['STAGING_AUTH_PILOT_EXPIRES_AT'] == plan['expiresAt'], 'WECHAT_WINDOW_DELTA_CHANGED')
    else:
        require(utc(env['STAGING_AUTH_PILOT_EXPIRES_AT']) <= datetime.now(UTC),
                'WECHAT_PREVIOUS_WINDOW_MUST_BE_CLOSED')


def quota_contract(info, end, *, before=None):
    require(set(info) == {'ok', 'quota'} and info['ok'] is True and set(info['quota']) == set(KINDS),
            'WECHAT_RUNTIME_PROJECTION_INCOMPLETE')
    limits = {'sms': 5 if before is None else before['quota']['sms']['used'],
              'wechat-request': 20, 'wechat-phone': 0 if before is None else 1}
    for kind in KINDS:
        row = info['quota'][kind]
        used = row['used']
        require(type(used) is int and 0 <= used <= limits[kind], 'WECHAT_QUOTA_OUTSIDE_BOUNDARY')
        if kind == 'sms':
            require(1 <= used <= 5 and row['exists'] is True, 'WECHAT_EXISTING_SMS_USAGE_REQUIRED')
        require(row['exists'] is True or (used == 0 and row['retainedUntil'] is None),
                'WECHAT_MISSING_COUNTER_NOT_ZERO')
        if row['exists']:
            require(row['retainedUntil'] is not None and utc(row['retainedUntil']) > end
                    and utc(row['retainedUntil']) == datetime(9999, 1, 1, tzinfo=UTC),
                    'WECHAT_QUOTA_RETENTION_TOO_SHORT')
        if before is None and kind == 'wechat-request':
            require(used < 20, 'WECHAT_IDENTITY_BUDGET_EXHAUSTED')
        if before is not None:
            previous = before['quota'][kind]
            require(used >= previous['used'] and (not previous['exists'] or row['exists']),
                    'WECHAT_CUMULATIVE_QUOTA_RESET')
            if previous['exists']:
                require(row['retainedUntil'] == previous['retainedUntil'], 'WECHAT_QUOTA_RETENTION_CHANGED')
            if kind == 'sms':
                require(used == previous['used'], 'WECHAT_SMS_RESERVATION_NOT_AUTHORIZED')


def runtime(guard, cid, env):
    # A single hash over the entire secret-bearing environment has sufficient
    # entropy; individual phone/allowlist hashes are never returned or logged.
    keys = sorted(env)
    require(all(isinstance(env[key], str) for key in keys), 'WECHAT_COMPOSE_ENVIRONMENT_INVALID')
    digest = hashlib.sha256(json.dumps(env, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    code = r'''
import hashlib,hmac,json,logging,os
logging.disable(logging.CRITICAL)
from sqlalchemy import text
from app.core.config import settings as s
from app.core.database import SessionLocal
from app.models.sms_auth import SmsRateBucket
from app.models.wechat_auth import WechatRateBucket
KEYS=__KEYS__
expected=__DIGEST__
actual={k:os.environ.get(k) for k in KEYS}
assert hashlib.sha256(json.dumps(actual,sort_keys=True,separators=(',',':')).encode()).hexdigest()==expected
assert s.staging_auth_pilot_id==__PILOT__
result={'ok':True,'quota':{}}
with SessionLocal() as db:
 db.execute(text('SET TRANSACTION READ ONLY'))
 db.execute(text("SET LOCAL statement_timeout='5s'"))
 for kind,model,pepper in [('sms',SmsRateBucket,s.sms_code_pepper),('wechat-request',WechatRateBucket,s.wechat_auth_pepper),('wechat-phone',WechatRateBucket,s.wechat_auth_pepper)]:
  key=hmac.new(pepper.encode(),('pilot'+chr(0)+s.staging_auth_pilot_id+chr(0)+kind).encode(),hashlib.sha256).hexdigest()
  row=db.get(model,key)
  result['quota'][kind]={'exists':row is not None,'used':row.count if row else 0,'retainedUntil':row.expires_at.isoformat()+'+00:00' if row else None}
print(json.dumps(result))
'''.replace('__KEYS__', repr(keys)).replace('__DIGEST__', repr(digest)).replace('__PILOT__', repr(PILOT))
    value = json.loads(guard.run(guard.DOCKER + ['exec', cid, 'python', '-c', code], timeout=20))
    return value


def compose(guard, plan, args, delta=None):
    command = ['compose', '--project-name', PROJECT, '--env-file', str(ROOT / '.env')]
    for row in plan['composeLayers']:
        command += ['-f', row['path']]
    if delta is not None:
        command += ['-f', str(delta)]
    return guard.run(guard.DOCKER + command + args, timeout=120)


def containers(guard, switch, plan, api_id=None):
    ids = dict(plan['hostGuard']['containerIDs'])
    if api_id:
        ids['api'] = api_id
    actual = set(guard.run(guard.DOCKER + ['ps', '-aq', '--no-trunc']).splitlines())
    require(actual == set(ids.values()), 'WECHAT_UNKNOWN_CONTAINER_RESOURCE')
    return {service: switch._selected(guard, cid) for service, cid in ids.items()}


def compare_containers(before, after, plan, delta):
    for service in ('db', 'proxy'):
        require(before[service] == after[service], 'WECHAT_PRESERVED_CONTAINER_CHANGED')
    old, new = before['api'], after['api']
    require(new['id'] != old['id'] and new['state'] == 'running' and new['running'] is True
            and new['health'] == 'healthy' and new['oom'] is False and new['restarts'] == 0,
            'WECHAT_NEW_API_NOT_HEALTHY')
    for key in ('name', 'service', 'project', 'owner', 'imageID', 'user', 'memory', 'swap', 'cpu', 'pids',
                'ports', 'mounts', 'logging', 'security', 'networks'):
        require(new[key] == old[key], 'WECHAT_API_BOUNDARY_CHANGED')
    require(new['composeFiles'].split(',') == [row['path'] for row in plan['composeLayers']] + [str(delta)],
            'WECHAT_COMPOSE_LINEAGE_CHANGED')


def write_new(path, value):
    with path.open('x', encoding='utf-8') as stream:
        os.fchmod(stream.fileno(), 0o600)
        json.dump(value, stream, indent=2)


def health():
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    for base in ('http://127.0.0.1:47115', 'https://lensflow.icu'):
        for route, expected in (('/health', 200), ('/ready', 200), ('/api/v1/auth/me', 401),
                                ('/api/v1/companies', 200)):
            request = urllib.request.Request(base + route, headers={'Cache-Control': 'no-cache'})
            try:
                with opener.open(request, timeout=8) as response:
                    status = response.status
            except urllib.error.HTTPError as error:
                status = error.code
                error.close()
            require(status == expected, 'WECHAT_PUBLIC_OR_LOOPBACK_HEALTH_FAILED')


def stop_owned_new(guard, switch, plan, delta):
    ids = guard.run(guard.DOCKER + ['ps', '-aq', '--no-trunc', '--filter',
        'label=com.docker.compose.project=' + PROJECT, '--filter', 'label=com.docker.compose.service=api']).splitlines()
    candidates = [cid for cid in ids if cid != CURRENT]
    # One inventory (15s), at most one projection (15s), one stop (25s).
    # Ambiguous ownership never turns into an unbounded inspect/stop loop.
    if len(candidates) != 1:
        return False
    cid = candidates[0]
    row = switch._selected(guard, cid)
    if (row['imageID'] == IMAGE and row['project'] == PROJECT
            and row['owner'] == plan['owner']
            and row['composeFiles'].split(',') == [r['path'] for r in plan['composeLayers']] + [str(delta)]):
        guard.run(guard.DOCKER + ['stop', '--time', '20', cid], timeout=25)
        return True
    return False


def main(plan, guard, switch):
    os.umask(0o077)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(RuntimeError('WECHAT_WINDOW_DEADLINE')))
    # Reserve up to 55s for bounded ownership-aware stoploss within 600s.
    signal.alarm(540)
    report = {'status': 'NOT_VERIFIED', 'nonce': plan.get('nonce'),
              'providerCallsByOperator': 0, 'migrationExecuted': False,
              'imageChanged': False, 'quotaReset': False, 'automaticRollback': False}
    attempted = False
    delta = ROOT / 'releases' / 'cloud-wechat-window-01' / 'compose.wechat-window.json'
    try:
        end = validate_plan(plan, switch)
        switch._host_services(plan, guard)
        before = containers(guard, switch, plan)
        for service, row in before.items():
            require(row['imageID'] == plan['hostGuard']['imageIDs'][service]
                    and row['project'] == PROJECT and row['owner'] == plan['owner'], 'WECHAT_PROJECT_IDENTITY_CHANGED')
            switch._preserved_running(row, service)
        require(before['api']['composeFiles'].split(',') == [row['path'] for row in plan['composeLayers']],
                'WECHAT_RUNTIME_COMPOSE_LINEAGE_CHANGED')
        hashes = {}
        for row in plan['composeLayers']:
            switch._private_file(row['path'])
            require(guard.digest(Path(row['path'])) == row['sha256'], 'WECHAT_PRESERVED_LAYER_CHANGED')
            hashes[row['path']] = row['sha256']
        switch._private_file(ROOT / '.env')
        hashes[str(ROOT / '.env')] = guard.digest(ROOT / '.env')
        route = Path('/www/server/panel/vhost/nginx/lensflow.icu.conf')
        require(guard.digest(route) == plan['siteConfigSHA256'], 'WECHAT_OWN_SITE_ROUTE_CHANGED')
        switch._image(guard)
        revision = guard.run(guard.DOCKER + ['exec', plan['hostGuard']['containerIDs']['db'], 'psql', '-X', '-q', '-w',
            '-U', PROJECT + '_app', '-d', PROJECT + '_app', '-At', '--set', 'ON_ERROR_STOP=1', '-c',
            "BEGIN READ ONLY;SET LOCAL statement_timeout='5s';SELECT version_num FROM alembic_version;COMMIT;"])
        require(revision == REVISION, 'WECHAT_DATABASE_REVISION_CHANGED')
        memory = re.search(r'^MemAvailable:\s+(\d+) kB$', Path('/proc/meminfo').read_text(), re.MULTILINE)
        disk = os.statvfs(ROOT)
        require(memory and int(memory[1]) * 1024 >= 2 * 1024**3
                and disk.f_bavail * disk.f_frsize >= 10 * 1024**3, 'WECHAT_RESOURCE_ADMISSION_FAILED')
        health()
        old = json.loads(compose(guard, plan, ['config', '--format', 'json']))
        old_env = old['services']['api']['environment']
        require(old['services']['api']['image'] == IMAGE, 'WECHAT_COMPOSE_IMAGE_CHANGED')
        environment_contract(old_env, plan)
        usage = runtime(guard, CURRENT, old_env)
        quota_contract(usage, end)
        changes = delta_for(plan, usage['quota']['sms']['used'])
        parent = delta.parent.parent
        require(parent.resolve() == parent and parent.is_dir() and parent.stat().st_uid == 0,
                'WECHAT_RELEASE_PARENT_UNTRUSTED')
        require(not delta.parent.exists() and not delta.parent.is_symlink(), 'WECHAT_RELEASE_DIRECTORY_CONFLICT')
        delta.parent.mkdir(mode=0o700)
        write_new(delta, changes)
        new = json.loads(compose(guard, plan, ['config', '--format', 'json'], delta))
        compare_config(old, new, changes)
        new_env = new['services']['api']['environment']
        environment_contract(new_env, plan, renewed=True, sms_used=usage['quota']['sms']['used'])
        switch._static_validation({**plan, 'deltaPath': str(delta)}, guard, new_env)
        # Recheck all admission and quota immediately before the sole recreate.
        validate_plan(plan, switch)
        switch._host_services(plan, guard)
        require(containers(guard, switch, plan) == before, 'WECHAT_CONTAINER_CHANGED_DURING_VALIDATION')
        require(runtime(guard, CURRENT, old_env) == usage, 'WECHAT_QUOTA_CHANGED_BEFORE_SWITCH')
        attempted = True
        compose(guard, plan, ['up', '-d', '--no-deps', '--pull', 'never', 'api'], delta)
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            cid = compose(guard, plan, ['ps', '-q', 'api'], delta)
            if re.fullmatch(r'[a-f0-9]{64}', cid):
                row = switch._selected(guard, cid)
                if row['state'] == 'running' and row['health'] == 'healthy' and row['oom'] is False:
                    break
            time.sleep(2)
        else:
            raise RuntimeError('WECHAT_RENEWED_API_HEALTH_TIMEOUT')
        guard.run(guard.DOCKER + ['exec', before['proxy']['id'], 'nginx', '-t'])
        guard.run(guard.DOCKER + ['exec', before['proxy']['id'], 'nginx', '-s', 'reload'])
        switch._wait_proxy_healthy(guard, before['proxy']['id'], before['proxy'])
        after = containers(guard, switch, plan, cid)
        compare_containers(before, after, plan, delta)
        current = runtime(guard, cid, new_env)
        quota_contract(current, end, before=usage)
        require(all(guard.digest(Path(path)) == digest for path, digest in hashes.items()), 'WECHAT_OLD_CONFIG_CHANGED')
        require(guard.digest(route) == plan['siteConfigSHA256'], 'WECHAT_OWN_SITE_ROUTE_CHANGED')
        switch._host_services(plan, guard)
        health()
        report.update(status='WECHAT_ONLY_WINDOW_VERIFIED', apiContainerID=cid, imageID=IMAGE, sourceSHA256=SOURCE,
            pilotId=PILOT, expiresAt=plan['expiresAt'], smsAdditionalBudget=0, wechatPhoneBudget=1,
            beforeUsed={kind: usage['quota'][kind]['used'] for kind in KINDS},
            afterUsed={kind: current['quota'][kind]['used'] for kind in KINDS},
            limits={'sms':usage['quota']['sms']['used'], 'wechat-request':20, 'wechat-phone':1},
            originalServicesVerified=True, apiRecreated=True,
            containers={name:{key:row[key] for key in ('id','imageID','state','health','oom','restarts','memory','cpu','pids')}
                        for name,row in after.items()})
        write_new(delta.with_name('result.json'), report)
    except Exception as error:  # noqa: BLE001 - no third-party text/Env/credentials escape.
        report['status'] = 'NOT_VERIFIED'
        report['reason'] = str(error) if type(error) is RuntimeError and re.fullmatch(r'[A-Z0-9_]+', str(error)) else type(error).__name__
        report['apiRecreateAttempted'] = attempted
        if attempted:
            try:
                report['ownedNewApiStopped'] = stop_owned_new(guard, switch, plan, delta)
            except Exception:  # noqa: BLE001 - ownership uncertainty prohibits further mutation.
                report['ownedNewApiStopped'] = False
                report['stoplossOwnershipNotConfirmed'] = True
    finally:
        signal.alarm(0)
    print('CLOUD_WECHAT_WINDOW_RESULT ' + json.dumps(report), flush=True)
