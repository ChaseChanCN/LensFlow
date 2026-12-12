"""Offline authorization checks. JSON claims never grant execution authority."""

import re
from datetime import UTC, datetime
from pathlib import PurePosixPath

from .common import SOURCE, Refused

HOST = "8.138.5.87"
FINGERPRINT = "SHA256:qT+bLn055ajtGhQcpqTVbcEI4jlvMqMB4VmpPkWx/sw"
READ = {
    "host_summary",
    "existing_services",
    "website_headers",
    "mysql_constant",
    "mail_summary",
}
WRITE = {
    "create_namespace",
    "transfer_verified_images",
    "import_verified_images",
    "start_owned_db",
    "migrate_new_empty_db",
    "start_owned_api",
    "start_owned_proxy",
    "bounded_http",
    "stop_exact_owned",
}


def authorization(
    grant,
    operation,
    *,
    trusted_human_reference=None,
    instant=None,
    opening_connection=False,
):
    if (
        not trusted_human_reference
        or grant.get("humanReference") != trusted_human_reference
    ):
        raise Refused("REMOTE_AUTHORIZATION_REQUIRED")
    required = 1 if operation in READ else 3 if operation in WRITE else None
    if required is None or grant.get("level") != required:
        raise Refused("AUTHORIZATION_LEVEL_OR_OPERATION_MISMATCH")
    if grant.get("host") != HOST or grant.get("fingerprint") != FINGERPRINT:
        raise Refused("AUTHORIZED_TARGET_IDENTITY_MISMATCH")
    if any(
        k in grant for k in ("shell", "command", "script", "argv", "exec", "authorized")
    ):
        raise Refused("ARBITRARY_COMMAND_OR_SELF_AUTHORIZATION_REFUSED")
    if operation not in grant.get("operations", []):
        raise Refused("OPERATION_OUTSIDE_APPROVED_SCOPE")
    if required == 1 and not set(grant["operations"]) <= READ:
        raise Refused("LEVEL1_CANNOT_CONTAIN_WRITES")
    try:
        issued = datetime.fromisoformat(grant["issuedAt"])
        expires = datetime.fromisoformat(grant["expiresAt"])
        clock = instant or datetime.now(UTC)
        valid = (
            issued.tzinfo is not None
            and expires.tzinfo is not None
            and issued <= clock < expires
        )
        valid = valid and 0 < (expires - issued).total_seconds() <= 1800
    except (ValueError, KeyError, TypeError):
        valid = False
    if not valid:
        raise Refused("AUTHORIZATION_EXPIRED_OR_INVALID")
    limits = [
        grant.get(k)
        for k in ("maxConnections", "connectionsUsed", "maxCommands", "commandsUsed")
    ]
    if (
        any(type(v) is not int for v in limits)
        or limits[0] != 1
        or not 0 <= limits[1] <= 1
        or not 1 <= limits[2] <= 20
        or not 0 <= limits[3] < limits[2]
    ):
        raise Refused("AUTHORIZATION_BUDGET_EXHAUSTED")
    if opening_connection and limits[1] >= limits[0]:
        raise Refused("SECOND_CONNECTION_REFUSED")
    return {"status": "OFFLINE_SCOPE_MATCH", "executionAuthorizedByJSON": False}


def deployment_scope(scope):
    ns, owner = scope.get("namespace", ""), scope.get("owner", "")
    if not re.fullmatch(r"lensflow_s1_[a-f0-9]{16}", ns) or not re.fullmatch(
        r"s1-owned:[a-f0-9]{64}", owner
    ):
        raise Refused("NEW_NAMESPACE_OWNER_REQUIRED")
    expected = "/opt/lensflow-staging-deploy-v2/" + ns
    if (
        scope.get("base") != expected
        or scope.get("socket") != expected + "/docker.sock"
    ):
        raise Refused("DEPLOYMENT_DIRECTORY_SOCKET_MISMATCH")
    if (
        ".." in PurePosixPath(scope["base"]).parts
        or scope.get("baseIsLink") is not False
    ):
        raise Refused("DEPLOYMENT_PATH_LINK_REFUSED")
    if scope.get("sourceSHA256") != SOURCE:
        raise Refused("FIXED_SOURCE_REQUIRED")
    port = scope.get("port")
    if type(port) is not int or not 1024 <= port <= 65535 or port == 3306:
        raise Refused("APPROVED_LOOPBACK_PORT_REQUIRED")
    if scope.get("bind") != "127.0.0.1":
        raise Refused("PUBLIC_BIND_REFUSED")
    if scope.get("database") != ns + "_app" or scope.get("role") != ns + "_app":
        raise Refused("NEW_DATABASE_ROLE_MISMATCH")
    if scope.get("volumes") != [
        ns + "_" + v for v in ("pgdata", "media", "thumbnail_cache")
    ]:
        raise Refused("NEW_VOLUME_SCOPE_REQUIRED")
    if scope.get("networks") != [ns + "_" + v for v in ("isolated", "edge")]:
        raise Refused("NEW_NETWORK_SCOPE_REQUIRED")
    if any(
        scope.get(k)
        for k in (
            "build",
            "pull",
            "dns",
            "acme",
            "modifyOriginalServices",
            "cloudRollback",
        )
    ):
        raise Refused("FORBIDDEN_DEPLOYMENT_SIDE_EFFECT")
    return {"status": "OFFLINE_DEPLOYMENT_SCOPE_MATCH", "remoteExecuted": False}
