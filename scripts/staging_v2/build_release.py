"""S1-Build adapter over V2: local engine, approved context, real build and export.

Uses the existing V2 format and ownership boundaries. No SSH, push, install,
prune, daemon changes or unreviewed Buildx builder selection.
"""

import argparse
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from .build_local import LOCAL_ENDPOINTS, command_prefix
from .build_manifest import manifest
from .common import ROOT, Refused, canonical, file_sha, load, path_under, sha, write_new
from .image_archive import configuration, verify_archive
from .release_context import dependencies, verify_context
from .verify_image import verify_image

PYTHON = "python:3.12-slim-bookworm@sha256:6a0e06f5ba0b373d051aabd3fffb9b873f27f9a2a3a14bcbe37dee6f0e3bbc70"
POSTGRES = "postgres:16-alpine@sha256:f4610795587492cd4fb887c2dc3de301b813278bb6f616992061141b5f15ac36"
NGINX = "nginx:stable-alpine@sha256:47928bf67eb62a1863cb08d9ecb52d3e704304ba614eaee17884204677702951"
BASES = {"python": PYTHON, "postgres16": POSTGRES, "nginx": NGINX}


def host_memory():
    """Observe host RAM without requiring a separately installed psutil package."""
    if os.name == "nt":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
                (name, ctypes.c_uint64)
                for name in (
                    "total",
                    "available",
                    "pageTotal",
                    "pageFree",
                    "virtualTotal",
                    "virtualFree",
                    "extended",
                )
            ]

        status = Status()
        status.length = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise Refused("HOST_MEMORY_OBSERVATION_FAILED")
        return {"total": status.total, "available": status.available}
    values = {
        row.split(":")[0]: int(row.split()[1]) * 1024
        for row in Path("/proc/meminfo").read_text().splitlines()
        if len(row.split()) > 1 and row.split()[1].isdigit()
    }
    return {"total": values["MemTotal"], "available": values["MemAvailable"]}


def resource_gate(free_bytes, available_memory=None):
    # Declared conservative local build/export policy, not a vendor minimum.
    if (
        type(free_bytes) not in (int, float)
        or not math.isfinite(free_bytes)
        or free_bytes < 10 * 1024**3
        or (
            available_memory is not None
            and (
                type(available_memory) not in (int, float)
                or not math.isfinite(available_memory)
                or available_memory < 2 * 1024**3
            )
        )
    ):
        raise Refused("BUILD_BLOCKED_RESOURCES")


class Engine:
    def __init__(self, binary, endpoint, out):
        self.prefix = command_prefix(binary, endpoint)
        self.out, self.records = out, []

    def run(self, args, *, log=None, data=None, env_extra=None, timeout=900):
        public_names = (
            "PATH",
            "SystemRoot",
            "WINDIR",
            "HOME",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
            "TEMP",
            "TMP",
            "LANG",
            "LC_ALL",
            "PATHEXT",
            "COMSPEC",
            "ProgramData",
            "ProgramFiles",
            "ProgramW6432",
            "XDG_RUNTIME_DIR",
        )
        env = {key: os.environ[key] for key in public_names if key in os.environ}
        env["PATH"] = (
            str(Path(self.prefix[0]).parent) + os.pathsep + env.get("PATH", "")
        )
        env.update(env_extra or {})
        start = time.monotonic()
        if log:
            with (self.out / log).open("xb") as stream:
                result = subprocess.run(
                    self.prefix + args,
                    env=env,
                    stdin=data,
                    stdout=stream,
                    stderr=subprocess.STDOUT,
                    shell=False,
                    check=False,
                    timeout=timeout,
                )
        else:
            result = subprocess.run(
                self.prefix + args,
                env=env,
                stdin=data,
                capture_output=True,
                shell=False,
                check=False,
                timeout=timeout,
            )
        self.records.append(
            {
                "argv": self.prefix + args,
                "exitCode": result.returncode,
                "at": datetime.now(UTC).isoformat(),
                "elapsedSeconds": round(time.monotonic() - start, 2),
                "log": log,
                "environmentValuesPersisted": False,
            }
        )
        return result

    def inspect(self, ref):
        r = self.run(["image", "inspect", ref], timeout=30)
        if r.returncode != 0:
            raise Refused("IMAGE_INSPECT_FAILED")
        return json.loads(r.stdout)

    def confirm_local_linux(self):
        fields = (
            "OSType",
            "Architecture",
            "NCPU",
            "MemTotal",
            "DockerRootDir",
            "ServerVersion",
        )
        template = "\n".join("{{json ." + f + "}}" for f in fields)
        r = self.run(["info", "--format", template], timeout=30)
        if r.returncode != 0:
            raise Refused("BUILD_BLOCKED_NO_EXECUTABLE_BUILDER")
        values = dict(
            zip(
                fields,
                [json.loads(s) for s in r.stdout.decode().splitlines()],
                strict=True,
            )
        )
        if values["OSType"] != "linux" or values["Architecture"] not in {
            "amd64",
            "x86_64",
        }:
            raise Refused("LOCAL_LINUX_AMD64_ENGINE_REQUIRED")
        mirrors = self.run(
            ["info", "--format", "{{json .RegistryConfig.Mirrors}}"], timeout=30
        )
        if mirrors.returncode != 0 or json.loads(mirrors.stdout) not in (None, []):
            raise Refused("UNREVIEWED_REGISTRY_MIRROR")
        return values


def check_base(engine, ref):
    result = engine.run(["image", "inspect", ref], timeout=30)
    if result.returncode != 0:
        result = engine.run(
            ["pull", "--platform=linux/amd64", ref],
            log="pull-" + ref.split(":")[0] + ".log",
        )
        if result.returncode != 0:
            raise Refused("FIXED_BASE_IMAGE_UNAVAILABLE")
    image = engine.inspect(ref)[0]
    if (
        image.get("Os") != "linux"
        or image.get("Architecture") != "amd64"
        or not re.fullmatch(r"sha256:[a-f0-9]{64}", image.get("Id", ""))
        or not any(
            d.endswith("@" + ref.split("@")[1]) for d in image.get("RepoDigests", [])
        )
    ):
        raise Refused("BASE_DIGEST_OR_ARCHITECTURE_MISMATCH")
    identity = registry_identity(engine, ref)
    return {
        "reference": ref,
        "imageId": image["Id"],
        "repoDigests": image.get("RepoDigests", []),
        "sizeBytes": image.get("Size"),
        "platform": "linux/amd64",
        **identity,
    }


def registry_identity(engine, ref):
    """Verify index -> amd64 manifest -> config, independent of Engine .Id semantics."""
    result = engine.run(["buildx", "imagetools", "inspect", "--raw", ref], timeout=60)
    if result.returncode or "sha256:" + sha(result.stdout) != ref.split("@")[1]:
        raise Refused("PINNED_REGISTRY_DESCRIPTOR_MISMATCH")
    root = json.loads(result.stdout)
    index_digest, selected_digest = None, ref.split("@")[1]
    if "manifests" in root:
        candidates = [
            d
            for d in root["manifests"]
            if d.get("platform", {}).get("os") == "linux"
            and d.get("platform", {}).get("architecture") == "amd64"
            and d.get("platform", {}).get("variant", "") in {"", "v1"}
        ]
        if len(candidates) != 1:
            raise Refused("ONE_PINNED_AMD64_MANIFEST_REQUIRED")
        selected = candidates[0]
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", selected.get("digest", "")):
            raise Refused("PLATFORM_DESCRIPTOR_INVALID")
        child = engine.run(
            [
                "buildx",
                "imagetools",
                "inspect",
                "--raw",
                ref.split("@")[0] + "@" + selected["digest"],
            ],
            timeout=60,
        )
        if (
            child.returncode
            or len(child.stdout) != selected["size"]
            or "sha256:" + sha(child.stdout) != selected["digest"]
        ):
            raise Refused("PLATFORM_MANIFEST_DIGEST_MISMATCH")
        root, index_digest, selected_digest = (
            json.loads(child.stdout),
            selected_digest,
            selected["digest"],
        )
    config = root.get("config", {}).get("digest", "")
    if root.get("schemaVersion") != 2 or not re.fullmatch(
        r"sha256:[0-9a-f]{64}", config
    ):
        raise Refused("REGISTRY_CONFIG_DESCRIPTOR_INVALID")
    return {
        "indexDigest": index_digest,
        "platformManifestDigest": selected_digest,
        "configDigest": config,
    }


def execute(args):
    if not args.output.startswith("artifacts/staging-build/"):
        raise Refused("BUILD_OUTPUT_SCOPE")
    value = load(path_under(ROOT, args.manifest))
    if manifest() != value:
        raise Refused("SOURCE_CHANGED")
    context = path_under(ROOT, args.context)
    verify_context(context, value)
    _, deps = dependencies()
    resource_gate(shutil.disk_usage(ROOT).free, host_memory()["available"])
    out = path_under(ROOT, args.output)
    out.mkdir(parents=True, exist_ok=False)
    engine = Engine(args.docker, args.endpoint, out)
    record = {
        "sourceSHA256": value["sourceSHA256"],
        "contextSHA256": file_sha(context),
        "dockerfileSHA256": file_sha(ROOT / "deploy/staging-v2/build/Dockerfile"),
        "lockSHA256": deps["lockSHA256"],
        "platform": "linux/amd64",
        "imageId": None,
        "ociManifestDigest": None,
        "runtime": "NOT_VERIFIED",
    }
    try:
        record["builder"] = engine.confirm_local_linux()
        record["bases"] = {name: check_base(engine, ref) for name, ref in BASES.items()}
        resource_gate(shutil.disk_usage(ROOT).free, host_memory()["available"])
        if args.oci_output:
            exporter = [
                "--output",
                f"type=oci,dest={out / 'lensflow-api.oci.tar'},rewrite-timestamp=true",
            ]
        else:
            exporter = []
        tag = "lensflow-staging-build:" + value["sourceSHA256"]
        base_args = [
            "build",
            "--network=none",
            "--platform=linux/amd64",
            "--pull=false",
            "--build-arg",
            "SOURCE_DATE_EPOCH=0",
            "--build-arg",
            "LENSFLOW_SOURCE_SHA256=" + value["sourceSHA256"],
            "-f",
            "deploy/staging-v2/build/Dockerfile",
            "-t",
            tag,
        ]
        with context.open("rb") as data:
            first = engine.run(
                base_args + exporter + ["-"], log="api-build.log", data=data
            )
        if first.returncode != 0:
            raise Refused("ACTUAL_IMAGE_BUILD_FAILED")
        if args.oci_output:
            archived = verify_archive(
                out / "lensflow-api.oci.tar", source=value["sourceSHA256"]
            )
            record["apiArchive"] = archived
            record["apiConfigDigest"] = archived["configDigest"]
            record["ociManifestDigest"] = archived["ociManifestDigests"][0]
            load_result = engine.run(
                ["image", "load", "--input", str(out / "lensflow-api.oci.tar")],
                log="api-load.log",
            )
            if load_result.returncode != 0:
                record.update(
                    {
                        "status": "VERIFIED_IMAGE_BUILD",
                        "reason": "OCI_LOAD_NOT_SUPPORTED",
                        "runtime": "NOT_VERIFIED",
                    }
                )
                return record
            ref = tag
        else:
            ref = tag
        inspected = engine.inspect(ref)
        record["api"] = verify_image(inspected, value["sourceSHA256"])
        record["imageId"] = inspected[0]["Id"]
        if args.oci_output:
            descriptor = inspected[0].get("Descriptor")
            if (
                descriptor
                and descriptor.get("digest")
                not in archived["ociIndexDigestChain"] + archived["ociManifestDigests"]
            ):
                raise Refused("LOADED_OCI_DESCRIPTOR_MISMATCH")
            record["ociIndexDigestChain"] = archived["ociIndexDigestChain"]
        record["api"]["registryPublication"] = "NOT_PUSHED_LOCAL_ONLY"
        record["api"]["engineDescriptor"] = inspected[0].get("Descriptor")
        config = inspected[0]
        configuration(
            {
                "os": config["Os"],
                "architecture": config["Architecture"],
                "config": config.get("Config", {}),
            },
            value["sourceSHA256"],
        )
        probe_namespace = "lensflow_s1_" + secrets.token_hex(8)
        probe_owner = "s1-owned:" + secrets.token_hex(32)
        probe_cidfile = out / "content-probe-container.id"
        probe = engine.run(
            [
                "run",
                "--rm",
                "--cidfile",
                str(probe_cidfile),
                "--label",
                "com.docker.compose.project=" + probe_namespace,
                "--label",
                "lensflow.s1.owner=" + probe_owner,
                "--label",
                "lensflow.v2.source=" + value["sourceSHA256"],
                "--network=none",
                "--read-only",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--memory=256m",
                "--memory-swap=256m",
                "--cpus=0.5",
                "--pids-limit=64",
                "--env",
                "OMP_NUM_THREADS=1",
                "--env",
                "OPENBLAS_NUM_THREADS=1",
                record["imageId"],
                "python",
                "-m",
                "scripts.staging_v2.probe_image",
                value["sourceSHA256"],
            ],
            timeout=120,
        )
        if probe.returncode != 0:
            raise Refused("ACTUAL_IMAGE_CONTENT_PROBE_FAILED")
        record["contentProbe"] = json.loads(probe.stdout)
        record["contentProbeOwnership"] = {
            "namespace": probe_namespace,
            "owner": probe_owner,
            "containerId": probe_cidfile.read_text().strip()
            if probe_cidfile.exists()
            else None,
            "automaticCleanupOnlyCreatedContainer": True,
        }
        if args.repeat:
            repeat_exporter = (
                [
                    "--output",
                    f"type=oci,dest={out / 'lensflow-api-rebuild.oci.tar'},rewrite-timestamp=true",
                ]
                if args.oci_output
                else []
            )
            with context.open("rb") as data:
                second = engine.run(
                    base_args + repeat_exporter + ["--no-cache", "-"],
                    log="api-rebuild.log",
                    data=data,
                )
            if second.returncode != 0:
                raise Refused("ACTUAL_REBUILD_FAILED")
            if args.oci_output:
                repeated = verify_archive(
                    out / "lensflow-api-rebuild.oci.tar", source=value["sourceSHA256"]
                )
                record["repeatBuild"] = {
                    "archive": repeated,
                    "sameConfigDigest": repeated["configDigest"]
                    == archived["configDigest"],
                    "sameRuntimeManifest": repeated["ociManifestDigests"]
                    == archived["ociManifestDigests"],
                    "sameIndexDigestChain": repeated["ociIndexDigestChain"]
                    == archived["ociIndexDigestChain"],
                    "sameArchiveSHA256": repeated["archiveSHA256"]
                    == archived["archiveSHA256"],
                }
            else:
                record["repeatBuildImageId"] = engine.inspect(tag)[0]["Id"]
                record["bitReproducibleImageId"] = (
                    record["repeatBuildImageId"] == record["imageId"]
                )
        archives = {}
        for name, ref in {
            "lensflow-api": record["imageId"],
            "postgres16": POSTGRES,
            "nginx": NGINX,
        }.items():
            target = out / (name + ".docker.tar")
            saved = engine.run(
                ["image", "save", "--output", str(target), ref],
                log=name + "-export.log",
            )
            if saved.returncode != 0:
                raise Refused("IMAGE_EXPORT_FAILED")
            expected = (
                record.get("apiConfigDigest")
                if name == "lensflow-api"
                else record["bases"][name]["configDigest"]
            )
            expected_rootfs = engine.inspect(ref)[0]["RootFS"]["Layers"]
            archives[name] = verify_archive(
                target,
                expected,
                value["sourceSHA256"] if name == "lensflow-api" else None,
                expected_rootfs=expected_rootfs,
            )
            archives[name]["engineImageId"] = (
                ref if name == "lensflow-api" else record["bases"][name]["imageId"]
            )
            archives[name]["file"] = target.relative_to(ROOT).as_posix()
            if name == "lensflow-api":
                record["apiConfigDigest"] = archives[name]["configDigest"]
            proof_dir = args.evidence_dir
            if not (
                proof_dir.startswith("docs/staging-build/batches/")
                or proof_dir == "docs/staging-build/evidence"
            ):
                raise Refused("EVIDENCE_DIRECTORY_OUT_OF_SCOPE")
            verify_args = [
                sys.executable,
                "-m",
                "scripts.staging_v2.image_archive",
                "--archive",
                target.relative_to(ROOT).as_posix(),
                "--expected-config",
                archives[name]["configDigest"],
                "--output",
                f"{proof_dir}/{out.name}-{name}-export.json",
            ]
            if name == "lensflow-api":
                verify_args += ["--source", value["sourceSHA256"]]
            # A fresh Python process independently parses the produced archive.
            verified = subprocess.run(
                verify_args,
                cwd=ROOT,
                capture_output=True,
                timeout=180,
                check=False,
            )
            if verified.returncode != 0:
                raise Refused("INDEPENDENT_EXPORT_VERIFICATION_FAILED")
        record["archives"] = archives
        if manifest() != value:
            raise Refused("SOURCE_CHANGED_BEFORE_RUNTIME")
        if args.runtime:
            from .local_runtime import run

            record["runtime"] = run(engine, value["sourceSHA256"], record["imageId"])
        if manifest() != value:
            raise Refused("SOURCE_CHANGED_AFTER_BUILD")
        record["status"] = "VERIFIED_IMAGE_EXPORT"
        return record
    except Exception as exc:  # noqa: BLE001 -- never persist raw Docker or environment errors
        record.update(
            {
                "status": "PARTIAL_ACCEPTANCE",
                "reason": str(exc)
                if isinstance(exc, Refused)
                else "BUILD_OPERATION_FAILED",
            }
        )
        return record
    finally:
        write_new(out / "commands.json", {"commands": engine.records})
        write_new(out / "result.json", record)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--docker", required=True)
    p.add_argument("--endpoint", required=True, choices=sorted(LOCAL_ENDPOINTS))
    p.add_argument("--manifest", required=True)
    p.add_argument("--context", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--evidence-dir", default="docs/staging-build/evidence")
    p.add_argument("--oci-output", action="store_true")
    p.add_argument(
        "--repeat",
        action="store_true",
        help="Second actual no-cache build; record whether image IDs match",
    )
    p.add_argument(
        "--runtime",
        action="store_true",
        help="Run bounded owned local PG/API/Nginx acceptance after export",
    )
    args = p.parse_args()
    result = execute(args)
    print(canonical(result).decode(), end="")
    return 0 if result.get("status") == "VERIFIED_IMAGE_EXPORT" else 2


if __name__ == "__main__":
    raise SystemExit(main())
