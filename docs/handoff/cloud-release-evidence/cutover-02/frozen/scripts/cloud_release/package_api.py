"""Freeze current dirty-tree API bytes for an application-only offline Docker build.

The old source/runtime format is reused unchanged. The operator outside its
historical roots has a separate reviewed SHA in the context manifest and image
label; both are part of the release identity. No Docker or remote side effects.
"""

import io
import json
import tarfile
from datetime import UTC, datetime
from pathlib import Path

from scripts.staging_v2.build_manifest import manifest, verify
from scripts.staging_v2.common import (
    ROOT,
    canonical,
    file_sha,
    path_under,
    public_bytes,
    sha,
)

BASE_IMAGE_ID = (
    "sha256:bdeee6cf60007d1becf5b04131e75430ddc055cb239a11f0498913d9e88ae583"
)
OPERATOR = "backend/scripts/create_admin.py"
DOCKERFILE = "deploy/cloud-release/Dockerfile"


def require(condition, code):
    if not condition:
        raise RuntimeError(code)


def snapshot(root):
    source = manifest(root)
    verify(source)
    # path_under rejects parent traversal, symlinks/junctions and private suffixes.
    supplemental = []
    for name in (OPERATOR, DOCKERFILE):
        path = path_under(root, name)
        body = public_bytes(path.read_bytes())
        require(len(body) <= 256 * 1024, "SUPPLEMENTAL_FILE_BUDGET")
        supplemental.append({"path": name, "bytes": len(body), "sha256": sha(body)})
    return source, supplemental


def verify_context(path, inputs):
    with tarfile.open(path, "r:") as archive:
        members = archive.getmembers()
        require(
            [m.name for m in members] == [r["path"] for r in inputs],
            "CONTEXT_MEMBER_LIST",
        )
        for item, row in zip(members, inputs, strict=True):
            require(
                item.isfile()
                and not item.issym()
                and not item.islnk()
                and item.size == row["bytes"],
                "CONTEXT_MEMBER_TYPE_OR_SIZE",
            )
            with archive.extractfile(item) as stream:
                require(sha(stream.read()) == row["sha256"], "CONTEXT_MEMBER_SHA")


def package_api(root=ROOT, output_root=None):
    root = Path(root).resolve()
    output_root = Path(output_root or root / "artifacts/cloud-release/api")
    source, extra = snapshot(root)
    operator = next(r for r in extra if r["path"] == OPERATOR)
    dockerfile = next(r for r in extra if r["path"] == DOCKERFILE)
    metadata = {
        "sourceSHA256": source["sourceSHA256"],
        "operatorSHA256": operator["sha256"],
        "dockerfileSHA256": dockerfile["sha256"],
        "baseImageID": BASE_IMAGE_ID,
        "targetRevision": "f3c4a7b9d10e",
    }
    release_id = sha(canonical(metadata))
    folder = output_root / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + release_id[:12]
    )
    folder.mkdir(parents=True, exist_ok=False)
    with (folder / "source-manifest.json").open("xb") as stream:
        stream.write(canonical(source))
    payload = [
        (r["path"], path_under(root, r["path"]).read_bytes()) for r in source["files"]
    ]
    payload += [
        (OPERATOR, path_under(root, OPERATOR).read_bytes()),
        ("Dockerfile", path_under(root, DOCKERFILE).read_bytes()),
        ("lensflow-source-manifest-v2.json", canonical(source)),
    ]
    inputs = [
        {"path": name, "bytes": len(body), "sha256": sha(body)}
        for name, body in payload
    ]
    require(len({r["path"] for r in inputs}) == len(inputs), "CONTEXT_PATH_COLLISION")
    target = folder / "context.tar"
    with tarfile.open(target, "x:", format=tarfile.PAX_FORMAT) as archive:
        for name, body in payload:
            public_bytes(body)
            item = tarfile.TarInfo(name)
            item.size, item.mode = len(body), 0o644
            archive.addfile(item, io.BytesIO(body))
    verify_context(target, inputs)
    require(snapshot(root) == (source, extra), "SOURCE_CHANGED_DURING_PACKAGE")
    report = {
        "schemaVersion": 1,
        "status": "API_CONTEXT_VERIFIED_NOT_BUILT",
        **metadata,
        "releaseSHA256": release_id,
        "contextSHA256": file_sha(target),
        "contextBytes": target.stat().st_size,
        "inputs": inputs,
        "dependenciesChanged": False,
        "remoteUsed": False,
        "built": False,
        "deployed": False,
    }
    with (folder / "release.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    return folder, report


def main():
    folder, report = package_api()
    print(
        json.dumps(
            {
                k: report[k]
                for k in (
                    "status",
                    "sourceSHA256",
                    "releaseSHA256",
                    "operatorSHA256",
                    "contextSHA256",
                    "contextBytes",
                )
            }
        )
    )
    print(str(folder))


if __name__ == "__main__":
    main()
