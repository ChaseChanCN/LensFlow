"""Freeze the existing production Web build; never build, publish or read .env.

Only index.html's application dependency closure and referenced public copies
are released. Public source/debug/reference files remain untouched in the repo.
"""

import hashlib
import json
import os
import posixpath
import re
import stat
import tarfile
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
PRIVATE_EXTENSIONS = {
    ".key",
    ".pem",
    ".pfx",
    ".p12",
    ".sqlite",
    ".sqlite3",
    ".db",
    ".dpapi",
}
DEBUG_NAMES = {
    "phase6-verification.html",
    "phase7-verification.html",
    "design-system.html",
    "effects-preview.html",
}
STATIC_EXTENSIONS = (
    r"(?:m?js|css|webp|png|jpe?g|gif|avif|svg|ico|woff2?|ttf|otf|bin|json|html)"
)
STRING_REFERENCE = re.compile(
    r"""["'`]((?:/assets/|assets/|\./|\.\./|/)[^"'`\s<>]*\."""
    + STATIC_EXTENSIONS
    + r"""(?:[?#][^"'`\s<>]*)?)["'`]"""
)


def require(condition, code):
    if not condition:
        raise RuntimeError(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_entry(path, boundary):
    metadata = path.lstat()
    reparse = getattr(metadata, "st_file_attributes", 0) & 0x400
    require(not path.is_symlink() and not reparse, "SYMLINK_OR_REPARSE_POINT_FORBIDDEN")
    require(path.resolve().is_relative_to(boundary.resolve()), "FILE_BOUNDARY_ESCAPE")
    require(
        stat.S_ISREG(metadata.st_mode) or stat.S_ISDIR(metadata.st_mode),
        "NONREGULAR_FILE_FORBIDDEN",
    )
    return metadata


def private_name(path):
    name = path.name.casefold()
    return (
        name.startswith(".env")
        or path.suffix.casefold() in PRIVATE_EXTENSIONS
        or name in {"id_rsa", "id_ed25519", "credentials", "credentials.json"}
    )


def scan_tree(root):
    require(root.is_dir(), "REQUIRED_DIRECTORY_MISSING")
    safe_entry(root, root)
    files = []
    for directory, dirs, names in os.walk(root, followlinks=False):
        for name in sorted(dirs + names):
            path = Path(directory) / name
            metadata = safe_entry(path, root)
            require(not private_name(path), "PRIVATE_FILE_FORBIDDEN")
            if stat.S_ISREG(metadata.st_mode):
                files.append(path)
    return sorted(files)


def rows(paths, boundary):
    result = []
    for path in sorted(paths):
        before = safe_entry(path, boundary)
        digest = sha(path)
        after = safe_entry(path, boundary)
        require(
            (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns),
            "FILE_CHANGED_DURING_SNAPSHOT",
        )
        result.append(
            {
                "path": path.relative_to(boundary).as_posix(),
                "sha256": digest,
                "bytes": after.st_size,
            }
        )
    return result


def source_snapshot(frontend):
    safe_entry(frontend, frontend)
    paths = scan_tree(frontend / "src") + scan_tree(frontend / "public")
    for required in ("package.json", "index.html", "vite.config.ts", "tsconfig.json"):
        require((frontend / required).is_file(), "REQUIRED_BUILD_INPUT_MISSING")
    patterns = (
        "package*.json",
        "*-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "bun.lock*",
        "vite*.ts",
        "vite*.js",
        "vite*.mjs",
        "vite*.cjs",
        "tsconfig*.json",
    )
    config = {path for pattern in patterns for path in frontend.glob(pattern)}
    config.add(frontend / "index.html")
    require(
        any(
            path.name
            in {
                "package-lock.json",
                "pnpm-lock.yaml",
                "yarn.lock",
                "bun.lock",
                "bun.lockb",
            }
            for path in config
        ),
        "LOCKFILE_REQUIRED",
    )
    for path in config:
        safe_entry(path, frontend)
        require(not private_name(path), "PRIVATE_FILE_FORBIDDEN")
    return rows(set(paths) | config, frontend)


class EntryParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag in {"script", "img", "source", "iframe"} and attrs.get("src"):
            self.refs.append(attrs["src"])
        if tag == "link" and attrs.get("href"):
            self.refs.append(attrs["href"])


def local_reference(value, owner):
    require("\\" not in value and "\x00" not in value, "ASSET_REFERENCE_INVALID")
    parsed = urlsplit(value)
    if parsed.scheme == "data":
        return None
    require(
        not parsed.scheme and not parsed.netloc, "EXTERNAL_STATIC_DEPENDENCY_FORBIDDEN"
    )
    path = unquote(parsed.path)
    require("\\" not in path and "\x00" not in path, "ASSET_REFERENCE_INVALID")
    # Vite's __vite__mapDeps emits base-relative `assets/...` strings inside
    # JS chunks. Module `./chunk.js` references remain owner-relative.
    normalized = posixpath.normpath(
        path.lstrip("/")
        if path.startswith(("/", "assets/"))
        else posixpath.join(posixpath.dirname(owner), path)
    )
    require(
        normalized not in {"", ".", ".."} and not normalized.startswith("../"),
        "ASSET_REFERENCE_ESCAPE",
    )
    return normalized


def references(path, relative):
    if path.suffix not in {".html", ".css", ".js", ".mjs"}:
        return set()
    require(path.stat().st_size <= 8 * 1024**2, "TEXT_ASSET_SIZE_BUDGET")
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".html":
        parser = EntryParser()
        parser.feed(text)
        values = parser.refs
    else:
        values = STRING_REFERENCE.findall(text)
        if path.suffix == ".css":
            values += [
                item.strip().strip("\"'")
                for item in re.findall(r"url\(([^)]+)\)", text)
            ]
    return {
        ref for value in values if (ref := local_reference(value, relative)) is not None
    }


def release_files(frontend, dist_rows):
    dist = frontend / "dist"
    available = {row["path"]: row for row in dist_rows}
    require("index.html" in available, "BUILT_INDEX_MISSING")
    public = {
        path.relative_to(frontend / "public").as_posix(): path
        for path in scan_tree(frontend / "public")
    }
    for name, item in available.items():
        if name == "index.html":
            continue
        require(name.startswith("assets/") or name in public, "UNEXPECTED_DIST_FILE")
        if name in public:
            require(item["sha256"] == sha(public[name]), "PUBLIC_COPY_MISMATCH")
    pending, included = ["index.html"], set()
    while pending:
        name = pending.pop()
        if name in included:
            continue
        require(name in available, "REFERENCED_ASSET_MISSING")
        require(
            Path(name).name not in DEBUG_NAMES and not name.endswith(".map"),
            "APPLICATION_REFERENCES_DEBUG_ENTRY",
        )
        included.add(name)
        pending.extend(references(dist / name, name) - included)
    unreachable = set(available) - included
    require(
        not any(
            name.startswith("assets/") and name not in public for name in unreachable
        ),
        "UNREACHABLE_BUNDLE_ASSET_POLLUTION",
    )
    excluded = [
        {
            "path": name,
            "reason": "debug-entry"
            if Path(name).name in DEBUG_NAMES
            else "unreferenced-public-copy",
        }
        for name in sorted(unreachable)
    ]
    return [available[name] for name in sorted(included)], excluded


def verify_archive(archive, outputs):
    with tarfile.open(archive, "r:") as package:
        members = package.getmembers()
        require(
            [member.name for member in members] == [item["path"] for item in outputs],
            "ARCHIVE_MEMBER_LIST_MISMATCH",
        )
        for member, item in zip(members, outputs, strict=True):
            require(
                member.isfile()
                and not member.issym()
                and not member.islnk()
                and member.size == item["bytes"],
                "ARCHIVE_MEMBER_TYPE_OR_SIZE_INVALID",
            )
            with package.extractfile(member) as stream:
                require(
                    hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"],
                    "ARCHIVE_MEMBER_HASH_MISMATCH",
                )


def package_web(frontend, output_root, *, require_build_freshness=True):
    frontend, output_root = Path(frontend).absolute(), Path(output_root).absolute()
    source = source_snapshot(frontend)
    identity = hashlib.sha256(canonical(source)).hexdigest()
    dist = frontend / "dist"
    before_dist = rows(scan_tree(dist), dist)
    outputs, excluded = release_files(frontend, before_dist)
    if require_build_freshness:
        require(
            all(
                (frontend / row["path"]).stat().st_mtime_ns
                <= (dist / "index.html").stat().st_mtime_ns
                for row in source
            ),
            "SOURCE_NEWER_THAN_PREBUILT_DIST_REBUILD_REQUIRED",
        )
    require(source_snapshot(frontend) == source, "SOURCE_CHANGED_DURING_PACKAGING")
    require(rows(scan_tree(dist), dist) == before_dist, "DIST_CHANGED_DURING_PACKAGING")
    output_root.mkdir(parents=True, exist_ok=True)
    safe_entry(output_root, output_root)
    folder = output_root / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + identity[:12]
    )
    folder.mkdir(exist_ok=False)
    archive = folder / "lensflow-cloud-web.tar"
    # A failure leaves its candidate for review and never writes a success receipt.
    with tarfile.open(archive, "x:", format=tarfile.PAX_FORMAT) as package:
        for row in outputs:
            info = tarfile.TarInfo(row["path"])
            info.size, info.mode = row["bytes"], 0o644
            with (dist / row["path"]).open("rb") as stream:
                package.addfile(info, stream)
    verify_archive(archive, outputs)
    require(source_snapshot(frontend) == source, "SOURCE_CHANGED_DURING_PACKAGING")
    require(rows(scan_tree(dist), dist) == before_dist, "DIST_CHANGED_DURING_PACKAGING")
    report = {
        "schemaVersion": 1,
        "status": "WEB_PACKAGE_VERIFIED_NOT_PUBLISHED",
        "createdAt": datetime.now(UTC).isoformat(),
        "sourceSHA256": identity,
        "archiveSHA256": sha(archive),
        "archiveBytes": archive.stat().st_size,
        "payloadBytes": sum(row["bytes"] for row in outputs),
        "sourceFiles": source,
        "distFiles": before_dist,
        "outputs": outputs,
        "excluded": excluded,
        "sourceStableBeforeAndAfterArchive": True,
        "prebuiltSourceFreshnessChecked": require_build_freshness,
        "buildExecuted": False,
        "published": False,
        "remoteUsed": False,
    }
    with (folder / "release.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=True)
        stream.write("\n")
    return folder, report


def main():
    try:
        folder, report = package_web(
            ROOT / "frontend", ROOT / "artifacts/cloud-release/web"
        )
        print(
            json.dumps(
                {
                    key: report[key]
                    for key in (
                        "status",
                        "sourceSHA256",
                        "archiveSHA256",
                        "archiveBytes",
                        "payloadBytes",
                    )
                },
                ensure_ascii=True,
            )
        )
        print(str(folder))
        return 0
    except (RuntimeError, OSError, ValueError) as error:
        reason = str(error) if type(error) is RuntimeError else type(error).__name__
        print(
            json.dumps(
                {"status": "WEB_PACKAGE_REFUSED_NOT_PUBLISHED", "reason": reason}
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
