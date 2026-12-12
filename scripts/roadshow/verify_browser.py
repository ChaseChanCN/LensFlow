"""Actual Edge renderer + isolated FastAPI. Mock OTP is private test transport only."""

import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[2]
CONTROL = ROOT / ".agentwork/roadshow/browser-01/control.json"
OUT = ROOT / "docs/handoff/roadshow-evidence/browser"
OUT.mkdir(parents=True, exist_ok=True)


def http(url, method="GET", body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, method=method, headers=headers,
                                     data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(request, timeout=12) as response:
        return json.load(response)


class Page:
    def __init__(self):
        self.target = http("http://127.0.0.1:61250/json/new?about:blank", "PUT")
        self.ws = connect(self.target["webSocketDebuggerUrl"], open_timeout=8)
        self.serial = 0
        self.exceptions = []
        self.call("Page.enable"); self.call("Runtime.enable")

    def call(self, method, params=None):
        self.serial += 1
        current = self.serial
        self.ws.send(json.dumps({"id": current, "method": method, "params": params or {}}))
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            value = json.loads(self.ws.recv(timeout=15))
            if value.get("method") == "Runtime.exceptionThrown":
                self.exceptions.append("uncaught-page-exception")
            if value.get("id") == current:
                if "error" in value:
                    raise RuntimeError("CDP_" + method)
                return value.get("result", {})
        raise RuntimeError("CDP_TIMEOUT")

    def js(self, expression):
        result = self.call("Runtime.evaluate", {"expression": expression, "awaitPromise": True, "returnByValue": True})
        if "exceptionDetails" in result:
            raise RuntimeError("PAGE_EVALUATION_FAILED")
        return result["result"].get("value")

    def wait(self, expression):
        deadline = time.monotonic() + 18
        while not self.js(expression):
            if time.monotonic() > deadline:
                raise RuntimeError("PAGE_STATE_TIMEOUT: " + expression[:100])
            time.sleep(.15)

    def navigate(self, url):
        self.call("Page.navigate", {"url": url})

    def click(self, label):
        label = json.dumps(label)
        self.wait(f"[...document.querySelectorAll('button')].some(e=>e.textContent.trim()==={label}&&!e.disabled)")
        self.js(f"[...document.querySelectorAll('button')].find(e=>e.textContent.trim()==={label}).click()")

    def fill(self, selector, value):
        self.wait(f"!!document.querySelector({json.dumps(selector)})")
        self.js("(()=>{const e=document.querySelector(" + json.dumps(selector) + "); const p=e.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;Object.getOwnPropertyDescriptor(p,'value').set.call(e," + json.dumps(value) + ");e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));})()")

    def label(self, label, value):
        selector = self.js("(()=>{const l=[...document.querySelectorAll('label')].find(e=>e.textContent.trim()===" + json.dumps(label) + ");return l?.htmlFor?'#'+CSS.escape(l.htmlFor):null})()")
        if not selector:
            raise RuntimeError("INPUT_LABEL_MISSING: " + label)
        self.fill(selector, value)

    def screenshot(self, name):
        # No login credentials, OTPs or tokens are visible in these captures.
        result = self.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True})
        (OUT / name).write_bytes(base64.b64decode(result["data"]))

    def close(self):
        self.ws.close()
        with urllib.request.urlopen("http://127.0.0.1:61250/json/close/" + self.target["id"], timeout=8):
            pass


def main():
    state = json.loads(CONTROL.read_text())
    assert state["ready"] and state["environment"] == "ISOLATED_TEST_ONLY"
    api, web = state["api"], state["web"]
    report = {"status": "NOT_VERIFIED", "environment": "LOCAL_ISOLATED_REAL_API", "smsTransport": "MOCK",
              "realProviderCalls": 0, "checks": [], "captures": []}
    page = Page()
    tokens = []

    def check(label):
        report["checks"].append(label)
        print(json.dumps({"check": label}), flush=True)

    def capture(name):
        page.screenshot(name); report["captures"].append(name)

    def change_session(token=None, user=None, path="/login"):
        page.js("localStorage.removeItem('access_token');localStorage.removeItem('user')")
        if token:
            # Restores the same real server-issued session, not a fabricated JWT.
            page.js("localStorage.setItem('access_token'," + json.dumps(token) + ");localStorage.setItem('user'," + json.dumps(json.dumps(user)) + ")")
        page.navigate(web + path)

    def register(phone, name, create):
        page.navigate(web + "/register")
        page.wait("!!document.querySelector('input[name=name]')")
        page.fill("input[name=name]", name)
        page.fill("input[name=phone]", phone)
        if create:
            page.click("创建新公司")
            page.label("公司 / 工作室名称", "Roadshow 浏览器工作室")
            page.label("公司介绍", "真实数据库与审批交互的隔离验收")
        else:
            page.wait("[...document.querySelectorAll('select option')].some(e=>e.textContent==='Roadshow 浏览器工作室')")
            page.js("(()=>{const e=document.querySelector('select');e.value=[...e.options].find(o=>o.textContent==='Roadshow 浏览器工作室').value;e.dispatchEvent(new Event('change',{bubbles:true}))})()")
        page.click("发送验证码")
        page.wait("document.body.textContent.includes('测试验证码已生成')")
        private = json.loads(CONTROL.read_text())
        page.fill("input[name=sms-code]", private["codes"]["+86" + phone]["code"])
        page.click("提交注册与公司申请")
        page.wait("location.pathname==='/company/status'&&document.body.textContent.includes('等待审核')")
        token = page.js("localStorage.getItem('access_token')")
        user = http(api + "/api/v1/auth/me", token=token)
        tokens.append(token)
        return token, user

    try:
        page.call("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
        founder, founder_user = register("13800138991", "浏览器企业创始人", True)
        company = http(api + "/api/v1/business/session", token=founder)["company"]
        report["companyId"] = company["id"]
        capture("01-company-pending.png")
        check("B SMS form registers a pending company/founder via real isolated API (Mock SMS)")
        change_session()
        page.wait("!!document.querySelector('input[name=phone]')")
        page.click("密码登录")
        page.fill("input[name=email]", state["adminEmail"])
        page.fill("input[name=password]", state["adminPassword"])
        page.click("登录")
        page.wait("location.pathname==='/platform/companies'&&document.body.textContent.includes('Roadshow 浏览器工作室')")
        admin = page.js("localStorage.getItem('access_token')"); tokens.append(admin)
        page.click("通过入驻")
        page.wait("document.body.textContent.includes('暂无符合条件的公司')")
        check("Platform administrator approves company in actual Web UI")
        change_session(founder, founder_user, "/company/status")
        page.wait("document.body.textContent.includes('成员已激活')")
        capture("02-company-approved.png")
        check("Founder refresh reads active company_admin membership")
        change_session()
        employee, employee_user = register("13800138992", "浏览器摄影师", False)
        check("Second B identity applies to approved company and remains pending")
        change_session(founder, founder_user, "/company/members")
        page.wait("document.body.textContent.includes('浏览器摄影师')")
        page.js("(()=>{const e=document.querySelector('select');e.value='photographer';e.dispatchEvent(new Event('change',{bubbles:true}))})()")
        page.js("document.querySelector('input[type=checkbox]').click()")
        page.click("激活成员")
        page.wait("document.body.textContent.includes('保存成员设置')")
        capture("03-photographer-active.png")
        check("Company admin activates a bookable photographer using actual membership UI")
        directory = http(api + f"/api/v1/companies/{company['id']}/photographers")
        assert directory[0]["id"] == employee_user["id"]
        booking = http(api + "/api/v1/bookings", "POST", {"company_id": company["id"], "photographer_id": None,
                       "shoot_type": "portrait", "contact_info": "isolated customer", "note": "Roadshow 浏览器联调预约"}, state["clientToken"])
        report["bookingId"] = booking["id"]
        page.navigate(web + "/bookings")
        page.wait("document.body.textContent.includes('Roadshow 浏览器联调预约')")
        capture("04-company-receives-booking.png")
        check("Company receives real C booking with nullable photographer")
        page.wait("!!document.querySelector('select')")
        page.js("(()=>{const e=document.querySelector('select');e.value=" + json.dumps(str(employee_user["id"])) + ";e.dispatchEvent(new Event('change',{bubbles:true}))})()")
        page.click("确认预约")
        page.wait("!document.body.textContent.includes('确认预约')")
        assert http(api + f"/api/v1/bookings/{booking['id']}", token=founder)["photographer_id"] == employee_user["id"]
        check("Company administrator assigns the same-company photographer and confirms booking")
        for width in (1440, 390):
            page.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": 900, "deviceScaleFactor": 1, "mobile": False})
            for theme in ("light", "dark"):
                switch = "切换浅色模式" if theme == "light" else "切换深色模式"
                page.js("document.querySelector('button[aria-label=" + switch + "]')?.click()")
                time.sleep(.3)
                assert page.js("document.documentElement.scrollWidth<=innerWidth+1"), "Horizontal overflow"
                capture(f"05-bookings-{width}-{theme}.png")
        check("Actual bookings UI has no horizontal overflow at 1440px/390px in both themes")
        page.navigate(web + "/client")
        page.wait("location.pathname==='/404'")
        check("Removed consumer Web route resolves to 404")
        change_session(founder, founder_user, "/dashboard")
        page.wait("location.pathname==='/dashboard'&&!!document.querySelector('nav')")
        page.click("退出")
        page.wait("location.pathname==='/login'")
        try:
            http(api + "/api/v1/auth/me", token=founder)
            raise AssertionError("Logged out token was accepted")
        except urllib.error.HTTPError as error:
            assert error.code == 401
        check("Web logout durably rejects the same server-issued token")
        assert not page.exceptions, page.exceptions
        report["status"] = "BROWSER_VERIFIED_ISOLATED_MOCK_SMS"
        # Let independent native request-layer harnesses use the approved company.
        state = json.loads(CONTROL.read_text()); state["approvedCompanyId"] = company["id"]
        state["photographerId"] = employee_user["id"]
        CONTROL.write_text(json.dumps(state), encoding="utf-8")
    except Exception as error:
        report["error"] = str(error)
        report["visibleAlerts"] = page.js("[...document.querySelectorAll('[role=alert]')].map(e=>e.textContent)")
        # Do not capture forms containing even synthetic passwords/OTP values.
        if not page.js("!!document.querySelector('input[name=sms-code],input[type=password]')"):
            capture("failure.png")
        raise
    finally:
        for token in tokens:
            try:
                http(api + "/api/v1/auth/logout", "POST", {}, token)
            except urllib.error.HTTPError:
                pass
        page.close()
        (OUT / "result.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"status": report["status"], "checks": len(report["checks"])}))


if __name__ == "__main__":
    main()
