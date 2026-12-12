"""Fixed bounded Level-1 probe. Requires real human authorization outside this tool.

No arbitrary command input, uploads, Docker operations, SQL, logs or business data.
Password is read once by getpass, kept only in memory. Host key checked before auth.
"""

import argparse
import base64
import getpass
import hashlib
import ipaddress
import json
import re
import shlex
import socket
import sys
import time

from .common import ROOT, Refused, canonical, path_under, write_new

# No filesystem writes or subprocess execution in the remotely executed program.
PROGRAM = r"""
import datetime,json,os,platform,time
from pathlib import Path
def pairs(path):
    return {line.split()[0].rstrip(':'):int(line.split()[1]) for line in Path(path).read_text().splitlines() if len(line.split())>=2 and line.split()[1].isdigit()}
def sample():
    m=pairs('/proc/meminfo'); v=pairs('/proc/vmstat')
    pressure={}
    for name in ('memory','cpu','io'):
        p=Path('/proc/pressure')/name
        pressure[name]=p.read_text().strip().splitlines() if p.is_file() else None
    cpu=[int(x) for x in Path('/proc/stat').read_text().splitlines()[0].split()[1:]]
    return {'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'memTotalKiB':m.get('MemTotal'),'memAvailableKiB':m.get('MemAvailable'),'swapTotalKiB':m.get('SwapTotal'),'swapFreeKiB':m.get('SwapFree'),'cachedKiB':m.get('Cached'),'swapIn':v.get('pswpin'),'swapOut':v.get('pswpout'),'oomKillSinceBoot':v.get('oom_kill'),'loadAverage':[float(n) for n in Path('/proc/loadavg').read_text().split()[:3]],'pressure':pressure,'cpuTicks':cpu}
allowed={'nginx','mysqld','mariadbd','sshd','master','dovecot','dockerd','postgres','node','redis-server'}
processes={}
for p in Path('/proc').iterdir():
    if not p.name.isdigit():continue
    try:
        name=(p/'comm').read_text().strip()
        if name not in allowed:continue
        status=pairs(p/'status'); x=processes.setdefault(name,{'count':0,'rssKiB':0});x['count']+=1;x['rssKiB']+=status.get('VmRSS',0)
    except (OSError,ValueError):pass
fs=os.statvfs('/'); listeners=[]
for filename in ('tcp','tcp6'):
    for line in Path('/proc/net',filename).read_text().splitlines()[1:]:
        cols=line.split()
        if cols[3]=='0A':listeners.append(int(cols[1].split(':')[1],16))
result={'scope':'FIXED_LEVEL1_HOST_SUMMARY','hostname':platform.node(),'kernel':platform.release(),'architecture':platform.machine(),'cpuCount':os.cpu_count(),'bootId':Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'osVersion':platform.freedesktop_os_release().get('PRETTY_NAME'),'rootDisk':{'freeBytes':fs.f_bavail*fs.f_frsize,'totalBytes':fs.f_blocks*fs.f_frsize,'freeInodes':fs.f_favail,'totalInodes':fs.f_files},'processSummary':processes,'listeningPorts':sorted(set(listeners)),'samples':[],'businessHealth':'NOT_VERIFIED','rollbackScope':'NOT_VERIFIED','residueAudit':'NOT_EXECUTED_EXISTING_SERVICE_GATE_REQUIRED'}
for i in range(3):
    if i:time.sleep(5)
    result['samples'].append(sample())
print(json.dumps(result,allow_nan=False))
"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", required=True, type=ipaddress.IPv4Address)
    p.add_argument("--fingerprint", required=True)
    p.add_argument("--output", required=True)
    args = p.parse_args()
    if not args.output.startswith("docs/staging-redeploy/evidence/"):
        raise Refused("EVIDENCE_SCOPE_REQUIRED")
    output = path_under(ROOT, args.output)
    if output.exists():
        raise Refused("OUTPUT_EXISTS")
    if not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", args.fingerprint):
        raise Refused("INDEPENDENT_ED25519_FINGERPRINT_REQUIRED")
    if not sys.stdin.isatty():
        raise Refused("INTERACTIVE_SECRET_INPUT_REQUIRED")
    # Existing operator library only; no package installation.
    sys.path.insert(0, str(ROOT / ".cache/s1-tools"))
    import paramiko

    started = time.monotonic()
    record = {
        "host": str(args.host),
        "connectionBudget": 1,
        "remoteMutations": 0,
        "command": "fixed Python stdlib probe; 3 samples, 5-second interval",
        "hostKeyVerifiedBeforeAuth": False,
    }
    transport = None
    sock = None
    try:
        sock = socket.create_connection((str(args.host), 22), timeout=10)
        transport = paramiko.Transport(sock)
        transport.get_security_options().key_types = ("ssh-ed25519",)
        transport.start_client(timeout=12)
        key = transport.get_remote_server_key()
        fingerprint = "SHA256:" + base64.b64encode(
            hashlib.sha256(key.asbytes()).digest()
        ).decode().rstrip("=")
        if key.get_name() != "ssh-ed25519" or fingerprint != args.fingerprint:
            raise Refused("HOST_KEY_MISMATCH")
        record["hostKeyVerifiedBeforeAuth"] = True
        password = getpass.getpass("SSH password (memory only): ")
        try:
            transport.auth_password("root", password)
        finally:
            password = None
        channel = transport.open_session(timeout=10)
        channel.settimeout(30)
        channel.exec_command("/usr/bin/python3 -c " + shlex.quote(PROGRAM))
        stdout = channel.makefile("rb").read(131073)
        stderr = channel.makefile_stderr("rb").read(1025)
        code = channel.recv_exit_status()
        if len(stdout) > 131072 or stderr or code != 0:
            raise Refused("PROBE_FAILED_OR_OUTPUT_BUDGET")
        observed = json.loads(stdout)
        if observed.get("scope") != "FIXED_LEVEL1_HOST_SUMMARY":
            raise Refused("PROBE_RESPONSE_INVALID")
        record.update(
            {
                "exitCode": code,
                "status": "VERIFIED_BOUNDED_HOST_OBSERVATION",
                "observations": observed,
            }
        )
    except Exception as exc:  # noqa: BLE001 -- never persist raw transport/auth exceptions
        record.update(
            {
                "status": str(exc)
                if isinstance(exc, Refused)
                else "REMOTE_PROBE_FAILED",
                "exitCode": None,
                "rawExceptionPersisted": False,
            }
        )
    finally:
        if transport:
            transport.close()
        if sock:
            sock.close()
        record["elapsedSeconds"] = round(time.monotonic() - started, 2)
        record["connectionClosed"] = True
    write_new(output, record)
    print(canonical(record).decode(), end="")
    return 0 if record.get("exitCode") == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
