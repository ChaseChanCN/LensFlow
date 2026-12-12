"""Freeze an app-only increment on the actual current API, without Docker/network.

V2 source/runtime identity is unchanged. The separate Dockerfile and operator
digests are bound into the context receipt. Historical release constants stay
untouched. Preparation does not build an image or confer deployment authority.
"""

import argparse
import io
import json
import tarfile
from datetime import UTC, datetime
from pathlib import Path

from scripts.cloud_release.package_api import verify_context
from scripts.staging_v2.build_manifest import manifest, verify
from scripts.staging_v2.common import (
    ROOT,
    canonical,
    file_sha,
    path_under,
    public_bytes,
    sha,
)

BASE_IMAGE_ID = "sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0"
OPERATOR = "backend/scripts/create_admin.py"
DOCKERFILE = "deploy/auth-continuous/Dockerfile"


def require(condition, code):
    if not condition:
        raise RuntimeError(code)


def snapshot(root=ROOT):
    source = manifest(root)
    verify(source)
    extra = []
    for name in (OPERATOR, DOCKERFILE):
        body = public_bytes(path_under(root, name).read_bytes())
        require(len(body) <= 256 * 1024, "CONTINUOUS_SUPPLEMENTAL_FILE_BUDGET")
        extra.append({"path": name, "bytes": len(body), "sha256": sha(body)})
    return source, extra


def package_api(root=ROOT, output_root=None):
    root = Path(root).resolve()
    output_root = Path(output_root or root / "deploy/auth-continuous/packages")
    source, extra = snapshot(root)
    metadata = {
        "sourceSHA256": source["sourceSHA256"],
        "operatorSHA256": extra[0]["sha256"],
        "dockerfileSHA256": extra[1]["sha256"],
        "baseImageID": BASE_IMAGE_ID,
        "targetRevision": "f3c4a7b9d10e",
        "releaseKind": "continuous-auth",
    }
    release = sha(canonical(metadata))
    payload = [(r["path"], path_under(root, r["path"]).read_bytes()) for r in source["files"]]
    payload.extend(((OPERATOR, path_under(root, OPERATOR).read_bytes()),
                    ("Dockerfile", path_under(root, DOCKERFILE).read_bytes()),
                    ("lensflow-source-manifest-v2.json", canonical(source))))
    inputs = [{"path": name, "bytes": len(data), "sha256": sha(data)} for name, data in payload]
    require(len({r["path"].casefold() for r in inputs}) == len(inputs), "CONTINUOUS_CONTEXT_COLLISION")
    require(len(inputs) <= 3005 and sum(r["bytes"] for r in inputs) <= 20 * 1024**2,
            "CONTINUOUS_CONTEXT_BUDGET")
    # Validate source records before producing even a local artifact.
    for row, (_, body) in zip(source["files"], payload, strict=False):
        require(len(body) == row["bytes"] and sha(body) == row["sha256"], "CONTINUOUS_SOURCE_CHANGED")
    folder = output_root / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + release[:12])
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "source-manifest.json").write_bytes(canonical(source))
    target = folder / "context.tar"
    with tarfile.open(target, "x:", format=tarfile.PAX_FORMAT) as archive:
        for name, data in payload:
            public_bytes(data)
            item = tarfile.TarInfo(name)
            item.size, item.mode = len(data), 0o644
            archive.addfile(item, io.BytesIO(data))
    verify_context(target, inputs)
    require(snapshot(root) == (source, extra), "CONTINUOUS_SOURCE_CHANGED_DURING_PACKAGE")
    input_bytes = canonical(inputs)
    (folder / "build-inputs.json").write_bytes(input_bytes)
    report = {
        "schemaVersion": 1, "status": "CONTINUOUS_API_CONTEXT_VERIFIED_NOT_BUILT", **metadata,
        "releaseSHA256": release, "contextSHA256": file_sha(target),
        "contextBytes": target.stat().st_size, "inputs": inputs,
        "inputsSHA256": sha(input_bytes), "inputsBytes": len(input_bytes),
        "dependenciesChanged": False, "remoteUsed": False, "built": False, "deployed": False,
    }
    with (folder / "release.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    return folder, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", "--output-root", dest="out", help="Create a new release directory beneath this output root")
    args = parser.parse_args()
    folder, report = package_api(output_root=args.out)
    print(json.dumps({k: report[k] for k in ("status", "sourceSHA256", "releaseSHA256", "contextSHA256", "contextBytes")}))
    print(str(folder))


if __name__ == "__main__":
    main()
