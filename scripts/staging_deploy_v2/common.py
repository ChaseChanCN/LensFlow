"""Fixed delivery identity and create-only public evidence helpers."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from scripts.staging_v2.common import Refused, file_sha, write_new

__all__ = ["file_sha"]

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/staging-deploy-v2/evidence"
DELIVERY = ROOT / "artifacts/staging-build/docker-ready-20261024-01/delivery"
SOURCE = "318960140e184c3de818944c879cb616e1c26441280bf69cca883c4acb1b9831"
API_MANIFEST = "sha256:ba51da99f7865ecc7e8197c4858540f4422f814b1a22f6dcaf141f2a1b2b312d"
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
IMAGES = {
    "api": {
        "config": "sha256:9f46db043d469ce8baa79655f2987473b1793212d24cc166fabe881c35c96c2f",
        "manifest": API_MANIFEST,
        "index": API_MANIFEST,
    },
    "db": {
        "config": "sha256:6a2e324ebe59af6031c4c1cd96c1d5072c2ebc36563d2196365e43b8297c062d",
        "manifest": "sha256:cbf42f0edc946c0bc1b8eeed62403734e1f25dc67a3491455d07a92fdb558b28",
        "index": "sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36",
    },
    "proxy": {
        "config": "sha256:88f52f3d58a505b7e1ad96ca6969478517bcccb58418e75a54223271a64da7df",
        "manifest": "sha256:84ed8c0dd296c188bfc24ed506f46589e9285fb0b11cf3a04d91d524d3067e11",
        "index": "sha256:47928bf67eb62a1863cb08d9ecb52d3e704304ba614eaee17884204677702951",
    },
}
ARCHIVES = {
    "lensflow-api.oci.tar": (
        "api",
        165294080,
        "e059d0ed9948b40a3b44a5a3958fce8a76bf16c46519a8a59db2a9ded97f8b57",
    ),
    "lensflow-api.docker.tar": (
        "api",
        165295104,
        "d10bba7da6b8fa24b2527c159d1797b43e441d016f05b42a9e95ad02a5c30f10",
    ),
    "postgres16.docker.tar": (
        "db",
        116749312,
        "f4402d0a3646ebe13b1daf38068e7396cfd60fba5a6bc2ae836dd57636904df3",
    ),
    "nginx.docker.tar": (
        "proxy",
        26977280,
        "634cb27577746267d514c30022a08247f8576177d547bfa861f4be44a9d5aec6",
    ),
}


def now():
    return datetime.now(UTC).isoformat()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def emit(name, data):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,100}\.json", name):
        raise Refused("EVIDENCE_NAME_REFUSED")
    write_new(OUT / name, data)


def checked_digest(value):
    if not isinstance(value, str) or not DIGEST.fullmatch(value):
        raise Refused("IMMUTABLE_IMAGE_ID_REQUIRED")
    return value


def owned(labels, namespace, owner, source=SOURCE):
    if (
        not re.fullmatch(r"lensflow_s1_[a-f0-9]{16}", namespace)
        or not re.fullmatch(r"s1-owned:[a-f0-9]{64}", owner)
        or labels.get("com.docker.compose.project") != namespace
        or labels.get("lensflow.s1.owner") != owner
        or labels.get("lensflow.v2.source") != source
    ):
        raise Refused("RESOURCE_OWNER_NAMESPACE_SOURCE_MISMATCH")
    return True
