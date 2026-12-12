"""M2: real isolated DB/JWT/HTTP boundaries; upstream SMS/WeChat are test doubles."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from sqlalchemy import text

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import create_access_token, decode_access_token
from app.models.auth_session import RevokedAccessToken
from app.models.sms_auth import PhoneIdentity, SmsChallenge
from app.models.user import User
from app.models.wechat_auth import WechatCodeUse
from app.services import auth_session, sms_provider
from app.services.customer_workflow import utcnow
from tests.test_wechat_auth import confirm, exchange
from tests.test_wechat_auth import wx as wx

PHONE = "+8613800138000"


@pytest.fixture
def mock_sms(monkeypatch):
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "sms_provider", "mock")
    monkeypatch.setattr(settings, "sms_enabled", True)
    monkeypatch.setattr(settings, "sms_code_pepper", "test-pepper-" + "a" * 64)
    monkeypatch.setattr(sms_provider, "mock", sms_provider.MockSmsProvider())
    return sms_provider.mock


def issue(client, mock_sms, phone=PHONE, purpose="register", device=None):
    response = client.post(
        "/api/v1/auth/sms/codes",
        json={"phone": phone, "purpose": purpose},
        headers={"X-Device-ID": device} if device else {},
    )
    assert response.status_code == 202
    body = response.json()
    message = mock_sms.take_for_test(body["challenge_id"])
    return {"phone": phone, "challenge_id": body["challenge_id"], "code": message.code}, body


def register(client, mock_sms, phone=PHONE):
    request, body = issue(client, mock_sms, phone)
    response = client.post("/api/v1/auth/register", json={**request, "name": "M2 test client"})
    assert response.status_code == 201
    return response.json(), request, body


def headers(token):
    return {"Authorization": "Bearer " + token}


def test_mock_only_in_test_and_never_returns_code(client, mock_sms, monkeypatch, caplog):
    data, request, body = register(client, mock_sms)
    assert body["delivery_status"] == "mock"
    assert request["code"] not in str(body) and request["code"] not in caplog.text
    assert data["user"]["role"] == "client"
    for environment in ("production", "staging", "development"):
        monkeypatch.setattr(settings, "app_env", environment)
        response = client.post(
            "/api/v1/auth/sms/codes", json={"phone": "+8613900139000", "purpose": "login"}
        )
        assert response.status_code == 503 and response.json()["code"] == "SMS_NOT_CONFIGURED"


@pytest.mark.parametrize("role", ["photographer", "admin"])
def test_sms_cannot_grant_privileged_role(client, mock_sms, role):
    request, _ = issue(client, mock_sms)
    response = client.post(
        "/api/v1/auth/register", json={**request, "name": "not promoted", "role": role}
    )
    assert response.status_code == 422
    assert request["code"] not in response.text
    with SessionLocal() as db:
        assert db.query(User).count() == 0


def test_restart_and_concurrent_consume_have_one_winner(client, mock_sms):
    data, _, _ = register(client, mock_sms)
    with SessionLocal() as db:
        db.query(SmsChallenge).update({"created_at": utcnow() - timedelta(seconds=61)})
        db.commit()
    request, _ = issue(client, mock_sms, purpose="login")
    barrier = Barrier(2)

    def consume():
        barrier.wait()
        return client.post("/api/v1/auth/login", json=request)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: consume(), range(2)))
    assert sorted(r.status_code for r in results) == [200, 401]
    assert (
        next(r for r in results if r.status_code == 200).json()["user"]["id"] == data["user"]["id"]
    )
    # A new connection pool/process-local provider instance does not reset the DB tombstone.
    from app.core.database import engine

    engine.dispose()
    assert client.post("/api/v1/auth/login", json=request).status_code == 401


def test_configured_ttl_cooldown_and_attempts(client, mock_sms, monkeypatch):
    monkeypatch.setattr(settings, "sms_code_ttl_seconds", 120)
    monkeypatch.setattr(settings, "sms_resend_seconds", 30)
    monkeypatch.setattr(settings, "sms_max_attempts", 2)
    request, body = issue(client, mock_sms)
    assert body["expires_in"] == 120 and body["resend_after"] == 30
    wrong = "000001" if request["code"] != "000001" else "000002"
    for _ in range(2):
        assert (
            client.post(
                "/api/v1/auth/register", json={**request, "code": wrong, "name": "test"}
            ).status_code
            == 401
        )
    assert client.post("/api/v1/auth/register", json={**request, "name": "test"}).status_code == 401
    assert (
        client.post(
            "/api/v1/auth/sms/codes", json={"phone": PHONE, "purpose": "register"}
        ).status_code
        == 429
    )


def test_device_limit_does_not_replace_ip_limit(client, mock_sms, monkeypatch):
    monkeypatch.setattr(settings, "sms_device_hour_limit", 1)
    issue(client, mock_sms, device="test-device-1")
    response = client.post(
        "/api/v1/auth/sms/codes",
        headers={"X-Device-ID": "test-device-1"},
        json={"phone": "+8613900139000", "purpose": "register"},
    )
    assert response.status_code == 429 and "Retry-After" in response.headers
    monkeypatch.setattr(settings, "sms_ip_hour_limit", 1)
    response = client.post(
        "/api/v1/auth/sms/codes",
        headers={"X-Device-ID": "different-device"},
        json={"phone": "+8613900139000", "purpose": "register"},
    )
    assert response.status_code == 429


def test_persistent_logout_revokes_one_session_and_keeps_user(client, mock_sms):
    data, _, _ = register(client, mock_sms)
    token = data["access_token"]
    second = create_access_token(str(data["user"]["id"]))
    assert token != second
    assert client.post("/api/v1/auth/logout", headers=headers(token)).status_code == 200
    from app.core.database import engine

    engine.dispose()
    assert client.get("/api/v1/auth/me", headers=headers(token)).status_code == 401
    assert client.get("/api/v1/auth/me", headers=headers(second)).status_code == 200
    with SessionLocal() as db:
        row = db.get(RevokedAccessToken, auth_session.token_digest(token))
        assert row and token not in row.token_digest and row.user_id == data["user"]["id"]
        assert db.get(PhoneIdentity, PHONE).user_id == row.user_id


def test_disabled_user_and_invalid_token_are_rejected(client, mock_sms):
    data, _, _ = register(client, mock_sms)
    with SessionLocal() as db:
        db.get(User, data["user"]["id"]).is_active = False
        db.commit()
    assert client.get("/api/v1/auth/me", headers=headers(data["access_token"])).status_code == 401
    assert client.get("/api/v1/auth/me", headers=headers("invalid")).status_code == 401
    assert client.post("/api/v1/auth/logout").status_code == 401


def test_wechat_existing_identity_restores_without_phone_or_sms(client, wx):
    registered = confirm(client, exchange(client, wx))
    assert registered.status_code == 201
    uid = registered.json()["user"]["id"]
    wx.calls.clear()
    code = wx.pair()["login_code"]
    response = client.post("/api/v1/auth/wechat/login", json={"login_code": code})
    assert response.status_code == 200 and response.json()["user"]["id"] == uid
    assert [r.url.path for r in wx.calls] == ["/sns/jscode2session"]
    token = response.json()["access_token"]
    assert decode_access_token(token)["sub"] == str(uid)
    assert client.post("/api/v1/auth/wechat/login", json={"login_code": code}).status_code == 409
    assert client.post("/api/v1/auth/logout", headers=headers(token)).status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers(token)).status_code == 401


def test_unknown_wechat_identity_requires_explicit_phone_without_creating_user(client, wx):
    code = wx.pair()["login_code"]
    response = client.post("/api/v1/auth/wechat/login", json={"login_code": code})
    assert response.status_code == 409 and response.json()["code"] == "WECHAT_PHONE_AUTH_REQUIRED"
    with SessionLocal() as db:
        assert db.query(User).count() == 0 and db.query(WechatCodeUse).count() == 1
    assert [r.url.path for r in wx.calls] == ["/sns/jscode2session"]


def test_wechat_restore_never_promotes_or_uses_stale_disabled_binding(client, wx):
    registered = confirm(client, exchange(client, wx))
    with SessionLocal() as db:
        db.get(User, registered.json()["user"]["id"]).role = "photographer"
        db.commit()
    response = client.post(
        "/api/v1/auth/wechat/login", json={"login_code": wx.pair()["login_code"]}
    )
    assert response.status_code == 403


def test_sms_only_account_explicit_wechat_binding_keeps_same_id(client, wx, mock_sms):
    data, _, _ = register(client, mock_sms)
    pending = exchange(client, wx)
    assert pending.status_code == 202 and pending.json()["next_step"] == "link_required"
    payload = {
        "proof_token": pending.json()["proof_token"],
        "accept_link": True,
        "consent_version": "client-account-v1",
    }
    assert client.post("/api/v1/auth/wechat/bind", json=payload).status_code == 401
    # Old JWTs remain usable normally, but identity binding needs recent reauthentication.
    stale = create_access_token(str(data["user"]["id"]), extra={"iat": 1})
    assert (
        client.post("/api/v1/auth/wechat/bind", json=payload, headers=headers(stale)).status_code
        == 401
    )
    bound = client.post(
        "/api/v1/auth/wechat/bind", json=payload, headers=headers(data["access_token"])
    )
    assert bound.status_code == 200 and bound.json()["user"]["id"] == data["user"]["id"]
    assert (
        client.post(
            "/api/v1/auth/wechat/bind", json=payload, headers=headers(data["access_token"])
        ).status_code
        == 401
    )
    recovered = client.post(
        "/api/v1/auth/wechat/login", json={"login_code": wx.pair()["login_code"]}
    )
    assert recovered.status_code == 200 and recovered.json()["user"]["id"] == data["user"]["id"]


def test_authenticated_binding_refuses_another_users_phone(client, wx, mock_sms):
    original, _, _ = register(client, mock_sms)
    other, _, _ = register(client, mock_sms, phone="+8613900139000")
    pending = exchange(client, wx)
    response = client.post(
        "/api/v1/auth/wechat/bind",
        headers=headers(other["access_token"]),
        json={
            "proof_token": pending.json()["proof_token"],
            "accept_link": True,
            "consent_version": "client-account-v1",
        },
    )
    assert response.status_code == 409
    with SessionLocal() as db:
        assert db.get(PhoneIdentity, PHONE).user_id == original["user"]["id"]


def test_operator_role_grant_is_explicit_and_preserves_identity(client, mock_sms):
    from app.core.exceptions import ConflictException
    from scripts.grant_photographer import grant

    data, _, _ = register(client, mock_sms)
    with SessionLocal() as db:
        grant(db, data["user"]["id"])
        assert db.get(User, data["user"]["id"]).role == "photographer"
        assert db.get(PhoneIdentity, PHONE).user_id == data["user"]["id"]
        with pytest.raises(ConflictException):
            grant(db, data["user"]["id"])
    assert (
        client.get("/api/v1/auth/me", headers=headers(data["access_token"])).json()["role"]
        == "photographer"
    )


def test_auth_validation_never_echoes_secrets(client, mock_sms):
    secret = "private-synthetic-auth-value"
    response = client.post(
        "/api/v1/auth/login", json={"phone": PHONE, "code": secret, "challenge_id": "invalid"}
    )
    assert response.status_code == 422 and secret not in response.text
    assert response.json()["code"] == "AUTH_INVALID_INPUT"
    assert client.post("/api/v1/auth/login", content=b"x" * 8193).status_code == 413


def test_real_template_cannot_silently_outlive_its_five_minute_text(monkeypatch):
    from app.core.exceptions import AppException
    from app.services import aliyun_sms
    monkeypatch.setattr(settings, "sms_enabled", True)
    monkeypatch.setattr(settings, "sms_access_key_id", "synthetic-test-key")
    monkeypatch.setattr(settings, "sms_access_key_secret", "synthetic-test-secret")
    monkeypatch.setattr(settings, "sms_code_pepper", "p" * 64)
    monkeypatch.setattr(settings, "sms_code_ttl_seconds", 600)
    with pytest.raises(AppException) as caught:
        aliyun_sms.require_sms_config()
    assert caught.value.code == "SMS_NOT_CONFIGURED"


def test_migration_preserves_old_users_and_refuses_to_restore_logged_out_tokens(
    tmp_path, monkeypatch
):
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    from alembic import command

    path = tmp_path / "auth-m2-migration.sqlite"
    monkeypatch.setattr(settings, "db_sqlite_path", str(path))
    config = Config("alembic.ini")
    command.upgrade(config, "d0f2a4b6c878")
    db_engine = create_engine("sqlite:///" + path.as_posix())
    try:
        with db_engine.begin() as c:
            c.execute(
                text(
                    "INSERT INTO users(id,name,role,is_active) VALUES(900,'kept','photographer',1)"
                )
            )
        command.upgrade(config, "head")
        db_engine.dispose()
        assert "revoked_access_tokens" in inspect(db_engine).get_table_names()
        with db_engine.begin() as c:
            assert c.scalar(text("SELECT role FROM users WHERE id=900")) == "photographer"
            c.execute(
                text(
                    "INSERT INTO revoked_access_tokens "
                    "VALUES(:digest,900,:expires,CURRENT_TIMESTAMP)"
                ),
                {"digest": "d" * 64, "expires": utcnow() + timedelta(hours=1)},
            )
        with pytest.raises(RuntimeError, match="refusing unsafe downgrade"):
            command.downgrade(config, "d0f2a4b6c878")
        db_engine.dispose()
        with db_engine.begin() as c:
            c.execute(text("DELETE FROM revoked_access_tokens"))
        command.downgrade(config, "d0f2a4b6c878")
        db_engine.dispose()
        with db_engine.connect() as c:
            assert c.scalar(text("SELECT name FROM users WHERE id=900")) == "kept"
    finally:
        db_engine.dispose()
