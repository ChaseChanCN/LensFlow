"""Bounded responsive/keyboard supplement to actual A-F path run 04."""
import base64
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts/roadshow'))
from platform_review import PrivatePage
from verify_browser import http

CONTROL = ROOT / '.agentwork/roadshow/ux-r1-20261103-04/control.json'
OUT = Path(__file__).resolve().parent / 'after-isolated-04'


def main():
    state = json.loads(CONTROL.read_text())
    assert state['ready'] and state['environment'] == 'ISOLATED_TEST_ONLY'
    api, web = state['api'], state['web']
    assert api.startswith('http://127.0.0.1:') and web == 'http://127.0.0.1:5192'
    original = json.loads((OUT / 'result.json').read_text(encoding='utf-8'))
    assert len(original['checks']) == 9 and not original['alerts']
    challenge = http(api + '/api/v1/auth/sms/codes', 'POST', {'phone': '+8613800138991', 'purpose': 'login'})
    private = json.loads(CONTROL.read_text())['codes']['+8613800138991']
    result = http(api + '/api/v1/business/login', 'POST', {'phone': '+8613800138991', 'challenge_id': challenge['challenge_id'], 'code': private['code']})
    token = result['access_token']
    user = http(api + '/api/v1/auth/me', token=token)
    page = PrivatePage()
    report = {'environment': 'LOCAL_ISOLATED_REAL_API', 'smsTransport': 'MOCK', 'realProviderCalls': 0,
              'priorPathRun': 'result.json', 'pathChecksCompleted': original['checks'], 'captures': [], 'status': 'NOT_VERIFIED'}
    try:
        page.navigate(web + '/login')
        page.wait('!!document.querySelector("input[name=phone]")')
        page.js('localStorage.setItem("access_token",' + json.dumps(token) + ');localStorage.setItem("user",' + json.dumps(json.dumps(user)) + ')')
        page.navigate(web + '/dashboard')
        page.wait('!!document.querySelector(".r1-dashboard")')
        for width in (1440, 390):
            page.call('Emulation.setDeviceMetricsOverride', {'width': width, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
            for theme in ('light', 'dark'):
                page.js('document.querySelector(' + json.dumps('button[aria-label="切换' + ('浅色' if theme == 'light' else '深色') + '模式"]') + ')?.click()')
                page.wait('document.querySelector(".lf-material").dataset.theme===' + json.dumps(theme))
                time.sleep(.25)
                layout = page.js('({width:innerWidth,scrollWidth:document.documentElement.scrollWidth,theme:document.querySelector(".lf-material").dataset.theme})')
                assert layout['scrollWidth'] <= width + 1
                data = page.call('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True})
                name = f'13-live-admin-dashboard-{width}-{theme}.png'
                (OUT / name).write_bytes(base64.b64decode(data['data']))
                report['captures'].append({'file': name, **layout})
        page.js('document.querySelector(".workspace-nav-group summary").focus()')
        for kind in ('keyDown', 'keyUp'):
            page.call('Input.dispatchKeyEvent', {'type': kind, 'key': 'Enter', 'code': 'Enter', 'windowsVirtualKeyCode': 13})
        page.wait('document.querySelector(".workspace-nav-group").open')
        for kind in ('keyDown', 'keyUp'):
            page.call('Input.dispatchKeyEvent', {'type': kind, 'key': 'Tab', 'code': 'Tab', 'windowsVirtualKeyCode': 9})
        assert page.js('document.activeElement.tagName==="A"')
        for kind in ('keyDown', 'keyUp'):
            page.call('Input.dispatchKeyEvent', {'type': kind, 'key': 'Escape', 'code': 'Escape', 'windowsVirtualKeyCode': 27})
        page.wait('!document.querySelector(".workspace-nav-group").open&&document.activeElement.tagName==="SUMMARY"')
        assert not page.exceptions
        report.update(status='BROWSER_VERIFIED_ISOLATED_REAL_API', keyboard='Enter opens group; Tab reaches link; Escape closes and restores summary focus', uncaughtExceptions=page.exceptions)
    finally:
        page.close()
        http(api + '/api/v1/auth/logout', 'POST', {}, token)
        (OUT / 'supplement.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'status': report['status'], 'pathChecks': len(report['pathChecksCompleted']), 'captures': len(report['captures'])}))


if __name__ == '__main__':
    main()
