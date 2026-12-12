"""Read-only current UI audit; protected routes use explicit synthetic replay.

No real login, SMS, backend write, database or server access. The current Vite
frontend is rendered in isolated Edge browser contexts. All API requests are
intercepted; only anonymous public directory GETs may continue in public mode.
"""
import base64
import hashlib
import json
import re
import sys
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
WEB = "http://127.0.0.1:5188"
STAMP = "2026-11-03T10:00:00Z"
JPEG = (ROOT / "backend/tests/fixtures/grace_hopper.jpg").read_bytes()
SOURCE_SHA = hashlib.sha256(JPEG).hexdigest()


class AuditBrowser:
    def __init__(self, profile, state="populated"):
        self.profile, self.state = profile, state
        self.n, self.session = 0, None
        self.responses, self.requests, self.exceptions = {}, [], []
        with urllib.request.urlopen("http://127.0.0.1:61250/json/version", timeout=5) as response:
            info = json.load(response)
        self.ws = connect(info["webSocketDebuggerUrl"], open_timeout=8, legacy=True)
        self.context = self.call("Target.createBrowserContext", {"disposeOnDetach": True})["browserContextId"]
        target = self.call("Target.createTarget", {"url": "about:blank", "browserContextId": self.context})["targetId"]
        self.session = self.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        self.call("Page.enable")
        self.call("Runtime.enable")
        self.call("Fetch.enable", {"patterns": [{"urlPattern": "*://*/api/v1/*", "requestStage": "Request"}]})
        self.call("Page.addScriptToEvaluateOnNewDocument", {"source": self.storage()})

    def send(self, method, params=None):
        self.n += 1
        message = {"id": self.n, "method": method, "params": params or {}}
        if self.session and not method.startswith("Target."):
            message["sessionId"] = self.session
        self.ws.send(json.dumps(message))
        return self.n

    def step(self, timeout=10):
        message = json.loads(self.ws.recv(timeout=timeout))
        if "id" in message:
            self.responses[message["id"]] = message
        elif message.get("sessionId") == self.session:
            if message.get("method") == "Fetch.requestPaused":
                self.respond(message["params"])
            elif message.get("method") == "Runtime.exceptionThrown":
                self.exceptions.append("uncaught-page-exception")

    def call(self, method, params=None):
        serial = self.send(method, params)
        while serial not in self.responses:
            self.step()
        result = self.responses.pop(serial)
        if "error" in result:
            raise RuntimeError("CDP_" + method)
        return result.get("result", {})

    def js(self, expression):
        result = self.call("Runtime.evaluate", {"expression": expression, "awaitPromise": True, "returnByValue": True})
        if "exceptionDetails" in result:
            raise RuntimeError("PAGE_EVALUATION_FAILED")
        return result["result"].get("value")

    def wait(self, expression, seconds=12):
        deadline = time.monotonic() + seconds
        while not self.js(expression):
            if time.monotonic() > deadline:
                raise RuntimeError("PAGE_STATE_TIMEOUT")
            time.sleep(.1)

    def storage(self):
        if self.profile == "public":
            return "localStorage.removeItem('access_token');localStorage.removeItem('user');"
        return ("localStorage.setItem('access_token','AUDIT_SYNTHETIC_INVALID_TOKEN');"
                "localStorage.setItem('user'," + json.dumps(json.dumps(self.user())) + ");")

    def user(self):
        return {"id": 7, "name": "审计样本成员", "role": "admin" if self.profile == "platform" else "photographer",
                "email": None, "created_at": STAMP}

    def company(self):
        status = "pending" if self.profile == "create-pending" else "rejected" if self.profile == "rejected" else "approved"
        return {"id": 3, "name": "审计样本摄影工作室", "description": "仅用于当前组件结构审计的合成资料",
                "contact_phone": None, "status": status, "founder_user_id": 7,
                "reviewed_by": None, "reviewed_at": None, "review_reason": "合成审核说明" if status == "rejected" else None,
                "created_at": STAMP, "updated_at": STAMP}

    def members(self):
        return [{"id": 9, "company_id": 3, "user_id": 7, "name": "审计样本管理员",
                 "role": "company_admin", "status": "active", "is_bookable": True,
                 "created_at": STAMP, "approved_at": STAMP},
                {"id": 10, "company_id": 3, "user_id": 8, "name": "审计样本待审员工",
                 "role": "staff", "status": "pending", "is_bookable": False,
                 "created_at": STAMP, "approved_at": None}]

    def orders(self):
        if self.state == "empty":
            return []
        states = ["ANALYZING", "WAITING_UPLOAD", "WAITING_SELECTION", "RETOUCHING", "WAITING_DELIVERY", "DELIVERED"]
        if self.profile == "photographer":
            states = states[:2]
        return [{"id": 37 + i, "company_id": 3, "booking_id": 5 + i, "client_id": 2,
                 "photographer_id": 7, "status": state, "created_at": STAMP, "updated_at": STAMP,
                 "archived_at": None} for i, state in enumerate(states)]

    def bookings(self):
        if self.state == "empty":
            return []
        return [{"id": 5, "company_id": 3, "client_id": 2, "photographer_id": None,
                 "shoot_type": "人像（审计样本）", "preferred_date": "2026-11-05", "contact_info": "合成资料",
                 "note": "审计样本，非真实预约", "location": "工作室", "duration_hours": 2,
                 "status": "pending", "created_at": STAMP, "updated_at": STAMP}]

    def photo(self, order_id=37):
        return {"id": 101, "order_id": order_id, "filename": "grace_hopper-audit-fixture.jpg",
                "storage_key": "audit-fixture-not-real-storage", "mime": "image/jpeg", "size_bytes": len(JPEG),
                "width": 512, "height": 600, "created_at": STAMP, "updated_at": STAMP}

    def rendition(self):
        return {"id": 71, "order_id": 37, "photo_id": 101, "version_no": 1, "draft_revision": 1,
                "parameters": {"schema_version": 1, "exposure_ev": 0, "contrast": 0, "saturation": 0},
                "source_sha256": SOURCE_SHA, "sha256": SOURCE_SHA, "state": "ready", "size_bytes": len(JPEG),
                "width": 512, "height": 600, "mime": "image/jpeg", "failure_code": None,
                "created_at": STAMP, "updated_at": STAMP}

    def fixture(self, path):
        if path == "/api/v1/auth/me":
            return 200, self.user()
        if path == "/api/v1/business/session":
            member = self.members()[0].copy()
            member["role"] = "staff" if self.profile == "staff" else "photographer" if self.profile == "photographer" else "company_admin"
            if self.profile in ("create-pending", "join-pending", "rejected"):
                member["status"] = "rejected" if self.profile == "rejected" else "pending"
            if self.profile == "join-pending":
                member["role"] = "staff"
            return 200, {"user": self.user(), "company": None if self.profile in ("unaffiliated", "platform") else self.company(),
                         "membership": None if self.profile in ("unaffiliated", "platform") else member,
                         "legacy_access_available": False}
        if path in ("/api/v1/bookings", "/api/v1/orders") and self.state == "error":
            return 503, {"code": "AUDIT_NETWORK_SAMPLE", "message": "审计样本服务暂不可用", "detail": "synthetic"}
        if path == "/api/v1/bookings": return 200, self.bookings()
        if path == "/api/v1/orders": return 200, self.orders()
        if path == "/api/v1/company/members": return 200, self.members()
        if path == "/api/v1/platform/companies": return 200, [{**self.company(), "status": "pending"}]
        if re.fullmatch(r"/api/v1/companies/\d+/photographers", path): return 200, [{"id": 7, "name": "审计样本管理员"}]
        if path == "/api/v1/companies": return 200, [self.company()]
        if re.fullmatch(r"/api/v1/bookings/\d+", path): return 200, self.bookings()[0]
        match = re.fullmatch(r"/api/v1/orders/(\d+)", path)
        if match:
            order = next((row for row in self.orders() if row["id"] == int(match[1])), None)
            return (200, order) if order else (404, {"code": "NOT_FOUND", "message": "Not found", "detail": "audit"})
        if re.fullmatch(r"/api/v1/orders/\d+/timeline", path): return 200, []
        match = re.fullmatch(r"/api/v1/orders/(\d+)/photos/catalog", path)
        if match: return 200, {"items": [self.photo(int(match[1]))], "has_more": False, "next_cursor": None}
        match = re.fullmatch(r"/api/v1/orders/(\d+)/photos/101/asset", path)
        if match: return 200, self.photo(int(match[1]))
        match = re.fullmatch(r"/api/v1/orders/(\d+)/photos", path)
        if match: return 200, [self.photo(int(match[1]))]
        if path.endswith("/metadata-facets"): return 200, {"cameras": [], "lenses": [], "capture_unknown_count": 0}
        if path.endswith("/analysis"): return 200, {"id": 11, "photo_id": 101, "sharpness_score": 120,
            "brightness_mean": 128, "highlight_ratio": .02, "shadow_ratio": .03, "suggestion": "need_review",
            "risk_level": "medium", "reviewed": False, "reviewer_id": None, "reviewed_at": None,
            "final_decision": "pending", "created_at": STAMP}
        if path == "/api/v1/renditions": return 200, [] if self.state == "empty" else [self.rendition()]
        match = re.fullmatch(r"/api/v1/orders/(\d+)/renditions", path)
        if match: return 200, [{**self.rendition(), "order_id": int(match[1])}]
        if path.endswith("/edit-draft"): return 200, {"photo_id": 101, "exists": False,
            "parameters": {"schema_version": 1, "exposure_ev": 0, "contrast": 0, "saturation": 0},
            "revision": 0, "source_sha256": SOURCE_SHA, "updated_at": None}
        if path.endswith("/retouch-tasks"): return 200, []
        if path.endswith("/selection-set"): return 404, {"code": "NOT_FOUND", "message": "No selection set", "detail": "audit sample"}
        if path.endswith("/delivery"): return 404, {"code": "NOT_FOUND", "message": "No delivery", "detail": "audit sample"}
        return 503, {"code": "AUDIT_UNSUPPORTED_READ", "message": "该读取未纳入合成回放", "detail": path}

    def respond(self, params):
        request = params["request"]
        method, path = request["method"], urlparse(request["url"]).path
        record = {"method": method, "path": path, "policy": "REPLAY_GET_ONLY"}
        self.requests.append(record)
        request_id = params["requestId"]
        if self.profile == "public" and method == "GET" and path == "/api/v1/companies":
            record["policy"] = "ANONYMOUS_PUBLIC_DIRECTORY_GET"
            self.send("Fetch.continueRequest", {"requestId": request_id})
            return
        headers = [{"name": "Cache-Control", "value": "no-store"}]
        if self.profile == "public" or method != "GET":
            status, body = 409, {"code": "READ_ONLY_AUDIT", "message": "本轮审计禁止业务提交", "detail": "not forwarded"}
            record["policy"] = "BLOCKED_NOT_FORWARDED"
        elif re.fullmatch(r"/api/v1/photos/\d+/(thumbnail|preview)", path) or re.fullmatch(r"/api/v1/orders/\d+/renditions/\d+/(thumbnail|content)", path):
            headers += [{"name": "Content-Type", "value": "image/jpeg"}, {"name": "X-Source-SHA256", "value": SOURCE_SHA},
                        {"name": "X-Source-Width", "value": "512"}, {"name": "X-Source-Height", "value": "600"}]
            self.send("Fetch.fulfillRequest", {"requestId": request_id, "responseCode": 200,
                "responseHeaders": headers, "body": base64.b64encode(JPEG).decode()})
            record["status"] = 200
            return
        else:
            status, body = self.fixture(path)
        record["status"] = status
        headers.append({"name": "Content-Type", "value": "application/json"})
        self.send("Fetch.fulfillRequest", {"requestId": request_id, "responseCode": status,
            "responseHeaders": headers, "body": base64.b64encode(json.dumps(body).encode()).decode()})

    def close(self):
        try: self.call("Target.disposeBrowserContext", {"browserContextId": self.context})
        finally: self.ws.close()


def capture(name, profile, path, width, theme="light", state="populated", action=None):
    page = AuditBrowser(profile, state)
    mode = "PUBLIC_CURRENT_UI" if profile == "public" else "RENDER_VERIFIED_SYNTHETIC_READ_ONLY"
    result = {"id": name, "profile": profile, "requestedPath": path, "width": width, "theme": theme,
              "evidenceMode": mode, "fixtureState": state if profile != "public" else None}
    try:
        page.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": 960, "deviceScaleFactor": 1, "mobile": width == 390})
        page.call("Page.navigate", {"url": WEB + path})
        page.wait("document.readyState==='complete'&&!!document.querySelector('h1')")
        page.wait("!document.body.textContent.includes('正在核验')")
        if action:
            page.js("[...document.querySelectorAll('button')].find(e=>e.textContent.trim()===" + json.dumps(action) + ").click()")
        if page.js("document.querySelector('.lf-material')?.dataset.theme") != theme:
            page.js("document.querySelector('button[aria-label*=模式]')?.click()")
        # Give effects/data requests time to settle, servicing Fetch notifications.
        for _ in range(10):
            page.js("document.body.textContent.length")
            time.sleep(.12)
        if state == "error":
            page.wait("document.body.textContent.includes('订单概览加载失败')&&document.body.textContent.includes('预约加载失败')", seconds=15)
        image = page.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True})
        (OUT / (name + ".png")).write_bytes(base64.b64decode(image["data"]))
        result.update(status="CAPTURED", finalPath=page.js("location.pathname+location.search"),
            viewport=page.js("({innerWidth,scrollWidth:document.documentElement.scrollWidth,scrollHeight:document.documentElement.scrollHeight})"),
            headings=page.js("[...document.querySelectorAll('h1,h2,h3')].map(e=>e.textContent.trim())"),
            navigation=page.js("[...document.querySelectorAll('nav[aria-label=主导航] a')].map(e=>({label:e.textContent.trim(),href:e.getAttribute('href'),current:e.getAttribute('aria-current')}))"),
            actions=page.js("[...document.querySelectorAll('main button,main a')].map(e=>({label:e.textContent.trim().slice(0,100),href:e.getAttribute('href'),disabled:!!e.disabled})).slice(0,100)"),
            text=page.js("document.body.innerText"),
            uncaughtExceptions=page.exceptions, apiRequests=page.requests, screenshot=name + ".png")
    except Exception as error:
        result.update(status="NOT_VERIFIED", error=type(error).__name__, detail=str(error)[:200])
    finally:
        page.close()
    return result


def main():
    cases = [
        ("01-landing-1440-dark", "public", "/", 1440, "dark"),
        ("02-landing-390-light", "public", "/", 390),
        ("03-login-1440-light", "public", "/login", 1440),
        ("04-login-390-dark", "public", "/login", 390, "dark"),
        ("05-register-join-1440-light", "public", "/register", 1440),
        ("06-register-join-390-dark", "public", "/register", 390, "dark"),
        ("07-register-create-1440-light", "public", "/register", 1440, "light", "populated", "创建新公司"),
        ("08-register-create-390-dark", "public", "/register", 390, "dark", "populated", "创建新公司"),
        ("09-unaffiliated-1440-light", "unaffiliated", "/company/status", 1440),
        ("10-create-pending-1440-light", "create-pending", "/company/status", 1440),
        ("11-create-pending-390-dark", "create-pending", "/company/status", 390, "dark"),
        ("12-join-pending-390-light", "join-pending", "/company/status", 390),
        ("13-rejected-390-light", "rejected", "/company/status", 390),
        ("14-dashboard-admin-1440-dark", "company_admin", "/dashboard", 1440, "dark"),
        ("15-dashboard-admin-390-light", "company_admin", "/dashboard", 390),
        ("16-dashboard-photographer-1440-light", "photographer", "/dashboard", 1440),
        ("17-dashboard-staff-1440-light", "staff", "/dashboard", 1440),
        ("18-staff-write-denied-390-light", "staff", "/orders/37/analysis", 390),
        ("19-dashboard-empty-1440-light", "company_admin", "/dashboard", 1440, "light", "empty"),
        ("20-dashboard-error-390-light", "company_admin", "/dashboard", 390, "light", "error"),
        ("21-bookings-1440-light", "company_admin", "/bookings", 1440),
        ("22-bookings-390-dark", "company_admin", "/bookings", 390, "dark"),
        ("23-booking-detail-1440-light", "company_admin", "/bookings/5", 1440),
        ("24-orders-1440-dark", "company_admin", "/orders?stage=active", 1440, "dark"),
        ("25-orders-390-light", "company_admin", "/orders?stage=active", 390),
        ("26-order-detail-1440-light", "company_admin", "/orders/37", 1440),
        ("27-order-detail-390-dark", "company_admin", "/orders/37", 390, "dark"),
        ("28-team-1440-light", "company_admin", "/company/members", 1440),
        ("29-team-390-dark", "company_admin", "/company/members", 390, "dark"),
        ("30-company-active-390-light", "company_admin", "/company/status", 390),
        ("31-platform-1440-dark", "platform", "/platform/companies", 1440, "dark"),
        ("32-platform-390-light", "platform", "/platform/companies", 390),
        ("33-analysis-1440-light", "company_admin", "/orders/37/analysis", 1440),
        ("34-retouch-empty-390-light", "company_admin", "/orders/37/retouch", 390),
        ("35-delivery-1440-light", "company_admin", "/orders/41/delivery", 1440),
        ("36-anonymous-dashboard-390-light", "public", "/dashboard", 390),
    ]
    report = {"observedAt": datetime.now(UTC).isoformat(), "origin": WEB,
              "browser": "Existing isolated Edge via local CDP 61250",
              "primaryBrowserToolFailure": "failed to write kernel assets: system cannot find path (os error 3)",
              "realLoginUsed": False, "realCredentialsUsed": False, "remoteSSHConnections": 0,
              "backendWritesForwarded": 0, "publicAnonymousDirectoryGETOnly": True,
              "protectedScreensAreSynthetic": True, "cases": []}
    if sys.argv[1:] == ["--supplement"]:
        report = json.loads((OUT / "browser-manifest.json").read_text(encoding="utf-8"))
        (OUT / "browser-attempt-02-before-supplement.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        cases = [
            ("20-dashboard-error-390-light", "company_admin", "/dashboard", 390, "light", "error"),
            ("35-delivery-1440-light", "company_admin", "/orders/41/delivery", 1440),
            ("37-photo-editor-1440-dark", "company_admin", "/orders/37/photos/101/edit?from=order", 1440, "dark"),
            ("38-photo-editor-390-light", "company_admin", "/orders/37/photos/101/edit?from=order", 390),
            ("39-rendition-library-1440-light", "company_admin", "/delivery-library", 1440),
        ]
        report["supplementObservedAt"] = datetime.now(UTC).isoformat()
    for case in cases:
        result = capture(*case)
        report["cases"] = [row for row in report["cases"] if row["id"] != result["id"]]
        report["cases"].append(result)
        (OUT / "browser-manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"id": result["id"], "status": result["status"], "finalPath": result.get("finalPath"), "error": result.get("detail")}), flush=True)


if __name__ == "__main__":
    main()
