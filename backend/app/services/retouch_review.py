"""Shared snapshot and version-bound write path for customer retouch decisions."""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.exceptions import (
    AppException,
    ConflictException,
    ForbiddenException,
)
from app.models.order import Order, OrderTimeline
from app.models.retouch import RetouchFeedback, RetouchTask, RetouchVersion
from app.schemas.retouch import (
    RETOUCH_REVIEW_TASK_LIMIT,
    RetouchFeedbackResponse,
    RetouchTaskResponse,
    ReviewDecision,
)
from app.services.customer_workflow import as_utc, lock_user, order_access
from app.services.order_state import OrderStateMachine, OrderStatus

REVIEWABLE_TASK_STATUSES = ("preview_uploaded", "confirmed")
CUSTOMER_REVIEW_ACTIONS = frozenset({"confirm_retouch", "request_changes", "all_confirmed"})


class RetouchReviewRequired(AppException):
    def __init__(self):
        super().__init__(
            code="RETOUCH_REVIEW_REQUIRED",
            message="Read retouch-review and submit the complete expected_versions",
            status_code=409,
        )


@dataclass(frozen=True)
class ReviewResult:
    snapshot: dict
    first_task: RetouchTaskResponse
    feedback: RetouchFeedbackResponse | None


def latest_retouch_version(db: Session, task_id: int) -> RetouchVersion | None:
    return (
        db.query(RetouchVersion)
        .filter_by(retouch_task_id=task_id)
        .order_by(RetouchVersion.version_no.desc(), RetouchVersion.id.desc())
        .first()
    )


def review_snapshot(db: Session, order: Order):
    tasks = (
        db.query(RetouchTask)
        .filter_by(order_id=order.id)
        .order_by(RetouchTask.id)
        .limit(RETOUCH_REVIEW_TASK_LIMIT + 1)
        .populate_existing()
        .all()
    )
    if len(tasks) > RETOUCH_REVIEW_TASK_LIMIT:
        raise ConflictException("Review exceeds supported batch; contact studio")

    versions = []
    review_stage = order.status == OrderStatus.WAITING_CLIENT_CONFIRM
    complete = bool(tasks)
    for task in tasks:
        version = latest_retouch_version(db, task.id)
        # Historical task confirmations still require the complete order decision.
        reviewable = bool(version) and task.status in REVIEWABLE_TASK_STATUSES
        complete = complete and reviewable
        if version and (reviewable or task.status == "rejected"):
            versions.append(
                {
                    "task_id": task.id,
                    "version_id": version.id,
                    "version_no": version.version_no,
                    "uploaded_at": as_utc(version.uploaded_at),
                    "status": task.status,
                    "preview_available": review_stage and reviewable,
                }
            )
    return {
        "order_id": order.id,
        "status": order.status,
        "editable": complete and review_stage,
        "versions": versions,
    }


def decide_review(db: Session, order_id: int, user, request: ReviewDecision) -> ReviewResult:
    if user.role != "client":
        raise ForbiddenException("Retouch decisions require a customer")

    # Customer writes lock the customer first. Publication and decision both
    # acquire the same order lock and hold it through commit.
    try:
        lock_user(db, user)
        order = order_access(db, order_id, user, lock=True)
        state = review_snapshot(db, order)
        actual = {v["task_id"]: v["version_id"] for v in state["versions"]}
        expected = {v.task_id: v.version_id for v in request.expected_versions}
        if not state["editable"] or actual != expected:
            raise ConflictException("Retouch versions or order state changed; review again")

        feedback = None
        if request.action == "feedback":
            if request.task_id not in actual:
                raise ConflictException("Retouch versions or order state changed; review again")
            feedback = RetouchFeedback(
                retouch_task_id=request.task_id,
                version_id=actual[request.task_id],
                author_id=user.id,
                content=request.content.strip(),
            )
            db.add(feedback)
            db.get(RetouchTask, request.task_id).status = "rejected"
            target, action = OrderStatus.RETOUCHING, "request_changes"
        else:
            for task_id in actual:
                db.get(RetouchTask, task_id).status = "confirmed"
            target, action = OrderStatus.WAITING_DELIVERY, "confirm_retouch"

        previous = order.status
        order.status = OrderStateMachine.transition(
            from_status=OrderStatus(previous), to_status=target, actor_role=user.role
        ).value
        db.add(
            OrderTimeline(
                order_id=order.id,
                from_status=previous,
                to_status=order.status,
                actor_id=user.id,
                action=action,
            )
        )
        db.flush()
        result = ReviewResult(
            snapshot=review_snapshot(db, order),
            first_task=RetouchTaskResponse.model_validate(db.get(RetouchTask, min(actual))),
            feedback=RetouchFeedbackResponse.model_validate(feedback) if feedback else None,
        )
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
