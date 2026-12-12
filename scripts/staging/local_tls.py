"""Prepare an explicitly trusted loopback development certificate, never ACME/DNS."""

import argparse
import hashlib
import json
import os
import socket
import subprocess

from staging import DEPLOY, Refused, preflight, resource_guard


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--namespace", required=True)
    p.add_argument("--confirm-owned-namespace", required=True)
    args = p.parse_args()
    if args.namespace != args.confirm_owned_namespace:
        raise Refused("Matching namespace required")
    folder, env = preflight(args.namespace)
    resource_guard(args.namespace, env)
    tls = folder / "local-tls"
    tls.mkdir(mode=0o700, exist_ok=False)
    cert = tls / "cert.pem"
    key = tls / "key.pem"
    cmd = [
        "openssl",
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-sha256",
        "-nodes",
        "-days",
        "2",
        "-subj",
        "/CN=LensFlow S1 LOCAL TLS ONLY",
        "-addext",
        "subjectAltName=DNS:localhost,DNS:proxy,IP:127.0.0.1",
        "-keyout",
        str(key),
        "-out",
        str(cert),
    ]
    r = subprocess.run(cmd, capture_output=True, check=False)
    if r.returncode:
        raise Refused("Local certificate generation failed")
    key.chmod(0o600)
    cert.chmod(0o444)
    if os.name == "posix":
        os.chown(key, 10001, 10001)
        tls.chmod(0o755)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    original = (DEPLOY / "nginx.conf").read_text()
    block = (
        (DEPLOY / "nginx.tls.conf.example")
        .read_text()
        .replace("staging.example.invalid", "localhost proxy")
        .replace("/run/tls/fullchain.pem", "/run/tls/cert.pem")
        .replace("/run/tls/privkey.pem", "/run/tls/key.pem")
    )
    block = block.replace(
        "server_name localhost proxy;",
        "server_name localhost proxy;\n"
        "    if ($host !~ ^(localhost|proxy|127\\.0\\.0\\.1)$) { return 400; }",
    )
    config = tls / "nginx.conf"
    config.write_text(original.rsplit("}", 1)[0] + block + "\n}\n")
    config.chmod(0o444)
    override = folder / "compose.local-tls.json"
    override.write_text(
        json.dumps(
            {
                "services": {
                    "proxy": {
                        "volumes": [
                            str(config) + ":/etc/nginx/nginx.conf:ro",
                            str(tls) + ":/run/tls:ro",
                        ],
                        "ports": [f"127.0.0.1:{port}:8443"],
                    },
                    "api": {"volumes": [str(cert) + ":/run/test-tls/cert.pem:ro"]},
                }
            },
            indent=2,
        )
    )
    result = {
        "status": "LOCAL_TLS_ONLY_PREPARED",
        "namespace": args.namespace,
        "url": f"https://127.0.0.1:{port}",
        "certificateSHA256": hashlib.sha256(cert.read_bytes()).hexdigest(),
        "publicHTTPS": "NOT_CONFIGURED",
        "trust": "Explicit test CA file only; no global trust store changes",
        "override": str(override),
    }
    (folder / "tls-public.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == "__main__":
    try:
        main()
    except Refused as error:
        print(json.dumps({"status": "BLOCKED", "message": str(error)}))
        raise SystemExit(2)
