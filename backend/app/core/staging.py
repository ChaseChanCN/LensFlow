"""S1 deployment checks. Development and production retain their own configuration."""

import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path


def validate_staging(settings, environ=None):
    env = os.environ if environ is None else environ
    if settings.app_env != "staging":
        raise RuntimeError("S1 requires APP_ENV=staging")
    namespace = env.get("S1_NAMESPACE", "")
    marker = env.get("S1_OWNER_MARKER", "")
    if not re.fullmatch(r"lensflow_s1_[0-9a-f]{16}", namespace) or not re.fullmatch(
        r"s1-owned:[0-9a-f]{64}", marker
    ):
        raise RuntimeError("S1 resource ownership marker required")
    if (
        settings.db_type != "postgresql"
        or settings.db_pg_host not in {"db", "127.0.0.1"}
        or settings.db_pg_name != namespace + "_app"
        or settings.db_pg_user != namespace + "_app"
    ):
        raise RuntimeError("S1 requires its dedicated PostgreSQL target")
    storage_allowed = settings.storage_local_path == "/srv/lensflow/media"
    # Local OS validation uses an explicitly marked, newly created workspace.
    if not storage_allowed and env.get("S1_LOCAL_WORKSPACE"):
        import json

        root = Path(env["S1_LOCAL_WORKSPACE"]).resolve()
        try:
            owner = json.loads((root / "owner.json").read_text())
            storage_allowed = (
                root.name == namespace
                and owner == {"namespace": namespace, "marker": marker}
                and not (root / "media").is_symlink()
                and Path(settings.storage_local_path).resolve() == root / "media"
            )
        except (OSError, ValueError):
            storage_allowed = False
    if (
        settings.app_debug
        or settings.storage_type != "local"
        or not storage_allowed
        or len(settings.jwt_secret_key) < 64
        or len(settings.db_pg_password) < 32
        or settings.jwt_secret_key == settings.db_pg_password
        or any(s in settings.jwt_secret_key.lower() for s in ["example", "changeme", "change-this"])
    ):
        raise RuntimeError("Unsafe S1 security or storage configuration")
    auth_profile = None
    if settings.staging_profile == "auth-m2-r1":
        from app.core.auth_staging import validate_auth_staging

        auth_profile = validate_auth_staging(settings, env)
    elif (
        settings.auth_continuous_enabled
        or settings.sms_enabled
        or settings.staging_auth_cloud_release_admin_user_ids
        or settings.wechat_auth_enabled
        or settings.auth_legacy_password_enabled
        or settings.notifications_enabled
        or settings.bark_device_key
        or settings.wechat_work_webhook_url
        or settings.wechat_app_secret
        or settings.obs_ak
        or settings.obs_sk
        or settings.obs_bucket
        or settings.cors_origin_list
    ):
        raise RuntimeError("S1 external channels and unreviewed origins must remain disabled")
    if settings.staging_synthetic_login_enabled:
        # An expired temporary login must not prevent the core API from restarting.
        synthetic_login_deadline(settings, require_active=False)
    result = {
        "namespace": namespace,
        "database": settings.db_pg_name,
        "externalChannels": "disabled",
    }
    if auth_profile:
        result["authProfile"] = auth_profile
        result["externalChannels"] = (
            ("continuous-auth-only" if auth_profile.get("continuousAuth") else "bounded-auth-only")
            if (settings.sms_enabled or settings.wechat_auth_enabled)
            else "disabled"
        )
    return result


def synthetic_login_deadline(settings, now=None, *, require_active=True):
    """An explicit absolute UTC deadline, never a renewable relative lifetime."""
    if not settings.staging_synthetic_login_enabled or settings.app_env != "staging":
        raise RuntimeError("Synthetic login is disabled outside owned Staging")
    value = settings.staging_synthetic_login_expires_at
    try:
        deadline = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise RuntimeError("Synthetic login requires an explicit UTC deadline") from None
    current = now or datetime.now(timezone.utc)
    if (
        deadline.tzinfo is None
        or deadline.utcoffset() != timedelta(0)
        or deadline - current > timedelta(hours=4)
        or (require_active and deadline <= current)
    ):
        raise RuntimeError("Synthetic login deadline must be UTC and within four hours")
    return deadline


def storage_ready(settings):
    """Only probes the configured local directory; does not call providers."""
    import tempfile

    try:
        root = Path(settings.storage_local_path)
        for folder in [root, root.with_name(root.name + ".lensflow-cache")]:
            if not folder.is_dir() or folder.is_symlink():
                return False
            with tempfile.TemporaryFile(dir=folder) as probe:
                probe.write(b"S1-ready")
                probe.seek(0)
                if probe.read() != b"S1-ready":
                    return False
        return True
    except OSError:
        return False
