"""Run baseline in a copy with no .env, development DB or customer media."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument("--run", default="baseline")
parser.add_argument("--tests", nargs="*", default=[])
args = parser.parse_args()
assert args.run.replace("-", "").isalnum()
target = ROOT / ".cache" / ("s1-" + args.run) / "backend"
target.mkdir(parents=True, exist_ok=False)
for name in ["app", "alembic", "tests", "scripts"]:
    shutil.copytree(
        ROOT / "backend" / name,
        target / name,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
for name in ["alembic.ini", "pyproject.toml"]:
    shutil.copy2(ROOT / "backend" / name, target / name)
manifest = json.loads(
    (ROOT / "backend/tests/fixtures/metadata-manifest.json").read_text(encoding="utf-8")
)
for entry in manifest["files"]:
    for key in ["path", "source_record"]:
        source = (ROOT / entry[key]).resolve()
        assert source.is_relative_to(ROOT) and source.suffix in {
            ".jpg",
            ".json",
            ".md",
            ".jpeg",
            ".png",
        }
        dest = target.parent / source.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
out = ROOT / "docs/staging/evidence"
cmd = [
    sys.executable,
    "-m",
    "pytest",
    "-q",
    *args.tests,
    "--junitxml=" + str(out / (args.run + ".xml")),
]
env = os.environ.copy()
env["PYTHONPATH"] = str(target)
assert not (out / (args.run + ".log")).exists()
with (out / (args.run + ".log")).open("w", encoding="utf-8") as log:
    result = subprocess.run(
        cmd, cwd=target, env=env, stdout=log, stderr=subprocess.STDOUT
    )
(out / (args.run + "-result.json")).write_text(
    json.dumps(
        {
            "command": ["python", "-m", "pytest", "-q", *args.tests],
            "exit": result.returncode,
            "isolatedCopy": True,
        }
    )
)
print(result.returncode)
raise SystemExit(result.returncode)
