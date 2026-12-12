"""User-authorized PyPI-only wheel supplement; preserve all 49 frozen versions.

No pip config, credentials, source distributions, installation or compilation.
"""

import argparse
import hashlib
import json
import re
import shutil
import ssl
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name, parse_wheel_filename
from packaging.version import Version

from .common import ROOT, Refused, canonical, file_sha, load, write_new
from .dependency_audit import audit, closure, target_tags, wheel_metadata

ALLOWED = {"pypi.org", "files.pythonhosted.org"}


def trusted_url(value):
    u = urlparse(value)
    if (
        u.scheme != "https"
        or u.hostname not in ALLOWED
        or u.username
        or u.password
        or u.port not in {None, 443}
        or u.fragment
        or u.query
    ):
        raise Refused("UNAPPROVED_PYPI_SOURCE")
    return value


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        trusted_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def opener():
    # Ignore proxy environment and credentials; HTTPS/TLS verification stays enabled.
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        Redirect(),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()),
    )


def choose(data, requirement):
    req = Requirement(requirement)
    supported = target_tags()
    candidates = []
    for version, files in data.get("releases", {}).items():
        try:
            v = Version(version)
        except ValueError:
            continue
        if v.is_prerelease or v.is_devrelease or not req.specifier.contains(v):
            continue
        for item in files:
            if item.get("yanked") or item.get("packagetype") != "bdist_wheel":
                continue
            filename = item.get("filename", "")
            try:
                name, actual_version, _, tags = parse_wheel_filename(filename)
            except ValueError:
                continue
            if (
                name != canonicalize_name(req.name)
                or actual_version != v
                or not tags & supported
                or not SpecifierSet(item.get("requires_python") or "").contains(
                    "3.12.0"
                )
            ):
                continue
            trusted_url(item["url"])
            if (
                not re.fullmatch(
                    r"[0-9a-f]{64}", item.get("digests", {}).get("sha256", "")
                )
                or type(item.get("size")) is not int
                or not 0 < item["size"] <= 64 * 1048576
            ):
                raise Refused("PYPI_FILE_METADATA_INVALID")
            candidates.append((v, filename, item))
    if not candidates:
        raise Refused("NO_COMPATIBLE_BINARY_WHEEL")
    return max(candidates, key=lambda row: (row[0], row[1]))[2]


def fetch_json(http, name):
    with http.open(
        trusted_url(f"https://pypi.org/pypi/{name}/json"), timeout=30
    ) as response:
        data = response.read(16 * 1048576 + 1)
    if len(data) > 16 * 1048576:
        raise Refused("PYPI_METADATA_BUDGET")
    return json.loads(data)


def owned_folder(root, relative):
    if not relative.startswith(".cache/staging-build/") or not re.fullmatch(
        r"\.cache/staging-build/[a-z0-9-]+", relative
    ):
        raise Refused("SUPPLEMENT_CACHE_SCOPE")
    current = root
    for part in Path(relative).parts:
        current /= part
        if current.is_symlink() or getattr(current, "is_junction", lambda: False)():
            raise Refused("CACHE_LINK_REFUSED")
    if not current.resolve().is_relative_to(root.resolve()):
        raise Refused("CACHE_ESCAPED_ROOT")
    return current


def prepare(relative):
    previous = audit()
    if previous["closure"]["versionConflicts"]:
        raise Refused("FROZEN_VERSION_CONFLICT_NO_UPGRADE")
    if shutil.disk_usage(ROOT).free < 512 * 1048576:
        raise Refused("SUPPLEMENT_DISK_BUDGET")
    directory = owned_folder(ROOT, relative)
    directory.mkdir(parents=True, exist_ok=False)
    write_new(
        directory / "owner.json",
        {"purpose": "S1-BUILD_USER_APPROVED_PYPI_WHEELS", "root": relative},
    )
    packages = {w["name"]: w for w in previous["wheels"]}
    pending = previous["closure"]["missing"]
    records = []
    http = opener()
    while pending:
        if len(records) >= 12:
            raise Refused("SUPPLEMENT_PACKAGE_BUDGET")
        missing = pending[0]
        name = missing["name"]
        constraints = [
            Requirement(m["requirement"]).specifier
            for m in pending
            if m["name"] == name
        ]
        requirement = name + ",".join(str(s) for s in constraints)
        item = choose(fetch_json(http, name), requirement)
        filename = item["filename"]
        if filename != Path(filename).name or "/" in filename or "\\" in filename:
            raise Refused("WHEEL_FILENAME_UNSAFE")
        target = directory / filename
        checksum, count = hashlib.sha256(), 0
        with (
            http.open(trusted_url(item["url"]), timeout=45) as response,
            target.open("xb") as stream,
        ):
            for chunk in iter(lambda: response.read(1048576), b""):
                count += len(chunk)
                if count > item["size"]:
                    raise Refused("WHEEL_DOWNLOAD_SIZE_MISMATCH")
                checksum.update(chunk)
                stream.write(chunk)
        if count != item["size"] or checksum.hexdigest() != item["digests"]["sha256"]:
            raise Refused("WHEEL_DOWNLOAD_HASH_MISMATCH")
        meta = wheel_metadata(target)
        if meta["name"] in packages:
            raise Refused("FROZEN_WHEEL_REPLACEMENT_REFUSED")
        packages[meta["name"]] = meta
        records.append(
            {
                **meta,
                "file": filename,
                "cacheFile": target.relative_to(ROOT).as_posix(),
                "bytes": count,
                "sha256": checksum.hexdigest(),
                "sourceURL": item["url"],
                "pypiMetadataURL": f"https://pypi.org/pypi/{name}/json",
            }
        )
        result = closure(packages, previous["projectRuntimeRequirements"])
        if result["versionConflicts"]:
            raise Refused("FROZEN_VERSION_CONFLICT_NO_UPGRADE")
        pending = result["missing"]
    manifest = {
        "format": "S1_BUILD_WHEEL_SUPPLEMENT_V1",
        "frozenBaseCount": 49,
        "frozenVersionsChanged": False,
        "wheels": records,
        "closure": result,
    }
    write_new(directory / "supplement.json", manifest)
    config = ROOT / "deploy/staging-v2/build"
    config.mkdir(exist_ok=False)
    versions = {w["name"]: w for w in previous["wheels"] + records}
    pins = []
    for name, item in sorted(versions.items()):
        pins.append(f"{name}=={item['version']} --hash=sha256:{item['sha256']}")
    with (config / "requirements.lock").open(
        "x", encoding="utf-8", newline="\n"
    ) as stream:
        stream.write("\n".join(pins) + "\n")
    write_new(config / "wheel-supplement.json", manifest)
    original = ROOT / "deploy/staging-v2/Dockerfile"
    frozen = load(ROOT / "deploy/staging-v2/manifests/source.json")
    expected = next(
        f["sha256"]
        for f in frozen["files"]
        if f["path"] == "deploy/staging-v2/Dockerfile"
    )
    if file_sha(original) != expected:
        raise Refused("FROZEN_DOCKERFILE_DRIFT")
    recipe = original.read_text()
    old = "COPY deploy/staging-v2/requirements.lock"
    if recipe.count(old) != 1:
        raise Refused("RECIPE_LOCK_COPY_NOT_UNIQUE")
    with (config / "Dockerfile").open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(
            recipe.replace(
                old, "COPY deploy/staging-v2/build/requirements.lock"
            ).replace(
                "pip install --no-cache-dir", "pip install --no-compile --no-cache-dir"
            )
        )
    return {
        "status": "SUPPLEMENT_PREPARED",
        "newWheels": len(records),
        "totalWheels": len(versions),
        "closure": result,
        "originalVersionsChanged": False,
        "config": "deploy/staging-v2/build",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", required=True)
    args = p.parse_args()
    try:
        result = prepare(args.cache)
        write_new(ROOT / "docs/staging-build/evidence/supplement-download.json", result)
        print(canonical(result).decode(), end="")
        return 0
    except Exception as exc:  # noqa: BLE001 -- raw network exceptions may contain credentials
        reason = (
            str(exc) if isinstance(exc, Refused) else "OFFICIAL_PYPI_DOWNLOAD_FAILED"
        )
        print(
            canonical(
                {"status": "BUILD_BLOCKED_DEPENDENCIES", "reason": reason}
            ).decode()
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
