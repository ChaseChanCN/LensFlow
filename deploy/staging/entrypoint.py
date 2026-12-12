"""Validated entrypoint; never applies schema or provisions accounts on startup."""

import os
import sys
from pathlib import Path

sys.path.insert(0, "/app")
from app.core.config import settings
from app.core.staging import validate_staging

validate_staging(settings)
workers = int(os.environ.get("S1_WORKERS", "2"))
if workers not in (1, 2):
    raise SystemExit("S1 supports only one or two bounded workers")
Path(settings.storage_local_path).mkdir(parents=True, exist_ok=True)
os.execv(
    sys.executable,
    [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "0.0.0.0",
        "--port",
        "8000",
        "--workers",
        str(workers),
        "--no-access-log",
        "--no-proxy-headers",
        "--timeout-graceful-shutdown",
        "20",
    ],
)
