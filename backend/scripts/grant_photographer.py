"""Trusted operator CLI, no public endpoint. Preserve User ID and order ownership.

Requires existing shell/database administration access and explicit ID agreement.
Never run automatically during migrations, signup or application startup.
"""

import argparse

from sqlalchemy import update

from app.core.database import SessionLocal
from app.core.exceptions import ConflictException
from app.models.audit import AuditLog
from app.models.user import User


def grant(db, user_id):
    result = db.execute(
        update(User)
        .where(User.id == user_id, User.role == "client", User.is_active.is_(True))
        .values(role="photographer")
    )
    if result.rowcount != 1:
        db.rollback()
        raise ConflictException("Active client not found; no role changed")
    db.add(
        AuditLog(
            user_id=None,
            action="operator.grant_photographer",
            entity_type="User",
            entity_id=user_id,
            payload='{"from":"client","to":"photographer"}',
        )
    )
    db.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user-id", required=True, type=int)
    parser.add_argument("--confirm-user-id", required=True, type=int)
    args = parser.parse_args()
    if args.user_id <= 0 or args.user_id != args.confirm_user_id:
        parser.error("Positive user ID must be explicitly confirmed")
    with SessionLocal() as db:
        grant(db, args.user_id)
    print("Photographer role granted to explicitly selected user")


if __name__ == "__main__":
    main()
