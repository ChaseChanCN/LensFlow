"""Account operations against the normal API and an isolated SMS sender."""

import base64
from io import BytesIO

import pytest
from PIL import Image

from app.api.v1.auth import token_response
from app.core.config import settings
from app.core.database import SessionLocal
from app.models.booking import Booking
from app.models.customer_profile import CustomerProfile
from app.models.sms_auth import PhoneIdentity
from app.models.user import User
from app.models.wechat_auth import WechatIdentity
from app.services import aliyun_sms
from app.services.customer_principal import project_customer
from app.services.customer_workflow import utcnow

ACCOUNT = "/api/v1/customer/account"
OLD = "+8613800002836"
NEW = "+8613900007162"


@pytest.fixture
def account(monkeypatch):
    values = {
        "app_env": "test",
        "auth_continuous_enabled": False,
        "sms_enabled": True,
        "sms_provider": "aliyun",
        "sms_code_pepper": "isolated-customer-account-test-pepper-not-a-secret",
        "sms_access_key_id": "synthetic",
        "sms_access_key_secret": "synthetic",
        "sms_real_send_allowlist": f"{OLD},{NEW}",
    }
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)
    captured = {}

    def send(phone, code, purpose, challenge_id):
        assert phone in (OLD, NEW) and purpose == "login"
        captured[challenge_id] = code

    monkeypatch.setattr(aliyun_sms, "send_code", send)
    with SessionLocal() as db:
        user = User(name="LensFlow 客户", role="client", phone=OLD, email="old@example.org")
        db.add(user)
        db.flush()
        uid = user.id
        now = utcnow()
        db.add(PhoneIdentity(phone=OLD, user_id=uid, verified_at=now, verification_method="sms"))
        db.add(
            WechatIdentity(
                appid="wx0123456789abcdef",
                openid_digest="1" * 64,
                user_id=uid,
                created_at=now,
                consented_at=now,
                consent_version="client-account-v1",
            )
        )
        db.commit()
        principal = project_customer(db, user)
        first = token_response(principal).access_token
        second = token_response(principal).access_token
    return (
        uid,
        {"Authorization": f"Bearer {first}"},
        {"Authorization": f"Bearer {second}"},
        captured,
    )


def code(client, account, action, phone=None):
    payload = {"action": action}
    if phone:
        payload["new_phone"] = phone
    response = client.post(ACCOUNT + "/codes", json=payload, headers=account[1])
    assert response.status_code == 202, response.json()
    identifier = response.json()["challenge_id"]
    return {"challenge_id": identifier, "code": account[3][identifier]}


def test_profile_defaults_persistence_and_clearing(client, account):
    uid, auth, second, _ = account
    assert client.get(ACCOUNT).status_code == 401
    initial = client.get(ACCOUNT, headers=auth)
    assert "no-store" in initial.headers["cache-control"]
    assert initial.json() == {
        "display_name": "时隙2836",
        "nickname": None,
        "gender": None,
        "birthday": None,
        "avatar": None,
        "masked_phone": "138****2836",
    }
    image = BytesIO()
    Image.new("RGB", (340, 230), "navy").save(image, "PNG")
    selected = {
        "nickname": " 小时 ",
        "gender": "female",
        "birthday": "02-29",
        "avatar": base64.b64encode(image.getvalue()).decode(),
    }
    saved = client.patch(ACCOUNT, json=selected, headers=auth)
    assert saved.status_code == 200
    payload = client.get(ACCOUNT, headers=second).json()
    assert payload["nickname"] == payload["display_name"] == "小时"
    assert (payload["gender"], payload["birthday"]) == ("female", "02-29")
    with Image.open(BytesIO(base64.b64decode(payload["avatar"]))) as avatar:
        assert (avatar.format, avatar.size) == ("JPEG", (256, 256))
    invalid = client.patch(ACCOUNT, json={"nickname": "mutated", "avatar": "broken"}, headers=auth)
    assert invalid.json()["code"] == "ACCOUNT_INVALID_AVATAR"
    assert client.patch(ACCOUNT, json={"birthday": "02-30"}, headers=auth).status_code == 422
    cleared = client.patch(ACCOUNT, json=dict.fromkeys(selected), headers=auth)
    assert cleared.json() == initial.json()
    with SessionLocal() as db:
        assert db.get(User, uid).name == "LensFlow 客户"


def test_change_phone_binds_dual_proofs_and_preserves_account(client, account):
    uid, auth, second, _ = account
    old = code(client, account, "old_phone")
    new = code(client, account, "new_phone", NEW)
    assert (
        client.post(
            "/api/v1/auth/customer/sms/session",
            json={
                "phone": OLD,
                **old,
                "accept_terms": True,
                "consent_version": "client-account-v1",
            },
        ).status_code
        == 401
    )
    payload = {"new_phone": NEW, "old_proof": old, "new_proof": new}
    assert client.post(ACCOUNT + "/phone", json=payload, headers=second).status_code == 422
    result = client.post(ACCOUNT + "/phone", json=payload, headers=auth)
    assert result.status_code == 200
    assert result.json()["display_name"] == "时隙7162"
    me = client.get("/api/v1/auth/me", headers=auth).json()
    assert (me["id"], me["phone"]) == (uid, NEW)
    with SessionLocal() as db:
        assert db.get(PhoneIdentity, OLD) is None
        assert db.get(PhoneIdentity, NEW).user_id == uid
        assert db.query(WechatIdentity).one().user_id == uid


def test_close_account_preserves_history_and_invalidates_existing_sessions(client, account):
    uid, auth, second, _ = account
    with SessionLocal.begin() as db:
        booking = Booking(client_id=uid, contact_info="synthetic", shoot_type="portrait")
        db.add(booking)
        db.add(CustomerProfile(user_id=uid, nickname="测试昵称"))
        db.flush()
        booking_id = booking.id
    proof = code(client, account, "close_account")
    blocked = client.post(ACCOUNT + "/close", json=proof, headers=auth)
    assert blocked.status_code == 409 and blocked.json()["code"] == "ACCOUNT_OPEN_SERVICES"
    with SessionLocal.begin() as db:
        db.get(Booking, booking_id).status = "cancelled"
    done = client.post(ACCOUNT + "/close", json=proof, headers=auth)
    assert done.status_code == 204
    for token in (auth, second):
        assert client.get(ACCOUNT, headers=token).status_code == 401
    with SessionLocal() as db:
        user = db.get(User, uid)
        assert not user.is_active and user.phone is None and user.email is None
        assert db.get(CustomerProfile, uid) is None
        assert db.get(PhoneIdentity, OLD) is None
        assert db.query(WechatIdentity).count() == 0
        assert db.get(Booking, booking_id).client_id == uid
