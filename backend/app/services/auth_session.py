"""Single-token logout compatible with existing JWTs and stable User IDs."""

import hashlib
from datetime import UTC, datetime

from sqlalchemy import delete, exists
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.core.exceptions import UnauthorizedException
from app.core.security import decode_access_token
from app.models.auth_session import RevokedAccessToken
from app.services.customer_workflow import utcnow


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def not_revoked_predicate(token):
    # Fold the indexed revocation check into the existing User lookup. A second
    # round trip would regress the catalog/customer SQL query budget on every request.
    return ~exists().where(RevokedAccessToken.token_digest == token_digest(token))


def revoke(db, token, user):
    payload = decode_access_token(token)
    try:
        expires = datetime.fromtimestamp(payload["exp"], UTC).replace(tzinfo=None)
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        raise UnauthorizedException("Invalid token expiry") from None
    expired = (
        db.query(RevokedAccessToken.token_digest)
        .filter(RevokedAccessToken.expires_at < utcnow())
        .limit(200)
        .all()
    )
    if expired:
        db.execute(
            delete(RevokedAccessToken).where(
                RevokedAccessToken.token_digest.in_([r[0] for r in expired])
            )
        )
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    db.execute(
        insert(RevokedAccessToken)
        .values(
            token_digest=token_digest(token),
            user_id=user.id,
            expires_at=expires,
            revoked_at=utcnow(),
        )
        .on_conflict_do_nothing(index_elements=["token_digest"])
    )
    db.commit()
