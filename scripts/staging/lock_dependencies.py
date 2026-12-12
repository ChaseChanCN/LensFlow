"""Pin the installed working dependency closure for Linux/Python 3.12 builds."""

import importlib.metadata as metadata
import sys
from pathlib import Path

from packaging.markers import default_environment
from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".cache/s1-pg-libs"))
names = [
    "fastapi",
    "uvicorn",
    "sqlalchemy",
    "alembic",
    "pydantic",
    "pydantic-settings",
    "python-jose",
    "cryptography",
    "passlib",
    "bcrypt",
    "python-multipart",
    "opencv-python-headless",
    "numpy",
    "Pillow",
    "httpx",
    "pytest",
    "pytest-asyncio",
    "email-validator",
    "ruff",
    "psycopg2-binary",
    "psutil",
    "PyYAML",
]
env = {
    **default_environment(),
    "sys_platform": "linux",
    "os_name": "posix",
    "platform_system": "Linux",
    "platform_machine": "x86_64",
    "extra": "",
}
found = {}
while names:
    name = names.pop()
    dist = metadata.distribution(name)
    name = dist.metadata["Name"]
    if name.lower() in found:
        continue
    found[name.lower()] = name + "==" + dist.version
    for entry in dist.requires or []:
        req = Requirement(entry)
        if req.marker is None or req.marker.evaluate(env):
            names.append(req.name)
lock = ROOT / "deploy/staging/requirements.lock"
lock.write_text("\n".join(found[k] for k in sorted(found)) + "\n", encoding="utf-8")
print("Pinned distributions:", len(found))
