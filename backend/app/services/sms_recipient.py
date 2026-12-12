"""One server-side boundary for every paid SMS sender."""

from app.core import auth_continuous
from app.core.config import settings
from app.core.exceptions import AppException


def require_real_recipient(phone):
    if auth_continuous.enabled(settings):
        auth_continuous.require_phone(settings, phone)
        return
    allowed = {
        item.strip().removeprefix("+86")
        for item in settings.sms_real_send_allowlist.split(",")
        if item.strip()
    }
    if phone.removeprefix("+86") not in allowed:
        raise AppException(
            "SMS_TEST_ALLOWLIST", "当前仅支持受限测试手机号获取短信", status_code=403
        )
