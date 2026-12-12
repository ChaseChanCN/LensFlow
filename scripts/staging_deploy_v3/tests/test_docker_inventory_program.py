"""Execute the actual inventory functions with fake OS/command surfaces only."""

import ast
import base64
import io
import json
import stat
import subprocess
from types import SimpleNamespace

import pytest

from scripts.staging_deploy_v3 import docker_inventory_program as inventory
from scripts.staging_deploy_v3 import native_docker_inventory as native

TEST_NONCE = "a" * 32


@pytest.fixture
def program():
    namespace = {"__name__": "inventory_test"}
    source = inventory.PROGRAM.replace("__NONCE__", TEST_NONCE)
    exec(compile(source, "fixed_inventory", "exec"), namespace)  # noqa: S102 -- Fixed local source; all runtime OS surfaces are mocked.
    return namespace


def properties(unit, **changes):
    values = {
        "Id": unit,
        "LoadState": "not-found",
        "ActiveState": "inactive",
        "SubState": "dead",
    }
    values.update(changes)
    return "\n".join(f"{key}={value}" for key, value in values.items()) + "\n"


class Selector:
    def __init__(self):
        self.values = {}

    def register(self, stream, event, label):
        self.values[stream] = SimpleNamespace(fileobj=stream, data=label)

    def get_map(self):
        return self.values

    def select(self, timeout):
        assert 0 < timeout <= 0.1
        return [(entry, 0) for entry in list(self.values.values())]

    def unregister(self, stream):
        del self.values[stream]

    def close(self):
        self.values.clear()


class Stream:
    def __init__(self, fd):
        self.fd = fd
        self.closed = False

    def fileno(self):
        return self.fd

    def close(self):
        self.closed = True


class Process:
    pid = 123456

    def __init__(self, code=0):
        self.stdout, self.stderr = Stream(10), Stream(11)
        self.returncode = None
        self.code = code

    def poll(self):
        return self.returncode

    def wait(self, timeout):
        assert 0 < timeout <= 3
        self.returncode = self.code
        return self.code


class Entries:
    def __init__(self, names):
        self.names = names

    def __enter__(self):
        return iter(SimpleNamespace(name=name) for name in self.names)

    def __exit__(self, *unused):
        return False


@pytest.fixture
def surfaces(program):
    calls = SimpleNamespace(
        commands=[],
        reads=[],
        links=[],
        stats=[],
        sockets=[],
        kills=[],
        alarms=[],
        handlers=[],
    )
    files = {
        "/proc/sys/kernel/random/boot_id": b"bd0a6396-67e4-4228-ab46-04ae9b6048d7\n",
        "/proc/41/comm": b"nginx\n",
        "/proc/42/comm": b"dockerd\n",
        "/proc/43/comm": b"containerd\n",
        "/proc/42/cgroup": b"0::/system.slice/docker.service\n",
        "/proc/43/cgroup": b"0::/system.slice/containerd.service\n",
    }
    chunks = {}
    outputs = {unit: properties(unit) for unit in program["UNIT_IDS"]}

    def open_read(path, mode):
        assert mode == "rb" and path in files
        calls.reads.append(path)
        value = files[path]
        if isinstance(value, Exception):
            raise value
        return io.BytesIO(value)

    def metadata(path, **kwargs):
        calls.stats.append((path, kwargs))
        assert path in {"/usr/bin/systemctl", "/bin/systemctl", "/proc/42", "/proc/43"}
        return SimpleNamespace(st_mode=stat.S_IFREG | 0o755, st_uid=0, st_gid=0)

    def link(path):
        calls.links.append(path)
        assert path in {"/proc/42/exe", "/proc/43/exe"}
        return "/usr/bin/" + ("dockerd" if path == "/proc/42/exe" else "containerd")

    def socket_metadata(path):
        calls.sockets.append(path)
        assert path in program["SOCKET_PATHS"]
        if path != "/run/docker.sock":
            raise FileNotFoundError()
        return SimpleNamespace(
            st_mode=stat.S_IFSOCK | 0o660, st_uid=0, st_gid=999, st_dev=5, st_ino=1234
        )

    def popen(argv, **kwargs):
        assert argv == [
            "/usr/bin/systemctl",
            "show",
            "--no-pager",
            "--property=" + ",".join(program["PROPERTIES"]),
            argv[-1],
        ]
        assert argv[-1] in program["UNIT_IDS"]
        assert kwargs["shell"] is False and kwargs["start_new_session"] is True
        assert kwargs["cwd"] == "/" and kwargs["env"] == program["ENV"]
        assert kwargs["stdin"] is subprocess.DEVNULL
        calls.commands.append((argv, kwargs))
        chunks.update(
            {10: [outputs[argv[-1]].encode(), b""], 11: [b"raw-secret-stderr", b""]}
        )
        return Process()

    program["open"] = open_read
    program["platform"] = SimpleNamespace(
        node=lambda: program["HOST"], machine=lambda: "x86_64", system=lambda: "Linux"
    )
    program["time"] = SimpleNamespace(monotonic=lambda: 10.0)
    program["signal"] = SimpleNamespace(
        SIGALRM=14,
        SIGKILL=9,
        signal=lambda number, handler: calls.handlers.append((number, handler)),
        alarm=lambda value: calls.alarms.append(value),
    )
    program["os"] = SimpleNamespace(
        geteuid=lambda: 0,
        getegid=lambda: 0,
        stat=metadata,
        access=lambda path, mode: True,
        X_OK=1,
        scandir=lambda path: Entries(["self", "41", "42", "43"]),
        readlink=link,
        lstat=socket_metadata,
        read=lambda fd, limit: chunks[fd].pop(0),
        killpg=lambda pid, number: calls.kills.append((pid, number)),
    )
    program["selectors"] = SimpleNamespace(DefaultSelector=Selector, EVENT_READ=1)
    program["subprocess"] = SimpleNamespace(
        Popen=popen,
        PIPE=subprocess.PIPE,
        DEVNULL=subprocess.DEVNULL,
        TimeoutExpired=subprocess.TimeoutExpired,
        SubprocessError=subprocess.SubprocessError,
    )
    return SimpleNamespace(calls=calls, files=files, chunks=chunks, outputs=outputs)


def frame(capsys):
    text = capsys.readouterr().out
    assert text.startswith(inventory.FRAME) and text.count("\n") == 1
    value = json.loads(text[len(inventory.FRAME) :])
    assert value["remoteStateWrites"] == 0

    def walk(item):
        if isinstance(item, dict):
            assert set(item) <= inventory.PUBLIC_KEYS
            for key, child in item.items():
                if key in inventory.FALSE_CONTROLS:
                    assert child is False
                if key in inventory.TRUE_CONTROLS:
                    assert child is True
                walk(child)
        elif isinstance(item, list):
            for child in item:
                walk(child)

    walk(value)
    return value, text


def test_program_fits_native_command_and_contains_only_read_only_surfaces(program):
    source = inventory.PROGRAM.encode()
    assert len(source) <= 18000
    payload = base64.b64encode(source.replace(b"__NONCE__", b"a" * 32)).decode()
    command = (
        "/usr/bin/python3 -c \"import base64;exec(base64.b64decode('"
        + payload
        + "'))\""
    )
    assert (
        len(subprocess.list2cmdline(["ssh.exe", "-T", "root@8.138.5.87", command]))
        < 32767
    )
    tree = ast.parse(inventory.PROGRAM)
    imported = {
        name.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for name in node.names
    }
    assert imported == {
        "datetime",
        "json",
        "os",
        "platform",
        "re",
        "selectors",
        "signal",
        "stat",
        "subprocess",
        "sys",
        "time",
    }
    assert program["FRAME"] == inventory.FRAME and program["SCOPE"] == inventory.SCOPE
    assert set(program["SOCKET_PATHS"]) == {
        "/run/docker.sock",
        "/var/run/docker.sock",
        "/run/containerd/containerd.sock",
        "/var/run/containerd/containerd.sock",
        "/opt/lensflow-staging-v3/engine/docker.sock",
        "/opt/lensflow-staging-s1-20261024/docker.sock",
    }
    assert len(program["SOCKET_PATHS"]) == 6


def test_actual_main_records_active_units_without_starting_docker(
    program, surfaces, capsys
):
    surfaces.outputs["docker.service"] = properties(
        "docker.service",
        LoadState="loaded",
        ActiveState="active",
        SubState="running",
        NRestarts="2",
        MainPID="42",
        FragmentPath="/usr/lib/systemd/system/docker.service",
        UnitFileState="enabled",
        Names="docker.service",
        ControlGroup="/system.slice/docker.service",
    )
    assert program["main"]() == 0
    value, text = frame(capsys)
    assert value["status"] == "VERIFIED_BOUNDED_DOCKER_INVENTORY"
    rows = value["units"]["records"]
    assert [row["unit"] for row in rows] == list(program["UNIT_IDS"])
    assert rows[0]["properties"]["LoadState"] == "loaded"
    assert rows[0]["properties"]["ActiveState"] == "active"
    assert (
        rows[0]["properties"]["NRestarts"] == 2
        and rows[0]["restartCounterPresent"] is True
    )
    assert (
        rows[1]["restartCounterPresent"] is False
        and "NRestarts" not in rows[1]["properties"]
    )
    assert len(surfaces.calls.commands) == 3 and surfaces.calls.alarms == [60, 0]
    assert surfaces.calls.kills == [] and "raw-secret-stderr" not in text
    assert value["processes"]["complete"] is True
    assert [row["comm"] for row in value["processes"]["records"]] == [
        "dockerd",
        "containerd",
    ]
    assert value["processes"]["records"][0]["cgroupUnits"] == ["docker.service"]
    assert value["processes"]["records"][0]["cgroupSlices"] == ["system.slice"]
    assert value["processes"]["records"][0]["cgroupV2"] is True
    assert surfaces.calls.links == ["/proc/42/exe", "/proc/43/exe"]
    assert "/proc/41/cgroup" not in surfaces.calls.reads
    assert all(
        not path.endswith(("cmdline", "environ")) for path in surfaces.calls.reads
    )
    assert surfaces.calls.sockets == list(program["SOCKET_PATHS"])
    assert value["sockets"]["records"][0]["socket"] is True


@pytest.mark.parametrize(
    "load,active,sub",
    [
        ("not-found", "inactive", "dead"),
        ("loaded", "inactive", "dead"),
        ("masked", "inactive", "dead"),
    ],
)
def test_unit_states_are_observations_not_deployment_admission(
    program, load, active, sub
):
    row = program["parse_properties"](
        properties("docker.socket", LoadState=load, ActiveState=active, SubState=sub),
        "docker.socket",
    )
    assert row["status"] == "UNIT_PROPERTIES_RECORDED"
    assert (
        row["properties"]["LoadState"] == load
        and row["properties"]["ActiveState"] == active
    )
    assert (
        row["restartCounterPresent"] is False and "NRestarts" not in row["properties"]
    )


def test_common_missing_fields_remain_missing_without_fake_values(program):
    row = program["parse_properties"](
        "Id=docker.service\nLoadState=loaded\n", "docker.service"
    )
    assert row["status"] == "UNIT_PROPERTIES_INCOMPLETE"
    assert row["properties"] == {"Id": "docker.service", "LoadState": "loaded"}
    assert {"ActiveState", "SubState", "NRestarts", "MainPID"} <= set(
        row["missingProperties"]
    )
    assert row["restartCounterPresent"] is False


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Id=docker.service\nId=docker.service",
        "Unexpected=raw-secret",
        "raw-secret-without-equals",
        "NRestarts=raw-secret",
        "NRestarts=-1",
        "NRestarts=",
        "MainPID=1.2",
        "MainPID=999999999999999999999999",
        "LoadState=bad=value",
        "ActiveState=",
        "SubState=inactive ",
        "Id=raw-secret/invalid",
        "Names=a.service a.service",
        "FragmentPath=raw-secret-relative",
        "ControlGroup=/bad\x00path",
    ],
)
def test_malformed_or_duplicate_properties_have_fixed_errors(program, text):
    with pytest.raises(program["FixedFailure"]) as error:
        program["parse_properties"](text, "docker.service")
    assert str(error.value) in program["ERROR_CODES"]
    assert "raw-secret" not in str(error.value)


def test_component_failures_keep_other_units_and_do_not_export_raw_values(
    program, surfaces, capsys
):
    surfaces.outputs["docker.service"] = "Id=docker.service\nId=raw-secret"
    assert program["main"]() == 2
    value, text = frame(capsys)
    assert value["status"] == "PARTIAL_BOUNDED_DOCKER_INVENTORY"
    rows = value["units"]["records"]
    assert (
        rows[0]["status"] == "UNIT_QUERY_FAILED"
        and rows[0]["restartCounterPresent"] is None
    )
    assert rows[1]["status"] == rows[2]["status"] == "UNIT_PROPERTIES_RECORDED"
    assert (
        value["processes"]["complete"] is True and len(value["sockets"]["records"]) == 6
    )
    assert "raw-secret" not in text


def test_process_scan_failure_keeps_all_unit_results_and_collects_socket_metadata(
    program, surfaces, capsys
):
    def unavailable(path):
        raise PermissionError("raw-secret-proc-permission")

    program["os"].scandir = unavailable
    assert program["main"]() == 2
    value, text = frame(capsys)
    assert value["units"]["status"] == "UNIT_METADATA_COLLECTED"
    assert len(value["units"]["records"]) == 3
    assert value["processes"]["status"] == "PROCESS_SCAN_PARTIAL"
    assert value["processes"]["complete"] is False
    assert len(value["sockets"]["records"]) == 6 and "raw-secret" not in text


@pytest.mark.parametrize("mismatch", ["hostname", "uid", "architecture", "system"])
def test_identity_mismatch_precedes_any_unit_process_or_socket_collection(
    program, surfaces, capsys, mismatch
):
    if mismatch == "uid":
        program["os"].geteuid = lambda: 1000
    elif mismatch == "system":
        program["platform"].system = lambda: "Windows"
    else:
        setattr(
            program["platform"],
            "node" if mismatch == "hostname" else "machine",
            lambda: "wrong",
        )
    assert program["main"]() == 2
    value, _ = frame(capsys)
    assert value["status"] == "EXPECTED_REMOTE_IDENTITY_MISMATCH"
    assert (
        surfaces.calls.commands == surfaces.calls.reads == surfaces.calls.sockets == []
    )


def test_global_alarm_emits_one_partial_frame_and_preserves_units(
    program, surfaces, capsys
):
    def interrupted(component):
        component["status"] = "PROCESS_SCAN_COLLECTING"
        raise program["InventoryTimeout"]()

    program["collect_processes"] = interrupted
    assert program["main"]() == 2
    value, _ = frame(capsys)
    assert value["status"] == "REMOTE_DOCKER_INVENTORY_TIME_BUDGET_STOP"
    assert len(value["units"]["records"]) == 3
    assert (
        value["processes"]["complete"] is False
        and value["exceptionDetailRedacted"] is True
    )
    assert surfaces.calls.alarms == [60, 0]


@pytest.mark.parametrize("failure", ["timeout", "output", "alarm"])
def test_command_deadline_and_output_budget_only_kill_the_owned_systemctl_child(
    program, surfaces, failure
):
    if failure == "timeout":
        clock = iter([0.0, 4.0])
        program["time"].monotonic = lambda: next(clock)
    elif failure == "output":

        def read(fd, limit):
            return b"x" * 4096

        program["os"].read = read
    else:

        def read(fd, limit):
            raise program["InventoryTimeout"]()

        program["os"].read = read
    error_type = (
        program["InventoryTimeout"] if failure == "alarm" else program["FixedFailure"]
    )
    with pytest.raises(error_type) as error:
        program["unit_command"]("/usr/bin/systemctl", "docker.service")
    if failure != "alarm":
        assert str(error.value) in {"UNIT_QUERY_TIMEOUT", "UNIT_QUERY_OUTPUT_BUDGET"}
    assert surfaces.calls.kills == [(Process.pid, program["signal"].SIGKILL)]


def test_command_os_failure_never_exposes_stderr_or_exception_details(
    program, surfaces
):
    def unavailable(*args, **kwargs):
        raise OSError("raw-secret-start-failure")

    program["subprocess"].Popen = unavailable
    with pytest.raises(program["FixedFailure"], match="^UNIT_QUERY_UNAVAILABLE$"):
        program["unit_command"]("/usr/bin/systemctl", "docker.socket")


@pytest.mark.parametrize(
    "binary,unit",
    [("/usr/bin/docker", "docker.service"), ("/usr/bin/systemctl", "nginx.service")],
)
def test_command_allowlist_rejects_other_executables_or_units_before_popen(
    program, surfaces, binary, unit
):
    with pytest.raises(program["FixedFailure"], match="^UNIT_QUERY_REFUSED$"):
        program["unit_command"](binary, unit)
    assert surfaces.calls.commands == []


@pytest.mark.parametrize(
    "path", ["/proc/42/cmdline", "/proc/42/environ", "/etc/shadow", "/run/docker.sock"]
)
def test_file_reads_cannot_reach_arguments_environment_credentials_or_sockets(
    program, surfaces, path
):
    with pytest.raises(program["FixedFailure"], match="^READ_PATH_REFUSED$"):
        program["bounded_read"](path, 64)
    assert surfaces.calls.reads == []


def test_file_read_budget_is_enforced(program, surfaces):
    surfaces.files["/proc/42/comm"] = b"x" * 65
    with pytest.raises(program["FixedFailure"], match="^READ_OUTPUT_BUDGET$"):
        program["bounded_read"]("/proc/42/comm", 64)


def test_process_count_and_scan_deadline_report_incomplete_inventory(program, surfaces):
    names = [str(index) for index in range(100, 117)]
    program["os"].scandir = lambda path: Entries(names)
    program["bounded_read"] = lambda path, limit: (
        "dockerd\n" if path.endswith("comm") else "0::/system.slice/docker.service\n"
    )
    program["os"].stat = lambda *args, **kwargs: SimpleNamespace(st_uid=0, st_gid=0)
    program["os"].readlink = lambda path: "/usr/bin/dockerd"
    component = program["initial_result"]()["processes"]
    program["collect_processes"](component)
    assert len(component["records"]) == 16 and component["complete"] is False
    assert component["errorCode"] == "PROCESS_COUNT_BUDGET"
    clock = iter([0.0, 5.0])
    program["time"].monotonic = lambda: next(clock)
    component = program["initial_result"]()["processes"]
    program["collect_processes"](component)
    assert (
        component["complete"] is False
        and component["errorCode"] == "PROCESS_SCAN_TIME_BUDGET"
    )


def test_socket_symlink_is_not_followed_and_unreadable_is_not_reported_absent(
    program, surfaces
):
    def metadata(path):
        return SimpleNamespace(
            st_mode=stat.S_IFLNK | 0o777, st_uid=0, st_gid=0, st_dev=5, st_ino=22
        )

    program["os"].lstat = metadata
    row = program["socket_metadata"]("/run/docker.sock")
    assert row["exists"] is True and row["symlink"] is True and row["socket"] is False
    assert surfaces.calls.links == []

    def unavailable(path):
        raise PermissionError("raw-secret-socket-permission")

    program["os"].lstat = unavailable
    row = program["socket_metadata"]("/run/docker.sock")
    assert row["exists"] is None and row["errorCode"] == "SOCKET_METADATA_UNAVAILABLE"
    with pytest.raises(program["FixedFailure"], match="^SOCKET_PATH_REFUSED$"):
        program["socket_metadata"]("/tmp/unapproved.sock")


def test_output_boundary_preserves_units_before_redacting_oversized_process_records(
    program, surfaces, capsys
):
    value = program["initial_result"]()
    program["collect_units"](value["units"])
    value["processes"]["records"] = [{"exe": "x" * 70000}]
    program["emit_result"](value, 10.0)
    projected, wire = frame(capsys)
    assert len(wire.encode()) <= program["MAX_OUTPUT_BYTES"]
    assert projected["status"] == "REMOTE_DOCKER_INVENTORY_OUTPUT_BUDGET_STOP"
    assert len(projected["units"]["records"]) == 3
    assert (
        projected["processes"]["records"] == []
        and projected["processes"]["complete"] is False
    )


def test_arbitrary_fixedfailure_text_is_not_a_public_error_channel(program):
    assert str(program["FixedFailure"]("raw-secret")) == "INVENTORY_COMPONENT_FAILED"


@pytest.mark.parametrize("scenario", ["complete", "process-failure", "global-timeout"])
def test_actual_program_wire_frame_passes_native_projection_boundary(
    program, surfaces, capsys, scenario
):
    surfaces.outputs["docker.service"] = properties(
        "docker.service",
        LoadState="loaded",
        ActiveState="active",
        SubState="running",
        MainPID="42",
        NRestarts="2",
        Names="docker.service",
        FragmentPath="/usr/lib/systemd/system/docker.service",
        UnitFileState="enabled",
        ControlGroup="/system.slice/docker.service",
    )
    if scenario == "process-failure":

        def unavailable(path):
            raise PermissionError("raw-private-process-error")

        program["os"].scandir = unavailable
    elif scenario == "global-timeout":

        def alarm_during_selected_process(path):
            raise program["InventoryTimeout"]()

        program["os"].readlink = alarm_during_selected_process

    assert program["main"]() == (0 if scenario == "complete" else 2)
    observation, wire = frame(capsys)
    assert observation["nonce"] == TEST_NONCE
    parsed = native.parse_observation(wire.encode("utf-8"), TEST_NONCE)
    assert parsed == observation
    assert native.public_observation(parsed, TEST_NONCE) == observation
    assert len(parsed["units"]["records"]) == 3
    assert parsed["units"]["records"][0]["properties"]["ActiveState"] == "active"
    assert "raw-private-process-error" not in json.dumps(parsed)
    if scenario == "complete":
        assert parsed["status"] == "VERIFIED_BOUNDED_DOCKER_INVENTORY"
        assert parsed["processes"]["complete"] is True
        assert len(parsed["processes"]["records"]) == 2
        assert len(parsed["sockets"]["records"]) == 6
    elif scenario == "process-failure":
        assert parsed["status"] == "PARTIAL_BOUNDED_DOCKER_INVENTORY"
        assert parsed["processes"]["complete"] is False
        assert len(parsed["sockets"]["records"]) == 6
    else:
        assert parsed["status"] == "REMOTE_DOCKER_INVENTORY_TIME_BUDGET_STOP"
        assert parsed["exceptionDetailRedacted"] is True
        assert parsed["processes"]["complete"] is False
        assert parsed["processes"]["records"] == [
            {"pid": 42, "comm": "dockerd", "status": "PROCESS_METADATA_UNAVAILABLE"}
        ]
        assert parsed["sockets"]["status"] == "NOT_COLLECTED"
        assert parsed["sockets"]["records"] == []
