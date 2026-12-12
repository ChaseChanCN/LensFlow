"""Operator-only real-password request sequence against one owned restore copy.

Run inside the frozen new API image with a fresh clone-only JWT key, providers
disabled, and APP_ENV=staging. This uses the actual application request handlers
and dependencies through TestClient WITHOUT entering its context/lifespan. It is
request-layer PostgreSQL integration, not proof of a deployed ASGI server or its
startup policy. No password/token is returned, logged or written by this module.

The caller supplies the holder's password through an existing encrypted stdin
channel, never argv/environment/files. A single persistent ClonePasswordGate
limits that local operator session to three submitted password attempts.
"""

import hashlib
import hmac
import logging
import os
import re

SOURCE = "0727129dfe1b0f6d3e44506bc23aa4ccf4aec56b0c7af0b9065ff15fdd493d93"
APP_ROLE = "lensflow_s1_de6826c95049bd23_app"
REVISION = "f3c4a7b9d10e"


def require(value, code):
    if not value:
        raise RuntimeError(code)


def validate_params(params):
    expected = {"database", "role", "comment", "source", "user_id", "phone_sha256", "clone_jwt_sha256"}
    require(isinstance(params, dict) and set(params) == expected, "CLONE_AUTH_PARAMS_INVALID")
    require(isinstance(params["database"], str)
            and re.fullmatch(r"lf_cr_restore_[a-f0-9]{16}", params["database"]), "CLONE_DATABASE_REQUIRED")
    require(params["role"] == APP_ROLE and params["source"] == SOURCE, "CLONE_ROLE_OR_SOURCE_CHANGED")
    require(isinstance(params["comment"], str)
            and re.fullmatch(r"lensflow-cloud-release:[a-f0-9]{32}", params["comment"]), "CLONE_OWNER_MARKER_REQUIRED")
    require(type(params["user_id"]) is int and 0 < params["user_id"] <= 2**31 - 1,
            "CLONE_ACCOUNT_ID_INVALID")
    require(all(isinstance(params[k], str) and re.fullmatch(r"[a-f0-9]{64}", params[k])
                for k in ("phone_sha256", "clone_jwt_sha256")), "CLONE_BINDING_SHA_INVALID")


def validate_password(password):
    require(isinstance(password, str) and len(password) >= 8 and len(password.encode("utf-8")) <= 72
            and "\0" not in password, "CLONE_PASSWORD_INPUT_INVALID")


def _admit(params):
    """Verify only the frozen image/copy/account, with no source-DB connection."""
    from app.core.config import settings
    from app.core.database import SessionLocal, engine
    from app.models.company import CompanyMembership
    from app.models.sms_auth import PhoneIdentity
    from app.models.user import User
    from app.services.phone_identity_trust import phone_identity_trusted
    from app.services.schema_readiness import schema_ready
    from sqlalchemy import text

    from scripts.staging_v2.runtime import verify_source

    require(settings.app_env == "staging" and settings.db_type == "postgresql"
            and settings.db_pg_name == params["database"] and settings.db_pg_user == params["role"]
            and settings.db_pg_host == "db" and settings.app_debug is False,
            "CLONE_RUNTIME_TARGET_INVALID")
    require(os.environ.get("LENSFLOW_SOURCE_SHA256") == params["source"], "CLONE_SOURCE_ENV_MISMATCH")
    verify_source(params["source"])
    require(settings.sms_provider == "aliyun" and not settings.sms_enabled and not settings.wechat_auth_enabled and not settings.email_enabled
            and not settings.notifications_enabled and not settings.sms_access_key_id
            and not settings.sms_access_key_secret and not settings.sms_security_token
            and not settings.wechat_app_secret and not settings.email_smtp_password
            and not settings.email_smtp_username and not settings.auth_legacy_password_enabled
            and not settings.staging_synthetic_login_enabled,
            "CLONE_EXTERNAL_OR_LEGACY_AUTH_NOT_DISABLED")
    require(settings.jwt_algorithm == "HS256" and len(settings.jwt_secret_key) >= 64
            and settings.jwt_secret_key != settings.db_pg_password
            and hmac.compare_digest(hashlib.sha256(settings.jwt_secret_key.encode()).hexdigest(),
                                    params["clone_jwt_sha256"]), "CLONE_ONLY_JWT_KEY_REQUIRED")
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        connection.execute(text("SET LOCAL statement_timeout='5s'"))
        identity = connection.execute(text(
            "SELECT current_database(),current_user,shobj_description(oid,'pg_database') "
            "FROM pg_database WHERE datname=current_database()"
        )).one()
        require(tuple(identity) == (params["database"], params["role"], params["comment"]),
                "CLONE_DATABASE_IDENTITY_MISMATCH")
        require(connection.scalar(text("SELECT version_num FROM alembic_version")) == REVISION,
                "CLONE_REVISION_MISMATCH")
    require(schema_ready(engine) is True, "CLONE_SCHEMA_NOT_READY")
    with SessionLocal() as db:
        user = db.get(User, params["user_id"])
        phone = db.query(PhoneIdentity).filter_by(user_id=params["user_id"]).one_or_none()
        require(user is not None and user.is_active and user.role == "admin"
                and isinstance(user.password_hash, str) and user.password_hash.startswith(("$2b$", "$2a$", "$2y$"))
                and phone_identity_trusted(phone, app_env="staging") and phone.phone == user.phone
                and hmac.compare_digest(hashlib.sha256(phone.phone.encode()).hexdigest(), params["phone_sha256"])
                and not db.query(CompanyMembership.id).filter_by(user_id=user.id).first(),
                "CLONE_ADMIN_ACCOUNT_NOT_READY")
        # Select only an existing opaque ID to verify the platform role cannot
        # read ordinary company photo workflow data. No order body is exported.
        order_id = db.scalar(text("SELECT id FROM orders ORDER BY id LIMIT 1"))
        require(type(order_id) is int and order_id > 0, "CLONE_ORDER_PERMISSION_PROBE_UNAVAILABLE")
        return phone.phone, order_id


def _identity(response, user_id, code):
    require(response.status_code == 200, code)
    value = response.json()
    # UserResponse intentionally does not expose is_active; the actual active
    # account invariant was checked by _admit and get_current_user itself.
    require(isinstance(value, dict) and value.get("id") == user_id
            and type(value.get("id")) is int and value.get("role") == "admin", code)


def _sequence(client, user_id, phone, password, order_id):
    token = None
    statuses = {}
    try:
        response = client.post("/api/v1/auth/login", json={"identifier": phone, "password": password})
        statuses["password_login_status"] = response.status_code
        require(response.status_code == 200, "ADMIN_PASSWORD_LOGIN_FAILED")
        data = response.json()
        require(isinstance(data, dict) and isinstance(data.get("user"), dict)
                and data["user"].get("id") == user_id and type(data["user"].get("id")) is int
                and data["user"].get("role") == "admin", "ADMIN_LOGIN_IDENTITY_MISMATCH")
        token = data.get("access_token")
        require(isinstance(token, str) and 20 < len(token) <= 8192 and not any(c.isspace() for c in token),
                "ADMIN_LOGIN_TOKEN_INVALID")
        data = None
        response = None
        headers = {"Authorization": "Bearer " + token}
        me = client.get("/api/v1/auth/me", headers=headers)
        statuses["me_status"] = me.status_code
        _identity(me, user_id, "ADMIN_ME_IDENTITY_MISMATCH")
        statuses["platform_companies_status"] = client.get("/api/v1/platform/companies", headers=headers).status_code
        require(statuses["platform_companies_status"] == 200, "ADMIN_PLATFORM_ACCESS_FAILED")
        statuses["company_members_status"] = client.get("/api/v1/company/members", headers=headers).status_code
        require(statuses["company_members_status"] == 403, "ADMIN_COMPANY_BOUNDARY_FAILED")
        orders = client.get("/api/v1/orders", headers=headers)
        statuses["orders_list_status"] = orders.status_code
        require(orders.status_code == 200 and orders.json() == [], "ADMIN_ORDER_LIST_LEAKED")
        statuses["order_detail_status"] = client.get(f"/api/v1/orders/{order_id}", headers=headers).status_code
        require(statuses["order_detail_status"] == 403, "ADMIN_ORDER_DETAIL_BOUNDARY_FAILED")
        statuses["logout_status"] = client.post("/api/v1/auth/logout", headers=headers).status_code
        require(statuses["logout_status"] == 200, "ADMIN_LOGOUT_FAILED")
        statuses["old_token_status"] = client.get("/api/v1/auth/me", headers=headers).status_code
        require(statuses["old_token_status"] == 401, "ADMIN_REVOKED_TOKEN_ACCEPTED")
        token = None
        headers = None
        # A second ordinary password login proves logout did not lock the account.
        response = client.post("/api/v1/auth/login", json={"identifier": phone, "password": password})
        statuses["relogin_status"] = response.status_code
        require(response.status_code == 200, "ADMIN_PASSWORD_RELOGIN_FAILED")
        data = response.json()
        require(isinstance(data, dict) and isinstance(data.get("user"), dict)
                and data["user"].get("id") == user_id and data["user"].get("role") == "admin",
                "ADMIN_RELOGIN_IDENTITY_MISMATCH")
        token = data.get("access_token")
        require(isinstance(token, str) and 20 < len(token) <= 8192, "ADMIN_LOGIN_TOKEN_INVALID")
        data = None
        response = None
        statuses["relogin_logout_status"] = client.post("/api/v1/auth/logout", headers={"Authorization": "Bearer " + token}).status_code
        require(statuses["relogin_logout_status"] == 200, "ADMIN_RELOGIN_LOGOUT_FAILED")
        token = None
        return {"layer": "request_layer_owned_postgres_copy", "deployed_server_verified": False,
                "startup_policy_verified": False, "phone_trusted": True, "role": "admin",
                "user_id": user_id, "me_user_id": user_id, **statuses}
    finally:
        if isinstance(token, str):
            try:
                client.post("/api/v1/auth/logout", headers={"Authorization": "Bearer " + token})
            except Exception:  # noqa: BLE001,S110 - best-effort clone-only token cleanup; never log secrets.
                pass
        token = password = phone = None


def request_sequence(params, password):
    """One submitted real password; no raw response bodies or tokens leave here."""
    logging.disable(logging.CRITICAL)
    validate_params(params)
    validate_password(password)
    try:
        phone, order_id = _admit(params)
        from app.main import app
        from fastapi.testclient import TestClient

        # Deliberately do not enter `with TestClient(...)`: app startup requires
        # the original source DB name. This copy check does not claim startup.
        client = TestClient(app, raise_server_exceptions=False)
        try:
            result = _sequence(client, params["user_id"], phone, password, order_id)
            return {"database": params["database"], "source": params["source"], **result}
        finally:
            client.close()
    except Exception as error:
        if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]{1,80}", str(error)):
            raise
        raise RuntimeError("CLONE_ADMIN_AUTH_OPERATION_FAILED") from None
    finally:
        password = None


def resume_existing_copy(params, proof, proof_module, prior):
    """Read-only re-admission of the already prepared copy, never another grant."""
    logging.disable(logging.CRITICAL)
    validate_params(params)
    proof_module.validate_proof(proof)
    require(isinstance(prior, dict) and type(prior.get("authenticationAttempts")) is int
            and prior == {"database": params["database"], "userID": params["user_id"],
                      "proofSHA256": proof["proofSHA256"], "authenticationAttempts": 0,
                      "previousConnectionClosed": True}, "COPY_RESUME_RECEIPT_MISMATCH")
    require(params["user_id"] == proof["userID"] and params["phone_sha256"] == proof["phoneSHA256"],
            "COPY_RESUME_SUBJECT_MISMATCH")
    phone, _ = _admit(params)
    from app.core.database import SessionLocal
    from app.models.audit import AuditLog
    from app.models.sms_auth import SmsChallenge

    with SessionLocal() as db:
        from sqlalchemy import text

        db.execute(text("SET TRANSACTION READ ONLY"))
        db.execute(text("SET LOCAL statement_timeout='5s'"))
        audits = db.query(AuditLog).filter_by(user_id=params["user_id"], action=proof_module.ACTION).all()
        require(len(audits) == 1, "COPY_RESUME_PROOF_AUDIT_MISSING_OR_AMBIGUOUS")
        import json

        payload = json.loads(audits[0].payload)
        require(set(payload) == {"proofSHA256", "preparationPlanSHA256", "resultSHA256", "challengeSHA256", "passwordAuditID", "source"}
                and payload["proofSHA256"] == proof["proofSHA256"]
                and payload["preparationPlanSHA256"] == proof["preparationPlanSHA256"]
                and payload["resultSHA256"] == proof["resultSHA256"]
                and payload["source"] == "holder_real_aliyun_f2_password_initialization", "COPY_RESUME_PROOF_AUDIT_CHANGED")
        start = proof_module.utc(proof["issuedAt"]).replace(tzinfo=None)
        end = proof_module.utc(proof["expiresAt"]).replace(tzinfo=None)
        codes = db.query(SmsChallenge).filter(SmsChallenge.phone == phone,
                   SmsChallenge.created_at >= start, SmsChallenge.created_at < end).all()
        require(len(codes) == 1 and codes[0].purpose == "login" and codes[0].state == "sent"
                and codes[0].attempts == 1 and codes[0].consumed_at is not None
                and codes[0].verification_method == "sms"
                and hashlib.sha256(codes[0].id.encode()).hexdigest() == payload["challengeSHA256"],
                "COPY_RESUME_CONSUMED_PROOF_CHANGED")
        original = db.get(AuditLog, payload["passwordAuditID"])
        require(original is not None and original.user_id == params["user_id"]
                and original.action == "auth.password_initialized" and original.entity_type == "user"
                and original.entity_id == params["user_id"] and original.payload is None,
                "COPY_RESUME_PASSWORD_AUDIT_CHANGED")
        grants = db.query(AuditLog.id).filter_by(user_id=params["user_id"], action="operator.platform_admin_granted",
                                                entity_type="user", entity_id=params["user_id"]).all()
        require(len(grants) == 1, "COPY_RESUME_GRANT_AUDIT_CHANGED")
    phone = None
    return {"copyAdministratorPrepared": True, "copyAdministratorReused": True,
            "sourcePromoted": False, "proofSHA256": proof["proofSHA256"]}


class ClonePasswordGate:
    """Keep one object for the operator session; never restart to refund attempts."""

    def __init__(self, params):
        validate_params(params)
        self.params = params.copy()
        self.attempts = 0
        self.verified = False

    def submit(self, body):
        require(isinstance(body, dict) and set(body) == {"password"}, "CLONE_LOGIN_BODY_INVALID")
        require(not self.verified, "CLONE_LOGIN_ALREADY_VERIFIED")
        validate_password(body["password"])
        self.attempts += 1
        require(self.attempts <= 3, "CLONE_PASSWORD_ATTEMPTS_EXHAUSTED")
        result = request_sequence(self.params, body["password"])
        self.verified = True
        return result
