"""Photographer-private rendered assets; never a published Delivery/RetouchVersion."""

from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TimestampMixin


class PhotoRendition(Base, IdMixin, TimestampMixin):
    __tablename__ = "photo_renditions"
    __table_args__ = (
        UniqueConstraint("user_id", "request_id", name="uq_rendition_request"),
        UniqueConstraint(
            "photo_id", "user_id", "draft_revision", "source_sha256", name="uq_rendition_draft"
        ),
        UniqueConstraint("photo_id", "version_no", name="uq_rendition_version"),
        CheckConstraint("version_no > 0 AND draft_revision > 0", name="ck_rendition_versions"),
        CheckConstraint(
            "state IN ('queued','generating','storing','ready','failed')", name="ck_rendition_state"
        ),
    )
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    request_id: Mapped[str] = mapped_column(String(36), nullable=False)
    draft_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    parameters_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    source_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(16), nullable=False)
    lease_token: Mapped[str] = mapped_column(String(32), nullable=False)
    lease_expires_at: Mapped[datetime] = mapped_column(nullable=False)
    storage_key: Mapped[str | None] = mapped_column(String(100), nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mime: Mapped[str] = mapped_column(String(32), nullable=False, default="image/jpeg")
    failure_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
