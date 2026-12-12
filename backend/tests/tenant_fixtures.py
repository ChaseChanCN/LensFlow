"""Explicit tenant setup for existing tests that create NEW bookings after f2."""

from app.core.database import SessionLocal
from app.models.company import Company, CompanyMembership
from app.models.user import User


def approved_studio(db, photographer):
    company = Company(
        name=f"Isolated studio {photographer.id}",
        normalized_name=f"isolated studio {photographer.id}",
        status="approved",
        founder_user_id=photographer.id,
    )
    db.add(company)
    db.flush()
    db.add(
        CompanyMembership(
            company_id=company.id,
            user_id=photographer.id,
            role="photographer",
            status="active",
            is_bookable=True,
        )
    )
    db.commit()
    return company.id


def workflow_company(db):
    """Explicit shared tenant for the old end-to-end workflow test modules."""
    company = db.query(Company).filter_by(normalized_name="isolated workflow studio").first()
    if company is None:
        founder = User(name="Isolated company operator", role="photographer")
        db.add(founder)
        db.flush()
        company = Company(
            name="Isolated workflow studio",
            normalized_name="isolated workflow studio",
            founder_user_id=founder.id,
            status="approved",
        )
        db.add(company)
        db.flush()
        db.add(
            CompanyMembership(
                company_id=company.id,
                user_id=founder.id,
                role="company_admin",
                status="active",
                is_bookable=False,
            )
        )
        db.commit()
    return company


def workflow_company_id():
    with SessionLocal() as db:
        return workflow_company(db).id


def activate_workflow_photographer(db, user):
    company = workflow_company(db)
    db.add(
        CompanyMembership(
            company_id=company.id,
            user_id=user.id,
            role="photographer",
            status="active",
            is_bookable=True,
        )
    )
    db.commit()
