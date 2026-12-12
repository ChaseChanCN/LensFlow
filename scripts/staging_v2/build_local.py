"""Explicit local-engine-only build. No install, SSH, server build, or daemon startup."""

import argparse
import json
import os
import subprocess
from pathlib import Path

from .build_manifest import manifest
from .common import ROOT, Refused, file_sha, load, path_under, write_new
from .package_source import verify_archive
from .verify_image import verify_image

LOCAL_ENDPOINTS = {
    "unix:///var/run/docker.sock",
    "npipe:////./pipe/docker_engine",
    "npipe:////./pipe/dockerDesktopLinuxEngine",
}


def command_prefix(binary, endpoint):
    if (
        not Path(binary).is_absolute()
        or not Path(binary).is_file()
        or endpoint not in LOCAL_ENDPOINTS
    ):
        raise Refused("EXPLICIT_LOCAL_ENGINE_REQUIRED")
    return [binary, "--host", endpoint]


def run(prefix, args, **kwargs):
    env = {
        k: v for k, v in os.environ.items() if not k.startswith(("DOCKER_", "BUILDX_"))
    }
    return subprocess.run(
        prefix + args, env=env, shell=False, check=False, timeout=900, **kwargs
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--docker", required=True, help="Absolute existing local Docker CLI")
    p.add_argument("--endpoint", required=True, choices=sorted(LOCAL_ENDPOINTS))
    p.add_argument("--manifest", required=True)
    p.add_argument("--context", required=True, help="Verified offline .tar.gz")
    p.add_argument("--output", required=True, help="New artifact subdirectory")
    args = p.parse_args()
    if not args.output.startswith("artifacts/staging-v2/"):
        raise Refused("OUTPUT_SCOPE")
    prefix = command_prefix(args.docker, args.endpoint)
    value = load(path_under(ROOT, args.manifest))
    context = path_under(ROOT, args.context)
    verify_archive(context, value, include_wheels=True)
    if manifest() != value:
        raise Refused("SOURCE_CHANGED")
    # Inspect only selected engine fields; never collect full docker info diagnostics.
    info = run(
        prefix,
        ["info", "--format", "{{json .OSType}} {{json .Architecture}}"],
        capture_output=True,
        text=True,
    )
    if info.returncode != 0 or info.stdout.strip() not in {
        '"linux" "x86_64"',
        '"linux" "amd64"',
    }:
        raise Refused("LOCAL_LINUX_ENGINE_UNAVAILABLE")
    out = path_under(ROOT, args.output)
    out.mkdir(parents=True, exist_ok=False)
    tag = "lensflow-staging-v2:" + value["sourceSHA256"]
    with (out / "build.log").open("xb") as log, context.open("rb") as data:
        result = run(
            prefix,
            [
                "build",
                "--network=none",
                "--platform=linux/amd64",
                "--pull=false",
                "--build-arg",
                "LENSFLOW_SOURCE_SHA256=" + value["sourceSHA256"],
                "-f",
                "deploy/staging-v2/Dockerfile",
                "-t",
                tag,
                "-",
            ],
            stdin=data,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    record = {
        "exitCode": result.returncode,
        "sourceSHA256": value["sourceSHA256"],
        "contextSHA256": file_sha(context),
        "sourceUnchanged": manifest() == value,
    }
    if result.returncode != 0 or not record["sourceUnchanged"]:
        write_new(out / "build-result.json", {**record, "status": "BUILD_FAILED"})
        return 2
    inspected = run(prefix, ["image", "inspect", tag], capture_output=True, text=True)
    if inspected.returncode != 0:
        raise Refused("IMAGE_INSPECT_FAILED")
    metadata = verify_image(json.loads(inspected.stdout), value["sourceSHA256"])
    check = run(
        prefix,
        [
            "run",
            "--rm",
            "--network=none",
            "--read-only",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--memory=128m",
            "--memory-swap=128m",
            "--cpus=0.5",
            "--pids-limit=32",
            metadata["imageId"],
            "python",
            "-m",
            "scripts.staging_v2.runtime",
            "verify",
            "--expected-source",
            value["sourceSHA256"],
        ],
        capture_output=True,
        text=True,
    )
    if check.returncode != 0 or check.stdout.strip() != "VERIFIED_IMAGE_SOURCE_V2":
        raise Refused("BUILT_IMAGE_SOURCE_CHECK_FAILED")
    saved = run(
        prefix,
        ["image", "save", "--output", str(out / "api-image.tar"), tag],
        capture_output=True,
    )
    if saved.returncode != 0:
        raise Refused("IMAGE_EXPORT_FAILED")
    write_new(
        out / "build-result.json",
        {
            **record,
            **metadata,
            "status": "LOCAL_BUILD_READY",
            "imageSourceCheckExitCode": check.returncode,
            "imageArchiveSHA256": file_sha(out / "api-image.tar"),
            "baseImagesExported": False,
            "runtimeHealthy": False,
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
