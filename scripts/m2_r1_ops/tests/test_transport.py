import ast
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from scripts.m2_r1_ops import common
from scripts.m2_r1_ops.private_credential import crypt, payload

ROOT = Path(__file__).resolve().parents[2]


def loaded_functions(name):
    """Load definitions without executing either remote operation entry point."""
    node = ast.parse((ROOT / "m2_r1_ops" / name).read_text(encoding="utf-8"))
    node.body = [
        n
        for n in node.body
        if not isinstance(n, ast.Expr) or not isinstance(n.value, ast.Call)
    ]
    namespace = dict(common.__dict__)
    exec(compile(node, name, "exec"), namespace)  # noqa: S102 -- bound local test definitions only
    return namespace


def test_default_subprocess_cannot_drain_transfer_stdin():
    code = (
        "import sys,hashlib;from scripts.m2_r1_ops.common import run;"
        "run([sys.executable,'-c','import sys;sys.stdin.buffer.read()']);"
        "print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())"
    )
    body = b"100000\n" + bytes(range(256)) * 400
    result = subprocess.run(
        [sys.executable, "-c", code],
        input=body,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.decode().strip() == hashlib.sha256(body).hexdigest()


def test_explicit_child_input_is_distinct_from_transfer_input():
    code = (
        "import sys;from scripts.m2_r1_ops.common import run;"
        "assert run([sys.executable,'-c','import sys;sys.stdout.buffer.write(sys.stdin.buffer.read())'],data=b'private-child-input')==b'private-child-input';"
        "sys.stdout.buffer.write(sys.stdin.buffer.read())"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        input=b"archive-is-still-intact",
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0 and result.stdout == b"archive-is-still-intact"


def test_two_uploads_keep_byte_counts_and_hashes(tmp_path, monkeypatch):
    namespace = loaded_functions("upload.py")
    first, second = bytes(range(256)) * 5000, b"second-archive"
    namespace["FILES"] = [
        ("first.tar", len(first), hashlib.sha256(first).hexdigest()),
        ("second.tar", len(second), hashlib.sha256(second).hexdigest()),
    ]
    namespace["RELEASE"] = tmp_path
    stream = io.TextIOWrapper(
        io.BytesIO(
            str(len(first)).encode()
            + b"\n"
            + first
            + str(len(second)).encode()
            + b"\n"
            + second
        )
    )
    monkeypatch.setattr(sys, "stdin", stream)
    namespace["receive_files"]()
    assert (tmp_path / "first.tar").read_bytes() == first
    assert (tmp_path / "second.tar").read_bytes() == second


@pytest.mark.parametrize(
    "payload,error",
    [
        (b"", "UPLOAD_SIZE_HEADER_INVALID"),
        (b"oops\n", "UPLOAD_SIZE_HEADER_INVALID"),
        (b"4\n", "UPLOAD_SIZE_MISMATCH"),
        (b"3\na", "UPLOAD_TRUNCATED"),
        (b"3\nxyz", "UPLOAD_SHA_MISMATCH"),
    ],
)
def test_bad_uploads_are_explicit_failures(tmp_path, monkeypatch, payload, error):
    namespace = loaded_functions("upload.py")
    namespace.update(
        FILES=[("one.tar", 3, hashlib.sha256(b"abc").hexdigest())], RELEASE=tmp_path
    )
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(payload)))
    with pytest.raises(RuntimeError, match=error):
        namespace["receive_files"]()


@pytest.mark.parametrize(
    "name,kind",
    [
        ("../escape", tarfile.REGTYPE),
        ("/absolute", tarfile.REGTYPE),
        ("symlink", tarfile.SYMTYPE),
    ],
)
def test_unpack_rejects_unsafe_members(tmp_path, name, kind):
    namespace = loaded_functions("execute.py")
    namespace["RELEASE"] = tmp_path / "release"
    namespace["RELEASE"].mkdir()
    path = tmp_path / "unsafe.tar"
    with tarfile.open(path, "w") as output:
        item = tarfile.TarInfo(name)
        item.type = kind
        output.addfile(item)
    with pytest.raises(RuntimeError, match="UNSAFE_RELEASE_MEMBER"):
        namespace["extract_regular_files"](path)


def test_current_user_dpapi_roundtrip():
    private = b'{"synthetic":"local-DPAPI-test-only"}'
    sealed = crypt(private)
    assert private not in sealed
    assert crypt(sealed, decrypt=True) == private


def test_private_file_acl_and_powershell_dpapi_interoperate(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    private = payload()
    path = tmp_path / "LensFlow/M2-R1/L3-02/admin-credential.dpapi"
    assert private not in path.read_bytes()
    assert crypt(path.read_bytes(), decrypt=True) == private
    code = (
        "Add-Type -AssemblyName System.Security;"
        "$b=[IO.File]::ReadAllBytes($env:LF_TEST_DPAPI);"
        "$s=[Security.Cryptography.ProtectedData]::Unprotect($b,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser);"
        "$h=[Security.Cryptography.SHA256]::Create();"
        "[BitConverter]::ToString($h.ComputeHash($s)).Replace('-','').ToLowerInvariant()"
    )
    monkeypatch.setenv("LF_TEST_DPAPI", str(path))
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", code],
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.decode().strip() == hashlib.sha256(private).hexdigest()


def test_migration_payload_is_valid_python_with_frozen_target():
    node = ast.parse((ROOT / "m2_r1_ops/execute.py").read_text(encoding="utf-8"))
    assignment = next(
        n
        for n in ast.walk(node)
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "migration_code" for t in n.targets)
    )
    code = eval(
        compile(ast.Expression(assignment.value), "migration-payload", "eval"),
        {"SOURCE": common.SOURCE, "NS": common.NS},
    )
    compile(code, "migration-payload", "exec")
    assert common.SOURCE in code and "e1a3b5c7d989" in code and "d0f2a4b6c878" in code


def test_regular_tar_is_read_once_and_existing_files_are_not_overwritten(tmp_path):
    namespace = loaded_functions("execute.py")
    namespace["RELEASE"] = tmp_path / "release"
    namespace["RELEASE"].mkdir()
    path = tmp_path / "safe.tar"
    body = bytes(range(256)) * 6000
    with tarfile.open(path, "w") as output:
        item = tarfile.TarInfo("file.bin")
        item.size = len(body)
        output.addfile(item, io.BytesIO(body))
    namespace["extract_regular_files"](path)
    assert (namespace["RELEASE"] / "file.bin").read_bytes() == body
    stamp = (namespace["RELEASE"] / "file.bin").stat().st_mtime_ns
    namespace["extract_regular_files"](path)
    assert (namespace["RELEASE"] / "file.bin").stat().st_mtime_ns == stamp
    assert (namespace["RELEASE"] / "file.bin").read_bytes() == body
    (namespace["RELEASE"] / "file.bin").write_bytes(b"x" * len(body))
    with pytest.raises(RuntimeError, match="EXISTING_RELEASE_MEMBER_SHA_MISMATCH"):
        namespace["extract_regular_files"](path)
    assert (namespace["RELEASE"] / "file.bin").read_bytes() == b"x" * len(body)


def test_auth_http_opener_refuses_redirect_without_forwarding_bearer():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/must-not-receive-bearer")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        request = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}/redirect",
            headers={"Authorization": "Bearer synthetic-only"},
        )
        with pytest.raises(urllib.error.HTTPError) as error:
            common.HTTP_OPENER.open(request, timeout=3)
        assert error.value.code == 302
        assert seen == ["/redirect"]
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=3)


def metadata_rows():
    return {
        "api": {
            "id": "same-container",
            "project": common.NS,
            "owner": "same-owner",
            "imageID": "same-image",
            "memory": 768,
            "ports": {},
            "mounts": [
                {
                    "Type": "volume",
                    "Name": common.NS + "_media",
                    "Destination": "/media",
                    "RW": True,
                },
                {
                    "Type": "volume",
                    "Name": common.NS + "_cache",
                    "Destination": "/cache",
                    "RW": True,
                },
            ],
            "networks": {
                "same-network": {
                    "IPAddress": "172.20.0.3",
                    "EndpointID": "same-endpoint",
                    "Aliases": ["api", "container"],
                    "DNSNames": ["api", "container"],
                }
            },
        }
    }


def test_container_normalization_preserves_values_and_ignores_only_collection_order():
    before = metadata_rows()
    after = json.loads(json.dumps(before))
    after["api"]["mounts"].reverse()
    after["api"]["networks"]["same-network"]["Aliases"].reverse()
    after["api"]["networks"]["same-network"]["DNSNames"].reverse()
    frozen = json.dumps(before)
    assert common.container_differences(before, after) == ["api.mounts", "api.networks"]
    assert common.canonical_containers(before) == common.canonical_containers(after)
    assert json.dumps(before) == frozen


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "different-container"),
        ("project", "other-project"),
        ("owner", "different-owner"),
        ("imageID", "different-image"),
        ("memory", 999),
        ("ports", {"8000/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8000"}]}),
    ],
)
def test_normalization_never_hides_security_identity_changes(field, value):
    before, after = metadata_rows(), metadata_rows()
    after["api"][field] = value
    assert common.container_differences(
        common.canonical_containers(before), common.canonical_containers(after)
    ) == ["api." + field]


def test_normalization_does_not_hide_a_changed_mount_or_network_endpoint():
    before, after = metadata_rows(), metadata_rows()
    after["api"]["mounts"][0]["Name"] = "other-project-media"
    after["api"]["networks"]["same-network"]["EndpointID"] = "different-endpoint"
    assert common.container_differences(
        common.canonical_containers(before), common.canonical_containers(after)
    ) == ["api.mounts", "api.networks"]


def test_retry_uses_same_existing_dpapi_credential_without_replacing_it(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    first = payload()
    path = tmp_path / "LensFlow/M2-R1/L3-02/admin-credential.dpapi"
    before = path.read_bytes()
    assert payload() == first
    assert path.read_bytes() == before


def test_constraint_cast_normalization_preserves_values_and_other_expression_text():
    funcs = loaded_functions("execute.py")
    source = "CHECK (status = ANY ((ARRAY['login'::character varying, 'register'::character varying])::text[]))"
    restored = "CHECK (status = ANY (ARRAY[('login'::character varying)::text, ('register'::character varying)::text]))"
    assert funcs["canonical_constraint"](source) == restored
    assert (
        funcs["canonical_constraint"](source.replace("'login'", "'admin'")) != restored
    )
    assert (
        funcs["canonical_constraint"](source.replace("status", "other_column"))
        != restored
    )


def test_only_same_api_runtime_endpoint_can_rebaseline_after_authorized_restart():
    before, after = metadata_rows(), metadata_rows()
    for rows in (before, after):
        rows["api"]["networks"]["same-network"].update(
            NetworkID="a" * 64,
            EndpointID="b" * 64,
            IPAddress="172.20.0.3",
            IPPrefixLen=24,
            Gateway="172.20.0.1",
            MacAddress="02:42:ac:14:00:03",
        )
    after["api"]["networks"]["same-network"].update(
        EndpointID="c" * 64, IPAddress="172.20.0.4", MacAddress="02:42:ac:14:00:04"
    )
    differences, allowed = common.compare_after_authorized_api_restart(before, after)
    assert not differences and len(allowed) == 3
    after["api"]["networks"]["same-network"]["NetworkID"] = "d" * 64
    differences, allowed = common.compare_after_authorized_api_restart(before, after)
    assert differences == ["api.networks"] and not allowed


def test_restart_exception_does_not_allow_container_replacement_or_external_ip():
    before, after = metadata_rows(), metadata_rows()
    after["api"]["id"] = "different-container"
    assert common.compare_after_authorized_api_restart(before, after)[0] == ["api.id"]
    before["api"]["networks"]["same-network"].update(
        NetworkID="a" * 64, IPPrefixLen=24, Gateway="172.20.0.1"
    )
    after = json.loads(json.dumps(before))
    after["api"]["networks"]["same-network"]["IPAddress"] = "10.0.0.2"
    with pytest.raises(RuntimeError, match="RESTART_IP_OUTSIDE_EXISTING_NETWORK"):
        common.compare_after_authorized_api_restart(before, after)


def test_whole_multiline_json_is_required_and_extra_output_is_rejected(monkeypatch):
    monkeypatch.setattr(common, "psql", lambda *args: '{"rows": [\n{"n":1},\n{"n":2}]}')
    assert common.query_json("owned", "owned", "SELECT") == {
        "rows": [{"n": 1}, {"n": 2}]
    }
    monkeypatch.setattr(common, "psql", lambda *args: '{"n":1}\nUNEXPECTED_OUTPUT')
    with pytest.raises(json.JSONDecodeError):
        common.query_json("owned", "owned", "SELECT")


def test_known_staged_members_can_resume_but_unknown_content_is_preserved(tmp_path):
    funcs = loaded_functions("execute.py")
    funcs["RELEASE"] = tmp_path
    for name in ("lensflow-m2-r1-release.tar", "m2-r1-L3-01-operations.tar"):
        with tarfile.open(tmp_path / name, "w") as archive:
            member = tarfile.TarInfo(
                "operations/test.txt" if name.startswith("lensflow") else "helper.py"
            )
            member.size = 4
            archive.addfile(member, io.BytesIO(b"safe"))
    funcs["extract_regular_files"](tmp_path / "lensflow-m2-r1-release.tar")
    funcs["extract_regular_files"](tmp_path / "m2-r1-L3-01-operations.tar")
    funcs["validate_staged_paths"]()
    (tmp_path / "unknown.txt").write_text("preserve")
    with pytest.raises(RuntimeError, match="UNKNOWN_STAGED_CONTENT_PRESERVED"):
        funcs["validate_staged_paths"]()
    assert (tmp_path / "unknown.txt").read_text() == "preserve"
