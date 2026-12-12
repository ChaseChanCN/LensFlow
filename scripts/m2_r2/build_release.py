"""New API-only pilot patch. Retains every old R1/S1 image and archive unchanged."""

import io
import json
import subprocess
import tarfile
from datetime import UTC, datetime

from scripts.staging_v2.build_manifest import manifest
from scripts.staging_v2.common import ROOT, canonical, file_sha
from scripts.staging_v2.image_archive import verify_archive

PREFIX = [r"C:\Program Files\Docker\Docker\resources\bin\docker.exe",
          "--host", "npipe:////./pipe/dockerDesktopLinuxEngine"]
BASE = "sha256:ecc27d98a18957558085e6870a359607c7bf2708d6b2251d6e258f23466a298a"
R1_SOURCE = "454afae5932b7da529c138672dacbbeb83b9946252b9ca964feccfc0ddccef33"


def main():
    source = manifest(ROOT)
    sha = source["sourceSHA256"]
    folder = ROOT / "artifacts/m2-r2" / (
        datetime.now(UTC).strftime("%Y%m%d-%H%M%S") + "-" + sha[:12]
    )
    folder.mkdir(parents=True, exist_ok=False)
    record = {"status": "NOT_VERIFIED", "sourceSHA256": sha, "remoteUsed": False,
              "dependenciesChanged": False, "databaseMigration": False, "commands": []}

    def run(args, timeout=180):
        r = subprocess.run(PREFIX + args, capture_output=True, timeout=timeout, check=False)
        record["commands"].append({"argv": args, "exitCode": r.returncode})
        if r.returncode:
            raise RuntimeError("LOCAL_API_PATCH_OPERATION_FAILED")
        return r.stdout

    try:
        base_tag = "lensflow-m2-auth:" + R1_SOURCE
        old = json.loads(run(["image", "inspect", base_tag]))[0]
        if (old["Id"] != BASE
                or old["Config"]["Labels"].get("org.lensflow.source.sha256") != R1_SOURCE):
            raise RuntimeError("M2_R1_BASE_IDENTITY_MISMATCH")
        (folder / "source-manifest.json").write_bytes(canonical(source))
        context = folder / "context.tar"
        with tarfile.open(context, "x") as archive:
            inputs = [(row["path"], (ROOT / row["path"]).read_bytes())
                      for row in source["files"] if row["path"].startswith("backend/")]
            inputs += [("lensflow-source-manifest-v2.json", canonical(source)),
                       ("Dockerfile", (ROOT / "deploy/m2-r2/Dockerfile").read_bytes())]
            for name, data in inputs:
                item = tarfile.TarInfo(name)
                item.size, item.mode = len(data), 0o644
                archive.addfile(item, io.BytesIO(data))
        tag = "lensflow-m2-auth:" + sha
        args = ["build", "--network=none", "--pull=false", "--platform=linux/amd64",
                "--build-arg", "LENSFLOW_SOURCE_SHA256=" + sha, "-t", tag, "-"]
        with context.open("rb") as stream, (folder / "build.log").open("xb") as log:
            r = subprocess.run(PREFIX + args, stdin=stream, stdout=log,
                               stderr=subprocess.STDOUT, timeout=300, check=False)
        record["commands"].append({"argv": args, "exitCode": r.returncode})
        if r.returncode:
            raise RuntimeError("API_PATCH_BUILD_FAILED")
        if manifest(ROOT) != source:
            raise RuntimeError("SOURCE_CHANGED_DURING_BUILD")
        if json.loads(run(["image", "inspect", base_tag]))[0]["Id"] != BASE:
            raise RuntimeError("M2_R1_BASE_TAG_CHANGED_DURING_BUILD")
        inspected = json.loads(run(["image", "inspect", tag]))[0]
        if (inspected["Config"]["User"] != "10001:10001"
                or inspected["Config"]["Labels"].get("org.lensflow.source.sha256") != sha):
            raise RuntimeError("API_PATCH_SOURCE_OR_USER_MISMATCH")
        target = folder / "lensflow-m2-r2-api.docker.tar"
        run(["image", "save", "--output", str(target), tag])
        archive = verify_archive(target, source=sha)
        run(["run", "--rm", "--pull=never", "--network", "none", "--read-only",
             "--memory", "256m", "--cpus", "0.5", "--pids-limit", "32",
             "--entrypoint", "python", tag, "-m", "scripts.staging_v2.runtime",
             "verify", "--expected-source", sha], timeout=45)
        record.update(status="LOCAL_M2_R2_API_PATCH_VERIFIED", imageTag=tag,
                      imageID=inspected["Id"], configDigest=archive["configDigest"],
                      rootfsDiffIds=archive["rootfsDiffIds"], baseImage=BASE,
                      imageArchiveSHA256=file_sha(target), imageArchiveBytes=target.stat().st_size,
                      dockerfileSHA256=file_sha(ROOT / "deploy/m2-r2/Dockerfile"),
                      revision="e1a3b5c7d989")
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as error:
        record["failure"] = str(error) if type(error) is RuntimeError else type(error).__name__
    (folder / "release.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(json.dumps({"status": record["status"], "folder": str(folder),
                      "failure": record.get("failure")}))
    return 0 if record["status"] == "LOCAL_M2_R2_API_PATCH_VERIFIED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
