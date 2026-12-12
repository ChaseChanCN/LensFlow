"""Build only the additive M2 API image from the reviewed cached API dependency layer.

No SSH, API/PG/proxy service startup, dependency install, pull or global cleanup.
Source identity uses the established manifest; release Dockerfile/config separately sealed.
"""

import io
import json
import subprocess
import tarfile
from datetime import UTC, datetime

from scripts.staging_v2.build_manifest import manifest
from scripts.staging_v2.common import ROOT, canonical, file_sha
from scripts.staging_v2.image_archive import verify_archive

DOCKER = r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"
PREFIX = [DOCKER, "--host", "npipe:////./pipe/dockerDesktopLinuxEngine"]
BASE = "sha256:8df4b957d20cfcc47ccd240c9fdeb958bcc3f10aeaf8ce9e14f7bac6a0f229d0"


def main():
    source = manifest(ROOT)
    sha = source["sourceSHA256"]
    folder = (
        ROOT
        / "artifacts/m2-r1"
        / (datetime.now(UTC).strftime("%Y%m%d-%H%M%S") + "-" + sha[:12])
    )
    folder.mkdir(parents=True, exist_ok=False)
    record = {
        "status": "NOT_VERIFIED",
        "sourceSHA256": sha,
        "remoteUsed": False,
        "dependenciesChanged": False,
        "commands": [],
    }

    def run(args, log=None, timeout=180):
        if log:
            with (folder / log).open("xb") as stream:
                r = subprocess.run(
                    PREFIX + args,
                    stdout=stream,
                    stderr=subprocess.STDOUT,
                    timeout=timeout,
                    check=False,
                )
        else:
            r = subprocess.run(
                PREFIX + args, capture_output=True, timeout=timeout, check=False
            )
        record["commands"].append({"argv": args, "exitCode": r.returncode})
        if r.returncode:
            raise RuntimeError("LOCAL_M2_IMAGE_OPERATION_FAILED")
        return r.stdout if not log else None

    try:
        old = json.loads(run(["image", "inspect", BASE]))[0]
        if (
            old["Config"]["Labels"].get("org.lensflow.source.sha256")
            != "0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6"
        ):
            raise RuntimeError("REVIEWED_BASE_SOURCE_MISMATCH")
        (folder / "source-manifest.json").write_bytes(canonical(source))
        context = folder / "context.tar"
        with tarfile.open(context, "x") as archive:
            for row in source["files"]:
                # The base already contains the frozen scripts/deploy dependency/runtime files.
                if not row["path"].startswith("backend/"):
                    continue
                data = (ROOT / row["path"]).read_bytes()
                item = tarfile.TarInfo(row["path"])
                item.size = len(data)
                item.mode = 0o644
                archive.addfile(item, io.BytesIO(data))
            for name, data in [
                ("lensflow-source-manifest-v2.json", canonical(source)),
                ("Dockerfile", (ROOT / "deploy/m2-r1/Dockerfile").read_bytes()),
            ]:
                item = tarfile.TarInfo(name)
                item.size = len(data)
                item.mode = 0o644
                archive.addfile(item, io.BytesIO(data))
        tag = "lensflow-m2-auth:" + sha
        with context.open("rb") as stream, (folder / "build.log").open("xb") as log:
            args = [
                "build",
                "--network=none",
                "--pull=false",
                "--platform=linux/amd64",
                "--build-arg",
                "LENSFLOW_SOURCE_SHA256=" + sha,
                "-t",
                tag,
                "-",
            ]
            result = subprocess.run(
                PREFIX + args,
                stdin=stream,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=300,
                check=False,
            )
        record["commands"].append({"argv": args, "exitCode": result.returncode})
        if result.returncode:
            raise RuntimeError("M2_API_BUILD_FAILED")
        if manifest(ROOT) != source:
            raise RuntimeError("SOURCE_CHANGED_DURING_BUILD")
        inspected = json.loads(run(["image", "inspect", tag]))[0]
        if (
            inspected["Config"]["User"] != "10001:10001"
            or inspected["Config"]["Labels"].get("org.lensflow.source.sha256") != sha
        ):
            raise RuntimeError("NEW_IMAGE_SOURCE_OR_USER_MISMATCH")
        run(
            [
                "image",
                "save",
                "--output",
                str(folder / "lensflow-m2-api.docker.tar"),
                tag,
            ],
            "export.log",
            180,
        )
        archive = verify_archive(folder / "lensflow-m2-api.docker.tar", source=sha)
        # No service process: a bounded one-off verifies the shipped runtime and profile defaults.
        run(
            [
                "run",
                "--rm",
                "--pull=never",
                "--network",
                "none",
                "--read-only",
                "--memory",
                "256m",
                "--cpus",
                "0.5",
                "--pids-limit",
                "32",
                "--entrypoint",
                "python",
                tag,
                "-m",
                "scripts.staging_v2.runtime",
                "verify",
                "--expected-source",
                sha,
            ],
            "source-verify.log",
            45,
        )
        override = {
            "services": {
                "api": {
                    "image": tag,
                    "environment": {
                        "STAGING_PROFILE": "auth-m2-r1",
                        "STAGING_AUTH_SOURCE_SHA256": sha,
                        "LENSFLOW_SOURCE_SHA256": sha,
                        "S1_WORKERS": "1",
                        "AUTH_LEGACY_PASSWORD_ENABLED": "false",
                        "STAGING_SYNTHETIC_LOGIN_ENABLED": "false",
                        "SMS_ENABLED": "false",
                        "SMS_PROVIDER": "aliyun",
                        "SMS_ACCESS_KEY_ID": "",
                        "SMS_ACCESS_KEY_SECRET": "",
                        "SMS_SECURITY_TOKEN": "",
                        "WECHAT_AUTH_ENABLED": "false",
                        "WECHAT_APP_SECRET": "",
                        "STAGING_AUTH_SMS_APPROVED": "false",
                        "STAGING_AUTH_WECHAT_APPROVED": "false",
                    },
                    "command": ["python", "-m", "scripts.staging_v2.runtime", "serve"],
                }
            }
        }
        (folder / "compose.m2-r1.override.json").write_text(
            json.dumps(override, indent=2), encoding="utf-8"
        )
        record.update(
            status="LOCAL_M2_API_IMAGE_VERIFIED",
            imageTag=tag,
            imageID=inspected["Id"],
            configDigest=archive["configDigest"],
            rootfsDiffIds=archive["rootfsDiffIds"],
            imageArchiveSHA256=file_sha(folder / "lensflow-m2-api.docker.tar"),
            imageArchiveBytes=(folder / "lensflow-m2-api.docker.tar").stat().st_size,
            dockerfileSHA256=file_sha(ROOT / "deploy/m2-r1/Dockerfile"),
            overrideSHA256=file_sha(folder / "compose.m2-r1.override.json"),
            baseImage=BASE,
            revision="e1a3b5c7d989",
            previousRevision="d0f2a4b6c878",
        )
    except Exception as error:  # noqa: BLE001 -- redacted evidence boundary, no raw Docker diagnostics
        record["failure"] = (
            str(error) if type(error) is RuntimeError else type(error).__name__
        )
    (folder / "release.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": record["status"],
                "failure": record.get("failure"),
                "folder": str(folder),
            }
        )
    )
    return 0 if record["status"] == "LOCAL_M2_API_IMAGE_VERIFIED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
