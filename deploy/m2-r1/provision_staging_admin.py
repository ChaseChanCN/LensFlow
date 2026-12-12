"""One approved Staging admin INSERT; run in the reviewed image after migration.

Password arrives on stdin, never in argv/output. No public route or promotion.
The caller must have a fresh approved deployment plan and verified backup.
"""

import json
import os
import re
import sys

EMAIL = "staging-admin@lensflow.icu"
NAME = "LensFlow Staging Administrator"
NAMESPACE = "lensflow_s1_de6826c95049bd23"
SOURCE = "454afae5932b7da529c138672dacbbeb83b9946252b9ca964feccfc0ddccef33"


def validate_payload(value):
    if (
        not isinstance(value, dict)
        or set(value) != {"confirmEmail", "password"}
        or value["confirmEmail"] != EMAIL
        or not isinstance(value["password"], str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{32,64}", value["password"])
    ):
        raise ValueError("EXACT_ACCOUNT_AND_INDEPENDENT_RANDOM_PASSWORD_REQUIRED")
    return value["password"]


def provision(db, password):
    from app.core.security import hash_password
    from app.models.user import User

    # Match the established operator CLI: an existing email is never promoted/reset.
    if db.query(User).filter(User.email == EMAIL).first() is not None:
        raise ValueError("ADMIN_EMAIL_ALREADY_EXISTS_NO_ACCOUNT_CHANGED")
    user = User(
        email=EMAIL,
        name=NAME,
        password_hash=hash_password(password),
        role="admin",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user.id


def main():
    try:
        from app.core.config import settings
        from app.core.database import SessionLocal
        from app.core.staging import validate_staging
        from sqlalchemy import text

        from scripts.staging_v2.runtime import verify_source

        if os.environ.get("M2_R1_ACCOUNT_APPROVED") != EMAIL:
            raise ValueError("ACCOUNT_WRITE_NOT_EXPLICITLY_ENABLED")
        verify_source(SOURCE)
        validate_staging(settings)
        if (
            settings.db_pg_name != NAMESPACE + "_app"
            or settings.db_pg_user != NAMESPACE + "_app"
            or settings.staging_profile != "auth-m2-r1"
            or settings.sms_enabled
            or settings.wechat_auth_enabled
        ):
            raise ValueError("EXACT_REVIEWED_STAGING_CONFIGURATION_REQUIRED")
        raw = sys.stdin.buffer.read(2049)
        if len(raw) > 2048:
            raise ValueError("PRIVATE_INPUT_BUDGET")
        password = validate_payload(json.loads(raw))
        with SessionLocal() as db:
            db.execute(text("SET LOCAL statement_timeout='5s'"))
            if (
                db.scalar(text("SELECT pg_try_advisory_xact_lock(1179866950, 3)"))
                is not True
            ):
                raise ValueError("ADMIN_PROVISION_LOCK_BUSY")
            identity = db.execute(
                text(
                    "SELECT current_database(),current_user,r.rolsuper,"
                    "(SELECT version_num FROM alembic_version) FROM pg_roles r "
                    "WHERE r.rolname=current_user"
                )
            ).one()
            if tuple(identity) != (
                NAMESPACE + "_app",
                NAMESPACE + "_app",
                False,
                "e1a3b5c7d989",
            ):
                raise ValueError("DATABASE_IDENTITY_ROLE_OR_REVISION_NOT_APPROVED")
            user_id = provision(db, password)
        print(json.dumps({"status": "ONE_STAGING_ADMIN_CREATED", "userID": user_id}))
        return 0
    except Exception as error:  # noqa: BLE001 -- redact credentials and raw SQL exceptions
        code = (
            str(error)
            if type(error) is ValueError and str(error).isupper()
            else "ADMIN_PROVISION_FAILED"
        )
        print(json.dumps({"status": "FAILED", "errorCode": code}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
