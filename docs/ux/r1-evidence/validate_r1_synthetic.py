"""Verify local capture artifacts and policy records; never opens a browser/API."""
import hashlib
import json
import struct
from datetime import UTC, datetime
from pathlib import Path


HERE = Path(__file__).resolve().parent
report = json.loads((HERE / "after-synthetic-manifest.json").read_text(encoding="utf-8"))
checks = []
for case in report["cases"]:
    image = (HERE / case["screenshot"]).read_bytes()
    png_width, png_height = struct.unpack(">II", image[16:24])
    passed = case["status"] == "CAPTURED" and image[:8] == b"\x89PNG\r\n\x1a\n"
    passed = passed and hashlib.sha256(image).hexdigest() == case["screenshotSHA256"]
    passed = passed and png_width == case["width"] and png_height >= 960
    passed = passed and not case["horizontalOverflow"] and not case["uncaughtExceptions"] and not case["unsupportedReads"]
    passed = passed and all(row["method"] == "GET" and row["forwarded"] is False and row["policy"] == "LOCAL_SYNTHETIC_GET" for row in case["apiRequests"])
    passed = passed and "AUDIT_SYNTHETIC_INVALID_TOKEN" not in case["text"] and "access_token" not in case["text"]
    if case["requestedPath"] == "/dashboard":
        passed = passed and "最近成品" not in case["text"] and "最近结束的订单" not in case["text"]
        passed = passed and not any(not action.get("href") and "确认预约" in action["label"] for action in case["actions"])
    if case["profile"] in ("photographer", "staff"):
        passed = passed and not any(row["path"] == "/api/v1/company/members" or row["path"].endswith("/photographers") for row in case["apiRequests"])
    if case["profile"] in ("create-pending", "platform"):
        passed = passed and not any(row["path"] in ("/api/v1/orders", "/api/v1/bookings", "/api/v1/company/members") for row in case["apiRequests"])
    checks.append({"id": case["id"], "passed": passed, "pngSize": [png_width, png_height], "apiGETs": len(case["apiRequests"])})

reviewed = ["dashboard-admin-1440-light", "dashboard-admin-390-light", "dashboard-admin-390-dark", "bookings-390-dark",
    "team-1440-light", "team-390-dark", "orders-1440-dark", "orders-390-light", "dashboard-photographer-1440-light",
    "dashboard-staff-390-dark", "company-pending-390-light", "platform-1440-dark", "dashboard-blocked-390-light",
    "dashboard-empty-1440-light", "dashboard-error-390-dark"]
validation = {"validatedAt": datetime.now(UTC).isoformat(), "evidenceMode": "RENDER_VERIFIED_SYNTHETIC_READ_ONLY",
    "checks": checks, "passed": all(row["passed"] for row in checks) and report["sourceStableDuringCapture"],
    "sourceStableDuringCapture": report["sourceStableDuringCapture"], "screenshotsVisuallyInspected": reviewed,
    "visualObservations": ["Representative desktop, narrow, light, dark and role pages have readable content and no visible clipping.",
        "The synthetic 503 case correctly shows failures rather than zero; existing ErrorState is repeated in three large blocks, making this page long."],
    "verificationLimit": "Validates component rendering and local artifacts only; no server authorization, business write or real user claim."}
(HERE / "after-synthetic-validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"passed": validation["passed"], "cases": len(checks), "visuallyInspected": len(reviewed), "failed": [row["id"] for row in checks if not row["passed"]]}))
raise SystemExit(0 if validation["passed"] else 1)
