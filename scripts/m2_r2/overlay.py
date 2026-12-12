"""Compose API-only delta. Actual secret values belong only in private files."""

import re
from datetime import datetime, timedelta

SOURCE = "933d83ab28e1122e7b283b0dc584a5a18f621355a2faffffcc94cdbe19024f1f"
TAG = "lensflow-m2-auth:" + SOURCE


def build(credentials, phone, subject, pilot_id, start, end, sms_pepper, wechat_pepper):
    issued, expires = datetime.fromisoformat(start), datetime.fromisoformat(end)
    assert issued.utcoffset() == expires.utcoffset() == timedelta(0)
    assert timedelta(0) < expires - issued <= timedelta(hours=4)
    assert re.fullmatch(r"m2r2-[a-f0-9]{16}", pilot_id)
    assert re.fullmatch(r"\+861[3-9]\d{9}", phone)
    assert re.fullmatch(r"[a-f0-9]{64}", subject)
    assert len(sms_pepper) >= 32 and len(wechat_pepper) >= 32
    env = {
        "APP_ENV": "staging", "APP_DEBUG": "false", "STAGING_PROFILE": "auth-m2-r1",
        "STAGING_AUTH_SOURCE_SHA256": SOURCE, "LENSFLOW_SOURCE_SHA256": SOURCE,
        "AUTH_LEGACY_PASSWORD_ENABLED": "false", "STAGING_SYNTHETIC_LOGIN_ENABLED": "false",
        "SMS_ENABLED": "true", "SMS_PROVIDER": "aliyun", "STAGING_AUTH_SMS_APPROVED": "true",
        "SMS_ACCESS_KEY_ID": credentials["sms_access_key_id"],
        "SMS_ACCESS_KEY_SECRET": credentials["sms_access_key_secret"], "SMS_SECURITY_TOKEN": "",
        "SMS_CODE_PEPPER": sms_pepper, "SMS_SIGN_NAME": "时隙摄影工作室",
        "SMS_REGISTER_TEMPLATE_CODE": "SMS_512571445", "SMS_LOGIN_TEMPLATE_CODE": "SMS_512641429",
        "SMS_CODE_TTL_SECONDS": "300", "SMS_RESEND_SECONDS": "60", "SMS_MAX_ATTEMPTS": "5",
        "SMS_GLOBAL_MINUTE_LIMIT": "2", "SMS_GLOBAL_DAY_LIMIT": "4",
        "SMS_PHONE_HOUR_LIMIT": "4", "SMS_PHONE_DAY_LIMIT": "4", "SMS_IP_HOUR_LIMIT": "4",
        "WECHAT_AUTH_ENABLED": "true", "STAGING_AUTH_WECHAT_APPROVED": "true",
        "WECHAT_APP_ID": "wx17b8a71f38932e97", "WECHAT_APP_SECRET": credentials["wechat_app_secret"],
        "WECHAT_AUTH_PEPPER": wechat_pepper, "WECHAT_GLOBAL_MINUTE_LIMIT": "5",
        "WECHAT_GLOBAL_DAY_LIMIT": "20", "WECHAT_IDENTITY_HOUR_LIMIT": "5",
        "STAGING_AUTH_PILOT_ID": pilot_id, "STAGING_AUTH_PILOT_STARTED_AT": start,
        "STAGING_AUTH_PILOT_EXPIRES_AT": end, "STAGING_AUTH_PILOT_PHONES": phone,
        "STAGING_AUTH_PILOT_OPENIDS": subject, "STAGING_AUTH_PILOT_SMS_LIMIT": "4",
        "STAGING_AUTH_PILOT_WECHAT_PHONE_LIMIT": "2",
        "STAGING_AUTH_PILOT_WECHAT_REQUEST_LIMIT": "20",
    }
    return {"services": {"api": {"image": TAG, "environment": env,
                                    "networks": ["isolated", "edge"],
                                    "command": ["python", "-m", "scripts.staging_v2.runtime", "serve"]}}}
