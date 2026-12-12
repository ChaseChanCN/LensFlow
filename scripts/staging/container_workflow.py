"""Operator-only synthetic workflow. No seed/debug route is added to FastAPI."""

import json
import os
import secrets
import ssl
import sys

sys.path.insert(0, "/app")
sys.path.insert(0, "/opt/s1-tools")
import httpx
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.core.staging import validate_staging
from app.models.user import User
from sqlalchemy import text
from workflow import workflow

validate_staging(settings)
prefix = "synthetic-" + secrets.token_hex(8)
with SessionLocal() as db:
    marker = db.scalar(
        text(
            "SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()"  # noqa: E501 -- keep SQL/protocol literal intact
        )
    )
    assert marker == os.environ["S1_OWNER_MARKER"]
    assert (
        db.scalar(text("SELECT rolsuper FROM pg_roles WHERE rolname=current_user"))
        is False
    )
    users = [
        User(
            email=f"{prefix}-{i}@test.invalid",
            name=f"SYNTHETIC_S1_{i}",
            role=role,
            password_hash=hash_password(secrets.token_urlsafe(24)),
        )
        for i, role in enumerate(["photographer", "client", "client"])
    ]
    db.add_all(users)
    db.commit()
    ids = [u.id for u in users]
    headers = [
        {
            "Authorization": "Bearer "
            + create_access_token(str(u.id), extra={"role": u.role})
        }
        for u in users
    ]
test_base = os.environ.get("S1_TEST_BASE_URL", "http://proxy:8080")
if test_base not in {"http://proxy:8080", "https://proxy:8443"}:
    raise SystemExit("Only the owned internal proxy is an allowed workflow target")
verify = (
    ssl.create_default_context(cafile="/run/test-tls/cert.pem")
    if test_base.startswith("https:")
    else True
)
with httpx.Client(
    base_url=test_base,
    timeout=30,
    trust_env=False,
    follow_redirects=False,
    verify=verify,
) as http:
    try:
        result = workflow(http, ids, headers)
    except Exception as error:
        print(
            json.dumps(
                {
                    "status": "FAILED",
                    "errorType": type(error).__name__,
                    "message": str(error)
                    if isinstance(error, AssertionError)
                    else "Synthetic workflow failed",
                    "syntheticNamespace": prefix,
                    "fixtureUserIDs": ids,
                },
                ensure_ascii=False,
            )
        )
        raise SystemExit(1) from None
result["transport"] = (
    "actual isolated Docker network, Nginx HTTP, FastAPI and PostgreSQL"
)
result["syntheticNamespace"] = prefix
result["transportScheme"] = (
    "LOCAL_TLS_ONLY" if test_base.startswith("https:") else "LOOPBACK_HTTP"
)
print(json.dumps(result, ensure_ascii=False))
