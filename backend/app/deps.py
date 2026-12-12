"""FastAPI dependency injection: auth and RBAC."""

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import exists, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.core.security import decode_access_token
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.services.auth_session import not_revoked_predicate
from app.services.customer_principal import project_customer, require_customer_route
from app.services.staging_synthetic_auth import CLAIM, validate_synthetic_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


def get_current_user(
    request: Request,
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    payload = decode_access_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedException(detail="Invalid token")

    try:
        parsed_id = int(user_id)
        if parsed_id <= 0 or parsed_id > 2**31 - 1:
            raise ValueError
    except (ValueError, TypeError):
        raise UnauthorizedException(detail="Invalid token subject") from None
    methods = ["sms", "wechat_phone", "trusted_migration"]
    if settings.app_env == "test":
        methods.append("controlled_fixture")
    invalid_phone = exists().where(
        PhoneIdentity.user_id == User.id,
        or_(PhoneIdentity.verified_at.is_(None), PhoneIdentity.verification_method.not_in(methods)),
    )
    user = (
        db.query(User)
        .filter(User.id == parsed_id, not_revoked_predicate(token), ~invalid_phone)
        .first()
    )
    if user is None:
        raise UnauthorizedException(detail="User not found")
    if not user.is_active:
        raise UnauthorizedException(detail="User is disabled")
    if payload.get("scope") == "customer":
        # Do not mutate the ORM object, even temporarily: it remains canonical
        # admin in the identity map and must never be flushed as a client.
        if CLAIM in payload:
            raise UnauthorizedException(detail="Invalid customer token")
        principal = project_customer(db, user)
        require_customer_route(request)
        return principal
    if user.role == "admin" and payload.get("role") != "admin":
        # No pre-promotion or unclassified legacy session may inherit platform
        # authority. The explicitly scoped customer branch is handled above.
        raise UnauthorizedException(detail="Sign in again for the current identity")
    if CLAIM in payload:
        validate_synthetic_token(settings, db, user, payload)
    return user


def require_role(*roles: str):
    """Dependency factory: require the user to have one of the specified roles."""

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise ForbiddenException(
                detail=f"Role '{current_user.role}' is not allowed. Required: {roles}"
            )
        return current_user

    return role_checker
