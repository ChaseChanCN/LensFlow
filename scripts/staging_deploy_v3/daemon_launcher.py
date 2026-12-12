"""Owned systemd service child launcher; never installs or configures a global daemon."""

import argparse
import json
import logging
import logging.handlers
import os
import re
import signal
import stat
import subprocess
from pathlib import Path


def daemon_arguments(scope):
    guard = scope["guardScope"]
    root, ns = guard["root"], guard["namespace"]
    if root != "/opt/lensflow-staging-v3" or not re.fullmatch(
        r"lensflow_s1_[0-9a-f]{16}", ns
    ):
        raise ValueError("EXACT_DAEMON_SCOPE_REQUIRED")
    suffix = ns[-16:]
    if (
        scope["unitName"] != f"lensflow-v3-{suffix}.service"
        or scope["sliceName"] != f"lensflowv3{suffix}.slice"
    ):
        raise ValueError("EXACT_OWN_UNIT_NAMES_REQUIRED")
    return [
        root + "/engine/bin/dockerd",
        "--host=unix://" + root + "/engine/docker.sock",
        "--data-root=" + root + "/engine/data",
        "--exec-root=" + root + "/engine/exec",
        "--pidfile=" + root + "/engine/dockerd.pid",
        "--config-file=" + root + "/engine/daemon.json",
        "--iptables=false",
        "--ip6tables=false",
        "--ip-forward=false",
        "--ip-masq=false",
        "--bridge=none",
        "--userland-proxy=true",
        "--group=root",
        "--exec-opt=native.cgroupdriver=systemd",
        "--cgroup-parent=" + scope["sliceName"],
        "--feature=containerd-snapshotter=true",
        "--storage-driver=overlayfs",
    ]


def launch(scope):
    argv = daemon_arguments(scope)
    root = Path(scope["guardScope"]["root"])
    if os.geteuid() != 0 or root.is_symlink():
        raise ValueError("ROOT_OWNED_DAEMON_REQUIRED")
    stopped = root / "safety-stopped.json"
    if stopped.exists() or stopped.is_symlink():
        raise ValueError("PERSISTENT_SAFETY_STOP_REQUIRES_REVIEW")
    owner_path = root / "owner.json"
    metadata = owner_path.lstat()
    if (
        owner_path.is_symlink()
        or not stat.S_ISREG(metadata.st_mode)
        or metadata.st_uid != 0
        or stat.S_IMODE(metadata.st_mode) != 0o600
    ):
        raise ValueError("ROOT_OWNED_DAEMON_MARKER_REQUIRED")
    owner = json.loads(owner_path.read_text())
    if owner != {key: scope["guardScope"][key] for key in ["namespace", "owner"]}:
        raise ValueError("DAEMON_OWNER_MISMATCH")
    path = root / "logs/daemon.log"
    if path.is_symlink():
        raise ValueError("DAEMON_LOG_LINK_REFUSED")
    logger = logging.getLogger("lensflow-owned-daemon")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(
        logging.handlers.RotatingFileHandler(
            path, maxBytes=5 * 1024**2, backupCount=2, encoding="utf-8"
        )
    )
    env = {
        "PATH": str(root / "engine/bin") + ":/usr/sbin:/usr/bin:/sbin:/bin",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
    }
    child = subprocess.Popen(
        argv,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        shell=False,
    )

    def terminate(_signum, _frame):
        # A Popen-owned child, never a process selected by port or a global pidfile.
        child.terminate()

    signal.signal(signal.SIGTERM, terminate)
    signal.signal(signal.SIGINT, terminate)
    for line in iter(lambda: child.stdout.readline(65536), b""):
        text = line.decode("utf-8", errors="replace").rstrip()
        if re.search(
            r"password|secret|bearer\s|eyJ[A-Za-z0-9_-]{15,}\.", text, re.IGNORECASE
        ):
            text = "DAEMON_LINE_REDACTED"
        logger.info("%s", text)
    return child.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope-file", required=True)
    args = parser.parse_args()
    if args.scope_file != "/opt/lensflow-staging-v3/deployment-identity.json":
        raise ValueError("EXACT_DAEMON_IDENTITY_FILE_REQUIRED")
    return launch(json.loads(Path(args.scope_file).read_text()))


if __name__ == "__main__":
    raise SystemExit(main())
