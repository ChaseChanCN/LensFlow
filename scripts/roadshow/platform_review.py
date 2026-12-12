"""Existing platform administrator in an isolated actual Edge browser context.

Only reads company applications unless --approve specifies exactly one new
founder's pending application. No SMS or provider calls. Password stays DPAPI.
"""

import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_browser import Page, http  # noqa: E402
from websockets.sync.client import connect  # noqa: E402

from scripts.m2_r1_ops.private_credential import crypt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/handoff/roadshow-evidence/deployment-01"


class PrivatePage(Page):
    def __init__(self):
        version = http("http://127.0.0.1:61250/json/version")
        self.ws = connect(version["webSocketDebuggerUrl"], open_timeout=8, legacy=True)
        self.serial, self.exceptions, self.session = 0, [], None
        self.context = self.call("Target.createBrowserContext", {"disposeOnDetach": True})["browserContextId"]
        target = self.call("Target.createTarget", {"url": "about:blank", "browserContextId": self.context})["targetId"]
        self.session = self.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        self.call("Page.enable"); self.call("Runtime.enable")

    def call(self, method, params=None):
        self.serial += 1
        current = self.serial
        message = {"id": current, "method": method, "params": params or {}}
        if self.session and not method.startswith("Target."):
            message["sessionId"] = self.session
        self.ws.send(json.dumps(message))
        while True:
            value = json.loads(self.ws.recv(timeout=15))
            if value.get("method") == "Runtime.exceptionThrown" and value.get("sessionId") == self.session:
                self.exceptions.append("uncaught-page-exception")
            if value.get("id") == current:
                if "error" in value:
                    raise RuntimeError("CDP_" + method)
                return value.get("result", {})

    def close(self):
        try:
            self.call("Target.disposeBrowserContext", {"browserContextId": self.context})
        finally:
            self.ws.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approve", type=int)
    args = parser.parse_args()
    grant = json.loads((OUT / "grant.json").read_text())
    renewal = OUT.parent / "renewal-01"
    if (renewal / "result.json").is_file():
        renewed = json.loads((renewal / "result.json").read_text())
        if renewed.get("status") == "AUTH_WINDOW_RENEWED" and renewed.get("connectionClosed"):
            grant = json.loads((renewal / "grant.json").read_text())
    assert grant["approved"] and datetime.now(UTC) < datetime.fromisoformat(grant["expiresAt"])
    assert json.loads((OUT / "execute-result.json").read_text())["status"] == "ROADSHOW_API_DEPLOYED"
    private = Path(os.environ["LOCALAPPDATA"]) / "LensFlow/M2-R1/L3-02/admin-credential.dpapi"
    credentials = json.loads(crypt(private.read_bytes(), decrypt=True))
    assert credentials["confirmEmail"] == "staging-admin@lensflow.icu"
    page = PrivatePage()
    token = None
    report = {"status": "NOT_VERIFIED", "origin": "http://127.0.0.1:5188", "realProviderCalls": 0,
              "approvalAttempted": False, "privateBrowserContext": True}
    try:
        page.navigate(report["origin"] + "/login")
        page.wait("!!document.querySelector('input[name=phone]')")
        page.click("密码登录")
        page.fill("input[name=email]", credentials["confirmEmail"])
        page.fill("input[name=password]", credentials["password"])
        page.click("登录")
        page.wait("location.pathname==='/platform/companies'&&document.body.textContent.includes('公司入驻审核')")
        token = page.js("localStorage.getItem('access_token')")
        assert http("https://lensflow.icu/api/v1/auth/me", token=token)["id"] == 4
        companies = page.js("fetch('/api/v1/platform/companies?status=pending',{headers:{Authorization:'Bearer '+localStorage.getItem('access_token')}}).then(async r=>({status:r.status,items:await r.json()}))")
        assert companies["status"] == 200
        report["pending"] = [{"id": row["id"], "founder_user_id": row["founder_user_id"]} for row in companies["items"]]
        if args.approve:
            previous = OUT / "real-company-approval.json"
            assert not previous.exists(), "One real company approval only"
            assert len(companies["items"]) == 1
            candidate = companies["items"][0]
            assert candidate["id"] == args.approve and candidate["founder_user_id"] > 5
            assert datetime.now(UTC) < datetime.fromisoformat(grant["expiresAt"])
            report["approvalAttempted"] = True
            page.click("通过入驻")
            page.wait("document.body.textContent.includes('暂无符合条件的公司')")
            directory = http("https://lensflow.icu/api/v1/companies")
            assert any(row["id"] == args.approve for row in directory)
            report.update(status="REAL_COMPANY_APPROVED_IN_WEB_UI", companyId=args.approve,
                          founderUserId=candidate["founder_user_id"])
        else:
            report["status"] = "LIVE_PLATFORM_REVIEW_READ_VERIFIED"
        assert not page.exceptions
        page.click("退出")
        page.wait("location.pathname==='/login'")
    except Exception as error:
        report["error"] = type(error).__name__
        raise
    finally:
        if token:
            try:
                http("https://lensflow.icu/api/v1/auth/logout", "POST", {}, token)
            except Exception:
                pass
        page.close()
        name = "real-company-approval.json" if args.approve else "platform-read-" + str(int(time.time())) + ".json"
        with (OUT / name).open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
