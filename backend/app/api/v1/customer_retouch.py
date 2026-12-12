"""Version-bound customer review; separate from photo selection confirmation."""

from fastapi import APIRouter, Depends, Path, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.deps import require_role
from app.models.user import User
from app.schemas.retouch import ReviewDecision
from app.services.customer_media import HEADERS
from app.services.customer_workflow import order_access
from app.services.retouch_review import decide_review, review_snapshot

router = APIRouter()
customer = require_role("client")


@router.get("/orders/{order_id}/retouch-review")
def read_review(
    response: Response,
    order_id: int = Path(ge=1, le=2**31 - 1),
    user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    return review_snapshot(db, order_access(db, order_id, user))


@router.post("/orders/{order_id}/retouch-review")
def submit_review(
    request: ReviewDecision,
    response: Response,
    order_id: int = Path(ge=1, le=2**31 - 1),
    user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    return decide_review(db, order_id, user, request).snapshot
