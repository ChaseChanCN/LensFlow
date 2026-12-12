"""Customer-facing stable identity; production Booking/Order state stays authoritative."""

from datetime import datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class CustomerServiceOrder(Base):
    __tablename__ = "customer_service_orders"
    __table_args__ = (
        CheckConstraint(
            "(booking_id IS NOT NULL AND legacy_order_id IS NULL) OR "
            "(booking_id IS NULL AND legacy_order_id IS NOT NULL)",
            name="ck_customer_service_anchor",
        ),
        CheckConstraint(
            "resolution IS NULL OR resolution = 'rejected'", name="ck_customer_service_resolution"
        ),
    )
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    booking_id: Mapped[int | None] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), unique=True, nullable=True
    )
    legacy_order_id: Mapped[int | None] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), unique=True, nullable=True
    )
    client_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    company_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    resolution: Mapped[str | None] = mapped_column(String(20), nullable=True)
    resolution_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_time: Mapped[str | None] = mapped_column(String(5), nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)


class StudioPublicLogo(Base):
    __tablename__ = "studio_public_logos"
    company_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    mime: Mapped[str] = mapped_column(String(20), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
