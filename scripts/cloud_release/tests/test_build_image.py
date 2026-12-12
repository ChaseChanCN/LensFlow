"""Transport/guard tests use local fakes only; no remote Docker success claim."""

import base64
import importlib.util
import io
import json
import tarfile
import zlib
from types import SimpleNamespace

import pytest

from scripts.cloud_release import build_image as client

spec = importlib.util.spec_from_file_location("cloud_remote_build", client.PROGRAM)
remote = importlib.util.module_from_spec(spec)
spec.loader.exec_module(remote)


def test_remote_command_is_fixed_source_and_small_enough():
    command = client.command({"remote": {"scope": "public-test-input"}}, "initialize")
    payload = command.split("b64decode('", 1)[1].split("'", 1)[0]
    source = zlib.decompress(base64.b64decode(payload)).decode()
    compile(source, "frozen-test", "exec")
    assert "main({'scope': 'public-test-input'},'initialize')" in source
    assert len(command) < 32700


@pytest.mark.parametrize(
    "name,kind",
    [
        ("../escape", tarfile.REGTYPE),
        ("/etc/shadow", tarfile.REGTYPE),
        ("backend/.env", tarfile.REGTYPE),
        ("C:/escape", tarfile.REGTYPE),
        ("backend\\escape", tarfile.REGTYPE),
        ("backend/link", tarfile.SYMTYPE),
        ("backend/hard", tarfile.LNKTYPE),
    ],
)
def test_unsafe_context_members_are_rejected(name, kind):
    item = tarfile.TarInfo(name)
    item.type, item.size = kind, 3
    with pytest.raises(RuntimeError, match="CONTEXT_UNSAFE_MEMBER"):
        remote.validate_member(item, {"bytes": 3})


def test_size_mismatch_and_fixed_target_change_fail_closed():
    item = tarfile.TarInfo("backend/app/main.py")
    item.size = 3
    with pytest.raises(RuntimeError):
        remote.validate_member(item, {"bytes": 4})
    with pytest.raises(RuntimeError, match="FIXED_TARGET_CHANGED"):
        remote.host_guard({"host": "somewhere-else", "engineID": "unknown"})


def test_only_the_source_manifest_public_example_config_is_allowed():
    item = tarfile.TarInfo('deploy/staging-v2/.env.example')
    item.size = 3
    assert str(remote.validate_member(item, {'bytes':3})) == item.name
    for name in ('backend/.env.example','deploy/staging-v2/.env','deploy/staging-v2/.env.private'):
        item = tarfile.TarInfo(name)
        item.size = 3
        with pytest.raises(RuntimeError,match='CONTEXT_UNSAFE_MEMBER'):
            remote.validate_member(item,{'bytes':3})


def test_upload_is_write_and_exclusive_without_overwriting(tmp_path):
    source = tmp_path / "context.tar"
    source.write_bytes(b"reviewed-context")
    captured = io.BytesIO()

    class Handle:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def set_pipelined(self, value):
            assert value is False

        def write(self, block):
            captured.write(block)

    class SFTP:
        def open(self, name, mode):
            assert name == "/owned/new/context.tar" and mode == "wx"
            return Handle()

        def chmod(self, name, mode):
            assert mode == 0o600

    client.upload_new(SFTP(), source, "/owned/new/context.tar")
    assert captured.getvalue() == source.read_bytes()


@pytest.mark.parametrize(
    "extra",
    [
        {"databaseTouched": True},
        {"servicesReplaced": True},
        {"Env": ["private"]},
        {"reason": "password should never be preserved"},
        {"sourceSHA256": "not-sha"},
    ],
)
def test_unexpected_remote_fields_or_scope_are_rejected(extra):
    result = {
        "status": "NOT_VERIFIED",
        "servicesReplaced": False,
        "databaseTouched": False,
        **extra,
    }
    with pytest.raises(RuntimeError):
        client.parse(client.PREFIX + json.dumps(result).encode())


@pytest.mark.parametrize("failure", ["pin", "authentication"])
def test_failed_connection_closes_once_consumes_budget_and_never_retries(
    tmp_path, monkeypatch, failure
):
    import paramiko

    out = tmp_path / "evidence"
    out.mkdir()
    (out / "plan.json").write_text("{}")
    (out / "grant.json").write_text("{}")
    events = []
    sock = SimpleNamespace(close=lambda: events.append("socket-close"))
    monkeypatch.setattr(client, "load_bound", lambda _out: ({"remote": {}}, tmp_path))
    monkeypatch.setattr(client.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(client.getpass, "getpass", lambda _: "not-a-real-password")
    monkeypatch.setattr(client.socket, "create_connection", lambda *_a, **_k: sock)

    class Transport:
        def __init__(self, _sock):
            events.append("connect")

        def get_security_options(self):
            return SimpleNamespace(key_types=None)

        def start_client(self, **_):
            events.append("handshake")

        def get_remote_server_key(self):
            return object()

        def auth_password(self, user, password, **kw):
            events.append("authenticate")
            assert user == "root" and kw == {"fallback": False}
            raise paramiko.AuthenticationException("private provider message")

        def close(self):
            events.append("transport-close")

    def pin(_):
        events.append("pin")
        if failure == "pin":
            raise RuntimeError("PINNED_HOST_KEY_MISMATCH")

    monkeypatch.setattr(paramiko, "Transport", Transport)
    monkeypatch.setattr(client, "pinned_key", pin)
    assert client.execute(out) == 2
    assert events.count("connect") == 1 and events.count("authenticate") == (
        failure == "authentication"
    )
    assert events.index("pin") > events.index("handshake")
    assert "transport-close" in events and "socket-close" in events
    assert (out / "connection-start.json").is_file()
    receipt = json.loads((out / "result.json").read_text())
    assert receipt["connectionClosed"] and "private provider message" not in json.dumps(
        receipt
    )
    with pytest.raises(RuntimeError, match="CONSUMED_BUILD_CONNECTION_NO_RETRY"):
        client.execute(out)
