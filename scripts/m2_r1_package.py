"""Seal the verified API-only release with explicit public inputs; never deploy."""

import hashlib
import io
import json
import tarfile
from pathlib import Path

from scripts.staging_v2.build_manifest import manifest
from scripts.staging_v2.common import ROOT, file_sha


def main():
    folder = ROOT / "artifacts/m2-r1/20261102-032802-454afae5932b"
    release = json.loads((folder / "release.json").read_text(encoding="utf-8"))
    if manifest(ROOT)["sourceSHA256"] != release["sourceSHA256"]:
        raise RuntimeError("SOURCE_CHANGED_AFTER_IMAGE_BUILD")
    evidence = ROOT / "docs/handoff/m2-r1-evidence"
    test_log = (evidence / "backend-candidate-full-regression.log").read_text(
        encoding="utf-8-sig"
    )
    if (
        "825 passed, 159 skipped, 39 warnings" not in test_log
        or "AFTER_TEST_SOURCE_SHA256=" + release["sourceSHA256"] not in test_log
    ):
        raise RuntimeError("FINAL_CANDIDATE_TEST_EVIDENCE_MISSING")
    if file_sha(folder / "lensflow-m2-api.docker.tar") != release["imageArchiveSHA256"]:
        raise RuntimeError("API_ARCHIVE_CHANGED")
    if file_sha(folder / "compose.m2-r1.override.json") != release["overrideSHA256"]:
        raise RuntimeError("OVERRIDE_CHANGED")

    inputs = {
        name: folder / name
        for name in (
            "lensflow-m2-api.docker.tar",
            "release.json",
            "source-manifest.json",
            "compose.m2-r1.override.json",
        )
    }
    inputs.update(
        {
            "operations/" + name: ROOT / "deploy/m2-r1" / name
            for name in ("UPGRADE.md", "auth.env.example", "remote_precheck.py", "READONLY_SCOPE.md")
        }
    )
    inputs.update(
        {
            "evidence/" + name: evidence / name
            for name in (
                "backend-candidate-full-regression.log",
                "image-auth-smoke.json",
                "staging-profile-tests-final.log",
                "platform-readiness.json",
                "browser-execution-probe.json",
            )
        }
    )
    inputs["evidence/postgres16-result.json"] = (
        evidence / "lf_m2r1_19fef80127124d65/result.json"
    )
    rows = [
        {"path": name, "bytes": path.stat().st_size, "sha256": file_sha(path)}
        for name, path in sorted(inputs.items())
    ]
    checksums = "".join(f"{row['sha256']}  {row['path']}\n" for row in rows).encode()
    target = folder / "lensflow-m2-r1-release.tar"
    with tarfile.open(target, "x", format=tarfile.USTAR_FORMAT) as archive:
        for row in rows:
            item = tarfile.TarInfo(row["path"])
            item.size = row["bytes"]
            item.mode = 0o644
            with inputs[row["path"]].open("rb") as stream:
                archive.addfile(item, stream)
        item = tarfile.TarInfo("ARTIFACTS.sha256")
        item.size = len(checksums)
        item.mode = 0o644
        archive.addfile(item, io.BytesIO(checksums))

    with tarfile.open(target, "r") as archive:
        expected = {row["path"]: row for row in rows}
        if set(archive.getnames()) != {*expected, "ARTIFACTS.sha256"}:
            raise RuntimeError("PACKAGE_MEMBERS_MISMATCH")
        if len(archive.getmembers()) != len(expected) + 1:
            raise RuntimeError("PACKAGE_DUPLICATE_MEMBERS")
        for item in archive:
            if not item.isfile() or Path(item.name).is_absolute() or ".." in item.name.split("/"):
                raise RuntimeError("PACKAGE_MEMBER_UNSAFE")
            stream = archive.extractfile(item)
            if item.name == "ARTIFACTS.sha256":
                if stream.read() != checksums:
                    raise RuntimeError("CHECKSUM_LIST_MISMATCH")
            elif hashlib.file_digest(stream, "sha256").hexdigest() != expected[item.name]["sha256"]:
                raise RuntimeError("PACKAGE_READBACK_HASH_MISMATCH")

    result = {
        "status": "LOCAL_API_ONLY_RELEASE_PACKAGE_VERIFIED",
        "path": target.relative_to(ROOT).as_posix(),
        "sha256": file_sha(target),
        "bytes": target.stat().st_size,
        "sourceSHA256": release["sourceSHA256"],
        "files": rows,
        "containsPrivateCredentialsOrBackup": False,
        "remoteDeploymentAuthorized": False,
        "readbackVerified": True,
    }
    with (evidence / "release-package.json").open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2)
        output.write("\n")
    print(json.dumps({k: v for k, v in result.items() if k != "files"}, indent=2))


if __name__ == "__main__":
    main()
