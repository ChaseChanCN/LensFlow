"""Isolated UI contract fixture server. Never forwards requests or uses credentials.

Not part of app code/build. Vite acceptance uses only this loopback server.
Read-only cases may change via state.json; synthetic login establishes a marker,
not a real JWT. All business writes are denied. Real journeys use separate 5192.
"""
import importlib.util
import json
import re
import subprocess
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('audit', ROOT / 'docs/ux/evidence/capture_ux.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
PRIVATE = ROOT / '.agentwork/roadshow/pro-20261106-fixtures'
PRIVATE.mkdir(parents=True, exist_ok=True)
STATE = PRIVATE / 'state.json'
STATE.write_text(json.dumps({'profile': 'company_admin', 'state': 'populated'}))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def answer(self, code, body):
        raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'image/jpeg' if isinstance(body, bytes) else 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        state = json.loads(STATE.read_text())
        fixture = audit.AuditBrowser.__new__(audit.AuditBrowser)
        fixture.profile, fixture.state = state['profile'], state['state']
        path = urlparse(self.path).path
        if state['state'] == 'loading' and path in ['/api/v1/orders', '/api/v1/bookings']:
            import time
            time.sleep(8)
        if re.fullmatch(r'/api/v1/photos/\d+/(thumbnail|preview)', path):
            return self.answer(200, audit.JPEG)
        code, body = fixture.fixture(path)
        if path == '/api/v1/orders' and code == 200:
            if state['state'] == 'single': body = body[:1]
            elif state['state'] == 'many':
                original = body
                body = [{**original[i % len(original)], 'id': i + 37, 'booking_id': i + 5} for i in range(100)]
        if path == '/api/v1/business/session':
            if state['profile'] == 'disabled': body['membership']['status'] = 'disabled'
            if state['profile'] == 'suspended': body['company']['status'] = 'suspended'
            if state['profile'] == 'legacy': body.update(company=None, membership=None, legacy_access_available=True)
        self.answer(code, body)

    def do_POST(self):
        path = urlparse(self.path).path
        fixture = audit.AuditBrowser.__new__(audit.AuditBrowser)
        state = json.loads(STATE.read_text()); fixture.profile, fixture.state = state['profile'], state['state']
        if path == '/api/v1/auth/sms/codes': return self.answer(202, {'challenge_id': 'ui-fixture-only', 'delivery_status': 'mock', 'expires_in': 300, 'resend_after': 60})
        if path in ['/api/v1/business/login', '/api/v1/auth/login']: return self.answer(200, {'access_token': 'INVALID_UI_FIXTURE_MARKER', 'token_type': 'bearer', 'user': fixture.user()})
        if path == '/api/v1/auth/logout': return self.answer(200, {})
        self.answer(409, {'message': '合成界面验收禁止业务写入', 'code': 'FIXTURE_READ_ONLY'})

    do_PATCH = do_POST


if __name__ == '__main__':
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    port = server.server_port
    (PRIVATE / 'port.json').write_text(json.dumps({'port': port}))
    env = {**os.environ, 'LENSFLOW_ROADSHOW_API': f'http://127.0.0.1:{port}'}
    vite = subprocess.Popen(['node', 'node_modules/vite/bin/vite.js', '--config', 'vite.roadshow.config.ts', '--port', '5194'], cwd=ROOT/'frontend', env=env)
    print('FIXTURE_SERVER_READY 5194', flush=True)
    try:
        server.serve_forever()
    finally:
        vite.terminate(); vite.wait(timeout=10); server.server_close()
