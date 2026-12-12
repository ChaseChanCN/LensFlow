"""Project typed observations; never accept raw inspect, logs or credentials."""

import re

from ..common import BASE, CANDIDATE, DEPLOYED, NAMESPACE, SHA
from ..validate_resource_identity import CONTAINERS
from ..validate_resource_identity import validate as validate_identity
from .common import cli, instant
from .validate_observation_provenance import validate as provenance

VERSION_C = "637f05870d8395fac538daea8738bcc39aaddea2e9bfa3ce307a38b730305966"
QUERY_IDS = {
    "database_identity",
    "alembic_revision",
    "required_tables",
    "synthetic_ids",
    "synthetic_relations",
}
EVENTS = {
    "OOM",
    "MEMORY_PRESSURE",
    "CPU_PRESSURE",
    "IO_ERROR",
    "WAL_ERROR",
    "SSH_BANNER_TIMEOUT",
    "DAEMON_ERROR",
    "SERVICE_ERROR",
}


def refused(reason):
    return {"ok": False, "status": reason, "rawOutputRefused": True, "remoteExecutedByTool": False}


def keys(data, allowed):
    return isinstance(data, dict) and not set(data) - set(allowed)


def identity_matches(data):
    return (
        validate_identity(data)["ok"]
        and data.get("daemonDataRoot") == BASE + "/data"
        and all(volume.get("composeProject") == NAMESPACE for volume in data["volumes"])
    )


def pg(payload):
    allowed = {
        "identity",
        "processRunning",
        "acceptingConnections",
        "transaction",
        "statementTimeoutMs",
        "lockTimeoutMs",
        "queryIds",
        "walErrorObserved",
        "requiredTablesPresent",
        "syntheticRecordsPresent",
        "rollbackCompleted",
        "connectionClosed",
    }
    if not keys(payload, allowed):
        return refused("UNSAFE_POSTGRES_PAYLOAD")
    if (
        type(payload.get("processRunning")) is not bool
        or type(payload.get("acceptingConnections")) is not bool
    ):
        return refused("DATABASE_PROCESS_AND_CONNECTION_STATE_REQUIRED")
    if not payload["processRunning"] or not payload["acceptingConnections"]:
        return {
            "ok": False,
            "status": "DATABASE_NOT_ACCEPTING_CONNECTIONS",
            "dataIntegrity": "DATA_INTEGRITY_NOT_FULLY_VERIFIED",
            "stop": True,
        }
    if not identity_matches(payload.get("identity", {})):
        return refused("POSTGRES_IDENTITY_MISMATCH")
    ids = payload.get("queryIds")
    if (
        payload.get("transaction") != "BEGIN READ ONLY"
        or type(payload.get("statementTimeoutMs")) is not int
        or not 1 <= payload["statementTimeoutMs"] <= 1000
        or type(payload.get("lockTimeoutMs")) is not int
        or not 1 <= payload["lockTimeoutMs"] <= 200
        or not isinstance(ids, list)
        or not 1 <= len(ids) <= 5
        or any(not isinstance(item, str) or item not in QUERY_IDS for item in ids)
        or len(set(ids)) != len(ids)
        or not {"database_identity", "alembic_revision", "required_tables"}.issubset(ids)
        or (payload.get("syntheticRecordsPresent") is True and "synthetic_ids" not in ids)
    ):
        return refused("POSTGRES_READONLY_QUERY_BUDGET_REFUSED")
    if payload.get("walErrorObserved") is not False:
        return {"ok": False, "status": "WAL_ERROR_OR_MISSING_RESULT_STOP", "stop": True}
    if payload.get("requiredTablesPresent") is not True:
        return refused("SCHEMA_NOT_MATCHED")
    if payload.get("rollbackCompleted") is not True or payload.get("connectionClosed") is not True:
        return refused("READONLY_SESSION_CLOSURE_NOT_VERIFIED")
    return {
        "ok": True,
        "status": "VALID_LOCAL_POSTGRES_INPUT",
        "catalogMatchedInInput": True,
        "syntheticRecordsPresentInInput": payload.get("syntheticRecordsPresent") is True,
        "queryCount": len(ids),
        "dataIntegrity": "DATA_INTEGRITY_NOT_FULLY_VERIFIED",
    }


def docker(payload):
    if not keys(payload, {"exists", "containerName", "identity", "state"}):
        return refused("RAW_INSPECT_OR_UNKNOWN_FIELDS_REFUSED")
    if payload.get("containerName") not in CONTAINERS or type(payload.get("exists")) is not bool:
        return refused("ACCURATE_CONTAINER_IDENTITY_REQUIRED")
    if payload["exists"] is False:
        return {
            "ok": False,
            "status": "CONTAINER_NOT_FOUND_IN_INPUT",
            "cleanupVerified": False,
            "databaseCleanupVerified": False,
        }
    identity = payload.get("identity", {})
    if not identity_matches(identity) or identity.get("container") != payload["containerName"]:
        return refused("DOCKER_IDENTITY_MISMATCH")
    state = payload.get("state", {})
    if (
        not keys(
            state,
            {
                "id",
                "status",
                "exitCode",
                "oomKilled",
                "restartCount",
                "createdAt",
                "finishedAt",
                "memoryLimitBytes",
                "cpuQuota",
                "cpuPeriod",
                "pidsLimit",
            },
        )
        or not isinstance(state.get("id"), str)
        or not SHA.fullmatch(state["id"])
        or state.get("status")
        not in {"running", "exited", "created", "paused", "restarting", "dead"}
        or type(state.get("exitCode")) is not int
        or type(state.get("oomKilled")) is not bool
        or type(state.get("restartCount")) is not int
        or state["restartCount"] < 0
        or any(
            type(state.get(field)) is not int
            for field in ("memoryLimitBytes", "cpuQuota", "cpuPeriod", "pidsLimit")
        )
        or state["memoryLimitBytes"] < 0
        or state["cpuQuota"] < -1
        or state["cpuPeriod"] <= 0
        or state["pidsLimit"] < -1
    ):
        return refused("CONTAINER_STATE_FIELDS_REQUIRED")
    try:
        created = instant(state.get("createdAt")).isoformat()
        finished = instant(state["finishedAt"]).isoformat() if state.get("finishedAt") else None
        if state["status"] in {"exited", "dead"} and (
            finished is None or instant(finished) < instant(created)
        ):
            return refused("CONTAINER_EXIT_TIME_INCONSISTENT")
    except ValueError:
        return refused("CONTAINER_CREATION_TIME_REQUIRED")
    status = (
        "PG16_AUDIT_CONTAINER_RUNNING"
        if (payload["containerName"].endswith("-pg16-audit-01") and state["status"] == "running")
        else ("VALID_LOCAL_DOCKER_INPUT")
    )
    return {
        "ok": True,
        "status": status,
        "containerName": payload["containerName"],
        "state": {**state, "createdAt": created, "finishedAt": finished},
        "ownerMatchedInInput": True,
        "stopSuggestedForSeparateLevel2Review": status == "PG16_AUDIT_CONTAINER_RUNNING",
        "cleanupVerified": False,
    }


def version(payload):
    if not keys(
        payload,
        {
            "sourceLabel",
            "imageId",
            "digest",
            "manifestSourceSHA",
            "manifestImageId",
            "manifestDigest",
            "manifestSHA256",
        },
    ):
        return refused("UNSAFE_VERSION_PAYLOAD")
    image = re.compile(r"sha256:[0-9a-f]{64}")
    if (
        not SHA.fullmatch(str(payload.get("sourceLabel", "")))
        or not image.fullmatch(str(payload.get("imageId", "")))
        or not image.fullmatch(str(payload.get("digest", "")))
        or not SHA.fullmatch(str(payload.get("manifestSHA256", "")))
    ):
        return {"ok": False, "status": "CURRENT_DEPLOYED_VERSION_UNKNOWN"}
    if any(
        payload.get(first) != payload.get(second)
        for first, second in [
            ("sourceLabel", "manifestSourceSHA"),
            ("imageId", "manifestImageId"),
            ("digest", "manifestDigest"),
        ]
    ):
        return {"ok": False, "status": "SOURCE_LABEL_INCONSISTENT", "stop": True}
    known = {DEPLOYED: "A_HISTORICAL_S1", CANDIDATE: "B_LOCAL_PATCH", VERSION_C: "C_S1R_CAPSULE"}
    return {
        "ok": True,
        "status": "VALID_LOCAL_VERSION_INPUT",
        "sourceSHA": payload["sourceLabel"],
        "version": known.get(payload["sourceLabel"], "UNKNOWN"),
        "runningVersionVerified": False,
        "manifestAuthenticityVerified": False,
        "inheritsHistoricalDeploymentVerification": False,
    }


def log(payload, info):
    if not keys(
        payload, {"sourceClass", "available", "lines", "bytes", "readSeconds", "redacted", "events"}
    ):
        return refused("RAW_LOG_TEXT_REFUSED")
    if payload.get("available") is False:
        return {
            "ok": False,
            "status": "OOM_EVIDENCE_UNAVAILABLE"
            if payload.get("sourceClass") in {"KERNEL", "CGROUP"}
            else "INCIDENT_LOG_EVIDENCE_UNAVAILABLE",
            "rootCause": "NOT_VERIFIED",
        }
    if (
        payload.get("sourceClass") not in {"KERNEL", "CGROUP", "PG", "SSHD", "DAEMON", "CLOUD"}
        or payload.get("available") is not True
        or payload.get("redacted") is not True
        or type(payload.get("lines")) is not int
        or not 0 <= payload["lines"] <= 100
        or type(payload.get("bytes")) is not int
        or not 0 <= payload["bytes"] <= 65536
        or type(payload.get("readSeconds")) not in {int, float}
        or not 0 <= payload["readSeconds"] <= 5
    ):
        return refused("LOG_READ_OR_REDACTION_BUDGET_REFUSED")
    events = payload.get("events", [])
    if not isinstance(events, list) or len(events) > 100:
        return refused("LOG_EVENT_BUDGET_REFUSED")
    clean = []
    for event in events:
        if not keys(event, {"kind", "time"}) or event.get("kind") not in EVENTS:
            return refused("UNKNOWN_LOG_EVENT")
        try:
            point = instant(event.get("time"))
            if not instant(info["windowStart"]) <= point <= instant(info["windowEnd"]):
                return refused("EVENT_OUTSIDE_CHECKED_WINDOW")
        except ValueError:
            return refused("EVENT_TIME_REQUIRED")
        clean.append({"kind": event["kind"], "time": point.isoformat()})
    return {
        "ok": True,
        "status": "VALID_LOCAL_LOG_INPUT",
        "events": clean,
        "noErrorObservedInCheckedWindow": not clean,
        "rootCause": "NOT_VERIFIED",
    }


def project(record, now=None):
    info = provenance(record, now)
    if not info["ok"]:
        return info
    payload = record.get("payload", {})
    kind = record["kind"]
    if kind == "docker":
        result = docker(payload)
    elif kind == "postgres":
        result = pg(payload)
    elif kind == "version":
        result = version(payload)
    elif kind == "log":
        result = log(payload, info)
    elif kind == "ssh":
        if not keys(payload, {"status"}) or payload.get("status") not in {
            "CONNECTED",
            "SSH_BANNER_TIMEOUT",
            "NOT_ATTEMPTED",
            "CONNECT_FAILED",
        }:
            return refused("UNSAFE_SSH_STATUS")
        result = {
            "ok": payload["status"] == "CONNECTED",
            "status": payload["status"],
            "stop": payload["status"] == "SSH_BANNER_TIMEOUT",
            "retryAllowed": False,
        }
    elif kind == "services":
        if not keys(payload, {"website", "mail", "mysql", "ssh"}) or len(payload) != 4:
            return refused("ALL_EXISTING_SERVICE_OBSERVATIONS_REQUIRED")
        values = []
        for service in payload.values():
            if (
                not keys(service, {"technical", "userConfirmed"})
                or service.get("technical") not in {"healthy", "unhealthy", "unknown"}
                or type(service.get("userConfirmed")) is not bool
            ):
                return refused("UNSAFE_SERVICE_OBSERVATION")
            values.append(service["technical"] == "healthy" and service["userConfirmed"])
        unhealthy = any(item["technical"] == "unhealthy" for item in payload.values())
        result = {
            "ok": all(values),
            "status": "EXISTING_SERVICES_NOT_HEALTHY"
            if unhealthy
            else "VALID_LOCAL_SERVICE_INPUT"
            if all(values)
            else "EXISTING_SERVICES_NOT_VERIFIED",
            "services": payload,
            "stop": unhealthy,
        }
    else:
        return refused("USE_TYPED_RESOURCE_ANALYZER_FOR_HOST_OR_CONSOLE")
    return {
        **result,
        "provenance": info,
        "scope": "LOCAL_INPUT_PROJECTION_ONLY",
        "liveVerification": False,
        "remoteExecutedByTool": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(project))
