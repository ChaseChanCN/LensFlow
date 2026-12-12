"""Company admission, directory and scoped approvals. Consumer auth remains intact."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.private_auth import PrivateAuthRoute
from app.api.v1.auth import token_response
from app.core.database import get_db
from app.core.exceptions import NotFoundException
from app.deps import get_current_user, require_role
from app.models.company import Company, CompanyMembership
from app.models.user import User
from app.schemas.auth import TokenResponse
from app.schemas.company import (
    BusinessRegister,
    BusinessSession,
    CompanyCreate,
    CompanyPublic,
    CompanyResponse,
    JoinCompany,
    MemberResponse,
    PhotographerPublic,
    ReviewCompany,
    ReviewMember,
    UpdateBookability,
    UpdatePhotographerCapability,
)
from app.schemas.sms_auth import SmsLoginRequest
from app.services import companies
from app.services.tenancy import company_admin

router = APIRouter(tags=["companies"], route_class=PrivateAuthRoute)


@router.post("/business/register", response_model=TokenResponse, status_code=201)
def register(request: BusinessRegister, db: Session = Depends(get_db)):
    return token_response(companies.register(db, request))


@router.post("/business/login", response_model=TokenResponse)
def login(request: SmsLoginRequest, db: Session = Depends(get_db)):
    return token_response(companies.login(db, request))


@router.get("/business/session", response_model=BusinessSession)
def session(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return companies.session(db, user)


@router.post("/business/company", response_model=CompanyResponse, status_code=201)
def create_company(
    request: CompanyCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    company = companies.create_company(db, user, request)
    companies.commit(db)
    db.refresh(company)
    return company


@router.post("/business/join", response_model=MemberResponse, status_code=201)
def join(
    request: JoinCompany, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    member = companies.join_company(db, user, request.company_id)
    companies.commit(db)
    db.refresh(member)
    return companies.member_response(db, member)


@router.post("/business/company/resubmit", response_model=CompanyResponse)
def resubmit(
    request: CompanyCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return companies.resubmit(db, user, request)


@router.get("/companies", response_model=list[CompanyPublic])
def directory(
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0, le=10000),
    db: Session = Depends(get_db),
):
    query = db.query(Company).filter(Company.status == "approved")
    if q.strip():
        # SQLAlchemy escapes %/_ in user input: search is literal, not a wildcard grammar.
        query = query.filter(
            Company.normalized_name.contains(" ".join(q.casefold().split()), autoescape=True)
        )
    return query.order_by(Company.id).offset(offset).limit(limit).all()


def public_company(db, company_id):
    company = db.query(Company).filter_by(id=company_id, status="approved").first()
    if not company:
        raise NotFoundException("Company")
    return company


@router.get("/companies/{company_id}", response_model=CompanyPublic)
def company_detail(company_id: int, db: Session = Depends(get_db)):
    return public_company(db, company_id)


@router.get("/companies/{company_id}/photographers", response_model=list[PhotographerPublic])
def photographers(company_id: int, db: Session = Depends(get_db)):
    public_company(db, company_id)
    return [
        PhotographerPublic(id=row.id, name=row.name)
        for row in db.query(User.id, User.name)
        .join(CompanyMembership, CompanyMembership.user_id == User.id)
        .filter(
            CompanyMembership.company_id == company_id,
            CompanyMembership.status == "active",
            CompanyMembership.role.in_(["photographer", "company_admin"]),
            CompanyMembership.is_bookable.is_(True),
            CompanyMembership.is_photographer.is_(True),
            User.role == "photographer",
            User.is_active.is_(True),
        )
        .order_by(User.id)
        .limit(100)
        .all()
    ]


@router.get("/platform/companies", response_model=list[CompanyResponse])
def platform_companies(
    status: str | None = Query(default=None, pattern="^(pending|approved|rejected|suspended)$"),
    user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    query = db.query(Company)
    if status:
        query = query.filter(Company.status == status)
    return query.order_by(Company.id.desc()).limit(500).all()


@router.patch("/platform/companies/{company_id}/review", response_model=CompanyResponse)
def review(
    company_id: int,
    request: ReviewCompany,
    user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    return companies.review_company(db, user, company_id, request)


@router.get("/company/members", response_model=list[MemberResponse])
def members(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owner = company_admin(db, user)
    return [
        companies.member_response(db, row)
        for row in db.query(CompanyMembership)
        .filter_by(company_id=owner.company_id)
        .order_by(CompanyMembership.id)
        .limit(500)
        .all()
    ]


@router.patch("/company/members/{member_id}", response_model=MemberResponse)
def review_member(
    member_id: int,
    request: ReviewMember,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return companies.review_member(db, user, member_id, request)


@router.patch("/company/members/{member_id}/bookability", response_model=MemberResponse)
def update_bookability(
    member_id: int,
    request: UpdateBookability,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return companies.update_bookability(db, user, member_id, request)


@router.patch("/company/members/{member_id}/photographer", response_model=MemberResponse)
def update_photographer_capability(
    member_id: int,
    request: UpdatePhotographerCapability,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return companies.update_photographer_capability(db, user, member_id, request)
