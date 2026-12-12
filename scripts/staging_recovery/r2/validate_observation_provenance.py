"""Validate timestamps and coverage without promoting JSON to trusted live evidence."""

from datetime import datetime, timezone

from ..common import HOST, Refused
from .common import cli, instant

SOURCES = {"CONSOLE_EXPORT", "SSH_BOUNDED_READONLY", "HISTORICAL_FROZEN_S1", "SYNTHETIC"}
KINDS = {"host", "services", "ssh", "docker", "postgres", "version", "log", "console"}


def validate(record, now=None):
    now = now or datetime.now(timezone.utc)
    if record.get("kind") not in KINDS:
        return {"ok": False, "status": "UNKNOWN_OBSERVATION_KIND"}
    if record.get("execution") != "EXECUTED":
        return {
            "ok": False,
            "status": "NOT_EXECUTED_REMOTE_FROZEN",
            "currentObservationVerified": False,
        }
    info = record.get("provenance", {})
    if not isinstance(info, dict) or info.get("source") not in SOURCES:
        return {"ok": False, "status": "OBSERVATION_SOURCE_REQUIRED"}
    if info.get("host") != HOST:
        return {"ok": False, "status": "UNEXPECTED_OBSERVATION_HOST"}
    try:
        collected, start, end = (
            instant(info.get(key)) for key in ("collectedAt", "windowStart", "windowEnd")
        )
    except Refused as exc:
        return {"ok": False, "status": str(exc)}
    if not start <= end <= collected or (collected - now).total_seconds() > 5:
        return {"ok": False, "status": "INCONSISTENT_OBSERVATION_WINDOW"}
    if (
        type(info.get("exitCode")) is not int
        or info["exitCode"] != 0
        or info.get("unit") not in {"MiB", "percent", "count", "mixed", "status"}
        or type(info.get("historicalCurve")) is not bool
        or type(info.get("missingWindow")) is not bool
    ):
        return {"ok": False, "status": "PROVENANCE_FIELDS_OR_SUCCESS_EXIT_REQUIRED"}
    historical = info["source"] == "HISTORICAL_FROZEN_S1"
    stale = (now - collected).total_seconds() > 300
    if stale and not historical:
        return {"ok": False, "status": "STALE_OBSERVATION"}
    return {
        "ok": True,
        "status": "HISTORICAL_OBSERVATION_ONLY" if historical else "VALID_LOCAL_OBSERVATION_INPUT",
        "source": info["source"],
        "collectedAt": collected.isoformat(),
        "windowStart": start.isoformat(),
        "windowEnd": end.isoformat(),
        "unit": info["unit"],
        "historicalCurve": info["historicalCurve"],
        "missingWindow": info["missingWindow"],
        "currentObservationVerified": False,
        "humanAuthorizationProven": False,
        "usableAsFreshMeasurement": not historical
        and not stale
        and info["source"] in {"CONSOLE_EXPORT", "SSH_BOUNDED_READONLY"},
        "scope": "LOCAL_INPUT_VALIDATION_ONLY",
    }


if __name__ == "__main__":
    raise SystemExit(cli(validate))
