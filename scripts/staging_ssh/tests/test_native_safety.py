"""Synthetic command/receipt tests. The only live fixture is separately opt-in."""

import base64
import hashlib
from datetime import UTC, datetime, timedelta

import pytest

from scripts.staging_ssh.connect import plan
from scripts.staging_ssh.native_client import (
    FINGERPRINT,
    HOST,
    Refused,
    authorize,
    native_options,
    public_fingerprint,
)


def grant():
    now = datetime.now(UTC)
    return {
        "humanReference": "synthetic-human",
        "host": HOST,
        "port": 22,
        "user": "root",
        "fingerprint": FINGERPRINT,
        "level": 1,
        "maxConnections": 1,
        "connectionsUsed": 0,
        "maxRemotePrograms": 1,
        "operations": ["identity", "bounded_resources", "installed_service_states"],
        "issuedAt": now.isoformat(),
        "expiresAt": (now + timedelta(minutes=20)).isoformat(),
    }


def test_authority_never_comes_from_json_alone():
    with pytest.raises(Refused):
        authorize(grant(), None)
    authorize(grant(), "synthetic-human")


@pytest.mark.parametrize(
    "key,value",
    [
        ("host", "127.0.0.1"),
        ("port", 2222),
        ("user", "other"),
        ("fingerprint", "old"),
        ("connectionsUsed", 1),
        ("maxConnections", 2),
        ("maxRemotePrograms", 2),
        ("level", 3),
        ("level", True),
        ("operations", ["deploy"]),
        ("authorized", True),
        ("command", "reboot"),
        ("password", "synthetic"),
        ("expiresAt", "2026-01-01T00:00:00+00:00"),
    ],
)
def test_wrong_or_expired_scope_refused(key, value):
    data = grant()
    data[key] = value
    with pytest.raises(Refused):
        authorize(data, "synthetic-human")


def test_native_arguments_keep_security_and_user_configuration(tmp_path):
    pin = tmp_path / "public-known-hosts"
    pin.write_text("synthetic public key")
    args = native_options(pin)
    assert "-F" not in args  # Production preserves the user's actual SSH config.
    assert "StrictHostKeyChecking=yes" in args and "UpdateHostKeys=no" in args
    assert "HostKeyAlgorithms=ssh-ed25519" in args
    assert "ConnectionAttempts=1" in args and "NumberOfPasswordPrompts=1" in args
    assert "ClearAllForwardings=yes" in args and "ForwardAgent=no" in args
    assert not any("StrictHostKeyChecking=no" in x or "/dev/null" in x for x in args)


def test_remote_program_is_fixed_readonly_and_framed(tmp_path):
    pin = tmp_path / "public-known-hosts"
    pin.write_text("synthetic public key")
    nonce = "a" * 32
    args, source = plan(pin, nonce)
    assert args[-2] == "root@8.138.5.87" and args[-4:-2] == ["-p", "22"]
    assert nonce in source and "__NONCE__" not in source
    compile(source, "<owned-fixed-remote-program>", "exec")
    assert "LENSFLOW_SSH_RESULT " in source
    assert "systemctl','list-units" in source
    assert not any(
        word in source
        for word in [
            "systemctl restart",
            "sshd_config",
            "docker",
            "curl",
            "mysql --",
            "write_text",
        ]
    )
    assert "minimumDeploymentAvailableMiB" in source and "832" in source


def test_public_host_fingerprint_does_not_read_private_key():
    raw = b"synthetic public host key wire bytes"
    encoded = base64.b64encode(raw).decode()
    assert public_fingerprint(encoded) == "SHA256:" + base64.b64encode(
        hashlib.sha256(raw).digest()
    ).decode().rstrip("=")
