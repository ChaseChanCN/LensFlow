"""Memory envelope arithmetic is not a measured safe concurrency limit."""

import math

from .common import cli


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def analyze(data):
    required = [
        "host_total_mib",
        "baseline_peak_mib",
        "swap_mib",
        "daemon_kernel_reserve_mib",
        "peak_margin_mib",
        "measurement_age_seconds",
        "measurement_window_seconds",
        "available_mib",
        "swap_used_mib",
        "cpu_busy_percent",
        "io_wait_percent",
        "memory_pressure_percent",
        "disk_free_mib",
        "inode_free_percent",
        "test_concurrency",
    ]
    missing = [key for key in required if data.get(key) is None]
    if missing or data.get("baseline_verified") is not True:
        return {
            "ok": False,
            "allowed": False,
            "status": "RESOURCE_BASELINE_REQUIRED",
            "missing": missing,
            "safeConcurrency": None,
            "remoteLoadTests": "REMOTE_LOAD_TESTS_DISABLED",
        }
    if any(not number(data[key]) or data[key] < 0 for key in required):
        return {"ok": False, "allowed": False, "status": "INVALID_MEASUREMENT"}
    containers = data.get("containers_mib")
    if (
        not isinstance(containers, dict)
        or not containers
        or any(not number(v) or v <= 0 for v in containers.values())
    ):
        return {"ok": False, "allowed": False, "status": "INVALID_CONTAINER_BUDGET"}
    if (
        data["host_total_mib"] <= 0
        or data["measurement_age_seconds"] > 300
        or data["measurement_window_seconds"] < 900
        or data["available_mib"] > data["host_total_mib"]
        or data["baseline_peak_mib"] > data["host_total_mib"]
        or data["swap_used_mib"] > data["swap_mib"]
        or any(
            data[key] > 100
            for key in [
                "cpu_busy_percent",
                "io_wait_percent",
                "memory_pressure_percent",
                "inode_free_percent",
            ]
        )
        or int(data["test_concurrency"]) != data["test_concurrency"]
    ):
        return {"ok": False, "allowed": False, "status": "STALE_OR_INCONSISTENT_BASELINE"}
    envelope = (
        sum(containers.values())
        + data["baseline_peak_mib"]
        + data["daemon_kernel_reserve_mib"]
        + data["peak_margin_mib"]
    )
    # Swap is deliberately excluded from capacity. tmpfs/page cache inside a cgroup
    # must not be added a second time to its memory.max envelope.
    low_load = (
        envelope <= data["host_total_mib"]
        and sum(containers.values()) + data["daemon_kernel_reserve_mib"] + data["peak_margin_mib"]
        <= data["available_mib"]
        and data["swap_used_mib"] == 0
        and data["cpu_busy_percent"] <= 50
        and data["io_wait_percent"] <= 5
        and data["memory_pressure_percent"] == 0
        and data["disk_free_mib"] >= 2048
        and data["inode_free_percent"] >= 10
        and data["peak_margin_mib"] >= 256
        and data["daemon_kernel_reserve_mib"] >= 128
        and data["test_concurrency"] <= 1
    )
    return {
        "ok": True,
        "allowed": low_load,
        "status": "LOW_LOAD_REVIEW_ONLY" if low_load else "RESOURCE_BUDGET_DENIED",
        "plannedEnvelopeMiB": envelope,
        "headroomMiB": data["host_total_mib"] - envelope,
        "swapCountedAsCapacity": False,
        "safeConcurrency": None,
        "deploymentAuthorized": False,
        "remoteLoadTests": "REMOTE_LOAD_TESTS_DISABLED",
        "thresholds": "S1R_CONSERVATIVE_REVIEW_POLICY_NOT_HOST_CAPACITY_PROOF",
    }


if __name__ == "__main__":
    raise SystemExit(cli(analyze, needs_input=True))
