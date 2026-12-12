"""S1 guard and log tests. No network, providers or development database."""

import json
import logging

import pytest
from app.core.config import Settings
from app.core.logging import StagingFormatter
from app.core.staging import storage_ready, validate_staging


def config(**overrides):
    values = dict(
        app_env="staging",
        app_debug=False,
        db_type="postgresql",
        db_pg_host="db",
        db_pg_name="lensflow_s1_0123456789abcdef_app",
        db_pg_user="lensflow_s1_0123456789abcdef_app",
        db_pg_password="a" * 64,
        jwt_secret_key="b" * 96,
        storage_type="local",
        storage_local_path="/srv/lensflow/media",
        notifications_enabled=False,
        sms_enabled=False,
        wechat_auth_enabled=False,
        auth_legacy_password_enabled=False,
        bark_device_key="",
        wechat_work_webhook_url="",
        wechat_app_secret="",
        obs_ak="",
        obs_sk="",
        obs_bucket="",
        cors_origins="",
    )
    values.update(overrides)
    return Settings(_env_file=None, **values)


OWNER = {"S1_NAMESPACE": "lensflow_s1_0123456789abcdef", "S1_OWNER_MARKER": "s1-owned:" + "c" * 64}


def test_safe_staging_defaults():
    assert validate_staging(config(), OWNER)["externalChannels"] == "disabled"


@pytest.mark.parametrize(
    "override",
    [
        {"app_env": "production"},
        {"db_type": "sqlite"},
        {"db_pg_host": "production.example.invalid"},
        {"db_pg_name": "development"},
        {"db_pg_user": "postgres"},
        {"app_debug": True},
        {"jwt_secret_key": "change-this-to-a-random-secret"},
        {"jwt_secret_key": "example" + "a" * 64},
        {"db_pg_password": "changeme"},
        {"storage_local_path": "../customer-photos"},
        {"storage_type": "obs"},
        {"sms_enabled": True},
        {"wechat_auth_enabled": True},
        {"auth_legacy_password_enabled": True},
        {"notifications_enabled": True},
        {"bark_device_key": "secret"},
        {"wechat_work_webhook_url": "https://example.invalid"},
        {"wechat_app_secret": "secret"},
        {"obs_bucket": "production"},
        {"cors_origins": "*"},
    ],
)
def test_dangerous_profile_refused(override):
    with pytest.raises(RuntimeError):
        validate_staging(config(**override), OWNER)


@pytest.mark.parametrize(
    "env", [{}, {**OWNER, "S1_NAMESPACE": "lensflow"}, {**OWNER, "S1_OWNER_MARKER": "test"}]
)
def test_name_alone_is_not_ownership(env):
    with pytest.raises(RuntimeError):
        validate_staging(config(), env)


def test_probe_is_local_and_cleans_file(tmp_path):
    root = tmp_path / "media"
    root.mkdir()
    values = config(storage_local_path=str(root))
    assert not storage_ready(values), "Readiness must catch a missing sibling thumbnail cache"
    cache = tmp_path / "media.lensflow-cache"
    cache.mkdir()
    before = list(tmp_path.iterdir())
    assert storage_ready(values)
    assert list(tmp_path.iterdir()) == before
    values.storage_local_path = str(tmp_path / "missing")
    assert not storage_ready(values)


def test_logs_do_not_serialize_arbitrary_message_or_exception():
    record = logging.LogRecord(
        "httpx",
        logging.ERROR,
        "",
        1,
        "Authorization Bearer SECRET proof_token CODE phone",
        (),
        None,
    )
    value = StagingFormatter().format(record)
    assert not any(s in value for s in ["SECRET", "proof_token", "CODE", "Authorization"])
    record.s1_event = {
        "request_id": "id",
        "endpoint": "/api/v1/customer/media",
        "status": 401,
        "duration_ms": 1,
        "version": "0.1.0",
        "Authorization": "SECRET",
    }
    assert json.loads(StagingFormatter().format(record))["status"] == 401
    assert "SECRET" not in StagingFormatter().format(record)
