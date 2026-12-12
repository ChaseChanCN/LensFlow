import copy
import json
from pathlib import Path

import pytest

from scripts.staging_deploy_v3 import system_engine_policy as p
from scripts.staging_v2.common import Refused


@pytest.fixture
def data():
    # Recorded, already-approved public projection; tests perform no network/API calls.
    path = (
        Path(__file__).resolve().parents[3]
        / "docs/staging-deploy-v3/evidence/engine-resources-02/diagnostic-result.json"
    )
    x = json.loads(path.read_text())["observations"]
    protected = {k: [] for k in p.KINDS}
    protected["networks"] = [
        r["id"] for r in x["networks"]["records"] if r["name"] == "baota_net"
    ]
    return x, protected


def baseline(x, protected):
    return p.new_baseline(
        x,
        x["engine"]["info"]["ID"],
        x["targetNamespace"],
        "s1-owned:" + "f" * 64,
        protected,
    )


def test_recorded_network_is_blocked_until_explicit_protection(data):
    x, _ = data
    with pytest.raises(Refused, match="UNAPPROVED_EXISTING"):
        baseline(x, {k: [] for k in p.KINDS})


def test_explicitly_protected_network_remains_unchanged_without_cleanup(data):
    x, protected = data
    original = copy.deepcopy(x)
    b = baseline(x, protected)
    result = p.compare_baseline(b, x)
    assert result["status"] == "SYSTEM_ENGINE_BASELINE_PRESERVED"
    assert (
        not result["cleanupAllowed"] and not b["deploymentAuthorized"] and x == original
    )


def test_unrelated_container_can_be_preserved_only_when_explicitly_protected(data):
    x, protected = data
    x["containers"].update(
        count=1,
        records=[
            {
                "id": "existing",
                "names": ["/unrelated"],
                "state": "running",
                "imageID": "original",
                "owner": None,
                "project": None,
            }
        ],
    )
    protected["containers"] = ["existing"]
    b = baseline(x, protected)
    assert p.compare_baseline(b, x)["status"] == "SYSTEM_ENGINE_BASELINE_PRESERVED"
    changed = copy.deepcopy(x)
    changed["containers"]["records"][0]["state"] = "exited"
    with pytest.raises(Refused, match="PROTECTED_SYSTEM_RESOURCE_CHANGED"):
        p.compare_baseline(b, changed)


@pytest.mark.parametrize(
    "field,value",
    [("ID", "another"), ("Driver", "another"), ("DockerRootDir", "/elsewhere")],
)
def test_engine_identity_drift_refused(data, field, value):
    x, protected = data
    b = baseline(x, protected)
    x["engine"]["info"][field] = value
    with pytest.raises(Refused, match="BASELINE_CHANGED"):
        p.compare_baseline(b, x)


def test_partial_inventory_and_namespace_collision_are_refused(data):
    x, protected = data
    x["volumes"]["status"] = "NOT_VERIFIED"
    with pytest.raises(Refused, match="LIST_INCOMPLETE"):
        baseline(x, protected)
    x["volumes"].update(
        status="COMPLETE", count=1, records=[{"name": x["targetNamespace"] + "_pgdata"}]
    )
    with pytest.raises(Refused, match="NAMESPACE_COLLISION"):
        baseline(x, protected)


def test_unknown_added_resource_is_not_ignored_or_deleted(data):
    x, protected = data
    b = baseline(x, protected)
    x["volumes"].update(count=1, records=[{"name": "unrelated"}])
    with pytest.raises(Refused, match="UNEXPECTED_SYSTEM_RESOURCE"):
        p.compare_baseline(b, x)
