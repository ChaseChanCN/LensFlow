"""Customer-only projections for verified clients and an explicitly reviewed administrator.

This never changes the persisted User role and never grants customer tokens access
to business or onboarding routes. Identity and source admission are rechecked on
each authenticated request and media grant redemption.
"""

import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar

from app.core.config import settings
from app.core.exceptions import ForbiddenException, UnauthorizedException
from app.models.sms_auth import PhoneIdentity
from app.models.wechat_auth import WechatIdentity

CUSTOMER_SCOPE = "customer"
CUSTOMER_AUDIENCE = "lensflow-customer"
TRUSTED_PHONE_METHODS = ("sms", "wechat_phone", "trusted_migration")


@dataclass(frozen=True, slots=True)
class CustomerPrincipal:
    """Immutable public snapshot; deliberately carries no ORM authority or password."""

    id: int
    name: str
    email: str | None
    phone: str
    is_active: bool
    created_at: datetime
    role: ClassVar[str] = "client"
    auth_scope: ClassVar[str] = CUSTOMER_SCOPE


def dual_user_id():
    """Invalid, missing, multiple-ID, or unbound configuration is always disabled."""
    value = settings.auth_dual_customer_user_ids
    source = settings.auth_dual_customer_source_sha256
    if (
        not re.fullmatch(r"[1-9]\d{0,9}", value)
        or int(value) > 2**31 - 1
        or not re.fullmatch(r"[a-f0-9]{64}", source)
        or os.environ.get("LENSFLOW_SOURCE_SHA256") != source
        or not settings.wechat_auth_enabled
        or not re.fullmatch(r"wx[a-fA-F0-9]{16}", settings.wechat_app_id)
    ):
        return None
    return int(value)


def project_customer(db, user):
    """Client scopes need a trusted phone; admin opt-in still needs its WeChat binding."""
    if (
        not user
        or not user.is_active
        or user.role not in ("client", "admin")
        or user.role == "admin"
        and user.id != dual_user_id()
    ):
        raise UnauthorizedException("Customer session unavailable")
    identity = (
        db.query(PhoneIdentity)
        .filter(
            PhoneIdentity.user_id == user.id,
            PhoneIdentity.verified_at.is_not(None),
            PhoneIdentity.verification_method.in_(TRUSTED_PHONE_METHODS),
        )
        .first()
    )
    linked = user.role == "client" or (
        db.query(WechatIdentity.user_id)
        .filter(WechatIdentity.appid == settings.wechat_app_id, WechatIdentity.user_id == user.id)
        .first()
    )
    if identity is None or linked is None:
        raise UnauthorizedException("Customer session unavailable")
    return CustomerPrincipal(
        id=user.id,
        name=user.name,
        email=user.email,
        phone=identity.phone,
        is_active=user.is_active,
        created_at=user.created_at,
    )


# Matched route templates, never URL-prefix checks. New endpoints are denied
# until explicitly reviewed; a client role alone is insufficient for onboarding.
CUSTOMER_ROUTES = frozenset(
    {
        ("GET", "/api/v1/auth/me"),
        ("POST", "/api/v1/auth/logout"),
        ("GET", "/api/v1/customer/account"),
        ("PATCH", "/api/v1/customer/account"),
        ("POST", "/api/v1/customer/account/codes"),
        ("POST", "/api/v1/customer/account/phone"),
        ("POST", "/api/v1/customer/account/close"),
        ("POST", "/api/v1/bookings"),
        ("GET", "/api/v1/bookings/{booking_id}"),
        ("GET", "/api/v1/customer/bookings"),
        ("GET", "/api/v1/customer/orders"),
        ("GET", "/api/v1/customer/service-orders"),
        ("POST", "/api/v1/customer/service-orders"),
        ("GET", "/api/v1/customer/service-orders/{service_id}"),
        ("POST", "/api/v1/customer/service-orders/{service_id}/cancel"),
        ("PATCH", "/api/v1/customer/service-orders/{service_id}/schedule"),
        ("GET", "/api/v1/customer/service-orders/by-booking/{booking_id}"),
        ("GET", "/api/v1/customer/orders/{order_id}"),
        ("GET", "/api/v1/customer/orders/{order_id}/photos"),
        ("GET", "/api/v1/customer/orders/{order_id}/selection"),
        ("PUT", "/api/v1/customer/orders/{order_id}/selection"),
        ("POST", "/api/v1/customer/orders/{order_id}/selection/submit"),
        ("GET", "/api/v1/customer/orders/{order_id}/deliveries"),
        ("GET", "/api/v1/customer/orders/{order_id}/retouch-review"),
        ("POST", "/api/v1/customer/orders/{order_id}/retouch-review"),
        ("POST", "/api/v1/customer/media-grants"),
    }
)


def require_customer_route(request):
    route = request.scope.get("route")
    template = getattr(route, "path", "")
    # Current FastAPI keeps the included router's inner template (/auth/me),
    # while older versions cloned its /api/v1 prefix onto the route. Accept only
    # these exact two representations, AND bind them to the actual API path.
    # Nested routers expose this exact inner template on current FastAPI.
    # Still bind it to the full actual API path below; never accept a prefix.
    if template == "/orders/{order_id}/retouch-review":
        template = "/api/v1/customer" + template
    if not template.startswith("/api/v1/"):
        template = "/api/v1" + template
    pattern = re.escape(template)
    for parameter in ("order_id", "booking_id"):
        pattern = pattern.replace(re.escape("{" + parameter + "}"), r"[1-9]\d*")
    pattern = pattern.replace(re.escape("{service_id}"), r"[a-f0-9]{32}")
    if (request.method, template) not in CUSTOMER_ROUTES or re.fullmatch(
        pattern, request.scope.get("path", "")
    ) is None:
        raise ForbiddenException("Customer session cannot access this workspace operation")


def token_claims(user):
    if isinstance(user, CustomerPrincipal):
        return {"role": "client", "scope": CUSTOMER_SCOPE, "aud": CUSTOMER_AUDIENCE}
    return {"role": user.role}
