"""Unified order acceptance on the canonical launcher-owned PostgreSQL database."""

# ruff: noqa: F811 -- pytest injects the imported fixtures by name.
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from queue import Queue
from time import monotonic, sleep

import pytest
from alembic.config import Config
from fastapi import Response
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from alembic import command
from app.api.v1.customer_services import Rejection, ServiceCreate, reject
from app.api.v1.customer_services import submit as submit_service
from app.core.database import SessionLocal, engine
from app.models.booking import Booking
from app.models.company import Company, CompanyMembership
from app.models.customer_service import CustomerServiceOrder
from app.models.order import Order
from app.models.selection import SelectionSet
from app.models.user import User
from app.services.customer_workflow import booking_access, lock_user
from tests.test_unified_flow import (  # noqa: F401
    test_unified_full_photography_flow_real_apis_and_media,
    test_unified_intent_time_and_pending_reschedule,
)
from tests.test_unified_orders import (  # noqa: F401
    headers,
    service_case,
    submit,
    test_confirm_only_counts_production_owned_by_booking,
    test_legacy_order_reads_respect_booking_scope,
    test_unified_cancel_retains_same_order_and_is_idempotent,
    test_unified_identity_survives_confirmation_and_reopen,
    test_unified_keyset_preserves_exact_chronology_and_ties,
    test_unified_owner_isolation_and_cursor_binding,
    test_unified_retouch_action_respects_review_capacity,
    test_unified_server_keyset_more_than_first_twenty,
    test_unified_studio_rejection_uses_legacy_cancel_contract,
)

pytestmark = pytest.mark.postgres


def reset_synthetic_rows(pg_sandbox, truncate):
    verifier, identity = pg_sandbox
    engine.dispose()
    with verifier.begin() as connection:
        identity.verify(connection)
        connection.exec_driver_sql(truncate)


@pytest.fixture(scope="module")
def migrated_schema(pg_sandbox):
    verifier, identity = pg_sandbox
    with verifier.connect() as connection:
        identity.verify(connection)
    backend = Path(__file__).resolve().parents[2]
    config = Config(str(backend / "alembic.ini"))
    config.set_main_option("script_location", str(backend / "alembic"))
    engine.dispose()
    command.upgrade(config, "head")
    with verifier.connect() as connection:
        identity.verify(connection)
        tables = set(inspect(connection).get_table_names(schema="public")) - {"alembic_version"}
        assert {"bookings", "companies", "customer_service_orders", "orders"} <= tables
        quote = connection.dialect.identifier_preparer.quote_identifier
        qualified = ", ".join(f"{quote('public')}.{quote(table)}" for table in sorted(tables))
    # Keep every migration downgrade guard intact. Reset only data in the
    # launcher-owned database and leave the migrated schema installed.
    truncate = f"TRUNCATE TABLE {qualified} RESTART IDENTITY"
    reset_synthetic_rows(pg_sandbox, truncate)
    return truncate


@pytest.fixture(autouse=True)
def migrated(migrated_schema, pg_sandbox):
    yield
    reset_synthetic_rows(pg_sandbox, migrated_schema)


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as value:
        yield value


def race_while_locked(first, finish_first, apply_second):
    first_pid = first.scalar(text("SELECT pg_backend_pid()"))
    started = Queue(maxsize=1)

    def run_second():
        with SessionLocal() as session:
            started.put(session.scalar(text("SELECT pg_backend_pid()")))
            return apply_second(session)

    with ThreadPoolExecutor(max_workers=1) as workers:
        pending = workers.submit(run_second)
        try:
            second_pid = started.get(timeout=5)
            assert first_pid != second_pid
            deadline = monotonic() + 4
            with engine.connect() as monitor:
                while monotonic() < deadline:
                    blockers = monitor.scalar(
                        text("SELECT pg_blocking_pids(:pid)"), {"pid": second_pid}
                    )
                    if first_pid in blockers:
                        break
                    assert not pending.done(), "Concurrent operation completed without waiting"
                    sleep(0.02)
                else:
                    pytest.fail("PostgreSQL did not report the expected transaction blocker")
            first_result = finish_first(first)
        finally:
            first.rollback()
        return first_result, pending.result(timeout=10)


def test_unified_concurrent_submit_creates_one_booking_and_uuid(service_case):
    db, owner, user, _, company = service_case
    uid, owner_id, company_id = user.id, owner.id, company.id
    request = ServiceCreate(
        company_id=company_id,
        photographer_id=owner_id,
        shoot_type="portrait",
        contact_info="isolated contact",
        preferred_time="14:30",
    )
    db.rollback()

    def create(session):
        result = submit_service(
            request, Response(), "unified.concurrent.0001", session.get(User, uid), session
        )
        return result["booking"].id, result["service_order"]["id"]

    with SessionLocal() as first:
        lock_user(first, first.get(User, uid))
        first_result, second_result = race_while_locked(first, create, create)

    assert first_result == second_result
    bid, sid = first_result
    with SessionLocal() as fresh:
        assert fresh.query(Booking).one().id == bid
        companion = fresh.query(CustomerServiceOrder).one()
        assert (companion.id, companion.booking_id, companion.preferred_time) == (sid, bid, "14:30")
        assert fresh.query(Order).count() == 0


def test_unified_concurrent_reject_keeps_the_first_reason(client, service_case):
    db, owner, user, _, _ = service_case
    response = submit(client, service_case)
    assert response.status_code == 201, response.text
    created = response.json()
    sid, bid, actor_id = created["service_order"]["id"], created["booking"]["id"], owner.id
    customer_headers = headers(user)
    db.rollback()

    def reject_with_reason(session, reason):
        return reject(Rejection(reason=reason), sid, session.get(User, actor_id), session)

    with SessionLocal() as first:
        booking_access(first, bid, first.get(User, actor_id), lock=True)
        result, replay = race_while_locked(
            first,
            lambda session: reject_with_reason(session, "  Initial scheduling conflict  "),
            lambda session: reject_with_reason(session, "Second reason must not overwrite"),
        )

    assert result == replay == {"id": sid, "status": "REJECTED"}
    result = client.get(f"/api/v1/customer/service-orders/{sid}", headers=customer_headers)
    assert result.status_code == 200
    assert result.json()["resolution_reason"] == "Initial scheduling conflict"
    with SessionLocal() as fresh:
        assert fresh.get(Booking, bid).status == "cancelled"
        assert fresh.get(CustomerServiceOrder, sid).resolution == "rejected"
        assert fresh.query(Order).count() == 0


def test_unified_ambiguous_and_cross_tenant_associations_are_isolated(client, service_case):
    db, owner, user, other, company = service_case
    outsider = User(name="Other studio owner", role="photographer", password_hash="unused")
    db.add(outsider)
    db.flush()
    foreign_company = Company(
        name="Other Studio",
        normalized_name="other studio",
        status="approved",
        founder_user_id=outsider.id,
    )
    db.add(foreign_company)
    db.flush()
    db.add(
        CompanyMembership(
            company_id=foreign_company.id,
            user_id=outsider.id,
            role="company_admin",
            status="active",
            is_bookable=True,
            is_photographer=True,
        )
    )
    db.commit()
    created = submit(client, service_case)
    assert created.status_code == 201, created.text
    sid, bid = created.json()["service_order"]["id"], created.json()["booking"]["id"]
    url = f"/api/v1/customer/service-orders/{sid}"
    assert (
        client.post(
            f"/api/v1/company/service-orders/{sid}/reject",
            json={"reason": "Other studio"},
            headers=headers(outsider),
        ).status_code
        == 404
    )
    assert (
        client.patch(
            url + "/schedule", json={"preferred_date": None}, headers=headers(other)
        ).status_code
        == 404
    )

    foreign_order = Order(
        booking_id=bid,
        client_id=user.id,
        company_id=foreign_company.id,
        photographer_id=outsider.id,
        status="WAITING_UPLOAD",
    )
    db.add(foreign_order)
    db.flush()
    legacy = CustomerServiceOrder(
        client_id=user.id, company_id=foreign_company.id, legacy_order_id=foreign_order.id
    )
    db.add(legacy)
    db.commit()
    principal = headers(user)
    legacy_response = client.get(f"/api/v1/customer/service-orders/{legacy.id}", headers=principal)
    assert legacy_response.status_code == 200
    assert legacy_response.json()["company_id"] == foreign_company.id
    assert legacy_response.json()["booking_id"] is None
    assert legacy_response.json()["contact_info"] is None
    assert legacy_response.json()["shoot_type"] is None
    original = client.get(url, headers=principal)
    assert original.status_code == 200
    assert original.json()["company_id"] == company.id
    assert original.json()["production_order_id"] is None

    db.add_all(
        [
            Order(
                booking_id=bid,
                client_id=user.id,
                company_id=company.id,
                photographer_id=owner.id,
                status="CONFIRMED",
            )
            for _ in range(2)
        ]
    )
    db.commit()
    response = client.get(url, headers=principal)
    assert response.status_code == 200
    conflict = response.json()
    assert conflict["status"] == "LINK_REVIEW_REQUIRED"
    assert conflict["link_conflict"] is True
    assert conflict["production_order_id"] is None
    assert conflict["actions"] == []
    assert conflict["can_cancel"] is False


def test_unified_priority_and_ties_remain_ordered_across_twenty_row_page(client, service_case):
    db, owner, user, _, company = service_case
    statuses = ["confirmed", "pending", "cancelled", "selectable"] * 4 + [
        "confirmed",
        "pending",
        "cancelled",
        "confirmed",
        "pending",
        "confirmed",
        "pending",
        "confirmed",
    ]
    stamp = datetime(2026, 11, 20, 10, 0, 0, 123456)
    ranked = {status: [] for status in statuses}
    for index, status in enumerate(statuses):
        response = submit(client, service_case, key=f"priority.page.{index:04}")
        assert response.status_code == 201, response.text
        created = response.json()
        sid, bid = created["service_order"]["id"], created["booking"]["id"]
        ranked[status].append(sid)
        booking = db.get(Booking, bid)
        booking.updated_at = stamp
        if status == "cancelled":
            booking.status = "cancelled"
        elif status in ("confirmed", "selectable"):
            booking.status = "confirmed"
            order = Order(
                booking_id=bid,
                client_id=user.id,
                company_id=company.id,
                photographer_id=owner.id,
                status="WAITING_SELECTION" if status == "selectable" else "CONFIRMED",
                updated_at=stamp,
            )
            db.add(order)
            db.flush()
            if status == "selectable":
                db.add(SelectionSet(order_id=order.id, published_at=stamp))
        db.commit()

    expected = [
        sid
        for status in ("selectable", "pending", "confirmed", "cancelled")
        for sid in reversed(ranked[status])
    ]
    listing = "/api/v1/customer/service-orders"
    principal = headers(user)
    first = client.get(listing, params={"limit": 20}, headers=principal)
    assert first.status_code == 200
    assert [row["id"] for row in first.json()["items"]] == expected[:20]
    assert first.json()["next_cursor"]
    second = client.get(
        listing, params={"limit": 20, "cursor": first.json()["next_cursor"]}, headers=principal
    )
    assert second.status_code == 200
    assert [row["id"] for row in second.json()["items"]] == expected[20:]
    assert len(expected) == 24 and second.json()["next_cursor"] is None
