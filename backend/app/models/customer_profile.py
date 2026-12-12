"""Optional, private profile fields for the customer space."""

from sqlalchemy import CheckConstraint, ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class CustomerProfile(Base):
    __tablename__ = "customer_profiles"
    __table_args__ = (
        CheckConstraint("gender IN ('female','male')", name="ck_customer_profile_gender"),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    nickname: Mapped[str | None] = mapped_column(String(100))
    gender: Mapped[str | None] = mapped_column(String(6))
    birthday: Mapped[str | None] = mapped_column(String(5))
    avatar: Mapped[bytes | None] = mapped_column(LargeBinary)
