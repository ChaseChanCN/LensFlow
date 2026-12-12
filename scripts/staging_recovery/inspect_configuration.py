"""Static YAML checks only; no Compose, daemon, live limits or capacity claims."""

from copy import deepcopy

import yaml

from .common import ROOT, cli, public_path


def merge(base, patch):
    result = deepcopy(base)
    for key, value in patch.items():
        result[key] = (
            merge(result[key], value)
            if (isinstance(result.get(key), dict) and isinstance(value, dict))
            else deepcopy(value)
        )
    return result


def validate_override(base, patch):
    if set(patch) != {"services"} or set(patch["services"]) != {"api", "db", "proxy"}:
        return {"ok": False, "reason": "UNAPPROVED_SERVICE_OR_TOP_LEVEL_CHANGE"}
    allowed = {
        "mem_limit",
        "memswap_limit",
        "cpus",
        "pids_limit",
        "restart",
        "healthcheck",
        "logging",
    }
    for name, changes in patch["services"].items():
        specific = {"environment"} if name == "api" else {"command"} if name == "db" else set()
        if set(changes) - allowed - specific:
            return {"ok": False, "reason": "SECURITY_OR_LISTENER_CHANGE_REFUSED"}
        if name == "api" and changes.get("environment") != {
            "S1_WORKERS": "1",
            "DB_POOL_SIZE": "1",
            "DB_MAX_OVERFLOW": "0",
        }:
            return {"ok": False, "reason": "UNEXPECTED_APPLICATION_ENVIRONMENT"}
        if changes.get("restart") != "no":
            return {"ok": False, "reason": "AUTO_RESTART_REFUSED"}
        health = changes.get("healthcheck", {})
        if (
            set(health) != {"interval", "timeout", "retries", "start_period"}
            or health["interval"] != "30s"
            or health["start_period"] != "30s"
            or health["timeout"] not in {"3s", "5s"}
            or health["retries"] != 3
        ):
            return {"ok": False, "reason": "UNEXPECTED_HEALTHCHECK_CHANGE"}
        if (
            changes.get("mem_limit") != {"api": "256m", "db": "160m", "proxy": "32m"}[name]
            or changes.get("memswap_limit") != changes["mem_limit"]
            or changes.get("cpus") != {"api": 0.5, "db": 0.5, "proxy": 0.25}[name]
            or changes.get("logging")
            != {"driver": "json-file", "options": {"max-size": "2m", "max-file": "2"}}
        ):
            return {"ok": False, "reason": "UNEXPECTED_RESOURCE_OR_LOGGING_CHANGE"}
    combined = merge(base, patch)
    command = combined["services"]["db"]["command"]
    if command != [
        "postgres",
        "-c",
        "max_connections=12",
        "-c",
        "shared_buffers=32MB",
        "-c",
        "work_mem=1MB",
        "-c",
        "maintenance_work_mem=16MB",
        "-c",
        "max_parallel_workers=0",
        "-c",
        "log_statement=none",
        "-c",
        "log_min_error_statement=panic",
    ]:
        return {"ok": False, "reason": "DATABASE_COMMAND_CHANGE_REFUSED"}
    return {"ok": True, "status": "VERIFIED_STATIC_YAML_ONLY", "combined": combined}


def inspect(root=ROOT):
    def read(relative):
        return yaml.safe_load(public_path(root, relative).read_text(encoding="utf-8"))

    base = read("deploy/staging/compose.staging.yml")
    patch = read("deploy/staging-recovery/compose.low-resource.override.yml")
    checked = validate_override(base, patch)
    if not checked["ok"]:
        return checked
    rows = {}
    for name in ("api", "db", "proxy"):
        before, after = base["services"][name], checked["combined"]["services"][name]
        rows[name] = {
            key: {"before": before.get(key, "NOT_EXPLICIT"), "candidate": after.get(key)}
            for key in ("mem_limit", "cpus", "pids_limit", "healthcheck", "restart")
        }
    return {
        "ok": True,
        "status": "VERIFIED_LOCAL_ANALYSIS",
        "services": rows,
        "historicalContainerEnvelopeMiB": 512,
        "additionalAuditContainerMiB": 256,
        "historicalWithAuditEnvelopeMiB": 768,
        "candidateContainerEnvelopeMiB": 448,
        "memorySavingsMeasured": False,
        "staticComposeEngineValidation": "NOT_VERIFIED",
        "historicalApiWorkers": 2,
        "candidateApiWorkers": 1,
        "historicalAppPoolConnections": "2 workers * (2+1) = 6, excluding tools and PG admin",
        "candidateAppPoolConnections": "1 worker * (1+0) = 1, excluding PG admin",
        "tmpfsMiB": {"api": 64, "proxy": 16, "chargedWithinContainerLimit": True},
        "pgSharedBuffersMiB": 32,
        "pgSharedBuffersWithinContainerLimit": True,
        "historicalPGWorkMem": "NOT_EXPLICIT; no runtime SHOW evidence",
        "historicalDaemonCpuAndMemoryCgroup": "NOT_VERIFIED_OR_UNBOUNDED",
        "diskMediaAndThumbnailQuota": "NOT_IMPLEMENTED",
        "capacityDecision": "RESOURCE_BASELINE_REQUIRED",
        "loadTestPolicy": "REMOTE_LOAD_TESTS_DISABLED",
        "deployed": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(inspect))
