"""Extend S1-R LEVEL 1 validation with bounded scope, never self-attested permission."""

from ..common import HOST
from ..validate_recovery_plan import READ, validate_plan
from .common import cli


def assess(data, now=None, trusted_human_reference=None):
    # The CLI intentionally cannot supply this out-of-band context through JSON.
    if not trusted_human_reference:
        return {
            "ok": False,
            "allowed": False,
            "reason": "REMOTE_AUTHORIZATION_MISSING",
            "mode": "LOCAL_PREPARATION",
            "remoteExecuted": False,
        }
    if data.get("mode") != "READ_ONLY_DIAGNOSTICS" or data.get("operation") not in READ:
        return {"ok": False, "allowed": False, "reason": "LEVEL1_UPGRADE_OR_WRITE_REFUSED"}
    grant = data.get("authorization", {})
    scope = data.get("approvedScope", {})
    if grant.get("reference") != trusted_human_reference:
        return {"ok": False, "allowed": False, "reason": "UNTRUSTED_GRANT_REFERENCE"}
    if (
        scope.get("target") != HOST
        or scope.get("connection") != "SSH_SINGLE_BOUNDED_SESSION"
        or scope.get("resources") != [data.get("resource")]
        or scope.get("categories") != [data.get("operation")]
        or scope.get("outputPolicy") != "PROJECTED_REDACTED_ONLY"
    ):
        return {"ok": False, "allowed": False, "reason": "EXPLICIT_LEVEL1_SCOPE_REQUIRED"}
    limits = [scope.get(key) for key in ("maxCommands", "commandsUsed", "commandsRequested")]
    if (
        any(type(value) is not int for value in limits)
        or not 1 <= limits[0] <= 20
        or limits[1] < 0
        or limits[2] < 1
        or limits[1] + limits[2] > limits[0]
    ):
        return {"ok": False, "allowed": False, "reason": "COMMAND_BUDGET_EXHAUSTED_OR_INVALID"}
    result = validate_plan(data, now)
    return {
        **result,
        "executionCapability": "ABSENT",
        "scope": "OFFLINE_LEVEL1_PLAN_VALIDATION_ONLY",
    }


if __name__ == "__main__":
    raise SystemExit(cli(assess))
