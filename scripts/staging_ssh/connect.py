"""Out-of-band authorized entry point. No CLI permission flags or credentials."""

import base64
import hashlib
import secrets
from pathlib import Path

from .native_client import (
    FINGERPRINT,
    HOST,
    OUT,
    SSH,
    Refused,
    authorize,
    emit,
    execute,
    file_sha,
    native_options,
)
from .readonly_program import PROGRAM


def plan(pin, nonce):
    source = PROGRAM.replace("__NONCE__", nonce)
    encoded = base64.b64encode(source.encode()).decode()
    command = (
        "/usr/bin/python3 -c \"import base64;exec(base64.b64decode('"
        + encoded
        + "'))\""
    )
    return native_options(pin) + ["-p", "22", "root@" + HOST, command], source


def connect(grant, pin_info, discovery, *, trusted_human_reference=None):
    authorize(grant, trusted_human_reference)
    if (
        grant.get("programTemplateSHA256")
        != hashlib.sha256(PROGRAM.encode()).hexdigest()
    ):
        raise Refused("APPROVED_READONLY_PROGRAM_CHANGED")
    if (OUT / "connection-result.json").exists() or (
        OUT / "connection-start.json"
    ).exists():
        raise Refused("REMOTE_SINGLE_ATTEMPT_ALREADY_CONSUMED")
    if file_sha(SSH) != discovery["sshExecutableSHA256"]:
        raise Refused("CONFIRMED_NATIVE_CLIENT_CHANGED")
    config = Path(discovery["userConfigFile"])
    if file_sha(config) != discovery["userConfigSHA256"]:
        raise Refused("USER_SSH_CONFIGURATION_CHANGED_REVIEW_REQUIRED")
    pin = Path(pin_info["file"])
    if pin_info["fingerprint"] != FINGERPRINT or file_sha(pin) != pin_info["sha256"]:
        raise Refused("CURRENT_HOST_PIN_CHANGED")
    nonce = secrets.token_hex(16)
    args, source = plan(pin, nonce)
    emit(
        "connection-start.json",
        {
            "humanReference": trusted_human_reference,
            "grant": grant,
            "client": str(SSH),
            "clientSHA256": file_sha(SSH),
            "host": HOST,
            "port": 22,
            "pinSHA256": file_sha(pin),
            "source": "ACTUAL_AUTHORIZED_NATIVE_ATTEMPT_START",
            "programSHA256": hashlib.sha256(source.encode()).hexdigest(),
            "remoteProgramCountMaximum": 1,
            "connectionsUsed": 1,
            "automaticRetry": False,
            "passwordArgumentEnvironmentOrFile": False,
        },
    )
    return execute(args, FINGERPRINT, nonce, evidence_name="connection-result.json")


if __name__ == "__main__":
    print(
        "SSH_AUTHORIZATION_REQUIRED: execution requires direct current human approval; no CLI self-authorization."
    )
    raise SystemExit(2)
