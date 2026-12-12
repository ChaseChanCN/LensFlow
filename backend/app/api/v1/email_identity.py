"""Authenticated login-email management; no registration or account merge route."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.private_auth import PrivateAuthRoute
from app.core.database import get_db
from app.deps import get_current_user
from app.models.user import User
from app.schemas.email_identity import (
    EmailBindingChallengeResponse,
    EmailBindingRequest,
    EmailBindingStatus,
    EmailBindingVerifyRequest,
    EmailUnbindRequest,
)
from app.services import email_identity

router = APIRouter(prefix="/auth/email", tags=["auth"], route_class=PrivateAuthRoute)


@router.get("", response_model=EmailBindingStatus)
def binding_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return email_identity.status(db, user)


@router.post("/codes", status_code=202, response_model=EmailBindingChallengeResponse)
def request_code(
    body: EmailBindingRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return email_identity.request_binding(
        db, user, body, ip=request.client.host if request.client else "unknown"
    )


@router.post("/verify", response_model=EmailBindingStatus)
def verify(
    body: EmailBindingVerifyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return email_identity.verify_binding(db, user, body)


@router.delete("", response_model=EmailBindingStatus)
def remove(
    body: EmailUnbindRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return email_identity.unbind(db, user, body)
