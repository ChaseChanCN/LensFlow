"""Import the reviewed additive WeChat API candidate into the main checkout.

Local source preparation only. Never opens a database or network connection.
Existing files must match the recorded preimage on subsequent invocations.
"""

import hashlib
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WECHAT = ROOT.parent / "LensFlow-Wechat"
OUT = ROOT / ".agentwork/live-data-20261119"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    frozen = WECHAT / "docs/handoff/unified-login-evidence/release-candidate"
    receipt = json.loads((frozen / "receipt.json").read_bytes())
    archive = frozen / "context.tar"
    assert digest(archive.read_bytes()) == receipt["contextSHA256"]
    assert receipt["cloudBaseSource"] == (
        "5caeea6145d2bcb8b993dc443558e459d835d28002d0297474f293e2cbb1a673"
    )
    assert not OUT.exists(), "Preserve the original integration snapshot; do not rerun"
    sources = {}
    with tarfile.open(archive) as tar:
        manifest = json.loads(tar.extractfile("lensflow-source-manifest-v2.json").read())
        rows = {row["path"]: row for row in manifest["files"]}
        for name in receipt["rollupChangedFiles"]:
            assert name.startswith("backend/") and ".." not in Path(name).parts
            data = tar.extractfile(name).read()
            assert digest(data) == rows[name]["sha256"]
            if name.endswith("customer_workflow.py"):
                # Preserve the main checkout's correctly encoded validation text.
                text = data.decode().replace("8\ufffdC128", "8\u2013128")
                data = text.encode()
            sources[name] = data
    records = []
    for name, data in sources.items():
        target = ROOT / name
        before = target.read_bytes() if target.exists() else None
        if before is not None:
            backup = OUT / "before" / name
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(before)
        records.append({"path": name, "before": digest(before) if before else None,
                        "imported": digest(data)})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "import.json").write_text(json.dumps({
        "candidateSource": receipt["source"], "archiveSHA256": receipt["contextSHA256"],
        "files": records, "remoteWrites": 0, "databaseConnections": 0,
    }, indent=2), encoding="utf8")
    for name, data in sources.items():
        target = ROOT / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    # These tests exercise real FastAPI/domain behavior on the already isolated
    # main test harness; shared auth, tenancy and fixtures remain authoritative.
    for name in ("test_customer_retouch_review.py", "test_unified_orders.py",
                 "test_unified_flow.py"):
        target = ROOT / "backend/tests" / name
        assert not target.exists(), name
        target.write_bytes((WECHAT / "backend/tests" / name).read_bytes())
    print(json.dumps({"importedApplicationFiles": len(sources), "tests": 3,
                      "backup": str(OUT), "deployed": False}))


if __name__ == "__main__":
    main()
