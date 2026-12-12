"""Local contracts only: no SSH, Docker daemon, provider, or customer data."""

import copy
import importlib.util
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('wechat_window_contract', ROOT / 'deploy/cloud-release/wechat_window_remote.py')
window = importlib.util.module_from_spec(spec)
spec.loader.exec_module(window)
switch_spec = importlib.util.spec_from_file_location('wechat_switch_contract', ROOT / 'deploy/cloud-release/api_switch.py')
switch = importlib.util.module_from_spec(switch_spec)
switch_spec.loader.exec_module(switch)


def plan():
    now = datetime.now(UTC)
    return {'releaseDirectory': 'cloud-wechat-window-01', 'nonce': 'a' * 16,
        'issuedAt': (now - timedelta(seconds=10)).isoformat(), 'expiresAt': (now + timedelta(hours=1)).isoformat(),
        'currentAPI': window.CURRENT, 'imageID': window.IMAGE, 'sourceSHA256': window.SOURCE,
        'pilotId': window.PILOT, 'owner': 'owned-project-only',
        'composeLayers': [{'path': path, 'sha256': 'a' * 64} for path in switch.LAYERS]
            + [{'path': window.LAST_LAYER, 'sha256': window.LAST_SHA}],
        'hostGuard': {'containerIDs': {'api': window.CURRENT, 'db': 'd' * 64, 'proxy': 'e' * 64},
                      'imageIDs': {'api': window.IMAGE}}, 'siteConfigSHA256': 'f' * 64}


def usage():
    return {'ok': True, 'quota': {kind: {'exists': True, 'used': used,
        'retainedUntil': '9999-01-01T00:00:00+00:00'}
        for kind, used in [('sms', 4), ('wechat-request', 2), ('wechat-phone', 0)]}}


def configs():
    old = {'services': {'api': {'image': window.IMAGE, 'environment': {
        'SMS_ENABLED': 'true', 'JWT_SECRET_KEY': 'private-synthetic-only',
        'SMS_ACCESS_KEY_SECRET': 'private-key-only',
        'STAGING_AUTH_PILOT_SMS_LIMIT': '5', 'STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT': '0'}},
        'db': {'volumes': ['preserved-own-volume:/data']}, 'proxy': {'ports': ['127.0.0.1:47115:80']}},
        'networks': {'existing-edge': {'external': True}}}
    delta = window.delta_for(plan(), 4)
    new = copy.deepcopy(old)
    new['services']['api']['environment'].update(delta['services']['api']['environment'])
    return old, new, delta


def metadata():
    rows = {}
    for service, cid in [('api', window.CURRENT), ('db', 'd' * 64), ('proxy', 'e' * 64)]:
        rows[service] = {'id': cid, 'name': service, 'service': service, 'project': window.PROJECT,
            'owner': 'owned-project-only', 'imageID': window.IMAGE if service == 'api' else service + '-preserved',
            'user': '10001:10001', 'memory': 768 * 1024**2, 'swap': 768 * 1024**2, 'cpu': 500000000,
            'pids': 128, 'ports': {}, 'mounts': [], 'logging': {'Type': 'json-file'},
            'security': {'privileged': False, 'readonlyRootfs': True},
            'networks': {'existing': {'NetworkID': 'n' * 64}},
            'composeFiles': ','.join([*switch.LAYERS, window.LAST_LAYER]),
            'state': 'running', 'running': True, 'health': 'healthy', 'oom': False, 'restarts': 0}
    return rows


def test_fixed_plan_is_import_safe_and_fresh():
    assert window.validate_plan(plan(), switch) > datetime.now(UTC)


@pytest.mark.parametrize('change', ['image', 'source', 'api', 'pilot', 'layer', 'last-sha', 'directory', 'nonce', 'expired', 'long', 'offset'])
def test_changed_or_expired_plan_fails_closed(change):
    value = plan()
    if change in ('image', 'source', 'api', 'pilot'):
        key = {'image': 'imageID', 'source': 'sourceSHA256', 'api': 'currentAPI', 'pilot': 'pilotId'}[change]
        value[key] = 'unreviewed'
    elif change == 'layer':
        value['composeLayers'][0]['path'] = '/other-project/docker-compose.yml'
    elif change == 'last-sha':
        value['composeLayers'][-1]['sha256'] = 'b' * 64
    elif change == 'directory':
        value['releaseDirectory'] = '../escape'
    elif change == 'nonce':
        value['nonce'] = 'bad nonce'
    elif change == 'expired':
        value['expiresAt'] = (datetime.now(UTC) - timedelta(seconds=1)).isoformat()
    elif change == 'long':
        value['expiresAt'] = (datetime.now(UTC) + timedelta(hours=5)).isoformat()
    else:
        value['issuedAt'] = '2026-11-13T10:00:00+08:00'
    with pytest.raises(RuntimeError):
        window.validate_plan(value, switch)


def test_exact_four_field_delta_keeps_sms_credentials_and_closes_remaining_budget():
    old, new, delta = configs()
    window.compare_config(old, new, delta)
    env = delta['services']['api']['environment']
    assert len(env) == 4 and env['STAGING_AUTH_PILOT_SMS_LIMIT'] == '4'
    assert new['services']['api']['environment']['SMS_ENABLED'] == 'true'
    assert new['services']['api']['environment']['SMS_ACCESS_KEY_SECRET'] == 'private-key-only'


@pytest.mark.parametrize('count', [0, 6, -1, True, '4', None])
def test_missing_or_invalid_sms_history_cannot_create_new_budget(count):
    with pytest.raises(RuntimeError, match='SMS_USAGE'):
        window.delta_for(plan(), count)


@pytest.mark.parametrize('change', ['jwt', 'secret', 'enable', 'db-volume', 'public-port', 'network', 'image'])
def test_full_compose_comparison_rejects_unapproved_changes(change):
    old, new, delta = configs()
    if change in ('jwt', 'secret', 'enable'):
        field = {'jwt': 'JWT_SECRET_KEY', 'secret': 'SMS_ACCESS_KEY_SECRET', 'enable': 'SMS_ENABLED'}[change]
        new['services']['api']['environment'][field] = 'changed'
    elif change == 'db-volume':
        new['services']['db']['volumes'] = []
    elif change == 'public-port':
        new['services']['proxy']['ports'] = ['0.0.0.0:47115:80']
    elif change == 'network':
        new['networks'] = {}
    else:
        new['services']['api']['image'] = 'unreviewed-api'
    with pytest.raises(RuntimeError, match='FOUR_ENVIRONMENT'):
        window.compare_config(old, new, delta)


def test_long_retained_existing_usage_and_zero_phone_history_are_admitted():
    value = usage()
    value['quota']['wechat-phone'] = {'exists': False, 'used': 0, 'retainedUntil': None}
    window.quota_contract(value, datetime.now(UTC) + timedelta(hours=1))


@pytest.mark.parametrize('change', ['missing-sms', 'expired', 'negative', 'bool', 'identity-over', 'identity-exhausted', 'phone-used', 'missing-not-zero'])
def test_unknown_reset_expired_or_exhausted_quota_stops(change):
    value = usage()
    if change == 'missing-sms':
        value['quota']['sms'] = {'exists': False, 'used': 0, 'retainedUntil': None}
    elif change == 'expired':
        value['quota']['sms']['retainedUntil'] = '2026-01-01T00:00:00+00:00'
    elif change == 'negative':
        value['quota']['wechat-request']['used'] = -1
    elif change == 'bool':
        value['quota']['wechat-request']['used'] = True
    elif change == 'identity-over':
        value['quota']['wechat-request']['used'] = 21
    elif change == 'identity-exhausted':
        value['quota']['wechat-request']['used'] = 20
    elif change == 'phone-used':
        value['quota']['wechat-phone']['used'] = 1
    else:
        value['quota']['wechat-request']['exists'] = False
    with pytest.raises(RuntimeError):
        window.quota_contract(value, datetime.now(UTC) + timedelta(hours=1))


def test_after_usage_can_increase_only_within_existing_wechat_limits():
    before = usage()
    after = copy.deepcopy(before)
    after['quota']['wechat-request']['used'] = 3
    after['quota']['wechat-phone']['used'] = 1
    window.quota_contract(after, datetime.now(UTC) + timedelta(hours=1), before=before)


@pytest.mark.parametrize('change', ['reset', 'sms-send', 'phone-over', 'retention'])
def test_post_switch_quota_reset_or_sms_attempt_is_not_success(change):
    before = usage()
    after = copy.deepcopy(before)
    if change == 'reset':
        after['quota']['wechat-request']['used'] = 0
    elif change == 'sms-send':
        after['quota']['sms']['used'] += 1
    elif change == 'phone-over':
        after['quota']['wechat-phone']['used'] = 2
    else:
        after['quota']['sms']['retainedUntil'] = '9998-01-01T00:00:00+00:00'
    with pytest.raises(RuntimeError):
        window.quota_contract(after, datetime.now(UTC) + timedelta(hours=1), before=before)


def test_runtime_command_never_contains_private_values_or_single_phone_hashes():
    captured = []
    def run(args, **kwargs):
        captured.append(args)
        return json.dumps(usage())
    private = {'SMS_ACCESS_KEY_SECRET': 'synthetic-secret-value', 'STAGING_AUTH_PILOT_PHONES': '+8613800001001'}
    actual = window.runtime(SimpleNamespace(DOCKER=['docker'], run=run), window.CURRENT, private)
    assert actual == usage()
    code = captured[0][-1]
    compile(code, 'runtime-project-readonly', 'exec')
    assert 'synthetic-secret-value' not in code and '+8613800001001' not in code
    assert 'SET TRANSACTION READ ONLY' in code and 'statement_timeout' in code
    assert 'SMS_ACCESS_KEY_SECRET' in code  # Key name, never the secret value.


def test_container_recreate_preserves_every_resource_and_private_binding():
    before = metadata()
    after = copy.deepcopy(before)
    after['api']['id'] = 'f' * 64
    delta = Path('/opt/lensflow-staging-v3/releases/cloud-wechat-window-01/compose.wechat-window.json')
    after['api']['composeFiles'] += ',' + str(delta)
    window.compare_containers(before, after, plan(), delta)


@pytest.mark.parametrize('change', ['db', 'proxy', 'owner', 'mounts', 'network', 'cpu', 'health', 'restarts', 'same-api', 'compose'])
def test_unknown_container_or_boundary_change_cannot_pass(change):
    before = metadata()
    after = copy.deepcopy(before)
    after['api']['id'] = 'f' * 64
    delta = Path('/opt/lensflow-staging-v3/releases/cloud-wechat-window-01/compose.wechat-window.json')
    after['api']['composeFiles'] += ',' + str(delta)
    if change in ('db', 'proxy'):
        after[change]['id'] = 'unknown'
    elif change == 'network':
        after['api']['networks']['existing']['NetworkID'] = 'different'
    elif change == 'same-api':
        after['api']['id'] = before['api']['id']
    elif change == 'compose':
        after['api']['composeFiles'] = '/other-project.yml'
    else:
        key = {'health': 'health', 'restarts': 'restarts'}.get(change, change)
        after['api'][key] = {'mounts': ['unknown'], 'health': 'unhealthy', 'restarts': 1,
                             'cpu': 1000000000, 'owner': 'unknown'}[change]
    with pytest.raises(RuntimeError):
        window.compare_containers(before, after, plan(), delta)


def test_unknown_resources_are_never_stopped():
    calls = []
    row = metadata()['api']
    row['id'] = 'f' * 64
    row['owner'] = 'unknown'
    def run(args, **kwargs):
        calls.append(args)
        return row['id']
    fake_switch = SimpleNamespace(_selected=lambda *_: row)
    assert window.stop_owned_new(SimpleNamespace(DOCKER=['docker'], run=run), fake_switch, plan(), Path('/owned/new.json')) is False
    assert all('stop' not in command and 'rm' not in command for command in calls)


@pytest.mark.parametrize('ids', [window.CURRENT, window.CURRENT + '\n' + 'f' * 64 + '\n' + 'e' * 64, ''])
def test_zero_or_multiple_new_stoploss_candidates_are_not_inspected(ids):
    calls = []
    def run(args, **kwargs):
        calls.append(args)
        return ids
    def denied(*_):
        raise AssertionError('ambiguous candidate must not be inspected')
    assert window.stop_owned_new(SimpleNamespace(DOCKER=['docker'], run=run),
        SimpleNamespace(_selected=denied), plan(), Path('/owned/new.json')) is False
    assert len(calls) == 1 and 'ps' in calls[0]


def test_single_owned_new_candidate_stoploss_is_bounded_to_one_projection_and_stop():
    calls, projected = [], []
    row = metadata()['api']
    row['id'] = 'f' * 64
    delta = Path('/owned/new.json')
    row['composeFiles'] += ',' + str(delta)
    def run(args, **kwargs):
        calls.append((args, kwargs))
        return window.CURRENT + '\n' + row['id'] if 'ps' in args else ''
    def selected(guard, cid):
        projected.append(cid)
        return row
    assert window.stop_owned_new(SimpleNamespace(DOCKER=['docker'], run=run),
        SimpleNamespace(_selected=selected), plan(), delta) is True
    assert projected == [row['id']] and len(calls) == 2
    assert calls[-1] == (['docker', 'stop', '--time', '20', row['id']], {'timeout': 25})


def test_health_only_reads_approved_public_endpoints(monkeypatch):
    visited = []
    class Response:
        def __init__(self, status):
            self.status = status
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return None
    def open_request(request, timeout):
        visited.append((request.full_url, request.get_method(), timeout))
        return Response(401 if request.full_url.endswith('/auth/me') else 200)
    monkeypatch.setattr(window.urllib.request, 'build_opener', lambda *_: SimpleNamespace(open=open_request))
    window.health()
    assert len(visited) == 8
    assert [url for url, _, _ in visited if url.endswith('/companies')] == [
        'http://127.0.0.1:47115/api/v1/companies', 'https://lensflow.icu/api/v1/companies']
    assert all(method == 'GET' and timeout == 8 for _, method, timeout in visited)


def test_host_gate_failure_returns_sanitized_failure_without_writes(monkeypatch, capsys):
    monkeypatch.setattr(window.signal, 'signal', lambda *_: None)
    alarms = []
    monkeypatch.setattr(window.signal, 'alarm', lambda value: alarms.append(value), raising=False)
    monkeypatch.setattr(window.signal, 'SIGALRM', 14, raising=False)
    monkeypatch.setattr(window.os, 'umask', lambda *_: None)
    def denied(*_):
        raise RuntimeError('PROTECTED_ORIGINAL_SERVICE_CHANGED')
    fake_switch = SimpleNamespace(LAYERS=switch.LAYERS, _host_services=denied)
    window.main(plan(), SimpleNamespace(), fake_switch)
    output = capsys.readouterr().out
    report = json.loads(output.split('CLOUD_WECHAT_WINDOW_RESULT ')[1])
    assert report['status'] == 'NOT_VERIFIED' and report['apiRecreateAttempted'] is False
    assert report['providerCallsByOperator'] == 0 and report['reason'] == 'PROTECTED_ORIGINAL_SERVICE_CHANGED'
    assert alarms == [540, 0]
