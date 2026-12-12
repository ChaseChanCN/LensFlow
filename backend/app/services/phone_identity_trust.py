"""Phone provenance gates shared by account authentication flows."""

from app.core.config import settings


def phone_identity_trusted(identity, *, app_env: str | None = None) -> bool:
    """Test fixtures must never become accepted verification outside tests."""
    if identity is None or identity.verified_at is None:
        return False
    method = identity.verification_method
    if method in {"sms", "wechat_phone", "trusted_migration"}:
        return True
    environment = settings.app_env if app_env is None else app_env
    return method == "controlled_fixture" and environment == "test"
