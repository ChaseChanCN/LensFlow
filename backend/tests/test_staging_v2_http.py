"""Real FastAPI HTTP with isolated SQLite and tiny synthetic media, never a server."""

import json

from fastapi.testclient import TestClient
from scripts.staging_v2.run_bounded_e2e import workflow
from scripts.staging_v2.smoke_test import BoundedHTTP, smoke

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.user import User


def test_bounded_v2_workflow_and_header_only_media():
    with SessionLocal() as db:
        users = [
            User(
                email=f"synthetic-s1rd-{i}@test.invalid",
                name="SYNTHETIC_S1RD",
                role=role,
                password_hash=hash_password("synthetic-only"),
            )
            for i, role in enumerate(("photographer", "client", "client"))
        ]
        db.add_all(users)
        db.commit()
        ids = [u.id for u in users]
        headers = [
            {"Authorization": "Bearer " + create_access_token(str(u.id), extra={"role": u.role})}
            for u in users
        ]
    with TestClient(app) as client:
        result = workflow(BoundedHTTP(client), ids, headers)
        assert result["sourceSHAEqual"] and len(result["requests"]) <= 40
        assert result["formalDownload"]["bytes"] < 65536
        token = client.post(
            "/api/v1/customer/media-grants",
            headers=headers[1],
            json={"kind": "delivery", "media_id": result["ids"]["delivery"], "variant": "download"},
        ).json()["token"]
        # Readiness is a Staging-specific gate; SQLite test verifies the auth/media subset.
        bounded = BoundedHTTP(client)
        checked = smoke(bounded, ids[1], headers[1], token, check_readiness=False)
        assert checked["status"] == "PASS"
        assert not checked["readinessVerified"]
        serialized = json.dumps({"workflow": result, "security": checked})
        assert (
            token not in serialized
            and "Bearer " not in serialized
            and "MediaGrant " not in serialized
        )
