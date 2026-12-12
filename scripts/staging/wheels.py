"""Attest downloaded Linux wheels and create a transferable offline bundle."""

import hashlib
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
folder = ROOT / ".cache/s1-wheels"
manifest = {
    "requirementsSHA256": hashlib.sha256(
        (ROOT / "deploy/staging/requirements.lock").read_bytes()
    ).hexdigest(),
    "wheels": [
        {
            "file": p.name,
            "bytes": p.stat().st_size,
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        }
        for p in sorted(folder.glob("*.whl"))
    ],
}
(folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
archive = ROOT / ".cache/s1/wheels.tar"
with tarfile.open(archive, "w") as bundle:
    for path in sorted(folder.iterdir()):
        assert path.is_file() and path.suffix in {".whl", ".json"}
        bundle.add(path, arcname=path.name, recursive=False)
(ROOT / "docs/staging/evidence/offline-wheels.json").write_text(
    json.dumps(
        {
            **manifest,
            "archiveSHA256": hashlib.sha256(archive.read_bytes()).hexdigest(),
            "archiveBytes": archive.stat().st_size,
        },
        indent=2,
    )
)
print(
    json.dumps(
        {"wheels": len(manifest["wheels"]), "archiveBytes": archive.stat().st_size}
    )
)
