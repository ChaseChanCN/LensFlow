"""Private one-time password initialization for the authenticated phone account."""

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.api.private_auth import PrivateAuthRoute
from app.core.database import get_db
from app.deps import get_current_user, oauth2_scheme
from app.models.user import User
from app.schemas.password_initialization import (
    InitializationCodeRequest,
    InitializationCodeResponse,
    PasswordInitializationRequest,
    PasswordInitializationResponse,
    PasswordInitializationStatus,
)
from app.services import password_initialization

router = APIRouter(prefix="/auth/password", tags=["auth"], route_class=PrivateAuthRoute)


@router.get("", response_model=PasswordInitializationStatus)
def password_status(
    user: User = Depends(get_current_user),
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    return password_initialization.status(db, user, token)


@router.post("/initialization-code", status_code=202, response_model=InitializationCodeResponse)
def initialization_code(
    body: InitializationCodeRequest,
    request: Request,
    user: User = Depends(get_current_user),
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
    device: str | None = Header(
        default=None, alias="X-Device-ID", pattern=r"^[A-Za-z0-9._-]{8,128}$"
    ),
):
    return password_initialization.request_code(
        db, user, token, ip=request.client.host if request.client else "unknown", device=device
    )


@router.post("/initialize", response_model=PasswordInitializationResponse)
def initialize_password(
    body: PasswordInitializationRequest,
    user: User = Depends(get_current_user),
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
):
    return password_initialization.initialize(db, user, token, body)
