"""WeChat proofs and bindings reference the existing User/PhoneIdentity system."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class WechatIdentity(Base):
    __tablename__ = "wechat_identities"
    __table_args__ = (UniqueConstraint("appid", "user_id", name="uq_wechat_app_user"),)
    appid: Mapped[str] = mapped_column(String(32), primary_key=True)
    openid_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    consented_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    consent_version: Mapped[str] = mapped_column(String(40), nullable=False)


class WechatPhoneProof(Base):
    __tablename__ = "wechat_phone_proofs"
    __table_args__ = (
        CheckConstraint("purpose IN ('enroll','link')", name="ck_wechat_proof_purpose"),
        CheckConstraint("attempts BETWEEN 0 AND 5", name="ck_wechat_proof_attempts"),
    )
    token_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    appid: Mapped[str] = mapped_column(String(32), nullable=False)
    openid_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    phone: Mapped[str] = mapped_column(String(16), nullable=False)
    purpose: Mapped[str] = mapped_column(String(8), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime)


class WechatCodeUse(Base):
    __tablename__ = "wechat_code_uses"
    __table_args__ = (
        CheckConstraint("kind IN ('phone','login')", name="ck_wechat_code_kind"),
        CheckConstraint(
            "state IN ('pending','succeeded','rejected','unknown')", name="ck_wechat_code_state"
        ),
    )
    code_digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    state: Mapped[str] = mapped_column(String(12), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)


class WechatRateBucket(Base):
    __tablename__ = "wechat_rate_buckets"
    __table_args__ = (CheckConstraint("count >= 0", name="ck_wechat_rate_count"),)
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
