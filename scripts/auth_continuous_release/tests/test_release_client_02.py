"""Actual Windows producer/Linux receiver contract regression, no transport."""

import copy
import hashlib

import pytest

from scripts.auth_continuous_release import release_02 as client


def current_remote():
    prior = client.read(client.ROOT / "docs/handoff/cloud-release-evidence/auth-continuous-01/plan.json")
    value = client.base_remote(client.ROOT / prior["artifact"])
    value["nonce"] = "0123456789abcdef"
    value["releaseDirectory"] = "cloud-continuous-" + value["sourceSHA256"][:12] + "-01234567"
    return value


def test_actual_failed_packet_is_rejected_by_new_producer_before_connection():
    failed = client.read(client.ROOT / "docs/handoff/cloud-release-evidence/auth-continuous-01/plan.json")
    with pytest.raises(RuntimeError, match="CANONICAL_LINUX_PATH"):
        client.assert_linux_paths(failed["remote"])


def test_authoritative_linux_receipts_produce_a_receiver_admissible_plan():
    remote = current_remote()
    successful = client.read(client.WINDOW / "plan.json")["remote"]["composeLayers"]
    assert remote["composeLayers"][:7] == successful
    assert all("\\" not in row["path"] for row in remote["composeLayers"])
    client.validate_remote_contract(remote)


@pytest.mark.parametrize("bad", [
    "\\opt\\lensflow-staging-v3\\docker-compose.yml",
    "/opt/lensflow-staging-v3/../docker-compose.yml",
    "/opt//lensflow-staging-v3/docker-compose.yml",
    "opt/lensflow-staging-v3/docker-compose.yml",
])
def test_local_producer_refuses_invalid_wire_paths(bad):
    remote = copy.deepcopy(current_remote())
    remote["composeLayers"][0]["path"] = bad
    with pytest.raises(RuntimeError):
        client.assert_linux_paths(remote)


def test_failed_original_client_and_receiver_are_preserved_exactly():
    prior = client.read(client.ROOT / "docs/handoff/cloud-release-evidence/auth-continuous-01/plan.json")
    for name in ("scripts/auth_continuous_release/release.py", "deploy/auth-continuous/remote_operator.py"):
        assert hashlib.sha256((client.ROOT / name).read_bytes()).hexdigest() == prior["bindings"][name]
