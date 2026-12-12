"""One localhost fixture proves native console secret input, never server access."""

import json
import secrets
import socket
import sys
import threading

from .native_client import CACHE, ROOT, execute, native_options, public_fingerprint


def run():
    sys.path.insert(0, str(ROOT / ".cache/s1-tools"))
    import paramiko

    key = paramiko.RSAKey.generate(2048)  # Ephemeral test host key, memory only.
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    listener.settimeout(60)
    port = listener.getsockname()[1]
    nonce = secrets.token_hex(16)
    folder = CACHE / "synthetic-console-01"
    folder.mkdir(parents=True, exist_ok=False)
    known = folder / "known_hosts"
    known.write_text(
        f"[127.0.0.1]:{port} {key.get_name()} {key.get_base64()}\n", encoding="ascii"
    )
    ready = threading.Event()

    class Fixture(paramiko.ServerInterface):
        def check_auth_password(self, username, password):
            return (
                paramiko.AUTH_SUCCESSFUL
                if username == "lf-synthetic" and password == "LF_SYNTHETIC_ONLY"
                else paramiko.AUTH_FAILED
            )

        def get_allowed_auths(self, username):
            return "password"

        def check_channel_request(self, kind, chanid):
            return (
                paramiko.OPEN_SUCCEEDED
                if kind == "session"
                else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
            )

        def check_channel_exec_request(self, channel, command):
            if command != b"synthetic_probe":
                return False
            ready.set()
            return True

    def serve():
        transport = None
        try:
            conn, _ = listener.accept()
            transport = paramiko.Transport(conn)
            transport.add_server_key(key)
            transport.start_server(server=Fixture())
            channel = transport.accept(timeout=45)
            if channel and ready.wait(timeout=5):
                result = {
                    "scope": "LOCAL_SYNTHETIC_ONLY",
                    "nonce": nonce,
                    "synthetic": True,
                    "noOSCommandExecuted": True,
                }
                channel.sendall(
                    ("LENSFLOW_SSH_RESULT " + json.dumps(result) + "\n").encode()
                )
                channel.send_exit_status(0)
                channel.close()
        finally:
            if transport:
                transport.close()
            listener.close()

    server = threading.Thread(target=serve, daemon=True)
    server.start()
    args = native_options(known, synthetic=True) + [
        "-p",
        str(port),
        "lf-synthetic@127.0.0.1",
        "synthetic_probe",
    ]
    print(
        "LOCAL LOOPBACK ONLY. When prompted, type the public test value LF_SYNTHETIC_ONLY.",
        flush=True,
    )
    result = execute(
        args,
        public_fingerprint(key.get_base64()),
        nonce,
        evidence_name="local-console-test.json",
        synthetic=True,
    )
    server.join(timeout=3)
    return result


if __name__ == "__main__":
    outcome = run()
    raise SystemExit(0 if outcome["status"] == "PASS_LOCAL_SYNTHETIC_NATIVE_SSH" else 2)
