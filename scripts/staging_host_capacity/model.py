"""Capacity arithmetic is not a deployment permit or a measured peak."""

import math

MIB = 1024**2
GIB = 1024**3
DEPLOYMENT_MINIMUM_MIB = 832


def number(value, label):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(label + "_INVALID")
    return value


def datum(value, unit, kind, basis):
    if kind not in {"MEASURED", "DERIVED", "ASSUMED", "UNKNOWN"}:
        raise ValueError("CLASSIFICATION_REQUIRED")
    if kind == "UNKNOWN" and value is not None:
        raise ValueError("UNKNOWN_MUST_NOT_HAVE_VALUE")
    if kind != "UNKNOWN":
        number(value, "DATUM")
    return {"value": value, "unit": unit, "classification": kind, "basis": basis}


def memory_model(total_mib, available_mib, *, observation_scope="historical 2s sample"):
    total = number(total_mib, "TOTAL")
    available = number(available_mib, "AVAILABLE")
    if total == 0 or available > total:
        raise ValueError("MEMORY_RELATION_INVALID")
    # This aggregate is not process RSS; do not add MySQL/RSS to it again.
    observed_pressure_footprint = total - available
    caps = 256 + 160 + 32
    common = [
        (
            "lensflow_container_caps",
            caps,
            caps,
            "existing enforced aggregate, not measured usage",
        ),
        (
            "runtime_daemon_containerd",
            256,
            512,
            "planning range; host import peak unknown",
        ),
        (
            "kernel_cache_growth",
            256,
            512,
            "additional planning allowance, not current cached bytes",
        ),
        (
            "serial_import_or_migration_transient",
            256,
            1024,
            "one phase at a time; not both summed",
        ),
        ("uncommitted_host_headroom", 832, 832, "inherited minimum; swap excluded"),
    ]
    shared = common + [
        (
            "observed_host_pressure_footprint",
            observed_pressure_footprint,
            observed_pressure_footprint,
            observation_scope + ", not production peak",
        ),
        (
            "original_service_peak_growth",
            256,
            1024,
            "unknown production peaks; sensitivity only",
        ),
    ]
    dedicated = common + [
        (
            "os_and_base_services",
            384,
            768,
            "fresh dedicated Linux, no production MySQL/mail",
        ),
    ]

    def scenario(rows):
        return {
            "components": [
                {
                    "name": n,
                    "lowMiB": lo,
                    "highMiB": hi,
                    "classification": "DERIVED"
                    if n
                    in {
                        "lensflow_container_caps",
                        "uncommitted_host_headroom",
                        "observed_host_pressure_footprint",
                    }
                    else "ASSUMED",
                    "basis": b,
                }
                for n, lo, hi, b in rows
            ],
            "lowMiB": sum(r[1] for r in rows),
            "highMiB": sum(r[2] for r in rows),
            "peakMeasured": False,
        }

    shared, dedicated = scenario(shared), scenario(dedicated)
    return {
        "format": "CAPACITY_MODEL_V1",
        "status": "CONDITIONAL_PLANNING_MODEL_NOT_DEPLOYMENT_ADMISSION",
        "observedPressureFootprintMiB": datum(
            observed_pressure_footprint,
            "MiB",
            "DERIVED",
            "MemTotal minus minimum MemAvailable; " + observation_scope,
        ),
        "minimumObservedHeadroomShortfallMiB": datum(
            max(0, 832 - available),
            "MiB",
            "DERIVED",
            "headroom deficit only; not total upgrade needed",
        ),
        "shared": shared,
        "dedicated": dedicated,
        "options": {
            "existing_2c4g": {
                "classification": "CONDITIONALLY_SUITABLE",
                "ramMiB": 4096,
                "marginAtPlanningHighMiB": 4096 - shared["highMiB"],
            },
            "existing_4c8g": {
                "classification": "CONDITIONALLY_SUITABLE",
                "ramMiB": 8192,
                "marginAtPlanningHighMiB": 8192 - shared["highMiB"],
            },
            "dedicated_2c4g": {
                "classification": "CONDITIONALLY_SUITABLE",
                "ramMiB": 4096,
                "marginAtPlanningHighMiB": 4096 - dedicated["highMiB"],
            },
        },
        "productionPeak": None,
        "cpuPeak": None,
        "ioPeak": None,
        "swapCountsAsRam": False,
        "processRssAddedAgain": False,
        "oldDeploymentPermitted": False,
    }


def storage_model(
    archive_bytes, unpacked_payload_bytes, host_free_bytes, host_total_bytes
):
    for key, value in [
        ("ARCHIVE", archive_bytes),
        ("UNPACKED", unpacked_payload_bytes),
        ("FREE", host_free_bytes),
        ("TOTAL", host_total_bytes),
    ]:
        number(value, key)
    if not host_total_bytes or host_free_bytes > host_total_bytes:
        raise ValueError("DISK_RELATION_INVALID")
    # Layer payload excludes fs metadata, retained compressed blobs, overlays and daemon.
    retained = max(2, unpacked_payload_bytes / GIB * 2)
    additions = {
        "archivesGiB": archive_bytes / GIB,
        "daemon_images_snapshotsGiB": retained,
        "sequential_import_workspaceGiB": max(2, unpacked_payload_bytes / GIB),
        "pg_data_walGiB": 2,
        "synthetic_mediaGiB": 5,
        "thumbnail_cacheGiB": 1,
        "logsGiB": 1,
        "local_synthetic_backupsGiB": 4,
    }
    extra = sum(additions.values())
    dedicated_used = 12 + extra
    return {
        "status": "ASSUMED_STORAGE_ENVELOPE_NOT_MEASURED_RUNTIME_DISK",
        "measuredArchiveBytes": archive_bytes,
        "derivedUniqueLayerPayloadBytes": unpacked_payload_bytes,
        "layerPayloadIsFilesystemUsage": False,
        "planningComponentsGiB": additions,
        "planningClassification": "ASSUMED",
        "incrementalSharedGiB": extra,
        "osDedicatedAllowanceGiB": 12,
        "sharedCurrentFreeGiB": host_free_bytes / GIB,
        "sharedAdditionalNeedBeforeFreeFloorGiB": max(0, extra - host_free_bytes / GIB),
        "dedicatedMinimumGiBWith25PercentFree": math.ceil(dedicated_used / 0.75),
        "dedicatedQuotedDiskCandidateGiB": 80,
        "sharedFilesystemTotalGiB": host_total_bytes / GIB,
        "mysqlMailWebsiteSizes": None,
        "productionGrowthGiBPerDay": None,
        "verifiedStorageBudget": False,
        "automaticCleanupAllowed": False,
    }


def quote_ready(quote):
    required = {
        "region",
        "zone",
        "instanceType",
        "billing",
        "currency",
        "quotedAt",
        "term",
        "compute",
        "disk",
        "network",
        "snapshot",
        "renewal",
        "discountEligibility",
        "source",
        "inventory",
    }
    return bool(
        required <= quote.keys()
        and all(quote[k] is not None for k in required)
        and quote.get("source") in {"AUTHORIZED_ACCOUNT_QUOTE", "USER_CONSOLE_QUOTE"}
        and quote.get("inventory") == "AVAILABLE_AT_QUERY_TIME"
    )


def recommendation(
    *,
    services_verified=False,
    peaks_verified=False,
    account_quote=None,
    spec_eligible=False,
):
    return {
        "preferred": "DEDICATED_LENSFLOW_ECS_2VCPU_4GIB_80GIB_CANDIDATE",
        "backup": "EXISTING_ECS_4VCPU_8GIB_CONDITIONAL_UPGRADE",
        "technicallyPreferred": "DEDICATED_ISOLATION_CONDITIONAL_CAPACITY",
        "lowestProductionRisk": "DEDICATED_ISOLATION",
        "lowestVerifiedCost": "PRICE_NOT_VERIFIED",
        "simplestOperations": "DEDICATED_LENSFLOW_LIFECYCLE; TWO_HOSTS_TO_MAINTAIN",
        "recommendedNextAction": "OBTAIN_ACCOUNT_QUOTES_AND_APPROVE_RESOURCE_CHOICE",
        "quoteVerified": quote_ready(account_quote or {}),
        "sharedDeploymentBlocked": not (
            services_verified and peaks_verified and spec_eligible
        ),
        "purchaseAuthorized": False,
        "resizeAuthorized": False,
        "deploymentAuthorized": False,
        "status": "CAPACITY_RECOMMENDATION_READY_CONDITIONAL",
    }
