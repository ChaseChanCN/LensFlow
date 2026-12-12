"""Actual Edge + isolated local API. No remote, paid SMS or real identities."""

import base64
import json
from pathlib import Path
from urllib.error import HTTPError

from scripts.roadshow.platform_review import PrivatePage
from scripts.roadshow.verify_browser import http

ROOT = Path(__file__).resolve().parents[2]
CONTROL = ROOT / ".agentwork/roadshow/bookability-01/control.json"
OUT = ROOT / "docs/handoff/roadshow-evidence/bookability-01"


def main():
    state = json.loads(CONTROL.read_text(encoding="utf-8"))
    assert state["ready"] and state["environment"] == "ISOLATED_TEST_ONLY"
    api, web = state["api"], state["web"]
    assert api.startswith("http://127.0.0.1:") and web == "http://127.0.0.1:5192"
    OUT.mkdir(parents=True, exist_ok=True)
    result = {"status": "NOT_VERIFIED", "environment": "ISOLATED_LOCAL_API",
              "realProviderCalls": 0, "smsTransport": "MOCK", "checks": [], "captures": []}
    phone = "+8613800138987"  # Synthetic isolated test identity only.
    challenge = http(api + "/api/v1/auth/sms/codes", "POST",
                     {"phone": phone, "purpose": "register"})
    private = json.loads(CONTROL.read_text(encoding="utf-8"))
    registration = http(api + "/api/v1/business/register", "POST", {
        "phone": phone, "challenge_id": challenge["challenge_id"],
        "code": private["codes"][phone]["code"], "name": "隔离测试创始摄影师",
        "mode": "create", "company": {"name": "预约设置隔离工作室"},
    })
    token = registration["access_token"]
    session = http(api + "/api/v1/business/session", token=token)
    company_id = session["company"]["id"]
    founder_id = session["user"]["id"]
    admin = http(api + "/api/v1/auth/login", "POST", {
        "email": state["adminEmail"], "password": state["adminPassword"],
    })["access_token"]
    http(api + f"/api/v1/platform/companies/{company_id}/review", "PATCH",
         {"expected_status": "pending", "status": "approved"}, admin)
    http(api + "/api/v1/auth/logout", "POST", {}, admin)
    page = PrivatePage()

    def check(label):
        result["checks"].append(label)

    def capture(name, width, theme):
        page.call("Emulation.setDeviceMetricsOverride", {
            "width": width, "height": 900, "deviceScaleFactor": 1, "mobile": width < 500,
        })
        if page.js("document.querySelector('.lf-material').dataset.theme") != theme:
            page.js("document.querySelector('button[aria-label*=模式]').click()")
        page.wait("document.querySelector('.lf-material').dataset.theme===" + json.dumps(theme))
        page.wait("document.documentElement.scrollWidth<=innerWidth")
        picture = page.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True})
        (OUT / name).write_bytes(base64.b64decode(picture["data"]))
        result["captures"].append(name)

    try:
        page.navigate(web + "/login")
        page.wait("!!document.querySelector('input[name=phone]')")
        page.js("localStorage.setItem('access_token'," + json.dumps(token) + ");"
                "localStorage.setItem('user'," + json.dumps(json.dumps(session["user"])) + ")")
        page.navigate(web + "/company/members")
        page.wait("document.body.textContent.includes('保存预约设置')")
        assert not page.js("document.querySelector('input[type=checkbox]').checked")
        assert page.js("document.querySelector('select')===null")
        check("founder identity protected, availability initially off")
        page.js("document.querySelector('input[type=checkbox]').click()")
        page.click("保存预约设置")
        page.wait("!!document.querySelector('[role=status]')")
        assert page.js("document.querySelector('input[type=checkbox]').checked")
        directory = api + f"/api/v1/companies/{company_id}/photographers"
        assert founder_id in {row["id"] for row in http(directory)}
        fresh = http(api + "/api/v1/business/session", token=token)["membership"]
        assert fresh["role"] == "company_admin" and fresh["status"] == "active"
        check("real UI save exposes founder in shared B/C directory without role change")
        capture("admin-bookable-1440-light.png", 1440, "light")
        capture("admin-bookable-390-dark.png", 390, "dark")
        check("1440px light and 390px dark have no horizontal overflow")
        booking = http(api + "/api/v1/bookings", "POST", {
            "company_id": company_id, "photographer_id": founder_id,
            "shoot_type": "隔离预约设置验证", "contact_info": "synthetic only",
        }, state["clientToken"])
        check("customer can book the enabled founder through real local API")
        page.navigate(web + "/bookings")
        page.wait(f"!!document.querySelector('select option[value=\"{founder_id}\"]')")
        page.click("确认预约")
        page.wait("document.body.textContent.includes('已确认')")
        assert http(api + f"/api/v1/bookings/{booking['id']}", token=token)["status"] == "confirmed"
        check("B confirmation selects the same enabled founder and creates real order")
        orders = http(api + "/api/v1/orders", token=token)
        order = next(item for item in orders if item["booking_id"] == booking["id"])
        page.navigate(web + "/company/members")
        page.wait("!!document.querySelector('input[type=checkbox]')")
        page.js("document.querySelector('input[type=checkbox]').click()")
        page.click("保存预约设置")
        page.wait("!!document.querySelector('[role=status]')")
        assert founder_id not in {row["id"] for row in http(directory)}
        check("turning availability off removes founder from shared directory")
        try:
            http(api + "/api/v1/bookings", "POST", {
                "company_id": company_id, "photographer_id": founder_id,
                "shoot_type": "must fail", "contact_info": "synthetic only",
            }, state["clientToken"])
            raise AssertionError("UNAVAILABLE_BOOKING_ACCEPTED")
        except HTTPError as error:
            assert error.code == 422
        assert http(api + f"/api/v1/orders/{order['id']}", token=token)["photographer_id"] == founder_id
        check("new bookings refused after disabling; existing order and admin access retained")
        page.navigate(web + "/company/members")
        page.wait("!!document.querySelector('input[type=checkbox]')")
        assert not page.js("document.querySelector('input[type=checkbox]').checked")
        assert not page.exceptions
        check("refresh restores persisted availability; no uncaught browser exceptions")
        result["status"] = "BROWSER_AND_LOCAL_API_VERIFIED"
    finally:
        http(api + "/api/v1/auth/logout", "POST", {}, token)
        page.close()
        (OUT / "browser-result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=True))


if __name__ == "__main__":
    main()
