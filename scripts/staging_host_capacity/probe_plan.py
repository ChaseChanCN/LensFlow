"""Prepare a fixed native SSH plan; no connection is made by this module."""

import base64
import hashlib
import re
from datetime import UTC, datetime

from scripts.staging_ssh.native_client import FINGERPRINT, HOST, native_options
from scripts.staging_v2.common import Refused

from .readonly_program import PROGRAM

OPERATIONS = [
    "identity",
    "13_resource_samples_at_5_seconds",
    "installed_service_states",
    "bounded_process_rss_pss",
    "two_fixed_log_stat_metadata",
]


def template_sha():
    return hashlib.sha256(PROGRAM.encode()).hexdigest()


def authorize(receipt, direct_human_reference, now=None):
    if (
        not direct_human_reference
        or receipt.get("humanReference") != direct_human_reference
    ):
        raise Refused("NEW_DIRECT_HUMAN_AUTHORIZATION_REQUIRED")
    expected = {
        "phase": "S1_HOST_CAPACITY",
        "level": 1,
        "host": HOST,
        "user": "root",
        "port": 22,
        "fingerprint": FINGERPRINT,
        "maxConnections": 1,
        "connectionsUsed": 0,
        "maxRemotePrograms": 1,
        "maxPasswordInputs": 1,
        "clientLimitSeconds": 90,
        "operations": OPERATIONS,
        "programTemplateSHA256": template_sha(),
    }
    for key, value in expected.items():
        if type(receipt.get(key)) is not type(value) or receipt.get(key) != value:
            raise Refused("EXACT_NEW_CAPACITY_SCOPE_REQUIRED")
    if set(receipt) != set(expected) | {"issuedAt", "expiresAt", "humanReference"}:
        raise Refused("UNEXPECTED_SCOPE_OR_SELF_AUTHORIZATION")
    try:
        issued = datetime.fromisoformat(receipt["issuedAt"])
        expires = datetime.fromisoformat(receipt["expiresAt"])
        now = now or datetime.now(UTC)
        valid = issued.tzinfo and expires.tzinfo and issued <= now
        valid = valid and 90 <= (expires - now).total_seconds() <= 1800
    except (ValueError, KeyError, TypeError):
        valid = False
    if not valid:
        raise Refused("NEW_WINDOW_REQUIRED")


def plan(pin, nonce):
    if not re.fullmatch(r"[0-9a-f]{32}", nonce):
        raise Refused("NONCE_INVALID")
    source = PROGRAM.replace("__NONCE__", nonce)
    payload = base64.b64encode(source.encode()).decode()
    command = (
        "/usr/bin/python3 -c \"import base64;exec(base64.b64decode('"
        + payload
        + "'))\""
    )
    return native_options(pin) + ["-p", "22", "root@" + HOST, command], source


if __name__ == "__main__":
    raise SystemExit("PLAN_ONLY_NEW_DIRECT_HUMAN_AUTHORIZATION_REQUIRED")
