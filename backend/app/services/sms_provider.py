"""Explicit server-side providers. Mock is available only in APP_ENV=test.

No HTTP debug endpoint, fixed universal code, plaintext disk storage or fallback
from a failed paid delivery. Mock messages live only in this test process.
"""

import threading
from dataclasses import dataclass, field
from time import monotonic

from app.core.config import settings
from app.core.exceptions import AppException
from app.services import aliyun_sms
from app.services.sms_recipient import require_real_recipient


@dataclass(repr=False)
class TestMessage:
    phone: str = field(repr=False)
    code: str = field(repr=False)
    purpose: str
    created: float


class MockSmsProvider:
    def __init__(self):
        self._messages = {}
        self._lock = threading.Lock()

    def send_code(self, phone, code, purpose, challenge_id):
        require_config()
        if settings.sms_provider != "mock" or settings.app_env != "test":
            raise AppException("SMS_NOT_CONFIGURED", "测试短信不可用于此环境", status_code=503)
        with self._lock:
            now = monotonic()
            self._messages = {
                k: v
                for k, v in self._messages.items()
                if now - v.created < settings.sms_code_ttl_seconds
            }
            if len(self._messages) >= 256:
                raise aliyun_sms.SmsDeliveryError()
            self._messages[challenge_id] = TestMessage(phone, code, purpose, now)

    def take_for_test(self, challenge_id):
        # In-process test harness only. Never imported by any public route.
        if settings.app_env != "test" or settings.sms_provider != "mock":
            raise RuntimeError("Test-only provider access refused")
        with self._lock:
            return self._messages.pop(challenge_id)


mock = MockSmsProvider()


def require_recipient(phone):
    if settings.sms_provider == "mock":
        return
    require_real_recipient(phone)


def require_config():
    if settings.sms_provider == "mock":
        if (
            settings.app_env != "test"
            or not settings.sms_enabled
            or len(settings.sms_code_pepper) < 32
        ):
            raise AppException("SMS_NOT_CONFIGURED", "短信服务尚未配置", status_code=503)
    else:
        aliyun_sms.require_sms_config()


def send_code(phone, code, purpose, challenge_id):
    require_recipient(phone)
    require_config()
    provider = mock if settings.sms_provider == "mock" else aliyun_sms
    provider.send_code(phone, code, purpose, challenge_id)
