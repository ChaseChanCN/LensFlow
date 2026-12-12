"""Pure Engine fixtures; no actual daemon, SSH, database or filesystem collection."""

import copy
import json
import stat
from types import SimpleNamespace

import pytest

from scripts.staging_deploy_v3 import engine_resource_program as p
from scripts.staging_deploy_v3 import native_engine_resources as native


@pytest.fixture
def sample(monkeypatch):
    info = {k: "value" for k in p.FIELDS["info"]}
    info.update(
        ID="fixture-engine",
        DockerRootDir="/var/lib/docker",
        OSType="linux",
        Architecture="x86_64",
        Containers=0,
        ContainersRunning=0,
        ContainersStopped=0,
        Images=0,
        NCPU=4,
        MemTotal=16 * 1024**3,
    )
    data = {
        "/version": {
            "Version": "29.0.0",
            "ApiVersion": "1.52",
            "MinAPIVersion": "1.44",
            "Os": "linux",
            "Arch": "amd64",
        },
        "/info": info,
        "/containers/json?all=1": [],
        "/networks": [],
        "/volumes": {"Volumes": None, "Warnings": None},
    }
    calls = []

    def get(endpoint, api=None):
        calls.append((endpoint, api))
        value = data[endpoint]
        if isinstance(value, Exception):
            raise value
        return copy.deepcopy(value)

    monkeypatch.setattr(p, "get", get)
    monkeypatch.setattr(
        p,
        "platform",
        SimpleNamespace(
            node=lambda: "iZ7xvc6kgcbss4vkj304raZ", machine=lambda: "x86_64"
        ),
    )
    monkeypatch.setattr(
        p,
        "os",
        SimpleNamespace(
            geteuid=lambda: 0,
            lstat=lambda _: SimpleNamespace(st_mode=stat.S_IFSOCK | 0o660, st_uid=0),
            statvfs=lambda _: SimpleNamespace(f_bavail=12 * 1024**3, f_frsize=1),
            stat=lambda _: SimpleNamespace(st_dev=1),
        ),
    )
    return data, calls


def collect():
    result = p.initial()
    p.collect(result)
    return result


def test_empty_engine_is_real_complete_result_with_negotiated_api(sample):
    _, calls = sample
    result = collect()
    assert result["status"] == "ENGINE_RESOURCE_INVENTORY_VERIFIED"
    assert result["systemEngineVerified"] and result["inventoryComplete"]
    assert (
        result["namespaceConflict"] is False
        and result["writeAdmission"] == "NOT_AUTHORIZED"
    )
    assert all(result[k]["count"] == 0 for k in ["containers", "networks", "volumes"])
    assert calls == [
        ("/version", None),
        ("/info", "1.52"),
        ("/containers/json?all=1", "1.52"),
        ("/networks", "1.52"),
        ("/volumes", "1.52"),
    ]
    result["nonce"] = "a" * 32
    assert (
        native.parse_observation((native.FRAME + json.dumps(result)).encode(), "a" * 32)
        == result
    )


def test_unknown_container_is_recorded_without_commands_or_secrets(sample):
    data, _ = sample
    data["/info"]["Containers"] = 1
    data["/containers/json?all=1"] = [
        {
            "Id": "a" * 64,
            "Names": ["/other"],
            "State": "running",
            "ImageID": "sha256:" + "b" * 64,
            "Labels": None,
            "Command": "secret-not-exported",
            "Env": ["SECRET=not-exported"],
        }
    ]
    result = collect()
    assert result["unknownOwnershipCount"] == 1
    assert result["containers"]["count"] == 1
    assert "not-exported" not in json.dumps(result)
    assert result["writeAdmission"] == "NOT_AUTHORIZED"


def test_namespace_collision_is_explicit(sample):
    data, _ = sample
    data["/volumes"] = {
        "Volumes": [{"Name": p.TARGET + "_pgdata", "Driver": "local", "Labels": {}}]
    }
    assert collect()["namespaceConflict"] is True


@pytest.mark.parametrize(
    "kind,endpoint",
    [
        ("containers", "/containers/json?all=1"),
        ("networks", "/networks"),
        ("volumes", "/volumes"),
    ],
)
@pytest.mark.parametrize(
    "reason",
    ["ENGINE_PERMISSION_DENIED", "ENGINE_RESPONSE_TRUNCATED", "ENGINE_QUERY_FAILED"],
)
def test_failed_lists_never_become_empty_or_clear_collisions(
    sample, kind, endpoint, reason
):
    data, _ = sample
    data[endpoint] = p.Refused(reason)
    result = collect()
    assert result[kind]["count"] is None and result[kind]["status"] == "NOT_VERIFIED"
    assert result[kind]["errorCode"] == reason
    assert not result["inventoryComplete"] and result["namespaceConflict"] == "UNKNOWN"


def test_record_cap_preserves_count_and_truncation():
    rows = [{"Name": str(i), "Driver": "local", "Labels": {}} for i in range(129)]
    result = p.project("volumes", {"Volumes": rows})
    assert (
        result["count"] == 129 and len(result["records"]) == 128 and result["truncated"]
    )
    assert result["status"] == "TRUNCATED"


@pytest.mark.parametrize(
    "value", [{}, None, {"Volumes": [], "Warnings": ["do-not-persist-warning"]}]
)
def test_unknown_volume_response_is_not_empty(value):
    with pytest.raises(p.Refused):
        p.project("volumes", value)


def test_container_count_changes_are_not_complete(sample):
    data, _ = sample
    data["/info"]["Containers"] = 2
    result = collect()
    assert (
        result["errorCode"] == "ENGINE_RESOURCE_COUNT_CHANGED"
        and not result["inventoryComplete"]
    )


def test_missing_engine_identity_and_low_disk_are_explicit(sample, monkeypatch):
    data, _ = sample
    del data["/info"]["ID"]
    monkeypatch.setattr(
        p.os, "statvfs", lambda _: SimpleNamespace(f_bavail=1, f_frsize=1)
    )
    result = collect()
    assert not result["systemEngineVerified"] and not result["inventoryComplete"]
    assert result["engine"]["missingFields"] == ["ID"]
    assert not result["disk"]["engineFilesystem"]["meetsPlanningReserve"]


@pytest.mark.parametrize(
    "endpoint",
    [
        "/containers/create",
        "/containers/x/json",
        "/containers/x/logs",
        "http://example.com/info",
    ],
)
def test_non_allowlisted_requests_never_open_socket(endpoint, monkeypatch):
    monkeypatch.setattr(p, "UnixHTTP", lambda: pytest.fail("must not connect"))
    with pytest.raises(p.Refused):
        p.get(endpoint)


def test_http_uses_only_get_and_closes_without_retaining_raw_data(monkeypatch):
    calls = []
    response = SimpleNamespace(
        status=200,
        getheader=lambda *a: "identity",
        read=lambda _: b'{"ApiVersion":"1.52"}',
    )
    client = SimpleNamespace(
        request=lambda *a: calls.append(a),
        getresponse=lambda: response,
        close=lambda: calls.append(("closed",)),
    )
    monkeypatch.setattr(p, "UnixHTTP", lambda: client)
    assert p.get("/version") == {"ApiVersion": "1.52"}
    assert calls == [("GET", "/version"), ("closed",)]


@pytest.mark.parametrize(
    "failure,code",
    [
        (PermissionError(), "SYSTEM_SOCKET_PERMISSION_DENIED"),
        (FileNotFoundError(), "SYSTEM_SOCKET_UNAVAILABLE"),
    ],
)
def test_socket_errors_are_explicit_before_api(sample, monkeypatch, failure, code):
    monkeypatch.setattr(p.os, "lstat", lambda _: (_ for _ in ()).throw(failure))
    with pytest.raises(p.Refused, match=code):
        collect()
    assert sample[1] == []


def test_program_is_self_contained_and_not_deployment():
    compile(p.PROGRAM, "sealed-engine-resources", "exec")
    assert "# LOCAL_ONLY" not in p.PROGRAM
    assert '"POST"' not in p.PROGRAM and '"DELETE"' not in p.PROGRAM
    assert "create_all" not in p.PROGRAM and "subprocess" not in p.PROGRAM


def test_oversized_frame_preserves_identity_and_reports_unknown_not_empty(
    monkeypatch, capsys
):
    def collect_large(result):
        result["nonce"] = "a" * 32
        result["identity"] = {
            "hostname": "iZ7xvc6kgcbss4vkj304raZ",
            "uid": 0,
            "architecture": "x86_64",
        }
        result["containers"] = {"blob": "x" * 70000}

    monkeypatch.setattr(p, "collect", collect_large)
    monkeypatch.setattr(
        p,
        "signal",
        SimpleNamespace(SIGALRM=14, signal=lambda *a: None, alarm=lambda *a: None),
    )
    p.main()
    wire = capsys.readouterr().out
    # Normal execution substitutes the nonce in the sealed source before main.
    wire = wire.replace("__NONCE__", "a" * 32)
    result = native.parse_observation(wire.encode(), "a" * 32)
    assert result["errorCode"] == "PROJECTED_OUTPUT_TRUNCATED"
    assert (
        result["inventoryComplete"] is False
        and result["namespaceConflict"] == "UNKNOWN"
    )
    assert len(wire.encode()) < 65536
