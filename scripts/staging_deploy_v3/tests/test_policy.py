from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest

from scripts.staging_deploy_v3.business import fixture_jpeg, no_paths
from scripts.staging_deploy_v3.policy import (
    COMPOSE,
    LIMITS,
    NGINX,
    PG,
    check,
    declared,
    expiry,
    owns,
)
from scripts.staging_v2.common import Refused


def environment():
    return {
        "S1_NAMESPACE": "lensflow_s1_0123456789abcdef",
        "S1_OWNER_MARKER": "s1-owned:" + "a" * 64,
        "S1_DB_PASSWORD": "b" * 64,
        "S1_ADMIN_PASSWORD": "c" * 64,
        "S1_JWT": "d" * 96,
        "S1_API_IMAGE": "sha256:" + "e" * 64,
        "S1_PG_IMAGE": PG,
        "S1_NGINX_IMAGE": NGINX,
        "S1_HTTP_PORT": "47116",
        "LENSFLOW_SOURCE_SHA256": "f" * 64,
        "S1_SYNTHETIC_EXPIRES_AT": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
    }


def resolved():
    env = environment()
    config = deepcopy(declared(env))
    config = {key: value for key, value in config.items() if not key.startswith("x-")}
    for name, value in config["services"].items():
        value["mem_limit"] = LIMITS[name][0] * 1024**2
        value["memswap_limit"] = LIMITS[name][0] * 1024**2
        value["networks"] = {key: None for key in value["networks"]}
        mounts = []
        for mount in value["volumes"]:
            source, target, *flags = mount.split(":")
            mounts.append(
                {
                    "type": "bind" if source.startswith("../") else "volume",
                    "source": str((COMPOSE.parent / source).resolve())
                    if source.startswith("../")
                    else source,
                    "target": target,
                    "read_only": flags == ["ro"],
                }
            )
        value["volumes"] = mounts
        if name == "proxy":
            value["ports"] = [
                {
                    "host_ip": "127.0.0.1",
                    "published": env["S1_HTTP_PORT"],
                    "target": 8080,
                    "protocol": "tcp",
                }
            ]
    for kind in ["volumes", "networks"]:
        for name, value in config[kind].items():
            value["name"] = f"{env['S1_NAMESPACE']}_{name}"
    return config, env


def test_v3_budget_is_verified_without_emitting_secrets():
    config, env = resolved()
    result = check(config, env)
    assert result["steadyStateMemoryLimitMiB"] == 1344
    assert result["workerCount"] == result["renderSlots"] == 1
    assert result["poolSize"] == 2 and result["maxOverflow"] == 0
    assert all(
        value not in str(result)
        for key, value in env.items()
        if key in {"S1_JWT", "S1_DB_PASSWORD", "S1_ADMIN_PASSWORD"}
    )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda c: c["services"]["db"].update(
            ports=[{"host_ip": "127.0.0.1", "published": "5432", "target": 5432}]
        ),
        lambda c: c["services"]["proxy"]["ports"][0].update(host_ip="0.0.0.0"),
        lambda c: c["services"]["api"].update(image="latest"),
        lambda c: c["services"]["api"].update(privileged=True),
        lambda c: c["services"]["api"].update(network_mode="host"),
        lambda c: c["services"]["api"].update(env_file=["/unknown/.env"]),
        lambda c: c["services"]["api"]["environment"].update(
            AUTH_LEGACY_PASSWORD_ENABLED="true"
        ),
        lambda c: c["services"]["api"]["environment"].update(CORS_ORIGINS="*"),
        lambda c: c["services"]["api"]["environment"].update(S1_WORKERS="4"),
        lambda c: c["services"]["api"].update(mem_limit=256 * 1024**2),
        lambda c: c["services"]["api"].update(memswap_limit=-1),
        lambda c: c["services"]["db"]["volumes"][0].update(source="production-data"),
        lambda c: c["services"]["db"]["volumes"][1].update(
            source="C:/unknown/init-db.sh"
        ),
        lambda c: c["volumes"]["pgdata"].update(external=True),
        lambda c: c["networks"]["isolated"].update(internal=False),
    ],
)
def test_rejects_unsafe_or_unapproved_scope_changes(mutate):
    config, env = resolved()
    mutate(config)
    with pytest.raises(Refused):
        check(config, env)


def test_stop_guard_rejects_project_or_source_mismatch():
    env = environment()
    labels = {
        "com.docker.compose.project": env["S1_NAMESPACE"],
        "lensflow.s1.owner": env["S1_OWNER_MARKER"],
        "lensflow.v2.source": env["LENSFLOW_SOURCE_SHA256"],
        "lensflow.deploy.generation": "v3",
    }
    owns(labels, env)
    for key in labels:
        with pytest.raises(Refused):
            owns({**labels, key: "different"}, env)


@pytest.mark.parametrize("delta", [-1, 0, 14401])
def test_deadline_must_remain_inside_explicit_four_hour_window(delta):
    now = datetime.now(UTC)
    with pytest.raises(Refused):
        expiry((now + timedelta(seconds=delta)).isoformat(), now)


def test_controlled_jpegs_have_distinct_real_image_bytes():
    from io import BytesIO

    from PIL import Image

    first, second = fixture_jpeg(), fixture_jpeg(1)
    assert first != second and len(first) < 64000
    with Image.open(BytesIO(first)) as image:
        assert image.format == "JPEG" and image.size == (640, 360)


def test_expired_login_does_not_prevent_owned_stop_validation():
    expiry((datetime.now(UTC) - timedelta(hours=1)).isoformat(), active=False)


def test_compose_v5_decimal_memory_strings_keep_the_same_exact_budget():
    config, env = resolved()
    for value in config["services"].values():
        for key in ["mem_limit", "memswap_limit"]:
            value[key] = str(value[key])
    assert check(config, env)["steadyStateMemoryLimitMiB"] == 1344


@pytest.mark.parametrize(
    "content",
    [
        b'{"storage_key":"a.jpg"}',
        b'{"path":"/srv/lensflow/media/private"}',
        b'{"bad":"Bearer secret"}',
    ],
)
def test_response_evidence_refuses_storage_or_credential_exposure(content):
    with pytest.raises(Refused):
        no_paths(type("Response", (), {"content": content})())
