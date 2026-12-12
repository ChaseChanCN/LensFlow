"""In-memory f2 operator, not a public API or a password-reset mechanism.

PARAMS are frozen by the local launcher. Password/OTP arrive only on stdin.
No app lifespan, migrations, file writes, JWT issuance or role changes.
"""

import hashlib
import json
import re
import secrets
import signal
import sys
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4


def require(value, code):
    if not value:
        raise RuntimeError(code)


def validate_request(value):
    require(isinstance(value, dict), "INVALID_REQUEST")
    op = value.get("op")
    fields = {"status": {"op"}, "send": {"op"}, "initialize": {"op", "code", "password", "confirm"}}
    require(op in fields and set(value) == fields[op], "INVALID_REQUEST")
    if op == "initialize":
        require(isinstance(value["code"], str) and re.fullmatch(r"[0-9]{6}", value["code"]), "INVALID_CODE")
        password = value["password"]
        require(isinstance(password, str) and 8 <= len(password) and len(password.encode()) <= 72
                and "\0" not in password and isinstance(value["confirm"], str)
                and password == value["confirm"], "INVALID_PASSWORD")
    return op


def configure(params):
    import os

    from app.core.config import settings
    from app.core.staging import validate_staging

    from scripts.staging_v2.runtime import verify_source

    require(settings.app_env == "staging" and settings.staging_profile == "auth-m2-r1"
            and settings.sms_provider == "aliyun", "OLD_REAL_PROVIDER_REQUIRED")
    require(os.environ.get("LENSFLOW_SOURCE_SHA256") == params["oldSource"], "OLD_SOURCE_CHANGED")
    verify_source(params["oldSource"])
    require(settings.db_type == "postgresql" and settings.db_pg_name == params["database"]
            and settings.db_pg_user == params["database"] and settings.db_pg_host == "db", "DB_TARGET_CHANGED")
    # The already installed credentials remain inside this child process only.
    # Parent API settings, files, previous pilot IDs and quota counters are untouched.
    settings.sms_enabled = True
    settings.staging_auth_sms_approved = True
    settings.staging_auth_pilot_id = params["pilotID"]
    settings.staging_auth_pilot_started_at = params["issuedAt"]
    settings.staging_auth_pilot_expires_at = params["expiresAt"]
    settings.staging_auth_pilot_sms_limit = 1
    settings.wechat_auth_enabled = False
    settings.staging_auth_wechat_approved = False
    settings.wechat_app_secret = ""
    require(settings.sms_sign_name == "时隙摄影工作室"
            and settings.sms_login_template_code == "SMS_512641429"
            and settings.sms_code_ttl_seconds <= 300, "SMS_TEMPLATE_CHANGED")
    validate_staging(settings)


class Preparation:
    def __init__(self, params):
        self.params = params
        self.sent = False
        self.challenge_id = None
        self.initialized = False
        self.calls = {"status": 0, "send": 0, "initialize": 0}

    def eligible(self, db, *, allow_initialized=False):
        from app.models.sms_auth import PhoneIdentity
        from app.models.user import User
        from sqlalchemy import text

        require(db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                == "f2b4c6d8e090", "SOURCE_REVISION_CHANGED")
        user = db.get(User, self.params["userID"], populate_existing=True)
        identity = db.query(PhoneIdentity).filter_by(user_id=self.params["userID"]).one_or_none()
        require(user is not None and user.is_active and user.role == "client" and identity is not None
                and identity.verified_at is not None and user.phone == identity.phone
                and hashlib.sha256(identity.phone.encode()).hexdigest() == self.params["phoneSHA256"],
                "ACCOUNT_IDENTITY_CHANGED")
        require(db.execute(text("SELECT count(*) FROM company_memberships WHERE user_id=:uid"),
                           {"uid": user.id}).scalar_one() == 0, "ACCOUNT_MEMBERSHIP_CHANGED")
        require(allow_initialized or user.password_hash is None, "PASSWORD_ALREADY_EXISTS")
        return user, identity

    def send(self, db, user, identity):
        from app.core.config import settings
        from app.core.exceptions import AppException
        from app.models.sms_auth import SmsChallenge
        from app.services import aliyun_sms, sms_auth, sms_provider
        from app.services.auth_pilot import reserve
        from app.services.customer_workflow import utcnow
        from sqlalchemy import update

        require(not self.sent, "ONE_SMS_ATTEMPT_ONLY")
        self.sent = True  # Unknown/failure never becomes a retry or another paid send.
        sms_provider.require_config()
        now = utcnow()
        # Same existing admission order and limits; deliberately no expired-row cleanup.
        for scope, subject, seconds, limit in [
            ("global-minute", "all", 60, settings.sms_global_minute_limit),
            ("global-day", "all", 86400, settings.sms_global_day_limit),
            ("phone-hour", identity.phone, 3600, settings.sms_phone_hour_limit),
            ("phone-day", identity.phone, 86400, settings.sms_phone_day_limit),
            ("ip-hour", "account-preparation", 3600, settings.sms_ip_hour_limit),
            ("device-hour", "account-preparation", 3600, settings.sms_device_hour_limit),
            ("device-day", "account-preparation", 86400, settings.sms_device_day_limit),
            ("account-hour", str(user.id), 3600, settings.sms_account_hour_limit),
        ]:
            sms_auth.quota(db, scope, subject, seconds, limit, now)
        # Serialize against the live API using its existing deterministic phone lock.
        from app.models.sms_auth import SmsRateBucket
        from sqlalchemy.dialects.postgresql import insert

        lock_key = sms_auth.digest("phone-lock\0" + identity.phone)
        db.execute(insert(SmsRateBucket).values(key=lock_key, count=0, expires_at=now + timedelta(days=2))
                   .on_conflict_do_nothing(index_elements=["key"]))
        db.execute(update(SmsRateBucket).where(SmsRateBucket.key == lock_key)
                   .values(expires_at=now + timedelta(days=2)))
        require(not db.query(SmsChallenge.id).filter(SmsChallenge.phone == identity.phone,
                    SmsChallenge.created_at > now - timedelta(seconds=settings.sms_resend_seconds)).first(),
                "SMS_COOLDOWN")
        reserve(db, "sms")
        cid, code = uuid4().hex, f"{secrets.randbelow(1_000_000):06d}"
        db.add(SmsChallenge(id=cid, phone=identity.phone, purpose="login",
                           code_digest=sms_auth.code_digest(cid, identity.phone, "login", code),
                           state="sending", attempts=0, created_at=now,
                           expires_at=now + timedelta(seconds=settings.sms_code_ttl_seconds)))
        db.commit()
        self.challenge_id = cid
        try:
            sms_provider.send_code(identity.phone, code, "login", cid)
        except aliyun_sms.SmsDeliveryError as error:
            state = "unknown" if error.uncertain else "failed"
            db.execute(update(SmsChallenge).where(SmsChallenge.id == cid).values(state=state))
            db.commit()
            raise AppException("SMS_SEND_UNCERTAIN" if error.uncertain else "SMS_SEND_FAILED",
                               "", status_code=503) from None
        finally:
            code = None
        db.execute(update(SmsChallenge).where(SmsChallenge.id == cid)
                   .values(state="sent", expires_at=utcnow() + timedelta(seconds=settings.sms_code_ttl_seconds)))
        db.commit()
        return {"sent": True, "delivery": "provider_accepted", "maxSMS": 1}

    def initialize(self, db, user, identity, body):
        from app.core.security import hash_password
        from app.models.audit import AuditLog
        from app.models.company import CompanyMembership
        from app.models.sms_auth import PhoneIdentity
        from app.models.user import User
        from app.services import sms_auth
        from app.services.customer_workflow import utcnow
        from sqlalchemy import exists, update

        require(self.sent and self.challenge_id is not None, "SMS_REQUIRED")
        challenge = sms_auth.verify_challenge(db, SimpleNamespace(phone=identity.phone,
                    challenge_id=self.challenge_id, code=body["code"]), "login")
        require(challenge.created_at >= datetime.fromisoformat(self.params["issuedAt"]).replace(tzinfo=None)
                and challenge.created_at >= utcnow() - timedelta(minutes=5), "FRESH_CODE_REQUIRED")
        same_identity = exists().where(PhoneIdentity.user_id == User.id,
                                      PhoneIdentity.phone == identity.phone,
                                      PhoneIdentity.verified_at == identity.verified_at)
        result = db.execute(update(User).where(User.id == user.id, User.password_hash.is_(None),
                            User.is_active.is_(True), User.role == "client", User.phone == identity.phone, same_identity,
                            ~exists().where(CompanyMembership.user_id == User.id))
                            .values(password_hash=hash_password(body["password"]))
                            .execution_options(synchronize_session=False))
        require(result.rowcount == 1, "PASSWORD_ALREADY_EXISTS")
        challenge.consumed_at = utcnow()
        db.add(AuditLog(user_id=user.id, action="auth.password_initialized", entity_type="user", entity_id=user.id))
        require(datetime.now(UTC) < datetime.fromisoformat(self.params["expiresAt"]), "PREPARATION_EXPIRED")
        db.commit()
        self.initialized = True
        return {"initialized": True, "role": "client", "promoted": False, "publicLoginVerified": False}

    def handle(self, body):
        from app.core import auth_pilot
        from app.core.config import settings
        from app.core.database import SessionLocal

        op = validate_request(body)
        require(datetime.fromisoformat(self.params["issuedAt"]) <= datetime.now(UTC)
                < datetime.fromisoformat(self.params["expiresAt"]), "PREPARATION_EXPIRED")
        self.calls[op] += 1
        require(self.calls[op] <= {"status": 20, "send": 1, "initialize": 5}[op], "OPERATION_BUDGET")
        auth_pilot.require_window(settings)
        with SessionLocal() as db:
            try:
                if db.bind.dialect.name == "postgresql":
                    from sqlalchemy import text

                    db.execute(text("SET LOCAL statement_timeout='5s'"))
                    db.execute(text("SET LOCAL lock_timeout='3s'"))
                user, identity = self.eligible(db, allow_initialized=op == "status" and self.initialized)
                auth_pilot.require_phone(settings, identity.phone)
                if op == "status":
                    return {"ready": True, "maskedPhone": identity.phone[:6] + "****" + identity.phone[-4:],
                            "canInitialize": user.password_hash is None, "initialized": self.initialized,
                            "role": "client", "smsAttempted": self.sent, "maxSMS": 1,
                            "expiresAt": self.params["expiresAt"]}
                return self.send(db, user, identity) if op == "send" else self.initialize(db, user, identity, body)
            except Exception:
                db.rollback()
                raise


def main(params):
    import logging

    from app.core.exceptions import AppException

    logging.disable(logging.CRITICAL)
    remaining = (datetime.fromisoformat(params["expiresAt"]) - datetime.now(UTC)).total_seconds()
    require(0 < remaining <= 1200, "PREPARATION_EXPIRED")
    signal.setitimer(signal.ITIMER_REAL, remaining)
    configure(params)
    service = Preparation(params)
    for _ in range(26):
        line = sys.stdin.buffer.readline(8193)
        if not line:
            break
        try:
            require(len(line) <= 8192 and line.endswith(b"\n"), "REQUEST_TOO_LARGE")
            result = {"ok": True, "data": service.handle(json.loads(line))}
        except Exception as error:  # noqa: BLE001 - redact all private exceptions.
            code = (error.code if isinstance(error, AppException) else str(error)
                    if type(error) is RuntimeError and re.fullmatch(r"[A-Z0-9_]+", str(error))
                    else "PREPARATION_FAILED")
            result = {"ok": False, "code": code}
        finally:
            line = None
        print(json.dumps(result), flush=True)


if "PARAMS" in globals():
    main(globals()["PARAMS"])
