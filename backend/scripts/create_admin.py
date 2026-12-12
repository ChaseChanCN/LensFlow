"""Operator-only promotion of an existing phone-verified base account.

Run from backend: python -m scripts.create_admin --phone ...
No account creation, password reset, phone-specific privilege or HTTP route.
"""

import argparse

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.exceptions import ConflictException
from app.models.audit import AuditLog
from app.models.company import CompanyMembership
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.schemas.sms_auth import Phone
from app.services.phone_identity_trust import phone_identity_trusted


class AdminInput(BaseModel):
    model_config = {"extra": "forbid"}
    phone: Phone


def provision_admin(db: Session, request: AdminInput) -> User:
    identity = db.get(PhoneIdentity, request.phone)
    user = db.get(User, identity.user_id) if identity else None
    if (
        not phone_identity_trusted(identity)
        or not user
        or not user.is_active
        or user.role != "client"
        or db.query(CompanyMembership.id).filter_by(user_id=user.id).first()
    ):
        raise ConflictException("需要无公司成员身份的可信手机号基础账户；未修改身份")
    user.role = "admin"
    db.add(
        AuditLog(
            user_id=user.id,
            action="operator.platform_admin_granted",
            entity_type="user",
            entity_id=user.id,
        )
    )
    db.commit()
    db.refresh(user)
    return user


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phone", required=True)
    args = parser.parse_args()
    request = AdminInput(phone=args.phone)
    with SessionLocal() as db:
        user = provision_admin(db, request)
        print(f"Administrator created: id={user.id}")


if __name__ == "__main__":
    main()
