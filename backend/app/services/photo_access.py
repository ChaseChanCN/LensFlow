"""Object-level media authorization, grounded in persisted Photo -> Order links."""

from sqlalchemy import and_, false, or_
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenException, NotFoundException
from app.models.order import Order
from app.models.photo import Photo
from app.models.user import User
from app.services.tenancy import (
    active_membership,
    authorize_business,
    require_photographer_capability,
)


def photo_write_scope(db: Session, model, user: User):
    """Bounded SQL scope for batches; management alone cannot authorize photo writes."""
    if user.role != "photographer" or not user.is_active:
        return false()
    legacy = and_(model.company_id.is_(None), model.photographer_id == user.id)
    member = active_membership(db, user)
    if member is None or not member.is_photographer:
        return legacy
    tenant = model.company_id == member.company_id
    if member.role == "photographer":
        tenant = and_(tenant, model.photographer_id == user.id)
    elif member.role != "company_admin":
        return legacy
    return or_(legacy, tenant)


def require_order_access(db: Session, order_id: int, user: User, *, write: bool = False) -> Order:
    order = db.get(Order, order_id)
    if order is None:
        raise NotFoundException("Order")
    # Preserve the existing absence of platform-admin private media access.
    if user.role == "admin":
        raise ForbiddenException(detail="Platform approval does not grant private media access")
    authorize_business(db, order, user, write=write)
    if write:
        require_photographer_capability(db, user, order.company_id)
    return order


def require_photo_access(db: Session, photo_id: int, user: User, *, write: bool = False) -> Photo:
    photo = db.get(Photo, photo_id)
    if photo is None:
        raise NotFoundException("Photo")
    # Never authorize against a client-supplied order_id or storage key.
    require_order_access(db, photo.order_id, user, write=write)
    return photo
