"""Create-only reproducible source/context archives. Never extracts untrusted tar files."""

import argparse
import gzip
import io
import tarfile
import zipfile
from email.parser import BytesParser

from .build_manifest import manifest, verify
from .common import ROOT, Refused, canonical, file_sha, load, path_under, sha

EMBEDDED = "lensflow-source-manifest-v2.json"


def wheels(root):
    """Bind frozen metadata, lock, Linux/amd64 wheel tags and actual wheel bytes."""
    frozen = load(root / "docs/staging/evidence/offline-wheels.json")
    folder = root / ".cache/s1-wheels"
    if folder.is_symlink() or getattr(folder, "is_junction", lambda: False)():
        raise Refused("WHEEL_DIRECTORY_LINK_REFUSED")
    lock = path_under(root, "deploy/staging/requirements.lock")
    if file_sha(lock) != frozen["requirementsSHA256"] or len(frozen["wheels"]) != 49:
        raise Refused("DEPENDENCY_LOCK_MISMATCH")
    expected = {f["file"] for f in frozen["wheels"]}
    if len(expected) != 49 or {p.name for p in folder.iterdir()} != expected | {
        "manifest.json"
    }:
        raise Refused("WHEEL_SET_MISMATCH")
    versions = {}
    entries = []
    for item in frozen["wheels"]:
        name = item["file"]
        if "/" in name or "\\" in name or not name.endswith(".whl"):
            raise Refused("WHEEL_NAME_INVALID")
        p = folder / name
        if (
            p.is_symlink()
            or p.stat().st_size != item["bytes"]
            or file_sha(p) != item["sha256"]
        ):
            raise Refused("WHEEL_INTEGRITY_MISMATCH")
        if not (
            name.endswith("-any.whl") or ("manylinux" in name and "x86_64" in name)
        ):
            raise Refused("WHEEL_ARCHITECTURE_UNSUPPORTED")
        with zipfile.ZipFile(p) as z:
            meta = [
                i for i in z.infolist() if i.filename.endswith(".dist-info/METADATA")
            ]
            if len(meta) != 1 or meta[0].file_size > 2 * 1024 * 1024:
                raise Refused("WHEEL_METADATA_INVALID")
            info = BytesParser().parsebytes(z.read(meta[0]))
        key = info["Name"].lower().replace("_", "-")
        if key in versions:
            raise Refused("WHEEL_DUPLICATE_PACKAGE")
        versions[key] = (info["Version"], item["sha256"])
        entries.append((".wheelhouse/" + name, p))
    hashed = []
    for line in lock.read_text().splitlines():
        name, version = line.split("==")
        value = versions.pop(name.lower().replace("_", "-"), None)
        if value is None or value[0] != version:
            raise Refused("WHEEL_LOCK_VERSION_MISMATCH")
        hashed.append(f"{line} --hash=sha256:{value[1]}")
    if versions:
        raise Refused("EXTRA_WHEEL_PACKAGE")
    text = ("\n".join(hashed) + "\n").encode()
    if (root / "deploy/staging-v2/requirements.lock").read_bytes() != text:
        raise Refused("HASHED_LOCK_MISMATCH")
    return entries, {
        "wheels": 49,
        "target": "linux/amd64",
        "lockSHA256": sha(text),
        "frozenLockSHA256": frozen["requirementsSHA256"],
    }


def add(bundle, name, data):
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.uid, info.gid, info.mtime = len(data), 0o644, 0, 0, 0
    bundle.addfile(info, io.BytesIO(data))


def package(root, value, destination, include_wheels=False):
    verify(value)
    if manifest(root) != value:
        raise Refused("SOURCE_CHANGED_BEFORE_PACKAGE")
    wheel_entries, wheel_info = wheels(root) if include_wheels else ([], None)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with (
        destination.open("xb") as raw,
        gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0) as gz,
        tarfile.open(fileobj=gz, mode="w", format=tarfile.USTAR_FORMAT) as tar,
    ):
        for item in value["files"]:
            data = path_under(root, item["path"]).read_bytes()
            if len(data) != item["bytes"] or sha(data) != item["sha256"]:
                raise Refused("SOURCE_CHANGED_DURING_PACKAGE")
            add(tar, item["path"], data)
        add(tar, EMBEDDED, canonical(value))
        for name, file in sorted(wheel_entries):
            add(tar, name, file.read_bytes())
    if manifest(root) != value:
        raise Refused("SOURCE_CHANGED_AFTER_PACKAGE")
    return {
        "sourceSHA256": value["sourceSHA256"],
        "archiveSHA256": file_sha(destination),
        "archiveBytes": destination.stat().st_size,
        "offlineDependencies": wheel_info,
        "buildPerformed": False,
    }


def verify_archive(archive, value, include_wheels=False, root=ROOT):
    verify(value)
    expected = {f["path"]: (f["bytes"], f["sha256"]) for f in value["files"]}
    embedded = canonical(value)
    expected[EMBEDDED] = (len(embedded), sha(embedded))
    if include_wheels:
        entries, _ = wheels(root)
        expected.update({n: (p.stat().st_size, file_sha(p)) for n, p in entries})
    seen = set()
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            if (
                member.name in seen
                or member.name not in expected
                or not member.isfile()
                or (member.size,) != (expected[member.name][0],)
            ):
                raise Refused("ARCHIVE_MEMBER_INVALID")
            with tar.extractfile(member) as stream:
                if sha(stream.read()) != expected[member.name][1]:
                    raise Refused("ARCHIVE_FILE_HASH_MISMATCH")
            seen.add(member.name)
    if seen != set(expected):
        raise Refused("ARCHIVE_MEMBER_MISSING")
    return True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--with-wheels", action="store_true")
    args = p.parse_args()
    if not args.output.startswith("artifacts/staging-v2/") or not args.output.endswith(
        ".tar.gz"
    ):
        raise Refused("OUTPUT_SCOPE")
    value = load(path_under(ROOT, args.manifest))
    target = path_under(ROOT, args.output)
    result = package(ROOT, value, target, args.with_wheels)
    verify_archive(target, value, args.with_wheels)
    print(canonical(result).decode(), end="")


if __name__ == "__main__":
    main()
