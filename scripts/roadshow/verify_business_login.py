"""Additional actual SMS-login/session-refresh UI check against the isolated demo."""

import json
import time
import urllib.error

from verify_browser import CONTROL, OUT, Page, http


def main():
    state = json.loads(CONTROL.read_text())
    assert state["environment"] == "ISOLATED_TEST_ONLY"
    page = Page()
    report = {"status": "NOT_VERIFIED", "smsTransport": "MOCK", "realProviderCalls": 0, "checks": []}
    token = None
    try:
        page.navigate(state["web"] + "/login")
        page.fill("input[name=phone]", "13800138991")
        page.click("发送验证码")
        page.wait("document.body.textContent.includes('测试验证码已生成')")
        private = json.loads(CONTROL.read_text())
        page.fill("input[name=sms-code]", private["codes"]["+8613800138991"]["code"])
        page.click("登录")
        page.wait("location.pathname==='/dashboard'&&!!document.querySelector('nav')")
        token = page.js("localStorage.getItem('access_token')")
        assert http(state["api"] + "/api/v1/business/session", token=token)["membership"]["role"] == "company_admin"
        report["checks"].append("Actual B SMS login uses /business/login (Mock transport)")
        page.call("Page.reload")
        page.wait("location.pathname==='/dashboard'&&!!document.querySelector('nav')")
        report["checks"].append("Full reload restores /auth/me plus live business membership")
        page.navigate(state["web"] + "/bookings")
        page.wait("document.body.textContent.includes('Roadshow 浏览器联调预约')")
        for width, theme in [(390, "light"), (1440, "dark")]:
            page.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": 900, "deviceScaleFactor": 1, "mobile": False})
            label = "切换浅色模式" if theme == "light" else "切换深色模式"
            page.js("document.querySelector('button[aria-label=" + label + "]')?.click()")
            time.sleep(.3)
            assert page.js("document.documentElement.scrollWidth<=innerWidth+1")
            page.screenshot(f"06-live-clients-bookings-{width}-{theme}.png")
        report["checks"].append("Company sees actual WeChat/Harmony repository-created bookings on responsive Web")
        page.click("退出")
        page.wait("location.pathname==='/login'")
        try:
            http(state["api"] + "/api/v1/auth/me", token=token)
            raise AssertionError("Same token remained valid")
        except urllib.error.HTTPError as error:
            assert error.code == 401
        assert not page.exceptions
        report["status"] = "BROWSER_LOGIN_REFRESH_VERIFIED_MOCK_SMS"
    except Exception as error:
        report["error"] = str(error)
        raise
    finally:
        if token:
            try:
                http(state["api"] + "/api/v1/auth/logout", "POST", {}, token)
            except urllib.error.HTTPError:
                pass
        page.close()
        (OUT / "business-login.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"status": report["status"], "checks": len(report["checks"])}))


if __name__ == "__main__":
    main()
