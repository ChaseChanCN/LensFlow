"""One customer service identity, SQL-linked lifecycle, account-bound keyset pages."""

import base64
import hashlib
import hmac
import json
import re
from datetime import datetime, timezone

from sqlalchemy import String, and_, case, exists, func, or_, select

from app.core.config import settings
from app.core.exceptions import ConflictException, NotFoundException, ValidationException
from app.models.booking import Booking
from app.models.customer_service import CustomerServiceOrder as Service
from app.models.delivery import Delivery
from app.models.order import Order
from app.models.retouch import RetouchTask, RetouchVersion
from app.models.selection import SelectionSet, SelectionSubmission
from app.models.user import User
from app.schemas.retouch import RETOUCH_REVIEW_TASK_LIMIT
from app.services.customer_workflow import as_utc, utcnow
from app.services.retouch_review import REVIEWABLE_TASK_STATUSES


def ensure_booking_service(db, booking, preferred_time=None):
    """Called while the existing create_booking customer lock/transaction is held."""
    item = db.query(Service).filter_by(booking_id=booking.id).first()
    if item is None:
        item = Service(
            booking_id=booking.id,
            client_id=booking.client_id,
            company_id=getattr(booking, "company_id", None),
            preferred_time=preferred_time,
            created_at=booking.created_at or utcnow(),
        )
        db.add(item)
        db.flush()
    if (item.client_id, item.company_id) != (
        booking.client_id,
        getattr(booking, "company_id", None),
    ):
        raise ConflictException("Service ownership changed; contact the studio")
    return item


def _tenant(model):
    return getattr(model, "company_id", None)


def _same_company(column, model):
    value = _tenant(model)
    return column.is_(None) if value is None else column.is_not_distinct_from(value)


def query(db, uid):
    # Aggregate production links in SQL. Ambiguous history is never guessed.
    columns = [Order.booking_id.label("bid"), Order.client_id.label("uid")]
    if _tenant(Order) is not None:
        columns.append(Order.company_id.label("cid"))
    links = (
        db.query(*columns, func.min(Order.id).label("oid"), func.count(Order.id).label("n"))
        .filter(Order.client_id == uid)
        .group_by(*columns)
        .subquery()
    )
    company_match = (
        Service.company_id.is_not_distinct_from(links.c.cid)
        if "cid" in links.c
        else Service.company_id.is_(None)
    )
    joins = and_(links.c.bid == Booking.id, links.c.uid == Service.client_id, company_match)
    production = or_(
        Order.id == Service.legacy_order_id,
        and_(Service.booking_id.is_not(None), links.c.n == 1, Order.id == links.c.oid),
    )
    valid_booking = and_(Booking.client_id == uid, _same_company(Service.company_id, Booking))
    valid_order = and_(Order.client_id == uid, _same_company(Service.company_id, Order))
    selectable = exists().where(
        SelectionSet.order_id == Order.id,
        SelectionSet.published_at.is_not(None),
        or_(SelectionSet.expires_at.is_(None), SelectionSet.expires_at > utcnow()),
        ~exists().where(SelectionSubmission.selection_set_id == SelectionSet.id),
    )
    gallery = exists().where(
        SelectionSet.order_id == Order.id, SelectionSet.published_at.is_not(None)
    )
    delivered = exists().where(Delivery.order_id == Order.id)
    retouch_task_count = (
        select(func.count(RetouchTask.id))
        .where(RetouchTask.order_id == Order.id)
        .correlate(Order)
        .scalar_subquery()
    )
    retouch = and_(
        retouch_task_count.between(1, RETOUCH_REVIEW_TASK_LIMIT),
        ~exists().where(
            RetouchTask.order_id == Order.id,
            or_(
                RetouchTask.status.notin_(REVIEWABLE_TASK_STATUSES),
                ~exists().where(RetouchVersion.retouch_task_id == RetouchTask.id),
            ),
        ),
    )
    action = or_(
        and_(Order.status == "WAITING_SELECTION", selectable),
        and_(Order.status == "WAITING_CLIENT_CONFIRM", retouch),
        and_(Order.status.in_(["DELIVERED", "ARCHIVED"]), delivered),
    )
    priority = case(
        (action, 0),
        (Booking.status == "pending", 1),
        (Order.status.in_(["DELIVERED", "ARCHIVED"]), 3),
        (or_(Booking.status == "cancelled", Order.status == "CANCELLED"), 4),
        else_=2,
    )
    updated = case(
        (
            Order.updated_at > func.coalesce(Booking.updated_at, Service.created_at),
            Order.updated_at,
        ),
        else_=func.coalesce(Booking.updated_at, Order.updated_at, Service.created_at),
    )
    return (
        db.query(
            Service,
            Booking,
            Order,
            links.c.n.label("link_count"),
            selectable.label("selectable"),
            gallery.label("gallery"),
            delivered.label("delivered"),
            retouch.label("retouch_ready"),
            exists()
            .where(Order.booking_id == Booking.id)
            .correlate(Booking)
            .label("has_production"),
            func.coalesce(Service.booking_id, Service.legacy_order_id).label("anchor"),
            priority.label("priority"),
            updated.label("activity"),
        )
        .outerjoin(Booking, Booking.id == Service.booking_id)
        .outerjoin(links, joins)
        .outerjoin(Order, production)
        .filter(
            Service.client_id == uid,
            or_(
                and_(Service.booking_id.is_not(None), valid_booking),
                and_(Service.legacy_order_id.is_not(None), valid_order),
            ),
        )
    )


def cursor_encode(uid, row):
    payload = json.dumps(
        [row.priority, as_utc(row.activity).isoformat(), row.anchor, row[0].id],
        separators=(",", ":"),
    ).encode()
    signature = hmac.new(
        settings.jwt_secret_key.encode(), str(uid).encode() + b":" + payload, hashlib.sha256
    ).digest()
    return base64.urlsafe_b64encode(payload + signature).decode().rstrip("=")


def cursor_decode(uid, value):
    try:
        if not re.fullmatch(r"[A-Za-z0-9_-]{50,512}", value):
            raise ValueError
        raw = base64.urlsafe_b64decode(value + "=" * ((-len(value)) % 4))
        payload, signature = raw[:-32], raw[-32:]
        expected = hmac.new(
            settings.jwt_secret_key.encode(), str(uid).encode() + b":" + payload, hashlib.sha256
        ).digest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError
        priority, stamp, anchor, sid = json.loads(payload)
        if type(anchor) is not int or not 1 <= anchor <= 2**31 - 1:
            raise ValueError
        if (
            type(priority) is not int
            or not 0 <= priority <= 4
            or not re.fullmatch(r"[a-f0-9]{32}", sid)
        ):
            raise ValueError
        time = datetime.fromisoformat(stamp)
        if time.tzinfo != timezone.utc:
            raise ValueError
        return priority, time.replace(tzinfo=None), anchor, sid
    except (ValueError, TypeError, KeyError):
        raise ValidationException("Invalid service-order cursor") from None


def company_names(db, rows):
    ids = {r[0].company_id for r in rows if r[0].company_id is not None}
    if not ids:
        return {}
    from app.models.company import Company

    return dict(db.query(Company.id, Company.name).filter(Company.id.in_(ids)).all())


def project(row, names, detail=False):
    service, booking, order = row[:3]
    conflict = bool(service.booking_id and row.link_count and row.link_count > 1)
    status = (
        "LINK_REVIEW_REQUIRED"
        if conflict
        else order.status
        if order
        else "REJECTED"
        if service.resolution == "rejected" and booking.status == "cancelled"
        else "CANCELLED"
        if booking.status == "cancelled"
        else "BOOKING_CONFIRMED"
        if booking.status == "confirmed"
        else "BOOKING_PENDING"
    )
    active = bool(order and status != "CANCELLED" and not conflict)
    actions = []
    if active and order.status == "WAITING_SELECTION" and row.selectable:
        actions.append("selection")
    if active and order.status == "WAITING_CLIENT_CONFIRM" and row.retouch_ready:
        actions.append("retouch")
    if active and order.status in ("DELIVERED", "ARCHIVED") and row.delivered:
        actions.append("delivery")
    if active and row.gallery:
        actions.append("gallery")
    result = {
        "id": service.id,
        "client_id": service.client_id,
        "company_id": service.company_id,
        "studio_name": names.get(service.company_id),
        "booking_id": booking.id if booking else None,
        "production_order_id": order.id if active else None,
        "status": status,
        "shoot_type": booking.shoot_type if booking else None,
        "preferred_date": booking.preferred_date if booking else None,
        "preferred_time": service.preferred_time,
        "created_at": as_utc(service.created_at),
        "updated_at": as_utc(row.activity),
        "actions": actions,
        "link_conflict": conflict,
        "can_cancel": bool(
            booking and booking.status == "pending" and not row.has_production and not conflict
        ),
    }
    if detail:
        result.update(
            contact_info=booking.contact_info if booking else None,
            note=booking.note if booking else None,
            location=booking.location if booking else None,
            duration_hours=booking.duration_hours if booking else None,
            shoot_project_snapshot=booking.shoot_project_snapshot if booking else None,
            resolution_reason=service.resolution_reason,
        )
    return result


def list_services(db, user, cursor=None, limit=20):
    q = query(db, user.id)
    priority, activity = q.column_descriptions[-2]["expr"], q.column_descriptions[-1]["expr"]
    sqlite = db.get_bind().dialect.name == "sqlite"
    if sqlite:
        # SQLite stores UTC datetimes as text and CURRENT_TIMESTAMP may omit
        # fractional seconds. Sort and page using the same exact microseconds.
        seconds = func.replace(func.substr(activity, 1, 19), "T", " ", type_=String)
        fraction = func.substr(activity, 21, 6, type_=String)
        activity = seconds + "." + func.substr(fraction + "000000", 1, 6)
    if cursor:
        p, t, anchor, sid = cursor_decode(user.id, cursor)
        stamp = t.isoformat(sep=" ", timespec="microseconds") if sqlite else t
        less_time, equal_time = activity < stamp, activity == stamp
        q = q.filter(
            or_(
                priority > p,
                and_(priority == p, less_time),
                and_(
                    priority == p,
                    equal_time,
                    func.coalesce(Service.booking_id, Service.legacy_order_id) < anchor,
                ),
                and_(
                    priority == p,
                    equal_time,
                    func.coalesce(Service.booking_id, Service.legacy_order_id) == anchor,
                    Service.id < sid,
                ),
            )
        )
    rows = (
        q.order_by(
            priority.asc(),
            activity.desc(),
            func.coalesce(Service.booking_id, Service.legacy_order_id).desc(),
            Service.id.desc(),
        )
        .limit(limit + 1)
        .all()
    )
    selected = rows[:limit]
    names = company_names(db, selected)
    return {
        "items": [project(r, names) for r in selected],
        "next_cursor": cursor_encode(user.id, selected[-1]) if len(rows) > limit else None,
    }


def get_service(db, user, sid):
    row = query(db, user.id).filter(Service.id == sid).first()
    if row is None:
        raise NotFoundException("Service order")
    result = project(row, company_names(db, [row]), detail=True)
    # The customer owns this production order. Publish only the assigned
    # photographer's display name, never contact details or another booking.
    photographer = None
    if result["production_order_id"] is not None:
        photographer = (
            db.query(User.name)
            .filter(User.id == row[2].photographer_id, User.is_active.is_(True))
            .first()
        )
    result["photographer_name"] = photographer[0] if photographer else None
    return result


def for_booking(db, user, bid):
    service = db.query(Service).filter_by(booking_id=bid, client_id=user.id).first()
    if service is None:
        raise NotFoundException("Service order")
    return get_service(db, user, service.id)
