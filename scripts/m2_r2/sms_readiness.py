"""Exactly three read-only Aliyun metadata requests; never sends SMS.

Credentials are read only from the current-user DPAPI file. Fixed-origin ACS3;
only approved signature/template identifiers, no account-wide enumeration.
"""

import hashlib
import hmac
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import httpx

from scripts.m2_r2.private_config import read

HOST = "dysmsapi.aliyuncs.com"
ALLOWED = {"GetSmsSign", "GetSmsTemplate"}


def request(action, params, credentials):
    if action not in ALLOWED:
        raise RuntimeError("READ_ONLY_ACTION_REQUIRED")
    query = "&".join(quote(k, safe="-_.~") + "=" + quote(v, safe="-_.~")
                     for k, v in sorted(params.items()))
    empty = hashlib.sha256(b"").hexdigest()
    headers = {
        "host": HOST, "x-acs-action": action, "x-acs-version": "2017-05-25",
        "x-acs-date": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "x-acs-signature-nonce": uuid4().hex, "x-acs-content-sha256": empty,
    }
    names = ";".join(sorted(headers))
    canonical = "\n".join(("POST", "/", query,
        "".join(k + ":" + headers[k] + "\n" for k in sorted(headers)), names, empty))
    signature = hmac.new(credentials["sms_access_key_secret"].encode(),
        ("ACS3-HMAC-SHA256\n" + hashlib.sha256(canonical.encode()).hexdigest()).encode(),
        hashlib.sha256).hexdigest()
    headers["Authorization"] = (
        f"ACS3-HMAC-SHA256 Credential={credentials['sms_access_key_id']},"
        f"SignedHeaders={names},Signature={signature}"
    )
    with (
        httpx.Client(timeout=httpx.Timeout(5, connect=2), trust_env=False,
                     follow_redirects=False, verify=True) as client,
        client.stream("POST", "https://" + HOST + "/?" + query,
                      headers=headers, content=b"") as response,
    ):
        raw = bytearray()
        for chunk in response.iter_bytes(4096):
            raw.extend(chunk)
            if len(raw) > 65536:
                raise RuntimeError("METADATA_RESPONSE_TOO_LARGE")
        if response.status_code != 200:
            return {"httpStatus": response.status_code, "status": "QUERY_FAILED"}
        body = json.loads(raw)
    result = {key: body[key] for key in (
        "Code", "RequestId", "SignName", "SignStatus", "SignTag", "TemplateCode",
        "TemplateType", "TemplateStatus", "TemplateTag", "RelatedSignName", "UsableState",
    ) if key in body}
    if action == "GetSmsTemplate" and isinstance(body.get("TemplateContent"), str):
        content = body["TemplateContent"]
        result["templateContent"] = content  # Approved template text only, never an OTP.
        result["singleSegmentCharacterCount"] = len("【时隙摄影工作室】" + content.replace("${code}", "000000"))
    return result


def main():
    logging.disable(logging.CRITICAL)
    folder = Path(__file__).resolve().parents[2] / "docs/handoff/m2-r2-evidence"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "sms-provider-readonly.json"
    if target.exists():
        raise RuntimeError("READINESS_EVIDENCE_EXISTS_NO_AUTOMATIC_RETRY")
    credentials = read()
    report = {"utc": datetime.now(UTC).isoformat(), "sendSmsCalls": 0,
              "credentialsPrinted": False, "requests": []}
    for action, params in [
        ("GetSmsSign", {"SignName": "时隙摄影工作室"}),
        ("GetSmsTemplate", {"TemplateCode": "SMS_512571445"}),
        ("GetSmsTemplate", {"TemplateCode": "SMS_512641429"}),
    ]:
        try:
            result = request(action, params, credentials)
        except (httpx.HTTPError, ValueError, RuntimeError) as error:
            result = {"status": "QUERY_FAILED", "errorType": type(error).__name__}
        report["requests"].append({"action": action, **params, "result": result})
    report["status"] = "PROVIDER_METADATA_VERIFIED" if all(
        row["result"].get("Code") == "OK" for row in report["requests"]
    ) else "PROVIDER_METADATA_NOT_VERIFIED"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
