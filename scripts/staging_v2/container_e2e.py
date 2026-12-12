"""Operator-only local container fixture; synthetic User/JWT, no public seed route."""

import json
import os
import secrets


def run():
    import httpx
    from app.core.config import settings
    from app.core.database import SessionLocal
    from app.core.security import create_access_token, hash_password
    from app.core.staging import validate_staging
    from app.models.user import User
    from sqlalchemy import func, select, text

    from .common import Refused, canonical
    from .run_bounded_e2e import workflow
    from .smoke_test import BoundedHTTP, smoke

    validate_staging(settings)
    with SessionLocal() as db:
        row = db.execute(
            text(
                "SELECT current_database(),current_user,pg_get_userbyid(datdba),shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()"
            )
        ).one()
        if tuple(row) != (
            settings.db_pg_name,
            settings.db_pg_user,
            settings.db_pg_user,
            os.environ["S1_OWNER_MARKER"],
        ):
            raise Refused("FIXTURE_DATABASE_OWNERSHIP_MISMATCH")
        if db.scalar(select(func.count()).select_from(User)) != 0:
            raise Refused("FIXTURE_REQUIRES_FRESH_EMPTY_USER_TABLE")
        prefix = "synthetic-build-" + secrets.token_hex(8)
        users = [
            User(
                email=f"{prefix}-{i}@test.invalid",
                name="SYNTHETIC_S1_BUILD",
                role=role,
                password_hash=hash_password(secrets.token_hex(24)),
            )
            for i, role in enumerate(("photographer", "client", "client"))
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
    with httpx.Client(
        base_url="http://proxy:8080",
        timeout=10,
        trust_env=False,
        follow_redirects=False,
        limits=httpx.Limits(max_connections=1),
    ) as client:
        first = BoundedHTTP(client)
        try:
            result = workflow(first, ids, headers)
        except Exception:  # noqa: BLE001 -- persist only route/status counters, never raw exception data
            print(
                canonical(
                    {
                        "status": "LOCAL_E2E_FAILED",
                        "stage": "business_http",
                        "requests": first.records,
                    }
                ).decode(),
                end="",
            )
            raise SystemExit(2) from None
        response = client.post(
            "/api/v1/customer/media-grants",
            headers=headers[1],
            json={
                "kind": "delivery",
                "media_id": result["ids"]["delivery"],
                "variant": "download",
            },
        )
        if response.status_code != 201:
            raise Refused("FIXTURE_GRANT_FAILED")
        token = response.json()["token"]
        security = smoke(BoundedHTTP(client), ids[1], headers[1], token)
        output = {
            "status": "VERIFIED_LOCAL_BACKEND_E2E",
            "environment": "Owned PostgreSQL16/API/Nginx containers",
            "business": result,
            "security": security,
            "sourceSHA256": os.environ["LENSFLOW_SOURCE_SHA256"],
        }
        encoded = canonical(output)
        if (
            token.encode() in encoded
            or b"Bearer " in encoded
            or b"MediaGrant " in encoded
        ):
            raise Refused("FIXTURE_OUTPUT_CREDENTIAL_REFUSED")
        print(encoded.decode(), end="")


if __name__ == "__main__":
    try:
        run()
    except Exception:  # noqa: BLE001 -- contain raw DB/HTTP diagnostics at the fixture boundary
        print(
            json.dumps({"status": "LOCAL_E2E_FAILED", "rawDiagnosticPersisted": False})
        )
        raise SystemExit(2)
