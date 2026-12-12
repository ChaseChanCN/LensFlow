"""Default-off operator-owned synthetic accounts; no public seed or arbitrary allowlist."""

import hashlib
import os
import re
from datetime import datetime, timezone

from sqlalchemy import text

from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.staging import synthetic_login_deadline, validate_staging

CLAIM = "s1_synthetic"


def synthetic_accounts(namespace):
    """Fixed names and persisted roles; administrative accounts cannot be added."""
    return {
        f"{name}.{namespace}@example.com": role
        for name, role in (
            ("photographer", "photographer"),
            ("client", "client"),
            ("other-photographer", "photographer"),
            ("other-client", "client"),
        )
    }


def reserved_synthetic_email(settings, email):
    # Keep the reserved namespace out of the ordinary verified-email resolver
    # even when this temporary login is disabled or its ownership checks fail.
    local, separator, domain = email.partition("@")
    if not separator or domain != "example.com":
        return False
    name, dot, namespace = local.partition(".")
    return (
        dot == "."
        and name in {"photographer", "client", "other-photographer", "other-client"}
        and re.fullmatch(r"lensflow_s1_[0-9a-f]{16}", namespace) is not None
    )


def database_identity(db):
    # The actual connection identity and database owner/comment are authoritative.
    return tuple(db.execute(text(
        "SELECT current_database(),current_user,pg_get_userbyid(d.datdba),"
        "shobj_description(d.oid,'pg_database'),r.rolsuper "
        "FROM pg_database d JOIN pg_roles r ON r.rolname=current_user "
        "WHERE d.datname=current_database()"
    )).one())


def synthetic_login_claims(settings, db, user):
    """Authorize the exception only after normal user lookup; password checking stays unchanged."""
    try:
        owned = validate_staging(settings)
        deadline = synthetic_login_deadline(settings)
        if user is None or synthetic_accounts(owned["namespace"]).get(user.email) != user.role:
            raise ValueError()
        expected = (
            settings.db_pg_name, settings.db_pg_user, settings.db_pg_user,
            os.environ.get("S1_OWNER_MARKER"), False,
        )
        if database_identity(db) != expected:
            raise ValueError()
        window_expires = int(deadline.timestamp())
        normal_expires = int(datetime.now(timezone.utc).timestamp()) + (
            settings.jwt_access_token_expire_minutes * 60
        )
        expires = min(window_expires, normal_expires)
        if expires <= int(datetime.now(timezone.utc).timestamp()):
            raise ValueError()
        return {
            "exp": expires,
            CLAIM: {
                "namespace": owned["namespace"],
                "owner_sha256": hashlib.sha256(expected[3].encode()).hexdigest(),
                "window_expires": window_expires,
            },
        }
    except Exception:
        # Do not expose SQL, credentials, ownership values, or raw configuration errors.
        raise ForbiddenException("Synthetic Staging login is unavailable") from None


def validate_synthetic_token(settings, db, user, payload):
    """Only specially issued tokens are rechecked; disabling the switch revokes them immediately."""
    try:
        claims = synthetic_login_claims(settings, db, user)
        expiry = payload.get("exp")
        if (
            payload.get(CLAIM) != claims[CLAIM]
            or type(expiry) is not int
            or expiry > claims[CLAIM]["window_expires"]
            or expiry <= int(datetime.now(timezone.utc).timestamp())
            or payload.get("role") != user.role
        ):
            raise ValueError()
    except Exception:
        raise UnauthorizedException("Synthetic Staging session is no longer valid") from None
