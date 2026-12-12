"""Five fixed Level-1 commands; real human receipt is supplied out of band.

No CLI flag or JSON file can authorize this collector. Password is an in-memory
argument, never an evidence field. Host key verification precedes authentication.
"""

import base64
import hashlib
import json
import logging
import shlex
import socket
import sys
import time
from datetime import UTC, datetime

from scripts.staging_v2.readonly_probe import PROGRAM as HOST_PROGRAM

from .common import ROOT, Refused, emit, now
from .verify_deployment_scope import FINGERPRINT, HOST, authorization

SERVICES = r"""
import json,subprocess
units=['nginx.service','mysqld.service','mysql.service','postfix.service','dovecot.service','sshd.service','ssh.service']
p=subprocess.run(['systemctl','is-active',*units],capture_output=True,timeout=4)
lines=p.stdout.decode().splitlines()
print(json.dumps({'scope':'existing_services','unitStates':dict(zip(units,lines)),'commandExitCode':p.returncode,'businessHealth':'NOT_VERIFIED','serviceConfigurationRead':False}))
"""
WEBSITE = r"""
import json,subprocess
args=['curl','--disable','--noproxy','*','--proto','=https','--max-time','4','--connect-timeout','3','--head','--silent','--output','/dev/null','--write-out','{"status":%{http_code},"sslVerify":%{ssl_verify_result},"remoteIP":"%{remote_ip}","redirects":%{num_redirects}}','https://lensflow.icu/']
p=subprocess.run(args,capture_output=True,timeout=5)
try:r=json.loads(p.stdout)
except (ValueError,TypeError):r={}
print(json.dumps({'scope':'website_headers','domain':'lensflow.icu','method':'HEAD','curlExitCode':p.returncode,'response':r,'tlsVerificationDisabled':False,'redirectFollowed':False,'originalWebsiteInventoryComplete':False}))
"""
MYSQL = r"""
import json,subprocess,shutil
client=shutil.which('mysql') or shutil.which('mariadb')
result={'scope':'mysql_constant','businessTablesRead':False,'credentialFilesRequested':False,'status':'NOT_VERIFIED'}
if client:
 # --no-defaults alone still permits MySQL's login-path file.
 # No credential file or MYSQL_PWD from the original service environment is used.
 env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','HOME':'/nonexistent','MYSQL_TEST_LOGIN_FILE':'/dev/null'}
 p=subprocess.run([client,'--no-defaults','--no-login-paths','--protocol=socket','--connect-timeout=3','--batch','--skip-column-names','--execute','START TRANSACTION READ ONLY; SELECT 1; ROLLBACK;'],env=env,capture_output=True,timeout=4)
 result.update({'commandExitCode':p.returncode,'constantQueryPassed':p.returncode==0 and p.stdout.strip()==b'1','status':'VERIFIED_READONLY_CONSTANT_QUERY' if p.returncode==0 and p.stdout.strip()==b'1' else 'NOT_VERIFIED'})
print(json.dumps(result))
"""
MAIL = r"""
import json,subprocess,shutil,os,select,time,re
result={'scope':'mail_summary','mailContentsRead':False,'testMailSent':False,'status':'NOT_VERIFIED','queueCount':None}
tool=shutil.which('postqueue')
if tool:
 p=subprocess.Popen([tool,'-p'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
 data=b'';deadline=time.monotonic()+3
 try:
  while time.monotonic()<deadline and len(data)<65536:
   ready,_,_=select.select([p.stdout],[],[],0.1)
   if ready:
    part=os.read(p.stdout.fileno(),min(4096,65536-len(data)))
    if not part:break
    data+=part
   elif p.poll() is not None:break
  if p.poll() is None:p.kill()
  code=p.wait(timeout=1)
  text=data.decode(errors='replace')
  summary=re.search(r'--\s+\d+\s+Kbytes in\s+(\d+)\s+Requests?\.',text)
  empty='Mail queue is empty' in text
  result.update({'commandExitCode':code,'outputBudgetBytes':65536,'queueCount':0 if empty else int(summary.group(1)) if summary else None,'status':'VERIFIED_BOUNDED_QUEUE_SUMMARY' if code==0 and (empty or summary) else 'NOT_VERIFIED'})
 finally:
  if p.poll() is None:p.kill();p.wait(timeout=1)
print(json.dumps(result))
"""
COMMANDS = (
    ("existing_services", SERVICES, 6),
    ("website_headers", WEBSITE, 7),
    ("mysql_constant", MYSQL, 6),
    ("mail_summary", MAIL, 6),
    ("host_summary", HOST_PROGRAM, 20),
)


def fixed_command(category):
    matches = [program for name, program, _ in COMMANDS if name == category]
    if len(matches) != 1:
        raise Refused("READONLY_COMMAND_CATEGORY_NOT_ALLOWLISTED")
    return "/usr/bin/python3 -c " + shlex.quote(matches[0])


def receive(channel, timeout):
    deadline = time.monotonic() + timeout
    output, error = bytearray(), bytearray()
    while time.monotonic() < deadline:
        if channel.recv_ready():
            output.extend(channel.recv(16384))
        if channel.recv_stderr_ready():
            error.extend(channel.recv_stderr(2048))
        if len(output) > 131072 or len(error) > 2048:
            raise Refused("REMOTE_READONLY_OUTPUT_BUDGET")
        if (
            channel.exit_status_ready()
            and not channel.recv_ready()
            and not channel.recv_stderr_ready()
        ):
            code = channel.recv_exit_status()
            if code != 0 or error:
                raise Refused("REMOTE_FIXED_COMMAND_FAILED")
            return json.loads(output)
        time.sleep(0.02)
    raise Refused("REMOTE_READONLY_COMMAND_TIMEOUT")


def collect(grant, password, *, trusted_human_reference=None):
    # Caller supplies a real chat authorization reference. Rejected JSON cannot
    # create this capability; current grant is checked before opening any socket.
    authorization(
        grant,
        "existing_services",
        trusted_human_reference=trusted_human_reference,
        opening_connection=True,
    )
    if grant.get("domains") != ["lensflow.icu"]:
        raise Refused("EXACT_APPROVED_WEBSITE_SCOPE_REQUIRED")
    result = {
        "at": now(),
        "host": HOST,
        "environment": "POST_ROLLBACK_SHARED_HOST_READONLY",
        "humanReference": trusted_human_reference,
        "connectionBudget": 1,
        "commandBudget": 5,
        "remoteMutations": 0,
        "remoteDockerOperations": 0,
        "hostKeyVerifiedBeforeAuth": False,
        "source": "REAL_PINNED_SSH_SINGLE_SESSION",
        "observations": {},
        "commands": [],
        "status": "NOT_VERIFIED",
        "issuedAt": grant["issuedAt"],
        "expiresAt": grant["expiresAt"],
    }
    transport = sock = None
    logger = logging.getLogger("paramiko.transport")
    previous_disabled = logger.disabled
    logger.disabled = True
    phase = "CONNECT"
    working_grant = dict(grant)
    try:
        sys.path.insert(0, str(ROOT / ".cache/s1-tools"))
        import paramiko

        sock = socket.create_connection((HOST, 22), timeout=10)
        working_grant["connectionsUsed"] = 1
        transport = paramiko.Transport(sock)
        phase = "SSH_NEGOTIATION"
        transport.banner_timeout = transport.auth_timeout = 10
        transport.get_security_options().key_types = ("ssh-ed25519",)
        transport.start_client(timeout=10)
        key = transport.get_remote_server_key()
        fingerprint = "SHA256:" + base64.b64encode(
            hashlib.sha256(key.asbytes()).digest()
        ).decode().rstrip("=")
        if key.get_name() != "ssh-ed25519" or fingerprint != FINGERPRINT:
            raise Refused("HOST_KEY_MISMATCH_NO_AUTH_ATTEMPT")
        result.update(
            {"hostKeyVerifiedBeforeAuth": True, "observedFingerprint": fingerprint}
        )
        phase = "AUTHENTICATION"
        transport.auth_password("root", password)
        password = None
        phase = "FIXED_READONLY_COMMANDS"
        for category, program, timeout in COMMANDS:
            authorization(
                working_grant, category, trusted_human_reference=trusted_human_reference
            )
            remaining = (
                datetime.fromisoformat(grant["expiresAt"]) - datetime.now(UTC)
            ).total_seconds()
            if remaining < timeout:
                raise Refused("AUTHORIZATION_TOO_CLOSE_TO_EXPIRY")
            channel = transport.open_session(timeout=5)
            channel.settimeout(timeout)
            begin = time.monotonic()
            channel.exec_command(fixed_command(category))
            working_grant["commandsUsed"] += 1
            try:
                observed = receive(channel, timeout)
            finally:
                channel.close()
            result["observations"][category] = observed
            result["commands"].append(
                {
                    "category": category,
                    "at": now(),
                    "exitCode": 0,
                    "programSHA256": hashlib.sha256(program.encode()).hexdigest(),
                    "elapsedSeconds": round(time.monotonic() - begin, 3),
                    "stderrOrRawCredentialPersisted": False,
                }
            )
        result["status"] = "VERIFIED_BOUNDED_REMOTE_READONLY_CAPTURE"
    except Exception as exc:  # noqa: BLE001 -- raw auth, TLS and transport diagnostics stay out of evidence
        result.update(
            {
                "status": "REMOTE_READONLY_STOPPED",
                "reason": str(exc) if isinstance(exc, Refused) else type(exc).__name__,
                "phase": phase,
                "automaticRetry": False,
            }
        )
    finally:
        password = None
        if transport:
            transport.close()
        if sock:
            sock.close()
        logger.disabled = previous_disabled
        result.update(
            {
                "connectionClosed": True,
                "connectionsUsed": working_grant["connectionsUsed"],
                "commandsUsed": working_grant["commandsUsed"],
                "finishedAt": now(),
            }
        )
        emit("remote-readonly-01.json", result)
    return result


if __name__ == "__main__":
    print(
        "REMOTE_AUTHORIZATION_REQUIRED: no CLI self-authorization or password argument is supported."
    )
    raise SystemExit(2)
