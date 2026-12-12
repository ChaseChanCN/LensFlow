"""Reuse the proven native console supervisor, with a new exact human receipt."""

import json
import secrets
from pathlib import Path

from scripts.staging_ssh import native_client
from scripts.staging_v2.common import ROOT, Refused, file_sha, write_new

from .probe_plan import authorize, plan, template_sha

OUT = ROOT / "docs/staging-host-capacity/evidence"


def connect(receipt, *, trusted_human_reference=None):
    authorize(receipt, trusted_human_reference)
    discovery = json.loads(
        (ROOT / "docs/staging-ssh/evidence/native-ssh-discovery.json").read_text()
    )
    pin = ROOT / ".cache/staging-ssh/approved-host-01.known_hosts"
    if file_sha(native_client.SSH) != discovery["sshExecutableSHA256"]:
        raise Refused("NATIVE_EXECUTABLE_CHANGED")
    if file_sha(Path(discovery["userConfigFile"])) != discovery["userConfigSHA256"]:
        raise Refused("CONFIRMED_CONFIGURATION_CHANGED")
    if pin.is_symlink() or not pin.is_file():
        raise Refused("PUBLIC_PIN_REQUIRED")
    fields = pin.read_text(encoding="ascii").split()
    if (
        len(fields) != 3
        or fields[:2] != [native_client.HOST, "ssh-ed25519"]
        or native_client.public_fingerprint(fields[2]) != native_client.FINGERPRINT
    ):
        raise Refused("HOST_PIN_MISMATCH")
    if (OUT / "connection-result.json").exists() or (
        OUT / "connection-start.json"
    ).exists():
        raise Refused("SINGLE_CONNECTION_ALREADY_CONSUMED")
    nonce = secrets.token_hex(16)
    args, _ = plan(pin, nonce)
    write_new(
        OUT / "connection-start.json",
        {
            "receipt": receipt,
            "humanReference": trusted_human_reference,
            "programTemplateSHA256": template_sha(),
            "connectionsUsed": 1,
            "automaticRetry": False,
            "pinSHA256": file_sha(pin),
            "nativeExecutableSHA256": file_sha(native_client.SSH),
            "credentialInCommandEnvironmentOrFile": False,
        },
    )
    # A fresh process invokes this function once. Redirect only the proven
    # supervisor's create-only evidence sink; no historical file is edited.
    original = native_client.OUT
    native_client.OUT = OUT
    try:
        return native_client.execute(
            args,
            native_client.FINGERPRINT,
            nonce,
            evidence_name="connection-result.json",
        )
    finally:
        native_client.OUT = original


if __name__ == "__main__":
    raise SystemExit(
        "NO_CLI_SELF_AUTHORIZATION; direct current human approval required"
    )
