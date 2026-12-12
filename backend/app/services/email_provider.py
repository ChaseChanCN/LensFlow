"""Bounded SMTP delivery, disabled by default, with an in-process test-only provider."""

import smtplib
import ssl
import threading
from dataclasses import dataclass, field
from email.message import EmailMessage
from time import monotonic

from app.core.config import settings
from app.core.exceptions import AppException


class EmailDeliveryError(Exception):
    """Delivery may have occurred. Callers must never automatically resend."""


@dataclass(repr=False)
class TestEmail:
    email: str = field(repr=False)
    code: str = field(repr=False)
    created: float


class MockEmailProvider:
    def __init__(self):
        self._messages: dict[str, TestEmail] = {}
        self._lock = threading.Lock()

    def send_code(self, email: str, code: str, challenge_id: str):
        require_config()
        if settings.app_env != "test" or getattr(settings, "email_provider", "smtp") != "mock":
            raise AppException("EMAIL_NOT_CONFIGURED", "邮箱验证服务尚未配置", status_code=503)
        with self._lock:
            current = monotonic()
            self._messages = {
                key: value
                for key, value in self._messages.items()
                if current - value.created < code_ttl()
            }
            if len(self._messages) >= 256:
                raise EmailDeliveryError()
            self._messages[challenge_id] = TestEmail(email, code, current)

    def take_for_test(self, challenge_id: str):
        if settings.app_env != "test" or getattr(settings, "email_provider", "smtp") != "mock":
            raise RuntimeError("Test-only email access refused")
        with self._lock:
            return self._messages.pop(challenge_id)


mock = MockEmailProvider()


def code_ttl():
    return int(getattr(settings, "email_code_ttl_seconds", 300))


def require_config():
    provider = getattr(settings, "email_provider", "smtp")
    enabled = getattr(settings, "email_enabled", False)
    pepper = getattr(settings, "email_code_pepper", "")
    # Existing Staging profiles approve SMS/WeChat only. Adding SMTP is a
    # separate deployment decision, never an implicit new external channel.
    if (
        settings.app_env == "staging"
        or not enabled
        or len(pepper) < 32
        or not 60 <= code_ttl() <= 600
    ):
        raise AppException("EMAIL_NOT_CONFIGURED", "邮箱验证服务尚未配置", status_code=503)
    if provider == "mock" and settings.app_env == "test":
        return
    if provider != "smtp" or not all(
        (
            getattr(settings, "email_smtp_host", ""),
            getattr(settings, "email_smtp_username", ""),
            getattr(settings, "email_smtp_password", ""),
            getattr(settings, "email_from_address", ""),
        )
    ):
        raise AppException("EMAIL_NOT_CONFIGURED", "邮箱验证服务尚未配置", status_code=503)


def available():
    try:
        require_config()
        return True
    except AppException:
        return False


def send_code(email: str, code: str, challenge_id: str):
    require_config()
    if getattr(settings, "email_provider", "smtp") == "mock":
        return mock.send_code(email, code, challenge_id)
    message = EmailMessage()
    message["From"] = settings.email_from_address
    message["To"] = email
    message["Subject"] = "LensFlow 登录邮箱验证"
    message.set_content(
        f"您的 LensFlow 登录邮箱验证码为 {code}，{code_ttl() // 60} 分钟内有效。"
        "如非本人操作，请忽略此邮件。"
    )
    context = ssl.create_default_context()
    use_ssl = getattr(settings, "email_smtp_use_ssl", True)
    client_type = smtplib.SMTP_SSL if use_ssl else smtplib.SMTP
    options = {"context": context} if use_ssl else {}
    try:
        with client_type(
            settings.email_smtp_host, settings.email_smtp_port, timeout=5, **options
        ) as client:
            if not use_ssl:
                client.starttls(context=context)
            client.login(settings.email_smtp_username, settings.email_smtp_password)
            if client.send_message(message):
                raise EmailDeliveryError()
    except (OSError, smtplib.SMTPException):
        # Do not print SMTP responses, recipient addresses, credentials or codes.
        raise EmailDeliveryError() from None
