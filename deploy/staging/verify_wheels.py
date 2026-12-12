"""Verify the entire offline dependency bundle before installing anything."""

import hashlib
import json
from pathlib import Path

root = Path("/opt/wheelhouse")
manifest = json.loads((root / "manifest.json").read_text())
assert (
    hashlib.sha256(Path("/tmp/requirements.lock").read_bytes()).hexdigest()
    == manifest["requirementsSHA256"]
)
assert set(p.name for p in root.glob("*.whl")) == set(
    p["file"] for p in manifest["wheels"]
)
for wheel in manifest["wheels"]:
    path = root / wheel["file"]
    assert path.parent == root and path.suffix == ".whl" and not path.is_symlink()
    assert hashlib.sha256(path.read_bytes()).hexdigest() == wheel["sha256"]
print("Offline wheel integrity verified:", len(manifest["wheels"]))
