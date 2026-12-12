"""Never transfer pre-reboot verification to a different or unknown source."""

from .common import CANDIDATE, DEPLOYED, OLD, SHA, cli, load


def classify(source_sha, claim_current=False):
    if not isinstance(source_sha, str) or not SHA.fullmatch(source_sha):
        return {"ok": False, "status": "CURRENT_VERSION_UNKNOWN"}
    if source_sha == CANDIDATE:
        return {
            "ok": not claim_current,
            "status": "LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED",
            "built": False,
            "deployed": False,
            "inheritsHistoricalVerification": False,
        }
    if source_sha == DEPLOYED:
        return {
            "ok": not claim_current,
            "status": "HISTORICAL_PRE_REBOOT_ONLY",
            "currentRuntimeVerified": False,
            "inheritsHistoricalVerification": False,
        }
    return {
        "ok": not claim_current,
        "status": "LOCAL_CANDIDATE_UNVERIFIED",
        "inheritsHistoricalVerification": False,
        "currentRuntimeVerified": False,
    }


def analyze(root):
    delivery = load(root, OLD + "/delivery-status.json")
    return {
        "ok": delivery["deployedSource"]["sourceSHA"] == DEPLOYED
        and delivery["sourceOnlyCandidate"]["sourceSHA"] == CANDIDATE,
        "deployedBeforeReboot": {"sourceSHA": DEPLOYED, **classify(DEPLOYED)},
        "laterS1Candidate": {"sourceSHA": CANDIDATE, **classify(CANDIDATE)},
        "currentRemoteSource": "NOT_VERIFIED",
        "currentRuntimeClaimAllowed": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(analyze))
