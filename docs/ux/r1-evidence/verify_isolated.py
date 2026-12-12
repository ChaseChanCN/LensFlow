"""R1 actual Edge + real isolated FastAPI/SQLite. All accounts are synthetic.

Only connects to the owned loopback harness. No cloud writes or real providers.
Private tokens/OTP/password are read in memory and never written to evidence.
"""
import base64
import json
import sqlite3
import sys
import time
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts/roadshow'))
from platform_review import PrivatePage
from verify_browser import http

CONTROL = ROOT / '.agentwork/roadshow/ux-r1-20261103-04/control.json'
OUT = Path(__file__).resolve().parent / 'after-isolated-04'
OUT.mkdir(exist_ok=True)


def main():
    state = json.loads(CONTROL.read_text())
    assert state['ready'] and state['environment'] == 'ISOLATED_TEST_ONLY'
    api, web = state['api'], state['web']
    assert api.startswith('http://127.0.0.1:') and web == 'http://127.0.0.1:5192'
    page = PrivatePage()
    report = {'environment': 'LOCAL_ISOLATED_REAL_API', 'smsTransport': 'MOCK',
              'realProviderCalls': 0, 'remoteWrites': 0, 'checks': [], 'captures': [], 'status': 'NOT_VERIFIED'}
    tokens = []

    def check(label):
        report['checks'].append(label)
        print(json.dumps({'check': label}), flush=True)

    def request(path, method='GET', body=None, token=None):
        return http(api + '/api/v1' + path, method, body, token)

    def restore(token, user, path):
        page.js('localStorage.removeItem("access_token");localStorage.removeItem("user")')
        if token:
            page.js('localStorage.setItem("access_token",' + json.dumps(token) + ');localStorage.setItem("user",' + json.dumps(json.dumps(user)) + ')')
        page.navigate(web + path)

    def link(text):
        quoted = json.dumps(text)
        page.wait(f'[...document.querySelectorAll("main a")].some(e=>e.textContent.includes({quoted}))')
        page.js(f'[...document.querySelectorAll("main a")].find(e=>e.textContent.includes({quoted})).click()')

    def capture(name):
        page.wait('!document.querySelector("input[type=password],input[name=sms-code]")')
        time.sleep(.2)
        layout = page.js('({width:innerWidth,scrollWidth:document.documentElement.scrollWidth,theme:document.querySelector(".lf-material")?.dataset.theme})')
        assert layout['scrollWidth'] <= layout['width'] + 1, 'Horizontal overflow'
        data = page.call('Page.captureScreenshot', {'format': 'png', 'captureBeyondViewport': True})
        (OUT / (name + '.png')).write_bytes(base64.b64decode(data['data']))
        report['captures'].append({'file': name + '.png', 'path': page.js('location.pathname+location.search'), **layout})

    def join(phone, name, company):
        challenge = request('/auth/sms/codes', 'POST', {'phone': phone, 'purpose': 'register'})
        secret = json.loads(CONTROL.read_text())['codes'][phone]
        result = request('/business/register', 'POST', {'phone': phone, 'challenge_id': challenge['challenge_id'],
            'code': secret['code'], 'name': name, 'mode': 'join', 'company_id': company})
        token = result['access_token']; tokens.append(token)
        return token, request('/auth/me', token=token)

    def denied(path, token, method='GET', body=None):
        try:
            request(path, method, body, token)
        except urllib.error.HTTPError as error:
            assert error.code in (403, 404), 'Unexpected denial status'
            return
        raise AssertionError('Unauthorized request accepted')

    try:
        page.call('Emulation.setDeviceMetricsOverride', {'width': 1440, 'height': 1000, 'deviceScaleFactor': 1, 'mobile': False})
        page.navigate(web + '/register')
        page.wait('!!document.querySelector("button[aria-label*=模式]")')
        page.js("document.querySelector('button[aria-label=\"切换浅色模式\"]')?.click()")
        page.fill('input[name=name]', 'R1隔离创始人')
        page.fill('input[name=phone]', '13800138991')
        page.click('创建新公司')
        page.label('公司 / 工作室名称', 'R1隔离摄影工作室')
        page.click('发送验证码')
        page.wait('document.body.textContent.includes("测试验证码已生成")')
        private = json.loads(CONTROL.read_text())
        page.fill('input[name=sms-code]', private['codes']['+8613800138991']['code'])
        page.click('提交注册与公司申请')
        page.wait('location.pathname==="/company/status"&&document.body.textContent.includes("等待审核")')
        founder = page.js('localStorage.getItem("access_token")'); tokens.append(founder)
        founder_user = request('/auth/me', token=founder)
        company = request('/business/session', token=founder)['company']['id']
        capture('01-pending-company-1440-light')
        page.navigate(web + '/dashboard')
        page.wait('location.pathname==="/company/status"')
        assert not page.js('[...document.querySelectorAll("nav a")].some(e=>e.getAttribute("href")==="/orders")')
        check('E: real pending company returns to status without operating navigation')

        restore(None, None, '/login')
        page.click('密码登录')
        page.fill('input[name=email]', state['adminEmail'])
        page.fill('input[name=password]', state['adminPassword'])
        page.click('登录')
        page.wait('location.pathname==="/platform/companies"&&document.body.textContent.includes("R1隔离摄影工作室")')
        admin = page.js('localStorage.getItem("access_token")'); tokens.append(admin)
        admin_user = request('/auth/me', token=admin)
        assert not page.js('[...document.querySelectorAll("nav a")].some(e=>e.getAttribute("href")==="/dashboard")')
        capture('02-platform-review-1440-light')
        page.click('通过入驻')
        page.wait('document.body.textContent.includes("暂无符合条件的公司")')
        check('E: real platform administrator only sees independent company review and approves isolated company')

        booking = request('/bookings', 'POST', {'company_id': company, 'photographer_id': None,
            'shoot_type': 'R1人像任务', 'preferred_date': '2026-11-10', 'contact_info': '隔离合成客户', 'note': 'R1隔离预约'}, state['clientToken'])
        restore(founder, founder_user, '/dashboard')
        page.wait('document.body.textContent.includes("R1人像任务")')
        assert not page.js('!!document.querySelector("main select")')
        capture('03-admin-dashboard-1440-light')
        link('核对并确认')
        page.wait(f'location.pathname==="/bookings/{booking["id"]}"&&document.body.textContent.includes("暂无可分配")')
        capture('04-booking-no-photographer-1440-light')
        link('设置成员与预约资格')
        page.wait('location.pathname==="/company/members"&&document.body.textContent.includes("允许客户预约")')
        page.js('document.querySelector("main input[type=checkbox]").click()')
        page.click('保存预约设置')
        page.wait('document.body.textContent.includes("成员设置已保存")')
        assert request('/business/session', token=founder)['membership']['role'] == 'company_admin'
        capture('05-bookability-saved-1440-light')
        link('返回原预约')
        page.wait(f'location.pathname==="/bookings/{booking["id"]}"&&[...document.querySelectorAll("option")].some(e=>e.textContent.includes("R1隔离创始人"))')
        page.click('刷新摄影师列表')
        page.wait('!document.querySelector("select").disabled')
        check('B: enable own bookability in members, preserve company_admin, return same booking and refresh actual directory')
        page.js('(()=>{const e=document.querySelector("select");e.value=' + json.dumps(str(founder_user['id'])) + ';e.dispatchEvent(new Event("change",{bubbles:true}))})()')
        page.click('确认预约并建立订单')
        page.wait('document.body.textContent.includes("进入订单 #")')
        matching = [row for row in request('/orders', token=founder) if row['booking_id'] == booking['id']]
        assert len(matching) == 1 and matching[0]['id'] != booking['id']
        order = matching[0]
        capture('06-booking-confirmed-real-order-1440-light')
        link('进入订单 #')
        page.wait(f'location.pathname==="/orders/{order["id"]}"&&!!document.querySelector(".order-current-stage")')
        page.click('← 返回订单列表')
        page.wait('location.pathname==="/orders"')
        check('A: dashboard → detail → explicit photographer → one real confirmed booking → distinct authoritative Order ID → orders list')

        page.navigate(web + '/orders?stage=active')
        page.wait('!!document.querySelector("article")')
        link('订单 #')
        page.wait('location.search.includes("stage")')
        page.click('← 返回订单列表')
        page.wait('location.pathname==="/orders"&&new URLSearchParams(location.search).get("stage")==="active"')
        check('Order list stage survives detail and stable return')

        photographer, photographer_user = join('+8613800138992', 'R1隔离摄影师', company)
        staff, staff_user = join('+8613800138993', 'R1隔离只读员工', company)
        pending, pending_user = join('+8613800138994', 'R1隔离待审成员', company)
        members = request('/company/members', token=founder)
        for token, user, role in [(photographer, photographer_user, 'photographer'), (staff, staff_user, 'staff')]:
            member = next(row for row in members if row['user_id'] == user['id'])
            request('/company/members/' + str(member['id']), 'PATCH', {'role': role, 'status': 'active', 'is_bookable': role == 'photographer'}, founder)
        own_booking = request('/bookings', 'POST', {'company_id': company, 'photographer_id': photographer_user['id'], 'shoot_type': '摄影师本人任务', 'contact_info': '隔离客户'}, state['clientToken'])
        request('/bookings/' + str(own_booking['id']) + '/confirm', 'PATCH', {'photographer_id': photographer_user['id']}, founder)
        own_order = next(row for row in request('/orders', token=founder) if row['booking_id'] == own_booking['id'])
        restore(photographer, photographer_user, '/dashboard')
        page.wait('document.body.textContent.includes("我的工作")&&document.body.textContent.includes("订单 #")')
        assert not page.js('[...document.querySelectorAll("nav a")].some(e=>e.getAttribute("href")==="/company/members")')
        assert not page.js('document.body.textContent.includes("公司管理员提醒")')
        capture('07-photographer-own-dashboard-1440-light')
        link('查看进度')
        page.wait(f'location.pathname==="/orders/{own_order["id"]}"')
        page.wait('document.body.textContent.includes("开始拍摄")')
        check('C: photographer own task, own authorized order action, no company/platform review')

        restore(staff, staff_user, f'/orders/{order["id"]}')
        page.wait("!!document.querySelector('.order-current-stage')")
        actions = page.js('[...document.querySelectorAll("main button, main a")].map(e=>e.textContent.trim())')
        assert not any(any(word in label for word in ['上传照片', '进入修图', '正式交付管理', '开始拍摄']) for label in actions)
        capture('08-staff-readonly-order-1440-light')
        denied(f'/orders/{order["id"]}/status', staff, 'PATCH', {'target_status': 'WAITING_SHOOT', 'action': 'start_shoot'})
        page.navigate(web + f'/orders/{order["id"]}/upload')
        page.wait('document.body.textContent.includes("只读权限")')
        capture('09-staff-write-tool-denied-1440-light')
        restore(staff, staff_user, '/dashboard')
        page.wait('document.body.textContent.includes("公司工作动态")')
        check('D: staff sees readonly progress/detail, no write CTAs; direct upload tool and backend write refused')

        restore(pending, pending_user, '/dashboard')
        page.wait('location.pathname==="/company/status"&&document.body.textContent.includes("请联系公司管理员")')
        capture('10-pending-member-status-1440-light')
        check('E: real pending employee lands at approval status with responsible reviewer')

        # Test-only historical object seed, solely within the disposable harness DB.
        dbpath = Path(state['database']).resolve()
        assert dbpath.name == 'demo.sqlite' and dbpath.parent.name.startswith('lensflow-roadshow-http-')
        with sqlite3.connect(dbpath) as db:
            now = '2026-11-03 00:00:00'
            cursor = db.execute('INSERT INTO bookings (client_id,photographer_id,company_id,shoot_type,contact_info,status,created_at,updated_at) VALUES(?,?,NULL,?,?,?,?,?)', (5, photographer_user['id'], '历史隔离任务', 'synthetic only', 'confirmed', now, now))
            old_booking = cursor.lastrowid
            cursor = db.execute('INSERT INTO orders (booking_id,client_id,photographer_id,company_id,status,created_at,updated_at) VALUES(?,?,?,NULL,?,?,?)', (old_booking, 5, photographer_user['id'], 'WAITING_UPLOAD', now, now))
            legacy_id = cursor.lastrowid
        employee_member = next(row for row in members if row['user_id'] == photographer_user['id'])
        request('/company/members/' + str(employee_member['id']), 'PATCH', {'role': 'photographer', 'status': 'disabled', 'is_bookable': False}, founder)
        restore(photographer, photographer_user, '/dashboard')
        page.wait('location.pathname==="/company/status"&&document.body.textContent.includes("历史订单")')
        page.navigate(web + f'/orders/{legacy_id}/upload')
        page.wait('document.body.textContent.includes("上传")&&!document.body.textContent.includes("正在核验")')
        assert not page.js('document.body.textContent.includes("只读权限")')
        capture('11-legacy-owned-upload-1440-light')
        denied(f'/orders/{order["id"]}', photographer)
        page.navigate(web + f'/orders/{order["id"]}/upload')
        page.wait('document.body.textContent.includes("无法核验此订单")')
        page.navigate(web + '/delivery-library')
        page.wait('document.body.textContent.includes("只读权限")')
        capture('12-legacy-global-write-denied-1440-light')
        check('F: disabled company membership with own NULL-company history grants only that actual object; tenant order and global writes denied')

        restore(founder, founder_user, '/dashboard')
        page.wait('document.body.textContent.includes("工作台")&&document.querySelector(".r1-dashboard")')
        for width in (1440, 390):
            page.call('Emulation.setDeviceMetricsOverride', {'width': width, 'height': 900, 'deviceScaleFactor': 1, 'mobile': False})
            for theme in ('light', 'dark'):
                page.js('document.querySelector(' + json.dumps('button[aria-label="切换' + ('浅色' if theme == 'light' else '深色') + '模式"]') + ')?.click()')
                capture(f'13-live-admin-dashboard-{width}-{theme}')
        check('Actual isolated API Dashboard has no horizontal overflow at 1440/390, light/dark')
        assert not page.exceptions
        report.update(status='BROWSER_VERIFIED_ISOLATED_REAL_API', companyId=company, bookingId=booking['id'], orderId=order['id'], uncaughtExceptions=page.exceptions)
    except Exception as error:
        report['error'] = str(error)[:200]
        report['lastPath'] = page.js('location.pathname+location.search')
        report['alerts'] = page.js('[...document.querySelectorAll("[role=alert]")].map(e=>e.textContent)')
        if not page.js('!!document.querySelector("input[name=sms-code],input[type=password]")'):
            capture('failure')
        raise
    finally:
        for token in tokens:
            try:
                request('/auth/logout', 'POST', {}, token)
            except urllib.error.HTTPError:
                pass
        page.close()
        (OUT / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'status': report['status'], 'checks': len(report['checks'])}), flush=True)


if __name__ == '__main__':
    main()
