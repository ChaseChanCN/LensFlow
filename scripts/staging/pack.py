"""Allowlisted source bundle only. No .env, local DB, private media or Git data."""

import argparse
import hashlib
import json
import tarfile
from pathlib import Path

from staging import public_source

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument("--run", required=True)
args = parser.parse_args()
assert args.run.replace("-", "").isalnum()
output = ROOT / ".cache/s1" / (args.run + ".tar.gz")
evidence = ROOT / "docs/staging/evidence" / (args.run + ".json")
if output.exists() or evidence.exists():
    raise SystemExit("Refusing to overwrite a source bundle or its evidence")
files = []
for name in [
    "backend/app",
    "backend/alembic",
    "backend/tests",
    "backend/scripts",
    "deploy/staging",
    "scripts/staging",
]:
    files.extend(
        p
        for p in (ROOT / name).rglob("*")
        if p.is_file()
        and public_source(p)
        and not any(x in p.parts for x in [".runtime", "__pycache__"])
        and p.suffix != ".pyc"
    )
files.extend(ROOT / name for name in ["backend/alembic.ini", "backend/pyproject.toml"])
output.parent.mkdir(parents=True, exist_ok=True)
with tarfile.open(output, "w:gz") as archive:
    for p in sorted(set(files)):
        relative = p.relative_to(ROOT).as_posix()
        if p.name.startswith(".env") and not p.name.endswith(".example"):
            raise SystemExit("Unapproved env file in bundle")
        if p.suffix in {".db", ".sqlite", ".pem", ".key"}:
            raise SystemExit("Unapproved credential/database in bundle")
        archive.add(p, arcname=relative, recursive=False)
manifest = {
    "file": output.relative_to(ROOT).as_posix(),
    "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    "bytes": output.stat().st_size,
    "entries": [
        {
            "file": p.relative_to(ROOT).as_posix(),
            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        }
        for p in sorted(set(files))
    ],
}
evidence.write_text(json.dumps(manifest, indent=2))
print(json.dumps({k: v for k, v in manifest.items() if k != "entries"}))
