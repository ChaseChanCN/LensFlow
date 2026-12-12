"""Fresh API-only release candidate. No remote operation or historical overwrite."""

import io
import json
import subprocess
import tarfile
from datetime import UTC, datetime

from scripts.staging_v2.build_manifest import manifest
from scripts.staging_v2.common import ROOT, canonical, file_sha
from scripts.staging_v2.image_archive import verify_archive

DOCKER = [r"C:\Program Files\Docker\Docker\resources\bin\docker.exe", "--host", "npipe:////./pipe/dockerDesktopLinuxEngine"]
BASE_TAG = "lensflow-m2-auth:933d83ab28e1122e7b283b0dc584a5a18f621355a2faffffcc94cdbe19024f1f"
BASE_ID = "sha256:370d25e9d9011025f351c499f517187e63bded0b72874941c8dab5b1cb29f420"


def main():
    source = manifest(ROOT)
    sha = source["sourceSHA256"]
    folder = ROOT / "artifacts/roadshow" / (datetime.now(UTC).strftime("%Y%m%d-%H%M%S") + "-" + sha[:12])
    folder.mkdir(parents=True, exist_ok=False)
    report = {"status": "NOT_VERIFIED", "sourceSHA256": sha, "revision": "f2b4c6d8e090",
              "remoteUsed": False, "dependenciesChanged": False, "baseImage": BASE_ID}

    def run(args, timeout=120):
        result = subprocess.run(DOCKER + args, capture_output=True, timeout=timeout)
        if result.returncode:
            (folder / "failure.txt").write_bytes(result.stderr[-5000:])
            raise RuntimeError("LOCAL_RELEASE_OPERATION_FAILED")
        return result.stdout

    try:
        old = json.loads(run(["image", "inspect", BASE_TAG]))[0]
        if old["Id"] != BASE_ID or old["Config"]["Labels"].get("org.lensflow.source.sha256") != BASE_TAG.split(":")[-1]:
            raise RuntimeError("M2_R2_BASE_IDENTITY_MISMATCH")
        (folder / "source-manifest.json").write_bytes(canonical(source))
        with tarfile.open(folder / "context.tar", "x") as archive:
            inputs = [(row["path"], (ROOT / row["path"]).read_bytes()) for row in source["files"]]
            inputs += [("lensflow-source-manifest-v2.json", canonical(source)),
                       ("Dockerfile", (ROOT / "deploy/roadshow/Dockerfile").read_bytes())]
            for name, data in inputs:
                item = tarfile.TarInfo(name); item.size, item.mode = len(data), 0o644
                archive.addfile(item, io.BytesIO(data))
        tag = "lensflow-roadshow:" + sha
        with (folder / "context.tar").open("rb") as stream, (folder / "build.log").open("xb") as log:
            result = subprocess.run(DOCKER + ["build", "--network=none", "--pull=false", "--platform=linux/amd64",
                                             "--build-arg", "LENSFLOW_SOURCE_SHA256=" + sha, "-t", tag, "-"],
                                    stdin=stream, stdout=log, stderr=subprocess.STDOUT, timeout=240)
        if result.returncode or manifest(ROOT) != source:
            raise RuntimeError("BUILD_FAILED_OR_SOURCE_CHANGED")
        image = json.loads(run(["image", "inspect", tag]))[0]
        if image["Config"]["User"] != "10001:10001" or image["Config"]["Labels"].get("org.lensflow.source.sha256") != sha:
            raise RuntimeError("IMAGE_IDENTITY_MISMATCH")
        run(["run", "--rm", "--pull=never", "--network", "none", "--read-only", "--memory", "256m", "--cpus", "0.5",
             "--pids-limit", "32", "--entrypoint", "python", tag, "-m", "scripts.staging_v2.runtime", "verify", "--expected-source", sha])
        target = folder / "lensflow-roadshow-api.docker.tar"
        run(["image", "save", "--output", str(target), tag])
        archived = verify_archive(target, source=sha)
        if json.loads(run(["image", "inspect", BASE_TAG]))[0]["Id"] != BASE_ID:
            raise RuntimeError("HISTORICAL_IMAGE_CHANGED")
        report.update(status="LOCAL_ROADSHOW_API_VERIFIED", imageTag=tag, imageID=image["Id"],
                      configDigest=archived["configDigest"], rootfsDiffIds=archived["rootfsDiffIds"],
                      imageArchiveSHA256=file_sha(target), imageArchiveBytes=target.stat().st_size,
                      dockerfileSHA256=file_sha(ROOT / "deploy/roadshow/Dockerfile"))
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
        report["error"] = str(error) if isinstance(error, RuntimeError) else type(error).__name__
    (folder / "release.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"status": report["status"], "folder": str(folder), "error": report.get("error")}))
    return 0 if report["status"] == "LOCAL_ROADSHOW_API_VERIFIED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
