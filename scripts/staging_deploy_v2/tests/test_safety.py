"""Synthetic deployment-boundary tests. No network, Engine, SSH or paid API calls."""

import copy
import json
import tarfile
from datetime import UTC, datetime, timedelta

import pytest

from scripts.staging_deploy_v2.common import IMAGES, SOURCE, Refused
from scripts.staging_deploy_v2.smoke_test import BoundedHTTP
from scripts.staging_deploy_v2.verify_compose import check_binding
from scripts.staging_deploy_v2.verify_delivery import verify_one
from scripts.staging_deploy_v2.verify_deployment_scope import (
    FINGERPRINT,
    HOST,
    READ,
    authorization,
    deployment_scope,
)
from scripts.staging_deploy_v2.verify_host_admission import admission
from scripts.staging_deploy_v2.verify_image_mapping import compare
from scripts.staging_deploy_v2.verify_resource_ownership import container, volume
from scripts.staging_v2.image_archive import configuration, verify_archive
from scripts.staging_v2.package_source import add
from scripts.staging_v2.tests.test_build_supply_chain import actual_shape, make_archive

NOW = datetime(2026, 10, 24, tzinfo=UTC)
NS = "lensflow_s1_" + "a" * 16
OWNER = "s1-owned:" + "b" * 64


def grant():
    return {
        "level": 1,
        "humanReference": "synthetic-human-evidence",
        "host": HOST,
        "fingerprint": FINGERPRINT,
        "operations": sorted(READ),
        "issuedAt": NOW.isoformat(),
        "expiresAt": (NOW + timedelta(minutes=30)).isoformat(),
        "maxConnections": 1,
        "connectionsUsed": 0,
        "maxCommands": 6,
        "commandsUsed": 0,
    }


def allowed(g, operation="host_summary", reference="synthetic-human-evidence"):
    return authorization(
        g,
        operation,
        trusted_human_reference=reference,
        instant=NOW + timedelta(seconds=1),
    )


def test_json_never_establishes_human_authority():
    with pytest.raises(Refused, match="REMOTE_AUTHORIZATION"):
        allowed(grant(), reference=None)
    assert allowed(grant())["executionAuthorizedByJSON"] is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("host", "127.0.0.1"),
        ("fingerprint", "SHA256:wrong"),
        ("level", 3),
        ("humanReference", "forged"),
        ("expiresAt", NOW.isoformat()),
        ("expiresAt", (NOW + timedelta(hours=1)).isoformat()),
        ("issuedAt", (NOW + timedelta(minutes=1)).isoformat()),
        ("issuedAt", "2026-10-24"),
        ("maxConnections", 2),
        ("maxCommands", 0),
        ("commandsUsed", 6),
        ("commandsUsed", True),
        ("authorized", True),
        ("shell", "touch forbidden"),
        ("operations", ["host_summary", "start_owned_db"]),
    ],
)
def test_authorization_target_time_budget_and_injection(field, value):
    g = grant()
    g[field] = value
    with pytest.raises(Refused):
        allowed(g)


def test_level1_never_deploys():
    with pytest.raises(Refused):
        allowed(grant(), "start_owned_db")


def test_second_connection_is_refused():
    g = grant()
    g["connectionsUsed"] = 1
    with pytest.raises(Refused, match="SECOND_CONNECTION"):
        authorization(
            g,
            "host_summary",
            trusted_human_reference="synthetic-human-evidence",
            instant=NOW + timedelta(seconds=1),
            opening_connection=True,
        )


def test_readonly_collector_does_not_connect_without_authority(monkeypatch):
    from scripts.staging_deploy_v2 import readonly_preflight as collector

    def forbidden(*_args, **_kwargs):
        raise AssertionError("A test must never connect")

    monkeypatch.setattr(collector.socket, "create_connection", forbidden)
    with pytest.raises(Refused, match="REMOTE_AUTHORIZATION_REQUIRED"):
        collector.collect(grant(), "synthetic-not-a-password")


@pytest.mark.parametrize(
    "category", ["rm -rf /", "reboot", "host_summary; touch /tmp/x", "start_owned_db"]
)
def test_no_arbitrary_remote_shell(category):
    from scripts.staging_deploy_v2.readonly_preflight import fixed_command

    with pytest.raises(Refused, match="ALLOWLISTED"):
        fixed_command(category)


def test_all_readonly_programs_compile_and_have_bounded_command_set():
    from scripts.staging_deploy_v2.readonly_preflight import COMMANDS

    assert len(COMMANDS) == 5 and {c[0] for c in COMMANDS} == READ
    for name, source, timeout in COMMANDS:
        compile(source, "<synthetic-compile-" + name + ">", "exec")
        assert 1 <= timeout <= 20


def test_ssh_key_mismatch_prevents_password_authentication(monkeypatch, caplog):
    import logging
    import sys
    from types import SimpleNamespace

    from scripts.staging_deploy_v2 import readonly_preflight as collector

    authenticated = []

    class FakeTransport:
        def __init__(self, _socket):
            pass

        def get_security_options(self):
            return SimpleNamespace(key_types=[])

        def start_client(self, **_kwargs):
            logging.getLogger("paramiko.transport").error(
                "synthetic-private-diagnostic"
            )

        def get_remote_server_key(self):
            return SimpleNamespace(
                get_name=lambda: "ssh-ed25519", asbytes=lambda: b"synthetic-wrong-key"
            )

        def auth_password(self, *_args):
            authenticated.append(True)

        def close(self):
            pass

    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setitem(
        sys.modules, "paramiko", SimpleNamespace(Transport=FakeTransport)
    )
    monkeypatch.setattr(
        collector.socket,
        "create_connection",
        lambda *_a, **_k: SimpleNamespace(close=lambda: None),
    )
    emitted = []
    monkeypatch.setattr(collector, "emit", lambda *_args: emitted.append(_args))
    g = grant()
    instant = datetime.now(UTC)
    g.update(
        {
            "issuedAt": instant.isoformat(),
            "expiresAt": (instant + timedelta(minutes=30)).isoformat(),
            "domains": ["lensflow.icu"],
        }
    )
    result = collector.collect(
        g,
        "synthetic-not-a-password",
        trusted_human_reference="synthetic-human-evidence",
    )
    assert result["reason"] == "HOST_KEY_MISMATCH_NO_AUTH_ATTEMPT"
    assert not authenticated and len(emitted) == 1 and result["connectionsUsed"] == 1
    assert "synthetic-private-diagnostic" not in caplog.text


@pytest.mark.parametrize("name", ["../01", "1", "001", "x1", "01;reboot"])
def test_import_batch_cannot_escape_or_overwrite_history(name):
    from scripts.staging_deploy_v2.verify_clean_import import batch_names

    with pytest.raises(Refused):
        batch_names(name)


@pytest.mark.parametrize(
    "filesystem", ["tmpfs", "ramfs", "9p", "drvfs", "nfs", "unknown"]
)
def test_engine_storage_cannot_spill_into_ram_or_host_mounts(filesystem):
    from scripts.staging_deploy_v2.verify_clean_import import native_store_type

    with pytest.raises(Refused, match="NATIVE_DISK"):
        native_store_type(filesystem)


def test_native_engine_store_keeps_disk_gate():
    from scripts.staging_deploy_v2.verify_clean_import import native_store_type

    assert native_store_type("ext4") == "ext4"


def test_mysql_probe_cannot_use_original_login_files_or_password_environment(
    monkeypatch, capsys
):
    import shutil
    import subprocess
    from types import SimpleNamespace

    from scripts.staging_deploy_v2.readonly_preflight import MYSQL

    monkeypatch.setenv("MYSQL_PWD", "synthetic-original-secret")
    monkeypatch.setenv("MYSQL_HOST", "synthetic-production-target")
    monkeypatch.setattr(shutil, "which", lambda _name: "/synthetic/bin/mysql")
    seen = []

    def fake_client(args, **kwargs):
        assert args[:3] == ["/synthetic/bin/mysql", "--no-defaults", "--no-login-paths"]
        assert "--protocol=socket" in args
        assert "START TRANSACTION READ ONLY; SELECT 1; ROLLBACK;" in args
        assert kwargs["env"]["MYSQL_TEST_LOGIN_FILE"] == "/dev/null"
        assert kwargs["env"]["HOME"] == "/nonexistent"
        assert "MYSQL_PWD" not in kwargs["env"] and "MYSQL_HOST" not in kwargs["env"]
        seen.append(True)
        return SimpleNamespace(returncode=0, stdout=b"1")

    monkeypatch.setattr(subprocess, "run", fake_client)
    exec(compile(MYSQL, "<synthetic-mysql-no-network>", "exec"), {})  # noqa: S102 -- fixed owned source; subprocess is a no-network test double
    output = capsys.readouterr().out
    assert seen == [True] and "synthetic-original-secret" not in output


def scope():
    base = "/opt/lensflow-staging-deploy-v2/" + NS
    return {
        "namespace": NS,
        "owner": OWNER,
        "base": base,
        "socket": base + "/docker.sock",
        "baseIsLink": False,
        "sourceSHA256": SOURCE,
        "port": 33829,
        "bind": "127.0.0.1",
        "database": NS + "_app",
        "role": NS + "_app",
        "volumes": [NS + "_" + v for v in ("pgdata", "media", "thumbnail_cache")],
        "networks": [NS + "_" + v for v in ("isolated", "edge")],
    }


def test_scope_is_validation_not_execution():
    assert deployment_scope(scope())["remoteExecuted"] is False


@pytest.mark.parametrize(
    "field,value",
    [
        ("base", "/opt/other"),
        ("socket", "/var/run/docker.sock"),
        ("baseIsLink", True),
        ("sourceSHA256", "f" * 64),
        ("port", 443),
        ("port", 3306),
        ("port", True),
        ("bind", "0.0.0.0"),
        ("database", "mysql"),
        ("role", "postgres"),
        ("volumes", []),
        ("networks", []),
        ("build", True),
        ("pull", True),
        ("dns", True),
        ("acme", True),
        ("modifyOriginalServices", True),
        ("cloudRollback", True),
    ],
)
def test_scope_rejects_unapproved_effects(field, value):
    data = scope()
    data[field] = value
    with pytest.raises(Refused):
        deployment_scope(data)


def host():
    return {
        "captureTrusted": True,
        "identityVerified": True,
        "rollbackScopeVerified": True,
        "dataTimelineConsistent": True,
        "originalPeakVerified": True,
        "ownershipVerified": True,
        "portsUnused": True,
        "dockerDaemonOverheadVerified": True,
        "importTransientSpaceVerified": True,
        "services": dict.fromkeys(
            ("web", "proxy", "mysql", "mail", "ssh"), "VERIFIED_HEALTHY"
        ),
        "resources": {
            "totalMiB": 4096,
            "availableMiB": 2500,
            "originalPeakMiB": 1000,
            "daemonReserveMiB": 128,
            "marginMiB": 256,
            "imageImportPeakMiB": 512,
            "imageImportDiskMiB": 2048,
            "diskFreeMiB": 20000,
            "inodeFreePercent": 50,
            "swapUsedMiB": 0,
            "swapInDelta": 0,
            "swapOutDelta": 0,
            "memoryPSI": 0,
            "cpuPercent": 5,
            "ioWaitPercent": 0,
            "cpuPSI": 0,
            "ioPSI": 0,
            "ageSeconds": 1,
            "windowSeconds": 900,
        },
    }


def test_resource_model_is_not_authorization():
    r = admission(host())
    assert r["status"] == "PROJECTED_RESOURCE_ADMISSION_MATCH"
    assert r["deploymentAuthorized"] is False and r["minimumAvailableMiB"] == 832


@pytest.mark.parametrize(
    "field,value",
    [
        ("totalMiB", 1600),
        ("availableMiB", 831),
        ("originalPeakMiB", 3900),
        ("swapUsedMiB", 1),
        ("swapInDelta", 1),
        ("swapOutDelta", 1),
        ("memoryPSI", 1),
        ("cpuPercent", 80),
        ("cpuPSI", 6),
        ("ioWaitPercent", 6),
        ("ioPSI", 6),
        ("diskFreeMiB", 4095),
        ("inodeFreePercent", 9),
        ("windowSeconds", 10),
        ("ageSeconds", 301),
        ("daemonReserveMiB", 127),
        ("availableMiB", float("nan")),
    ],
)
def test_resource_pressure_and_unknowns_block(field, value):
    data = host()
    data["resources"][field] = value
    assert admission(data)["status"] == "HOST_RESOURCE_ADMISSION_FAILED"


@pytest.mark.parametrize(
    "flag",
    [
        "captureTrusted",
        "identityVerified",
        "rollbackScopeVerified",
        "dataTimelineConsistent",
        "originalPeakVerified",
        "dockerDaemonOverheadVerified",
        "importTransientSpaceVerified",
    ],
)
def test_missing_provenance_peak_or_budget_blocks(flag):
    data = host()
    data[flag] = False
    assert admission(data)["status"] == "HOST_RESOURCE_ADMISSION_FAILED"


@pytest.mark.parametrize("service", ["web", "proxy", "mysql", "mail", "ssh"])
def test_original_service_failure_blocks(service):
    data = host()
    data["services"][service] = "NOT_VERIFIED"
    assert "EXISTING_SERVICE_BLOCKER" in admission(data)["reasons"]


def test_no_extra_pg_or_remote_stress():
    for key in ["additionalPostgresInstances", "remoteLoadTestRequested"]:
        data = host()
        data[key] = 1
        assert "EXTRA_PG_OR_REMOTE_LOAD_TEST_REFUSED" in admission(data)["reasons"]


def binding():
    c = actual_shape()
    mapping = {k: {"launchReference": v["index"]} for k, v in IMAGES.items()}
    for service, key in [
        ("api", "api"),
        ("migrate", "api"),
        ("db", "db"),
        ("proxy", "proxy"),
    ]:
        c["services"][service]["image"] = mapping[key]["launchReference"]
        if service in {"api", "migrate"}:
            for name in ["LENSFLOW_SOURCE_SHA256", "S1_SOURCE_SHA"]:
                c["services"][service]["environment"][name] = SOURCE
    return c, mapping


def test_immutable_binding_adapter_retains_original_policy():
    c, m = binding()
    r = check_binding(c, m)
    assert r["implicitPullBuildAllowed"] is False
    assert r["connectionPool"] == {"size": 2, "maxOverflow": 0, "maximumPerWorker": 2}


@pytest.mark.parametrize(
    "fault",
    [
        "tag",
        "wrongId",
        "pool1",
        "publicPort",
        "build",
        "pull",
        "hostSocket",
        "oldSource",
    ],
)
def test_compose_identity_and_safety(fault):
    c, m = binding()
    if fault == "tag":
        c["services"]["db"]["image"] = "postgres:latest"
    if fault == "wrongId":
        c["services"]["db"]["image"] = IMAGES["proxy"]["index"]
    if fault == "pool1":
        for name in ("api", "migrate"):
            c["services"][name]["environment"]["DB_POOL_SIZE"] = "1"
    if fault == "publicPort":
        c["services"]["proxy"]["ports"][0]["host_ip"] = "0.0.0.0"
    if fault == "build":
        c["services"]["api"]["build"] = "."
    if fault == "pull":
        c["services"]["api"]["pull_policy"] = "always"
    if fault == "hostSocket":
        c["services"]["api"]["volumes"][0]["source"] = "/var/run/docker.sock"
    if fault == "oldSource":
        c["services"]["api"]["environment"]["LENSFLOW_SOURCE_SHA256"] = "f" * 64
    with pytest.raises(Refused):
        check_binding(c, m)


def imported():
    body = {
        "User": "",
        "Env": ["PATH=/usr/bin"],
        "Cmd": ["postgres"],
        "Entrypoint": ["docker-entrypoint.sh"],
        "WorkingDir": "/",
    }
    cfg = {
        "os": "linux",
        "architecture": "amd64",
        "config": body,
        "rootfs": {"type": "layers"},
    }
    original = {
        "configDigest": IMAGES["db"]["config"],
        "runtimeManifestDigest": IMAGES["db"]["manifest"],
        "rootfsDiffIds": ["sha256:" + "c" * 64],
        "configuration": configuration(cfg),
    }
    inspected = {
        "Id": IMAGES["db"]["index"],
        "Os": "linux",
        "Architecture": "amd64",
        "Config": body,
        "RootFS": {"Layers": original["rootfsDiffIds"]},
        "RepoTags": [],
        "RepoDigests": [],
    }
    return original, inspected, copy.deepcopy(original)


def test_empty_tags_and_digests_are_not_content_failure():
    a, i, b = imported()
    r = compare("db", a, i, b)
    assert r["launchReference"] == IMAGES["db"]["index"] and r["aliasIsLocatorOnly"]


@pytest.mark.parametrize("fault", ["config", "manifest", "layer", "arch", "id", "env"])
def test_image_mapping_content_failures(fault):
    a, i, b = imported()
    if fault == "config":
        b["configDigest"] = IMAGES["api"]["config"]
    if fault == "manifest":
        a["runtimeManifestDigest"] = IMAGES["api"]["manifest"]
    if fault == "layer":
        i["RootFS"]["Layers"] = ["sha256:" + "f" * 64]
    if fault == "arch":
        i["Architecture"] = "arm64"
    if fault == "id":
        i["Id"] = "sha256:" + "f" * 64
    if fault == "env":
        i["Config"]["Env"].append("JWT_SECRET_KEY=synthetic-forbidden")
    with pytest.raises(Refused):
        compare("db", a, i, b)


def test_fixed_archive_rejects_replacement_bytes(tmp_path):
    p = tmp_path / "image.tar"
    p.write_bytes(b"synthetic replacement")
    with pytest.raises(Refused, match="INTEGRITY"):
        verify_one(p, "postgres16.docker.tar")


def test_docker_archive_with_no_repo_tags(tmp_path):
    p = tmp_path / "image.tar"
    config_id, entries = make_archive(p)
    manifest = json.loads(entries["manifest.json"])
    manifest[0]["RepoTags"] = None
    entries["manifest.json"] = json.dumps(manifest).encode()
    q = tmp_path / "untagged.tar"
    with tarfile.open(q, "w") as tar:
        for name, data in entries.items():
            add(tar, name, data)
    assert verify_archive(q, config_id)["configDigest"] == config_id


def labels():
    return {
        "com.docker.compose.project": NS,
        "lensflow.s1.owner": OWNER,
        "lensflow.v2.source": SOURCE,
    }


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "unknown"),
        ("image", IMAGES["proxy"]["index"]),
        ("oomKilled", True),
        ("restartCount", 1),
        ("labels", {}),
        ("state", "unknown"),
    ],
)
def test_exact_owned_container_required(field, value):
    data = {
        "id": "a" * 64,
        "image": IMAGES["api"]["index"],
        "oomKilled": False,
        "restartCount": 0,
        "labels": labels(),
        "state": "running",
    }
    data[field] = value
    with pytest.raises(Refused):
        container(data, NS, OWNER, IMAGES["api"]["index"])


@pytest.mark.parametrize(
    "field,value",
    [
        ("name", "foreign_pgdata"),
        ("labels", {}),
        ("isLink", True),
        ("existingBeforeDeployment", True),
    ],
)
def test_new_volume_ownership_required(field, value):
    data = {
        "name": NS + "_pgdata",
        "labels": labels(),
        "isLink": False,
        "existingBeforeDeployment": False,
    }
    data[field] = value
    with pytest.raises(Refused):
        volume(data, NS, OWNER)


class Response:
    status_code = 200
    content = b"synthetic"
    is_redirect = False


class Client:
    def __init__(self, response):
        self.response, self.calls = response, 0

    def request(self, *_args, **kwargs):
        assert kwargs["follow_redirects"] is False
        self.calls += 1
        return self.response


def test_http_diagnostics_never_log_credentials():
    client = Client(Response())
    http = BoundedHTTP(client)
    http.call(
        "GET",
        "/api/v1/customer/orders/123",
        headers={"Authorization": "Bearer synthetic-sensitive-value"},
    )
    text = json.dumps(http.records)
    assert "synthetic-sensitive-value" not in text and "Authorization" not in text
    assert http.records[0]["expectedStatus"] == 200 and "{id}" in text


@pytest.mark.parametrize(
    "path",
    [
        "https://example.invalid",
        "//foreign",
        "/media?token=synthetic-secret",
        "/media?grant=secret",
        "/media?code=secret",
    ],
)
def test_url_credentials_or_foreign_target_refused(path):
    client = Client(Response())
    with pytest.raises(Refused):
        BoundedHTTP(client).call("GET", path)
    assert client.calls == 0


@pytest.mark.parametrize("fault", ["503", "redirect", "large", "budget"])
def test_http_failure_stops_without_retry(fault):
    response = Response()
    if fault == "503":
        response.status_code = 503
    if fault == "redirect":
        response.is_redirect = True
    if fault == "large":
        response.content = b"x" * 65537
    client = Client(response)
    http = BoundedHTTP(client, limit=1)
    if fault == "budget":
        http.call("GET", "/health")
    with pytest.raises(Refused):
        http.call("GET", "/health")
    assert client.calls == 1
