"""Persisted tenant authorization, shared by business, media and batch APIs."""

from sqlalchemy import and_, false, or_

from app.core.exceptions import ForbiddenException, ValidationException
from app.models.booking import Booking
from app.models.company import Company, CompanyMembership
from app.models.user import User


def active_membership(db, user):
    if user.role != "photographer" or not user.is_active:
        return None
    return (
        db.query(CompanyMembership)
        .join(Company, Company.id == CompanyMembership.company_id)
        .filter(
            CompanyMembership.user_id == user.id,
            CompanyMembership.status == "active",
            Company.status == "approved",
        )
        .populate_existing()
        .first()
    )


def company_admin(db, user):
    member = active_membership(db, user)
    if member is None or member.role != "company_admin":
        raise ForbiddenException("需要已审核公司的有效管理员身份")
    return member


def require_photographer_capability(db, user, company_id):
    """Photo writes require a distinct capability; company management alone is insufficient."""
    if user.role != "photographer" or not user.is_active:
        raise ForbiddenException("需要有效摄影师身份")
    if company_id is None:
        # Object-level ownership must still be checked separately for legacy work.
        return None
    member = active_membership(db, user)
    if member is None or member.company_id != company_id or not member.is_photographer:
        raise ForbiddenException("需要所属公司的有效摄影师身份")
    return member


def business_scope(db, model, user, *, write=False):
    if user.role == "admin":
        return false()
    if user.role == "client":
        return false() if write else model.client_id == user.id
    if user.role != "photographer" or not user.is_active:
        return false()
    # A legacy assignment is explicit ownership, not a guessed company mapping.
    legacy = and_(model.company_id.is_(None), model.photographer_id == user.id)
    member = active_membership(db, user)
    if member is None or (write and member.role == "staff"):
        return legacy
    tenant = model.company_id == member.company_id
    if member.role == "photographer":
        assigned = model.photographer_id == user.id
        if model is Booking:
            assigned = or_(
                assigned, and_(model.photographer_id.is_(None), model.status == "pending")
            )
        tenant = and_(tenant, assigned)
    return or_(legacy, tenant)


def authorize_business(db, record, user, *, write=False):
    # record is loaded by the caller from the authoritative database. Do not
    # re-query that same row or look up tenants for an explicit legacy assignment.
    if user.role == "admin":
        raise ForbiddenException("平台审核身份不授予公司业务访问权限")
    if user.role == "client" and not write and record.client_id == user.id:
        return record
    if user.role == "photographer" and user.is_active:
        if record.company_id is None and record.photographer_id == user.id:
            return record
        if record.company_id is not None:
            member = active_membership(db, user)
            if (
                member
                and member.company_id == record.company_id
                and not (write and member.role == "staff")
            ):
                if member.role in ("company_admin", "staff") or record.photographer_id == user.id:
                    return record
                if (
                    isinstance(record, Booking)
                    and record.photographer_id is None
                    and record.status == "pending"
                ):
                    return record
    raise ForbiddenException("无权访问该公司业务数据")


def approved_company(db, company_id, *, lock=False):
    query = db.query(Company).filter(Company.id == company_id, Company.status == "approved")
    company = (query.with_for_update() if lock else query).populate_existing().first()
    if company is None:
        raise ValidationException("公司不存在或尚未获准预约")
    return company


def bookable_photographer(db, company_id, user_id):
    approved_company(db, company_id)
    member = (
        db.query(CompanyMembership)
        .join(User, User.id == CompanyMembership.user_id)
        .filter(
            CompanyMembership.company_id == company_id,
            CompanyMembership.user_id == user_id,
            CompanyMembership.status == "active",
            CompanyMembership.is_bookable.is_(True),
            CompanyMembership.is_photographer.is_(True),
            CompanyMembership.role.in_(["company_admin", "photographer"]),
            User.role == "photographer",
            User.is_active.is_(True),
        )
        .first()
    )
    if member is None:
        raise ValidationException("摄影师不属于该公司或不可预约")
    return member
