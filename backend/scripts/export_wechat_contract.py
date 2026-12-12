"""Export actual OpenAPI without application startup, network calls, or a business DB."""

import hashlib
import json
import os
import secrets
import sys
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
OUTPUT = ROOT / "docs/wechat-phone-bridge"
OWNED = ROOT / ".agentwork/wechat-phone-bridge/schema"
OWNED.mkdir(parents=True, exist_ok=True)
DATABASE = OWNED / "must-not-be-opened.sqlite"
assert not DATABASE.exists()
os.environ.update(
    DB_TYPE="sqlite",
    DB_SQLITE_PATH=str(DATABASE),
    STORAGE_TYPE="local",
    STORAGE_LOCAL_PATH=str(OWNED / "unused-uploads"),
    APP_DEBUG="false",
    WECHAT_AUTH_ENABLED="false",
    SMS_ENABLED="false",
    JWT_SECRET_KEY=secrets.token_urlsafe(48),
)
sys.path.insert(0, str(BACKEND))

from app.main import app  # noqa: E402

OUTPUT.mkdir(parents=True, exist_ok=True)
schema = app.openapi()
for path in ("phone-login", "register", "link"):
    assert "/api/v1/auth/wechat/" + path in schema["paths"]
(OUTPUT / "openapi.json").write_text(
    json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf8"
)
assert not DATABASE.exists(), "Schema export unexpectedly opened a database"
urls = {
    "official-getPhoneNumber.html": "https://developers.weixin.qq.com/miniprogram/dev/framework/open-ability/getPhoneNumber.html",
    "official-getuserphonenumber.html": "https://developers.weixin.qq.com/miniprogram/dev/server/API/user-info/phone-number/api_getphonenumber.html",
    "official-code2session.html": "https://developers.weixin.qq.com/miniprogram/dev/server/API/user-login/api_code2session.html",
    "official-stable-token.html": "https://developers.weixin.qq.com/miniprogram/dev/server/API/mp-access-token/api_getstableaccesstoken.html",
}
metadata = {
    "captured_at": datetime.now(timezone.utc).isoformat(),
    "scope": "Actual FastAPI OpenAPI; no lifespan, DB connection or live API request",
    "python": sys.version.split()[0],
    "packages": {name: version(name) for name in ("fastapi", "httpx", "sqlalchemy", "alembic")},
    "openapi_sha256": hashlib.sha256((OUTPUT / "openapi.json").read_bytes()).hexdigest(),
    "official_sources": [
        {
            "file": name,
            "url": url,
            "sha256": hashlib.sha256((OUTPUT / "evidence" / name).read_bytes()).hexdigest(),
        }
        for name, url in urls.items()
    ],
    "real_wechat_exchange": "NOT_VERIFIED",
    "deployed_https": "NOT_VERIFIED",
}
(OUTPUT / "evidence/contract-provenance.json").write_text(
    json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf8"
)
print("Exported actual OpenAPI; no database or external API connection")
