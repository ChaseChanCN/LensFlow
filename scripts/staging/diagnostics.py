"""Loopback-only synthetic redirect probes, separate from customer media routes."""

import argparse
import io
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from PIL import Image


def servers():
    buf = io.BytesIO()
    Image.new("RGB", (24, 16), (32, 78, 98)).save(buf, "JPEG")
    raw = buf.getvalue()
    hits = []
    sink = None

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def do_GET(self):
            path = self.path.split("?")[0]
            hits.append(
                {
                    "path": path if path in allowed else "unmatched",
                    "hasAuthorization": bool(self.headers.get("Authorization")),
                    "queryPresent": "?" in self.path,
                }
            )
            status = 200
            body = raw
            target = None
            if path in ["/same-origin302", "/303", "/307", "/308"]:
                status = int(path[1:]) if path[1:].isdigit() else 302
                target = "/direct200"
            elif path == "/cross-origin302":
                status = 302
                target = f"http://127.0.0.1:{sink.server_port}/direct200"
            elif path == "/multi-hop":
                status = 302
                target = "/same-origin302"
            elif path == "/invalid-location":
                status = 302
                target = "http://[invalid"
            elif path == "/large-content":
                body = raw + b"\0" * (16 * 1024 * 1024 - 1 - len(raw))
            elif path == "/slow-response":
                time.sleep(0.5)
            elif path == "/aborted-connection":
                self.send_response(200)
                self.send_header("Content-Length", "100000")
                self.end_headers()
                self.wfile.write(raw[:16])
                self.wfile.flush()
                self.close_connection = True
                return
            elif path != "/direct200":
                status = 404
                body = b""
            self.send_response(status)
            if target:
                self.send_header("Location", target)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("Vary", "Authorization")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    allowed = {
        "/direct200",
        "/same-origin302",
        "/cross-origin302",
        "/303",
        "/307",
        "/308",
        "/multi-hop",
        "/invalid-location",
        "/large-content",
        "/slow-response",
        "/aborted-connection",
    }
    primary = HTTPServer(("127.0.0.1", 0), Handler)
    sink = HTTPServer(("127.0.0.1", 0), Handler)
    for server in [primary, sink]:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    return primary, sink, hits, allowed


def self_test(output):
    import hashlib
    from pathlib import Path

    import httpx

    primary, sink, hits, paths = servers()
    results = []
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{primary.server_port}",
            timeout=3,
            follow_redirects=False,
            trust_env=False,
        ) as client:
            for path in sorted(paths):
                try:
                    response = client.get(
                        path,
                        headers={
                            "Authorization": "MediaGrant invalid.synthetic.noncredential"
                        },
                    )
                    results.append(
                        {
                            "path": path,
                            "status": response.status_code,
                            "bytes": len(response.content),
                            "sha256": hashlib.sha256(response.content).hexdigest(),
                            "redirectObserved": response.is_redirect,
                        }
                    )
                except httpx.TransportError as error:
                    results.append({"path": path, "errorType": type(error).__name__})
        assert len(results) == 11
        assert next(x for x in results if x["path"] == "/direct200")["status"] == 200
        assert next(x for x in results if x["path"] == "/aborted-connection").get(
            "errorType"
        )
        target = Path(output)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8") as file:
            json.dump(
                {
                    "status": "PASS",
                    "scope": "loopback diagnostic only; not WeChat/device/network approval",
                    "results": results,
                    "hits": hits,
                    "dbAccess": False,
                    "credentialsUsed": False,
                },
                file,
                indent=2,
            )
        print(json.dumps({"status": "PASS", "cases": len(results)}))
    finally:
        for server in [primary, sink]:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--self-test-output")
    args = p.parse_args()
    if args.self_test_output:
        self_test(args.self_test_output)
    else:
        primary, sink, _, _ = servers()
        print(
            json.dumps(
                {
                    "scope": "LOOPBACK_ONLY_SYNTHETIC",
                    "primaryPort": primary.server_port,
                    "sinkPort": sink.server_port,
                }
            ),
            flush=True,
        )
        threading.Event().wait()
