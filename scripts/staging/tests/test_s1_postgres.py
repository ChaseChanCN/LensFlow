import io
import multiprocessing
import secrets

import pytest
from pg_s1_workers import compete
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError


def race(operation, payloads):
    ctx = multiprocessing.get_context("spawn")
    barrier, out = ctx.Barrier(len(payloads)), ctx.Queue()
    workers = [
        ctx.Process(target=compete, args=(operation, p, barrier, out)) for p in payloads
    ]
    try:
        for p in workers:
            p.start()
        result = [out.get(timeout=45) for _ in workers]
        for p in workers:
            p.join(timeout=10)
            assert p.exitcode == 0
        assert all("exception" not in r for r in result), result
        return result
    finally:
        for p in workers:
            if p.is_alive():
                p.terminate()
                p.join(timeout=5)
        out.close()


def test_old_phone_schema_upgrade_and_guarded_downgrade(owned_database):
    from alembic import command
    from app.core.database import SessionLocal
    from app.models.wechat_auth import WechatIdentity
    from app.services.customer_workflow import utcnow

    _, engine, config = owned_database
    command.downgrade(config, "a8c0e2f4b656")
    with engine.begin() as db:
        db.execute(
            text(
                "INSERT INTO users (id,email,password_hash,name,role,is_active) VALUES (1,'synthetic-old@test.invalid','unused','SYNTHETIC_OLD','client',true)"  # noqa: E501 -- keep SQL/protocol literal intact
            )
        )
        db.execute(
            text(
                "INSERT INTO phone_identities (phone,user_id,verified_at) VALUES ('+8613800138000',1,CURRENT_TIMESTAMP)"  # noqa: E501 -- keep SQL/protocol literal intact
            )
        )
        before = db.execute(
            text("SELECT phone,user_id,verified_at FROM phone_identities")
        ).all()
    command.upgrade(config, "head")
    with engine.connect() as db:
        assert (
            db.execute(
                text("SELECT phone,user_id,verified_at FROM phone_identities")
            ).all()
            == before
        )
        assert (
            db.scalar(text("SELECT version_num FROM alembic_version")) == "c9d1e3f5a767"
        )
    assert {
        "wechat_identities",
        "wechat_phone_proofs",
        "wechat_code_uses",
        "wechat_rate_buckets",
    } <= set(inspect(engine).get_table_names())
    with SessionLocal() as db:
        db.add(
            WechatIdentity(
                appid="wx0123456789abcdef",
                openid_digest="a" * 64,
                user_id=1,
                created_at=utcnow(),
                consented_at=utcnow(),
                consent_version="client-account-v1",
            )
        )
        db.commit()
    with pytest.raises(RuntimeError, match="refusing lossy downgrade"):
        command.downgrade(config, "a8c0e2f4b656")
    with engine.connect() as db:
        assert (
            db.scalar(text("SELECT version_num FROM alembic_version")) == "c9d1e3f5a767"
        )
        assert db.scalar(text("SELECT count(*) FROM wechat_identities")) == 1


def test_cross_process_code_reservation(client, wx):
    payload = wx.pair()
    results = race("exchange", [payload, payload])
    assert sorted(r["status"] for r in results) == [202, 409]
    assert sum(r["upstreamCalls"] for r in results) == 3


@pytest.mark.parametrize("conflict", ["proof", "phone", "openid"])
def test_cross_process_proof_or_phone_uniqueness(client, wx, conflict):
    from app.core.database import SessionLocal
    from app.models.sms_auth import PhoneIdentity
    from app.models.user import User
    from app.models.wechat_auth import WechatIdentity
    from tests.test_wechat_auth import exchange

    first = exchange(client, wx)
    second = (
        first
        if conflict == "proof"
        else (
            exchange(client, wx, phone="+8613800138001")
            if conflict == "openid"
            else exchange(client, wx, subject="another-synthetic-openid")
        )
    )
    payloads = [
        dict(
            proof_token=x.json()["proof_token"],
            name="SYNTHETIC_CUSTOMER",
            accept_terms=True,
            consent_version="client-account-v1",
        )
        for x in [first, second]
    ]
    results = race("register", payloads)
    assert sum(r["status"] == 201 for r in results) == 1
    assert all(r["status"] in {201, 401, 409} for r in results)
    with SessionLocal() as db:
        assert (
            db.query(User).count()
            == db.query(PhoneIdentity).count()
            == db.query(WechatIdentity).count()
            == 1
        )


def test_actual_unique_constraints_and_rollback(owned_database):
    from datetime import timedelta

    from app.core.database import SessionLocal
    from app.models.sms_auth import PhoneIdentity
    from app.models.user import User
    from app.models.wechat_auth import WechatCodeUse, WechatIdentity
    from app.services.customer_workflow import utcnow

    with SessionLocal() as db:
        assert db.scalar(text("SHOW TimeZone")) == "UTC"
        user = User(
            email="synthetic-constraints@test.invalid",
            name="SYNTHETIC",
            role="client",
            password_hash="unused",
        )
        db.add(user)
        db.flush()
        db.add(
            PhoneIdentity(phone="+8613800138000", user_id=user.id, verified_at=utcnow())
        )
        db.add(
            WechatIdentity(
                appid="wx0123456789abcdef",
                openid_digest="a" * 64,
                user_id=user.id,
                created_at=utcnow(),
                consented_at=utcnow(),
                consent_version="client-account-v1",
            )
        )
        db.add(
            WechatCodeUse(
                code_digest="b" * 64,
                kind="phone",
                state="pending",
                created_at=utcnow(),
                expires_at=utcnow() + timedelta(minutes=5),
            )
        )
        db.commit()
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(
                PhoneIdentity(
                    phone="+8613800138001", user_id=user.id, verified_at=utcnow()
                )
            )
            db.flush()
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(
                WechatCodeUse(
                    code_digest="b" * 64,
                    kind="login",
                    state="pending",
                    created_at=utcnow(),
                    expires_at=utcnow() + timedelta(minutes=5),
                )
            )
            db.flush()
        with pytest.raises(IntegrityError), db.begin_nested():
            partial = User(
                email="synthetic-rollback@test.invalid",
                name="SYNTHETIC_PARTIAL",
                role="client",
                password_hash="unused",
            )
            db.add(partial)
            db.flush()
            db.add(
                WechatIdentity(
                    appid="wx0123456789abcdef",
                    openid_digest="a" * 64,
                    user_id=partial.id,
                    created_at=utcnow(),
                    consented_at=utcnow(),
                    consent_version="client-account-v1",
                )
            )
            db.flush()
        assert (
            db.query(User).filter_by(email="synthetic-rollback@test.invalid").count()
            == 0
        )
        assert db.query(PhoneIdentity).count() == db.query(WechatIdentity).count() == 1


@pytest.fixture
def business_case(owned_database):
    from app.core.database import SessionLocal
    from app.core.security import create_access_token, hash_password
    from app.models.booking import Booking
    from app.models.order import Order
    from app.models.photo import Photo
    from app.models.selection import SelectionItem, SelectionSet
    from app.models.user import User
    from app.services.customer_workflow import utcnow
    from app.services.storage import LocalStorage
    from PIL import Image

    with SessionLocal() as db:
        users = [
            User(
                email=f"s1-{i}@test.invalid",
                name=f"SYNTHETIC_{i}",
                role=role,
                password_hash=hash_password(secrets.token_urlsafe(24)),
            )
            for i, role in enumerate(["photographer", "client", "client"])
        ]
        db.add_all(users)
        db.flush()
        booking = Booking(
            client_id=users[1].id,
            photographer_id=users[0].id,
            shoot_type="SYNTHETIC",
            contact_info="SYNTHETIC",
            status="confirmed",
        )
        db.add(booking)
        db.flush()
        order = Order(
            booking_id=booking.id,
            client_id=users[1].id,
            photographer_id=users[0].id,
            status="WAITING_SELECTION",
        )
        db.add(order)
        db.flush()
        buf = io.BytesIO()
        Image.new("RGB", (320, 200), (23, 68, 92)).save(buf, "JPEG")
        raw = buf.getvalue()
        key = LocalStorage().save("SYNTHETIC.jpg", raw, "image/jpeg")
        photos = [
            Photo(
                order_id=order.id,
                filename=f"SYNTHETIC_{i}.jpg",
                storage_key=key,
                mime="image/jpeg",
                size_bytes=len(raw),
                width=320,
                height=200,
            )
            for i in range(2)
        ]
        db.add_all(photos)
        db.flush()
        selection = SelectionSet(order_id=order.id, max_select=2, published_at=utcnow())
        db.add(selection)
        db.flush()
        db.add_all(
            [
                SelectionItem(selection_set_id=selection.id, photo_id=p.id)
                for p in photos
            ]
        )
        db.commit()
        yield {
            "order": order.id,
            "photographer": users[0].id,
            "photos": [p.id for p in photos],
            "raw": raw,
            "headers": [
                {
                    "Authorization": "Bearer "
                    + create_access_token(str(u.id), extra={"role": u.role})
                }
                for u in users
            ],
        }


def test_cross_process_booking_idempotency_and_confirmation(client, business_case):
    from app.core.database import SessionLocal
    from app.models.order import Order

    c = business_case
    payload = {
        "method": "POST",
        "path": "/api/v1/bookings",
        "headers": {
            **c["headers"][1],
            "Idempotency-Key": "SYNTHETIC_CONCURRENT_BOOKING",
        },
        "body": {"shoot_type": "SYNTHETIC", "contact_info": "SYNTHETIC"},
    }
    results = race("http", [payload, payload])
    assert [r["status"] for r in results] == [201, 201]
    assert results[0]["id"] == results[1]["id"]
    bid = results[0]["id"]
    confirm = {
        "method": "PATCH",
        "path": f"/api/v1/bookings/{bid}/confirm",
        "headers": c["headers"][0],
        "body": {"photographer_id": c["photographer"]},
    }
    results = race("http", [confirm, confirm])
    assert sorted(r["status"] for r in results) == [200, 409]
    with SessionLocal() as db:
        assert db.query(Order).filter_by(booking_id=bid).count() == 1


def test_cross_process_selection_cas_and_submit(client, business_case):
    from app.core.database import SessionLocal
    from app.models.retouch import RetouchTask

    c = business_case
    path = f"/api/v1/customer/orders/{c['order']}/selection"
    payloads = [
        {
            "method": "PUT",
            "path": path,
            "headers": c["headers"][1],
            "body": {"expected_revision": 0, "selected_photo_ids": [p]},
        }
        for p in c["photos"]
    ]
    results = race("http", payloads)
    assert sorted(r["status"] for r in results) == [200, 409]
    current = client.get(path, headers=c["headers"][1]).json()
    # Explicit simulated review accepts both separate user intents X and Y.
    merged = client.put(
        path,
        headers=c["headers"][1],
        json={
            "expected_revision": current["revision"],
            "selected_photo_ids": c["photos"],
        },
    )
    assert merged.status_code == 200 and set(
        merged.json()["selected_photo_ids"]
    ) == set(c["photos"])
    request = {
        "method": "POST",
        "path": path + "/submit",
        "headers": c["headers"][1],
        "body": {"expected_revision": merged.json()["revision"]},
    }
    results = race("http", [request, request])
    assert any(r["status"] == 200 for r in results) and all(
        r["status"] in {200, 409} for r in results
    )
    with SessionLocal() as db:
        assert db.query(RetouchTask).filter_by(order_id=c["order"]).count() == 2


def test_cross_process_delivery_publish_only_once(business_case):
    from app.core.database import SessionLocal
    from app.models.delivery import Delivery
    from app.models.order import Order

    c = business_case
    with SessionLocal() as db:
        # FIXTURE_SETUP: concurrency case starts in the legal delivery state.
        db.get(Order, c["order"]).status = "WAITING_DELIVERY"
        db.commit()
    p = {
        "method": "POST",
        "path": f"/api/v1/orders/{c['order']}/delivery",
        "headers": c["headers"][0],
        "files": {"file": ("SYNTHETIC_FINAL.jpg", c["raw"], "image/jpeg")},
    }
    result = race("http", [p, p])
    assert sorted(r["status"] for r in result) == [201, 409]
    with SessionLocal() as db:
        assert db.query(Delivery).filter_by(order_id=c["order"]).count() == 1
        assert db.get(Order, c["order"]).status == "DELIVERED"
