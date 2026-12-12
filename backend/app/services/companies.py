"""Atomic tenant admission and approval, independent of consumer identities."""

from datetime import datetime, timezone

from sqlalchemy import text, update
from sqlalchemy.exc import IntegrityError

from app.core import auth_pilot
from app.core.config import settings
from app.core.exceptions import (
    ConflictException,
    ForbiddenException,
    NotFoundException,
    ValidationException,
)
from app.core.security import hash_password
from app.models.company import Company, CompanyMembership, CompanyReview
from app.models.order import Order
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.schemas.company import BusinessSession, MemberResponse
from app.services import sms_auth
from app.services.phone_identity_trust import phone_identity_trusted
from app.services.tenancy import approved_company, company_admin


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def require_b(user, db=None):
    if user.role == "photographer":
        return
    identity = (
        db.query(PhoneIdentity).filter_by(user_id=user.id).first() if db is not None else None
    )
    if user.role != "client" or not phone_identity_trusted(identity):
        raise ForbiddenException("申请公司需要可信手机号基础账户")


def lock_user(db, user):
    db.execute(text("UPDATE users SET id=id WHERE id=:uid"), {"uid": user.id})


def check_available(db, user):
    require_b(user, db)
    lock_user(db, user)
    if (
        db.query(CompanyMembership.id)
        .filter(
            CompanyMembership.user_id == user.id,
            CompanyMembership.status.in_(["pending", "active"]),
        )
        .first()
    ):
        raise ConflictException("已有有效公司或待审核申请")
    # The legacy global role is a B namespace; only approved membership grants capabilities.
    user.role = "photographer"


def create_company(db, user, request):
    check_available(db, user)
    if db.query(Company.id).filter_by(normalized_name=request.name.casefold()).first():
        raise ConflictException("公司名称已登记，请搜索公司或核对申请状态")
    company = Company(
        **request.model_dump(),
        normalized_name=request.name.casefold(),
        founder_user_id=user.id,
        status="pending",
    )
    db.add(company)
    try:
        db.flush()
        db.add(
            CompanyMembership(
                company_id=company.id,
                user_id=user.id,
                role="company_admin",
                status="pending",
                is_photographer=False,
                is_bookable=False,
            )
        )
        db.flush()
    except IntegrityError:
        db.rollback()
        raise ConflictException("公司名称或有效成员申请已存在") from None
    return company


def join_company(db, user, company_id):
    check_available(db, user)
    approved_company(db, company_id, lock=True)
    member = db.query(CompanyMembership).filter_by(company_id=company_id, user_id=user.id).first()
    if member:
        # Reapplication never inherits a former admin/photographer privilege.
        member.status, member.role, member.is_bookable, member.approved_at = (
            "pending",
            "staff",
            False,
            None,
        )
        member.is_photographer = False
    else:
        member = CompanyMembership(
            company_id=company_id,
            user_id=user.id,
            status="pending",
            role="staff",
            is_photographer=False,
            is_bookable=False,
        )
        db.add(member)
    db.flush()
    return member


def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ConflictException("公司名称、手机号或有效成员申请已存在，请刷新后核对") from None


def register(db, request):
    # Existing four-hour C-only pilot cannot authorize a new B signup.
    auth_pilot.require_business(settings, request.phone)
    challenge = sms_auth.verify_challenge(db, request, "register")
    if db.get(PhoneIdentity, request.phone):
        db.commit()  # Preserve the failed OTP attempt, without role conversion.
        raise ConflictException("手机号已有身份；客户不能在此自动升级或合并")
    try:
        user = User(
            name=request.name.strip(),
            role="photographer",
            phone=request.phone,
            email=None,
            password_hash=hash_password(request.password),
        )
        db.add(user)
        db.flush()
        db.add(
            PhoneIdentity(
                phone=request.phone,
                user_id=user.id,
                verified_at=now(),
                verification_method="controlled_fixture"
                if settings.sms_provider == "mock"
                else "sms",
            )
        )
        if request.mode == "create":
            create_company(db, user, request.company)
        else:
            join_company(db, user, request.company_id)
        challenge.consumed_at = now()
        commit(db)
    except IntegrityError:
        db.rollback()
        raise ConflictException("公司名称、手机号或成员申请已存在") from None
    db.refresh(user)
    return user


def login(db, request):
    auth_pilot.require_business(settings, request.phone)
    challenge = sms_auth.verify_challenge(db, request, "login")
    identity = db.get(PhoneIdentity, request.phone)
    user = db.get(User, identity.user_id) if identity else None
    if not user or not user.is_active or user.role != "photographer":
        db.commit()
        raise ForbiddenException("请使用有效企业账号；客户请前往微信或HarmonyOS客户端")
    challenge.consumed_at = now()
    commit(db)
    return user


def member_response(db, member):
    data = {key: getattr(member, key) for key in MemberResponse.model_fields if key != "name"}
    return MemberResponse(**data, name=db.get(User, member.user_id).name)


def session(db, user):
    if user.role == "admin":
        return BusinessSession(user=user)
    require_b(user, db)
    member = (
        db.query(CompanyMembership)
        .filter_by(user_id=user.id)
        .order_by(
            CompanyMembership.status.in_(["pending", "active"]).desc(), CompanyMembership.id.desc()
        )
        .first()
    )
    return BusinessSession(
        user=user,
        company=db.get(Company, member.company_id) if member else None,
        membership=member_response(db, member) if member else None,
        legacy_access_available=bool(
            db.query(Order.id)
            .filter(Order.photographer_id == user.id, Order.company_id.is_(None))
            .first()
        ),
    )


def review_company(db, user, company_id, request):
    company = (
        db.query(Company).filter_by(id=company_id).with_for_update().populate_existing().first()
    )
    if not company:
        raise NotFoundException("Company")
    allowed = {
        ("pending", "approved"),
        ("pending", "rejected"),
        ("approved", "suspended"),
        ("suspended", "approved"),
    }
    previous = company.status
    if previous != request.expected_status or (previous, request.status) not in allowed:
        raise ConflictException("公司状态已改变或不支持该审批操作")
    if (
        db.execute(
            update(Company)
            .where(Company.id == company_id, Company.status == previous)
            .values(
                status=request.status,
                reviewed_by=user.id,
                reviewed_at=now(),
                review_reason=request.reason,
            )
        ).rowcount
        != 1
    ):
        raise ConflictException("公司审批发生并发冲突")
    if previous == "pending":
        member = (
            db.query(CompanyMembership)
            .filter_by(
                company_id=company_id,
                user_id=company.founder_user_id,
                role="company_admin",
                status="pending",
            )
            .first()
        )
        if not member:
            raise ConflictException("创始人申请状态不一致")
        member.status = "active" if request.status == "approved" else "rejected"
        member.approved_at = now() if request.status == "approved" else None
    db.add(
        CompanyReview(
            company_id=company_id,
            actor_id=user.id,
            from_status=previous,
            to_status=request.status,
            reason=request.reason,
            created_at=now(),
        )
    )
    commit(db)
    db.refresh(company)
    return company


def resubmit(db, user, request):
    check_available(db, user)
    company = (
        db.query(Company)
        .filter_by(founder_user_id=user.id, status="rejected")
        .order_by(Company.id.desc())
        .with_for_update()
        .first()
    )
    if not company:
        raise NotFoundException("Rejected company application")
    company.name, company.normalized_name = request.name, request.name.casefold()
    company.description, company.contact_phone = request.description, request.contact_phone
    company.status = "pending"
    company.reviewed_by = company.reviewed_at = company.review_reason = None
    member = db.query(CompanyMembership).filter_by(company_id=company.id, user_id=user.id).first()
    member.status, member.role, member.approved_at, member.is_bookable = (
        "pending",
        "company_admin",
        None,
        False,
    )
    member.is_photographer = False
    db.add(
        CompanyReview(
            company_id=company.id,
            actor_id=user.id,
            from_status="rejected",
            to_status="pending",
            reason="founder resubmitted",
            created_at=now(),
        )
    )
    commit(db)
    db.refresh(company)
    return company


def review_member(db, user, member_id, request):
    owner = company_admin(db, user)
    # Serialize approvals, and serialize against company suspension.
    approved_company(db, owner.company_id, lock=True)
    member = (
        db.query(CompanyMembership)
        .filter_by(id=member_id, company_id=owner.company_id)
        .with_for_update()
        .first()
    )
    if not member:
        raise NotFoundException("Company member")
    if member.role == "company_admin":
        raise ForbiddenException("创始管理员不能通过员工审批接口降权或停用")
    allowed = {
        ("pending", "active"),
        ("pending", "rejected"),
        ("active", "active"),
        ("active", "disabled"),
    }
    if (member.status, request.status) not in allowed:
        raise ConflictException("成员状态已改变或不支持此操作；停用成员须重新申请")
    member.role, member.status = request.role, request.status
    member.is_photographer = request.role == "photographer" and request.status == "active"
    member.is_bookable = request.is_bookable
    member.approved_at = now() if request.status == "active" else None
    commit(db)
    db.refresh(member)
    return member_response(db, member)


def update_bookability(db, user, member_id, request):
    owner = company_admin(db, user)
    approved_company(db, owner.company_id, lock=True)
    member = (
        db.query(CompanyMembership)
        .filter_by(id=member_id, company_id=owner.company_id)
        .populate_existing()
        .with_for_update()
        .first()
    )
    if member is None:
        raise NotFoundException("Company member")
    if member.status != "active":
        raise ConflictException("成员未激活，不能修改可预约设置")
    if member.role not in ("photographer", "company_admin"):
        raise ValidationException("仅摄影师或公司管理员可设置为可预约")
    if request.is_bookable and not member.is_photographer:
        raise ValidationException("请先开启摄影师身份，再设置客户可预约资格")
    person = db.get(User, member.user_id)
    if request.is_bookable and (not person.is_active or person.role != "photographer"):
        raise ConflictException("账号已停用或不再具备企业身份，不能开放预约")
    # Role, status and approval timestamp are deliberately untouched, including
    # when an administrator enables bookings for their own founder membership.
    member.is_bookable = request.is_bookable
    commit(db)
    db.refresh(member)
    return member_response(db, member)


def update_photographer_capability(db, user, member_id, request):
    owner = company_admin(db, user)
    approved_company(db, owner.company_id, lock=True)
    member = (
        db.query(CompanyMembership)
        .filter_by(id=member_id, company_id=owner.company_id)
        .populate_existing()
        .with_for_update()
        .first()
    )
    if member is None:
        raise NotFoundException("Company member")
    if member.user_id != user.id or member.role != "company_admin":
        raise ForbiddenException("仅可在此切换管理员本人的摄影师身份")
    if member.status != "active":
        raise ConflictException("成员未激活，不能修改摄影师身份")
    member.is_photographer = request.is_photographer
    if not member.is_photographer:
        member.is_bookable = False
    commit(db)
    db.refresh(member)
    return member_response(db, member)
