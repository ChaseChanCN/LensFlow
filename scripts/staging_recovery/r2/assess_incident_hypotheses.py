"""Missing logs never mean no OOM; synthetic inputs never confirm an incident cause."""

from .common import cli, instant
from .project_remote_evidence import project


def assess(data, now=None):
    evidence = data.get("observations", [])
    if not isinstance(evidence, list) or len(evidence) > 20:
        return {"ok": False, "status": "BOUNDED_OBSERVATION_LIST_REQUIRED"}
    supported = set()
    missing = []
    try:
        start, end = (instant(data.get("incidentWindow", {}).get(key)) for key in ("start", "end"))
        if end < start:
            raise ValueError("Invalid window")
    except ValueError:
        start = end = None
        missing.append("INCIDENT_WINDOW_NOT_VERIFIED")
    for record in evidence:
        result = project(record, now)
        if not result.get("ok"):
            missing.append(result["status"])
            continue
        if record.get("kind") != "log":
            continue
        for event in result.get("events", []):
            if start is not None and start <= instant(event["time"]) <= end:
                supported.add(event["kind"])
    mapping = {
        "H1_MEMORY": {"OOM", "MEMORY_PRESSURE"},
        "H2_CPU": {"CPU_PRESSURE"},
        "H3_IO": {"IO_ERROR", "WAL_ERROR"},
        "H4_SSH": {"SSH_BANNER_TIMEOUT"},
        "H5_DAEMON": {"DAEMON_ERROR"},
        "H6_EXISTING_SERVICES": {"SERVICE_ERROR"},
    }
    return {
        "ok": True,
        "status": "LOCAL_HYPOTHESIS_ASSESSMENT_ONLY",
        "hypotheses": {
            name: "EVIDENCE_SUPPORTS_HYPOTHESIS_IN_INPUT" if kinds & supported else "NOT_VERIFIED"
            for name, kinds in mapping.items()
        },
        "rootCause": "NOT_VERIFIED",
        "missingEvidence": missing,
        "oomEvidence": "OBSERVED_IN_INPUT" if "OOM" in supported else "OOM_EVIDENCE_UNAVAILABLE",
        "historicalMetrics": "HISTORICAL_METRICS_UNAVAILABLE",
        "multipleFactors": "MULTIPLE_CONTRIBUTING_FACTORS_POSSIBLE"
        if len(supported) > 1
        else "NOT_VERIFIED",
        "actualIncidentCauseConfirmed": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(assess))
