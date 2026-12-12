"""A fresh owned PostgreSQL DB per case, migrated with Alembic, no create_all."""

import secrets
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path.cwd() / "scripts"))
from postgres_sandbox import OwnedPostgres, admin_configuration
from tests.test_wechat_auth import wx  # noqa: F401 -- pytest fixture discovery


@pytest.fixture(autouse=True)
def owned_database(monkeypatch, tmp_path):
    sandbox = OwnedPostgres(admin_configuration())
    # DROP DATABASE on Windows waits for a checkpoint. Keep that maintenance
    # budget bounded and separate from the 15s application statement budget.
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    sandbox.admin.dispose()
    sandbox.admin = create_engine(
        admin_configuration(),
        poolclass=NullPool,
        connect_args={
            "connect_timeout": 5,
            "options": "-c statement_timeout=60000 -c lock_timeout=5000",
        },
    )
    with sandbox:
        for key, value in sandbox.identity.environment(sandbox.url).items():
            monkeypatch.setenv(key, value)
        monkeypatch.setenv("STORAGE_LOCAL_PATH", str(tmp_path / "uploads"))
        import app.core.database as database
        import app.main as main
        from app.core.config import settings
        from app.core.database import SessionLocal
        from app.core.database import engine as initial
        from sqlalchemy import create_engine

        fresh = create_engine(
            sandbox.url, hide_parameters=True, pool_size=4, max_overflow=2
        )
        from sqlalchemy import event

        event.listen(fresh, "connect", database.postgres_utc_session)
        for key, value in {
            "db_type": "postgresql",
            "db_pg_host": sandbox.url.host,
            "db_pg_port": sandbox.url.port,
            "db_pg_user": sandbox.url.username,
            "db_pg_password": sandbox.url.password,
            "db_pg_name": sandbox.url.database,
            "app_env": "development",
            "app_debug": False,
            "storage_type": "local",
            "storage_local_path": str(tmp_path / "uploads"),
            "jwt_secret_key": secrets.token_hex(48),
            "auth_legacy_password_enabled": True,
            "notifications_enabled": False,
            "wechat_auth_enabled": False,
            "sms_enabled": False,
        }.items():
            monkeypatch.setattr(settings, key, value)
        monkeypatch.setenv("JWT_SECRET_KEY", settings.jwt_secret_key)
        monkeypatch.setattr(database, "engine", fresh)
        monkeypatch.setattr(main, "engine", fresh)
        import tests.test_wechat_auth as wx_tests

        monkeypatch.setattr(wx_tests, "engine", fresh)
        SessionLocal.configure(bind=fresh)
        from alembic import command
        from alembic.config import Config

        config = Config(str(Path.cwd() / "alembic.ini"))
        command.upgrade(config, "head")
        try:
            yield sandbox, fresh, config
        finally:
            from sqlalchemy.orm import close_all_sessions

            main.app.dependency_overrides.clear()
            close_all_sessions()
            fresh.dispose()
            initial.dispose()


@pytest.fixture
def client():
    from app.main import app
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        yield client
