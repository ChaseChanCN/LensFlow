"""Platform-reviewed tenants; no automatic assignment of historical business data."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin


class Company(Base, IdMixin, TimestampMixin):
    __tablename__ = "companies"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending','approved','rejected','suspended')", name="ck_company_status"
        ),
    )

    name: Mapped[str] = mapped_column(String(100))
    normalized_name: Mapped[str] = mapped_column(String(200), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    contact_phone: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    founder_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None]
    review_reason: Mapped[str | None] = mapped_column(String(1000))


class CompanyMembership(Base, IdMixin, TimestampMixin):
    __tablename__ = "company_memberships"
    __table_args__ = (
        UniqueConstraint("company_id", "user_id", name="uq_company_membership_user"),
        CheckConstraint(
            "role IN ('company_admin','photographer','staff')", name="ck_membership_role"
        ),
        CheckConstraint(
            "status IN ('pending','active','rejected','disabled')", name="ck_membership_status"
        ),
        CheckConstraint(
            "NOT is_bookable OR role IN ('photographer','company_admin')",
            name="ck_membership_bookable",
        ),
        CheckConstraint(
            "NOT is_bookable OR is_photographer", name="ck_membership_bookable_photographer"
        ),
        CheckConstraint(
            "NOT is_photographer OR role IN ('photographer','company_admin')",
            name="ck_membership_photographer_role",
        ),
        Index(
            "uq_membership_live_user",
            "user_id",
            unique=True,
            sqlite_where=text("status IN ('pending','active')"),
            postgresql_where=text("status IN ('pending','active')"),
        ),
    )

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(20), default="staff")
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    is_photographer: Mapped[bool] = mapped_column(
        Boolean,
        default=lambda context: context.get_current_parameters().get("role") == "photographer",
    )
    is_bookable: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_at: Mapped[datetime | None]


class CompanyReview(Base, IdMixin):
    __tablename__ = "company_reviews"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    from_status: Mapped[str] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime]
