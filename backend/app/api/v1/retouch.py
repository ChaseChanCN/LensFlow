"""Retouch API routes: S5-T05, S5-T06."""

from fastapi import APIRouter, Depends, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import (
    ConflictException,
    NotFoundException,
    ValidationException,
)
from app.deps import require_role
from app.models.order import OrderTimeline
from app.models.retouch import RetouchFeedback, RetouchTask, RetouchVersion
from app.models.user import User
from app.schemas.retouch import (
    RetouchConfirmationRequest,
    RetouchFeedbackCreateRequest,
    RetouchFeedbackResponse,
    RetouchTaskResponse,
    RetouchTaskStatusUpdateRequest,
    RetouchVersionResponse,
    ReviewDecision,
)
from app.services.customer_media import HEADERS
from app.services.customer_workflow import order_access
from app.services.notification_service import send_notification
from app.services.order_state import OrderStateMachine, OrderStatus
from app.services.retouch_review import RetouchReviewRequired, decide_review, latest_retouch_version
from app.services.storage import get_storage
from app.services.tenancy import require_photographer_capability

MAX_FILE_SIZE = 20 * 1024 * 1024
ALLOWED_MIME = {"image/jpeg", "image/png"}

router = APIRouter(tags=["retouch"])


@router.get(
    "/orders/{order_id}/retouch-tasks",
    response_model=list[RetouchTaskResponse],
)
def list_retouch_tasks(
    order_id: int,
    current_user: User = Depends(require_role("photographer", "client")),
    db: Session = Depends(get_db),
):
    order_access(db, order_id, current_user)
    return (
        db.query(RetouchTask)
        .filter(RetouchTask.order_id == order_id)
        .order_by(RetouchTask.id)
        .all()
    )


@router.post(
    "/retouch-tasks/{task_id}/versions",
    response_model=RetouchVersionResponse,
    status_code=201,
)
def upload_retouch_version(
    task_id: int,
    file: UploadFile,
    current_user: User = Depends(require_role("photographer")),
    db: Session = Depends(get_db),
) -> RetouchVersion:
    # Keep the blocking database and file operations on a worker thread.
    task = db.query(RetouchTask).filter(RetouchTask.id == task_id).first()
    if not task:
        raise NotFoundException("RetouchTask")
    order = order_access(db, task.order_id, current_user, lock=True)
    require_photographer_capability(db, current_user, order.company_id)
    # Serialize late publication with the version-bound customer decision.
    if order.status not in ("WAITING_RETOUCH", "RETOUCHING", "WAITING_CLIENT_CONFIRM"):
        raise ConflictException("Retouch publication is closed for this order stage")

    if file.content_type not in ALLOWED_MIME:
        raise ValidationException(detail="Only JPEG/PNG images are supported")

    content = file.file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise ValidationException(detail="File size exceeds 20MB limit")
    if len(content) == 0:
        raise ValidationException(detail="Empty file")

    storage = get_storage()
    storage_key = storage.save(file.filename or "retouch.jpg", content, file.content_type)

    previous_version = latest_retouch_version(db, task_id)
    version = RetouchVersion(
        retouch_task_id=task_id,
        storage_key=storage_key,
        version_no=previous_version.version_no + 1 if previous_version else 1,
    )
    db.add(version)

    task.status = "preview_uploaded"

    if order and order.status == OrderStatus.WAITING_RETOUCH.value:
        old_status = order.status
        new_status = OrderStateMachine.transition(
            from_status=OrderStatus.WAITING_RETOUCH,
            to_status=OrderStatus.RETOUCHING,
            actor_role=current_user.role,
        )
        order.status = new_status.value
        timeline = OrderTimeline(
            order_id=order.id,
            from_status=old_status,
            to_status=new_status.value,
            actor_id=current_user.id,
            action="start_retouch",
        )
        db.add(timeline)

    db.commit()
    db.refresh(version)
    return version


@router.get(
    "/retouch-tasks/{task_id}/versions",
    response_model=list[RetouchVersionResponse],
)
def list_retouch_versions(
    task_id: int,
    current_user: User = Depends(require_role("photographer", "client")),
    db: Session = Depends(get_db),
):
    task = db.get(RetouchTask, task_id)
    if not task:
        raise NotFoundException("RetouchTask")
    order_access(db, task.order_id, current_user)
    if current_user.role == "client":
        if task.status not in ("preview_uploaded", "confirmed", "rejected"):
            return JSONResponse([], headers=HEADERS)
        versions = (
            db.query(RetouchVersion)
            .filter_by(retouch_task_id=task_id)
            .order_by(RetouchVersion.version_no)
            .all()
        )
        return JSONResponse(
            [
                RetouchVersionResponse.model_validate(v).model_dump(
                    mode="json", exclude={"storage_key"}
                )
                for v in versions
            ],
            headers=HEADERS,
        )
    return (
        db.query(RetouchVersion)
        .filter(RetouchVersion.retouch_task_id == task_id)
        .order_by(RetouchVersion.version_no)
        .all()
    )


@router.post(
    "/retouch-tasks/{task_id}/feedback",
    response_model=RetouchFeedbackResponse,
    status_code=201,
)
def create_feedback(
    task_id: int,
    response: Response,
    req: RetouchFeedbackCreateRequest,
    current_user: User = Depends(require_role("client")),
    db: Session = Depends(get_db),
):
    task = db.query(RetouchTask).filter(RetouchTask.id == task_id).first()
    if not task:
        raise NotFoundException("RetouchTask")
    order = order_access(db, task.order_id, current_user)
    if not req.expected_versions:
        raise RetouchReviewRequired()
    decision = ReviewDecision(action="feedback", task_id=task_id, **req.model_dump())
    result = decide_review(db, order.id, current_user, decision)
    send_notification(db, "retouch_feedback", order=order)
    response.headers.update(HEADERS)
    return result.feedback


@router.patch(
    "/retouch-tasks/{task_id}/status",
    response_model=RetouchTaskResponse,
)
def update_task_status(
    task_id: int,
    req: RetouchTaskStatusUpdateRequest,
    current_user: User = Depends(require_role("photographer", "client")),
    db: Session = Depends(get_db),
):
    task = db.query(RetouchTask).filter(RetouchTask.id == task_id).first()
    if not task:
        raise NotFoundException("RetouchTask")
    if current_user.role == "client":
        order_access(db, task.order_id, current_user)
        raise RetouchReviewRequired()

    order = order_access(db, task.order_id, current_user, lock=True)
    require_photographer_capability(db, current_user, order.company_id)
    db.refresh(task)
    working = ("pending", "in_progress")
    if order.status not in (OrderStatus.WAITING_RETOUCH, OrderStatus.RETOUCHING):
        raise ConflictException("Retouch work is closed for this order stage")
    if req.status not in working or task.status not in (*working, "rejected", "preview_uploaded"):
        raise ConflictException("Use version upload to publish a new retouch preview")

    task.status = req.status
    db.commit()
    db.refresh(task)
    return task


@router.get(
    "/retouch-tasks/{task_id}/feedback",
    response_model=list[RetouchFeedbackResponse],
)
def list_feedback(
    task_id: int,
    current_user: User = Depends(require_role("photographer", "client")),
    db: Session = Depends(get_db),
):
    task = db.get(RetouchTask, task_id)
    if not task:
        raise NotFoundException("RetouchTask")
    order_access(db, task.order_id, current_user)
    return (
        db.query(RetouchFeedback)
        .filter(RetouchFeedback.retouch_task_id == task_id)
        .order_by(RetouchFeedback.created_at)
        .all()
    )


@router.post(
    "/orders/{order_id}/confirm-retouch",
    response_model=RetouchTaskResponse,
)
def confirm_all_retouch(
    order_id: int,
    response: Response,
    req: RetouchConfirmationRequest | None = None,
    current_user: User = Depends(require_role("client")),
    db: Session = Depends(get_db),
):
    # Keep this compatibility URL, but never turn an unversioned click into
    # consent to versions the customer has not read. Ownership is still checked
    # before the upgrade error, and this path cannot publish on a studio's behalf.
    if req is None:
        order_access(db, order_id, current_user)
        raise RetouchReviewRequired()
    result = decide_review(
        db, order_id, current_user, ReviewDecision(action="confirm", **req.model_dump())
    )
    response.headers.update(HEADERS)
    return result.first_task
