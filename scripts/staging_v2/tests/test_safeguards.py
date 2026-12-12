"""Synthetic only. No real SSH, Docker daemon, cloud, SMS or paid platform calls."""

import copy
import io
import json
import tarfile
import types
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from scripts.staging_v2.audit_host_readiness import assess
from scripts.staging_v2.build_local import command_prefix
from scripts.staging_v2.build_manifest import SOURCE_ROOTS, manifest, verify
from scripts.staging_v2.common import (
    ROOT,
    Refused,
    canonical,
    path_under,
    relative,
    sha,
)
from scripts.staging_v2.package_source import (
    EMBEDDED,
    add,
    package,
    verify_archive,
    wheels,
)
from scripts.staging_v2.preflight import review
from scripts.staging_v2.readonly_probe import PROGRAM
from scripts.staging_v2.runtime import new_database
from scripts.staging_v2.verify_image import verify_image
from scripts.staging_v2.verify_resource_ownership import verify_ownership
from scripts.staging_v2.verify_runtime_config import audit


@pytest.fixture
def source(tmp_path):
    for name in SOURCE_ROOTS:
        p = tmp_path / name
        if name.endswith((".ini", ".toml")):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"public\n")
        else:
            p.mkdir(parents=True)
            (p / "public.txt").write_bytes(b"public\n")
    return tmp_path


@pytest.mark.parametrize(
    "name",
    [
        "../x",
        "/x",
        "a/../x",
        "a\\x",
        "C:/x",
        "a//b",
        "a/./b",
        ".env",
        "a/.env.prod",
        "private.key",
        "a/.git/x",
        "a/.runtime/x",
        "token.json",
        "CON.txt",
        "x ",
        "x.",
        "x\nx",
        "e\u0301.txt",
        "./x",
        "a/credentials.json",
    ],
)
def test_private_or_nonportable_path_refused(name):
    with pytest.raises(Refused):
        relative(name)


def test_stable_manifest_and_deterministic_package(source):
    (source / "backend/app/中.txt").write_bytes(b"unicode filename")
    value = manifest(source)
    assert verify(value) and value == manifest(source)
    names = [f["path"] for f in value["files"]]
    assert names == sorted(names, key=lambda n: n.encode("utf-8"))
    a, b = source / "a.tar.gz", source / "b.tar.gz"
    assert package(source, value, a) == package(source, value, b)
    assert verify_archive(a, value, root=source)
    with tarfile.open(a) as tar:
        assert all(f.mtime == 0 and f.uid == 0 and f.isfile() for f in tar)


@pytest.mark.parametrize(
    "kind", ["bytes", "sha", "duplicate", "reverse", "private", "traversal", "format"]
)
def test_manifest_tampering_fails(source, kind):
    value = manifest(source)
    if kind == "bytes":
        value["files"][0]["bytes"] += 1
    if kind == "sha":
        value["files"][0]["sha256"] = "f" * 64
    if kind == "duplicate":
        value["files"].append(value["files"][0])
    if kind == "reverse":
        value["files"].reverse()
    if kind == "private":
        value["files"][0]["path"] = "backend/app/.env"
    if kind == "traversal":
        value["files"][0]["path"] = "../x"
    if kind == "format":
        value["format"] = "LEGACY_S1"
    with pytest.raises(Refused):
        verify(value)


def test_source_change_does_not_overwrite_archive(source):
    value = manifest(source)
    (source / "backend/app/public.txt").write_bytes(b"changed")
    with pytest.raises(Refused):
        package(source, value, source / "out.tar.gz")
    assert not (source / "out.tar.gz").exists()


def test_case_collision(source):
    # Monkeypatch enumeration since Windows cannot create case-distinct sibling files.
    import scripts.staging_v2.build_manifest as module

    original = module.os.walk

    def walk(p, **kwargs):
        for folder, dirs, files in original(p, **kwargs):
            yield folder, dirs, files + (["PUBLIC.txt"] if files else [])

    with patch.object(module.os, "walk", walk), pytest.raises(Refused):
        manifest(source)


def test_link_refused_without_os_link_privilege(source):
    with (
        patch.object(Path, "is_symlink", lambda p: p.name == "public.txt"),
        pytest.raises(Refused),
    ):
        manifest(source)


@pytest.mark.parametrize("kind", ["link", "duplicate", "extra", "missing", "bytes"])
def test_archive_rejects_members(source, kind):
    value = manifest(source)
    target = source / "bad.tar.gz"
    entries = value["files"] if kind != "missing" else value["files"][:-1]
    with tarfile.open(target, "w:gz") as tar:
        for f in entries:
            data = path_under(source, f["path"]).read_bytes()
            if kind == "bytes":
                data = b"x" * len(data)
            info = tarfile.TarInfo(f["path"])
            if kind == "link":
                info.type = tarfile.SYMTYPE
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        add(tar, EMBEDDED, canonical(value))
        if kind in {"duplicate", "extra"}:
            info = tarfile.TarInfo(
                entries[0]["path"] if kind == "duplicate" else "../../escape"
            )
            tar.addfile(info, io.BytesIO(b""))
    with pytest.raises(Refused):
        verify_archive(target, value, root=source)


def good_host():
    return {
        "captureTrusted": True,
        "identityVerified": True,
        "rollbackScopeVerified": True,
        "dataTimelineConsistent": True,
        "originalPeakVerified": True,
        "ownershipVerified": True,
        "portsUnused": True,
        "services": dict.fromkeys(
            ("web", "proxy", "mysql", "mail", "ssh"), "VERIFIED_HEALTHY"
        ),
        "resources": {
            "totalMiB": 4096,
            "availableMiB": 3000,
            "originalPeakMiB": 1000,
            "daemonReserveMiB": 128,
            "marginMiB": 256,
            "imageImportPeakMiB": 600,
            "imageImportDiskMiB": 1000,
            "diskFreeMiB": 10000,
            "inodeFreePercent": 80,
            "swapUsedMiB": 0,
            "swapInDelta": 0,
            "swapOutDelta": 0,
            "memoryPSI": 0,
            "cpuPercent": 10,
            "ioWaitPercent": 0,
            "cpuPSI": 0,
            "ioPSI": 0,
            "ageSeconds": 0,
            "windowSeconds": 900,
        },
    }


@pytest.mark.parametrize(
    "field",
    [
        "captureTrusted",
        "identityVerified",
        "rollbackScopeVerified",
        "dataTimelineConsistent",
        "originalPeakVerified",
        "ownershipVerified",
        "portsUnused",
    ],
)
def test_missing_facts_deny(field):
    h = good_host()
    h[field] = False
    assert not assess(h)["technicalReviewPassed"]


@pytest.mark.parametrize("service", ["web", "proxy", "mysql", "mail", "ssh"])
@pytest.mark.parametrize(
    "state", ["DEGRADED", "UNAVAILABLE", "NOT_VERIFIED", "PROCESS_RUNNING"]
)
def test_original_service_health_is_not_port_or_process(service, state):
    h = good_host()
    h["services"][service] = state
    assert "EXISTING_SERVICE_BLOCKER" in assess(h)["reasons"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("totalMiB", 1613),
        ("availableMiB", 710),
        ("swapUsedMiB", 1),
        ("swapInDelta", 1),
        ("swapOutDelta", 1),
        ("cpuPercent", 61.2),
        ("ioWaitPercent", 6),
        ("memoryPSI", 0.1),
        ("cpuPSI", 6),
        ("ioPSI", 6),
        ("diskFreeMiB", 2000),
        ("inodeFreePercent", 9),
        ("imageImportPeakMiB", 4000),
        ("daemonReserveMiB", 0),
        ("windowSeconds", 10),
        ("ageSeconds", 301),
        ("marginMiB", 128),
        ("totalMiB", float("nan")),
        ("totalMiB", True),
    ],
)
def test_resource_admission_failure(field, value):
    h = good_host()
    h["resources"][field] = value
    assert not assess(h)["technicalReviewPassed"]


def test_json_never_authorizes_deployment():
    h = good_host()
    h["level3Approved"] = True
    assert assess(h)["technicalReviewPassed"]
    assert not assess(h)["deploymentAuthorized"]
    assert (
        review(
            h,
            {"status": "LOCAL_BUILD_READY", "imageSourceCheckExitCode": 0},
            True,
            True,
        )["status"]
        == "TECHNICAL_REVIEW_PASSED"
    )
    assert not review(h, {}, True, True)["deploymentAuthorized"]


@pytest.mark.parametrize(
    "index,replacement",
    [(0, 0), (1, "other"), (2, "other"), (3, "postgres"), (4, "old-marker"), (5, True)],
)
def test_new_database_identity(index, replacement):
    identity = [9999, "owned", "owned", "owned", "marker", False]
    identity[index] = replacement
    with pytest.raises(Refused):
        new_database(tuple(identity), 0, "owned", "marker")


def test_database_not_old_oid_and_must_be_empty():
    identity = (9999, "owned", "owned", "owned", "marker", False)
    new_database(identity, 0, "owned", "marker")
    with pytest.raises(Refused):
        new_database(identity, 1, "owned", "marker")


def resolved_compose():
    import re

    text = (ROOT / "deploy/staging-v2/compose.staging.yml").read_text()
    values = {
        "S1_NAMESPACE": "lensflow_s1_0123456789abcdef",
        "S1_OWNER_MARKER": "s1-owned:" + "c" * 64,
        "S1_API_IMAGE": "sha256:" + "a" * 64,
        "S1_HTTP_PORT": "33829",
        "S1_JWT": "b" * 96,
        "S1_DB_PASSWORD": "d" * 64,
        "S1_ADMIN_PASSWORD": "e" * 64,
        "LENSFLOW_SOURCE_SHA256": "f" * 64,
    }
    return yaml.safe_load(
        re.sub(r"\$\{([A-Z0-9_]+):\?[^}]*\}", lambda m: values[m[1]], text)
    )


def test_actual_compose_policy_and_wheel_bytes():
    assert audit(resolved_compose())["steadyStateCapsMiB"] == 448
    assert wheels(ROOT)[1]["wheels"] == 49


@pytest.mark.parametrize(
    "key,value",
    [
        ("mem_limit", "512m"),
        ("restart", "always"),
        ("read_only", False),
        ("cap_drop", []),
        ("build", {}),
        ("privileged", True),
        ("network_mode", "host"),
        ("image", "lensflow:latest"),
        ("pull_policy", "always"),
        ("user", "0"),
        ("cpus", 2),
        ("pids_limit", 256),
        ("memswap_limit", "512m"),
    ],
)
def test_compose_mutations_refused(key, value):
    c = resolved_compose()
    c["services"]["api"][key] = value
    with pytest.raises(Refused):
        audit(c)


@pytest.mark.parametrize(
    "port", ["0.0.0.0:33829:8080", "127.0.0.1:3306:8080", "127.0.0.1:99999:8080"]
)
def test_no_public_or_original_port(port):
    c = resolved_compose()
    c["services"]["proxy"]["ports"] = [port]
    with pytest.raises(Refused):
        audit(c)


def test_external_auth_disabled():
    c = resolved_compose()
    c["services"]["api"]["environment"]["WECHAT_AUTH_ENABLED"] = "true"
    with pytest.raises(Refused):
        audit(c)


@pytest.mark.parametrize(
    "volume",
    [
        "/:/host",
        "/var/run/docker.sock:/var/run/docker.sock",
        "old-media:/srv/lensflow/media",
    ],
)
def test_host_mounts_and_old_media_refused(volume):
    c = resolved_compose()
    c["services"]["api"]["volumes"] = [volume]
    with pytest.raises(Refused):
        audit(c)


def test_wrong_database_host_refused():
    c = resolved_compose()
    c["services"]["api"]["environment"]["DB_PG_HOST"] = "mysql"
    with pytest.raises(Refused):
        audit(c)


def image():
    return [
        {
            "Id": "sha256:" + "a" * 64,
            "Os": "linux",
            "Architecture": "amd64",
            "RepoDigests": [],
            "Config": {
                "User": "10001:10001",
                "Cmd": ["python", "-m", "scripts.staging_v2.runtime", "serve"],
                "Labels": {
                    "org.lensflow.source.format": "LENSFLOW_SOURCE_MANIFEST_V2",
                    "org.lensflow.source.sha256": "f" * 64,
                },
            },
        }
    ]


@pytest.mark.parametrize(
    "key,value", [("Os", "windows"), ("Architecture", "arm64"), ("Id", "tag:latest")]
)
def test_image_identity(key, value):
    data = image()
    data[0][key] = value
    with pytest.raises(Refused):
        verify_image(data, "f" * 64)


def test_local_id_is_not_registry_digest():
    result = verify_image(image(), "f" * 64)
    assert (
        result["digestKind"] == "LOCAL_CONFIG_DIGEST_ONLY"
        and not result["runtimeVerified"]
    )


@pytest.mark.parametrize(
    "endpoint",
    ["tcp://8.138.5.87:2375", "ssh://root@example.invalid", "tcp://127.0.0.1:2375"],
)
def test_no_remote_builder_endpoint(tmp_path, endpoint):
    fake = tmp_path / "docker"
    fake.write_bytes(b"")
    with pytest.raises(Refused):
        command_prefix(str(fake), endpoint)


def test_probe_is_fixed_readonly_and_bounded():
    import ast

    tree = ast.parse(PROGRAM)
    assert not any(
        isinstance(n, ast.Import)
        and any(a.name in {"subprocess", "socket"} for a in n.names)
        for n in ast.walk(tree)
    )
    assert "range(3)" in PROGRAM and "time.sleep(5)" in PROGRAM
    for forbidden in (
        ".write",
        "unlink",
        "exec(",
        "eval(",
        "system(",
        "cmdline",
        "environ",
    ):
        assert forbidden not in PROGRAM


def test_ownership_no_cleanup():
    ns = "lensflow_s1_0123456789abcdef"
    marker = "s1-owned:" + "c" * 64
    base = "/opt/lensflow-staging-v2"
    e = {
        "namespace": ns,
        "marker": marker,
        "base": base,
        "socket": base + "/docker.sock",
    }
    i = {
        "baseIsLink": False,
        "daemonDataRoot": base + "/docker-data",
        "daemonSocket": e["socket"],
        "marker": marker,
        "resources": [],
    }
    assert not verify_ownership(e, i)["cleanupAllowed"]
    for key, value in (
        ("baseIsLink", True),
        ("marker", "old"),
        ("daemonSocket", "/var/run/docker.sock"),
    ):
        bad = copy.deepcopy(i)
        bad[key] = value
        with pytest.raises(Refused):
            verify_ownership(e, bad)


def test_canonical_payload_hash_is_explicit():
    assert sha(canonical({"a": 1, "b": 2})) == sha(canonical({"b": 2, "a": 1}))
    with pytest.raises(ValueError):
        canonical({"a": float("nan")})
    assert json.loads(canonical({"文字": "原样"}))["文字"] == "原样"


@pytest.mark.parametrize("kind", ["pem", "jwt"])
def test_private_content_refused_even_in_public_filename(source, kind):
    data = (
        b"-----BEGIN " + b"PRIVATE KEY-----"
        if kind == "pem"
        else b"eyJ" + b"a" * 25 + b"." + b"b" * 25 + b"." + b"c" * 25
    )
    (source / "backend/app/public.txt").write_bytes(data)
    with pytest.raises(Refused):
        manifest(source)


def test_wheel_tamper_and_addition_refused():
    import scripts.staging_v2.package_source as module

    original = module.file_sha
    with (
        patch.object(
            module,
            "file_sha",
            lambda p: "0" * 64 if p.suffix == ".whl" else original(p),
        ),
        pytest.raises(Refused),
    ):
        wheels(ROOT)


def test_one_request_budget_blocks_replay():
    from scripts.staging_v2.smoke_test import BoundedHTTP

    class Response:
        status_code, content, is_redirect = 200, b"ok", False

    class Client:
        calls = 0

        def request(self, *args, **kwargs):
            self.calls += 1
            return Response()

    client = Client()
    bounded = BoundedHTTP(client, limit=1)
    bounded.call("GET", "/health")
    with pytest.raises(Refused):
        bounded.call("GET", "/health")
    assert client.calls == 1


@pytest.mark.parametrize("failure", ["key", "timeout"])
def test_ssh_failure_never_authenticates_or_retries(tmp_path, monkeypatch, failure):
    import sys

    import scripts.staging_v2.readonly_probe as module

    calls = []

    class Sock:
        def close(self):
            calls.append("socketClosed")

    class Key:
        def get_name(self):
            return "ssh-ed25519"

        def asbytes(self):
            return b"synthetic-key"

    class Transport:
        def __init__(self, _):
            pass

        def get_security_options(self):
            return types.SimpleNamespace()

        def start_client(self, **kw):
            calls.append("handshake")

        def get_remote_server_key(self):
            return Key()

        def auth_password(self, *args):
            pytest.fail("must not authenticate")

        def close(self):
            calls.append("transportClosed")

    def connect(*args, **kwargs):
        calls.append("connect")
        if failure == "timeout":
            raise TimeoutError("synthetic-private-diagnostic")
        return Sock()

    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module.socket, "create_connection", connect)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(
        module.getpass, "getpass", lambda _: pytest.fail("must not request password")
    )
    monkeypatch.setitem(
        sys.modules, "paramiko", types.SimpleNamespace(Transport=Transport)
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "probe",
            "--host",
            "127.0.0.1",
            "--fingerprint",
            "SHA256:" + "A" * 43,
            "--output",
            "docs/staging-redeploy/evidence/synthetic.json",
        ],
    )
    assert module.main() == 2
    assert calls.count("connect") == 1
    result = (tmp_path / "docs/staging-redeploy/evidence/synthetic.json").read_text()
    assert "synthetic-private-diagnostic" not in result
    assert '"remoteMutations":0' in result
