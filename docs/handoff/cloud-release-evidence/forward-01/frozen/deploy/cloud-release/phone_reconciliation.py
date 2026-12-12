"""Recover evidence of a real f2 OTP without rewriting verification sources.

This operator is deliberately outside the product API/image source. Importing it
performs no I/O. The release driver must bind its SHA, the holder-preparation
evidence and the exact restore/live DB in a fresh execution plan.

f3 already marks historical PhoneIdentity rows ``trusted_migration`` and old
SmsChallenge rows ``sms``. Those backfills alone are NOT real-phone evidence.
This module requires the independently sealed successful real-provider helper
receipt AND the one consumed challenge/password audit in the target DB. It
records an evidence-only audit; it never changes either verification_method,
verified_at, password, identity binding, role or business data.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Any

F3 = "f3c4a7b9d10e"
LIVE_DATABASE = "lensflow_s1_de6826c95049bd23_app"
ACTION = "operator.real_phone_proof_recovered"
SHA = re.compile(r"[a-f0-9]{64}")
BCRYPT = re.compile(r"\$2[aby]\$(?:0[4-9]|[12][0-9]|3[01])\$[./A-Za-z0-9]{53}")


def require(value: Any, code: str) -> None:
    if not value:
        raise RuntimeError(code)


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()


def sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def exact_integer(value: Any, expected: int) -> bool:
    return type(value) is int and value == expected


def utc(value: str) -> datetime:
    require(isinstance(value, str), "PROOF_TIMESTAMP_REQUIRED")
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        raise RuntimeError("PROOF_TIMESTAMP_INVALID") from None
    require(stamp.tzinfo is not None and stamp.utcoffset() == timedelta(0), "PROOF_UTC_REQUIRED")
    return stamp.astimezone(UTC)


def stamp(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat()


def build_proof(
    plan_bytes: bytes,
    result_bytes: bytes,
    send_bytes: bytes,
    initialize_bytes: bytes,
    *,
    expected_plan_sha256: str,
) -> dict[str, Any]:
    """Seal nonsecret projections of independently retained preparation receipts.

    This is a provenance envelope, not a cryptographic platform attestation.
    The caller independently checks the frozen helper/SSH execution ledger.
    Raw files remain retained; only their SHA and bounded metadata travel onward.
    """
    require(SHA.fullmatch(expected_plan_sha256 or "") and sha(plan_bytes) == expected_plan_sha256,
            "PREPARATION_PLAN_SHA_MISMATCH")
    try:
        plan, result, send, initialize = [json.loads(raw) for raw in
                                          (plan_bytes, result_bytes, send_bytes, initialize_bytes)]
    except (ValueError, TypeError):
        raise RuntimeError("PREPARATION_EVIDENCE_INVALID") from None
    require(exact_integer(plan.get("schemaVersion"), 1) and plan.get("operation") == "HOLDER_FIRST_PASSWORD_PREPARATION"
            and all(exact_integer(plan.get(k), 1) for k in ("maxSMS", "maxSSHConnections", "maxAuthentications"))
            and plan.get("automaticRetry") is False
            and all(plan.get(k) is False for k in ("rolePromotion", "sourceMigration", "serviceReplacement")),
            "PREPARATION_BOUNDARY_INVALID")
    require(result.get("status") == "HOLDER_FIRST_PASSWORD_SAVED" and result.get("connectionClosed") is True
            and result.get("initialized") is True
            and all(exact_integer(result.get("counts", {}).get(k), 1) for k in ("send", "initialize"))
            and all(result.get(k) is False for k in
                    ("rolePromotion", "sourceMigration", "serviceReplacement", "publicPasswordLoginVerified")),
            "HOLDER_PREPARATION_NOT_SUCCESSFUL")
    require(send.get("operation") == "send" and send.get("result") == {
        "ok": True, "data": {"sent": True, "delivery": "provider_accepted", "maxSMS": 1}
    } and exact_integer(send.get("counts", {}).get("send"), 1)
        and exact_integer(send.get("counts", {}).get("initialize"), 0)
        and exact_integer(send.get("result", {}).get("data", {}).get("maxSMS"), 1),
        "REAL_PROVIDER_SEND_RECEIPT_REQUIRED")
    require(initialize.get("operation") == "initialize" and initialize.get("result") == {
        "ok": True, "data": {"initialized": True, "role": "client", "promoted": False,
                              "publicLoginVerified": False}
    } and all(exact_integer(initialize.get("counts", {}).get(k), 1) for k in ("send", "initialize")),
        "HOLDER_INITIALIZATION_RECEIPT_REQUIRED")
    params = plan.get("remote", {}).get("params", {})
    require(type(params.get("userID")) is int and 0 < params["userID"] <= 2**31 - 1
            and SHA.fullmatch(params.get("phoneSHA256", ""))
            and SHA.fullmatch(params.get("oldSource", ""))
            and re.fullmatch(r"roadshow-[a-f0-9]{16}", params.get("pilotID", ""))
            and params.get("database") == LIVE_DATABASE,
            "PREPARATION_SUBJECT_INVALID")
    start, end, sent_at, initialized_at, completed_at = [utc(value) for value in
        (params["issuedAt"], params["expiresAt"], send["at"], initialize["at"], result["at"])]
    require(timedelta(0) < end - start <= timedelta(minutes=20)
            and start <= sent_at < initialized_at < end
            and initialized_at <= completed_at <= initialized_at + timedelta(seconds=30),
            "PREPARATION_TIME_SEQUENCE_INVALID")
    bindings = plan.get("bindings", {})
    helper_sha = bindings.get("deploy/cloud-release/account_prep_helper.py", "")
    require(SHA.fullmatch(helper_sha), "FROZEN_HELPER_SHA_REQUIRED")
    proof = {"schemaVersion": 1, "userID": params["userID"], "phoneSHA256": params["phoneSHA256"],
             "oldSourceSHA256": params["oldSource"], "helperSHA256": helper_sha,
             "pilotID": params["pilotID"], "issuedAt": params["issuedAt"], "expiresAt": params["expiresAt"],
             "sentAt": send["at"], "initializedAt": initialize["at"], "completedAt": result["at"],
             "preparationPlanSHA256": expected_plan_sha256, "resultSHA256": sha(result_bytes),
             "sendReceiptSHA256": sha(send_bytes), "initializeReceiptSHA256": sha(initialize_bytes)}
    return {**proof, "proofSHA256": sha(canonical(proof))}


def validate_proof(proof: dict[str, Any]) -> None:
    fields = {"schemaVersion", "userID", "phoneSHA256", "oldSourceSHA256", "helperSHA256", "pilotID",
              "issuedAt", "expiresAt", "sentAt", "initializedAt", "completedAt", "preparationPlanSHA256",
              "resultSHA256", "sendReceiptSHA256", "initializeReceiptSHA256", "proofSHA256"}
    require(isinstance(proof, dict) and set(proof) == fields and exact_integer(proof.get("schemaVersion"), 1),
            "PROOF_ENVELOPE_INVALID")
    require(all(SHA.fullmatch(proof.get(k, "")) for k in fields if k.endswith("SHA256")), "PROOF_SHA_INVALID")
    require(proof["proofSHA256"] == sha(canonical({k: v for k, v in proof.items() if k != "proofSHA256"})),
            "PROOF_ENVELOPE_SHA_MISMATCH")
    require(type(proof["userID"]) is int and 0 < proof["userID"] <= 2**31 - 1
            and re.fullmatch(r"roadshow-[a-f0-9]{16}", proof["pilotID"]), "PROOF_SUBJECT_INVALID")
    start, end, sent, initialized, completed = [utc(proof[k]) for k in
        ("issuedAt", "expiresAt", "sentAt", "initializedAt", "completedAt")]
    require(timedelta(0) < end - start <= timedelta(minutes=20)
            and start <= sent < initialized < end
            and initialized <= completed <= initialized + timedelta(seconds=30), "PROOF_TIME_INVALID")


def validate_snapshot(snapshot: dict[str, Any], proof: dict[str, Any], *, expected_database: str) -> dict[str, Any]:
    """Pure gate. No plaintext phone/hash/OTP may be included in this snapshot."""
    validate_proof(proof)
    require(expected_database == LIVE_DATABASE or re.fullmatch(r"lf_cr_restore_[a-f0-9]{16}", expected_database),
            "RECONCILIATION_DATABASE_NOT_ALLOWED")
    require(snapshot.get("database") == expected_database and snapshot.get("revision") == F3,
            "RECONCILIATION_TARGET_CHANGED")
    user, identity = snapshot.get("user", {}), snapshot.get("identity", {})
    require(user.get("id") == proof["userID"] and user.get("role") == "client"
            and user.get("active") is True and user.get("bcryptValid") is True
            and user.get("phoneSHA256") == proof["phoneSHA256"]
            and exact_integer(snapshot.get("memberships"), 0),
            "RECONCILIATION_ACCOUNT_CHANGED")
    require(identity.get("userID") == proof["userID"]
            and identity.get("phoneSHA256") == proof["phoneSHA256"]
            and identity.get("verificationMethod") == "trusted_migration"
            and identity.get("verifiedAt") is not None,
            "RECONCILIATION_IDENTITY_CHANGED")
    challenges, audits = snapshot.get("challenges"), snapshot.get("audits")
    require(isinstance(challenges, list) and len(challenges) == 1, "EXACT_ONE_PREPARATION_CHALLENGE_REQUIRED")
    challenge = challenges[0]
    require(re.fullmatch(r"[a-f0-9]{32}", challenge.get("id", ""))
            and challenge.get("phoneSHA256") == proof["phoneSHA256"]
            and challenge.get("purpose") == "login" and challenge.get("state") == "sent"
            and challenge.get("verificationMethod") == "sms"
            and type(challenge.get("attempts")) is int and challenge["attempts"] == 1,
            "REAL_CONSUMED_LOGIN_CHALLENGE_REQUIRED")
    start, end, sent_at, initialized_at = [utc(proof[k]) for k in
                                          ("issuedAt", "expiresAt", "sentAt", "initializedAt")]
    created, expires, consumed, verified = [utc(challenge[k]) for k in
        ("createdAt", "expiresAt", "consumedAt")] + [utc(identity["verifiedAt"])]
    # Measured copy-time-diag-01: the ECS consumption timestamp is0.265202s
    # ahead of the Windows completion receipt. Only cross-host receipt ordering
    # gets a fixed1s allowance; DB-internal expiry/freshness/order remain strict.
    clock_skew = timedelta(seconds=1)
    require(verified <= created and start <= created <= sent_at + clock_skew
            and sent_at - created <= timedelta(seconds=30)
            and created <= consumed < min(end, expires)
            and consumed - created <= timedelta(minutes=5)
            and -clock_skew <= initialized_at - consumed <= timedelta(seconds=30),
            "PREPARATION_CHALLENGE_TIME_MISMATCH")
    require(isinstance(audits, list) and len(audits) == 1, "EXACT_ONE_PASSWORD_AUDIT_REQUIRED")
    audit = audits[0]
    require(type(audit.get("id")) is int and audit["id"] > 0 and audit.get("userID") == proof["userID"]
            and audit.get("action") == "auth.password_initialized" and audit.get("entityType") == "user"
            and audit.get("entityID") == proof["userID"] and audit.get("payloadIsNull") is True,
            "PASSWORD_INITIALIZATION_AUDIT_MISMATCH")
    audited = utc(audit["createdAt"])
    require(start <= audited < end and abs((audited - consumed).total_seconds()) <= 10
            and audited <= initialized_at + clock_skew, "PASSWORD_AUDIT_TIME_MISMATCH")
    return {"userID": proof["userID"], "phoneProofRecovered": True,
            "proofSHA256": proof["proofSHA256"], "challengeSHA256": sha(challenge["id"].encode()),
            "passwordAuditID": audit["id"], "verificationMethodUnchanged": True,
            "roleUnchanged": True, "publicPasswordLoginVerified": False}


def capture_snapshot(db: Any, proof: dict[str, Any]) -> dict[str, Any]:
    """Private target-process projection. Never return ORM objects or hashes."""
    from app.models.audit import AuditLog
    from app.models.company import CompanyMembership
    from app.models.sms_auth import PhoneIdentity, SmsChallenge
    from app.models.user import User
    from sqlalchemy import text

    start = utc(proof["issuedAt"]).replace(tzinfo=None)
    end = utc(proof["expiresAt"]).replace(tzinfo=None)
    identity = db.query(PhoneIdentity).filter_by(user_id=proof["userID"]).one_or_none()
    user = db.get(User, proof["userID"], populate_existing=True)
    if identity is None or user is None:
        raise RuntimeError("RECONCILIATION_IDENTITY_MISSING")
    phone_sha = sha(identity.phone.encode())
    challenges = db.query(SmsChallenge).filter(SmsChallenge.phone == identity.phone,
                   SmsChallenge.created_at >= start, SmsChallenge.created_at < end).all()
    audits = db.query(AuditLog).filter(AuditLog.user_id == user.id,
                 AuditLog.action == "auth.password_initialized", AuditLog.created_at >= start,
                 AuditLog.created_at < end).all()
    return {"database": db.execute(text("SELECT current_database()")).scalar_one(),
            "revision": db.execute(text("SELECT version_num FROM alembic_version")).scalar_one(),
            "user": {"id": user.id, "role": user.role, "active": user.is_active,
                     "bcryptValid": bool(isinstance(user.password_hash, str) and BCRYPT.fullmatch(user.password_hash)),
                     "phoneSHA256": sha((user.phone or "").encode())},
            "identity": {"userID": identity.user_id, "phoneSHA256": phone_sha,
                         "verificationMethod": identity.verification_method, "verifiedAt": stamp(identity.verified_at)},
            "memberships": db.query(CompanyMembership).filter_by(user_id=user.id).count(),
            "challenges": [{"id": c.id, "phoneSHA256": sha(c.phone.encode()), "purpose": c.purpose,
                            "state": c.state, "verificationMethod": c.verification_method,
                            "attempts": c.attempts, "createdAt": stamp(c.created_at),
                            "expiresAt": stamp(c.expires_at), "consumedAt": stamp(c.consumed_at)} for c in challenges],
            "audits": [{"id": a.id, "userID": a.user_id, "action": a.action,
                        "entityType": a.entity_type, "entityID": a.entity_id,
                        "payloadIsNull": a.payload is None, "createdAt": stamp(a.created_at)} for a in audits]}


def validate_and_record(db: Any, proof: dict[str, Any], *, expected_database: str,
                        source_writes_quiesced: bool = False) -> dict[str, Any]:
    """Record evidence only, leaving commit/role promotion to the approved caller.

    For the source DB, caller must have independently stopped the exact old API;
    this flag is not itself proof of quiescence. Do not pass it from an HTTP body.
    The caller can then call the SHA-verified existing create_admin.provision_admin
    in the SAME transaction; its commit includes this audit. No alternative admin
    creation or role assignment is implemented here. On any failure rollback.
    """
    from app.models.audit import AuditLog
    from app.models.sms_auth import SmsChallenge
    from app.models.user import User
    from sqlalchemy import text

    validate_proof(proof)
    require(db.bind.dialect.name == "postgresql", "REAL_POSTGRES_REQUIRED")
    require(expected_database == LIVE_DATABASE or re.fullmatch(r"lf_cr_restore_[a-f0-9]{16}", expected_database),
            "RECONCILIATION_DATABASE_NOT_ALLOWED")
    require(expected_database != LIVE_DATABASE or source_writes_quiesced is True,
            "OLD_API_QUIESCENCE_REQUIRED")
    db.execute(text("SET LOCAL statement_timeout='5s'"))
    db.execute(text("SET LOCAL lock_timeout='3s'"))
    require(db.execute(text("SELECT current_database()")).scalar_one() == expected_database,
            "RECONCILIATION_TARGET_CHANGED")
    require(db.execute(text("SELECT pg_try_advisory_xact_lock(hashtextextended('lensflow-cloud-phone-proof',0))"))
            .scalar_one() is True, "PHONE_PROOF_OPERATOR_BUSY")
    before = capture_snapshot(db, proof)
    decision = validate_snapshot(before, proof, expected_database=expected_database)
    # Existing OTP flows lock challenge before User. Preserve that order even in
    # an explicitly quiesced source/copy, then re-read every gate after locking.
    db.query(SmsChallenge).filter_by(id=before["challenges"][0]["id"]).with_for_update().one()
    db.query(User).filter_by(id=proof["userID"]).with_for_update().one()
    db.expire_all()
    after = capture_snapshot(db, proof)
    require(before == after, "PHONE_PROOF_CHANGED_DURING_LOCKING")
    decision = validate_snapshot(after, proof, expected_database=expected_database)
    payload = canonical({"proofSHA256": proof["proofSHA256"],
                         "preparationPlanSHA256": proof["preparationPlanSHA256"],
                         "resultSHA256": proof["resultSHA256"],
                         "challengeSHA256": decision["challengeSHA256"],
                         "passwordAuditID": decision["passwordAuditID"],
                         "source": "holder_real_aliyun_f2_password_initialization"}).decode()
    require(not db.query(AuditLog.id).filter_by(user_id=proof["userID"], action=ACTION, payload=payload).first(),
            "PHONE_PROOF_ALREADY_RECORDED")
    db.add(AuditLog(user_id=proof["userID"], action=ACTION, entity_type="user",
                    entity_id=proof["userID"], payload=payload))
    db.flush()
    return decision
