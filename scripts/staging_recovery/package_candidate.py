"""Local deterministic source capsule. No build, extraction, runtime or deployment."""

import gzip
import hashlib
import io
import tarfile

from .audit_frozen_evidence import audit
from .common import CANDIDATE, OLD, Refused, cli, digest, load, public_path


def package(root):
    if not audit(root)["ok"]:
        raise Refused("FROZEN_EVIDENCE_CHANGED")
    previous = load(root, OLD + "/source-only-candidate.json")
    path = public_path(root, previous["file"])
    if previous["sourceSHA"] != CANDIDATE or digest(path) != previous["sha256"]:
        raise Refused("BASE_CANDIDATE_MISMATCH")
    contents = {}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive.getmembers():
            public_path(root, member.name)
            if not member.isfile() or member.name in contents or member.size > 4 * 1024 * 1024:
                raise Refused("UNSAFE_ARCHIVE_MEMBER")
            with archive.extractfile(member) as stream:
                contents[member.name] = stream.read()
    # Recheck every original member against its retained input manifest.
    attested = load(root, OLD + "/source-candidate10.json")["entries"]
    if set(contents) != {item["file"] for item in attested}:
        raise Refused("BASE_MEMBER_SET_MISMATCH")
    for item in attested:
        if hashlib.sha256(contents[item["file"]]).hexdigest() != item["sha256"]:
            raise Refused("BASE_MEMBER_HASH_MISMATCH")
    for directory in ("scripts/staging_recovery", "deploy/staging-recovery"):
        for file in sorted((root / directory).rglob("*")):
            if "__pycache__" in file.parts or file.suffix == ".pyc" or not file.is_file():
                continue
            relative = file.relative_to(root).as_posix()
            public_path(root, relative)
            if file.suffix not in {".py", ".md", ".yml"}:
                raise Refused("UNAPPROVED_CAPSULE_INPUT")
            contents[relative] = file.read_bytes()
    checksum = hashlib.sha256()
    entries = []
    for name, content in sorted(contents.items()):
        checksum.update(name.encode() + b"\0" + content)
        entries.append(
            {"file": name, "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
        )
    source = checksum.hexdigest()
    archive_relative = f"artifacts/staging-recovery/lensflow-s1r-candidate-{source[:12]}.tar.gz"
    output = public_path(root, archive_relative)
    if output.exists():
        raise Refused("REFUSE_OVERWRITE_CANDIDATE")
    output.parent.mkdir(parents=True, exist_ok=True)
    with (
        output.open("xb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zipped,
    ):
        with tarfile.open(fileobj=zipped, mode="w") as archive:
            for name, content in sorted(contents.items()):
                member = tarfile.TarInfo(name)
                member.size, member.mode, member.mtime = len(content), 0o644, 0
                archive.addfile(member, io.BytesIO(content))
    return {
        "ok": True,
        "status": "LOCAL_PATCH_CANDIDATE_NOT_DEPLOYED",
        "sourceSHA": source,
        "sourceHashAlgorithm": "S1R_CAPSULE_SOURCE_V1",
        "baseS1SourceSHA": CANDIDATE,
        "file": archive_relative,
        "sha256": digest(output),
        "bytes": output.stat().st_size,
        "entries": entries,
        "built": False,
        "deployed": False,
        "oldLauncherCompatible": False,
        "remoteExecution": False,
    }


if __name__ == "__main__":
    raise SystemExit(cli(package))
