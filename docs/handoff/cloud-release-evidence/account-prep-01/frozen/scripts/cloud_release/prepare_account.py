"""Holder-operated loopback page over one pinned, bounded, in-memory SSH RPC."""

import argparse
import getpass
import hashlib
import hmac
import json
import re
import secrets
import socket
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from scripts.cloud_release import preflight as common

ROOT = common.ROOT
SCOPE = ROOT / "deploy/cloud-release/ACCOUNT_PREPARATION_SCOPE.md"
GUARD = ROOT / "deploy/cloud-release/remote_build.py"
HELPER = ROOT / "deploy/cloud-release/account_prep_helper.py"
HOST = ROOT / "deploy/cloud-release/account_prep_host.py"
UI = ROOT / "deploy/cloud-release/account-prep"
LOGO = ROOT / "frontend/src/assets/brand/logo-nav.webp"
TIMEOUT = 1200


def bound_files():
    return [Path(__file__), Path(common.__file__), GUARD, HELPER, HOST, SCOPE, LOGO,
            *(UI / name for name in ("index.html", "ui.css", "ui.js"))]


def command(plan):
    source = "import types\nGUARD=types.ModuleType('lf_account_guard')\n"
    source += "exec(" + repr(GUARD.read_text(encoding="utf-8")) + ",GUARD.__dict__)\n"
    source += HOST.read_text(encoding="utf-8")
    source += "\nmain(" + repr(plan["remote"]) + ", GUARD, " + repr(HELPER.read_text(encoding="utf-8")) + ")\n"
    compile(source, "account-preparation-host", "exec")
    return common.remote_command(source)


def prepare(out):
    common.require(not out.exists(), "NEW_PREPARATION_DIRECTORY_REQUIRED")
    # Approved holder supplied this phone; only a one-way digest is sealed here.
    import getpass as private_input

    phone = private_input.getpass("Approved account phone (+86, not echoed or saved): ").strip()
    common.require(re.fullmatch(r"\+86158\d{4}2836", phone), "APPROVED_EXISTING_PHONE_REQUIRED")
    now = datetime.now(UTC)
    origin = ROOT / "docs/handoff/cloud-release-evidence/pg-resume-01/plan.json"
    origin_plan = json.loads(origin.read_text())["remote"]
    params = {"userID": 5, "phoneSHA256": hashlib.sha256(phone.encode()).hexdigest(),
              "oldSource": "32e5191f538f06bff24a249acaaee7eea4675db9a0383962665c77898c4b5781",
              "database": "lensflow_s1_de6826c95049bd23_app", "pilotID": "roadshow-" + secrets.token_hex(8),
              "issuedAt": now.isoformat(), "expiresAt": (now + timedelta(seconds=TIMEOUT)).isoformat()}
    phone = None
    plan = {"schemaVersion": 1, "operation": "HOLDER_FIRST_PASSWORD_PREPARATION",
            "ssh": {"host": common.HOST, "hostKey": common.HOST_KEY, "user": "root", "port": 22},
            "maxSSHConnections": 1, "maxAuthentications": 1, "automaticRetry": False,
            "maxSMS": 1, "timeoutSeconds": TIMEOUT, "rolePromotion": False,
            "sourceMigration": False, "serviceReplacement": False,
            "bindings": {str(p.relative_to(ROOT)).replace("\\", "/"): common.digest(p) for p in bound_files()},
            "originPlanSHA256": common.digest(origin),
            "remote": {"hostGuard": origin_plan["hostGuard"], "params": params}}
    command(plan)
    out.mkdir(parents=True)
    common.write_new(out / "plan.json", plan)
    common.write_new(out / "grant.template.json", {
        "approved": False, "planSHA256": common.digest(out / "plan.json"),
        "scopeSHA256": common.digest(SCOPE), "issuedAt": params["issuedAt"], "expiresAt": params["expiresAt"],
        "humanReference": "USER_ACCEPTED_HOLDER_PAGE_MAX_ONE_SMS_NO_PROMOTION",
        "maxSSHConnections": 1, "maxAuthentications": 1, "maxSMS": 1,
        "rolePromotion": False, "sourceMigration": False, "serviceReplacement": False,
    })
    for p in bound_files():
        target = out / "frozen" / p.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(p.read_bytes())
    print(json.dumps({"status": "PREPARATION_PLAN_FROZEN", "planSHA256": common.digest(out / "plan.json")}))


def load(out):
    plan = json.loads((out / "plan.json").read_text())
    grant = json.loads((out / "grant.json").read_text())
    common.require(plan["bindings"] == {str(p.relative_to(ROOT)).replace("\\", "/"): common.digest(p)
                                        for p in bound_files()}, "PREPARATION_SOURCE_CHANGED")
    common.require(plan["ssh"] == {"host": common.HOST, "hostKey": common.HOST_KEY, "user": "root", "port": 22}
                   and plan["maxSSHConnections"] == plan["maxAuthentications"] == plan["maxSMS"] == 1
                   and plan["automaticRetry"] is False and plan["rolePromotion"] is False
                   and plan["sourceMigration"] is False and plan["serviceReplacement"] is False,
                   "PREPARATION_BOUNDARY_CHANGED")
    common.require(grant.get("approved") is True and grant.get("planSHA256") == common.digest(out / "plan.json")
                   and grant.get("scopeSHA256") == common.digest(SCOPE)
                   and grant.get("maxSMS") == grant.get("maxSSHConnections") == grant.get("maxAuthentications") == 1
                   and grant.get("rolePromotion") is False and grant.get("sourceMigration") is False
                   and grant.get("serviceReplacement") is False, "EXACT_PREPARATION_APPROVAL_REQUIRED")
    params = plan["remote"]["params"]
    start, end = common.utc(params["issuedAt"]), common.utc(params["expiresAt"])
    common.require(grant["issuedAt"] == params["issuedAt"] and grant["expiresAt"] == params["expiresAt"]
                   and 0 < (end - start).total_seconds() <= TIMEOUT
                   and start <= datetime.now(UTC) < end - timedelta(seconds=60), "PREPARATION_WINDOW_EXPIRED")
    return plan


def public_result(value):
    common.require(isinstance(value, dict) and type(value.get("ok")) is bool, "INVALID_RPC_RESPONSE")
    if not value["ok"]:
        common.require(set(value) == {"ok", "code"} and isinstance(value["code"], str)
                       and re.fullmatch(r"[A-Z0-9_]{1,80}", value["code"]), "INVALID_RPC_ERROR")
        return value
    common.require(set(value) == {"ok", "data"} and isinstance(value["data"], dict), "INVALID_RPC_RESPONSE")
    allowed = {"ready", "maskedPhone", "canInitialize", "initialized", "role", "smsAttempted", "maxSMS",
               "expiresAt", "sent", "delivery", "promoted", "publicLoginVerified"}
    common.require(set(value["data"]) <= allowed, "PRIVATE_RPC_FIELD_REJECTED")
    for key, item in value["data"].items():
        if key == "maskedPhone":
            common.require(isinstance(item, str) and re.fullmatch(r"\+86158\*{4}2836", item), "MASKED_IDENTITY_REQUIRED")
        elif key in {"role", "delivery", "expiresAt"}:
            common.require(isinstance(item, str) and len(item) <= 64
                           and re.fullmatch(r"[A-Za-z0-9_:+.\-]+", item), "RPC_VALUE_REJECTED")
        else:
            common.require(type(item) is bool or key == "maxSMS" and type(item) is int and item == 1,
                           "RPC_VALUE_REJECTED")
    return value


class RPC:
    def __init__(self, channel, deadline, receipt):
        self.channel = channel
        self.reader = channel.makefile("rb")
        self.deadline, self.receipt = deadline, receipt
        self.lock = threading.Lock()
        self.counts = {"status": 0, "send": 0, "initialize": 0}
        self.initialized = False
        self.failed = False

    def call(self, op, body):
        with self.lock:
            if self.initialized:
                return {"ok": False, "code": "PREPARATION_FINISHED"}
            if self.failed or datetime.now(UTC) >= self.deadline:
                return {"ok": False, "code": "PREPARATION_EXPIRED"}
            self.counts[op] += 1
            if self.counts[op] > {"status": 20, "send": 1, "initialize": 5}[op]:
                return {"ok": False, "code": "OPERATION_BUDGET"}
            try:
                self.channel.sendall(json.dumps({"op": op, **body}, ensure_ascii=True).encode() + b"\n")
                raw = self.reader.readline(8193)
                common.require(raw and len(raw) <= 8192 and raw.endswith(b"\n"), "RPC_CHANNEL_CLOSED")
                result = public_result(json.loads(raw))
                if result.get("ok") and result.get("data", {}).get("initialized"):
                    self.initialized = True
                self.receipt(op, result, self.counts)
                return result
            except Exception:  # noqa: BLE001 - unknown committed outcomes must not replay.
                # Never replay a paid send or a possibly committed password transaction.
                self.failed = True
                result = {"ok": False, "code": "RPC_RESULT_UNKNOWN"}
                self.receipt(op, result, self.counts)
                return result
            finally:
                body = None


def handler_for(rpc, csrf):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, *_):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(15)

        def valid_host(self):
            return self.headers.get_all("Host") == [f"127.0.0.1:{self.server.server_port}"]

        def send(self, code, body, kind="application/json; charset=utf-8"):
            if isinstance(body, dict):
                body = json.dumps(body).encode()
            self.send_response(code)
            for key, value in {"Content-Type": kind, "Content-Length": str(len(body)),
                               "Cache-Control": "no-store, max-age=0", "Pragma": "no-cache",
                               "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                               "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}.items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.valid_host():
                self.send(403, {"ok": False, "code": "HOST_REJECTED"})
                return
            assets = {"/": (UI / "index.html", "text/html; charset=utf-8"),
                      "/ui.css": (UI / "ui.css", "text/css; charset=utf-8"),
                      "/ui.js": (UI / "ui.js", "text/javascript; charset=utf-8"),
                      "/logo.webp": (LOGO, "image/webp")}
            if self.path not in assets:
                self.send(404, {"ok": False, "code": "NOT_FOUND"})
                return
            path, kind = assets[self.path]
            content = path.read_bytes()
            if self.path == "/ui.js":
                content = ("const CSRF=" + json.dumps(csrf) + ";\n").encode() + content
            self.send(200, content, kind)

        def do_POST(self):
            origin = f"http://127.0.0.1:{self.server.server_port}"
            if (not self.valid_host() or self.headers.get_all("Origin") != [origin]
                or self.headers.get_all("Content-Type") != ["application/json"]
                or self.headers.get("Transfer-Encoding") is not None
                or not hmac.compare_digest(self.headers.get("X-Preparation-CSRF", ""), csrf)):
                self.send(403, {"ok": False, "code": "ORIGIN_OR_CSRF_REJECTED"})
                return
            routes = {"/api/status": "status", "/api/send": "send", "/api/initialize": "initialize"}
            if self.path not in routes:
                self.send(404, {"ok": False, "code": "NOT_FOUND"})
                return
            body = None
            try:
                length = self.headers.get_all("Content-Length")
                common.require(length is not None and len(length) == 1 and length[0].isdigit()
                               and 0 < int(length[0]) <= 8192, "REQUEST_TOO_LARGE")
                body = json.loads(self.rfile.read(int(length[0])))
                # Validate before forwarding. No destination/user/command fields allowed.
                import importlib.util

                spec = importlib.util.spec_from_file_location("prep_validation", HELPER)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                op = routes[self.path]
                module.validate_request({"op": op, **body} if isinstance(body, dict) and "op" not in body else None)
                self.send(200, rpc.call(op, body))
            except Exception:  # noqa: BLE001 - discard malformed/private request details.
                self.send(422, {"ok": False, "code": "INVALID_REQUEST"})
            finally:
                body = None

    return Handler


def serve(out):
    import paramiko

    plan = load(out)
    common.require(not (out / "connection-start.json").exists(), "CONSUMED_CONNECTION_NO_RETRY")
    common.require(sys.stdin.isatty(), "TTY_REQUIRED")
    password = getpass.getpass("Account preparation: root SSH password once (not echoed or saved): ")
    common.require(bool(password), "EMPTY_PASSWORD")
    load(out)
    common.write_new(out / "connection-start.json", {"at": datetime.now(UTC).isoformat(),
                     "planSHA256": common.digest(out / "plan.json"), "connection": 1, "automaticRetry": False})
    transport = sock = channel = server = timer = None
    rpc = None
    event_number = 0
    reason = "PREPARATION_NOT_COMPLETED"

    def receipt(op, result, counts):
        nonlocal event_number
        event_number += 1
        common.write_new(out / f"event-{event_number:03}.json", {"at": datetime.now(UTC).isoformat(),
                         "operation": op, "result": result, "counts": counts.copy()})

    deadline = common.utc(plan["remote"]["params"]["expiresAt"])
    try:
        sock = socket.create_connection((common.HOST, 22), timeout=10)
        transport = paramiko.Transport(sock)
        transport.get_security_options().key_types = ("ssh-ed25519",)
        transport.start_client(timeout=12)
        common.pinned_key(transport.get_remote_server_key())
        transport.auth_timeout = 20
        transport.auth_password("root", password, fallback=False)
        password = None
        common.require(transport.is_authenticated(), "AUTHENTICATION_FAILED")
        channel = transport.open_session(timeout=10)
        channel.settimeout(45)
        channel.exec_command(command(plan))
        rpc = RPC(channel, deadline, receipt)
        status = rpc.call("status", {})
        common.require(status.get("ok") and status["data"].get("ready")
                       and status["data"].get("canInitialize"), "ACCOUNT_PREPARATION_ADMISSION_FAILED")
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(rpc, secrets.token_urlsafe(32)))
        server.daemon_threads = True
        url = f"http://127.0.0.1:{server.server_port}/"
        common.write_new(out / "page.json", {"url": url, "expiresAt": deadline.isoformat(),
                         "maskedPhone": status["data"]["maskedPhone"], "maxSMS": 1})
        print(json.dumps({"status": "HOLDER_PAGE_READY", "url": url, "expiresAt": deadline.isoformat()}), flush=True)
        remaining = max(1, (deadline - datetime.now(UTC)).total_seconds())
        def expire():
            channel.close()
            transport.close()

        timer = threading.Timer(remaining, expire)
        timer.daemon = True
        timer.start()
        server.timeout = 0.5
        while datetime.now(UTC) < deadline and not rpc.initialized and not rpc.failed:
            server.handle_request()
        reason = "HOLDER_FIRST_PASSWORD_SAVED" if rpc.initialized else "PREPARATION_EXPIRED_OR_CHANNEL_FAILED"
        # Let the holder see the response before closing the page endpoint.
        if rpc.initialized:
            time.sleep(2)
    except Exception as error:  # noqa: BLE001 - sanitize secret-bearing library errors.
        reason = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
    finally:
        password = None
        if server is not None:
            server.server_close()
        if timer is not None:
            timer.cancel()
        if channel is not None:
            channel.close()
        if transport is not None:
            transport.close()
        if sock is not None:
            sock.close()
        common.write_new(out / "result.json", {"status": reason, "connectionClosed": True,
                         "counts": rpc.counts if rpc else {}, "initialized": rpc.initialized if rpc else False,
                         "rolePromotion": False, "sourceMigration": False, "serviceReplacement": False,
                         "publicPasswordLoginVerified": False, "at": datetime.now(UTC).isoformat()})
    print(json.dumps({"status": reason, "connectionClosed": True}))
    return 0 if rpc and rpc.initialized else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "serve"])
    parser.add_argument("--out", default=str(ROOT / "docs/handoff/cloud-release-evidence/account-prep-01"))
    args = parser.parse_args()
    out = common.evidence_path(args.out)
    try:
        return prepare(out) if args.action == "prepare" else serve(out)
    except Exception as error:  # noqa: BLE001 - refuse locally without private diagnostics.
        reason = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
        print(json.dumps({"status": "LOCAL_REFUSAL", "reason": reason}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
