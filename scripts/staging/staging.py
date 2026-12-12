"""Fail-closed S1 operator entrypoint. Credentials never appear in command output."""

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy/staging"
RUNTIME = DEPLOY / ".runtime"
CONFIG = DEPLOY / "compose.staging.yml"


class Refused(RuntimeError):
    pass


def public_source(path):
    return not (
        (path.name.startswith(".env") and not path.name.endswith(".example"))
        or path.suffix.lower()
        in {".pem", ".key", ".pfx", ".p12", ".db", ".sqlite", ".sqlite3"}
    )


def ignored_source(directory, names):
    ignored = set(
        shutil.ignore_patterns(".runtime", "__pycache__", "*.pyc")(directory, names)
    )
    return ignored | {name for name in names if not public_source(Path(name))}


def source_sha(base=None):
    base = ROOT if base is None else base
    h = hashlib.sha256()
    for directory in [
        "backend/app",
        "backend/alembic",
        "deploy/staging",
        "scripts/staging",
    ]:
        for f in sorted((base / directory).rglob("*")):
            if (
                f.is_file()
                and public_source(f)
                and not any(
                    x in f.relative_to(base).parts for x in [".runtime", "__pycache__"]
                )
                and f.suffix != ".pyc"
            ):
                h.update(
                    f.relative_to(base).as_posix().encode() + b"\0" + f.read_bytes()
                )
    return h.hexdigest()


def copy_context(context):
    for name in [
        "backend/app",
        "backend/alembic",
        "backend/tests",
        "backend/scripts",
        "deploy/staging",
        "scripts/staging",
    ]:
        shutil.copytree(
            ROOT / name,
            context / name,
            ignore=ignored_source,
        )
    for name in ["backend/alembic.ini", "backend/pyproject.toml"]:
        shutil.copy2(ROOT / name, context / name)
    wheels = ROOT / ".cache/s1-wheels"
    if (wheels / "manifest.json").exists():
        manifest = json.loads((wheels / "manifest.json").read_text())
        target = context / ".wheelhouse"
        target.mkdir()
        shutil.copy2(wheels / "manifest.json", target / "manifest.json")
        for entry in manifest["wheels"]:
            wheel = wheels / entry["file"]
            if (
                wheel.parent != wheels
                or wheel.suffix != ".whl"
                or wheel.is_symlink()
                or hashlib.sha256(wheel.read_bytes()).hexdigest() != entry["sha256"]
            ):
                raise Refused(
                    "Only attested public wheel files may enter build context"
                )
            shutil.copy2(wheel, target / wheel.name)
    else:
        (context / ".wheelhouse").mkdir()
        (context / ".wheelhouse/ONLINE_INSTALL").write_text(
            "No offline wheels supplied"
        )


def init_runtime():
    ns = "lensflow_s1_" + secrets.token_hex(8)
    root = RUNTIME / ns
    root.mkdir(parents=True, exist_ok=False, mode=0o700)
    context = root / "context"
    copy_context(context)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {
        "S1_NAMESPACE": ns,
        "S1_OWNER_MARKER": "s1-owned:" + secrets.token_hex(32),
        "S1_SOURCE_SHA": source_sha(),
        "S1_DB_NAME": ns + "_app",
        "S1_DB_USER": ns + "_app",
        "S1_DB_PASSWORD": secrets.token_hex(32),
        "S1_ADMIN_USER": ns + "_admin",
        "S1_ADMIN_PASSWORD": secrets.token_hex(32),
        "S1_JWT": secrets.token_hex(48),
        "S1_HTTP_PORT": str(port),
        "S1_BUILD_CONTEXT": context.as_posix(),
    }
    (root / "env").write_text("".join(k + "=" + v + "\n" for k, v in env.items()))
    (root / "env").chmod(0o600)
    (root / "owner.json").write_text(
        json.dumps(
            {
                "namespace": ns,
                "marker": env["S1_OWNER_MARKER"],
                "sourceSHA": env["S1_SOURCE_SHA"],
                "purpose": "SYNTHETIC_STAGING_ONLY",
            }
        )
    )
    print(
        json.dumps(
            {
                "namespace": ns,
                "http": f"http://127.0.0.1:{port}",
                "secretsPrinted": False,
            }
        )
    )


def preflight(ns, check_source=True):
    if not re.fullmatch(r"lensflow_s1_[0-9a-f]{16}", ns):
        raise Refused("Invalid exclusive namespace")
    folder = RUNTIME / ns
    if folder.is_symlink() or (folder / "env").is_symlink():
        raise Refused("Runtime symlinks refused")
    owner = json.loads((folder / "owner.json").read_text())
    env = dict(
        line.split("=", 1) for line in (folder / "env").read_text().splitlines() if line
    )
    if (
        owner.get("purpose") != "SYNTHETIC_STAGING_ONLY"
        or owner.get("namespace") != ns
        or env["S1_NAMESPACE"] != ns
        or env["S1_OWNER_MARKER"] != owner["marker"]
        or not re.fullmatch(r"s1-owned:[0-9a-f]{64}", owner["marker"])
        or env["S1_DB_USER"] != ns + "_app"
        or env["S1_DB_NAME"] != ns + "_app"
        or env["S1_ADMIN_USER"] != ns + "_admin"
    ):
        raise Refused("Resource ownership mismatch")
    if any(
        not re.fullmatch(r"[a-f0-9]{64,96}", env[k])
        for k in ["S1_DB_PASSWORD", "S1_ADMIN_PASSWORD", "S1_JWT"]
    ):
        raise Refused("Generated independent secrets required")
    if len({env[k] for k in ["S1_DB_PASSWORD", "S1_ADMIN_PASSWORD", "S1_JWT"]}) != 3:
        raise Refused("Secrets must be independent")
    if check_source and (
        env["S1_SOURCE_SHA"] != source_sha() or owner["sourceSHA"] != source_sha()
    ):
        raise Refused("Source changed after init; create a new namespace")
    if not (1024 <= int(env["S1_HTTP_PORT"]) <= 65535):
        raise Refused("Dedicated unprivileged loopback port required")
    context = Path(env["S1_BUILD_CONTEXT"])
    if (
        context.is_symlink()
        or context.parent.resolve() != folder.resolve()
        or not re.fullmatch(r"context|release-[a-f0-9]{64}", context.name)
    ):
        raise Refused("Build context must be the generated secret-free directory")
    if check_source and source_sha(context) != env["S1_SOURCE_SHA"]:
        raise Refused("Build context differs from approved source")
    wheel_folder = context / ".wheelhouse"
    if (wheel_folder / "manifest.json").exists():
        manifest = json.loads((wheel_folder / "manifest.json").read_text())
        if (
            hashlib.sha256(
                (context / "deploy/staging/requirements.lock").read_bytes()
            ).hexdigest()
            != manifest["requirementsSHA256"]
        ):
            raise Refused("Offline dependency manifest differs from lock")
        for entry in manifest["wheels"]:
            wheel = wheel_folder / entry["file"]
            if (
                wheel.parent != wheel_folder
                or wheel.is_symlink()
                or hashlib.sha256(wheel.read_bytes()).hexdigest() != entry["sha256"]
            ):
                raise Refused("Offline wheel integrity mismatch")
    for key in os.environ:
        if key.startswith("S1_") or key in {
            "COMPOSE_PROJECT_NAME",
            "COMPOSE_FILE",
            "COMPOSE_PROFILES",
            "APP_ENV",
            "DB_PG_HOST",
            "DB_PG_NAME",
        }:
            if key in env and os.environ[key] == env[key]:
                continue
            raise Refused("Caller environment can override deployment; clear it first")
    return folder, env


def refresh_source(ns):
    folder, env = preflight(ns, check_source=False)
    resource_guard(ns, env)
    new_sha = source_sha()
    if env["S1_SOURCE_SHA"] == new_sha:
        return {"status": "UNCHANGED", "sourceSHA": new_sha}
    context = folder / ("release-" + new_sha)
    if context.exists():
        raise Refused("A release directory already exists; do not overwrite history")
    copy_context(context)
    assert source_sha(context) == new_sha
    previous = env["S1_SOURCE_SHA"]
    env.update({"S1_SOURCE_SHA": new_sha, "S1_BUILD_CONTEXT": context.as_posix()})
    history = {
        "from": previous,
        "to": new_sha,
        "databaseAndSecretsUnchanged": True,
        "migration": "explicit migrate-check still required",
    }
    (folder / ("release-" + new_sha + ".json")).write_text(
        json.dumps(history, indent=2)
    )
    owner = json.loads((folder / "owner.json").read_text())
    owner["sourceSHA"] = new_sha
    (folder / "owner.json").write_text(json.dumps(owner, indent=2))
    (folder / "env").write_text("".join(k + "=" + v + "\n" for k, v in env.items()))
    (folder / "env").chmod(0o600)
    return {"status": "STAGED_SOURCE_ONLY", **history}


def resource_guard(ns, env):
    """Never operate on a pre-existing resource with a different ownership label."""
    for kind, listing in [
        ("container", ["ps", "-a"]),
        ("volume", ["volume", "ls"]),
        ("network", ["network", "ls"]),
    ]:
        ids = subprocess.run(
            [
                "docker",
                *listing,
                "--filter",
                "label=com.docker.compose.project=" + ns,
                "-q",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split()
        for ident in ids:
            command = [
                "docker",
                *([] if kind == "container" else [kind]),
                "inspect",
                ident,
            ]
            value = json.loads(
                subprocess.run(
                    command, capture_output=True, text=True, check=True
                ).stdout
            )[0]
            labels = (
                value["Config"]["Labels"] if kind == "container" else value["Labels"]
            )
            if labels.get("lensflow.s1.owner") != env["S1_OWNER_MARKER"]:
                raise Refused("Existing Docker resource ownership mismatch")
            if kind == "container":
                if value["HostConfig"].get("Privileged"):
                    raise Refused("Privileged container refused")
                for port in (value["NetworkSettings"].get("Ports") or {}).values():
                    if port and any(p.get("HostIp") != "127.0.0.1" for p in port):
                        raise Refused("Non-loopback Docker port refused")
                if any(
                    "docker.sock" in m.get("Source", "")
                    for m in value.get("Mounts", [])
                ):
                    raise Refused("Docker socket mount refused")


def compose(ns, arguments, *, check_source=True, capture=True):
    folder, env = preflight(ns, check_source)
    resource_guard(ns, env)
    clean_env = {
        k: v for k, v in os.environ.items() if not k.startswith(("S1_", "COMPOSE_"))
    }
    cmd = [
        "docker",
        "compose",
        "--project-name",
        ns,
        "--env-file",
        str(folder / "env"),
        "-f",
        str(CONFIG),
        *arguments,
    ]
    result = subprocess.run(
        cmd, cwd=ROOT, env=clean_env, capture_output=capture, text=True
    )
    if capture:
        for value in [env["S1_JWT"], env["S1_DB_PASSWORD"], env["S1_ADMIN_PASSWORD"]]:
            result.stdout = result.stdout.replace(value, "[REDACTED]")
            result.stderr = result.stderr.replace(value, "[REDACTED]")
    return result


def verify_port(ns, env):
    with socket.socket() as check:
        try:
            check.bind(("127.0.0.1", int(env["S1_HTTP_PORT"])))
            return
        except OSError:
            pass
    # A repeat deployment may reuse its own running proxy's exact loopback port.
    resource_guard(ns, env)
    ids = subprocess.run(
        [
            "docker",
            "ps",
            "--filter",
            "label=com.docker.compose.project=" + ns,
            "--filter",
            "label=com.docker.compose.service=proxy",
            "-q",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    for ident in ids:
        value = json.loads(
            subprocess.run(
                ["docker", "inspect", ident], capture_output=True, text=True, check=True
            ).stdout
        )[0]
        if (
            value["Config"]["Labels"].get("lensflow.s1.owner") == env["S1_OWNER_MARKER"]
            and value["State"]["Running"]
            and any(
                p.get("HostIp") == "127.0.0.1"
                and p.get("HostPort") == env["S1_HTTP_PORT"]
                for ports in value["NetworkSettings"]["Ports"].values()
                if ports
                for p in ports
            )
        ):
            return
    raise Refused("Port occupied by an unowned service; do not terminate it")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action",
        choices=[
            "init",
            "preflight",
            "build",
            "up",
            "serve",
            "migrate-check",
            "health",
            "report",
            "down",
            "stage-source",
        ],
    )
    p.add_argument("--namespace")
    p.add_argument("--confirm-owned-namespace")
    args = p.parse_args()
    if args.action == "init":
        init_runtime()
        return 0
    folder, env = preflight(
        args.namespace, check_source=args.action not in {"down", "stage-source"}
    )
    if args.action in {"preflight", "report"}:
        print(
            json.dumps(
                {
                    "status": "VERIFIED_SOURCE",
                    "namespace": args.namespace,
                    "binding": "127.0.0.1",
                    "dbPublished": False,
                    "externalChannels": "disabled",
                    "publicHTTPS": "BLOCKED",
                    "sourceSHA": env["S1_SOURCE_SHA"],
                }
            )
        )
        return 0
    if args.confirm_owned_namespace != args.namespace:
        raise Refused("Explicit matching --confirm-owned-namespace required")
    if args.action == "stage-source":
        print(json.dumps(refresh_source(args.namespace)))
        return 0
    if args.action == "down":
        # No volume deletion. This task has not authorized destroying persistent staging data.
        result = compose(args.namespace, ["stop"], check_source=False)
    elif args.action == "migrate-check":
        result = compose(
            args.namespace,
            ["--profile", "tools", "run", "--rm", "--no-deps", "migrate"],
        )
    elif args.action == "health":
        result = compose(args.namespace, ["ps", "--format", "json"])
    elif args.action == "serve":
        verify_port(args.namespace, env)
        result = compose(
            args.namespace,
            [
                "up",
                "-d",
                "--no-build",
                "--wait",
                "--wait-timeout",
                "60",
                "api",
                "proxy",
            ],
        )
    elif args.action == "up":
        result = compose(
            args.namespace, ["up", "-d", "--wait", "--wait-timeout", "60", "db"]
        )
        if result.returncode == 0:
            print(
                "Database started only. Run migrate-check explicitly before starting api/proxy."
            )
    else:
        result = compose(args.namespace, ["build", "--pull", "api"])
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    return result.returncode


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Refused, FileNotFoundError, KeyError, ValueError) as error:
        print(
            json.dumps(
                {
                    "status": "BLOCKED",
                    "code": type(error).__name__,
                    "message": str(error)
                    if isinstance(error, Refused)
                    else "Missing runtime/tool or invalid configuration",
                }
            )
        )
        raise SystemExit(2)
