"""A company's editable storefront, published snapshot and uploaded media."""

from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class StudioStorefront(Base, TimestampMixin):
    __tablename__ = "studio_storefronts"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    revision: Mapped[int]
    draft: Mapped[dict] = mapped_column(JSON)
    published: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))


class StudioStorefrontAsset(Base):
    __tablename__ = "studio_storefront_assets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    storage_key: Mapped[str] = mapped_column(String(512))
    size_bytes: Mapped[int]


class StudioStorefrontActivity(Base):
    __tablename__ = "studio_storefront_activity"

    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int]
    action: Mapped[str] = mapped_column(String(24))
    label: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
