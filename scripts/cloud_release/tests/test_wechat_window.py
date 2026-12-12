"""Local-only approval, framing and fixed-release boundary tests."""

import copy
import json
from datetime import UTC, datetime, timedelta

import pytest

from scripts.cloud_release import wechat_window as window


@pytest.fixture
def frozen(tmp_path, monkeypatch):
    out = tmp_path / "isolated-window-evidence"
    out.mkdir()
    scope = tmp_path / "scope.md"
    scope.write_text("local isolated test scope", encoding="utf-8")
    monkeypatch.setattr(window, "OUT", out)
    monkeypatch.setattr(window, "SCOPE", scope)
    plan = {"scopeSHA256": window.common.digest(scope), "remote": {"nonce": "abcdef0123456789"},
            "permissions": {"newSMS": 0, "wechatPhoneExchanges": 1}}
    window.common.write_new(out / "plan.json", plan)
    now = datetime(2026, 11, 13, 4, tzinfo=UTC)
    grant = {"approved": True, "planSHA256": window.common.digest(out / "plan.json"),
             "scopeSHA256": plan["scopeSHA256"], "issuedAt": now.isoformat(),
             "expiresAt": (now + timedelta(hours=4)).isoformat(), "humanReference": "fresh explicit test authorization",
             "maxSSHConnections": 1, "maxAuthentications": 1, "automaticRetry": False,
             "freeWechatPhoneQuotaConfirmed": True, "permissions": plan["permissions"]}
    return plan, grant, now


def test_grant_binds_reviewed_four_hour_window(frozen):
    plan, grant, now = frozen
    remote = window.validate_grant(grant, plan, now=now)
    assert remote["issuedAt"] == grant["issuedAt"]
    assert remote["expiresAt"] == grant["expiresAt"]


@pytest.mark.parametrize("key,value", [
    ("approved", False), ("planSHA256", "0" * 64), ("scopeSHA256", "0" * 64),
    ("maxSSHConnections", 2), ("maxSSHConnections", True), ("maxAuthentications", 2),
    ("automaticRetry", True), ("freeWechatPhoneQuotaConfirmed", False),
    ("permissions", {"newSMS": 1, "wechatPhoneExchanges": 1}),
    ("humanReference", "CURRENT_AUTHORIZATION_REQUIRED"),
])
def test_rejects_unapproved_or_widened_grant(frozen, key, value):
    plan, original, now = frozen
    grant = copy.deepcopy(original)
    grant[key] = value
    with pytest.raises(RuntimeError):
        window.validate_grant(grant, plan, now=now)


def test_expiry_and_insufficient_execution_time_rejected(frozen):
    plan, grant, now = frozen
    for offset in (timedelta(hours=4), timedelta(hours=4) - timedelta(minutes=10)):
        with pytest.raises(RuntimeError, match="FRESH_FOUR_HOUR_WINDOW"):
            window.validate_grant(grant, plan, now=now + offset)
    grant["expiresAt"] = (now + timedelta(hours=4, seconds=1)).isoformat()
    with pytest.raises(RuntimeError):
        window.validate_grant(grant, plan, now=now)


def test_never_accepts_naive_or_non_utc_window(frozen):
    plan, grant, now = frozen
    for bad in ("2026-11-13T04:00:00", "2026-11-13T12:00:00+08:00"):
        grant["issuedAt"] = bad
        with pytest.raises(RuntimeError, match="ABSOLUTE_UTC"):
            window.validate_grant(grant, plan, now=now)


def test_result_frame_requires_exact_nonce_and_one_frame():
    valid = window.PREFIX + json.dumps({"nonce": "abc", "status": "WECHAT_ONLY_WINDOW_VERIFIED"}).encode()
    assert window.parse_output(valid, "abc")["status"] == "WECHAT_ONLY_WINDOW_VERIFIED"
    for raw, nonce in ((valid, "wrong"), (valid + b"\n" + valid, "abc"), (b"", "abc")):
        with pytest.raises(RuntimeError):
            window.parse_output(raw, nonce)


def test_success_text_cannot_override_failed_remote_exit():
    raw = window.PREFIX + json.dumps({"nonce": "abc", "status": "WECHAT_ONLY_WINDOW_VERIFIED"}).encode()
    for code in (1, 2, -1, True):
        with pytest.raises(RuntimeError, match="REMOTE_PROCESS_FAILED"):
            window.parse_output(raw, "abc", code)


@pytest.mark.parametrize("field", ["environment", "password", "openid", "access_token", "phones"])
def test_result_rejects_private_fields_before_persistence(field):
    raw = window.PREFIX + json.dumps({"nonce": "abc", "result": {field: "private"}}).encode()
    with pytest.raises(RuntimeError, match="PRIVATE_DATA"):
        window.parse_output(raw, "abc")


def test_release_basis_has_seven_layers_without_reusing_old_grant():
    value = window.base_remote()
    assert value["currentAPI"] == window.CURRENT_API
    assert len(value["composeLayers"]) == 7
    assert value["composeLayers"][-1] == {"path": window.DELTA, "sha256": window.DELTA_SHA}
    assert value["hostGuard"]["imageIDs"]["api"] == window.IMAGE
    assert "issuedAt" not in value and "expiresAt" not in value


def test_program_source_and_small_bootstrap_compile_without_running():
    data = window.program({"nonce": "local-test"})
    assert len(data) < 256 * 1024
    assert len(window.cutover.bootstrap(data)) < 32700
    assert b"WINDOW.main(" in data
