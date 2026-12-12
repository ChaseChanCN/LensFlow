"""Opt-in local Ubuntu transient Engine. No SSH, install, download, build or push."""

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from scripts.staging_v2.build_manifest import manifest
from scripts.staging_v2.build_release import host_memory, resource_gate
from scripts.staging_v2.image_archive import verify_archive
from scripts.staging_v2.local_runtime import environment

from .common import (
    ARCHIVES,
    DELIVERY,
    IMAGES,
    OUT,
    ROOT,
    SOURCE,
    Refused,
    emit,
    file_sha,
    now,
    owned,
    read,
)
from .verify_compose import check_binding
from .verify_image_mapping import compare


class LocalEngine:
    def __init__(self, binary, work):
        if (
            not str(work).startswith("/var/tmp/lensflow-sd2-")
            or work.is_symlink()
            or not (work / "owner.json").is_file()
        ):
            raise Refused("EXCLUSIVE_LOCAL_ENGINE_ROOT_REQUIRED")
        self.work = work
        self.prefix = [
            str(binary),
            "--config",
            str(work / "client"),
            "--host",
            "unix://" + str(work / "docker.sock"),
        ]
        self.records = []

    def call(self, args, *, extra=None, timeout=60):
        if any(
            a in args
            for a in (
                "build",
                "pull",
                "push",
                "prune",
                "rm",
                "down",
                "kill",
                "--privileged",
                "--network=host",
            )
        ):
            raise Refused("LOCAL_ENGINE_UNAPPROVED_SIDE_EFFECT")
        if args[0] not in {
            "version",
            "info",
            "image",
            "ps",
            "volume",
            "network",
            "compose",
            "run",
            "inspect",
            "events",
        }:
            raise Refused("LOCAL_ENGINE_COMMAND_NOT_ALLOWLISTED")
        if args[0] == "image" and args[1] not in {
            "ls",
            "inspect",
            "load",
            "save",
            "tag",
        }:
            raise Refused("LOCAL_IMAGE_OPERATION_REFUSED")
        env = {
            "PATH": str(ROOT / ".cache/staging-deploy-v2/engine-binaries-01")
            + ":/usr/sbin:/usr/bin:/sbin:/bin",
            "HOME": str(self.work),
            "LANG": "C.UTF-8",
        }
        env.update(extra or {})
        start = time.monotonic()
        result = subprocess.run(
            self.prefix + args,
            env=env,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        self.records.append(
            {
                "argv": self.prefix + args,
                "exitCode": result.returncode,
                "at": now(),
                "seconds": round(time.monotonic() - start, 3),
                "environmentValuesPersisted": False,
            }
        )
        return result

    def require(self, args, **kwargs):
        result = self.call(args, **kwargs)
        if result.returncode:
            raise Refused("LOCAL_ENGINE_FIXED_OPERATION_FAILED")
        return result

    def inspect(self, reference):
        return json.loads(self.require(["image", "inspect", reference]).stdout)[0]


def system(args, records):
    p = subprocess.run(args, capture_output=True, timeout=35, check=False)
    records.append({"argv": args, "exitCode": p.returncode, "at": now()})
    if p.returncode:
        raise Refused("LOCAL_TRANSIENT_UNIT_OPERATION_FAILED")
    return p.stdout.decode().strip()


def verify_binary_files():
    for filename in [
        "local-engine-binary-provenance.json",
        "local-engine-cli-provenance.json",
    ]:
        for item in read(OUT / filename)["files"]:
            path = ROOT / item["file"]
            if (
                path.is_symlink()
                or path.stat().st_size != item["bytes"]
                or file_sha(path) != item["sha256"]
            ):
                raise Refused("LOCAL_DOCKER_BINARY_INTEGRITY_FAILED")


def inspect_candidate(engine, key):
    # A clean store contains only our approved inputs. Never select by a mutable tag.
    ids = (
        engine.require(["image", "ls", "--all", "--quiet", "--no-trunc"])
        .stdout.decode()
        .split()
    )
    matches = []
    for image_id in dict.fromkeys(ids):
        image = engine.inspect(image_id)
        if image["Id"] in set(IMAGES[key].values()):
            matches.append(image)
    if len(matches) != 1:
        raise Refused("EXACT_IMPORTED_IMAGE_NOT_UNIQUE")
    return matches[0]


def batch_names(batch):
    if not isinstance(batch, str) or not re.fullmatch(r"[0-9]{2}", batch):
        raise Refused("TWO_DIGIT_CREATE_ONLY_BATCH_REQUIRED")
    return {
        key: key + "-" + batch + ".json"
        for key in ("clean-import", "image-mapping", "compose-config")
    }


def native_store_type(filesystem):
    if filesystem not in {"ext4", "xfs", "btrfs"}:
        raise Refused("NATIVE_DISK_BACKED_ENGINE_STORE_REQUIRED")
    return filesystem


def run(batch="01"):
    names = batch_names(batch)
    if manifest()["sourceSHA256"] != SOURCE:
        raise Refused("FIXED_APPLICATION_SOURCE_REQUIRED")
    if os.name != "posix" or not Path("/run/WSL").exists() or os.geteuid() != 0:
        raise Refused("LOCAL_ROOT_WSL_UBUNTU_REQUIRED")
    if any((OUT / name).exists() for name in names.values()):
        raise Refused("CREATE_ONLY_BATCH_ALREADY_EXISTS")
    verify_binary_files()
    delivery = read(OUT / "delivery-integrity.json")
    if (
        delivery["sourceSHA256"] != SOURCE
        or delivery["status"] != "VERIFIED_DELIVERY_INTEGRITY"
    ):
        raise Refused("DELIVERY_VERIFICATION_REQUIRED")
    resource_gate(shutil.disk_usage(ROOT).free, host_memory()["available"])
    # WSL /tmp may be tmpfs; image storage must stay on the native ext4 disk.
    filesystem = subprocess.run(
        ["findmnt", "--noheadings", "--output", "FSTYPE", "--target", "/var/tmp"],
        capture_output=True,
        timeout=5,
        check=False,
    )
    if filesystem.returncode:
        raise Refused("LOCAL_ENGINE_STORE_FILESYSTEM_UNKNOWN")
    native_store_type(filesystem.stdout.decode().strip())
    resource_gate(shutil.disk_usage("/var/tmp").free, host_memory()["available"])
    work = Path(tempfile.mkdtemp(prefix="lensflow-sd2-", dir="/var/tmp"))
    nonce = secrets.token_hex(8)
    unit = "lensflow-sd2-" + nonce + ".service"
    slice_name = "lensflowsd2" + nonce + ".slice"
    owner = "s1-owned:" + secrets.token_hex(32)
    (work / "owner.json").write_text(
        json.dumps({"owner": owner, "unit": unit, "slice": slice_name})
    )
    (work / "daemon.json").write_text("{}")
    (work / "client").mkdir()
    binary_dir = ROOT / ".cache/staging-deploy-v2/engine-binaries-01"
    (work / "client/config.json").write_text(
        json.dumps({"cliPluginsExtraDirs": [str(binary_dir)]})
    )
    records, imported, mappings = [], [], {}
    engine = LocalEngine(binary_dir / "docker", work)
    description = "LensFlow local clean import " + owner
    result = {
        "status": "FRESH_ENGINE_IMPORT_NOT_VERIFIED",
        "at": now(),
        "sourceSHA256": SOURCE,
        "environment": "LOCAL_WSL_UBUNTU_ONLY",
        "owner": owner,
        "unit": unit,
        "slice": slice_name,
        "dataRoot": str(work / "data"),
        "socket": str(work / "docker.sock"),
        "work": str(work),
        "remoteExecuted": False,
        "originalArchivesModified": False,
    }
    started = False
    try:
        args = [
            "systemd-run",
            "--unit=" + unit,
            "--slice=" + slice_name,
            "--description=" + description,
            "--collect",
            "--no-block",
            "--property=PrivateNetwork=yes",
            "--property=PrivateMounts=yes",
            "--property=MemoryMax=2G",
            "--property=MemorySwapMax=0",
            "--property=CPUQuota=100%",
            "--property=TasksMax=256",
            "--property=Delegate=yes",
            "--property=KillMode=control-group",
            "--property=TimeoutStopSec=25",
            "--setenv=PATH=" + str(binary_dir) + ":/usr/sbin:/usr/bin:/sbin:/bin",
            str(binary_dir / "dockerd"),
            "--config-file=" + str(work / "daemon.json"),
            "--host=unix://" + str(work / "docker.sock"),
            "--data-root=" + str(work / "data"),
            "--exec-root=" + str(work / "exec"),
            "--pidfile=" + str(work / "dockerd.pid"),
            "--containerd-namespace=" + nonce,
            "--containerd-plugins-namespace=" + nonce + "p",
            "--exec-opt=native.cgroupdriver=systemd",
            "--cgroup-parent=" + slice_name,
            "--feature=containerd-snapshotter=true",
            "--storage-driver=overlayfs",
            "--iptables=false",
            "--ip6tables=false",
            "--bridge=none",
            "--ip-forward=false",
            "--ip-masq=false",
            "--userland-proxy=false",
            "--log-level=warn",
            "--group=root",
        ]
        # A new nonce unit cannot overlap an installed daemon or an existing project.
        prior = subprocess.run(
            ["systemctl", "show", unit, "--property=LoadState", "--value"],
            capture_output=True,
            check=False,
            timeout=5,
        )
        if prior.stdout.strip() != b"not-found":
            raise Refused("TRANSIENT_UNIT_COLLISION")
        system(args, records)
        started = True
        system(
            [
                "systemctl",
                "set-property",
                "--runtime",
                slice_name,
                "MemoryMax=2G",
                "MemorySwapMax=0",
                "CPUQuota=100%",
                "TasksMax=256",
            ],
            records,
        )
        for _ in range(30):
            p = engine.call(["info", "--format", "{{json .}}"], timeout=3)
            if p.returncode == 0:
                break
            time.sleep(1)
        else:
            raise Refused("FRESH_ENGINE_START_TIMEOUT")
        info = json.loads(p.stdout)
        if (
            info["OSType"] != "linux"
            or info["Architecture"] not in {"amd64", "x86_64"}
            or info["DockerRootDir"] != str(work / "data")
        ):
            raise Refused("FRESH_ENGINE_IDENTITY_MISMATCH")
        before = {}
        for key, args in {
            "images": ["image", "ls", "-aq"],
            "containers": ["ps", "-aq"],
            "volumes": ["volume", "ls", "-q"],
        }.items():
            before[key] = engine.require(args).stdout.decode().split()
            if before[key]:
                raise Refused("FRESH_ENGINE_NOT_EMPTY")
        result.update(
            {
                "emptyStoreBefore": before,
                "engine": {
                    k: info[k]
                    for k in (
                        "ID",
                        "ServerVersion",
                        "OSType",
                        "Architecture",
                        "DockerRootDir",
                        "Driver",
                    )
                },
            }
        )
        for name, (key, size, digest) in ARCHIVES.items():
            path = DELIVERY / "images" / name
            if path.stat().st_size != size or file_sha(path) != digest:
                raise Refused("DELIVERY_ARTIFACT_INTEGRITY_FAILED")
            p = engine.call(["image", "load", "--input", str(path)], timeout=180)
            imported.append(
                {
                    "archive": name,
                    "format": delivery["archives"][name]["format"],
                    "archiveSHA256": digest,
                    "exitCode": p.returncode,
                    "stdout": p.stdout.decode(errors="replace")[:800],
                    "stderr": p.stderr.decode(errors="replace")[:800],
                }
            )
            if p.returncode:
                raise Refused("IMAGE_IMPORT_INCOMPATIBLE")
            image = inspect_candidate(engine, key)
            saved = work / ("post-import-" + name)
            engine.require(
                ["image", "save", "--output", str(saved), image["Id"]], timeout=120
            )
            reexport = verify_archive(
                saved, IMAGES[key]["config"], SOURCE if key == "api" else None
            )
            mapping = compare(key, delivery["archives"][name], image, reexport)
            engine.require(["image", "tag", image["Id"], mapping["alias"]])
            if engine.inspect(mapping["alias"])["Id"] != image["Id"]:
                raise Refused("VERIFIED_ALIAS_BINDING_FAILED")
            mapping.update(
                {
                    "repoTagsAfterImport": image.get("RepoTags", []),
                    "repoDigestsAfterImport": image.get("RepoDigests", []),
                    "postImportArchiveSHA256": file_sha(saved),
                }
            )
            mappings[key] = mapping
        env = environment(SOURCE, mappings["api"]["launchReference"])
        env.update(
            {
                "S1_DB_IMAGE": mappings["db"]["launchReference"],
                "S1_PROXY_IMAGE": mappings["proxy"]["launchReference"],
            }
        )
        compose = ["compose", "--project-name", env["S1_NAMESPACE"]]
        compose_files = [
            "deploy/staging-v2/compose.staging.yml",
            "deploy/staging-v2/compose.low-resource.yml",
            "deploy/staging-deploy-v2/offline-images.yml",
        ]
        for name in compose_files:
            compose += ["-f", str(ROOT / name)]
        version = (
            engine.require(["compose", "version", "--short"]).stdout.decode().strip()
        )
        config = json.loads(
            engine.require(
                compose + ["--profile", "tools", "config", "--format", "json"],
                extra=env,
            ).stdout
        )
        proof = check_binding(config, mappings)
        engine.require(
            compose + ["create", "--no-build", "--pull", "never", "db", "api", "proxy"],
            extra=env,
            timeout=90,
        )
        ids = engine.require(compose + ["ps", "-aq"], extra=env).stdout.decode().split()
        created = []
        for cid in ids:
            item = json.loads(engine.require(["inspect", cid]).stdout)[0]
            owned(item["Config"]["Labels"], env["S1_NAMESPACE"], env["S1_OWNER_MARKER"])
            if (
                item["Image"]
                != mappings[item["Config"]["Labels"]["com.docker.compose.service"]][
                    "imageId"
                ]
            ):
                raise Refused("CREATED_CONTAINER_IMAGE_MISMATCH")
            created.append(
                {
                    "containerId": cid,
                    "name": item["Name"],
                    "service": item["Config"]["Labels"]["com.docker.compose.service"],
                    "image": item["Image"],
                    "state": item["State"]["Status"],
                    "ownerVerified": True,
                }
            )
        if len(created) != 3:
            raise Refused("COMPOSE_CREATED_SERVICE_COUNT_MISMATCH")
        probe_id = work / "source-probe.cid"
        p = engine.require(
            [
                "run",
                "--rm",
                "--cidfile",
                str(probe_id),
                "--network",
                "none",
                "--read-only",
                "--memory",
                "256m",
                "--memory-swap",
                "256m",
                "--cpus",
                "0.5",
                "--pids-limit",
                "64",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges:true",
                "--label",
                "com.docker.compose.project=" + env["S1_NAMESPACE"],
                "--label",
                "lensflow.s1.owner=" + env["S1_OWNER_MARKER"],
                "--label",
                "lensflow.v2.source=" + SOURCE,
                "--entrypoint",
                "python",
                mappings["api"]["imageId"],
                "-m",
                "scripts.staging_v2.probe_image",
                SOURCE,
            ],
            timeout=90,
        )
        content = json.loads(p.stdout)
        if content["status"] != "VERIFIED_IMAGE_CONTENT":
            raise Refused("IMPORTED_API_SOURCE_PROBE_FAILED")
        emit(
            names["image-mapping"],
            {
                "status": "VERIFIED_IMAGE_MAPPING",
                "at": now(),
                "mappings": mappings,
                "sourceSHA256": SOURCE,
                "environment": "FRESH_LOCAL_WSL_ENGINE",
            },
        )
        emit(
            names["compose-config"],
            {
                **proof,
                "status": "VERIFIED_COMPOSE_BINDING",
                "at": now(),
                "composeVersion": version,
                "namespace": env["S1_NAMESPACE"],
                "owner": env["S1_OWNER_MARKER"],
                "composeFiles": {name: file_sha(ROOT / name) for name in compose_files},
                "createdContainers": created,
                "actualParserAndCreateExecuted": True,
                "startedBusinessServices": False,
                "resolvedEnvironmentValuesPersisted": False,
            },
        )
        result.update(
            {
                "status": "VERIFIED_CLEAN_ENGINE_IMPORT",
                "imports": imported,
                "mappingStatus": "VERIFIED_IMAGE_MAPPING",
                "composeStatus": "VERIFIED_COMPOSE_BINDING",
                "contentProbe": content,
                "sourceProbeContainerId": probe_id.read_text().strip(),
                "networkIsolation": "SYSTEMD_PRIVATE_NETWORK_NO_EGRESS",
                "resourceBudget": {
                    "sliceMemoryMax": 2147483648,
                    "swapMax": 0,
                    "CPUQuotaPercent": 100,
                    "tasksMax": 256,
                },
                "namesRestoredRequired": False,
                "businessServiceRuntimeInThisPhase": "NOT_EXECUTED",
            }
        )
    except Exception as exc:  # noqa: BLE001 -- public evidence cannot expose unexpected diagnostics
        result.update(
            {
                "reason": str(exc) if isinstance(exc, Refused) else type(exc).__name__,
                "imports": imported,
            }
        )
    finally:
        if started:
            current = subprocess.run(
                ["systemctl", "show", unit, "--property=Description", "--value"],
                capture_output=True,
                timeout=5,
                check=False,
            )
            if current.stdout.decode().strip() == description:
                stopped = subprocess.run(
                    ["systemctl", "stop", unit],
                    capture_output=True,
                    timeout=35,
                    check=False,
                )
                result["ownedDaemonStop"] = {
                    "exactUnit": unit,
                    "descriptionOwnerChecked": True,
                    "exitCode": stopped.returncode,
                    "dataAndVolumesDeleted": False,
                }
            else:
                result["ownedDaemonStop"] = {"status": "OWNER_MISMATCH_NO_STOP_ATTEMPT"}
        result["commands"] = engine.records
        result["localUnitCommands"] = records
        result["exitCode"] = (
            0 if result["status"] == "VERIFIED_CLEAN_ENGINE_IMPORT" else 2
        )
        emit(names["clean-import"], result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--batch",
        default="01",
        help="New two-digit batch; existing outputs are refused",
    )
    outcome = run(parser.parse_args().batch)
    print(
        json.dumps(
            {k: outcome.get(k) for k in ("status", "reason", "work", "exitCode")}
        )
    )
    raise SystemExit(outcome["exitCode"])
