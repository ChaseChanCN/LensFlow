"""Patch config/authorization guards. Pure tests, no SSH, Docker or providers."""

import copy
from datetime import UTC, datetime, timedelta

import pytest

from scripts.roadshow.bookability_patch import digest, source, validate_grant, SCOPE


@pytest.fixture
def operator():
    values = {"__name__": "isolated_patch_guard_test"}
    exec(compile(source(), "bookability_patch_guard_test", "exec"), values)
    return values


def test_only_image_and_source_identity_change(operator):
    old = {"services": {"api": {"image": operator["OLD_IMAGE"], "environment": {
        "LENSFLOW_SOURCE_SHA256": operator["OLD_SHA"],
        "STAGING_AUTH_SOURCE_SHA256": operator["OLD_SHA"],
        "STAGING_AUTH_PILOT_ID": "same-pilot", "STAGING_AUTH_PILOT_SMS_LIMIT": "2",
        "STAGING_AUTH_PILOT_EXPIRES_AT": "fixed-end", "JWT_SECRET_KEY": "synthetic-key",
    }}, "db": {"image": "fixed-pg"}, "proxy": {"image": "fixed-proxy"}},
        "volumes": {"fixed": {}}, "networks": {"fixed": {}}}
    new = copy.deepcopy(old)
    new["services"]["api"].update(copy.deepcopy(operator["patch_delta"]()["services"]["api"]))
    new["services"]["api"]["environment"] = {
        **old["services"]["api"]["environment"],
        **operator["patch_delta"]()["services"]["api"]["environment"],
    }
    operator["compare_patch_config"](old, new)
    for key in ("STAGING_AUTH_PILOT_ID", "STAGING_AUTH_PILOT_SMS_LIMIT",
                "STAGING_AUTH_PILOT_EXPIRES_AT", "JWT_SECRET_KEY"):
        changed = copy.deepcopy(new)
        changed["services"]["api"]["environment"][key] = "unauthorized-change"
        with pytest.raises(RuntimeError, match="ONLY_IMAGE"):
            operator["compare_patch_config"](old, changed)
    for key in ("db", "proxy"):
        changed = copy.deepcopy(new)
        changed["services"][key]["image"] = "unauthorized-image"
        with pytest.raises(RuntimeError, match="ONLY_IMAGE"):
            operator["compare_patch_config"](old, changed)
    for key in ("volumes", "networks"):
        changed = copy.deepcopy(new)
        changed[key] = {"unexpected": {}}
        with pytest.raises(RuntimeError, match="ONLY_IMAGE"):
            operator["compare_patch_config"](old, changed)


@pytest.mark.parametrize("bad", ["expired", "future", "too-long", "wrong-scope", "retry", "connections", "not-approved"])
def test_requires_fresh_exact_new_grant(operator, bad):
    now = datetime.now(UTC)
    grant = {"approved": True, "issuedAt": (now - timedelta(minutes=1)).isoformat(),
             "expiresAt": (now + timedelta(hours=1)).isoformat(), "scopeSHA256": digest(SCOPE),
             "maxSSHConnections": 1, "automaticRetry": False}
    bindings = {"scopeSHA256": digest(SCOPE)}
    validate_grant(grant, bindings)
    operator["verify_approval"](grant)
    if bad == "expired":
        grant["expiresAt"] = (now - timedelta(seconds=1)).isoformat()
    elif bad == "future":
        grant["issuedAt"] = (now + timedelta(minutes=1)).isoformat()
    elif bad == "too-long":
        grant["expiresAt"] = (now + timedelta(hours=5)).isoformat()
    elif bad == "wrong-scope":
        grant["scopeSHA256"] = "0" * 64
    elif bad == "retry":
        grant["automaticRetry"] = True
    elif bad == "connections":
        grant["maxSSHConnections"] = 2
    else:
        grant["approved"] = False
    with pytest.raises(RuntimeError):
        validate_grant(grant, bindings)


def test_patch_has_no_migration_auth_extension_or_business_write(operator):
    assert set(operator["patch_delta"]()) == {"services"}
    delta = operator["patch_delta"]()["services"]["api"]
    assert set(delta) == {"image", "environment"}
    assert set(delta["environment"]) == {"LENSFLOW_SOURCE_SHA256", "STAGING_AUTH_SOURCE_SHA256"}
    assert len(operator["CONFIGS"]) == 5
    assert operator["DELTA"].as_posix().endswith("/compose.api-patch.json")
    body = source().split('"""Bounded API-only patch.')[1]
    assert '"alembic"' not in body and '"pg_restore"' not in body and '"pg_dump"' not in body
    assert 'STAGING_AUTH_PILOT_EXPIRES_AT' not in body
    assert "UNKNOWN_MOUNT_OWNERSHIP" in source()
