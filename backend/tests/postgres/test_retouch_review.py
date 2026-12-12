"""Canonical retouch review regressions against the launcher-owned PostgreSQL."""

# ruff: noqa: F811 -- pytest injects the imported fixtures by name.
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from queue import Queue
from time import monotonic, sleep

import pytest
from fastapi import UploadFile
from fastapi.testclient import TestClient
from sqlalchemy import text
from starlette.datastructures import Headers

from tests.media_fixtures import SAMPLE, access_case, jpeg_case  # noqa: F401
from tests.test_customer_retouch_review import (  # noqa: F401
    decision,
    review_case,
    scoped_headers,
    test_confirm_transitions_real_state_exactly_once,
    test_failed_review_commit_rolls_back_all_rows,
    test_feedback_invalidates_grants_even_when_review_reopens,
    test_legacy_unversioned_confirmation_is_denied_without_mutation,
    test_order_status_requires_version_bound_review,
)

pytestmark = pytest.mark.postgres


@pytest.fixture(autouse=True)
def migrated(pg_database):
    yield


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def run_decision(session, uid, oid, payload):
    from app.models.user import User
    from app.schemas.retouch import ReviewDecision
    from app.services.retouch_review import decide_review

    return decide_review(
        session, oid, session.get(User, uid), ReviewDecision.model_validate(payload)
    )


def run_upload(session, photographer_id, task_id):
    from app.api.v1.retouch import upload_retouch_version
    from app.models.user import User

    with BytesIO(SAMPLE.read_bytes()) as body:
        upload = UploadFile(
            file=body, filename="pg-retouch.jpg", headers=Headers({"content-type": "image/jpeg"})
        )
        return upload_retouch_version(task_id, upload, session.get(User, photographer_id), session).id


def run_while_blocked(winner_session, winner, loser):
    """Start a second physical session and prove it waits for the first."""
    from app.core.database import SessionLocal, engine
    from app.core.exceptions import ConflictException

    winner_pid = winner_session.scalar(text("SELECT pg_backend_pid()"))
    loser_started = Queue(maxsize=1)

    def competing_request():
        with SessionLocal() as session:
            loser_started.put(session.scalar(text("SELECT pg_backend_pid()")))
            with pytest.raises(ConflictException):
                loser(session)

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(competing_request)
        try:
            loser_pid = loser_started.get(timeout=5)
            assert winner_pid != loser_pid
            end = monotonic() + 5
            with engine.connect() as monitor:
                while monotonic() < end:
                    blockers = monitor.scalar(
                        text("SELECT pg_blocking_pids(:pid)"), {"pid": loser_pid}
                    )
                    if winner_pid in blockers:
                        break
                    assert not future.done(), "Contending request returned without waiting"
                    sleep(0.02)
                else:
                    pytest.fail("PostgreSQL did not report the expected row lock blocker")
            result = winner(winner_session)
        finally:
            # Release any lock if the observer or the winner failed before commit.
            winner_session.rollback()
        future.result(timeout=10)
        return result


@pytest.mark.parametrize("actions", [
    ("confirm", "confirm"), ("confirm", "feedback"), ("feedback", "confirm"),
    ("feedback", "feedback"),
])
def test_concurrent_decisions_write_once(review_case, actions):
    from app.core.database import SessionLocal
    from app.models.order import Order, OrderTimeline
    from app.models.retouch import RetouchFeedback, RetouchTask
    from app.models.user import User
    from app.services.customer_workflow import lock_user, order_access

    db, users, order, tasks, versions = review_case
    uid, oid, task_id, version_id = users[2].id, order.id, tasks[0].id, versions[0].id
    payloads = [
        decision(tasks, versions, action, **(
            {"task_id": task_id, "content": "Isolated feedback"} if action == "feedback" else {}
        ))
        for action in actions
    ]
    db.rollback()
    with SessionLocal() as first:
        customer = first.get(User, uid)
        lock_user(first, customer)
        order_access(first, oid, customer, lock=True)
        run_while_blocked(
            first,
            lambda session: run_decision(session, uid, oid, payloads[0]),
            lambda session: run_decision(session, uid, oid, payloads[1]),
        )

    with SessionLocal() as fresh:
        final_order = fresh.get(Order, oid)
        timeline = fresh.query(OrderTimeline).filter_by(order_id=oid).one()
        feedback = fresh.query(RetouchFeedback).all()
        statuses = [
            item.status for item in fresh.query(RetouchTask).filter_by(order_id=oid)
            .order_by(RetouchTask.id)
        ]
        assert timeline.actor_id == uid
        assert timeline.from_status == "WAITING_CLIENT_CONFIRM"
        assert timeline.to_status == final_order.status
        if actions[0] == "confirm":
            assert final_order.status == "WAITING_DELIVERY"
            assert timeline.action == "confirm_retouch"
            assert statuses == ["confirmed", "confirmed"]
            assert feedback == []
        else:
            assert final_order.status == "RETOUCHING"
            assert timeline.action == "request_changes"
            assert statuses == ["rejected", "preview_uploaded"]
            assert [(item.retouch_task_id, item.version_id) for item in feedback] == [
                (task_id, version_id)
            ]


@pytest.mark.parametrize("winner", ["upload", "confirm"])
def test_publication_and_confirmation_share_order_lock(review_case, winner):
    from app.core.database import SessionLocal
    from app.models.order import Order, OrderTimeline
    from app.models.retouch import RetouchTask, RetouchVersion
    from app.models.user import User
    from app.services.customer_workflow import lock_user, order_access

    db, users, order, tasks, versions = review_case
    client_id, photographer_id, oid, tid = users[2].id, users[0].id, order.id, tasks[0].id
    payload = decision(tasks, versions)
    db.rollback()

    def confirm(session):
        return run_decision(session, client_id, oid, payload)

    def publish(session):
        return run_upload(session, photographer_id, tid)

    with SessionLocal() as first:
        if winner == "upload":
            order_access(first, oid, first.get(User, photographer_id), lock=True)
            published = run_while_blocked(first, publish, confirm)
        else:
            customer = first.get(User, client_id)
            lock_user(first, customer)
            order_access(first, oid, customer, lock=True)
            run_while_blocked(first, confirm, publish)

    with SessionLocal() as fresh:
        history = fresh.query(OrderTimeline).filter_by(order_id=oid)
        versions_count = fresh.query(RetouchVersion).count()
        if winner == "upload":
            assert fresh.get(Order, oid).status == "WAITING_CLIENT_CONFIRM"
            assert fresh.get(RetouchTask, tid).status == "preview_uploaded"
            assert fresh.get(RetouchVersion, published).version_no == 2
            assert versions_count == 3
            assert history.count() == 0
        else:
            assert fresh.get(Order, oid).status == "WAITING_DELIVERY"
            assert fresh.get(RetouchTask, tid).status == "confirmed"
            assert versions_count == 2
            assert history.one().action == "confirm_retouch"
