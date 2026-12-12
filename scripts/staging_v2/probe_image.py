"""Container-local source/dependency/import probe; no database or network required."""

import importlib
import importlib.metadata
import json
import re
import subprocess
import sys

from .common import ROOT, Refused, canonical
from .runtime import verify_source


def probe(source):
    verify_source(source)
    lock = ROOT / "deploy/staging-v2/build/requirements.lock"
    versions = {}
    for line in lock.read_text().splitlines():
        match = re.fullmatch(
            r"([A-Za-z0-9_.-]+)==([^ ]+) --hash=sha256:[0-9a-f]{64}", line
        )
        if not match:
            raise Refused("IMAGE_DEPENDENCY_LOCK_FORMAT")
        name, version = match.groups()
        if importlib.metadata.version(name) != version:
            raise Refused("IMAGE_DEPENDENCY_VERSION_MISMATCH")
        versions[name] = version
    check = subprocess.run(
        [sys.executable, "-m", "pip", "check"],
        capture_output=True,
        timeout=30,
        check=False,
    )
    if check.returncode != 0:
        raise Refused("IMAGE_PIP_CHECK_FAILED")
    for module in (
        "fastapi",
        "uvicorn",
        "psycopg2",
        "numpy",
        "cv2",
        "cryptography",
        "httptools",
        "uvloop",
        "watchfiles",
        "websockets",
    ):
        importlib.import_module(module)
    import os

    if os.getuid() == 0:
        raise Refused("IMAGE_EXECUTED_AS_ROOT")
    return {
        "status": "VERIFIED_IMAGE_CONTENT",
        "sourceSHA256": source,
        "pythonVersion": sys.version.split()[0],
        "uid": os.getuid(),
        "installedVersions": versions,
        "pipCheckExitCode": check.returncode,
        "glibc": __import__("platform").libc_ver(),
        "databaseOrNetworkUsed": False,
    }


if __name__ == "__main__":
    try:
        print(canonical(probe(sys.argv[1])).decode(), end="")
    except Exception as exc:  # noqa: BLE001 -- never emit raw environment/import diagnostics
        print(
            json.dumps(
                {
                    "status": str(exc)
                    if isinstance(exc, Refused)
                    else "IMAGE_PROBE_FAILED"
                }
            )
        )
        raise SystemExit(2)
