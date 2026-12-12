"""Pure safety fixtures. No Docker, systemctl, SQL, networking, or SSH is executed."""

import copy
import hashlib
import io
import json
import stat
import sys
import tarfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.staging_deploy_v3 import business_driver, daemon_launcher
from scripts.staging_deploy_v3 import remote_runtime as remote


@pytest.fixture
def scope():
    ns = "lensflow_s1_0123456789abcdef"
    return {
        "format": remote.FORMAT,
        "guardScope": {
            "namespace": ns,
            "owner": "s1-owned:" + "a" * 64,
            "root": "/opt/lensflow-staging-v3",
            "loopbackPort": 47115,
            "subnets": ["172.30.240.0/28", "172.30.240.16/28"],
        },
        "unitName": "lensflow-v3-0123456789abcdef.service",
        "sliceName": "lensflowv30123456789abcdef.slice",
        "sourceSHA256": remote.SOURCE,
        "candidate": {"bytes": remote.CANDIDATE_BYTES, "sha256": remote.CANDIDATE_SHA},
        "candidateManifestSHA256": "b" * 64,
        "operations": {
            "bytes": 10240,
            "sha256": "c" * 64,
            "files": [
                {"path": path, "bytes": 5, "sha256": "d" * 64, "mode": 0o644}
                for path in sorted(remote.OPS)
            ],
        },
        "images": {
            key: {
                "configDigest": "sha256:" + str(index) * 64,
                "localEngineImageId": "sha256:" + str(index + 3) * 64,
                "rootfsDiffIds": ["sha256:" + "e" * 64],
            }
            for index, key in enumerate(["lensflow-api", "postgres16", "nginx"], 1)
        },
        "mode": "deploy",
        "nonce": "e" * 32,
        "maxSessionSeconds": 1800,
        "windowExpiresUTC": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        "allowSyntheticDelivery": True,
        "businessContract": copy.deepcopy(remote.BUSINESS_CONTRACT),
    }


@pytest.mark.parametrize(
    "mutate",
    [
        lambda s: s.update(format="other"),
        lambda s: s["guardScope"].update(extra="forbidden"),
        lambda s: s["guardScope"].update(root="/opt/existing"),
        lambda s: s["guardScope"].update(namespace="lensflow_s1_wrong"),
        lambda s: s["guardScope"].update(owner="unknown"),
        lambda s: s["guardScope"].update(loopbackPort=5432),
        lambda s: s["guardScope"].update(subnets=["172.30.240.0/28"] * 2),
        lambda s: s["guardScope"].update(
            subnets=["172.30.240.0/24", "172.30.241.0/24"]
        ),
        lambda s: s.update(unitName="nginx.service"),
        lambda s: s.update(sliceName="system.slice"),
        lambda s: s.update(sourceSHA256="0" * 64),
        lambda s: s["candidate"].update(bytes=1),
        lambda s: s["candidate"].update(sha256="0" * 64),
        lambda s: s.update(candidateManifestSHA256="invalid"),
        lambda s: s.update(nonce="bad"),
        lambda s: s.update(mode="execute"),
        lambda s: s.update(maxSessionSeconds=1801),
        lambda s: s.update(maxSessionSeconds=True),
        lambda s: s.update(
            windowExpiresUTC=(datetime.now(UTC) - timedelta(seconds=1)).isoformat()
        ),
        lambda s: s.update(
            windowExpiresUTC=(datetime.now(UTC) + timedelta(hours=5)).isoformat()
        ),
        lambda s: s.update(windowExpiresUTC="2026-01-01T00:00:00"),
        lambda s: s["operations"].update(bytes=5 * 1024**2),
        lambda s: s["operations"]["files"].pop(),
        lambda s: s["operations"]["files"][0].update(path=".env"),
        lambda s: s["operations"]["files"][0].update(mode=0o777),
        lambda s: s["images"].pop("nginx"),
        lambda s: s["images"]["nginx"].update(configDigest="latest"),
        lambda s: s["images"]["nginx"].update(rootfsDiffIds=[]),
        lambda s: s.update(allowSyntheticDelivery=False),
        lambda s: s["businessContract"].update(maxOriginalPhotos=4),
    ],
)
def test_scope_rejects_unapproved_or_unbounded_changes(scope, mutate):
    mutate(scope)
    with pytest.raises(remote.RemoteRefused):
        remote.validate_scope(scope)


def test_valid_scope_has_twelve_operations_and_independent_window(scope):
    assert remote.validate_scope(scope) == 1800
    scope.update(
        mode="watch",
        maxSessionSeconds=3600,
        windowExpiresUTC=(datetime.now(UTC) + timedelta(seconds=31)).isoformat(),
    )
    assert 29 <= remote.validate_scope(scope) <= 31
    scope["mode"] = "deploy"
    scope["maxSessionSeconds"] = 1800
    with pytest.raises(remote.RemoteRefused, match="TOO_SHORT"):
        remote.validate_scope(scope)


@pytest.mark.parametrize(
    "name",
    [
        "../x",
        "/etc/passwd",
        "x/./y",
        "x//y",
        "x\\y",
        "C:/x",
        ".env",
        "x/.env.local",
        "x/key.pem",
        "db.sqlite",
        "photo.jpg",
        "",
    ],
)
def test_archive_member_path_refuses_escape_and_private_material(name):
    with pytest.raises(remote.RemoteRefused):
        remote.member_path(name)


def archive(path, rows):
    with tarfile.open(path, "w") as stream:
        for name, data, mode, kind in rows:
            info = tarfile.TarInfo(name)
            info.mode, info.type, info.size = mode, kind, len(data)
            stream.addfile(info, io.BytesIO(data) if kind == tarfile.REGTYPE else None)


def test_receive_create_only_hash_and_exact_size(tmp_path):
    target = tmp_path / "archive.tar"
    value = b"verified-data"
    remote.receive(
        io.BytesIO(value + b"next-frame"),
        target,
        len(value),
        hashlib.sha256(value).hexdigest(),
    )
    assert target.read_bytes() == value
    with pytest.raises(FileExistsError):
        remote.new_file(target, b"overwrite")
    with pytest.raises(remote.RemoteRefused, match="TRUNCATED"):
        remote.receive(io.BytesIO(b"x"), tmp_path / "short", 2, "0" * 64)
    with pytest.raises(remote.RemoteRefused, match="SHA_MISMATCH"):
        remote.receive(io.BytesIO(b"x"), tmp_path / "wrong", 1, "0" * 64)


def test_exact_regular_archive_preserves_sealed_public_mode(tmp_path):
    path, output = tmp_path / "small.tar", tmp_path / "out"
    output.mkdir()
    archive(path, [("public/a.py", b"ok", 0o644, tarfile.REGTYPE)])
    record = {
        "public/a.py": {
            "bytes": 2,
            "sha256": hashlib.sha256(b"ok").hexdigest(),
            "mode": 0o644,
        }
    }
    remote.extract_files(path, output, record, mandatory_modes=True)
    assert (output / "public/a.py").read_bytes() == b"ok"


@pytest.mark.parametrize(
    "rows",
    [
        [("public/a.py", b"", 0o644, tarfile.SYMTYPE)],
        [("public/a.py", b"", 0o644, tarfile.LNKTYPE)],
        [("public/a.py", b"", 0o644, tarfile.DIRTYPE)],
        [("public/a.py", b"ok", 0o755, tarfile.REGTYPE)],
        [("public/a.py", b"bad", 0o644, tarfile.REGTYPE)],
        [("public/extra.py", b"ok", 0o644, tarfile.REGTYPE)],
        [("public/a.py", b"ok", 0o644, tarfile.REGTYPE)] * 2,
        [],
    ],
)
def test_archive_rejects_links_directories_duplicates_extra_missing_or_mode(
    tmp_path, rows
):
    path, output = tmp_path / "small.tar", tmp_path / "out"
    output.mkdir()
    archive(path, rows)
    with pytest.raises(remote.RemoteRefused):
        remote.extract_files(
            path,
            output,
            {
                "public/a.py": {
                    "bytes": 2,
                    "sha256": hashlib.sha256(b"ok").hexdigest(),
                    "mode": 0o644,
                }
            },
            mandatory_modes=True,
        )


def test_candidate_manifest_binds_exact_members_image_identity_and_modes(
    tmp_path, scope
):
    payload = {
        path: b"x"
        for path in remote.PAYLOAD - {"MANIFEST.json", "README.md", "CHECKSUMS.sha256"}
    }
    value = {
        "format": "LENSFLOW_STAGING_RELEASE_CANDIDATE_V1",
        "sourceSHA256": remote.SOURCE,
        "images": copy.deepcopy(scope["images"]),
        "payloadFiles": {
            path: {"bytes": 1, "sha256": hashlib.sha256(b"x").hexdigest()}
            for path in payload
        },
    }
    raw = remote.encode(value)
    scope["candidateManifestSHA256"] = hashlib.sha256(raw).hexdigest()
    payload.update(
        {"MANIFEST.json": raw, "README.md": b"public", "CHECKSUMS.sha256": b"checksums"}
    )
    path = tmp_path / "tiny-candidate.tar"
    archive(
        path,
        [
            (name, data, 0o755 if name.endswith(".sh") else 0o644, tarfile.REGTYPE)
            for name, data in payload.items()
        ],
    )
    records, actual = remote.candidate_records(path, scope)
    assert actual == value and len(records) == 18
    assert records["config/deploy/staging-v2/init-db.sh"]["mode"] == 0o755
    scope["images"]["nginx"]["configDigest"] = "sha256:" + "f" * 64
    with pytest.raises(remote.RemoteRefused, match="IMAGE_IDENTITY"):
        remote.candidate_records(path, scope)


def test_daemon_args_never_configure_global_network_and_units_are_bounded(scope):
    args = daemon_launcher.daemon_arguments(scope)
    assert args[0] == "/opt/lensflow-staging-v3/engine/bin/dockerd"
    assert {
        "--iptables=false",
        "--ip6tables=false",
        "--ip-forward=false",
        "--ip-masq=false",
        "--bridge=none",
        "--feature=containerd-snapshotter=true",
        "--storage-driver=overlayfs",
    } <= set(args)
    assert not any("/var/lib/docker" in value or "tcp://" in value for value in args)
    service, slice_data = remote.unit_text(scope, "/usr/bin/python3")
    assert b"MemoryMax=805306368" in service and b"TasksMax=256" in service
    assert b"StartLimitBurst=3" in service and b"KillMode=control-group" in service
    assert b"MemoryMax=3221225472" in slice_data and b"MemorySwapMax=0" in slice_data
    with pytest.raises(remote.RemoteRefused):
        remote.unit_text(scope, "/tmp/python3")
    scope["unitName"] = "nginx.service"
    with pytest.raises(ValueError):
        daemon_launcher.daemon_arguments(scope)


def credentials(scope):
    return remote.runtime_credentials(
        scope, {key: image["configDigest"] for key, image in scope["images"].items()}
    )


def operator_payload(scope):
    private = credentials(scope)
    ns = scope["guardScope"]["namespace"]
    settings = {
        "APP_ENV": "staging",
        "NOTIFICATIONS_ENABLED": "false",
        "SMS_ENABLED": "false",
        "WECHAT_AUTH_ENABLED": "false",
        "AUTH_LEGACY_PASSWORD_ENABLED": "false",
        "STAGING_SYNTHETIC_LOGIN_ENABLED": "true",
        "DB_PG_NAME": ns + "_app",
        "DB_PG_USER": ns + "_app",
        "DB_PG_HOST": "db",
        "DB_POOL_SIZE": "2",
        "DB_MAX_OVERFLOW": "0",
    }
    return {
        "settings": settings,
        "accounts": private["accounts"],
        "scopeEnvironment": {
            "S1_NAMESPACE": ns,
            "S1_OWNER_MARKER": scope["guardScope"]["owner"],
            "S1_WORKERS": "1",
            "LENSFLOW_SOURCE_SHA256": remote.SOURCE,
        },
        "allowSyntheticDelivery": True,
    }


def test_private_credentials_exact_contract_and_operator_is_fixed(scope):
    private = credentials(scope)
    assert set(private) == {"environment", "accounts"}
    assert set(private["accounts"]) == set(remote.ROLES)
    assert len(private["environment"]) == 11
    assert len(private["environment"]["S1_JWT"]) == 96
    assert (
        private["environment"]["S1_SYNTHETIC_EXPIRES_AT"] == scope["windowExpiresUTC"]
    )
    payload = operator_payload(scope)
    business_driver.validate_input(payload)
    assert not any(
        "PASSWORD" in key or "TOKEN" in key or "JWT" in key
        for key in payload["scopeEnvironment"]
    )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p["scopeEnvironment"].update(JWT_SECRET_KEY="do-not-inject"),
        lambda p: p["scopeEnvironment"].update(S1_WORKERS="2"),
        lambda p: p["accounts"]["client"].update(role="admin"),
        lambda p: p["accounts"]["client"].update(email="actual@example.com"),
        lambda p: p["accounts"]["client"].update(password="weak"),
        lambda p: p["settings"].update(NOTIFICATIONS_ENABLED="true"),
        lambda p: p["settings"].update(DB_PG_NAME="existing"),
        lambda p: p.update(allowSyntheticDelivery=False),
    ],
)
def test_operator_rejects_unsafe_input_before_importing_database(scope, mutate):
    payload = operator_payload(scope)
    mutate(payload)
    with pytest.raises(ValueError):
        business_driver.validate_input(payload)


@pytest.fixture
def runner(scope, monkeypatch, tmp_path):
    class GuardRefused(RuntimeError):
        pass

    guard = SimpleNamespace(
        GuardRefused=GuardRefused, verify_container_cgroup=lambda *args: {"owned": True}
    )
    monkeypatch.setitem(sys.modules, "remote_guard", guard)
    value = remote.Runner(scope, lambda *_: None)
    value.root = tmp_path / "own-root"
    value.root.mkdir()
    value.mappings = {
        key: image["configDigest"] for key, image in scope["images"].items()
    }
    return value


def test_host_subprocess_environment_has_no_credentials_or_inherited_env(
    runner, monkeypatch
):
    calls = []
    monkeypatch.setenv("PRIVATE_PARENT_PASSWORD", "never-inherit")
    monkeypatch.setattr(
        remote.subprocess,
        "run",
        lambda args, **kwargs: (
            calls.append((args, kwargs))
            or SimpleNamespace(returncode=0, stdout=b"ok", stderr=b"")
        ),
    )
    assert runner.run(["info"], b"private-input") == b"ok"
    args, kwargs = calls[0]
    assert set(kwargs["env"]) == {"PATH", "LANG", "LC_ALL"}
    assert kwargs["input"] == b"private-input" and "private-input" not in str(args)
    assert kwargs["shell"] is False and kwargs["capture_output"] is True
    assert (
        "--host" in args
        and "unix:///opt/lensflow-staging-v3/engine/docker.sock" in args
    )


def test_deploy_operating_budget_reserves_cleanup_and_cleanup_has_own_budget(
    runner, monkeypatch
):
    runner.scope["maxSessionSeconds"] = 180
    runner.started = 0
    monkeypatch.setattr(remote.time, "monotonic", lambda: 91)
    with pytest.raises(remote.RemoteRefused, match="SESSION_TIME_LIMIT"):
        runner.run(["info"])
    runner.cleaning, runner.cleanup_started = True, 90
    monkeypatch.setattr(
        remote.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=b"ok", stderr=b""),
    )
    assert runner.run(["stop", "owned"]) == b"ok"


def container_rows(runner, service="api"):
    key = (
        "lensflow-api"
        if service == "api"
        else "postgres16"
        if service == "db"
        else "nginx"
    )
    memory, cpu, pids = remote.LIMITS[service]
    labels = {
        "com.docker.compose.project": runner.scope["guardScope"]["namespace"],
        "com.docker.compose.service": service,
        "lensflow.s1.owner": runner.scope["guardScope"]["owner"],
        "lensflow.v2.source": remote.SOURCE,
        "lensflow.deploy.generation": "v3",
    }
    return [
        labels,
        runner.mappings[key],
        runner.scope["images"][key]["configDigest"],
        "running",
        False,
        0,
        100,
        memory * 1024**2,
        memory * 1024**2,
        int(cpu * 1_000_000_000),
        pids,
        "70:70" if service == "db" else "10001:10001",
    ]


def wire_containers(runner, monkeypatch, rows, count=1, health="healthy"):
    def call(args, *unused, **kwargs):
        if args[0] == "ps":
            return ("\n".join("id" + str(i) for i in range(count))).encode()
        if args[2] == "{{json .State.Health.Status}}":
            return json.dumps(health).encode()
        return b"\n".join(json.dumps(row).encode() for row in rows)

    monkeypatch.setattr(runner, "run", call)


def test_actual_container_requires_exact_images_labels_resources_and_cgroup(
    runner, monkeypatch
):
    rows = container_rows(runner)
    seen = []
    runner.guard.verify_container_cgroup = lambda pid, scope: seen.append(pid)
    wire_containers(runner, monkeypatch, rows)
    assert runner.containers(healthy=True)[0]["service"] == "api" and seen == [100]
    wire_containers(runner, monkeypatch, rows, count=2)
    with pytest.raises(remote.RemoteRefused, match="DUPLICATE"):
        runner.containers()


@pytest.mark.parametrize(
    "index,value",
    [
        (1, "unknown"),
        (2, "sha256:" + "f" * 64),
        (4, True),
        (5, 1),
        (7, 1),
        (8, -1),
        (9, 2_000_000_000),
        (10, 1000),
        (11, "0:0"),
    ],
)
def test_container_identity_or_resource_mismatch_refused(
    runner, monkeypatch, index, value
):
    rows = container_rows(runner)
    rows[index] = value
    wire_containers(runner, monkeypatch, rows)
    with pytest.raises(remote.RemoteRefused):
        runner.containers()


def test_cleanup_allows_stopping_owned_oom_container_but_keeps_identity_checks(
    runner, monkeypatch
):
    rows = container_rows(runner)
    rows[4], rows[5], rows[7] = True, 3, 1
    wire_containers(runner, monkeypatch, rows)
    assert runner.containers(cleanup=True)[0]["oomKilled"] is True
    rows[0]["com.docker.compose.project"] = "another-project"
    with pytest.raises(remote.RemoteRefused, match="CONTAINER_OWNER_IMAGE"):
        runner.containers(cleanup=True)


def test_inspection_lists_all_containers_in_owned_daemon_without_project_filter(
    runner, monkeypatch
):
    calls = []

    def call(args, *unused, **kwargs):
        calls.append(args)
        return b""

    monkeypatch.setattr(runner, "run", call)
    assert runner.containers() == [] and calls == [["ps", "-aq"]]


def test_health_check_does_not_accept_stopped_container_or_extra_services(
    runner, monkeypatch
):
    monkeypatch.setattr(
        runner,
        "containers",
        lambda: [
            {"service": "api", "id": "api", "state": "running"},
            {"service": "db", "id": "db", "state": "running"},
        ],
    )
    with pytest.raises(remote.RemoteRefused, match="UNEXPECTED_OWNED_SERVICE"):
        runner.wait_health(["db"])
    monkeypatch.setattr(
        runner, "containers", lambda: [{"service": "db", "id": "db", "state": "exited"}]
    )
    monkeypatch.setattr(runner, "run", lambda *_: b'"healthy"')
    monkeypatch.setattr(remote.time, "sleep", lambda *_: None)
    with pytest.raises(remote.RemoteRefused, match="HEALTH_TIMEOUT"):
        runner.wait_health(["db"])


def owner_fixture(runner, monkeypatch):
    owner = runner.root / "owner.json"
    owner.write_bytes(
        remote.encode(
            {key: runner.scope["guardScope"][key] for key in ["namespace", "owner"]}
        )
    )
    original = Path.lstat
    monkeypatch.setattr(
        Path,
        "lstat",
        lambda path: (
            SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_uid=0)
            if path == owner
            else original(path)
        ),
    )


def test_stop_own_refuses_unowned_root_before_any_subprocess(runner, monkeypatch):
    calls = []
    monkeypatch.setattr(runner, "host", lambda *args, **kwargs: calls.append(args))
    monkeypatch.setattr(runner, "run", lambda *args, **kwargs: calls.append(args))
    result = runner.stop_own()
    assert result["rootOwnershipVerified"] is False and calls == []
    assert not (runner.root / "safety-stopped.json").exists()


def test_stop_own_does_not_stop_daemon_if_foreign_container_is_observed(
    runner, monkeypatch
):
    owner_fixture(runner, monkeypatch)
    rows = container_rows(runner)
    rows[0]["lensflow.s1.owner"] = "another-owner"
    wire_containers(runner, monkeypatch, rows)
    calls = []
    monkeypatch.setattr(runner, "host", lambda args, **kwargs: calls.append(args))
    result = runner.stop_own()
    assert result["ownUnitControl"] == "REFUSED_OBSERVED_FOREIGN_CONTAINER"
    assert result["persistentRestartBlock"] is True and calls == []
    assert result["volumesDeleted"] is False


@pytest.mark.parametrize(
    "bad_state,wrong_unit", [(False, False), (True, False), (False, True)]
)
def test_safety_stop_persists_flag_and_controls_only_full_hash_owned_unit(
    runner, monkeypatch, tmp_path, bad_state, wrong_unit
):
    owner_fixture(runner, monkeypatch)
    monkeypatch.setattr(remote.sys, "executable", "/usr/bin/python3")
    units = tmp_path / "units"
    units.mkdir()
    monkeypatch.setattr(remote, "SYSTEMD", units)
    for name, data in zip(
        [runner.scope["unitName"], runner.scope["sliceName"]],
        remote.unit_text(runner.scope, "/usr/bin/python3"),
        strict=True,
    ):
        (units / name).write_bytes(data + (b"foreign change" if wrong_unit else b""))
    original = Path.stat
    monkeypatch.setattr(
        Path,
        "stat",
        lambda path, **kwargs: (
            SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_uid=0)
            if path.parent == units
            else original(path, **kwargs)
        ),
    )
    if bad_state:
        (runner.root / "deployment-state.json").write_text("{")
    calls = []
    monkeypatch.setattr(runner, "containers", lambda **_: [])
    monkeypatch.setattr(runner, "host", lambda args, **kwargs: calls.append(args))
    result = runner.stop_own()
    assert result["persistentRestartBlock"] is True
    assert (
        json.loads((runner.root / "safety-stopped.json").read_text())["status"]
        == "SAFETY_STOPPED_REVIEW_REQUIRED"
    )
    if wrong_unit:
        assert (
            calls == []
            and result["ownUnitControl"] == "NOT_CONFIRMED_OWNER_AND_FULL_SHA"
        )
    else:
        assert calls == [
            ["/usr/bin/systemctl", "stop", runner.scope["unitName"]],
            ["/usr/bin/systemctl", "disable", runner.scope["unitName"]],
        ]
        assert result["ownUnitStopped"] and result["ownUnitDisabled"]
    assert result["volumesDeleted"] is False and result["otherProjectsTouched"] is False


def watch_snapshot():
    return {
        "observedAtUTC": "2026-10-31T00:00:00+00:00",
        "resources": {
            "samples": [
                {
                    "memAvailableBytes": available,
                    "oomKill": 3,
                    "swapIn": 0,
                    "swapOut": 0,
                    "swapUsedBytes": 0,
                }
                for available in (10 * 1024**3, 9 * 1024**3)
            ],
            "diskAvailableBytes": 44 * 1024**3,
            "cpuBusyPercent": 2.5,
        },
        "services": {"bulkySnapshotOnly": "not-public-" * 8192},
    }


def watch_fixture(runner, monkeypatch):
    runner.scope.update(mode="watch", maxSessionSeconds=10)
    (runner.root / "owner.json").write_bytes(
        remote.encode(
            {key: runner.scope["guardScope"][key] for key in ["namespace", "owner"]}
        )
    )
    (runner.root / "accepted.json").write_bytes(
        remote.encode({"sourceSHA256": remote.SOURCE, "mappings": runner.mappings})
    )
    (runner.root / "verification").mkdir()
    (runner.root / "verification/host-baseline.json").write_text("{}")
    runner.started = 0
    monkeypatch.setattr(remote.time, "monotonic", lambda: 1)
    monkeypatch.setattr(runner, "checkpoint", lambda *_: watch_snapshot())
    monkeypatch.setattr(
        runner,
        "containers",
        lambda **kwargs: [{"service": key} for key in ["api", "db", "proxy"]],
    )
    monkeypatch.setattr(remote.select, "select", lambda *args: ([args[0][0]], [], []))


def test_watch_normal_eof_retains_services_and_bounded_deadline_is_normal(
    runner, monkeypatch
):
    watch_fixture(runner, monkeypatch)
    assert (
        remote.watch(runner, io.BytesIO())["endReason"]
        == "WATCH_NORMAL_EOF_SERVICES_RETAINED"
    )
    monkeypatch.setattr(
        runner,
        "checkpoint",
        lambda *_: (_ for _ in ()).throw(remote.RemoteRefused("SESSION_TIME_LIMIT")),
    )
    assert (
        remote.watch(runner, io.BytesIO())["endReason"]
        == "WATCH_TIME_LIMIT_SERVICES_RETAINED"
    )


def test_watch_health_failure_is_not_hidden_as_normal_eof(runner, monkeypatch):
    watch_fixture(runner, monkeypatch)
    monkeypatch.setattr(
        runner,
        "checkpoint",
        lambda *_: (_ for _ in ()).throw(
            remote.RemoteRefused("ACTUAL_HOST_RESOURCE_FAILURE")
        ),
    )
    with pytest.raises(remote.RemoteRefused, match="ACTUAL_HOST_RESOURCE_FAILURE"):
        remote.watch(runner, io.BytesIO())


def test_full_hour_watch_validates_every_sample_with_bounded_public_output(
    scope, runner, monkeypatch
):
    watch_fixture(runner, monkeypatch)
    scope["maxSessionSeconds"] = 3600
    now, frames, compared = [0.0], [], []
    snapshot = watch_snapshot()
    rows = {
        str(index) * 64: container_rows(runner, service)
        for index, service in enumerate(("api", "db", "proxy"), 1)
    }

    def docker(args, *unused, **kwargs):
        if args[0] == "ps":
            return "\n".join(rows).encode()
        if args[2] == "{{json .State.Health.Status}}":
            return b'"healthy"'
        return b"\n".join(json.dumps(row).encode() for row in rows[args[-1]])

    def compare(before, after, guard_scope):
        assert before == {} and after is snapshot and guard_scope == scope["guardScope"]
        compared.append(now[0])

    def select(streams, _write, _error, timeout):
        assert 0 < timeout <= 15
        now[0] += timeout
        return [], [], []

    def emit(kind, value):
        frames.append(
            b"LENSFLOW_V3_FRAME "
            + remote.encode({"nonce": scope["nonce"], "kind": kind, "value": value})
        )

    monkeypatch.setattr(remote.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(remote.select, "select", select)
    monkeypatch.setattr(runner, "checkpoint", remote.Runner.checkpoint.__get__(runner))
    monkeypatch.setattr(runner, "containers", remote.Runner.containers.__get__(runner))
    monkeypatch.setattr(remote, "Runner", lambda *_: runner)
    monkeypatch.setattr(runner, "run", docker)
    monkeypatch.setattr(runner.guard, "snapshot", lambda *_: snapshot, raising=False)
    monkeypatch.setattr(runner.guard, "compare", compare, raising=False)
    runner.emit = emit
    remote.main(scope, io.BytesIO(), emit)

    envelopes = [json.loads(frame.split(b" ", 1)[1]) for frame in frames]
    events = [frame["value"] for frame in envelopes if frame["kind"] == "public"]
    assert now[0] == 3600 and len(compared) == len(events) == 240
    assert len(frames) == 242 and len(frames) < 512
    assert sum(map(len, frames)) < 2 * 1024**2
    assert all(len(frame) <= 6144 for frame in frames)
    assert all(
        b"bulkySnapshotOnly" not in frame and b"not-public-" not in frame
        for frame in frames
    )
    assert all(len(event["containers"]) == 3 for event in events)
    guard = events[0]["guard"]
    assert (
        guard["snapshotSHA256"] == hashlib.sha256(remote.encode(snapshot)).hexdigest()
    )
    assert guard["minMemAvailableBytes"] == 9 * 1024**3
    assert (
        guard["diskAvailableBytes"] == 44 * 1024**3 and guard["cpuBusyPercent"] == 2.5
    )
    assert guard["latest"] == {
        "oomKill": 3,
        "swapIn": 0,
        "swapOut": 0,
        "swapUsedBytes": 0,
    }
    assert envelopes[-1]["value"] == {
        "status": "VERIFIED_REMOTE_WATCH_COMPLETED",
        "endReason": "WATCH_TIME_LIMIT_SERVICES_RETAINED",
    }


def test_watch_refuses_oversized_event_before_public_emission(runner, monkeypatch):
    watch_fixture(runner, monkeypatch)
    frames = []
    runner.emit = lambda kind, value: frames.append((kind, value))
    monkeypatch.setattr(
        runner,
        "containers",
        lambda **_: [
            {"service": service, "id": "f" * 6144} for service in ("api", "db", "proxy")
        ],
    )
    with pytest.raises(remote.RemoteRefused, match="WATCH_EVENT_OUTPUT_BUDGET"):
        remote.watch(runner, io.BytesIO())
    assert [kind for kind, _ in frames] == ["ready"]


def test_watch_unexpected_stdin_invokes_owned_cleanup(scope, runner, monkeypatch):
    watch_fixture(runner, monkeypatch)
    frames, stopped = [], []
    monkeypatch.setattr(remote, "Runner", lambda *_: runner)
    monkeypatch.setattr(
        runner, "stop_own", lambda: stopped.append(True) or {"owned": True}
    )
    remote.main(
        scope,
        io.BytesIO(b"unexpected"),
        lambda kind, value: frames.append((kind, value)),
    )
    assert stopped == [True]
    assert frames[-1] == (
        "result",
        {
            "status": "SAFETY_STOPPED",
            "reason": "WATCH_UNEXPECTED_STDIN_DATA",
            "cleanup": {"owned": True},
        },
    )


def test_watch_broken_native_pipe_keeps_successful_services(scope, runner, monkeypatch):
    scope["mode"] = "watch"
    called = []
    monkeypatch.setattr(remote, "Runner", lambda *_: runner)
    monkeypatch.setattr(
        remote, "watch", lambda *_: {"status": "WATCH_NORMAL_EOF_SERVICES_RETAINED"}
    )
    monkeypatch.setattr(runner, "stop_own", lambda: called.append(True))
    remote.main(
        scope, io.BytesIO(), lambda *_: (_ for _ in ()).throw(BrokenPipeError())
    )
    assert called == []


def test_cleanup_exception_still_emits_fixed_public_result(scope, runner, monkeypatch):
    scope["mode"] = "watch"
    monkeypatch.setattr(remote, "Runner", lambda *_: runner)
    monkeypatch.setattr(
        remote,
        "watch",
        lambda *_: (_ for _ in ()).throw(ValueError("private-sql-password")),
    )
    monkeypatch.setattr(
        runner,
        "stop_own",
        lambda: (_ for _ in ()).throw(ValueError("private-cleanup-password")),
    )
    emitted = []
    remote.main(scope, io.BytesIO(), lambda kind, value: emitted.append((kind, value)))
    assert len(emitted) == 1
    assert emitted[0][1]["reason"] == "REMOTE_OPERATION_REFUSED"
    assert (
        emitted[0][1]["cleanup"]["status"] == "SAFE_STOP_NOT_CONFIRMED_REVIEW_REQUIRED"
    )
    assert "private" not in str(emitted)


def test_explicit_marker_blocks_daemon_start_even_after_process_restart(
    scope, monkeypatch, tmp_path
):
    monkeypatch.setattr(daemon_launcher.os, "geteuid", lambda: 0, raising=False)
    marker = tmp_path / "safety-stopped.json"
    marker.write_text('{"status":"SAFETY_STOPPED_REVIEW_REQUIRED"}')
    original = daemon_launcher.Path
    monkeypatch.setattr(
        daemon_launcher,
        "Path",
        lambda value: (
            tmp_path if value == scope["guardScope"]["root"] else original(value)
        ),
    )
    monkeypatch.setattr(
        daemon_launcher.subprocess,
        "Popen",
        lambda *_args, **_kwargs: pytest.fail("daemon must not start"),
    )
    with pytest.raises(ValueError, match="PERSISTENT_SAFETY_STOP"):
        daemon_launcher.launch(scope)
