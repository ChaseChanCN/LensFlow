# ruff: noqa: E402 -- isolated operator dependencies before third-party imports
"""Private operator transport: credentials arrive on stdin and are never saved."""

import base64
import hashlib
import json
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".cache/s1-tools"))
import paramiko

request = json.load(sys.stdin)
pin_file = ROOT / ".cache/s1/ssh-host.json"
sock = socket.create_connection((request["host"], 22), timeout=12)
transport = paramiko.Transport(sock)
transport.start_client(timeout=15)
fingerprint = "SHA256:" + base64.b64encode(
    hashlib.sha256(transport.get_remote_server_key().asbytes()).digest()
).decode().rstrip("=")
if pin_file.exists():
    pin = json.loads(pin_file.read_text())
    if pin != {"host": request["host"], "fingerprint": fingerprint}:
        raise SystemExit("SSH host key changed; refused")
else:
    pin_file.parent.mkdir(parents=True, exist_ok=True)
    pin_file.write_text(
        json.dumps({"host": request["host"], "fingerprint": fingerprint})
    )
transport.auth_password(request["user"], request.pop("password"))
if request.get("upload"):
    sftp = paramiko.SFTPClient.from_transport(transport)
    sftp.put(request["upload"], request["target"])
    sftp.chmod(request["target"], 0o600)
    sftp.close()
    result = {"exit": 0, "uploaded": True}
else:
    channel = transport.open_session(timeout=15)
    channel.settimeout(request.get("timeout", 600))
    channel.exec_command(request["command"])
    stdout = channel.makefile("rb").read().decode("utf-8", "replace")
    stderr = channel.makefile_stderr("rb").read().decode("utf-8", "replace")
    result = {"exit": channel.recv_exit_status(), "stdout": stdout, "stderr": stderr}
transport.close()
print(json.dumps({"hostFingerprint": fingerprint, **result}))
