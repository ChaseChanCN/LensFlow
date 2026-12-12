"""First approved SSH: resource admission and three exact release uploads only."""
# ruff: noqa: F821

import signal
import stat
import sys

FILES = [
    (
        "lensflow-m2-r1-release.tar",
        165529600,
        "9faa677bd14ee73dccfedf9a83945c5032a11027480c9f0e8145254d9d708523",
    ),
    (
        "m2-r1-L3-01-operations.tar",
        0,
        "5067ae96b66ddcdf6edf13630226987c3dd3b97b964c17130c2edefc4dcbb1d8",
    ),
    (
        "m2-r1-L3-02-scope.tar",
        20480,
        "6606d073dc97ff8360db1baa8c8f8723e288a0a8ecd05ed2a747c89d13176cb9",
    ),
]


def receive_files():
    for name, expected_size, digest in FILES:
        header = sys.stdin.buffer.readline(32)
        require(re.fullmatch(rb"[0-9]{1,12}\n", header), "UPLOAD_SIZE_HEADER_INVALID")
        size = int(header)
        require(
            (size == expected_size if expected_size else 0 < size < 1048576),
            "UPLOAD_SIZE_MISMATCH",
        )
        remaining = size
        with (RELEASE / name).open("xb") as output:
            while remaining:
                block = sys.stdin.buffer.read(min(1048576, remaining))
                require(block, "UPLOAD_TRUNCATED")
                output.write(block)
                remaining -= len(block)
        require(sha(RELEASE / name) == digest, "UPLOAD_SHA_MISMATCH")


def main_upload():
    wrote = False
    try:
        signal.signal(
            signal.SIGALRM,
            lambda *_: (_ for _ in ()).throw(RuntimeError("UPLOAD_REMOTE_DEADLINE")),
        )
        signal.alarm(880)
        os.umask(0o077)
        baseline = old_admission()
        emit(
            "ALL_PREWRITE_GATES_PASSED",
            availableMemoryBytes=baseline["host"]["availableMemoryBytes"],
            availableDiskBytes=baseline["host"]["availableDiskBytes"],
        )
        for parent in (ROOT, ROOT / "releases"):
            if parent.exists():
                meta = parent.lstat()
                require(
                    stat.S_ISDIR(meta.st_mode)
                    and meta.st_uid == 0
                    and not meta.st_mode & 0o022,
                    "RELEASE_PARENT_NOT_SAFE",
                )
            else:
                require(parent == ROOT / "releases", "STAGING_ROOT_MISSING")
                parent.mkdir(mode=0o700)
        require(
            not RELEASE.exists() and not RELEASE.is_symlink(),
            "NEW_RELEASE_ALREADY_EXISTS",
        )
        RELEASE.mkdir(mode=0o700)
        wrote = True
        private_json(RELEASE / "prewrite-baseline.json", baseline)
        receive_files()
        emit(
            "UPLOAD_VERIFIED",
            releaseDirectory=str(RELEASE),
            remoteWrites=True,
            originalComposeUnchanged=sha(ROOT / "docker-compose.yml") == COMPOSE_SHA,
        )
    except Exception as error:  # noqa: BLE001 -- redact raw command/SQL exceptions
        emit(
            "UPLOAD_STOPPED",
            errorCode=str(error)
            if type(error) is RuntimeError
            else type(error).__name__,
            releaseDirectoryCreated=wrote,
            automaticRetry=False,
        )
        raise SystemExit(2)


main_upload()
