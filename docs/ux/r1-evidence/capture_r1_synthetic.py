"""R1 current-component screenshots in disposable, GET-only synthetic contexts.

Imports AuditBrowser without calling its baseline main. All API requests, including
public directories, are fulfilled locally; no API request or business write is
forwarded to 5188's upstream. These screenshots do not verify server permissions.
"""
import base64
import hashlib
import importlib.util
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "after-synthetic"
MANIFEST = HERE / "after-synthetic-manifest.json"
BASELINE = HERE.parent / "evidence" / "capture_ux.py"
spec = importlib.util.spec_from_file_location("lensflow_readonly_ux_audit", BASELINE)
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)
WEB = "http://127.0.0.1:5188"
SOURCE_FILES = [
    "frontend/src/pages/photographer/DashboardPage.tsx",
    "frontend/src/pages/photographer/dashboard-r1.css",
    "frontend/src/pages/business/BookingsPage.tsx",
    "frontend/src/pages/business/CompanyMembersPage.tsx",
    "frontend/src/pages/photographer/OrdersPage.tsx",
    "frontend/src/components/Layout.tsx",
    "frontend/src/components/business/business-navigation.css",
    "frontend/src/utils/dashboardTasks.ts",
    "frontend/src/utils/businessNavigation.ts",
]


def source_hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCE_FILES}


class R1Browser(baseline.AuditBrowser):
    def storage(self):
        # This invalid marker is only a local replay fixture; never a credential.
        return super().storage() + "localStorage.setItem('lensflow-material-theme','dark');"

    def photo(self, order_id=37):
        return {**super().photo(order_id), "id": 1000 + order_id,
                "filename": "r1-synthetic-fixture.jpg"}

    def fixture(self, path):
        if self.state == "unbookable" and re.fullmatch(r"/api/v1/companies/\d+/photographers", path):
            return 200, []
        return super().fixture(path)

    def respond(self, params):
        # Override the baseline's public-directory exception: every API is local.
        request = params["request"]
        method, path = request["method"], urlparse(request["url"]).path
        record = {"method": method, "path": path, "policy": "LOCAL_SYNTHETIC_GET", "forwarded": False}
        self.requests.append(record)
        headers = [{"name": "Cache-Control", "value": "no-store"}]
        if method != "GET":
            status, body = 409, {"code": "READ_ONLY_R1_CAPTURE", "message": "合成截图禁止业务提交", "detail": "not forwarded"}
            record["policy"] = "BLOCKED_WRITE_NOT_FORWARDED"
        elif re.fullmatch(r"/api/v1/photos/\d+/(thumbnail|preview)", path) or re.fullmatch(r"/api/v1/orders/\d+/renditions/\d+/(thumbnail|content)", path):
            record["status"] = 200
            headers += [{"name": "Content-Type", "value": "image/jpeg"}, {"name": "X-Source-SHA256", "value": baseline.SOURCE_SHA},
                        {"name": "X-Source-Width", "value": "512"}, {"name": "X-Source-Height", "value": "600"}]
            self.send("Fetch.fulfillRequest", {"requestId": params["requestId"], "responseCode": 200,
                "responseHeaders": headers, "body": base64.b64encode(baseline.JPEG).decode()})
            return
        else:
            status, body = self.fixture(path)
        record["status"] = status
        headers.append({"name": "Content-Type", "value": "application/json"})
        self.send("Fetch.fulfillRequest", {"requestId": params["requestId"], "responseCode": status,
            "responseHeaders": headers, "body": base64.b64encode(json.dumps(body, ensure_ascii=False).encode()).decode()})


def settled_script(path, state):
    if path.startswith("/dashboard"):
        if state == "error":
            return "document.body.innerText.includes('预约加载失败')&&document.body.innerText.includes('订单任务加载失败')"
        return "!!document.querySelector('.r1-dashboard')&&!document.body.innerText.includes('正在加载预约')&&!document.body.innerText.includes('正在加载订单')"
    if path.startswith("/bookings"):
        return "document.body.innerText.includes('预约管理')&&document.body.innerText.includes('人像（审计样本）')&&!document.body.innerText.includes('正在加载预约')"
    if path.startswith("/company/members"):
        return "document.body.innerText.includes('保存预约设置')&&document.body.innerText.includes('审计样本待审员工')&&!document.body.innerText.includes('正在加载公司成员')"
    if path.startswith("/orders"):
        return "document.body.innerText.includes('订单 #37')&&document.body.innerText.includes('订单 #41')&&!document.body.innerText.includes('正在加载订单')"
    if path.startswith("/platform/companies"):
        return "document.body.innerText.includes('通过入驻')&&!document.body.innerText.includes('正在加载公司申请')"
    return "document.body.innerText.includes('等待审核')&&!document.body.innerText.includes('正在核验')"


def capture(name, profile, path, width, theme, state="populated"):
    page = None
    result = {"id": name, "profile": profile, "requestedPath": path, "width": width, "theme": theme,
              "evidenceMode": "RENDER_VERIFIED_SYNTHETIC_READ_ONLY", "fixtureState": state,
              "realServerData": False, "realRoleAuthorizationVerified": False}
    try:
        page = R1Browser(profile, state)
        page.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": 960, "deviceScaleFactor": 1, "mobile": width == 390})
        page.call("Page.navigate", {"url": WEB + path})
        page.wait("document.readyState==='complete'&&!!document.querySelector('h1')", seconds=20)
        page.wait("!document.body.innerText.includes('正在核验')", seconds=20)
        page.wait(settled_script(path, state), seconds=20)
        if page.js("document.querySelector('.lf-material')?.dataset.theme") != theme:
            page.js("document.querySelector('button[aria-label*=模式]').click()")
        page.wait("document.querySelector('.lf-material')?.dataset.theme===" + json.dumps(theme))
        # Service all paused GET requests and settle current lazy covers/effects.
        for _ in range(12):
            page.js("document.body.innerText.length")
            time.sleep(.1)
        for _ in range(2):
            height = page.js("document.documentElement.scrollHeight")
            page.js(f"window.scrollTo(0,{height})")
            time.sleep(.15)
            page.js("document.body.innerText.length")
        page.js("window.scrollTo(0,0)")
        for _ in range(5):
            page.js("document.body.innerText.length")
            time.sleep(.08)
        viewport = page.js("({innerWidth,scrollWidth:document.documentElement.scrollWidth,scrollHeight:document.documentElement.scrollHeight})")
        offenders = page.js("[...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&(r.right>innerWidth+1||r.left< -1)}).map(e=>({tag:e.tagName,class:e.className?.baseVal??e.className,right:Math.round(e.getBoundingClientRect().right),left:Math.round(e.getBoundingClientRect().left)})).slice(0,20)")
        metrics = page.call("Page.getLayoutMetrics")
        size = metrics.get("cssContentSize", metrics["contentSize"])
        screenshot = page.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True,
            "clip": {"x": 0, "y": 0, "width": size["width"], "height": size["height"], "scale": 1}})
        image = base64.b64decode(screenshot["data"])
        (OUT / (name + ".png")).write_bytes(image)
        text = page.js("document.body.innerText")
        if "AUDIT_SYNTHETIC_INVALID_TOKEN" in text or "access_token" in text:
            raise RuntimeError("SCREEN_TEXT_CREDENTIAL_MARKER")
        result.update(status="CAPTURED", finalPath=page.js("location.pathname+location.search"), viewport=viewport,
            horizontalOverflow=viewport["scrollWidth"] > viewport["innerWidth"], overflowElements=offenders,
            headings=page.js("[...document.querySelectorAll('h1,h2,h3')].map(e=>e.textContent.trim())"),
            actions=page.js("[...document.querySelectorAll('main button,main a')].map(e=>({label:e.textContent.trim().slice(0,100),href:e.getAttribute('href'),disabled:!!e.disabled})).slice(0,100)"),
            text=text, screenshot="after-synthetic/" + name + ".png", screenshotSHA256=hashlib.sha256(image).hexdigest(),
            uncaughtExceptions=page.exceptions, apiRequests=page.requests,
            unsupportedReads=[row for row in page.requests if row.get("status") == 503 and state != "error"],
            attemptedWrites=[row for row in page.requests if row["method"] != "GET"])
    except Exception as error:
        result.update(status="NOT_VERIFIED", error=type(error).__name__, detail=str(error)[:240])
        if page:
            result.update(apiRequests=page.requests, uncaughtExceptions=page.exceptions)
    finally:
        if page:
            page.close()
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if MANIFEST.exists():
        raise RuntimeError("EXISTING_R1_MANIFEST_PRESERVED")
    before = source_hashes()
    report = {"observedAt": datetime.now(UTC).isoformat(), "origin": WEB,
        "browser": "Existing Edge via CDP 61250, new disposable context per screenshot",
        "evidenceMode": "RENDER_VERIFIED_SYNTHETIC_READ_ONLY", "fixtureSource": "Existing AuditBrowser plus R1 local overrides",
        "fixturePhoto": "backend/tests/fixtures/grace_hopper.jpg; repeated source pixels with distinct synthetic per-order IDs",
        "baselineMainExecuted": False, "realLoginUsed": False, "realCredentialsUsed": False,
        "protectedScreensAreSynthetic": True, "realRoleAuthorizationVerified": False,
        "allAPIRequestsIntercepted": True, "backendRequestsForwarded": 0, "backendWritesForwarded": 0,
        "publicDirectoryForwarded": False, "remoteSSHConnections": 0,
        "scope": "Current local R1 components; no real business mutation or server integration verification",
        "sourceHashesBefore": before, "cases": []}
    pages = [("dashboard-admin", "/dashboard"), ("bookings", "/bookings?status=pending"),
             ("team", "/company/members?returnTo=%2Fbookings%2F5"), ("orders", "/orders?stage=active")]
    cases = [(f"{label}-{width}-{theme}", "company_admin", path, width, theme)
             for label, path in pages for width in (1440, 390) for theme in ("light", "dark")]
    cases += [
        ("dashboard-photographer-1440-light", "photographer", "/dashboard", 1440, "light"),
        ("dashboard-staff-390-dark", "staff", "/dashboard", 390, "dark"),
        ("company-pending-390-light", "create-pending", "/company/status", 390, "light"),
        ("platform-1440-dark", "platform", "/platform/companies", 1440, "dark"),
        ("dashboard-blocked-390-light", "company_admin", "/dashboard", 390, "light", "unbookable"),
        ("dashboard-empty-1440-light", "company_admin", "/dashboard", 1440, "light", "empty"),
        ("dashboard-error-390-dark", "company_admin", "/dashboard", 390, "dark", "error"),
    ]
    for case in cases:
        result = capture(*case)
        report["cases"].append(result)
        MANIFEST.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"id": result["id"], "status": result["status"], "overflow": result.get("horizontalOverflow"),
            "exceptions": len(result.get("uncaughtExceptions", [])), "error": result.get("detail")}), flush=True)
    report["sourceHashesAfter"] = source_hashes()
    report["sourceStableDuringCapture"] = before == report["sourceHashesAfter"]
    report["summary"] = {"requested": len(cases), "captured": sum(row["status"] == "CAPTURED" for row in report["cases"]),
        "overflowCases": [row["id"] for row in report["cases"] if row.get("horizontalOverflow")],
        "exceptionCases": [row["id"] for row in report["cases"] if row.get("uncaughtExceptions")],
        "unverifiedCases": [row["id"] for row in report["cases"] if row["status"] != "CAPTURED"],
        "apiWritesAttempted": sum(len(row.get("attemptedWrites", [])) for row in report["cases"])}
    report["completedAt"] = datetime.now(UTC).isoformat()
    MANIFEST.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"]), flush=True)


if __name__ == "__main__":
    main()
