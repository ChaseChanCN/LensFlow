"""Pinned existing Engine application-only build. No DB or service replacement.

The caller supplies a frozen PLAN, ACTION and fresh release path in memory.
Only a new owned directory/base tag/image/short-lived verification container may
be created. No Env, logs, credentials or other project content is inspected.
"""

import hashlib
import json
import os
import re
import signal
import socket
import stat
import subprocess
import tarfile
import time
from pathlib import Path, PurePosixPath

DOCKER = ["/usr/bin/docker", "--host", "unix:///run/docker.sock"]
PROJECT = "lensflow_s1_de6826c95049bd23"
ROOT = Path("/opt/lensflow-staging-v3")
MAX_SECONDS = 420


def require(value, code):
    if not value:
        raise RuntimeError(code)


def run(args, timeout=15):
    result = subprocess.run(
        args,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    require(result.returncode == 0, "COMMAND_FAILED")
    require(len(result.stdout) <= 256 * 1024, "OUTPUT_BUDGET")
    return result.stdout.decode("utf-8").strip()


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def host_guard(plan):
    require(
        plan["host"] == "iZ7xvc6kgcbss4vkj304raZ"
        and plan["engineID"] == "12711407-d20e-43a0-817e-81d4f2a255e7",
        "FIXED_TARGET_CHANGED",
    )
    require(
        os.geteuid() == 0 and socket.gethostname() == plan["host"],
        "HOST_IDENTITY_CHANGED",
    )
    require(
        run(DOCKER + ["info", "--format", "{{.ID}}"]) == plan["engineID"],
        "ENGINE_ID_CHANGED",
    )
    actual = set(run(DOCKER + ["ps", "-aq", "--no-trunc"]).splitlines())
    require(actual == set(plan["containerIDs"].values()), "CONTAINER_INVENTORY_CHANGED")
    for service, cid in plan["containerIDs"].items():
        fields = run(
            DOCKER
            + [
                "container",
                "inspect",
                "--format",
                "{{json .State.Running}}\n{{json .State.Health.Status}}\n{{json .State.OOMKilled}}",
                cid,
            ]
        ).splitlines()
        running, health, oom = [json.loads(value) for value in fields]
        require(
            running and health == "healthy" and not oom, "EXISTING_CONTAINER_UNHEALTHY"
        )
        fields = run(
            DOCKER
            + [
                "container",
                "inspect",
                "--format",
                '{{.Image}}\n{{index .Config.Labels "com.docker.compose.project"}}',
                cid,
            ]
        ).splitlines()
        require(
            fields == [plan["imageIDs"][service], PROJECT],
            "PROJECT_IMAGE_OR_OWNER_CHANGED",
        )
    for unit, expected in plan["units"].items():
        lines = run(
            [
                "/usr/bin/systemctl",
                "show",
                unit,
                "--property=LoadState,ActiveState,SubState,MainPID",
            ]
        ).splitlines()
        actual = dict(line.split("=", 1) for line in lines if "=" in line)
        require(actual == expected, "PROTECTED_ORIGINAL_SERVICE_CHANGED")
    listeners = sorted(
        {line.split()[3] for line in run(["/usr/bin/ss", "-H", "-lnt"]).splitlines()}
    )
    require(listeners == plan["tcpListeners"], "HOST_LISTENERS_CHANGED")
    memory = re.search(
        r"^MemAvailable:\s+(\d+) kB$", Path("/proc/meminfo").read_text(), re.MULTILINE
    )
    require(
        memory is not None and int(memory[1]) * 1024 >= 2 * 1024**3,
        "HOST_MEMORY_ADMISSION",
    )
    require(
        os.statvfs(ROOT).f_bavail * os.statvfs(ROOT).f_frsize >= 10 * 1024**3,
        "HOST_DISK_ADMISSION",
    )


def release_path(plan):
    require(
        re.fullmatch(r"cloud-[a-f0-9]{12}-[a-f0-9]{8}", plan["directory"]),
        "RELEASE_NAMESPACE",
    )
    releases = ROOT / "releases"
    require(
        releases.resolve() == releases
        and releases.is_dir()
        and releases.stat().st_uid == 0,
        "RELEASE_PARENT_UNTRUSTED",
    )
    target = releases / plan["directory"]
    require(target.parent == releases, "RELEASE_PATH_ESCAPE")
    return target


def validate_member(item, row):
    name = PurePosixPath(item.name)
    require(
        item.isfile()
        and not item.issym()
        and not item.islnk()
        and not name.is_absolute()
        and ".." not in name.parts
        and "\\" not in item.name
        and ":" not in item.name
        and (
            not any(p.startswith(".env") for p in name.parts)
            or item.name == "deploy/staging-v2/.env.example"
        )
        and item.size == row["bytes"],
        "CONTEXT_UNSAFE_MEMBER",
    )
    return name


def build(plan, target):
    require(
        plan["baseImageID"]
        == "sha256:bdeee6cf60007d1becf5b04131e75430ddc055cb239a11f0498913d9e88ae583"
        and plan["imageIDs"]["api"] == plan["baseImageID"],
        "FIXED_API_BASE_CHANGED",
    )
    require(
        all(
            re.fullmatch(r"[a-f0-9]{64}", plan[key])
            for key in (
                "sourceSHA256",
                "operatorSHA256",
                "releaseSHA256",
                "contextSHA256",
                "inputsSHA256",
            )
        ),
        "BUILD_SHA_FORMAT",
    )
    require(
        type(plan["contextBytes"]) is int and 0 < plan["contextBytes"] <= 20 * 1024**2,
        "BUILD_UPLOAD_BUDGET",
    )
    require(
        target.resolve() == target
        and target.stat().st_uid == 0
        and stat.S_IMODE(target.stat().st_mode) == 0o700,
        "RELEASE_DIRECTORY_MODE",
    )
    archive = target / "context.tar"
    require(
        archive.is_file()
        and not archive.is_symlink()
        and archive.stat().st_size == plan["contextBytes"]
        and digest(archive) == plan["contextSHA256"],
        "UPLOADED_CONTEXT_MISMATCH",
    )
    manifest = target / "build-inputs.json"
    require(
        manifest.is_file()
        and not manifest.is_symlink()
        and manifest.stat().st_size <= 2 * 1024**2
        and digest(manifest) == plan["inputsSHA256"],
        "UPLOADED_MANIFEST_MISMATCH",
    )
    inputs = json.loads(manifest.read_text())
    context = target / "context"
    context.mkdir(mode=0o700)
    with tarfile.open(archive, "r:") as package:
        members = package.getmembers()
        require(
            len(members) <= 3005
            and [m.name for m in members] == [r["path"] for r in inputs],
            "CONTEXT_MEMBER_LIST",
        )
        require(sum(m.size for m in members) <= 20 * 1024**2, "CONTEXT_SIZE_BUDGET")
        for item, row in zip(members, inputs, strict=True):
            name = validate_member(item, row)
            output = context.joinpath(*name.parts)
            require(output.resolve().is_relative_to(context), "CONTEXT_PATH_ESCAPE")
            output.parent.mkdir(parents=True, exist_ok=True)
            data = package.extractfile(item).read()
            require(
                hashlib.sha256(data).hexdigest() == row["sha256"], "CONTEXT_MEMBER_SHA"
            )
            with output.open("xb") as stream:
                stream.write(data)
    base = json.loads(
        run(
            DOCKER
            + ["image", "inspect", "--format", "{{json .Id}}", plan["baseImageID"]]
        )
    )
    require(base == plan["baseImageID"], "BASE_IMAGE_MISMATCH")
    base_tag = "lensflow-cloud-base:" + plan["releaseSHA256"]
    new_tag = "lensflow-cloud-auth:" + plan["releaseSHA256"]
    for tag in (base_tag, new_tag):
        require(
            not run(
                DOCKER
                + ["image", "ls", "--filter", "reference=" + tag, "--format", "{{.ID}}"]
            ),
            "RELEASE_IMAGE_TAG_ALREADY_EXISTS",
        )
    run(DOCKER + ["image", "tag", plan["baseImageID"], base_tag])
    log_path = target / "build.log"
    environment = dict(os.environ, DOCKER_BUILDKIT="0")
    # No service credentials are read or passed as build args. Legacy builder
    # CPU/memory limits apply only to this bounded build, never daemon config.
    with log_path.open("xb") as log:
        os.chmod(log_path, 0o600)
        result = subprocess.run(
            DOCKER
            + [
                "build",
                "--pull=false",
                "--network=none",
                "--memory=1g",
                "--cpu-period=100000",
                "--cpu-quota=100000",
                "--build-arg",
                "BASE_IMAGE=" + base_tag,
                "--build-arg",
                "LENSFLOW_SOURCE_SHA256=" + plan["sourceSHA256"],
                "--build-arg",
                "OPERATOR_SHA256=" + plan["operatorSHA256"],
                "-t",
                new_tag,
                str(context),
            ],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=environment,
            timeout=300,
            check=False,
        )
    require(result.returncode == 0, "API_IMAGE_BUILD_FAILED_PRIVATE_LOG_RETAINED")
    template = "{{json .Id}}\n{{json .Config.User}}\n{{json .Config.Labels}}"
    lines = run(
        DOCKER + ["image", "inspect", "--format", template, new_tag]
    ).splitlines()
    image, user, labels = [json.loads(line) for line in lines]
    require(
        re.fullmatch(r"sha256:[a-f0-9]{64}", image)
        and user == "10001:10001"
        and labels.get("org.lensflow.source.sha256") == plan["sourceSHA256"]
        and labels.get("org.lensflow.operator.sha256") == plan["operatorSHA256"],
        "BUILT_IMAGE_IDENTITY_MISMATCH",
    )
    verifier = "lf_cr_verify_" + plan["directory"][-8:]
    require(
        not run(DOCKER + ["ps", "-aq", "--filter", "name=^/" + verifier + "$"]),
        "VERIFIER_NAME_CONFLICT",
    )
    try:
        result = run(
            DOCKER
            + [
                "run",
                "--rm",
                "--pull=never",
                "--name",
                verifier,
                "--label",
                "lensflow.cloud.release=" + plan["releaseSHA256"],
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
                image,
                "-m",
                "scripts.staging_v2.runtime",
                "verify",
                "--expected-source",
                plan["sourceSHA256"],
            ],
            timeout=30,
        )
        require(
            result == "VERIFIED_IMAGE_SOURCE_V2", "BUILT_SOURCE_RUNTIME_NOT_VERIFIED"
        )
    except subprocess.TimeoutExpired:
        # Exact nonce/name+release label+image must match before stopping only
        # this attempt's own ephemeral verifier; never stop an unknown resource.
        identity = run(
            DOCKER
            + [
                "inspect",
                "--format",
                '{{.Image}}\n{{index .Config.Labels "lensflow.cloud.release"}}',
                verifier,
            ]
        ).splitlines()
        if identity == [image, plan["releaseSHA256"]]:
            run(DOCKER + ["stop", "--time", "5", verifier])
        raise RuntimeError("VERIFIER_TIMEOUT_NO_SERVICE_CHANGE") from None
    host_guard(plan)
    return {
        "imageID": image,
        "imageTag": new_tag,
        "baseImageID": base,
        "sourceSHA256": plan["sourceSHA256"],
        "operatorSHA256": plan["operatorSHA256"],
        "releaseDirectory": str(target),
        "sourceRuntimeVerified": True,
        "servicesReplaced": False,
        "databaseTouched": False,
        "status": "REMOTE_API_IMAGE_BUILT_NOT_DEPLOYED",
    }


def main(plan, action):
    started = time.monotonic()
    report = {
        "status": "NOT_VERIFIED",
        "servicesReplaced": False,
        "databaseTouched": False,
    }
    signal.signal(
        signal.SIGALRM,
        lambda *_: (_ for _ in ()).throw(RuntimeError("REMOTE_BUILD_TIMEOUT")),
    )
    signal.alarm(MAX_SECONDS)
    try:
        host_guard(plan)
        target = release_path(plan)
        if action == "initialize":
            target.mkdir(mode=0o700)
            report.update(
                status="OWNED_BUILD_DIRECTORY_CREATED", releaseDirectory=str(target)
            )
        elif action == "build":
            report.update(build(plan, target))
        else:
            raise RuntimeError("UNKNOWN_BUILD_ACTION")
    except Exception as error:  # noqa: BLE001 - sanitize private subprocess/OS failures.
        code = str(error)
        report.update(
            reason=code
            if isinstance(error, RuntimeError) and re.fullmatch(r"[A-Z0-9_]+", code)
            else type(error).__name__
        )
    finally:
        signal.alarm(0)
    report["seconds"] = round(time.monotonic() - started, 3)
    print("CLOUD_BUILD_RESULT " + json.dumps(report, separators=(",", ":")), flush=True)
