"""Fresh one-shot owned-PG-copy login gate, holder password via loopback only."""

import argparse
import ast
import getpass
import importlib.util
import json
import re
import secrets
import socket
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

from scripts.cloud_release import preflight as common
from scripts.cloud_release import prepare_account as local_ui

ROOT = common.ROOT
FILES = {"GUARD": ROOT / "deploy/cloud-release/remote_build.py",
         "PG_RUNNER": ROOT / "deploy/cloud-release/remote_pg.py",
         "PROOF": ROOT / "deploy/cloud-release/phone_reconciliation.py",
         "REMOTE": ROOT / "deploy/cloud-release/admin_copy_remote.py",
         "AUTH": ROOT / "deploy/cloud-release/clone_admin_auth.py"}
SCOPE = ROOT / "deploy/cloud-release/ADMIN_COPY_SCOPE.md"
UI = ROOT / "deploy/cloud-release/admin-access"
ORIGIN = ROOT / "docs/handoff/cloud-release-evidence/pg-final-01"
PREP = ROOT / "docs/handoff/cloud-release-evidence/account-prep-01"
TIMEOUT = 3600


def sources():
    return [*FILES.values(), SCOPE, Path(__file__), Path(common.__file__), Path(local_ui.__file__),
            UI / "index.html", UI / "ui.js", local_ui.UI / "ui.css", local_ui.LOGO]


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


def command(plan):
    body = "import sys,types\n"
    for name in ("GUARD", "PG_RUNNER", "REMOTE"):
        text = FILES[name].read_text(encoding="utf-8")
        if name == "GUARD":
            text = selected_definitions(text, {"require", "run", "digest", "host_guard"})
            text = ("import hashlib,json,os,re,socket,subprocess\nfrom pathlib import Path\n"
                    "DOCKER=['/usr/bin/docker','--host','unix:///run/docker.sock']\n"
                    "PROJECT='lensflow_s1_de6826c95049bd23'\nROOT=Path('/opt/lensflow-staging-v3')\n" + text)
        elif name == "PG_RUNNER":
            tree = ast.parse(text)
            cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "RealIO")
            methods = {"__init__", "query_json", "capture_private_connection"}
            lines = text.splitlines(keepends=True)
            class_text = "class RealIO:\n" + "".join("".join(lines[n.lineno-1:n.end_lineno]) for n in cls.body
                                                      if isinstance(n, ast.FunctionDef) and n.name in methods)
            text = ("import json,subprocess\nDOCKER=['/usr/bin/docker','--host','unix:///run/docker.sock']\n"
                    + selected_definitions(text, {"require", "run"}) + class_text)
        compile(text, name, "exec")
        body += name + "=types.ModuleType(" + repr("lf_copy_" + name) + ");sys.modules[" + name + ".__name__]=" + name + "\n"
        body += "exec(" + repr(text) + "," + name + ".__dict__)\n"
    body += "REMOTE.main(" + repr(plan["remote"]) + ",GUARD,PG_RUNNER,None," + repr(FILES["AUTH"].read_text(encoding="utf-8")) + "," + repr(FILES["PROOF"].read_text(encoding="utf-8")) + ")\n"
    return common.remote_command(body)


def selected_definitions(text, names):
    tree = ast.parse(text)
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    common.require({node.name for node in functions} == names, "COPY_FROZEN_FUNCTION_MISSING")
    lines = text.splitlines(keepends=True)
    return "\n".join("".join(lines[node.lineno-1:node.end_lineno]) for node in functions) + "\n"


def prepare(out, *, resume=False):
    common.require(not out.exists(), "NEW_COPY_GATE_EVIDENCE_REQUIRED")
    pg_plan = json.loads((ORIGIN / "plan.json").read_text())
    pg_result = json.loads((ORIGIN / "result.json").read_text())
    common.require(pg_result["status"] == "SCHEMA_RESTORE_VERIFIED_ADMIN_ACCESS_NOT_VERIFIED"
                   and pg_result["originalServicesVerified"] is True, "REAL_RESTORE_REQUIRED")
    proof_module = module(FILES["PROOF"], "lf_prepare_phone_proof")
    proof = proof_module.build_proof(
        (PREP / "plan.json").read_bytes(), (PREP / "result.json").read_bytes(),
        (PREP / "event-003.json").read_bytes(), (PREP / "event-004.json").read_bytes(),
        expected_plan_sha256="ee5252673fdad6710ba93ed27c8e32e0aa90ff5c9d8e9f89b97c52016ef2eeda")
    now = datetime.now(UTC)
    plan = {"schemaVersion": 1, "operation": "OWNED_COPY_HOLDER_PASSWORD_GATE", "maxSSHConnections": 1,
            "maxAuthentications": 1, "automaticRetry": False, "timeoutSeconds": TIMEOUT,
            "sourceMigration": False, "sourcePromotion": False, "serviceReplacement": False, "providerCalls": 0,
            "bindings": {str(p.relative_to(ROOT)).replace("\\", "/"): common.digest(p) for p in sources()},
            "pgPlanSHA256": common.digest(ORIGIN / "plan.json"), "pgResultSHA256": common.digest(ORIGIN / "result.json"),
            "clockDiagnosticSHA256": common.digest(ROOT / "docs/handoff/cloud-release-evidence/copy-time-diag-01/result.json"),
            "remote": {"pg": pg_plan["remote"], "backupSHA256": pg_result["backup"]["sha256"], "proof": proof,
                       "operatorSHA256": pg_plan["remote"]["hostGuard"]["operatorSHA256"],
                       "nonce": secrets.token_hex(8), "issuedAt": now.isoformat(),
                       "expiresAt": (now + timedelta(seconds=TIMEOUT)).isoformat()}}
    if resume:
        previous = ROOT / "docs/handoff/cloud-release-evidence/admin-copy-02"
        old_plan = json.loads((previous / "plan.json").read_text())
        old_result = json.loads((previous / "result.json").read_text())
        old_status = json.loads((previous / "event-001.json").read_text())
        common.require(old_result.get("connectionClosed") is True
                       and type(old_result.get("calls", {}).get("authenticate")) is int
                       and old_result["calls"]["authenticate"] == 0
                       and old_result.get("sourcePromoted") is False and old_result.get("sourceMigrated") is False
                       and old_result.get("servicesReplaced") is False
                       and old_status.get("result", {}).get("ok") is True
                       and old_status["result"]["data"].get("copyAdministratorPrepared") is True
                       and old_status["result"]["data"].get("proofSHA256") == proof["proofSHA256"]
                       and old_plan["remote"]["pg"]["pgPlan"]["restore_database"] == pg_plan["remote"]["pgPlan"]["restore_database"]
                       and old_plan["remote"]["proof"] == proof,
                       "EXACT_UNUSED_PREPARED_COPY_REQUIRED")
        plan["resumeOrigin"] = {name: common.digest(previous / name)
                                for name in ("plan.json", "result.json", "event-001.json")}
        plan["remote"]["resumePreparedCopy"] = True
        plan["remote"]["resumeReceipt"] = {"database": pg_plan["remote"]["pgPlan"]["restore_database"],
              "userID": proof["userID"], "proofSHA256": proof["proofSHA256"],
              "authenticationAttempts": 0, "previousConnectionClosed": True}
    frozen_command = command(plan)
    out.mkdir(parents=True)
    common.write_new(out / "plan.json", plan)
    common.write_new(out / "grant.template.json", {"approved": False, "planSHA256": common.digest(out / "plan.json"),
                     "issuedAt": plan["remote"]["issuedAt"], "expiresAt": plan["remote"]["expiresAt"],
                     "maxSSHConnections": 1, "maxAuthentications": 1, "providerCalls": 0,
                     "sourceMigration": False, "sourcePromotion": False, "serviceReplacement": False,
                     "userReference": "CURRENT_CLOUD_TASK_RECOVERY_AND_ADMIN_ACCESS_REQUIRED"})
    for p in sources():
        dest = out / "frozen" / p.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(p.read_bytes())
    print(json.dumps({"status": "COPY_PASSWORD_GATE_PLAN_FROZEN", "planSHA256": common.digest(out / "plan.json"),
                      "commandBytes": len(frozen_command)}))


def load(out):
    plan = json.loads((out / "plan.json").read_text())
    grant = json.loads((out / "grant.json").read_text())
    common.require(plan["bindings"] == {str(p.relative_to(ROOT)).replace("\\", "/"): common.digest(p) for p in sources()}
                   and plan["pgPlanSHA256"] == common.digest(ORIGIN / "plan.json")
                   and plan["pgResultSHA256"] == common.digest(ORIGIN / "result.json"), "COPY_FROZEN_SOURCE_CHANGED")
    common.require(plan["clockDiagnosticSHA256"] == common.digest(ROOT / "docs/handoff/cloud-release-evidence/copy-time-diag-01/result.json"),
                   "COPY_CLOCK_DIAGNOSTIC_CHANGED")
    if plan.get("resumeOrigin"):
        previous = ROOT / "docs/handoff/cloud-release-evidence/admin-copy-02"
        common.require(plan["remote"].get("resumePreparedCopy") is True
                       and plan["resumeOrigin"] == {name: common.digest(previous / name)
                                                   for name in ("plan.json", "result.json", "event-001.json")},
                       "COPY_RESUME_ORIGIN_CHANGED")
    common.require(grant["approved"] is True and grant["planSHA256"] == common.digest(out / "plan.json")
                   and grant["issuedAt"] == plan["remote"]["issuedAt"] and grant["expiresAt"] == plan["remote"]["expiresAt"]
                   and grant["maxSSHConnections"] == grant["maxAuthentications"] == 1
                   and grant["providerCalls"] == 0 and grant["sourceMigration"] is False
                   and grant["sourcePromotion"] is False and grant["serviceReplacement"] is False,
                   "EXACT_FRESH_COPY_GATE_AUTHORIZATION_REQUIRED")
    start, end = common.utc(grant["issuedAt"]), common.utc(grant["expiresAt"])
    common.require(0 < (end - start).total_seconds() <= TIMEOUT
                   and start <= datetime.now(UTC) < end - timedelta(seconds=60), "COPY_GATE_EXPIRED")
    return plan


def projection(value):
    common.require(isinstance(value, dict) and type(value.get("ok")) is bool, "COPY_RECEIPT_FORMAT")
    if not value["ok"]:
        common.require(set(value) == {"ok", "code"} and isinstance(value["code"], str)
                       and re.fullmatch(r"[A-Z0-9_]{1,80}", value["code"]), "COPY_PRIVATE_ERROR_REJECTED")
        return value
    allowed = {"ready", "maskedPhone", "copy", "sourcePromoted", "expiresAt", "copyAdministratorPrepared",
               "proofSHA256", "database", "source", "layer", "deployed_server_verified", "startup_policy_verified",
               "phone_trusted", "role", "user_id", "me_user_id", "password_login_status", "me_status",
               "platform_companies_status", "company_members_status", "orders_list_status", "order_detail_status",
               "logout_status", "old_token_status", "relogin_status", "relogin_logout_status"}
    allowed |= {"originalServicesVerified", "temporaryEnvRemoved", "copyAdministratorReused"}
    common.require(set(value) == {"ok", "data"} and isinstance(value["data"], dict)
                   and set(value["data"]) <= allowed, "COPY_PRIVATE_FIELD_REJECTED")
    common.require(len(json.dumps(value)) < 8192 and not any(x in json.dumps(value).lower()
                   for x in ('"password"', '"access_token"', '"openid"', '"phone"', '"email"')), "COPY_PRIVATE_VALUE_REJECTED")
    return value


class CopyRPC:
    def __init__(self, channel, deadline, receipt):
        self.channel, self.deadline, self.receipt = channel, deadline, receipt
        self.reader = channel.makefile("rb")
        self.lock = threading.Lock()
        self.calls = {"status": 0, "authenticate": 0}
        self.verified = self.failed = False

    def call(self, op, body):
        with self.lock:
            if self.failed or self.verified or datetime.now(UTC) >= self.deadline:
                return {"ok": False, "code": "COPY_GATE_CLOSED"}
            self.calls[op] += 1
            if self.calls[op] > {"status": 4, "authenticate": 3}[op]:
                return {"ok": False, "code": "COPY_GATE_BUDGET"}
            try:
                self.channel.sendall(json.dumps({"op": op, **body}).encode() + b"\n")
                raw = self.reader.readline(8193)
                common.require(raw and len(raw) <= 8192 and raw.endswith(b"\n"), "COPY_CHANNEL_CLOSED")
                result = projection(json.loads(raw))
                self.verified = bool(op == "authenticate" and result["ok"]
                                     and result["data"].get("old_token_status") == 401
                                     and result["data"].get("relogin_status") == 200
                                     and result["data"].get("originalServicesVerified") is True
                                     and result["data"].get("temporaryEnvRemoved") is True)
            except Exception:  # noqa: BLE001 - never retry an unknown request automatically.
                self.failed = True
                result = {"ok": False, "code": "COPY_RESULT_UNKNOWN"}
            self.receipt(op, result, self.calls)
            return result


def handler(rpc, csrf):
    class Handler(local_ui.handler_for(rpc, csrf)):
        def do_GET(self):
            assets = {"/": (UI / "index.html", "text/html; charset=utf-8"),
                      "/ui.js": (UI / "ui.js", "text/javascript; charset=utf-8"),
                      "/ui.css": (local_ui.UI / "ui.css", "text/css; charset=utf-8"),
                      "/logo.webp": (local_ui.LOGO, "image/webp")}
            if not self.valid_host() or self.path not in assets:
                self.send(404, {"ok": False, "code": "NOT_FOUND"})
                return
            file, kind = assets[self.path]
            body = file.read_bytes()
            if self.path == "/ui.js":
                body = ("const CSRF=" + json.dumps(csrf) + ";\n").encode() + body
            self.send(200, body, kind)

        def do_POST(self):
            import hmac

            body = None
            if (not self.valid_host() or self.headers.get_all("Origin") != [f"http://127.0.0.1:{self.server.server_port}"]
                or self.headers.get_all("Content-Type") != ["application/json"] or self.headers.get("Transfer-Encoding")
                or not hmac.compare_digest(self.headers.get("X-Preparation-CSRF", ""), csrf)):
                self.send(403, {"ok": False, "code": "COPY_ORIGIN_CSRF_REJECTED"})
                return
            try:
                sizes = self.headers.get_all("Content-Length")
                common.require(sizes and len(sizes) == 1 and sizes[0].isdigit() and 0 < int(sizes[0]) <= 4096, "COPY_INPUT_SIZE")
                body = json.loads(self.rfile.read(int(sizes[0])))
                if self.path == "/api/status":
                    common.require(body == {}, "COPY_INPUT_INVALID")
                    op = "status"
                elif self.path == "/api/authenticate":
                    common.require(isinstance(body, dict) and set(body) == {"password"}, "COPY_INPUT_INVALID")
                    module(FILES["AUTH"], "lf_copy_ui_validation").validate_password(body["password"])
                    op = "authenticate"
                else:
                    raise RuntimeError("COPY_ROUTE_NOT_ALLOWED")
                self.send(200, rpc.call(op, body))
            except Exception:  # noqa: BLE001 - redact all malformed credential bodies.
                self.send(422, {"ok": False, "code": "COPY_INPUT_INVALID"})
            finally:
                body = None

    return Handler


def serve(out):
    import paramiko

    plan = load(out)
    common.require(not (out / "connection-start.json").exists() and sys.stdin.isatty(), "COPY_CONNECTION_CONSUMED_OR_NO_TTY")
    password = getpass.getpass("Owned copy password gate: root SSH password once (not echoed): ")
    load(out)
    common.require(bool(password), "EMPTY_SSH_PASSWORD")
    common.write_new(out / "connection-start.json", {"at": datetime.now(UTC).isoformat(), "connection": 1,
                     "planSHA256": common.digest(out / "plan.json"), "automaticRetry": False})
    sock = transport = channel = server = timer = rpc = None
    count = 0
    result = {"status": "NOT_VERIFIED", "sourcePromoted": False, "sourceMigrated": False, "servicesReplaced": False}

    def receipt(op, value, calls):
        nonlocal count
        count += 1
        common.write_new(out / f"event-{count:03}.json", {"at": datetime.now(UTC).isoformat(),
                         "operation": op, "result": value, "calls": calls.copy()})

    try:
        sock = socket.create_connection((common.HOST, 22), timeout=10)
        transport = paramiko.Transport(sock)
        transport.get_security_options().key_types = ("ssh-ed25519",)
        transport.start_client(timeout=12)
        common.pinned_key(transport.get_remote_server_key())
        transport.auth_timeout = 20
        transport.auth_password("root", password, fallback=False)
        password = None
        common.require(transport.is_authenticated(), "COPY_AUTHENTICATION_FAILED")
        channel = transport.open_session(timeout=10)
        channel.settimeout(90)
        channel.exec_command(command(plan))
        deadline = common.utc(plan["remote"]["expiresAt"])
        rpc = CopyRPC(channel, deadline, receipt)
        first = rpc.call("status", {})
        common.require(first.get("ok") and first["data"].get("ready"), "COPY_GATE_ADMISSION_FAILED")
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler(rpc, secrets.token_urlsafe(32)))
        server.daemon_threads = True
        server.timeout = 0.5
        url = f"http://127.0.0.1:{server.server_port}/"
        operation_deadline = deadline - timedelta(seconds=120)
        common.write_new(out / "page.json", {"url": url, "expiresAt": operation_deadline.isoformat(),
                         "connectionExpiresAt": deadline.isoformat(), "maxPasswordAttempts": 3})
        timer = threading.Timer(max(1, (deadline - datetime.now(UTC)).total_seconds()), transport.close)
        timer.daemon = True
        timer.start()
        print(json.dumps({"status": "HOLDER_COPY_LOGIN_PAGE_READY", "url": url, "expiresAt": operation_deadline.isoformat()}), flush=True)
        while datetime.now(UTC) < deadline and not rpc.failed and not rpc.verified:
            server.handle_request()
        result["status"] = "OWNED_COPY_ADMIN_REQUEST_LAYER_VERIFIED" if rpc.verified else "NOT_VERIFIED"
        if rpc.verified:
            time.sleep(2)
    except Exception as error:  # noqa: BLE001 - only fixed diagnostic codes may leave here.
        result["reason"] = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
    finally:
        password = None
        if server:
            server.server_close()
        if timer:
            timer.cancel()
        if channel:
            channel.close()
        if transport:
            transport.close()
        if sock:
            sock.close()
        result.update(connectionClosed=True, calls=rpc.calls if rpc else {}, at=datetime.now(UTC).isoformat())
        common.write_new(out / "result.json", result)
    print(json.dumps({"status": result["status"], "connectionClosed": True}))
    return 0 if rpc and rpc.verified else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "prepare-resume", "serve"])
    parser.add_argument("--out", default=str(ROOT / "docs/handoff/cloud-release-evidence/admin-copy-01"))
    args = parser.parse_args()
    out = common.evidence_path(args.out)
    try:
        return prepare(out, resume=args.action == "prepare-resume") if args.action.startswith("prepare") else serve(out)
    except Exception as error:  # noqa: BLE001 - sanitize refusal before any connection.
        reason = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
        print(json.dumps({"status": "COPY_LOCAL_REFUSAL", "reason": reason}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
