"""Pure/helper checks only: no SSH, no remote command, no database connection."""

import ast
import base64
import hashlib
import json
import re
import stat
import subprocess
from pathlib import Path
from types import CodeType, FunctionType, SimpleNamespace

import pytest

from scripts.staging_deploy_v3.diagnostic_program import PROGRAM
from scripts.staging_deploy_v3.native_preflight import native_arguments


def extract(name, globals=None):
    context = {"re": re, **(globals or {})}
    definition = next(
        x
        for x in ast.parse(PROGRAM).body
        if isinstance(x, ast.FunctionDef) and x.name == name
    )
    module = compile(
        ast.Module(body=[definition], type_ignores=[]),
        "fixed_diagnostic_helper",
        "exec",
    )
    code = next(x for x in module.co_consts if isinstance(x, CodeType))
    return FunctionType(code, context, name)


@pytest.mark.parametrize(
    "text,vendor,version",
    [
        (
            "mysql  Ver 14.14 Distrib 5.7.44, for Linux (x86_64)",
            "OracleMySQL",
            "5.7.44",
        ),
        (
            "mysql  Ver 8.0.40 for Linux on x86_64 (MySQL Community Server)",
            "OracleMySQL",
            "8.0.40",
        ),
        (
            "mysql  Ver 8.4.0 for Linux on x86_64 (MySQL Community Server)",
            "OracleMySQL",
            "8.4.0",
        ),
        ("mysql Ver 15.1 Distrib 10.11.13-MariaDB, for Linux", "MariaDB", "10.11.13"),
        ("unrecognized client", "UNRECOGNIZED", None),
    ],
)
def test_vendor_and_version_are_classified_without_exporting_client_output(
    text, vendor, version
):
    assert extract("client_identity")(text) == {"vendor": vendor, "version": version}


@pytest.mark.parametrize(
    "identity,help_text,expected",
    [
        (
            {"vendor": "OracleMySQL", "version": "5.7.44"},
            "--no-defaults",
            ["--no-defaults"],
        ),
        (
            {"vendor": "OracleMySQL", "version": "8.0.40"},
            "--no-defaults",
            ["--no-defaults"],
        ),
        (
            {"vendor": "OracleMySQL", "version": "8.4.0"},
            "--no-defaults --no-login-paths",
            ["--no-defaults", "--no-login-paths"],
        ),
        ({"vendor": "OracleMySQL", "version": "8.4.0"}, "--no-defaults", None),
        ({"vendor": "OracleMySQL", "version": "5.6.0"}, "--no-defaults", None),
        (
            {"vendor": "MariaDB", "version": "10.11.13"},
            "--no-defaults",
            ["--no-defaults"],
        ),
        ({"vendor": "UNRECOGNIZED", "version": "8.0.40"}, "--no-defaults", None),
        (
            {"vendor": "OracleMySQL", "version": "8.0.40"},
            "help without safe option",
            None,
        ),
    ],
)
def test_safety_policy_is_selected_before_any_query_and_never_guesses(
    identity, help_text, expected
):
    value = extract("safe_mysql_options")(identity, help_text)
    assert (value["options"] if value else None) == expected


@pytest.mark.parametrize(
    "message,category,number",
    [
        (
            "ERROR 1045 (28000): Access denied for user secret-user using password secret",
            "AUTHENTICATION_DENIED",
            1045,
        ),
        (
            "ERROR 2002 (HY000): Cannot connect /private-path/socket",
            "SOCKET_CONNECTION_FAILED",
            2002,
        ),
        (
            "mysql: unknown variable 'no-login-paths' credential-secret",
            "CLIENT_OPTION_UNSUPPORTED",
            None,
        ),
    ],
)
def test_mysql_errors_export_only_numeric_or_enumerated_classification(
    message, category, number
):
    result = extract("mysql_error")(message)
    assert result["category"] == category and result["errorNumber"] == number
    encoded = json.dumps(result)
    assert "secret" not in encoded and "private-path" not in encoded


def test_minimal_env_does_not_inherit_authentication_and_sql_is_one_static_site():
    tree = ast.parse(PROGRAM)
    assignment = next(
        x
        for x in tree.body
        if isinstance(x, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "ENV" for t in x.targets)
    )
    env = ast.literal_eval(assignment.value)
    assert env["HOME"] == "/nonexistent" and env["MYSQL_TEST_LOGIN_FILE"] == "/dev/null"
    assert all(
        x not in env for x in ["MYSQL_PWD", "MYSQL_HOST", "MYSQL_HOME", "MARIADB_HOME"]
    )
    assert PROGRAM.count("--execute=SELECT 1, VERSION()") == 1
    assert "--print-defaults" not in PROGRAM and "--password" not in PROGRAM


def test_mysql_option_failure_never_falls_back_or_queries():
    calls = []

    def command(argv, **kwargs):
        calls.append(argv)
        return {"exit": 2, "stdout": "", "stderr": "unknown option secret"}

    result = extract(
        "mysql_diagnostics",
        {
            "metadata": lambda p: {"path": p, "exists": False},
            "executable": lambda _: "/usr/bin/mysql",
            "command": command,
            "mysql_error": extract("mysql_error"),
        },
    )()
    assert len(calls) == 1 and calls[0][-1] == "--version"
    assert result["queryAttempts"] == 0 and result["retry"] is False
    assert "secret" not in json.dumps(result)


@pytest.mark.parametrize(
    "code,expected",
    [
        (10, "CERTIFICATE_EXPIRED"),
        (20, "ISSUER_NOT_TRUSTED_OR_CHAIN_INCOMPLETE"),
        (62, "HOSTNAME_MISMATCH"),
    ],
)
def test_tls_error_categories_are_specific(code, expected):
    assert extract("tls_category")(code, "ignored", 1) == expected


def test_strict_tls_does_not_create_a_bypass_connection_when_leaf_missing():
    calls = []

    def command(argv, **kwargs):
        calls.append(argv)
        if "-help" in argv:
            return {
                "exit": 0,
                "stdout": "-verify_return_error -verify_hostname -showcerts",
                "stderr": "",
            }
        return {
            "exit": 1,
            "stdout": "Verify return code: 10 (certificate has expired)",
            "stderr": "verify error:num=10:certificate has expired",
        }

    hosts = ["api.imaginedragons.net", "danreynolds.cn", "fanpages.cn"]
    configured_calls = []

    def configured(cli, missing):
        configured_calls.append(missing)
        return {
            host: [{"source": "EXISTING_NGINX_PUBLIC_CERT_FILE"}] for host in missing
        }

    result = extract(
        "tls_diagnostics",
        {
            "executable": lambda _: "/usr/bin/openssl",
            "command": command,
            "DOMAINS": hosts,
            "tls_category": extract("tls_category"),
            "configured_public_certificates": configured,
        },
    )()
    handshakes = [x for x in calls if "-connect" in x]
    assert len(handshakes) == 3 and configured_calls == [hosts]
    for argv in handshakes:
        assert (
            "-verify_return_error" in argv
            and "-verify_hostname" in argv
            and "-CApath" in argv
        )
        assert "127.0.0.1:443" in argv and "-k" not in argv and "--insecure" not in argv
    assert all(row["category"] == "CERTIFICATE_EXPIRED" for row in result["checks"])
    assert all(
        row["configuredFileIsNotVerifiedPeerEvidence"] for row in result["checks"]
    )


def test_nginx_parser_associates_public_directive_with_only_matching_server_block():
    text = """# server { ssl_certificate /private/ignored.pem; }
server { server_name api.imaginedragons.net; ssl_certificate "/etc/ssl/certs/cert.pem";
 ssl_certificate_key /etc/ssl/private/secret.key; location / { return 200; } }
server { server_name other.example.com; ssl_certificate /etc/ssl/certs/other.pem; }"""
    blocks = extract("server_blocks")(text)
    assert len(blocks) == 2
    assert (
        "api.imaginedragons.net" in blocks[0] and "other.example.com" not in blocks[0]
    )


def test_public_cert_reader_stops_at_first_certificate_and_does_not_read_trailing_key(
    tmp_path,
):
    actual = tmp_path / "etc/ssl/certs/test.pem"
    actual.parent.mkdir(parents=True)
    leaf = b"-----BEGIN CERTIFICATE-----\nQUJD\n-----END CERTIFICATE-----"
    private = b"\n-----BEGIN PRIVATE KEY-----\nDO_NOT_READ\n"
    actual.write_bytes(leaf + private)

    def mapped_path(value):
        return tmp_path / str(value).lstrip("/")

    positions = []

    class ReadOnly:
        def __init__(self):
            self.stream = actual.open("rb", buffering=0)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            positions.append(self.stream.tell())
            self.stream.close()

        def read(self, size):
            return self.stream.read(size)

    def safe_open(p, mode, buffering):
        assert p == actual and mode == "rb" and buffering == 0
        return ReadOnly()

    path = mapped_path("/etc/ssl/certs/test.pem")
    real_stat = path.stat

    # Ownership is explicit in the fixed Linux program; local Windows fixtures have no Linux uid.
    class MappedPath:
        def __init__(self, value):
            self.value = mapped_path(value)

        def resolve(self, strict=False):
            return self

        def is_relative_to(self, other):
            return self.value.is_relative_to(other.value)

        @property
        def name(self):
            return self.value.name

        @property
        def suffix(self):
            return self.value.suffix

        @property
        def parts(self):
            return self.value.parts

        def stat(self):
            return SimpleNamespace(
                st_mode=stat.S_IFREG | 0o644, st_uid=0, st_size=real_stat().st_size
            )

        def __str__(self):
            return str(self.value)

        def __fspath__(self):
            return str(self.value)

    def mapped_open(p, mode, buffering):
        return safe_open(Path(str(p)), mode, buffering)

    result = extract(
        "public_leaf", {"Path": MappedPath, "stat": stat, "open": mapped_open}
    )("/etc/ssl/certs/test.pem")
    assert result == leaf and positions == [len(leaf)]


def test_certificate_projection_contains_only_public_requested_fields():
    result = extract("cert_fields")(
        "notBefore=Jan 1 00:00:00 2026 GMT\nnotAfter=Jan 1 00:00:00 2027 GMT\nissuer=CN = Public CA\nX509v3 Subject Alternative Name:\n DNS:example.com, DNS:*.example.com\n"
    )
    assert result["dnsSAN"] == ["example.com", "*.example.com"]
    assert (
        "BEGIN CERTIFICATE" not in json.dumps(result)
        and result["publicCertificateOnly"]
    )


def test_no_resize_or_service_or_docker_commands_and_no_remote_file_writes():
    tree = ast.parse(PROGRAM)
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "command"
            and node.args
            and isinstance(node.args[0], ast.List)
        ):
            values = [x.value for x in node.args[0].elts if isinstance(x, ast.Constant)]
            assert not any(
                x in values
                for x in ["growpart", "resize2fs", "docker", "systemctl", "service"]
            )
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            assert node.func.attr not in {
                "write_text",
                "write_bytes",
                "mkdir",
                "unlink",
                "chmod",
                "chown",
            }
    assert "signal.alarm(90)" in PROGRAM and "resizeCommandsExecuted':False" in PROGRAM


def test_new_scope_and_frame_cannot_be_confused_with_old_preflight():
    assert (
        "S1_DEPLOY_V3_SERVICE_DIAGNOSTIC" in PROGRAM
        and "LENSFLOW_V3_DIAGNOSTIC " in PROGRAM
    )
    assert (
        "LENSFLOW_V3_PREFLIGHT " not in PROGRAM
        and "oldPreflightReused':False" in PROGRAM
    )
    args = native_arguments(
        Path(
            "C:/Users/Chase/Desktop/LensFlow/docs/staging-deploy-v3/diagnostic/evidence/approved.known_hosts"
        ),
        "a" * 32,
    )
    encoded = base64.b64encode(PROGRAM.replace("__NONCE__", "a" * 32).encode()).decode()
    args[-1] = (
        "/usr/bin/python3 -c \"import base64;exec(base64.b64decode('"
        + encoded
        + "'))\""
    )
    assert len(subprocess.list2cmdline(args)) < 32767
    assert hashlib.sha256(PROGRAM.encode()).hexdigest()
