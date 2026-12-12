"""Owner-scoped temporary real-password login; isolated SQLite, no external service."""

from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from app.api.v1 import auth
from app.core.config import Settings, settings
from app.core.database import SessionLocal
from app.core.security import create_access_token, decode_access_token, hash_password
from app.core.staging import validate_staging
from app.models.email_identity import EmailIdentity
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.services import staging_synthetic_auth as synthetic
from app.services.customer_workflow import utcnow

NAMESPACE = "lensflow_s1_0123456789abcdef"
MARKER = "s1-owned:" + "c" * 64
PASSWORD = "synthetic-local-password-2026"
ACCOUNT_NAMES = ("photographer", "client", "other-photographer", "other-client")


@pytest.fixture
def owned(client, monkeypatch):
    """Patch settings after TestClient startup; the existing engine stays isolated SQLite."""
    deadline = datetime.now(timezone.utc) + timedelta(hours=2)
    values = {
        "app_env": "staging",
        "app_debug": False,
        "db_type": "postgresql",
        "db_pg_host": "db",
        "db_pg_name": NAMESPACE + "_app",
        "db_pg_user": NAMESPACE + "_app",
        "db_pg_password": "a" * 64,
        "jwt_secret_key": "b" * 96,
        "storage_type": "local",
        "storage_local_path": "/srv/lensflow/media",
        "auth_legacy_password_enabled": False,
        "notifications_enabled": False,
        "sms_enabled": False,
        "wechat_auth_enabled": False,
        "bark_device_key": "",
        "wechat_work_webhook_url": "",
        "wechat_app_secret": "",
        "obs_ak": "",
        "obs_sk": "",
        "obs_bucket": "",
        "cors_origins": "",
        "staging_synthetic_login_enabled": True,
        "staging_synthetic_login_expires_at": deadline.isoformat(),
    }
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setenv("S1_NAMESPACE", NAMESPACE)
    monkeypatch.setenv("S1_OWNER_MARKER", MARKER)
    identity = Mock(return_value=(NAMESPACE + "_app",) * 3 + (MARKER, False))
    monkeypatch.setattr(synthetic, "database_identity", identity)
    digest = hash_password(PASSWORD)
    with SessionLocal() as db:
        rows = [
            User(email=email, name="SYNTHETIC_TEST", role=role, password_hash=digest)
            for email, role in synthetic.synthetic_accounts(NAMESPACE).items()
        ]
        rows += [
            User(
                email="ordinary@example.com",
                name="ordinary",
                role="photographer",
                password_hash=digest,
            ),
            User(
                email="controlled-admin@example.com",
                name="admin",
                role="admin",
                password_hash=digest,
            ),
        ]
        db.add_all(rows)
        db.commit()
        ids = {row.email: row.id for row in rows}
        now = utcnow()
        for index, email in enumerate(("ordinary@example.com", "controlled-admin@example.com")):
            user = db.query(User).filter_by(email=email).one()
            phone = f"+86139000000{index:02d}"
            db.add(
                PhoneIdentity(
                    phone=phone, user_id=user.id, verified_at=now, verification_method="sms"
                )
            )
            db.add(
                EmailIdentity(
                    id=f"test-email-{index:02d}", email=email, user_id=user.id, verified_at=now
                )
            )
        db.commit()
    return client, deadline, identity, ids


def login(owned, name="photographer", password=PASSWORD):
    return owned[0].post(
        "/api/v1/auth/login",
        json={
            "email": f"{name}.{NAMESPACE}@example.com",
            "password": password,
        },
    )


def token(owned):
    response = login(owned)
    assert response.status_code == 200
    return response.json()["access_token"]


def me(owned, value):
    return owned[0].get("/api/v1/auth/me", headers={"Authorization": "Bearer " + value})


def test_defaults_never_enable_synthetic_login():
    assert Settings.model_fields["staging_synthetic_login_enabled"].default is False
    assert Settings.model_fields["staging_synthetic_login_expires_at"].default == ""


def test_default_off_keeps_ordinary_login_forbidden(owned, monkeypatch):
    monkeypatch.setattr(settings, "staging_synthetic_login_enabled", False)
    assert login(owned).status_code == 403
    assert not settings.auth_legacy_password_enabled


@pytest.mark.parametrize("environment", ["development", "production"])
def test_exception_cannot_be_used_in_another_environment(owned, monkeypatch, environment):
    monkeypatch.setattr(settings, "app_env", environment)
    assert login(owned).status_code == 403


@pytest.mark.parametrize(
    "key,value",
    [
        ("S1_NAMESPACE", "unowned"),
        ("S1_OWNER_MARKER", "wrong-owner"),
    ],
)
def test_missing_namespace_or_owner_fails_closed(owned, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    assert login(owned).status_code == 403


@pytest.mark.parametrize(
    "key,value",
    [
        ("db_type", "sqlite"),
        ("db_pg_name", "other_database"),
        ("db_pg_user", "postgres"),
        ("db_pg_host", "production.example.com"),
        ("auth_legacy_password_enabled", True),
        ("sms_enabled", True),
        ("notifications_enabled", True),
        ("cors_origins", "*"),
    ],
)
def test_unsafe_staging_config_is_not_a_synthetic_exception(owned, monkeypatch, key, value):
    monkeypatch.setattr(settings, key, value)
    assert login(owned).status_code == 403


@pytest.mark.parametrize(
    "index,value",
    [
        (0, "other_database"),
        (1, "postgres"),
        (2, "other_owner"),
        (3, "s1-owned:" + "d" * 64),
        (4, True),
    ],
)
def test_actual_database_identity_is_required(owned, index, value):
    identity = list(owned[2].return_value)
    identity[index] = value
    owned[2].return_value = tuple(identity)
    assert login(owned).status_code == 403


@pytest.mark.parametrize("kind", ["missing", "invalid", "naive", "offset", "expired", "too_long"])
def test_bad_or_expired_windows_are_rejected(owned, monkeypatch, kind):
    now = datetime.now(timezone.utc)
    values = {
        "missing": "",
        "invalid": "not-a-time",
        "naive": (now + timedelta(hours=1)).replace(tzinfo=None).isoformat(),
        "offset": (now + timedelta(hours=1)).astimezone(timezone(timedelta(hours=8))).isoformat(),
        "expired": (now - timedelta(seconds=10)).isoformat(),
        "too_long": (now + timedelta(hours=4, seconds=10)).isoformat(),
    }
    monkeypatch.setattr(settings, "staging_synthetic_login_expires_at", values[kind])
    if kind == "expired":
        assert validate_staging(settings)["namespace"] == NAMESPACE
    else:
        with pytest.raises(RuntimeError):
            validate_staging(settings)
    assert login(owned).status_code == 403


def test_expired_login_window_does_not_block_api_restart_health_or_readiness(owned, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setattr(
        settings,
        "staging_synthetic_login_expires_at",
        (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
    )
    # Dependency availability is independent of this authentication regression.
    monkeypatch.setattr("app.main.schema_ready", lambda _engine: True)
    monkeypatch.setattr("app.core.staging.storage_ready", lambda _settings: True)
    with TestClient(app) as restarted:
        assert restarted.get("/health").status_code == 200
        assert restarted.get("/ready").status_code == 200
        assert (
            restarted.post(
                "/api/v1/auth/login",
                json={
                    "email": f"photographer.{NAMESPACE}@example.com",
                    "password": PASSWORD,
                },
            ).status_code
            == 403
        )


@pytest.mark.parametrize("name", ACCOUNT_NAMES)
def test_fixed_accounts_use_real_password_hash_and_window_limited_jwt(owned, name):
    response = login(owned, name)
    assert response.status_code == 200
    data = response.json()
    expected_role = "photographer" if "photographer" in name else "client"
    assert data["user"]["role"] == expected_role
    value = data["access_token"]
    payload = decode_access_token(value)
    assert payload["exp"] <= int(owned[1].timestamp())
    assert payload[synthetic.CLAIM]["window_expires"] == int(owned[1].timestamp())
    assert payload[synthetic.CLAIM]["namespace"] == NAMESPACE
    assert MARKER not in str(payload)
    assert me(owned, value).status_code == 200
    assert owned[2].call_count == 2


def test_jwt_honors_a_shorter_existing_access_lifetime(owned, monkeypatch):
    monkeypatch.setattr(settings, "jwt_access_token_expire_minutes", 1)
    now = int(datetime.now(timezone.utc).timestamp())
    payload = decode_access_token(token(owned))
    issued_by = int(datetime.now(timezone.utc).timestamp())
    assert now < payload["exp"] <= issued_by + 60


@pytest.mark.parametrize("role", ["client", "admin"])
def test_fixed_email_cannot_be_rebound_to_another_role(owned, role):
    with SessionLocal() as db:
        user = db.get(User, owned[3][f"photographer.{NAMESPACE}@example.com"])
        user.role = role
        db.commit()
    assert login(owned).status_code == 403


def test_ordinary_bound_email_uses_unified_identity_login(owned):
    response = owned[0].post(
        "/api/v1/auth/login",
        json={
            "email": "ordinary@example.com",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 200
    assert response.json()["user"]["id"] == owned[3]["ordinary@example.com"]


def test_missing_fixed_user_is_not_created(owned):
    with SessionLocal() as db:
        db.delete(db.get(User, owned[3][f"photographer.{NAMESPACE}@example.com"]))
        db.commit()
    assert login(owned).status_code == 401


def test_wrong_password_is_rejected(owned):
    assert login(owned, password="wrong").status_code == 401


def test_window_is_rechecked_after_password_verification(owned, monkeypatch):
    def password_check(*_args):
        monkeypatch.setattr(
            settings,
            "staging_synthetic_login_expires_at",
            (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(),
        )
        return True

    monkeypatch.setattr(auth, "verify_password", password_check)
    assert login(owned).status_code == 403


def test_database_failure_is_redacted_and_never_mints_a_token(owned):
    owned[2].side_effect = RuntimeError("private database credential diagnostic")
    result = login(owned)
    assert result.status_code == 403
    assert "private database credential" not in result.text
    assert "access_token" not in result.text


def test_inactive_user_is_rejected(owned):
    with SessionLocal() as db:
        user = db.get(User, owned[3][f"photographer.{NAMESPACE}@example.com"])
        user.is_active = False
        db.commit()
    assert login(owned).status_code == 401


@pytest.mark.parametrize("role,status", [("client", 403), ("photographer", 422), ("admin", 422)])
def test_public_registration_remains_disabled(owned, role, status):
    response = owned[0].post(
        "/api/v1/auth/register",
        json={
            "email": "new@example.com",
            "password": PASSWORD,
            "name": "new",
            "role": role,
        },
    )
    assert response.status_code == status
    with SessionLocal() as db:
        assert db.query(User).filter(User.email == "new@example.com").first() is None


def test_disabling_switch_immediately_revokes_existing_synthetic_jwt(owned, monkeypatch):
    value = token(owned)
    assert me(owned, value).status_code == 200
    monkeypatch.setattr(settings, "staging_synthetic_login_enabled", False)
    assert me(owned, value).status_code == 401


@pytest.mark.parametrize("change", ["owner", "namespace", "deadline", "expired", "database"])
def test_existing_synthetic_jwt_is_bound_to_its_active_owner_and_window(owned, monkeypatch, change):
    value = token(owned)
    if change == "owner":
        monkeypatch.setenv("S1_OWNER_MARKER", "s1-owned:" + "d" * 64)
    elif change == "namespace":
        monkeypatch.setenv("S1_NAMESPACE", "lensflow_s1_1111111111111111")
    elif change == "deadline":
        monkeypatch.setattr(
            settings,
            "staging_synthetic_login_expires_at",
            (owned[1] + timedelta(seconds=30)).isoformat(),
        )
    elif change == "expired":
        monkeypatch.setattr(
            settings,
            "staging_synthetic_login_expires_at",
            (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(),
        )
    else:
        owned[2].return_value = ("foreign_database",) * 3 + (MARKER, False)
    assert me(owned, value).status_code == 401


@pytest.mark.parametrize("change", ["missing_claim", "wrong_owner", "long_exp", "expired_exp"])
def test_signed_but_invalid_synthetic_claims_are_refused(owned, change):
    original = decode_access_token(token(owned))
    if change == "missing_claim":
        original[synthetic.CLAIM] = None
    elif change == "wrong_owner":
        original[synthetic.CLAIM]["owner_sha256"] = "e" * 64
    elif change == "long_exp":
        original["exp"] = int(owned[1].timestamp()) + 60
    else:
        original["exp"] = int(datetime.now(timezone.utc).timestamp()) - 1
    value = create_access_token(original["sub"], extra=original)
    assert me(owned, value).status_code == 401


def test_ordinary_tokens_and_controlled_admin_login_keep_existing_behavior(owned, monkeypatch):
    response = owned[0].post(
        "/api/v1/auth/login",
        json={
            "email": "controlled-admin@example.com",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 200
    admin_token = response.json()["access_token"]
    assert synthetic.CLAIM not in decode_access_token(admin_token)
    ordinary = create_access_token(str(owned[3]["ordinary@example.com"]))
    monkeypatch.setattr(settings, "staging_synthetic_login_enabled", False)
    assert me(owned, ordinary).status_code == 200
    assert me(owned, admin_token).status_code == 200


def test_legacy_development_login_is_not_changed(owned, monkeypatch):
    monkeypatch.setattr(settings, "app_env", "development")
    monkeypatch.setattr(settings, "auth_legacy_password_enabled", True)
    response = owned[0].post(
        "/api/v1/auth/login",
        json={
            "email": "ordinary@example.com",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 200
    assert synthetic.CLAIM not in decode_access_token(response.json()["access_token"])
