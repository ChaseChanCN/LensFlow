"""Pure sealed-evidence gates; no network, real accounts, SMS or DB mutation."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
MODULE = ROOT / "deploy/cloud-release/phone_reconciliation.py"
spec = importlib.util.spec_from_file_location("lf_phone_reconciliation_tests", MODULE)
proof_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proof_module)

P = proof_module
PHONE_SHA = "d" * 64
DB = "lf_cr_restore_" + "a" * 16


def evidence():
    plan = {"schemaVersion": 1, "operation": "HOLDER_FIRST_PASSWORD_PREPARATION",
            "maxSMS": 1, "maxSSHConnections": 1, "maxAuthentications": 1,
            "automaticRetry": False, "rolePromotion": False, "sourceMigration": False,
            "serviceReplacement": False,
            "bindings": {"deploy/cloud-release/account_prep_helper.py": "b" * 64},
            "remote": {"params": {"userID": 5, "phoneSHA256": PHONE_SHA,
                                    "oldSource": "c" * 64, "pilotID": "roadshow-" + "e" * 16,
                                    "database": P.LIVE_DATABASE,
                                    "issuedAt": "2026-11-10T10:00:00+00:00",
                                    "expiresAt": "2026-11-10T10:20:00+00:00"}}}
    result = {"status": "HOLDER_FIRST_PASSWORD_SAVED", "connectionClosed": True, "initialized": True,
              "counts": {"status": 2, "send": 1, "initialize": 1}, "rolePromotion": False,
              "sourceMigration": False, "serviceReplacement": False, "publicPasswordLoginVerified": False,
              "at": "2026-11-10T10:02:02+00:00"}
    send = {"operation": "send", "result": {"ok": True, "data": {
        "sent": True, "delivery": "provider_accepted", "maxSMS": 1}},
        "counts": {"status": 2, "send": 1, "initialize": 0}, "at": "2026-11-10T10:01:00+00:00"}
    initialize = {"operation": "initialize", "result": {"ok": True, "data": {
        "initialized": True, "role": "client", "promoted": False, "publicLoginVerified": False}},
        "counts": {"status": 2, "send": 1, "initialize": 1}, "at": "2026-11-10T10:02:00+00:00"}
    return plan, result, send, initialize


def make_proof(values=None):
    raw = [json.dumps(value, sort_keys=True).encode() for value in values or evidence()]
    return P.build_proof(*raw, expected_plan_sha256=P.sha(raw[0]))


def snapshot():
    return {"database": DB, "revision": P.F3,
            "user": {"id": 5, "role": "client", "active": True, "bcryptValid": True,
                     "phoneSHA256": PHONE_SHA},
            "identity": {"userID": 5, "phoneSHA256": PHONE_SHA,
                         "verificationMethod": "trusted_migration", "verifiedAt": "2026-11-03T10:00:00+00:00"},
            "memberships": 0,
            "challenges": [{"id": "a" * 32, "phoneSHA256": PHONE_SHA, "purpose": "login", "state": "sent",
                            "verificationMethod": "sms", "attempts": 1,
                            "createdAt": "2026-11-10T10:00:59+00:00",
                            "expiresAt": "2026-11-10T10:05:59+00:00",
                            "consumedAt": "2026-11-10T10:01:59+00:00"}],
            "audits": [{"id": 99, "userID": 5, "action": "auth.password_initialized",
                        "entityType": "user", "entityID": 5, "payloadIsNull": True,
                        "createdAt": "2026-11-10T10:01:58+00:00"}]}


def test_real_evidence_projection_never_claims_public_login_or_changes_source():
    proof = make_proof()
    before = snapshot()
    saved = copy.deepcopy(before)
    result = P.validate_snapshot(before, proof, expected_database=DB)
    assert result["phoneProofRecovered"] and result["verificationMethodUnchanged"] and result["roleUnchanged"]
    assert result["publicPasswordLoginVerified"] is False
    assert before == saved
    assert "phone" not in result and "password_hash" not in result and "code" not in result
    assert result["challengeSHA256"] == P.sha(("a" * 32).encode())


def test_measured_subsecond_ecs_clock_ahead_is_bounded_not_dropped():
    state = snapshot()
    state["challenges"][0]["consumedAt"] = "2026-11-10T10:02:00.265202+00:00"
    state["audits"][0]["createdAt"] = "2026-11-10T10:02:00.100000+00:00"
    assert P.validate_snapshot(state, make_proof(), expected_database=DB)["phoneProofRecovered"]


@pytest.mark.parametrize("field,value", [("consumedAt", "2026-11-10T10:02:01.000001+00:00"),
                                         ("createdAt", "2026-11-10T10:01:01.000001+00:00")])
def test_cross_host_clock_allowance_never_exceeds_one_second(field, value):
    state = snapshot()
    state["challenges"][0][field] = value
    with pytest.raises(RuntimeError, match="TIME_MISMATCH"):
        P.validate_snapshot(state, make_proof(), expected_database=DB)


@pytest.mark.parametrize("index,field,value", [
    (0, "maxSMS", 2), (0, "rolePromotion", True), (0, "automaticRetry", True),
    (0, "maxSMS", True), (0, "schemaVersion", True),
    (1, "status", "PREPARATION_FAILED"), (1, "initialized", False), (1, "connectionClosed", False),
    (1, "publicPasswordLoginVerified", True), (2, "operation", "status"), (3, "operation", "send"),
])
def test_refuse_unsuccessful_or_expanded_receipts(index, field, value):
    values = list(evidence())
    values[index][field] = value
    with pytest.raises(RuntimeError):
        make_proof(values)


@pytest.mark.parametrize("change", ["mock", "unknown", "send_twice", "initialize_twice", "role_admin",
                                   "wrong_database", "too_long", "init_before_send", "no_helper"])
def test_refuse_fake_or_reordered_preparation(change):
    plan, result, send, initialize = values = evidence()
    if change == "mock":
        send["result"]["data"]["delivery"] = "mock"
    elif change == "unknown":
        send["result"] = {"ok": False, "code": "SMS_SEND_UNCERTAIN"}
    elif change == "send_twice":
        result["counts"]["send"] = 2
    elif change == "initialize_twice":
        initialize["counts"]["initialize"] = 2
    elif change == "role_admin":
        initialize["result"]["data"]["role"] = "admin"
    elif change == "wrong_database":
        plan["remote"]["params"]["database"] = "other_project"
    elif change == "too_long":
        plan["remote"]["params"]["expiresAt"] = "2026-11-10T15:00:00+00:00"
    elif change == "init_before_send":
        initialize["at"] = "2026-11-10T10:00:30+00:00"
    elif change == "no_helper":
        plan["bindings"] = {}
    with pytest.raises(RuntimeError):
        make_proof(values)


def test_raw_frozen_plan_hash_is_not_canonicalized_or_guessed():
    raw = [json.dumps(value).encode() for value in evidence()]
    with pytest.raises(RuntimeError, match="PREPARATION_PLAN_SHA_MISMATCH"):
        P.build_proof(*raw, expected_plan_sha256="f" * 64)


@pytest.mark.parametrize("index,key,value", [(1, "send", True), (1, "initialize", True),
                                           (2, "send", True), (2, "initialize", False),
                                           (3, "send", True)])
def test_boolean_cannot_masquerade_as_durable_operation_count(index, key, value):
    values = evidence()
    values[index]["counts"][key] = value
    with pytest.raises(RuntimeError):
        make_proof(values)


@pytest.mark.parametrize("section,key,value", [
    ("user", "id", 6), ("user", "role", "admin"), ("user", "active", False),
    ("user", "bcryptValid", False), ("user", "phoneSHA256", "e" * 64),
    ("identity", "userID", 6), ("identity", "phoneSHA256", "e" * 64),
    ("identity", "verificationMethod", "controlled_fixture"),
    ("identity", "verificationMethod", "pre_f3_unclassified"),
    ("identity", "verificationMethod", "sms"), ("identity", "verifiedAt", None),
])
def test_refuse_unproved_user_or_identity(section, key, value):
    state = snapshot()
    state[section][key] = value
    with pytest.raises(RuntimeError):
        P.validate_snapshot(state, make_proof(), expected_database=DB)


@pytest.mark.parametrize("field,value", [
    ("id", "not-a-uuid"), ("phoneSHA256", "e" * 64), ("purpose", "register"),
    ("state", "unknown"), ("state", "failed"), ("attempts", 2), ("attempts", True),
    ("verificationMethod", "controlled_fixture"), ("consumedAt", None),
    ("createdAt", "2026-11-10T09:59:59+00:00"),
    ("createdAt", "2026-11-10T10:00:01+00:00"),
    ("consumedAt", "2026-11-10T10:06:00+00:00"),
    ("expiresAt", "2026-11-10T10:01:58+00:00"),
])
def test_refuse_challenge_without_exact_fresh_single_consumption(field, value):
    state = snapshot()
    state["challenges"][0][field] = value
    with pytest.raises(RuntimeError):
        P.validate_snapshot(state, make_proof(), expected_database=DB)


@pytest.mark.parametrize("mutation", ["missing_challenge", "two_challenges", "no_audit", "two_audits",
                                      "old_audit", "wrong_audit_user", "audit_payload", "membership",
                                      "wrong_db", "wrong_revision", "invalid_proof_sha", "proof_extra"])
def test_refuse_ambiguous_or_stale_snapshot(mutation):
    state, proof = snapshot(), make_proof()
    if mutation == "missing_challenge":
        state["challenges"] = []
    elif mutation == "two_challenges":
        state["challenges"] *= 2
    elif mutation == "no_audit":
        state["audits"] = []
    elif mutation == "two_audits":
        state["audits"] *= 2
    elif mutation == "old_audit":
        state["audits"][0]["createdAt"] = "2026-11-10T10:01:00+00:00"
    elif mutation == "wrong_audit_user":
        state["audits"][0]["userID"] = 6
    elif mutation == "audit_payload":
        state["audits"][0]["payloadIsNull"] = False
    elif mutation == "membership":
        state["memberships"] = 1
    elif mutation == "wrong_db":
        state["database"] = P.LIVE_DATABASE
    elif mutation == "wrong_revision":
        state["revision"] = "f2b4c6d8e090"
    elif mutation == "invalid_proof_sha":
        proof["proofSHA256"] = "f" * 64
    elif mutation == "proof_extra":
        proof["role"] = "admin"
    with pytest.raises(RuntimeError):
        P.validate_snapshot(state, proof, expected_database=DB)


@pytest.mark.parametrize("candidate,valid", [
    ("$2b$12$" + "a" * 53, True), ("$2a$12$" + "/" * 53, True),
    (None, False), ("", False), ("existing-hash", False), ("$2b$99$" + "a" * 53, False),
    ("$2b$12$" + "a" * 52, False), ("$2b$12$" + "?" * 53, False),
])
def test_private_hash_format_projection(candidate, valid):
    assert bool(isinstance(candidate, str) and P.BCRYPT.fullmatch(candidate)) is valid


def test_module_does_not_implement_provenance_or_role_updates():
    source = MODULE.read_text(encoding="utf-8")
    assert ".verification_method =" not in source and ".verified_at =" not in source
    assert ".role =" not in source and ".password_hash =" not in source
    assert ".commit(" not in source
    assert "source_writes_quiesced is True" in source
