"""Validate image-only overrides, preserving every existing runtime policy."""

import copy

from scripts.staging_v2.compose_check import check
from scripts.staging_v2.verify_runtime_config import PINS

from .common import SOURCE, Refused, checked_digest


def check_binding(config, mapping):
    services = config.get("services", {})
    if set(mapping) != {"api", "db", "proxy"}:
        raise Refused("ALL_VERIFIED_IMAGE_MAPPINGS_REQUIRED")
    for service, key in (
        ("api", "api"),
        ("migrate", "api"),
        ("db", "db"),
        ("proxy", "proxy"),
    ):
        expected = checked_digest(mapping[key].get("launchReference"))
        if services.get(service, {}).get("image") != expected:
            raise Refused("COMPOSE_IDENTITY_MISMATCH")
    # This adaptation follows content verification, not tag equivalence.
    policy_view = copy.deepcopy(config)
    policy_view["services"]["db"]["image"] = PINS["db"]
    policy_view["services"]["proxy"]["image"] = PINS["proxy"]
    proof = check(policy_view, mapping["api"]["launchReference"], SOURCE)
    return {
        **proof,
        "status": "PROJECTED_COMPOSE_BINDING_MATCH",
        "imageReferences": {k: v["launchReference"] for k, v in mapping.items()},
        "registryNamesRequiredAtLaunch": False,
        "implicitPullBuildAllowed": False,
    }
