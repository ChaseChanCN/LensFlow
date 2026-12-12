"""Server-side private diagnostic: one new wx.login code -> pilot subject digest.

No SMS/getPhoneNumber/stable_token/user table access. Requires a fresh human grant.
The client never receives AppSecret or session_key. Raw OpenID is not persisted.
"""

import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from scripts.m2_r1_ops.private_credential import crypt
from scripts.m2_r2.private_config import directory, read

ROOT = Path(__file__).resolve().parents[2]


def main():
    logging.disable(logging.CRITICAL)
    grant = json.loads((directory() / "pilot-grant.json").read_text())
    now = datetime.now(UTC)
    assert grant["wechatSubjectBootstrapApproved"] is True
    assert datetime.fromisoformat(grant["issuedAt"]) <= now < datetime.fromisoformat(grant["expiresAt"])
    assert (datetime.fromisoformat(grant["expiresAt"])
            - datetime.fromisoformat(grant["issuedAt"])).total_seconds() <= 14400
    assert grant["maxWechatSubjectCalls"] == 2
    # Count before any official API I/O, including failed or uncertain responses.
    counter = None
    for index in range(1, 3):
        candidate = directory() / f"wechat-subject-attempt-{index}.json"
        try:
            with candidate.open("x") as stream:
                json.dump({"startedAt": now.isoformat(), "automaticRetry": False}, stream)
            counter = index
            break
        except FileExistsError:
            continue
    assert counter is not None
    code = json.loads(sys.stdin.buffer.read(4096))["code"]
    assert isinstance(code, str) and 1 <= len(code) <= 512
    credentials = read()
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.auth_pilot import subject_digest
    from app.core.config import settings
    from app.services.wechat_api import provider

    settings.wechat_app_id = credentials["wechat_app_id"]
    settings.wechat_app_secret = credentials["wechat_app_secret"]
    raw = provider.openid(code)  # Existing bounded TLS transport, no retry.
    value = {"appId": settings.wechat_app_id,
             "subjectDigest": subject_digest(settings.wechat_app_id, raw),
             "attempt": counter, "verifiedAt": now.isoformat()}
    target = directory() / f"wechat-subject-{counter}.dpapi"
    with target.open("xb") as stream:
        stream.write(crypt(json.dumps(value).encode()))
    print(json.dumps({"status": "REAL_CODE2SESSION_SUBJECT_VERIFIED",
                      "attempt": counter, "subjectStoredPrivately": True,
                      "phoneAuthorizationVerified": False, "accountCreated": False}))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 -- no upstream/code/credential traceback
        print(json.dumps({"status": "NOT_VERIFIED", "errorType": type(error).__name__}))
        raise SystemExit(2) from None
