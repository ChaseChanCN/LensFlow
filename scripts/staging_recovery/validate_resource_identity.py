"""Validate supplied observations only; never contact Docker or PostgreSQL."""

from pathlib import PurePosixPath

from .common import BASE, HOST, NAMESPACE, OWNER, cli

CONTAINERS = {f"{NAMESPACE}-{service}-1" for service in ("db", "api", "proxy")}
CONTAINERS.add(NAMESPACE + "-pg16-audit-01")
LOGS = {
    BASE + "/" + name
    for name in ("daemon.log", "pg16-audit.log", "pg16-audit.exit", "build-release9.log")
}


def validate_log_path(path):
    return isinstance(path, str) and str(PurePosixPath(path)) == path and path in LOGS


def validate(data):
    expected = {
        "host": HOST,
        "base": BASE,
        "binary": BASE + "/docker/docker",
        "socket": "unix://" + BASE + "/docker.sock",
        "namespace": NAMESPACE,
        "owner": OWNER,
        "directoryMarker": "SYNTHETIC_S1_EXCLUSIVE_20261024",
    }
    failures = [
        "MISMATCH_" + key.upper() for key, value in expected.items() if data.get(key) != value
    ]
    if data.get("container") not in CONTAINERS:
        failures.append("UNEXPECTED_CONTAINER")
    if data.get("baseIsSymlink") is not False or data.get("socketVerified") is not True:
        failures.append("PATH_IDENTITY_REQUIRED")
    if not validate_log_path(data.get("logPath")):
        failures.append("UNSAFE_LOG_PATH")
    db = data.get("database", {})
    for key, value in {
        "name": NAMESPACE + "_app",
        "owner": NAMESPACE + "_app",
        "oid": 16385,
        "marker": OWNER,
        "revision": "c9d1e3f5a767",
    }.items():
        if db.get(key) != value or (key == "oid" and type(db.get(key)) is not int):
            failures.append("DATABASE_MISMATCH_" + key.upper())
    volumes = data.get("volumes", [])
    if not isinstance(volumes, list) or len(volumes) != 3:
        failures.append("VOLUME_OBSERVATIONS_REQUIRED")
    else:
        names = set()
        for volume in volumes:
            name = volume.get("name")
            names.add(name)
            if (
                name not in {NAMESPACE + "_" + x for x in ("pgdata", "media", "thumbnail_cache")}
                or volume.get("owner") != OWNER
                or volume.get("namespace") != NAMESPACE
                or volume.get("mountpoint") != BASE + "/data/volumes/" + str(name) + "/_data"
                or volume.get("isSymlink") is not False
            ):
                failures.append("VOLUME_IDENTITY_MISMATCH")
        if len(names) != 3:
            failures.append("DUPLICATE_VOLUME")
    return {
        "ok": not failures,
        "status": "VERIFIED_LOCAL_IDENTITY_INPUT" if not failures else "RESOURCE_IDENTITY_REJECTED",
        "failures": failures,
        "remoteOwnershipVerified": False,
        "databaseIntegrityVerified": False,
        "scope": "OFFLINE_SUPPLIED_OBSERVATIONS_ONLY",
    }


if __name__ == "__main__":
    raise SystemExit(cli(validate, needs_input=True))
