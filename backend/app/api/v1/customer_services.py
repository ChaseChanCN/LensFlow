"""Additive unified customer order and studio-public-asset endpoints."""

import hashlib
from datetime import date
from io import BytesIO

from fastapi import APIRouter, Depends, Header, Path, Query, Response, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import (
    AppException,
    ConflictException,
    NotFoundException,
    ValidationException,
)
from app.deps import get_current_user, require_role
from app.models.customer_service import CustomerServiceOrder as Service
from app.models.customer_service import StudioPublicLogo
from app.models.order import Order
from app.models.user import User
from app.schemas.booking import BookingCreateRequest, BookingResponse, preferred_date_only
from app.services import customer_service_orders as services
from app.services.customer_media import HEADERS
from app.services.customer_workflow import (
    booking_access,
    create_booking,
    lock_user,
    utcnow,
    validate_booking_intent_date,
)
from app.services.storage import get_storage

router = APIRouter()
customer = require_role("client")
ServiceId = str


class ServiceCreate(BookingCreateRequest):
    preferred_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class ScheduleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preferred_date: date | None
    preferred_time: str | None = Field(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")
    _date = field_validator("preferred_date", mode="before")(preferred_date_only)


@router.get("/customer/service-orders")
def listing(
    response: Response,
    cursor: str | None = Query(None, max_length=512),
    limit: int = Query(20, ge=1, le=50),
    user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    return services.list_services(db, user, cursor, limit)


@router.post("/customer/service-orders", status_code=201)
def submit(
    request: ServiceCreate,
    response: Response,
    idempotency_key: str = Header(min_length=8, max_length=128),
    user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    payload = BookingCreateRequest.model_validate(request.model_dump(exclude={"preferred_time"}))
    booking = create_booking(
        db, user, payload, idempotency_key, preferred_time=request.preferred_time
    )
    return {
        "booking": BookingResponse.model_validate(booking, from_attributes=True),
        "service_order": services.for_booking(db, user, booking.id),
    }


@router.get("/customer/service-orders/by-booking/{booking_id}")
def by_booking(
    response: Response,
    booking_id: int = Path(ge=1, le=2**31 - 1),
    user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    return services.for_booking(db, user, booking_id)


@router.get("/customer/service-orders/{service_id}")
def detail(
    response: Response,
    service_id: str = Path(pattern=r"^[a-f0-9]{32}$"),
    user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    return services.get_service(db, user, service_id)


@router.post("/customer/service-orders/{service_id}/cancel")
def cancel(
    response: Response,
    service_id: str = Path(pattern=r"^[a-f0-9]{32}$"),
    user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    lock_user(db, user)
    item = db.query(Service).filter_by(id=service_id, client_id=user.id).first()
    if item is None or not item.booking_id:
        raise NotFoundException("Service order")
    booking = booking_access(db, item.booking_id, user, lock=True)
    if booking.status == "cancelled":
        return services.get_service(db, user, item.id)
    if booking.status != "pending" or db.query(Order.id).filter_by(booking_id=booking.id).first():
        raise ConflictException("The studio must handle changes to the confirmed arrangement")
    booking.status = "cancelled"
    db.commit()
    return services.get_service(db, user, item.id)


class Rejection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=500)


@router.patch("/customer/service-orders/{service_id}/schedule")
def schedule(
    request: ScheduleChange,
    response: Response,
    service_id: str = Path(pattern=r"^[a-f0-9]{32}$"),
    user: User = Depends(customer),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    lock_user(db, user)
    item = db.query(Service).filter_by(id=service_id, client_id=user.id).first()
    if item is None or item.booking_id is None:
        raise NotFoundException("Service order")
    booking = booking_access(db, item.booking_id, user, lock=True)
    if booking.status != "pending" or db.query(Order.id).filter_by(booking_id=booking.id).first():
        raise ConflictException("Confirmed arrangements must be changed by the studio")
    now = utcnow()
    validate_booking_intent_date(request.preferred_date, now)
    booking.preferred_date, item.preferred_time = request.preferred_date, request.preferred_time
    # A time-only update also participates in server-side activity ordering.
    booking.updated_at = now
    db.commit()
    return services.get_service(db, user, service_id)


@router.post("/company/service-orders/{service_id}/reject")
def reject(
    request: Rejection,
    service_id: str = Path(pattern=r"^[a-f0-9]{32}$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.services.tenancy import company_admin

    member = company_admin(db, user)
    item = db.query(Service).filter_by(id=service_id, company_id=member.company_id).first()
    if item is None or item.booking_id is None:
        raise NotFoundException("Service order")
    booking = booking_access(db, item.booking_id, user, lock=True)
    if not request.reason.strip():
        raise ValidationException("A rejection reason is required")
    # Another rejection may have committed while this request waited for the booking.
    db.refresh(item, attribute_names=["resolution"])
    if booking.status == "cancelled" and item.resolution == "rejected":
        return {"id": item.id, "status": "REJECTED"}
    if booking.status != "pending" or db.query(Order.id).filter_by(booking_id=booking.id).first():
        raise ConflictException("Only an unconfirmed request may be rejected")
    booking.status = "cancelled"  # Existing B API contract stays compatible.
    item.resolution = "rejected"
    item.resolution_reason = request.reason.strip()
    db.commit()
    return {"id": item.id, "status": "REJECTED"}


@router.get("/studio-profiles")
def profiles(ids: str = Query(max_length=240), db: Session = Depends(get_db)):
    from app.models.company import Company, CompanyMembership, CompanyReview
    from app.models.studio_storefront import StudioStorefront
    from app.schemas.studio_storefront import StorefrontCatalog
    from app.services.studio_storefront import reachable_bookings

    try:
        values = [int(x) for x in ids.split(",")]
        if not 1 <= len(values) <= 20 or any(x < 1 or x > 2**31 - 1 for x in values):
            raise ValueError
    except ValueError:
        raise ValidationException("Invalid studio identifiers") from None
    companies = db.query(Company).filter(Company.id.in_(values), Company.status == "approved").all()
    valid = {c.id for c in companies}
    reviewed = {
        x[0]
        for x in db.query(CompanyReview.company_id)
        .filter(CompanyReview.company_id.in_(valid), CompanyReview.to_status == "approved")
        .distinct()
    }
    available = {
        r[0]
        for r in db.query(CompanyMembership.company_id)
        .join(User, User.id == CompanyMembership.user_id)
        .filter(
            CompanyMembership.company_id.in_(valid),
            CompanyMembership.status == "active",
            CompanyMembership.role.in_(["company_admin", "photographer"]),
            CompanyMembership.is_bookable.is_(True),
            CompanyMembership.is_photographer.is_(True),
            User.role == "photographer",
            User.is_active.is_(True),
        )
        .distinct()
        .all()
    }
    logos = {
        x.company_id: x
        for x in db.query(StudioPublicLogo).filter(StudioPublicLogo.company_id.in_(valid)).all()
    }
    bookable = {
        row.company_id for row in db.query(StudioStorefront).filter(StudioStorefront.company_id.in_(valid))
        if row.published and reachable_bookings(StorefrontCatalog.model_validate(row.published))
    }
    return {
        "items": [
            {
                "id": c.id,
                "reviewed": c.reviewed_at is not None and c.id in reviewed,
                "accepting_bookings": True,
                "has_bookable_projects": c.id in bookable,
                "supports_photographer_choice": c.id in available,
                "logo_path": f"/api/v1/studio-logos/{c.id}/{logos[c.id].digest}"
                if c.id in logos
                else None,
            }
            for c in companies
        ]
    }


@router.post("/company/public-logo")
async def upload_logo(
    file: UploadFile, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    from app.models.company import Company
    from app.services.customer_workflow import as_utc, utcnow
    from app.services.tenancy import company_admin

    member = company_admin(db, user)
    db.query(Company).filter_by(id=member.company_id).with_for_update().one()
    previous = db.get(StudioPublicLogo, member.company_id, populate_existing=True)
    if previous and (as_utc(utcnow()) - as_utc(previous.updated_at)).total_seconds() < 60:
        raise AppException(
            "LOGO_COOLDOWN", "Please wait before replacing the logo", status_code=429
        )
    raw = await file.read(2 * 1024 * 1024 + 1)
    if not raw or len(raw) > 2 * 1024 * 1024:
        raise ValidationException("Logo must be a JPEG/PNG up to 2 MiB")
    try:
        with Image.open(BytesIO(raw)) as source:
            if (
                source.format not in ("JPEG", "PNG")
                or getattr(source, "is_animated", False)
                or source.width * source.height > 16_000_000
            ):
                raise ValueError
            source.load()
            image = ImageOps.exif_transpose(source).convert(
                "RGBA" if source.format == "PNG" else "RGB"
            )
            image.thumbnail((512, 512))
            output = BytesIO()
            fmt = "PNG" if source.format == "PNG" else "JPEG"
            image.save(output, format=fmt)
            content = output.getvalue()
            mime = "image/png" if fmt == "PNG" else "image/jpeg"
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ValidationException("Invalid logo image") from None
    digest = hashlib.sha256(content).hexdigest()
    key = get_storage().save("studio-public-logo." + fmt.lower(), content, mime)
    logo = previous or StudioPublicLogo(company_id=member.company_id)
    logo.storage_key, logo.digest, logo.mime, logo.size_bytes = key, digest, mime, len(content)
    db.add(logo)
    db.commit()
    return {"logo_path": f"/api/v1/studio-logos/{member.company_id}/{digest}"}


@router.get("/studio-logos/{company_id}/{digest}")
def public_logo(
    company_id: int = Path(ge=1, le=2**31 - 1),
    digest: str = Path(pattern=r"^[a-f0-9]{64}$"),
    db: Session = Depends(get_db),
):
    from app.models.company import Company

    if not db.query(Company.id).filter_by(id=company_id, status="approved").first():
        raise NotFoundException("Studio logo")
    logo = db.get(StudioPublicLogo, company_id)
    if logo is None or logo.digest != digest:
        raise NotFoundException("Studio logo")
    try:
        with get_storage().open_read(logo.storage_key) as source:
            content = source.read(2 * 1024 * 1024 + 1)
    except (FileNotFoundError, OSError):
        raise NotFoundException("Studio logo") from None
    if len(content) != logo.size_bytes or hashlib.sha256(content).hexdigest() != digest:
        raise NotFoundException("Studio logo")
    return Response(
        content,
        media_type=logo.mime,
        headers={"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"},
    )
