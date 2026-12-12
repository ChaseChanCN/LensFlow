"""Own-site static publisher. No network, Nginx, DB or global cleanup operations.

The remote driver freezes Plan plus this module's SHA. stage() writes only an
owned private release subdirectory. publish() creates collision-free assets and
atomically replaces only this site's index after private backup. Existing assets
are never overwritten or removed. rollback_index() restores only the saved index
while the current index still exactly matches this release.
"""

import hashlib
import json
import os
import re
import stat
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

SITE_ROOT = Path("/www/wwwroot/lensflow.icu")
RELEASE_PARENT = Path("/opt/lensflow-staging-v3/releases")
SITE_OWNER = 1002
MAX_ARCHIVE = 8 * 1024**2
MAX_PAYLOAD = 8 * 1024**2
SHA = re.compile(r"[a-f0-9]{64}")
ASSET = re.compile(r"assets/[A-Za-z0-9._-]+-[A-Za-z0-9_-]{8}\.(?:m?js|css|webp|png|jpe?g|gif|avif|svg|ico|woff2?|ttf|otf)")


def require(condition, code):
    if not condition:
        raise RuntimeError(code)


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@dataclass(frozen=True)
class Entry:
    path: str
    bytes: int
    sha256: str


@dataclass(frozen=True)
class Plan:
    release_directory: str
    nonce: str
    archive_sha256: str
    archive_bytes: int
    old_index_sha256: str
    old_index_bytes: int
    entries: tuple[Entry, ...]
    root_replace_paths: tuple[str, ...] = ()

    @property
    def release(self):
        return RELEASE_PARENT / self.release_directory

    @property
    def stage(self):
        return self.release / ("web-stage-" + self.nonce)

    @property
    def backup(self):
        return self.release / ("web-backup-" + self.nonce)

    def validate(self):
        require(re.fullmatch(r"cloud-[a-f0-9]{12}-[a-f0-9]{8}", self.release_directory), "WEB_RELEASE_NAMESPACE")
        require(re.fullmatch(r"[a-f0-9]{16}", self.nonce), "WEB_NONCE")
        require(SHA.fullmatch(self.archive_sha256) and SHA.fullmatch(self.old_index_sha256), "WEB_SHA")
        require(type(self.archive_bytes) is int and 0 < self.archive_bytes <= MAX_ARCHIVE
                and type(self.old_index_bytes) is int and 0 < self.old_index_bytes <= 64 * 1024, "WEB_SIZE")
        require(isinstance(self.entries, tuple) and 1 <= len(self.entries) <= 256, "WEB_MANIFEST_SIZE")
        names = []
        for entry in self.entries:
            require(isinstance(entry, Entry) and isinstance(entry.path, str), "WEB_MANIFEST_ENTRY")
            path = PurePosixPath(entry.path)
            require(not path.is_absolute() and ".." not in path.parts and "\\" not in entry.path
                    and ":" not in entry.path and str(path) == entry.path
                    and (entry.path in {"index.html", "favicon.svg"} or ASSET.fullmatch(entry.path)),
                    "WEB_UNAPPROVED_PUBLIC_PATH")
            require(type(entry.bytes) is int and 0 < entry.bytes <= MAX_PAYLOAD
                    and SHA.fullmatch(entry.sha256), "WEB_ENTRY_HASH_OR_SIZE")
            names.append(entry.path)
        require(len(names) == len(set(names)) and names.count("index.html") == 1, "WEB_DUPLICATE_OR_MISSING_INDEX")
        require(sum(entry.bytes for entry in self.entries) <= MAX_PAYLOAD, "WEB_PAYLOAD_BUDGET")
        require(isinstance(self.root_replace_paths, tuple)
                and len(set(self.root_replace_paths)) == len(self.root_replace_paths)
                and set(self.root_replace_paths) <= {"favicon.svg"}
                and set(self.root_replace_paths) <= set(names), "WEB_ROOT_REPLACEMENT_SCOPE")
        return self


def _safe(path, *, directory=False):
    path = Path(path)
    require(path.is_absolute() and path.resolve() == path, "WEB_PATH_SYMLINK_OR_ESCAPE")
    metadata = path.lstat()
    require(not path.is_symlink() and not getattr(metadata, "st_file_attributes", 0) & 0x400,
            "WEB_SYMLINK_OR_REPARSE")
    require(stat.S_ISDIR(metadata.st_mode) if directory else stat.S_ISREG(metadata.st_mode),
            "WEB_NONREGULAR_PATH")
    return metadata


def _same_identity(path, metadata):
    current = _safe(path, directory=True)
    require((current.st_dev, current.st_ino) == (metadata.st_dev, metadata.st_ino), "WEB_DIRECTORY_REPLACED")


def _write_new(path, content, mode, uid, gid):
    parent = _safe(path.parent, directory=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    parent_fd = None
    try:
        if os.open in os.supports_dir_fd:
            parent_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
            require((os.fstat(parent_fd).st_dev, os.fstat(parent_fd).st_ino) == (parent.st_dev, parent.st_ino),
                    "WEB_DIRECTORY_REPLACED")
            descriptor = os.open(path.name, flags, mode, dir_fd=parent_fd)
        else:
            # Windows supports isolated filesystem tests; actual target is POSIX.
            descriptor = os.open(path, flags, mode)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), mode) if hasattr(os, "fchmod") else None
            if hasattr(os, "fchown"):
                os.fchown(stream.fileno(), uid, gid)
        _same_identity(path.parent, parent)
    finally:
        if parent_fd is not None:
            os.close(parent_fd)


def _private_release(plan):
    plan.validate()
    _safe(RELEASE_PARENT, directory=True)
    metadata = _safe(plan.release, directory=True)
    require(metadata.st_uid == 0 and stat.S_IMODE(metadata.st_mode) == 0o700, "WEB_RELEASE_NOT_PRIVATE")
    return metadata


def validate_archive(plan, archive):
    """Return <=8MiB verified bytes without extracting archive metadata/paths."""
    _private_release(plan)
    archive = Path(archive)
    require(archive.parent == plan.release and archive.name == "lensflow-cloud-web.tar", "WEB_ARCHIVE_SCOPE")
    metadata = _safe(archive)
    require(metadata.st_uid == 0 and stat.S_IMODE(metadata.st_mode) == 0o600
            and metadata.st_size == plan.archive_bytes and digest(archive) == plan.archive_sha256,
            "WEB_ARCHIVE_IDENTITY")
    expected = {entry.path: entry for entry in plan.entries}
    content = {}
    with tarfile.open(archive, "r:") as package:
        members = package.getmembers()
        require(len(members) == len(expected) and {m.name for m in members} == set(expected),
                "WEB_ARCHIVE_MEMBER_SET")
        for member in members:
            entry = expected[member.name]
            require(member.isfile() and not member.issym() and not member.islnk()
                    and member.size == entry.bytes, "WEB_ARCHIVE_MEMBER_TYPE_OR_SIZE")
            stream = package.extractfile(member)
            value = stream.read(entry.bytes + 1)
            require(len(value) == entry.bytes and hashlib.sha256(value).hexdigest() == entry.sha256,
                    "WEB_ARCHIVE_MEMBER_SHA")
            content[entry.path] = value
    require(digest(archive) == plan.archive_sha256, "WEB_ARCHIVE_CHANGED")
    return content


def stage(plan, archive):
    content = validate_archive(plan, archive)
    # mkdir without exist_ok deliberately refuses an unknown/stale stage.
    plan.stage.mkdir(mode=0o700)
    for entry in plan.entries:
        target = plan.stage / entry.path
        if target.parent != plan.stage and not target.parent.exists():
            target.parent.mkdir(mode=0o700)
        _write_new(target, content[entry.path], 0o600, 0, 0)
    return {"status": "WEB_STAGED_NOT_PUBLISHED", "file_count": len(content),
            "archive_sha256": plan.archive_sha256, "stage": str(plan.stage)}


def _index(plan, expected_sha, expected_size):
    metadata = _safe(SITE_ROOT, directory=True)
    require(metadata.st_uid == SITE_OWNER and stat.S_IMODE(metadata.st_mode) == 0o755,
            "WEB_SITE_OWNER_OR_MODE_CHANGED")
    index = SITE_ROOT / "index.html"
    index_meta = _safe(index)
    # The earlier preflight measured the directory owner only. A root-uploaded
    # public entry can legitimately remain root-owned inside the www-owned
    # LensFlow directory. Both known owners are preserved; unknown owners stop.
    require(index_meta.st_uid in {0, SITE_OWNER}, "WEB_INDEX_OWNER_UNKNOWN")
    require(index_meta.st_size == expected_size and digest(index) == expected_sha, "WEB_INDEX_CHANGED")
    require(stat.S_IMODE(index_meta.st_mode) & 0o004, "WEB_INDEX_NOT_PUBLICLY_READABLE")
    return index_meta


def _staged(plan):
    _private_release(plan)
    metadata = _safe(plan.stage, directory=True)
    require(metadata.st_uid == 0 and stat.S_IMODE(metadata.st_mode) == 0o700, "WEB_STAGE_NOT_PRIVATE")
    for entry in plan.entries:
        path = plan.stage / entry.path
        current = _safe(path)
        require(current.st_uid == 0 and current.st_size == entry.bytes and digest(path) == entry.sha256,
                "WEB_STAGED_FILE_CHANGED")


def _asset_destinations(plan, *, observe_root_replacements=False):
    replacements = {}
    for entry in plan.entries:
        if entry.path == "index.html":
            continue
        target = SITE_ROOT / entry.path
        if target.parent.exists():
            parent_metadata = _safe(target.parent, directory=True)
            require(stat.S_IMODE(parent_metadata.st_mode) & 0o001,
                    "WEB_ASSET_DIRECTORY_NOT_TRAVERSABLE")
        require(target.parent in {SITE_ROOT, SITE_ROOT / "assets"}, "WEB_ASSET_PARENT")
        if target.exists() or target.is_symlink():
            metadata = _safe(target)
            require(stat.S_IMODE(metadata.st_mode) & 0o004, "WEB_EXISTING_ASSET_NOT_READABLE")
            actual_sha = digest(target)
            if metadata.st_size != entry.bytes or actual_sha != entry.sha256:
                require(observe_root_replacements and entry.path in plan.root_replace_paths,
                        "WEB_EXISTING_ASSET_COLLISION")
                require(metadata.st_uid in {0, SITE_OWNER} and metadata.st_size <= 1024**2
                        and not stat.S_IMODE(metadata.st_mode) & 0o7022,
                        "WEB_ROOT_REPLACEMENT_METADATA")
                replacements[entry.path] = {"path": entry.path, "old_sha256": actual_sha,
                                            "old_bytes": metadata.st_size, "uid": metadata.st_uid,
                                            "gid": metadata.st_gid, "mode": stat.S_IMODE(metadata.st_mode),
                                            "new_sha256": entry.sha256, "new_bytes": entry.bytes}
    return replacements


def _root_file(relative, expected_sha, expected_size, *, expected_uid=None):
    require(relative in {"index.html", "favicon.svg"}, "WEB_ROOT_REPLACEMENT_SCOPE")
    metadata = _safe(SITE_ROOT / relative)
    require(metadata.st_uid in {0, SITE_OWNER}
            and (expected_uid is None or metadata.st_uid == expected_uid) and metadata.st_size == expected_size
            and digest(SITE_ROOT / relative) == expected_sha, "WEB_ROOT_FILE_CHANGED")
    return metadata


def _replace_root_file(plan, relative, content, metadata, current_sha, current_size, suffix):
    require(relative == "index.html" or relative in plan.root_replace_paths, "WEB_ROOT_REPLACEMENT_SCOPE")
    site_meta = _safe(SITE_ROOT, directory=True)
    temporary = SITE_ROOT / (".lensflow-" + relative.replace(".", "-") + "-" + plan.nonce + "-" + suffix + ".tmp")
    _write_new(temporary, content, stat.S_IMODE(metadata.st_mode), metadata.st_uid, metadata.st_gid)
    _root_file(relative, current_sha, current_size, expected_uid=metadata.st_uid)
    _same_identity(SITE_ROOT, site_meta)
    # On POSIX bind the atomic rename to the same already verified site inode.
    if os.name == "posix":
        descriptor = os.open(SITE_ROOT, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
        try:
            require((os.fstat(descriptor).st_dev, os.fstat(descriptor).st_ino)
                    == (site_meta.st_dev, site_meta.st_ino), "WEB_DIRECTORY_REPLACED")
            os.replace(temporary.name, relative, src_dir_fd=descriptor, dst_dir_fd=descriptor)
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    else:
        os.replace(temporary, SITE_ROOT / relative)


def publish(plan):
    """Caller performs backend readiness gate before invoking this one operation."""
    _staged(plan)
    old_meta = _index(plan, plan.old_index_sha256, plan.old_index_bytes)
    root_changes = _asset_destinations(plan, observe_root_replacements=True)
    old_bytes = (SITE_ROOT / "index.html").read_bytes()
    require(hashlib.sha256(old_bytes).hexdigest() == plan.old_index_sha256, "WEB_INDEX_CHANGED")
    plan.backup.mkdir(mode=0o700)
    _write_new(plan.backup / "index.html", old_bytes, 0o600, 0, 0)
    saved = {"old_index_sha256": plan.old_index_sha256, "old_index_bytes": plan.old_index_bytes,
             "uid": old_meta.st_uid, "gid": old_meta.st_gid, "mode": stat.S_IMODE(old_meta.st_mode),
             "new_index_sha256": next(entry.sha256 for entry in plan.entries if entry.path == "index.html"),
             "root_replacements": list(root_changes.values())}
    for path, observation in root_changes.items():
        backup_bytes = (SITE_ROOT / path).read_bytes()
        require(len(backup_bytes) == observation["old_bytes"] and sha_bytes(backup_bytes) == observation["old_sha256"],
                "WEB_ROOT_FILE_CHANGED")
        _write_new(plan.backup / path, backup_bytes, 0o600, 0, 0)
    _write_new(plan.backup / "receipt.json", json.dumps(saved, sort_keys=True).encode(), 0o600, 0, 0)
    created, reused, replaced = [], [], []
    for entry in plan.entries:
        if entry.path == "index.html":
            continue
        target = SITE_ROOT / entry.path
        if target.exists():
            if entry.path in root_changes:
                observation = root_changes[entry.path]
                current = _root_file(entry.path, observation["old_sha256"], observation["old_bytes"])
                require((current.st_uid, current.st_gid, stat.S_IMODE(current.st_mode))
                        == (observation["uid"], observation["gid"], observation["mode"]),
                        "WEB_ROOT_FILE_CHANGED")
                _replace_root_file(plan, entry.path, (plan.stage / entry.path).read_bytes(), current,
                                   observation["old_sha256"], observation["old_bytes"], "publish")
                replaced.append(entry.path)
                continue
            # Recheck immediately: existence alone never means this is our file.
            require(_safe(target).st_size == entry.bytes and digest(target) == entry.sha256,
                    "WEB_EXISTING_ASSET_COLLISION")
            reused.append(entry.path)
            continue
        if target.parent != SITE_ROOT and not target.parent.exists():
            target.parent.mkdir(mode=0o755)
            if hasattr(os, "chown"):
                os.chown(target.parent, old_meta.st_uid, old_meta.st_gid)
        _write_new(target, (plan.stage / entry.path).read_bytes(), 0o644, old_meta.st_uid, old_meta.st_gid)
        require(digest(target) == entry.sha256, "WEB_INSTALLED_ASSET_SHA")
        created.append(entry.path)
    _asset_destinations(plan)
    entry = next(entry for entry in plan.entries if entry.path == "index.html")
    _replace_root_file(plan, "index.html", (plan.stage / "index.html").read_bytes(), old_meta,
                       plan.old_index_sha256, plan.old_index_bytes, "publish")
    _index(plan, entry.sha256, entry.bytes)
    return {"status": "WEB_INDEX_PUBLISHED", "new_index_sha256": entry.sha256,
            "old_index_backup": str(plan.backup / "index.html"), "created_assets": created,
            "reused_assets": reused, "replaced_root_files": replaced,
            "root_replacement_observations": list(root_changes.values()), "old_assets_deleted": False}


def sha_bytes(value):
    return hashlib.sha256(value).hexdigest()


def _read_backup_receipt(plan):
    metadata = _safe(plan.backup, directory=True)
    require(metadata.st_uid == 0 and stat.S_IMODE(metadata.st_mode) == 0o700, "WEB_BACKUP_NOT_PRIVATE")
    receipt_path = plan.backup / "receipt.json"
    receipt_meta = _safe(receipt_path)
    require(receipt_meta.st_uid == 0 and stat.S_IMODE(receipt_meta.st_mode) == 0o600
            and receipt_meta.st_size <= 4096, "WEB_BACKUP_RECEIPT_CHANGED")
    receipt = json.loads(receipt_path.read_bytes())
    require(isinstance(receipt, dict) and isinstance(receipt.get("root_replacements"), list),
            "WEB_BACKUP_RECEIPT_CHANGED")
    entries = {entry.path: entry for entry in plan.entries}
    seen = set()
    for row in receipt["root_replacements"]:
        require(isinstance(row, dict) and set(row) == {"path", "old_sha256", "old_bytes", "uid", "gid", "mode", "new_sha256", "new_bytes"},
                "WEB_BACKUP_RECEIPT_CHANGED")
        path = row["path"]
        require(path in plan.root_replace_paths and path not in seen and SHA.fullmatch(row["old_sha256"])
                and type(row["uid"]) is int and row["uid"] in {0, SITE_OWNER}
                and type(row["gid"]) is int and row["gid"] >= 0
                and type(row["mode"]) is int and 0 <= row["mode"] <= 0o777
                and not row["mode"] & 0o022 and type(row["old_bytes"]) is int
                and 0 <= row["old_bytes"] <= 1024**2
                and row["new_sha256"] == entries[path].sha256 and row["new_bytes"] == entries[path].bytes,
                "WEB_BACKUP_RECEIPT_CHANGED")
        seen.add(path)
    return receipt


def rollback_root_files(plan):
    """Optional favicon-only restore; useful after failure before index commit.

    Already-old bytes are left alone. An unrelated current favicon is refused.
    No index, asset, DB or Nginx operation is performed here.
    """
    plan.validate()
    _private_release(plan)
    receipt = _read_backup_receipt(plan)
    restored = []
    for row in receipt["root_replacements"]:
        backup = plan.backup / row["path"]
        metadata = _safe(backup)
        require(metadata.st_uid == 0 and stat.S_IMODE(metadata.st_mode) == 0o600
                and metadata.st_size == row["old_bytes"] and digest(backup) == row["old_sha256"],
                "WEB_BACKUP_CHANGED")
        current_path = SITE_ROOT / row["path"]
        current = _safe(current_path)
        require(current.st_uid == row["uid"] and current.st_gid == row["gid"]
                and stat.S_IMODE(current.st_mode) == row["mode"], "WEB_ROOT_FILE_CHANGED")
        if current.st_size == row["old_bytes"] and digest(current_path) == row["old_sha256"]:
            continue
        _root_file(row["path"], row["new_sha256"], row["new_bytes"])
        _replace_root_file(plan, row["path"], backup.read_bytes(), current,
                           row["new_sha256"], row["new_bytes"], "rollback")
        restored.append(row["path"])
    return {"status": "WEB_ROOT_FILES_RESTORED", "restored": restored,
            "index_changed": False, "database_changed": False}


def rollback_index(plan):
    """No database rollback. Refuses a current index changed by anyone else."""
    plan.validate()
    _private_release(plan)
    metadata = _safe(plan.backup, directory=True)
    require(metadata.st_uid == 0 and stat.S_IMODE(metadata.st_mode) == 0o700, "WEB_BACKUP_NOT_PRIVATE")
    backup = plan.backup / "index.html"
    metadata = _safe(backup)
    require(metadata.st_uid == 0 and stat.S_IMODE(metadata.st_mode) == 0o600
            and metadata.st_size == plan.old_index_bytes and digest(backup) == plan.old_index_sha256,
            "WEB_BACKUP_CHANGED")
    receipt = _read_backup_receipt(plan)
    entry = next(entry for entry in plan.entries if entry.path == "index.html")
    current = _index(plan, entry.sha256, entry.bytes)
    require(receipt == {"old_index_sha256": plan.old_index_sha256, "old_index_bytes": plan.old_index_bytes,
                        "uid": current.st_uid, "gid": current.st_gid, "mode": stat.S_IMODE(current.st_mode),
                        "new_index_sha256": entry.sha256, "root_replacements": receipt["root_replacements"]},
            "WEB_BACKUP_RECEIPT_CHANGED")
    _replace_root_file(plan, "index.html", backup.read_bytes(), current, entry.sha256, entry.bytes, "rollback")
    _index(plan, plan.old_index_sha256, plan.old_index_bytes)
    return {"status": "WEB_OLD_INDEX_RESTORED", "sha256": plan.old_index_sha256,
            "assets_deleted": False, "database_changed": False}
