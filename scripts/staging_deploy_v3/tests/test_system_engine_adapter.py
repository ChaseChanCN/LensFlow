"""Fault injection is engineering validation; real Docker evidence is separate."""

import copy
import json
from types import SimpleNamespace

import pytest

from scripts.staging_deploy_v3 import system_engine_adapter as a
from scripts.staging_deploy_v3 import system_engine_policy as p
from scripts.staging_v2.common import Refused

NS = "lensflow_s1_" + "a" * 16
ENV = {
    "S1_NAMESPACE": NS,
    "S1_OWNER_MARKER": "s1-owned:" + "b" * 64,
    "LENSFLOW_SOURCE_SHA256": "c" * 64,
    "S1_API_IMAGE": "sha256:" + "d" * 64,
    "S1_PG_IMAGE": "sha256:" + "e" * 64,
    "S1_NGINX_IMAGE": "sha256:" + "f" * 64,
}


def observation():
    info = dict(
        zip(
            p.IDENTITY,
            (
                "engine",
                "/var/lib/docker",
                "overlay2",
                "systemd",
                "linux",
                "x86_64",
                "26.1.4",
            ),
            strict=True,
        )
    )
    result = {
        "systemEngineVerified": True,
        "inventoryComplete": True,
        "engine": {"info": info},
    }
    for k in p.KINDS:
        result[k] = {
            "status": "COMPLETE",
            "count": 0,
            "truncated": False,
            "records": [],
        }
    return result


class CLI:
    def __init__(self):
        self.calls = []
        self.values = None
        self.failed = False

    def run(self, args, **kwargs):
        self.calls.append(args)
        if self.failed:
            return SimpleNamespace(
                returncode=1, stdout=b"sensitive error must not escape"
            )
        values = [args[2]] if args[:2] == ["image", "inspect"] else self.values
        return SimpleNamespace(
            returncode=0,
            stdout=("\n".join(json.dumps(v) for v in values or [])).encode(),
        )


@pytest.fixture
def setup(monkeypatch):
    state, cli = observation(), CLI()
    monkeypatch.setattr(a, "snapshot", lambda _: copy.deepcopy(state))
    protected = {k: [] for k in p.KINDS}
    adapter = a.Adapter(cli, ENV, "engine", protected, lambda: None)
    cli.calls.clear()
    return state, cli, adapter


def owned(state, cli):
    labels = {
        "com.docker.compose.project": NS,
        "com.docker.compose.service": "api",
        "lensflow.s1.owner": ENV["S1_OWNER_MARKER"],
        "lensflow.v2.source": ENV["LENSFLOW_SOURCE_SHA256"],
        "lensflow.deploy.generation": "v3",
    }
    state["containers"].update(
        count=1,
        records=[{"id": "owned", "project": NS, "owner": ENV["S1_OWNER_MARKER"]}],
    )
    cli.values = [
        labels,
        ENV["S1_API_IMAGE"],
        ENV["S1_API_IMAGE"],
        "10001:10001",
        "running",
        False,
        0,
        768 * 1024**2,
        768 * 1024**2,
        10**9,
        96,
    ]


def test_checkpoint_accepts_verified_own_container(setup):
    state, cli, adapter = setup
    owned(state, cli)
    assert adapter.checkpoint("running")["containers"] == ["owned"]
    assert not any(c[0] == "stop" for c in cli.calls)


@pytest.mark.parametrize(
    "index,value",
    [
        (1, "another"),
        (2, "another"),
        (3, "root"),
        (5, True),
        (6, 1),
        (7, 0),
        (8, -1),
        (9, 0),
        (10, 1024),
    ],
)
def test_image_limits_oom_restart_refuse_without_global_cleanup(setup, index, value):
    state, cli, adapter = setup
    owned(state, cli)
    cli.values[index] = value
    with pytest.raises(Refused, match="SYSTEM_OWNED_"):
        adapter.checkpoint("broken")
    assert not any(c[0] in {"stop", "rm", "prune"} for c in cli.calls)


def test_resolves_engine_specific_image_id_without_rebuilding(setup):
    state, cli, adapter = setup
    owned(state, cli)
    adapter.image_ids["S1_API_IMAGE"] = "sha256:config-digest"
    cli.values[2] = "sha256:config-digest"
    assert adapter.checkpoint("engine-specific-id")["containers"] == ["owned"]


def test_unknown_new_volume_never_removed(setup):
    state, cli, adapter = setup
    state["volumes"].update(
        count=1, records=[{"name": "unrelated", "owner": None, "project": None}]
    )
    with pytest.raises(Refused, match="UNEXPECTED_SYSTEM_RESOURCE"):
        adapter.checkpoint("foreign-volume")
    assert cli.calls == []


@pytest.mark.parametrize("kind", ["volumes", "networks"])
def test_own_project_wrong_name_is_not_accepted(setup, kind):
    state, _, adapter = setup
    state[kind].update(
        count=1,
        records=[
            {
                "id": "some-id",
                "name": NS + "_unexpected",
                "owner": ENV["S1_OWNER_MARKER"],
                "project": NS,
            }
        ],
    )
    with pytest.raises(Refused, match="RESOURCE_NAME_UNEXPECTED"):
        adapter.checkpoint("unexpected")


def test_scoped_stop_preserves_unrelated_and_volumes_even_on_oom(setup):
    state, cli, adapter = setup
    owned(state, cli)
    state["containers"]["records"].append({"id": "foreign", "project": "other"})
    state["containers"]["count"] = 2
    cli.values[5] = True
    result = adapter.stop_owned()
    assert result["stoppedContainerIds"] == ["owned"]
    assert (
        result["volumesDeleted"] is False
        and result["systemServicesControlled"] is False
    )
    assert [c for c in cli.calls if c[0] == "stop"] == [
        ["stop", "--time", "20", "owned"]
    ]


def test_spoofed_owner_is_not_stopped(setup):
    state, cli, adapter = setup
    owned(state, cli)
    cli.values[0]["lensflow.s1.owner"] = "not-ours"
    with pytest.raises(Refused):
        adapter.stop_owned()
    assert not any(c[0] == "stop" for c in cli.calls)


def test_host_admission_failure_prevents_any_write(setup):
    _, cli, adapter = setup

    def failed():
        raise Refused("ORIGINAL_SERVICE_UNHEALTHY")

    adapter.host_admission = failed
    with pytest.raises(Refused, match="ORIGINAL_SERVICE_UNHEALTHY"):
        adapter.checkpoint("admission")
    assert cli.calls == []


@pytest.mark.parametrize(
    "args,method", [(["info"], "selected"), (["container", "ls", "-q"], "listed")]
)
def test_socket_or_permission_failure_is_not_empty_success(args, method):
    cli = CLI()
    cli.failed = True
    with pytest.raises(Refused, match="QUERY_FAILED") as e:
        a.selected(cli, args, [".ID"]) if method == "selected" else a.listed(cli, args)
    assert "sensitive" not in str(e.value)


def test_selected_response_truncation_refused():
    cli = CLI()
    cli.values = [1]
    with pytest.raises(Refused, match="INCOMPLETE"):
        a.selected(cli, ["info"], [".ID", ".Name"])


def test_list_duplicates_and_budget_refused():
    class DuplicateCLI:
        def run(self, *args, **kwargs):
            return SimpleNamespace(returncode=0, stdout=b"same\nsame\n")

    with pytest.raises(Refused, match="BUDGET_OR_DUPLICATE"):
        a.listed(DuplicateCLI(), ["network", "ls", "-q"])
