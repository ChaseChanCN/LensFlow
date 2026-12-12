"""Pure tests for time-only renewal and cumulative quota preservation; no SSH."""

import copy
import hashlib
import hmac
import json
import sys
import types
from datetime import UTC, datetime, timedelta

import pytest

from scripts.roadshow.renew_auth_window import source


@pytest.fixture
def operator():
    values = {"__name__": "isolated_renewal_test"}
    exec(compile(source(), "time_only_renewal_test", "exec"), values)
    return values


@pytest.fixture
def packet(operator):
    now = datetime.now(UTC)
    return {"scopeSHA256": operator["RENEW_SCOPE_SHA"],
            "issuedAt": (now - timedelta(minutes=1)).isoformat(),
            "expiresAt": (now + timedelta(hours=1)).isoformat()}


@pytest.mark.parametrize("bad", [{"scopeSHA256": "0" * 64},
    {"issuedAt": "2000-01-01T00:00:00+00:00"}, {"expiresAt": "2000-01-01T00:00:00+00:00"},
    {"issuedAt": "2000-01-01T00:00:00"}])
def test_no_expired_unbounded_or_unapproved_window(operator, packet, bad):
    with pytest.raises(RuntimeError):
        operator["verify_window"]({**packet, **bad})


def test_only_two_time_fields_are_added(operator, packet):
    assert operator["verify_window"](packet) > datetime.now(UTC)
    delta = operator["delta_for"](packet)
    assert set(delta) == {"services"} and set(delta["services"]) == {"api"}
    assert set(delta["services"]["api"]) == {"environment"}
    assert set(delta["services"]["api"]["environment"]) == {"STAGING_AUTH_PILOT_STARTED_AT", "STAGING_AUTH_PILOT_EXPIRES_AT"}


@pytest.mark.parametrize("kind", ["valid", "image", "sms-limit", "pilot-id", "jwt", "db"])
def test_every_non_time_compose_field_is_preserved(operator, packet, kind):
    old = {"services": {"api": {"image": operator["IMAGE"], "environment": {
        "JWT_SECRET_KEY": "synthetic-only", "STAGING_AUTH_PILOT_ID": operator["PILOT"],
        "STAGING_AUTH_PILOT_SMS_LIMIT": "2"}}, "db": {"image": "fixed-pg"}}, "volumes": {"fixed": {}}}
    new = copy.deepcopy(old)
    delta = operator["delta_for"](packet)
    new["services"]["api"]["environment"].update(delta["services"]["api"]["environment"])
    if kind == "image": new["services"]["api"]["image"] = "different"
    if kind == "sms-limit": new["services"]["api"]["environment"]["STAGING_AUTH_PILOT_SMS_LIMIT"] = "3"
    if kind == "pilot-id": new["services"]["api"]["environment"]["STAGING_AUTH_PILOT_ID"] = "new-reset-id"
    if kind == "jwt": new["services"]["api"]["environment"]["JWT_SECRET_KEY"] = "different"
    if kind == "db": new["services"]["db"]["image"] = "different"
    if kind == "valid": operator["compare_config"](old, new, delta)
    else:
        with pytest.raises(RuntimeError): operator["compare_config"](old, new, delta)


def quota_info(operator, used=1):
    expiry = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    return {"pilotId": operator["PILOT"], "limits": operator["LIMITS"], "quota": {
        "sms": {"used": used, "retainedUntil": expiry},
        "wechat-request": {"used": 5, "retainedUntil": expiry},
        "wechat-phone": {"used": 0, "retainedUntil": None}}}


@pytest.mark.parametrize("case", ["same", "legitimate-increase", "reset", "overspend", "phone-exchange", "expired-retention"])
def test_quota_never_resets_or_increases_limits(operator, case):
    before = quota_info(operator)
    after = copy.deepcopy(before)
    if case == "legitimate-increase": after["quota"]["sms"]["used"] = 2
    if case == "reset": after["quota"]["sms"]["used"] = 0
    if case == "overspend": after["quota"]["sms"]["used"] = 3
    if case == "phone-exchange": after["quota"]["wechat-phone"]["used"] = 1
    if case == "expired-retention": after["quota"]["sms"]["retainedUntil"] = datetime.now(UTC).isoformat()
    end = datetime.now(UTC) + timedelta(hours=1)
    if case in ("same", "legitimate-increase"): operator["verify_quota"](after, end, before)
    else:
        with pytest.raises(RuntimeError): operator["verify_quota"](after, end, before)


def test_executable_runtime_reader_uses_original_nul_hmac_keys_and_read_only_db(operator, monkeypatch):
    settings = types.SimpleNamespace(staging_auth_pilot_id=operator["PILOT"],
        staging_auth_pilot_started_at="old-start", staging_auth_pilot_expires_at="old-end",
        staging_auth_pilot_sms_limit=2, staging_auth_pilot_wechat_request_limit=20,
        staging_auth_pilot_wechat_phone_limit=0)
    attrs = ("jwt_secret_key", "sms_code_pepper", "wechat_auth_pepper", "db_pg_password",
             "sms_access_key_id", "sms_access_key_secret", "wechat_app_secret", "staging_auth_pilot_phones",
             "staging_auth_roadshow_business_phones", "staging_auth_pilot_openids")
    for name in attrs: setattr(settings, name, "synthetic-" + name)
    class SMS: pass
    class WX: pass
    queries = []
    class Database:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, query): queries.append(str(query))
        def get(self, model, key):
            for kind, expected_model, pepper in [("sms", SMS, settings.sms_code_pepper),
                ("wechat-request", WX, settings.wechat_auth_pepper), ("wechat-phone", WX, settings.wechat_auth_pepper)]:
                expected = hmac.new(pepper.encode(), ("pilot\0" + operator["PILOT"] + "\0" + kind).encode(), hashlib.sha256).hexdigest()
                if model is expected_model and key == expected:
                    return types.SimpleNamespace(count=1 if kind == "sms" else 0,
                        expires_at=datetime.now() + timedelta(days=1))
            raise AssertionError("The real quota key was not queried")
    for name, values in {
        "app": {}, "app.core": {}, "app.models": {},
        "app.core.config": {"settings": settings}, "app.core.database": {"SessionLocal": Database},
        "app.models.sms_auth": {"SmsRateBucket": SMS}, "app.models.wechat_auth": {"WechatRateBucket": WX},
    }.items():
        module = types.ModuleType(name)
        module.__dict__.update(values)
        monkeypatch.setitem(sys.modules, name, module)
    def docker(args):
        namespace = {"__name__": "synthetic_runtime_reader"}
        import contextlib,io
        with contextlib.redirect_stdout(io.StringIO()) as output:
            exec(compile(args[-1], "exact_runtime_reader", "exec"), namespace)
        return output.getvalue().encode()
    operator["docker"] = docker
    result = operator["runtime"]("synthetic-container")
    assert result["quota"]["sms"]["used"] == 1
    assert queries == ["SET TRANSACTION READ ONLY"]
