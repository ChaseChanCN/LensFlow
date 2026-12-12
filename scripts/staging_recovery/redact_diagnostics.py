"""Best-effort credential redaction; raw provider/SQL/system logs are not evidence DTOs."""

import re

SENSITIVE = {
    "password",
    "passwd",
    "secret",
    "appsecret",
    "app_secret",
    "private_key",
    "token",
    "access_token",
    "refresh_token",
    "proof_token",
    "phone_code",
    "login_code",
    "authorization",
    "jwt",
    "phone",
    "mobile",
    "dsn",
    "stdout",
    "stderr",
    "raw",
    "environment",
    "env",
}


def redact(value):
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if sensitive_key(key) else redact(item) for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    if not isinstance(value, str):
        return value
    if re.fullmatch(r"[0-9a-f]{64}", value):
        # Structured secret keys are handled above. Keep evidence hashes intact.
        return value
    value = re.sub(
        r"-----BEGIN [^-]*PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|$)",
        "[REDACTED_PRIVATE_KEY]",
        value,
        flags=re.S,
    )
    value = re.sub(r"(?i)\b(?:Bearer|MediaGrant)\s+[^\s\"',;]+", "[REDACTED_AUTH]", value)
    value = re.sub(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "[REDACTED_JWT]", value)
    value = re.sub(
        r"(?i)(?:postgres(?:ql)?|mysql)(?:\+[a-z0-9]+)?://[^\s]+",
        "[REDACTED_DSN]",
        value,
    )
    value = re.sub(
        r"(?i)\b(password|appsecret|access_token|proof_token|phone_code|login_code)"
        r"[\"']?\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^\s&,;]+)",
        "[REDACTED_CREDENTIAL]",
        value,
    )
    return re.sub(r"(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)", "[REDACTED_PHONE]", value)


def sensitive_key(key):
    normalized = re.sub(r"[^a-z0-9]", "", key.lower())
    known = {re.sub(r"[^a-z0-9]", "", name) for name in SENSITIVE}
    return (
        normalized in known
        or any(part in normalized for part in ("secret", "password"))
        or normalized.endswith("token")
        or normalized in {"apikey", "privatekey"}
    )


if __name__ == "__main__":
    from .common import cli

    raise SystemExit(cli(lambda data: {"ok": True, "redacted": redact(data)}, needs_input=True))
