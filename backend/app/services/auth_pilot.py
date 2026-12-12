"""Atomic cumulative reservations in the existing SMS/WeChat quota tables."""

import hashlib
import hmac
from datetime import datetime, timedelta

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.core import auth_pilot
from app.core.config import settings
from app.core.exceptions import AppException
from app.models.sms_auth import SmsRateBucket
from app.models.wechat_auth import WechatRateBucket


def reserve(db, channel):
    end = auth_pilot.require_window(settings)
    if end is None:
        return
    model, pepper, limit = {
        "sms": (SmsRateBucket, settings.sms_code_pepper, settings.staging_auth_pilot_sms_limit),
        "wechat-request": (
            WechatRateBucket,
            settings.wechat_auth_pepper,
            settings.staging_auth_pilot_wechat_request_limit,
        ),
        "wechat-phone": (
            WechatRateBucket,
            settings.wechat_auth_pepper,
            settings.staging_auth_pilot_wechat_phone_limit,
        ),
    }[channel]
    key = hmac.new(
        pepper.encode(),
        ("pilot\0" + settings.staging_auth_pilot_id + "\0" + channel).encode(),
        hashlib.sha256,
    ).hexdigest()
    insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
    # Cloud release's cumulative budget is an immutable audit reservation, not
    # a rotating rate bucket. Keep it outside normal expired-bucket cleanup.
    # Restarting workers or changing only the window/source must not refund it.
    retention = (
        datetime(9999, 1, 1) if auth_pilot.cloud_release(settings) else end + timedelta(days=2)
    )
    db.execute(
        insert(model)
        .values(key=key, count=0, expires_at=retention)
        .on_conflict_do_nothing(index_elements=["key"])
    )
    result = db.execute(
        update(model).where(model.key == key, model.count < limit).values(count=model.count + 1)
    )
    if result.rowcount != 1:
        raise AppException("AUTH_PILOT_BUDGET_EXHAUSTED", "本轮联调额度已用尽", status_code=429)
    # Caller commits together with the existing one-use code/quota reservation,
    # BEFORE outbound I/O. Provider failure/uncertainty never refunds this slot.
