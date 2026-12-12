"""Freeze and execute one existing-project API/Web release over one pinned SSH.

Public operator source is SHA-checked over stdin, avoiding shell length limits.
Approved phone values use a separate encrypted stdin packet, never argv/files.
"""

import argparse
import getpass
import hashlib
import importlib.util
import json
import re
import secrets
import socket
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

from scripts.cloud_release import package_api, package_web
from scripts.cloud_release import preflight as common

ROOT = common.ROOT
DIR = ROOT / "deploy/cloud-release"
SCOPE = DIR / "CUTOVER_SCOPE.md"
SOURCES = {"GUARD": DIR / "remote_build.py", "PG": DIR / "pg_rehearsal.py",
           "RUNNER": DIR / "remote_pg.py", "PROOF": DIR / "phone_reconciliation.py",
           "LIVE": DIR / "live_migration.py", "SWITCH": DIR / "api_switch.py",
           "WEB": DIR / "web_publish.py", "MAIN": DIR / "cutover_remote.py"}
WEB = ROOT / "artifacts/cloud-release/web/20261110T122218154338Z-8288ec270bb8"
API = ROOT / "artifacts/cloud-release/api/20261110T122542537984Z-664da74c643c"
BASELINE = ROOT / "docs/handoff/cloud-release-evidence/preflight-01/result.json"
BUILD = ROOT / "docs/handoff/cloud-release-evidence/build-02"
CLONE = ROOT / "docs/handoff/cloud-release-evidence/admin-copy-03"
PG_ORIGIN = ROOT / "docs/handoff/cloud-release-evidence/pg-final-01/plan.json"
PREP = ROOT / "docs/handoff/cloud-release-evidence/account-prep-01"
TIMEOUT = 1500


def json_file(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(value, code):
    common.require(value, code)


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    sys.modules[name] = result
    spec.loader.exec_module(result)
    return result


def private_phones():
    raw = getpass.getpass("Three approved +86 phones, comma-separated (not echoed or saved): ")
    values = raw.strip().split(",")
    require(len(values) == len(set(values)) == 3
            and all(re.fullmatch(r"\+861[3-9][0-9]{9}", value) for value in values), "THREE_PRIVATE_PHONES_REQUIRED")
    require(re.fullmatch(r"\+86158[0-9]{4}2836", values[0])
            and re.fullmatch(r"\+86134[0-9]{4}2836", values[1])
            and re.fullmatch(r"\+86159[0-9]{4}6554", values[2]), "APPROVED_PHONE_ORDER_REQUIRED")
    return values


def verify_artifacts():
    api = json_file(API / "release.json")
    web = json_file(WEB / "release.json")
    current, extra = package_api.snapshot(ROOT)
    require(current["sourceSHA256"] == api["sourceSHA256"]
            and next(row["sha256"] for row in extra if row["path"] == package_api.OPERATOR) == api["operatorSHA256"],
            "DIRTY_TREE_API_DIFFERS_FROM_BUILT_RELEASE")
    require(package_web.source_snapshot(ROOT / "frontend") == web["sourceFiles"], "WEB_SOURCE_DIFFERS_FROM_FROZEN_BUILD")
    archive = WEB / "lensflow-cloud-web.tar"
    require(common.digest(archive) == web["archiveSHA256"] and archive.stat().st_size == web["archiveBytes"],
            "FROZEN_WEB_ARCHIVE_CHANGED")
    package_web.verify_archive(archive, web["outputs"])
    built = json_file(BUILD / "result.json")
    require(built["status"] == "REMOTE_API_IMAGE_BUILT_NOT_DEPLOYED"
            and built["sourceSHA256"] == api["sourceSHA256"] and built["sourceRuntimeVerified"] is True,
            "ACTUALLY_BUILT_API_REQUIRED")
    return api, web, built


def input_files():
    return [*SOURCES.values(), SCOPE, Path(__file__), Path(common.__file__),
            Path(package_api.__file__), Path(package_web.__file__), BASELINE,
            BUILD / "plan.json", BUILD / "result.json", PG_ORIGIN,
            CLONE / "plan.json", CLONE / "result.json", CLONE / "event-004.json",
            PREP / "plan.json", PREP / "result.json", PREP / "event-003.json", PREP / "event-004.json",
            API / "release.json", WEB / "release.json"]


def program(remote, action):
    require(action in {"initialize", "apply"}, "CUTOVER_ACTION_INVALID")
    body = "import sys,types\n"
    for name, path in SOURCES.items():
        source = path.read_text(encoding="utf-8")
        compile(source, name, "exec")
        body += name + "=types.ModuleType(" + repr("lf_cutover_" + name) + ");sys.modules[" + name + ".__name__]=" + name + "\n"
        body += "exec(" + repr(source) + "," + name + ".__dict__)\n"
    body += "MAIN.main(" + repr(remote) + "," + repr(action) + ",GUARD,PG,RUNNER,PROOF,LIVE,SWITCH,WEB)\n"
    data = body.encode()
    require(len(data) <= 512 * 1024, "CUTOVER_PROGRAM_TOO_LARGE")
    compile(body, "frozen-cloud-cutover", "exec")
    return data


def bootstrap(data):
    # Only numeric size and public SHA enter argv. All source bytes use stdin.
    body = ("import sys,hashlib;data=sys.stdin.buffer.read(" + str(len(data)) + ");"
            "assert len(data)==" + str(len(data)) + ";"
            "assert hashlib.sha256(data).hexdigest()==" + repr(sha(data)) + ";"
            "exec(compile(data,'sealed-cloud-cutover','exec'))")
    return common.remote_command(body)


def clone_gate():
    result_raw = (CLONE / "result.json").read_bytes().decode("utf-8")
    event_raw = (CLONE / "event-004.json").read_bytes().decode("utf-8")
    result, event = json.loads(result_raw), json.loads(event_raw)
    require(result["status"] == "OWNED_COPY_ADMIN_REQUEST_LAYER_VERIFIED" and result["connectionClosed"] is True
            and event["operation"] == "authenticate" and event["result"]["ok"] is True, "HOLDER_COPY_AUTH_REQUIRED")
    origin = json_file(PG_ORIGIN)["remote"]["pgPlan"]
    prepared = json_file(CLONE / "plan.json")["remote"]["proof"]
    return {"resultRaw": result_raw, "eventRaw": event_raw, "resultSHA256": sha(result_raw.encode()),
            "eventSHA256": sha(event_raw.encode()), "database": origin["restore_database"],
            "comment": "lensflow-cloud-release:" + origin["owner_marker"], "userID": prepared["userID"],
            "phoneSHA256": prepared["phoneSHA256"], "sourceSHA256": event["result"]["data"]["source"]}


def primary_assets(outputs, index_data):
    entry = next(row for row in outputs if row["path"] == "index.html")
    require(isinstance(index_data, bytes) and sha(index_data) == entry["sha256"], "FROZEN_ENTRY_DOCUMENT_CHANGED")
    class PrimaryParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.refs = set()
        def handle_starttag(self, tag, attributes):
            attrs = dict(attributes)
            if tag == "script" and attrs.get("src", "").endswith(".js"):
                self.refs.add(attrs["src"].lstrip("/"))
            if tag == "link" and "stylesheet" in attrs.get("rel", "").split() and attrs.get("href", "").endswith(".css"):
                self.refs.add(attrs["href"].lstrip("/"))
    parser = PrimaryParser()
    parser.feed(index_data.decode("utf-8"))
    refs = parser.refs
    result = [row for row in outputs if row["path"] in refs]
    require(len(result) == len(refs) and 1 <= len(refs) <= 3, "PRIMARY_WEB_ASSETS_REQUIRED")
    return result


def prepare(out):
    require(not out.exists() and sys.stdin.isatty(), "NEW_CUTOVER_DIRECTORY_AND_TTY_REQUIRED")
    api, web, built = verify_artifacts()
    proof_lib = module(SOURCES["PROOF"], "lf_freeze_cutover_proof")
    proof = proof_lib.build_proof((PREP / "plan.json").read_bytes(), (PREP / "result.json").read_bytes(),
        (PREP / "event-003.json").read_bytes(), (PREP / "event-004.json").read_bytes(),
        expected_plan_sha256="ee5252673fdad6710ba93ed27c8e32e0aa90ff5c9d8e9f89b97c52016ef2eeda")
    gate = clone_gate()
    phones = private_phones()
    hashes = [sha(value.encode()) for value in phones]
    require(hashes[0] == proof["phoneSHA256"], "REAL_SMS_ACCOUNT_BINDING_CHANGED")
    phones = None
    now = datetime.now(UTC)
    nonce, marker = secrets.token_hex(8), secrets.token_hex(16)
    directory = "cloud-" + api["sourceSHA256"][:12] + "-" + nonce[:8]
    baseline = json_file(BASELINE)["sections"]
    previous_pg = json_file(PG_ORIGIN)["remote"]
    pg = {**previous_pg, "nonce": nonce, "directory": directory}
    pg["pgPlan"] = {**previous_pg["pgPlan"], "restore_database": "lf_cr_restore_" + nonce,
                    "owner_marker": marker, "private_release_root": "/opt/lensflow-staging-v3/releases/" + directory,
                    "backup_path": "/opt/lensflow-staging-v3/releases/" + directory + "/private-backup/pg-" + nonce + "/source.dump"}
    pg.pop("resumeExistingCopy", None)
    pg.pop("expectedBackup", None)
    proof_source = SOURCES["PROOF"].read_text(encoding="utf-8")
    issued, expires = now.isoformat(), (now + timedelta(hours=4)).isoformat()
    migration = {"pg": pg, "proof": proof, "operatorSHA256": api["operatorSHA256"], "cloneGate": gate,
                 "phoneProofSource": proof_source, "phoneProofSourceSHA256": sha(proof_source.encode()), "expiresAt": expires}
    module(SOURCES["LIVE"], "lf_freeze_live").validate_plan(migration,
        module(SOURCES["PG"], "lf_freeze_pg"), proof_lib)
    remote = {"releaseDirectory": directory, "nonce": nonce, "hostGuard": previous_pg["hostGuard"],
              "imageID": built["imageID"], "sourceSHA256": api["sourceSHA256"],
              "webSourceSHA256": web["sourceSHA256"], "administratorID": proof["userID"],
              "phoneSHA256s": hashes, "authPilotID": "cloudrelease-" + nonce, "issuedAt": issued, "expiresAt": expires,
              "siteConfigSHA256": next(item["sha256"] for item in baseline["siteRoutes"]["items"]
                                       if item["path"] == "/www/server/panel/vhost/nginx/lensflow.icu.conf"),
              "migration": migration,
              "apiSwitch": {"releaseDirectory": directory, "nonce": nonce, "administratorID": proof["userID"],
                   "composeLayers": [{"path": row["path"], "sha256": row["sha256"]} for row in baseline["composeLayers"]],
                   "baseline": baseline["containers"]["project"], "hostGuard": previous_pg["hostGuard"],
                   "adminAccessGate": {"status": "OWNED_COPY_ADMIN_REQUEST_LAYER_VERIFIED", "sourceSHA256": api["sourceSHA256"],
                          "receiptSHA256": gate["resultSHA256"], "database": gate["database"], "comment": gate["comment"]}},
              "web": {"release_directory": directory, "nonce": nonce, "archive_sha256": web["archiveSHA256"],
                      "archive_bytes": web["archiveBytes"], "old_index_sha256": "aca962941876cf475883356ad27e9c7ab38056b86a4ec7a01f9174c74b189314",
                      "old_index_bytes": 964, "entries": web["outputs"], "root_replace_paths": ["favicon.svg"]}}
    # Use the entry document's actual primary JS/CSS references only.
    remote["webSmokeAssets"] = primary_assets(web["outputs"], (ROOT / "frontend/dist/index.html").read_bytes())
    plan = {"schemaVersion": 1, "operation": "CLOUD_API_WEB_COMPATIBLE_CUTOVER", "maxSSHConnections": 1,
            "maxAuthentications": 1, "automaticRetry": False, "clientTimeoutSeconds": TIMEOUT,
            "ssh": {"host": common.HOST, "port": 22, "user": "root", "hostKey": common.HOST_KEY},
            "bindings": {str(path.relative_to(ROOT)).replace("\\", "/"): common.digest(path) for path in input_files()},
            "remote": remote}
    plan["programs"] = {action: {"bytes": len(program(remote, action)), "sha256": sha(program(remote, action))}
                        for action in ("initialize", "apply")}
    out.mkdir(parents=True)
    common.write_new(out / "plan.json", plan)
    common.write_new(out / "grant.template.json", {"approved": False, "planSHA256": common.digest(out / "plan.json"),
                     "scopeSHA256": common.digest(SCOPE), "issuedAt": issued, "expiresAt": expires,
                     "maxSSHConnections": 1, "maxAuthentications": 1, "automaticRetry": False,
                     "sourceMigration": True, "sourceAdministratorGrant": True, "apiReplacement": True, "webPublish": True,
                     "userReference": "ORIGINAL_CLOUD_RELEASE_AUTHORIZATION_AND_REAL_ADMIN_GATE_REQUIRED"})
    for path in input_files():
        target = out / "frozen" / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    print(json.dumps({"status": "CLOUD_CUTOVER_FROZEN_NOT_EXECUTED", "planSHA256": common.digest(out / "plan.json"),
                      "releaseDirectory": directory, "expiresAt": expires, "maxAdditionalSMS": 5, "maxWechatPhone": 0}))


def load(out):
    plan = json_file(out / "plan.json")
    grant = json_file(out / "grant.json")
    require(plan["bindings"] == {str(path.relative_to(ROOT)).replace("\\", "/"): common.digest(path) for path in input_files()},
            "CUTOVER_FROZEN_INPUT_CHANGED")
    require(plan["ssh"] == {"host": common.HOST, "port": 22, "user": "root", "hostKey": common.HOST_KEY}
            and plan["maxSSHConnections"] == plan["maxAuthentications"] == 1
            and plan["automaticRetry"] is False and plan["clientTimeoutSeconds"] == TIMEOUT, "CUTOVER_CONNECTION_SCOPE_CHANGED")
    require(grant.get("approved") is True and grant["planSHA256"] == common.digest(out / "plan.json")
            and grant["scopeSHA256"] == common.digest(SCOPE)
            and grant["maxSSHConnections"] == grant["maxAuthentications"] == 1 and grant["automaticRetry"] is False
            and all(grant[key] is True for key in ("sourceMigration", "sourceAdministratorGrant", "apiReplacement", "webPublish")),
            "CURRENT_EXACT_CUTOVER_AUTHORIZATION_REQUIRED")
    start, end, now = common.utc(grant["issuedAt"]), common.utc(grant["expiresAt"]), datetime.now(UTC)
    require(grant["issuedAt"] == plan["remote"]["issuedAt"] and grant["expiresAt"] == plan["remote"]["expiresAt"]
            and 0 < (end-start).total_seconds() <= 14400 and start <= now < end
            and (end-now).total_seconds() >= TIMEOUT + 30, "CUTOVER_WINDOW_INVALID")
    for action, expected in plan["programs"].items():
        data = program(plan["remote"], action)
        require(expected == {"bytes": len(data), "sha256": sha(data)}, "CUTOVER_PROGRAM_CHANGED")
    verify_artifacts()
    return plan


def phase(transport, plan, action, phones=None):
    data = program(plan["remote"], action)
    channel = transport.open_session(timeout=10)
    channel.settimeout(5)
    channel.exec_command(bootstrap(data))
    channel.sendall(data)
    if action == "apply":
        channel.sendall(json.dumps({"phones": phones}).encode() + b"\n")
    channel.shutdown_write()
    raw = bytearray()
    started = time.monotonic()
    try:
        while time.monotonic() - started < 1230:
            if channel.recv_ready():
                raw.extend(channel.recv(65536))
                require(len(raw) <= 512 * 1024, "CUTOVER_OUTPUT_BUDGET")
            if channel.recv_stderr_ready():
                channel.recv_stderr(65536)  # Never save stderr or private subprocess messages.
            if channel.exit_status_ready() and not channel.recv_ready():
                break
            time.sleep(0.05)
        else:
            raise RuntimeError("CUTOVER_CHANNEL_TIMEOUT_NO_RECONNECT")
        require(channel.recv_exit_status() == 0, "CUTOVER_REMOTE_PROCESS_FAILED")
        frames = [line[len(b"CLOUD_CUTOVER_RESULT "):] for line in raw.splitlines()
                  if line.startswith(b"CLOUD_CUTOVER_RESULT ")]
        require(len(frames) == 1, "CUTOVER_RESULT_MISSING_OR_AMBIGUOUS")
        result = json.loads(frames[0])
        # No private field values from composed configuration may be persisted.
        def safe(item):
            if isinstance(item, dict):
                return all(key.casefold() not in {"password", "password_hash", "env", "environment", "phone", "phones", "access_token", "openid"}
                           and safe(value) for key, value in item.items())
            if isinstance(item, list):
                return all(safe(value) for value in item)
            if isinstance(item, str):
                return re.search(r"(?<![A-Za-z0-9])(?:\+86)?1[3-9][0-9]{9}(?![A-Za-z0-9])", item) is None
            return True
        require(safe(result), "CUTOVER_PRIVATE_RESULT_REJECTED")
        return result
    finally:
        channel.close()


def execute(out):
    import paramiko

    plan = load(out)
    require(sys.stdin.isatty() and not (out / "connection-start.json").exists(), "CUTOVER_CONSUMED_OR_NO_TTY")
    phones = private_phones()
    require([sha(value.encode()) for value in phones] == plan["remote"]["phoneSHA256s"], "CUTOVER_PRIVATE_PHONE_BINDING")
    password = getpass.getpass("Cloud cutover: root SSH password once (not echoed or saved): ")
    require(bool(password), "EMPTY_SSH_PASSWORD")
    load(out)
    common.write_new(out / "connection-start.json", {"at": datetime.now(UTC).isoformat(), "connection": 1,
                     "planSHA256": common.digest(out / "plan.json"), "automaticRetry": False})
    sock = transport = timer = None
    result = {"status": "NOT_VERIFIED", "automaticReconnect": False}
    try:
        sock = socket.create_connection((common.HOST, 22), timeout=10)
        transport = paramiko.Transport(sock)
        transport.get_security_options().key_types = ("ssh-ed25519",)
        transport.start_client(timeout=12)
        common.pinned_key(transport.get_remote_server_key())
        transport.auth_timeout = 20
        transport.auth_password("root", password, fallback=False)
        password = None
        require(transport.is_authenticated(), "CUTOVER_AUTHENTICATION_FAILED")
        timer = threading.Timer(TIMEOUT, transport.close)
        timer.daemon = True
        timer.start()
        initialized = phase(transport, plan, "initialize")
        common.write_new(out / "initialize-result.json", initialized)
        require(initialized.get("status") == "CUTOVER_PRIVATE_RELEASE_CREATED", "CUTOVER_INITIALIZATION_REFUSED")
        sftp = paramiko.SFTPClient.from_transport(transport)
        try:
            sftp.get_channel().settimeout(30)
            target = "/opt/lensflow-staging-v3/releases/" + plan["remote"]["releaseDirectory"] + "/lensflow-cloud-web.tar"
            # Paramiko requires w+x: x alone does not add the WRITE bit.
            with sftp.file(target, "wx") as remote:
                remote.chmod(0o600)
                with (WEB / "lensflow-cloud-web.tar").open("rb") as local:
                    for block in iter(lambda: local.read(65536), b""):
                        remote.write(block)
            require(sftp.stat(target).st_size == plan["remote"]["web"]["archive_bytes"], "CUTOVER_UPLOAD_SIZE_MISMATCH")
        finally:
            sftp.close()
        result = phase(transport, plan, "apply", phones)
    except Exception as error:  # noqa: BLE001 - never save third-party credential/SQL/config diagnostics.
        result["reason"] = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
    finally:
        phones = password = None
        if transport:
            transport.close()
        if sock:
            sock.close()
        if timer:
            timer.cancel()
        result.update(connectionClosed=True, at=datetime.now(UTC).isoformat(), planSHA256=common.digest(out / "plan.json"))
        common.write_new(out / "result.json", result)
    print(json.dumps({"status": result["status"], "connectionClosed": True}))
    return 0 if result["status"] == "CLOUD_API_AND_WEB_DEPLOYED" else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "execute"])
    parser.add_argument("--out", default=str(ROOT / "docs/handoff/cloud-release-evidence/cutover-01"))
    args = parser.parse_args()
    out = common.evidence_path(args.out)
    try:
        return prepare(out) if args.action == "prepare" else execute(out)
    except Exception as error:  # noqa: BLE001 - sanitize pre-connection refusals.
        reason = str(error) if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error)) else type(error).__name__
        print(json.dumps({"status": "CUTOVER_LOCAL_REFUSAL", "reason": reason}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
