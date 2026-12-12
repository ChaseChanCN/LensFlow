"""Controlled WeChat HTTP responses, actual FastAPI/SQLAlchemy/JWT, no paid APIs."""

import base64
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import text

from app.core.config import Settings, settings
from app.core.database import SessionLocal, engine
from app.core.security import decode_access_token, hash_password
from app.models.booking import Booking
from app.models.email_identity import EmailIdentity
from app.models.sms_auth import PhoneIdentity, SmsChallenge
from app.models.user import User
from app.models.wechat_auth import WechatCodeUse, WechatIdentity, WechatPhoneProof
from app.schemas.wechat_auth import CONSENT_VERSION, WechatPhoneLoginRequest
from app.services import aliyun_sms, wechat_api
from app.services.customer_workflow import utcnow

PHONE = "+8613800138000"
APPID = "wx0123456789abcdef"
PREFIX = "/api/v1/auth/wechat"


class FakeWechat:
    """Only synthetic credentials; never contacts the public network."""

    def __init__(self):
        self.pairs = {}
        self.used = set()
        self.calls = []
        self.lock = threading.Lock()
        self.phone_result = None
        self.login_result = None
        self.token_result = None

    def pair(self, phone=PHONE, subject="openid-controlled-customer-A"):
        phone_code, login_code = "phone-" + uuid4().hex, "login-" + uuid4().hex
        self.pairs[phone_code] = phone
        self.pairs[login_code] = subject
        return {"phone_code": phone_code, "login_code": login_code}

    def __call__(self, request):
        with self.lock:
            assert request.url.scheme == "https" and request.url.host == "api.weixin.qq.com"
            self.calls.append(request)
            path = request.url.path
            if path == "/cgi-bin/stable_token":
                body = json.loads(request.content)
                assert body["force_refresh"] is False and body["appid"] == APPID
                result = self.token_result or {
                    "access_token": "controlled-platform-token",
                    "expires_in": 7200,
                }
            elif path == "/sns/jscode2session":
                code = request.url.params["js_code"]
                if code in self.used or code not in self.pairs:
                    return httpx.Response(200, json={"errcode": 40029})
                self.used.add(code)
                result = self.login_result or {
                    "openid": self.pairs[code],
                    "session_key": base64.b64encode(b"s" * 16).decode(),
                }
            elif path == "/wxa/business/getuserphonenumber":
                assert request.url.params["access_token"] == "controlled-platform-token"
                code = json.loads(request.content)["code"]
                if code in self.used or code not in self.pairs:
                    return httpx.Response(200, json={"errcode": 40029})
                self.used.add(code)
                if isinstance(self.phone_result, Exception):
                    raise self.phone_result
                pure = self.pairs[code].removeprefix("+86")
                result = self.phone_result or {
                    "errcode": 0,
                    "phone_info": {
                        "phoneNumber": pure,
                        "purePhoneNumber": pure,
                        "countryCode": "86",
                        "watermark": {"appid": APPID, "timestamp": int(time.time())},
                    },
                }
            else:
                raise AssertionError("Unexpected outgoing endpoint")
            if isinstance(result, httpx.Response):
                return result
            return httpx.Response(200, json=result)

    def count(self, path):
        return sum(call.url.path == path for call in self.calls)


@pytest.fixture
def wx(monkeypatch):
    for name, value in {
        "wechat_auth_enabled": True,
        "wechat_app_id": APPID,
        "wechat_app_secret": "controlled-secret-not-for-production",
        "wechat_auth_pepper": "controlled-wechat-pepper-" + "z" * 40,
        "wechat_global_minute_limit": 100,
        "wechat_global_day_limit": 10000,
        "wechat_ip_minute_limit": 30,
        "wechat_ip_hour_limit": 200,
        "wechat_identity_hour_limit": 50,
    }.items():
        monkeypatch.setattr(settings, name, value)
    fake = FakeWechat()
    monkeypatch.setattr(wechat_api, "provider", wechat_api.WechatAPI())
    monkeypatch.setattr(
        wechat_api,
        "new_client",
        lambda: httpx.Client(
            transport=httpx.MockTransport(fake),
            trust_env=False,
            follow_redirects=False,
            timeout=2,
        ),
    )
    return fake


def exchange(client, wx, phone=PHONE, subject="openid-controlled-customer-A"):
    return client.post(PREFIX + "/phone-login", json=wx.pair(phone, subject))


def confirm(client, response, name="隔离客户"):
    assert response.status_code == 202
    return client.post(
        PREFIX + "/register",
        json={
            "proof_token": response.json()["proof_token"],
            "name": name,
            "accept_terms": True,
            "consent_version": CONSENT_VERSION,
        },
    )


def linked(client, wx, phone=PHONE, subject="openid-controlled-customer-A"):
    result = confirm(client, exchange(client, wx, phone, subject))
    assert result.status_code == 201
    return result.json()


def test_new_client_confirmation_bound_login_and_me(client, wx):
    first = exchange(client, wx)
    assert first.status_code == 202 and first.json()["next_step"] == "registration_required"
    assert "access_token" not in first.json() and "phone" not in first.json()
    with SessionLocal() as db:
        assert db.query(User).count() == db.query(PhoneIdentity).count() == 0
        proof = db.query(WechatPhoneProof).one()
        assert proof.token_digest != first.json()["proof_token"] and proof.consumed_at is None
    created = confirm(client, first)
    assert created.status_code == 201 and created.json()["token_type"] == "bearer"
    value = created.json()
    assert value["user"]["role"] == "client" and value["user"]["phone"] == PHONE
    assert decode_access_token(value["access_token"])["role"] == "client"
    headers = {"Authorization": "Bearer " + value["access_token"]}
    assert client.get("/api/v1/auth/me", headers=headers).json()["id"] == value["user"]["id"]
    again = exchange(client, wx)
    assert again.status_code == 200 and again.json()["user"]["id"] == value["user"]["id"]
    assert confirm(client, first).status_code == 401
    assert wx.count("/cgi-bin/stable_token") == 1
    with SessionLocal() as db:
        binding = db.query(WechatIdentity).one()
        assert binding.user_id == value["user"]["id"] and binding.consent_version == CONSENT_VERSION
        assert binding.consented_at and len(binding.openid_digest) == 64
        assert all(row.state == "succeeded" for row in db.query(WechatCodeUse))


def test_registration_without_nickname_uses_verified_phone_suffix(client, wx):
    proof = exchange(client, wx)
    assert proof.status_code == 202
    created = client.post(
        PREFIX + "/register",
        json={
            "proof_token": proof.json()["proof_token"],
            "accept_terms": True,
            "consent_version": CONSENT_VERSION,
        },
    )
    assert created.status_code == 201
    headers = {"Authorization": "Bearer " + created.json()["access_token"]}
    profile = client.get("/api/v1/customer/account", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["display_name"] == "时隙" + PHONE[-4:]
    assert profile.json()["nickname"] is None


def test_existing_sms_identity_requires_independent_link_proof(client, wx):
    with SessionLocal() as db:
        user = User(
            name="旧客户",
            email="old-client@example.com",
            password_hash=hash_password("independent-old-password"),
            role="client",
            phone=PHONE,
        )
        db.add(user)
        db.flush()
        uid = user.id
        db.add(PhoneIdentity(phone=PHONE, user_id=uid, verified_at=utcnow()))
        db.commit()
    first = exchange(client, wx)
    assert first.status_code == 202 and first.json()["next_step"] == "link_required"
    assert confirm(client, first).status_code == 401  # Purpose cannot become registration.
    body = {
        "proof_token": first.json()["proof_token"],
        "email": "old-client@example.com",
        "password": "wrong",
        "accept_link": True,
        "consent_version": CONSENT_VERSION,
    }
    assert client.post(PREFIX + "/link", json=body).status_code == 401
    body["password"] = "independent-old-password"
    result = client.post(PREFIX + "/link", json=body)
    assert result.status_code == 200 and result.json()["user"]["id"] == uid
    assert exchange(client, wx).json()["user"]["id"] == uid


@pytest.mark.parametrize("identifier_kind", ["phone", "verified_email"])
def test_phone_first_customer_links_by_unified_identifier_without_second_user(client, wx, identifier_kind):
    with SessionLocal() as db:
        user = User(name="Phone-first customer", role="client", phone=PHONE,
                    password_hash=hash_password("independent-phone-password"))
        db.add(user)
        db.flush()
        uid = user.id
        db.add(PhoneIdentity(phone=PHONE, user_id=uid, verified_at=utcnow(), verification_method="sms"))
        if identifier_kind == "verified_email":
            db.add(EmailIdentity(id=uuid4().hex, email="verified@example.com", user_id=uid, verified_at=utcnow()))
        db.add(Booking(client_id=uid, shoot_type="retained", contact_info="synthetic"))
        db.commit()
    first = exchange(client, wx)
    assert first.status_code == 202 and first.json()["next_step"] == "link_required"
    body = {"proof_token": first.json()["proof_token"],
            "identifier": PHONE if identifier_kind == "phone" else "verified@example.com",
            "password": "independent-phone-password", "accept_link": True,
            "consent_version": CONSENT_VERSION}
    linked_response = client.post(PREFIX + "/link", json=body)
    assert linked_response.status_code == 200
    assert linked_response.json()["user"]["id"] == uid
    assert linked_response.json()["user"]["role"] == "client"
    assert client.post(PREFIX + "/link", json=body).status_code == 401
    assert exchange(client, wx).json()["user"]["id"] == uid
    with SessionLocal() as db:
        assert db.query(User).count() == 1
        assert db.query(Booking).one().client_id == uid
        assert db.query(WechatIdentity).one().user_id == uid


def test_unified_wechat_link_does_not_treat_historical_email_as_verified(client, wx):
    with SessionLocal() as db:
        user = User(name="Unverified email", email="contact@example.com", role="client", phone=PHONE,
                    password_hash=hash_password("independent-phone-password"))
        db.add(user)
        db.flush()
        db.add(PhoneIdentity(phone=PHONE, user_id=user.id, verified_at=utcnow(), verification_method="sms"))
        db.commit()
    proof = exchange(client, wx)
    result = client.post(PREFIX + "/link", json={"proof_token": proof.json()["proof_token"],
        "identifier": "contact@example.com", "password": "independent-phone-password",
        "accept_link": True, "consent_version": CONSENT_VERSION})
    assert result.status_code == 401 and result.json()["code"] == "WECHAT_LINK_PROOF_REQUIRED"
    with SessionLocal() as db:
        assert db.query(WechatIdentity).count() == 0


def test_unified_wechat_link_cannot_merge_another_verified_phone(client, wx):
    with SessionLocal() as db:
        for phone in (PHONE, "+8613900139000"):
            user = User(name="Phone owner", role="client", phone=phone,
                        password_hash=hash_password("independent-phone-password"))
            db.add(user)
            db.flush()
            db.add(PhoneIdentity(phone=phone, user_id=user.id, verified_at=utcnow(), verification_method="sms"))
        db.commit()
    proof = exchange(client, wx)
    result = client.post(PREFIX + "/link", json={"proof_token": proof.json()["proof_token"],
        "identifier": "+8613900139000", "password": "independent-phone-password",
        "accept_link": True, "consent_version": CONSENT_VERSION})
    assert result.status_code == 409 and result.json()["code"] == "PHONE_IDENTITY_CONFLICT"
    with SessionLocal() as db:
        assert db.query(WechatIdentity).count() == 0 and db.query(User).count() == 2


@pytest.mark.parametrize("fields", [{}, {"identifier": PHONE, "email": "other@example.com"},
                                   {"identifier": "   "}, {"identifier": 123456789}])
def test_wechat_link_requires_one_unambiguous_private_identifier(client, wx, fields):
    result = client.post(PREFIX + "/link", json={"proof_token": "p" * 43,
        "password": "not-a-real-password", "accept_link": True,
        "consent_version": CONSENT_VERSION, **fields})
    assert result.status_code == 422 and result.json()["code"] == "WECHAT_INVALID_INPUT"
    assert "not-a-real-password" not in result.text
    assert wx.calls == []


def test_recycled_phone_or_different_wechat_cannot_take_over(client, wx):
    original = linked(client, wx)
    other = exchange(client, wx, subject="openid-unrelated-recycled-number")
    assert other.status_code == 202 and other.json()["next_step"] == "link_required"
    assert "access_token" not in other.json()
    assert confirm(client, other).status_code == 401
    with SessionLocal() as db:
        assert db.query(User).count() == db.query(WechatIdentity).count() == 1
        assert db.get(PhoneIdentity, PHONE).user_id == original["user"]["id"]


def test_legacy_unverified_contact_is_never_matched_or_merged(client, wx):
    with SessionLocal() as db:
        old = User(
            name="旧邮箱账户",
            email="legacy@example.com",
            role="client",
            phone=PHONE,
            password_hash=hash_password("legacy-owned-password"),
        )
        db.add(old)
        db.commit()
        uid = old.id
    result = linked(client, wx)
    assert result["user"]["id"] != uid
    with SessionLocal() as db:
        assert db.get(User, uid).email == "legacy@example.com"
        assert db.query(User).count() == 2


def test_explicit_legacy_link_keeps_user_id_and_resources(client, wx):
    with SessionLocal() as db:
        old = User(
            name="旧邮箱账户",
            email="legacy@example.com",
            role="client",
            phone=PHONE,
            password_hash=hash_password("legacy-owned-password"),
        )
        db.add(old)
        db.flush()
        uid = old.id
        db.add(Booking(client_id=uid, shoot_type="retained", contact_info="synthetic"))
        db.commit()
    proof = exchange(client, wx)
    result = client.post(
        PREFIX + "/link",
        json={
            "proof_token": proof.json()["proof_token"],
            "email": "legacy@example.com",
            "password": "legacy-owned-password",
            "accept_link": True,
            "consent_version": CONSENT_VERSION,
        },
    )
    assert result.status_code == 200 and result.json()["user"]["id"] == uid
    with SessionLocal() as db:
        assert db.query(User).count() == 1 and db.query(Booking).one().client_id == uid
        assert db.get(PhoneIdentity, PHONE).user_id == uid


def test_two_accounts_cannot_be_merged_by_phone_link(client, wx):
    first = linked(client, wx)
    with SessionLocal() as db:
        other = User(
            name="另一账户",
            role="client",
            email="other@example.com",
            password_hash=hash_password("other-account-password"),
        )
        db.add(other)
        db.commit()
    proof = exchange(client, wx, subject="openid-unrelated-recycled-number")
    result = client.post(
        PREFIX + "/link",
        json={
            "proof_token": proof.json()["proof_token"],
            "email": "other@example.com",
            "password": "other-account-password",
            "accept_link": True,
            "consent_version": CONSENT_VERSION,
        },
    )
    assert result.status_code == 409
    with SessionLocal() as db:
        assert db.get(PhoneIdentity, PHONE).user_id == first["user"]["id"]
        assert db.query(WechatIdentity).count() == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("accept_terms", False),
        ("accept_terms", 1),
        ("accept_terms", "true"),
        ("name", "   "),
        ("name", "x" * 101),
        ("role", "admin"),
        ("consent_version", "unknown-policy"),
    ],
)
def test_registration_requires_name_and_explicit_current_consent(client, wx, field, value):
    proof = exchange(client, wx)
    body = {
        "proof_token": proof.json()["proof_token"],
        "name": "客户",
        "accept_terms": True,
        "consent_version": CONSENT_VERSION,
        field: value,
    }
    assert client.post(PREFIX + "/register", json=body).status_code == 422
    with SessionLocal() as db:
        assert db.query(User).count() == 0


@pytest.mark.parametrize(
    "body",
    [
        {"phone_code": "short", "login_code": "also-short"},
        {"phone_code": 12345678, "login_code": "valid-looking-code"},
        {"phone_code": "equal-platform-code", "login_code": "equal-platform-code"},
        {"phone_code": "x" * 513, "login_code": "valid-looking-code"},
        {"phone_code": "invalid\ncredential", "login_code": "valid-looking-code"},
        {"phone_code": "valid-looking-code", "login_code": "another-code", "phone": PHONE},
        {"code": "wrong-protocol-code", "phone": PHONE},
    ],
)
def test_malicious_or_ambiguous_input_never_calls_wechat(client, wx, body):
    result = client.post(PREFIX + "/phone-login", json=body)
    assert result.status_code == 422 and result.json()["code"] == "WECHAT_INVALID_INPUT"
    assert PHONE not in result.text and "valid-looking-code" not in result.text
    assert wx.calls == []


def test_oversized_and_malformed_body_are_private(client, wx):
    assert client.post(PREFIX + "/phone-login", content=b"x" * 9000).status_code == 413
    result = client.post(PREFIX + "/phone-login", content=b'{"phone_code":"secret-incomplete')
    assert result.status_code == 422 and "secret-incomplete" not in result.text
    assert wx.calls == []


@pytest.mark.parametrize(
    "error,expected,status",
    [
        (40029, "WECHAT_CODE_INVALID", 401),
        (40163, "WECHAT_CODE_INVALID", 401),
        (40013, "WECHAT_APP_MISMATCH", 403),
        (45011, "WECHAT_PLATFORM_RATE_LIMIT", 429),
        (48001, "WECHAT_PLATFORM_UNAVAILABLE", 503),
        (-1, "WECHAT_EXCHANGE_UNCERTAIN", 503),
        (40001, "WECHAT_TOKEN_INVALID", 503),
    ],
)
def test_platform_rejection_never_replays_code(client, wx, error, expected, status):
    pair = wx.pair()
    wx.phone_result = {"errcode": error, "errmsg": "do-not-reflect-" + PHONE}
    result = client.post(PREFIX + "/phone-login", json=pair)
    assert result.status_code == status and result.json()["code"] == expected
    assert PHONE not in result.text and result.json()["detail"]["same_code_retry"] is False
    assert client.post(PREFIX + "/phone-login", json=pair).status_code == 409
    assert wx.count("/wxa/business/getuserphonenumber") == 1
    if status == 429:
        assert result.headers["Retry-After"] == "60"


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ReadTimeout("synthetic timeout"),
        httpx.ConnectError("synthetic connect failure"),
        httpx.Response(500, text="private platform body"),
        httpx.Response(302, headers={"Location": "https://untrusted.invalid/"}),
        httpx.Response(200, text="not json"),
        httpx.Response(200, content=b"x" * 17000),
    ],
)
def test_transport_unknown_is_durable_and_not_retried(client, wx, failure):
    pair = wx.pair()
    wx.phone_result = failure
    result = client.post(PREFIX + "/phone-login", json=pair)
    assert result.status_code == 503 and result.json()["code"] == "WECHAT_EXCHANGE_UNCERTAIN"
    assert client.post(PREFIX + "/phone-login", json=pair).status_code == 409
    assert wx.count("/wxa/business/getuserphonenumber") == 1
    with SessionLocal() as db:
        assert {row.state for row in db.query(WechatCodeUse)} == {"unknown"}
        assert db.query(User).count() == 0


@pytest.mark.parametrize(
    "change,expected",
    [
        ({"watermark": {"appid": "wx9999999999999999", "timestamp": 1}}, "WECHAT_APP_MISMATCH"),
        ({"watermark": {"appid": APPID, "timestamp": 1}}, "WECHAT_CODE_INVALID"),
        (
            {"watermark": {"appid": APPID, "timestamp": "future-at-execution"}},
            "WECHAT_CODE_INVALID",
        ),
        ({"countryCode": "1"}, "WECHAT_PHONE_UNSUPPORTED"),
        ({"countryCode": 86}, "WECHAT_PHONE_UNSUPPORTED"),
        ({"phoneNumber": "13900139000"}, "WECHAT_PHONE_UNSUPPORTED"),
        ({"purePhoneNumber": "not-a-phone"}, "WECHAT_PHONE_UNSUPPORTED"),
    ],
)
def test_app_watermark_time_and_phone_structure(client, wx, change, expected):
    # Parametrization runs at collection, potentially many minutes before this case.
    if change.get("watermark", {}).get("timestamp") == "future-at-execution":
        change = {"watermark": {"appid": APPID, "timestamp": int(time.time()) + 600}}
    wx.phone_result = {
        "errcode": 0,
        "phone_info": {
            "phoneNumber": "13800138000",
            "purePhoneNumber": "13800138000",
            "countryCode": "86",
            "watermark": {"appid": APPID, "timestamp": int(time.time())},
            **change,
        },
    }
    result = exchange(client, wx)
    assert result.status_code in (401, 403, 422) and result.json()["code"] == expected
    with SessionLocal() as db:
        assert db.query(WechatPhoneProof).count() == 0


def test_login_code_is_separate_and_validated_before_paid_phone_api(client, wx):
    wx.login_result = {"openid": "short", "session_key": "invalid"}
    result = exchange(client, wx)
    assert result.status_code == 503 and result.json()["code"] == "WECHAT_INVALID_RESPONSE"
    assert wx.count("/wxa/business/getuserphonenumber") == 0


def test_expired_proof_and_password_attempt_limit(client, wx):
    first = exchange(client, wx)
    with SessionLocal() as db:
        db.query(WechatPhoneProof).update({"expires_at": utcnow() - timedelta(seconds=1)})
        db.commit()
    assert confirm(client, first).status_code == 401
    proof = exchange(client, wx)
    body = {
        "proof_token": proof.json()["proof_token"],
        "email": "absent@example.com",
        "password": "wrong",
        "accept_link": True,
        "consent_version": CONSENT_VERSION,
    }
    for _ in range(5):
        assert (
            client.post(PREFIX + "/link", json=body).json()["code"] == "WECHAT_LINK_PROOF_REQUIRED"
        )
    assert client.post(PREFIX + "/link", json=body).json()["code"] == "WECHAT_PROOF_INVALID"


@pytest.mark.parametrize(
    "setting,value",
    [
        ("wechat_auth_enabled", False),
        ("wechat_app_id", "bad-appid"),
        ("wechat_app_secret", ""),
        ("wechat_auth_pepper", "short"),
    ],
)
def test_missing_configuration_fails_closed(client, wx, monkeypatch, setting, value):
    monkeypatch.setattr(settings, setting, value)
    result = exchange(client, wx)
    assert result.status_code == 503 and result.json()["code"] == "WECHAT_NOT_CONFIGURED"
    assert wx.calls == []


def test_limits_are_persistent_and_ignore_forged_forwarded_ip(client, wx, monkeypatch):
    monkeypatch.setattr(settings, "wechat_ip_minute_limit", 1)
    assert exchange(client, wx).status_code == 202
    result = client.post(
        PREFIX + "/phone-login",
        json=wx.pair("+8613900139000"),
        headers={"X-Forwarded-For": "198.51.100.77"},
    )
    assert result.status_code == 429 and result.json()["code"] == "WECHAT_RATE_LIMIT"
    assert int(result.headers["Retry-After"]) > 0
    assert wx.count("/wxa/business/getuserphonenumber") == 1


def test_disabled_role_or_disputed_account_never_gets_bridge_token(client, wx):
    original = linked(client, wx)
    with SessionLocal() as db:
        user = db.get(User, original["user"]["id"])
        user.is_active = False
        db.commit()
    assert exchange(client, wx).status_code == 403
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={
                "Authorization": "Bearer " + original["access_token"],
            },
        ).status_code
        == 401
    )
    with SessionLocal() as db:
        user = db.get(User, original["user"]["id"])
        user.is_active, user.role = True, "photographer"
        db.commit()
    assert exchange(client, wx).status_code == 403


def test_bound_wechat_cannot_automatically_switch_phone(client, wx):
    linked(client, wx)
    result = exchange(client, wx, phone="+8613900139000")
    assert result.status_code == 409 and result.json()["code"] == "PHONE_IDENTITY_CONFLICT"


def test_same_codes_concurrent_have_one_platform_consumer(client, wx):
    pair = wx.pair()
    barrier = threading.Barrier(2)

    def send(_):
        barrier.wait(timeout=10)
        return client.post(PREFIX + "/phone-login", json=pair).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(send, [0, 1])) == [202, 409]
    assert wx.count("/wxa/business/getuserphonenumber") == 1


@pytest.mark.parametrize("same_proof", [True, False])
def test_concurrent_first_registration_never_creates_duplicate_user(client, wx, same_proof):
    first = exchange(client, wx)
    second = (
        first if same_proof else exchange(client, wx, subject="openid-second-concurrent-client")
    )
    barrier = threading.Barrier(2)

    def register(proof):
        barrier.wait(timeout=10)
        return confirm(client, proof).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(register, [first, second]))
    assert statuses == ([201, 401] if same_proof else [201, 409])
    with SessionLocal() as db:
        assert (
            db.query(User).count()
            == db.query(PhoneIdentity).count()
            == db.query(WechatIdentity).count()
            == 1
        )


def test_token_cache_single_flight_expiry_and_invalid_token_refresh(client, wx):
    provider = wechat_api.provider
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert (
            list(pool.map(lambda _: provider.access_token(), range(4)))
            == ["controlled-platform-token"] * 4
        )
    assert wx.count("/cgi-bin/stable_token") == 1
    provider._expires = 0
    provider.access_token()
    assert wx.count("/cgi-bin/stable_token") == 2
    wx.phone_result = {"errcode": 40001}
    assert exchange(client, wx).status_code == 503
    assert wx.count("/wxa/business/getuserphonenumber") == 1
    wx.phone_result = None
    assert exchange(client, wx).status_code == 202
    assert wx.count("/cgi-bin/stable_token") == 3


def test_no_credentials_in_logs_validation_or_repr(client, wx, caplog):
    caplog.set_level(logging.DEBUG)
    caplog.set_level(logging.INFO, logger="sqlalchemy.engine.Engine")
    pair = wx.pair()
    first = client.post(PREFIX + "/phone-login", json=pair)
    result = confirm(client, first)
    assert result.status_code == 201
    bad = client.post(PREFIX + "/phone-login", json={**pair, "forbidden": PHONE})
    assert bad.status_code == 422
    private = [
        *pair.values(),
        PHONE,
        PHONE.removeprefix("+86"),
        settings.wechat_app_secret,
        "controlled-platform-token",
        first.json()["proof_token"],
        result.json()["access_token"],
    ]
    assert all(secret not in caplog.text and secret not in bad.text for secret in private)
    assert all(code not in repr(WechatPhoneLoginRequest(**pair)) for code in pair.values())
    assert settings.wechat_app_secret not in repr(settings)
    assert engine.hide_parameters is True


def test_safety_defaults_and_https_transport(monkeypatch):
    assert Settings.model_fields["wechat_auth_enabled"].default is False
    seen = {}
    monkeypatch.setattr(wechat_api.httpx, "Client", lambda **kwargs: seen.update(kwargs))
    wechat_api.new_client()
    assert (
        seen["verify"] is True and seen["trust_env"] is False and seen["follow_redirects"] is False
    )
    assert seen["timeout"].connect == 2 and seen["timeout"].read <= 10


def test_openapi_distinguishes_final_token_from_confirmation(client):
    schemas = client.get("/openapi.json").json()
    operation = schemas["paths"][PREFIX + "/phone-login"]["post"]
    assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/TokenResponse"
    }
    assert operation["responses"]["202"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/WechatConfirmationRequired"
    }
    assert operation["responses"]["422"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/WechatErrorResponse"
    }
    request = schemas["components"]["schemas"]["WechatPhoneLoginRequest"]
    assert set(request["required"]) == {"phone_code", "login_code"}
    assert request["additionalProperties"] is False


def test_unexpected_debug_error_does_not_reflect_credentials(client, wx, monkeypatch, caplog):
    monkeypatch.setattr(settings, "app_debug", True)
    pair = wx.pair()

    def crash(*_):
        raise RuntimeError(settings.wechat_app_secret + pair["phone_code"] + PHONE)

    monkeypatch.setattr(wechat_api.provider, "phone", crash)
    result = client.post(PREFIX + "/phone-login", json=pair)
    assert result.status_code == 503 and result.json()["code"] == "WECHAT_AUTH_UNAVAILABLE"
    assert all(
        value not in result.text + caplog.text
        for value in (
            settings.wechat_app_secret,
            pair["phone_code"],
            PHONE,
        )
    )
    assert client.post(PREFIX + "/phone-login", json=pair).status_code == 409


@pytest.mark.parametrize("role", ["admin", "photographer"])
def test_verified_non_client_identity_cannot_enroll_as_client(client, wx, role):
    with SessionLocal() as db:
        user = User(name="非客户", role=role)
        db.add(user)
        db.flush()
        db.add(PhoneIdentity(phone=PHONE, user_id=user.id, verified_at=utcnow()))
        db.commit()
    result = exchange(client, wx)
    assert result.status_code == 403 and "access_token" not in result.json()
    with SessionLocal() as db:
        assert db.query(WechatIdentity).count() == db.query(WechatPhoneProof).count() == 0


def test_real_tcp_wechat_to_sms_identity_and_booking_isolation(wx, monkeypatch):
    import socket

    import uvicorn

    from app.main import app
    from app.services import sms_provider

    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "sms_enabled", True)
    monkeypatch.setattr(settings, "sms_provider", "mock")
    monkeypatch.setattr(settings, "sms_code_pepper", "controlled-sms-pepper-" + "s" * 40)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        end = time.monotonic() + 10
        while not server.started and time.monotonic() < end:
            time.sleep(0.01)
        assert server.started
        with httpx.Client(base_url=f"http://127.0.0.1:{sock.getsockname()[1]}", timeout=10) as http:
            owner = linked(http, wx)
            headers = {"Authorization": "Bearer " + owner["access_token"]}
            assert http.get("/api/v1/auth/me", headers=headers).json()["id"] == owner["user"]["id"]
            from tests.tenant_fixtures import workflow_company_id
            booking = http.post(
                "/api/v1/bookings",
                headers={**headers, "Idempotency-Key": "wechat-tcp-test"},
                json={"company_id": workflow_company_id(), "shoot_type": "portrait", "contact_info": "synthetic-only"},
            )
            assert booking.status_code == 201 and booking.json()["status"] == "pending"
            bid = booking.json()["id"]
            assert (
                http.post(
                    "/api/v1/auth/sms/codes", json={"phone": PHONE, "purpose": "login"}
                ).status_code
                == 202
            )
            with SessionLocal() as db:
                proof = db.query(SmsChallenge).one()
                cid = proof.id
            code = sms_provider.mock.take_for_test(cid).code
            sms = http.post(
                "/api/v1/auth/login",
                json={"phone": PHONE, "challenge_id": cid, "code": code},
            )
            assert sms.status_code == 200 and sms.json()["user"]["id"] == owner["user"]["id"]
            sms_headers = {"Authorization": "Bearer " + sms.json()["access_token"]}
            assert (
                http.get("/api/v1/customer/bookings", headers=sms_headers).json()["items"][0]["id"]
                == bid
            )
            other = linked(http, wx, "+8613900139000", "openid-unrelated-second-client")
            other_headers = {"Authorization": "Bearer " + other["access_token"]}
            assert http.get(f"/api/v1/bookings/{bid}", headers=other_headers).status_code == 403
            assert (
                http.get("/api/v1/customer/bookings", headers=other_headers).json()["items"] == []
            )
    finally:
        server.should_exit = True
        thread.join(timeout=15)
        sock.close()
    assert not thread.is_alive()


def test_migration_retains_sms_identities_and_refuses_binding_loss(tmp_path, monkeypatch):
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    from alembic import command

    path = tmp_path / "owned-wechat-migration.sqlite"
    monkeypatch.setattr(settings, "db_sqlite_path", path.as_posix())
    config = Config("alembic.ini")
    command.upgrade(config, "a8c0e2f4b656")
    isolated = create_engine("sqlite:///" + path.as_posix())
    with isolated.begin() as connection:
        connection.execute(
            text("INSERT INTO users(id,name,role,is_active) VALUES (1,'kept','client',1)")
        )
        connection.execute(
            text(
                "INSERT INTO phone_identities(phone,user_id,verified_at) VALUES (:p,1,'2026-01-01')"
            ),
            {"p": PHONE},
        )
    command.upgrade(config, "head")
    with isolated.connect() as connection:
        assert connection.scalar(text("SELECT user_id FROM phone_identities")) == 1
        from alembic.script import ScriptDirectory
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == ScriptDirectory.from_config(config).get_current_head()
        assert not connection.exec_driver_sql("PRAGMA foreign_key_check").all()
    command.downgrade(config, "a8c0e2f4b656")
    assert "wechat_identities" not in inspect(isolated).get_table_names()
    command.upgrade(config, "head")
    with isolated.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO wechat_identities "
                "(appid,openid_digest,user_id,created_at,consented_at,consent_version) "
                "VALUES (:a,:d,1,'2026-01-01','2026-01-01','client-account-v1')"
            ),
            {"a": APPID, "d": "d" * 64},
        )
    with pytest.raises(RuntimeError, match="WeChat bindings exist"):
        command.downgrade(config, "a8c0e2f4b656")
    assert "wechat_identities" in inspect(isolated).get_table_names()
    isolated.dispose()
