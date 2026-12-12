"""Filesystem-only publishing tests. Never uses a real site or remote engine."""

import hashlib
import importlib.util
import io
import json
import os
import stat
import sys
import tarfile
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "deploy/cloud-release/web_publish.py"
spec = importlib.util.spec_from_file_location("lf_web_publish_tests", SOURCE)
web = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = web
spec.loader.exec_module(web)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def archive_bytes(content, *, symbolic=False, extra=False):
    memory = io.BytesIO()
    with tarfile.open(fileobj=memory, mode="w:") as package:
        for name, data in content.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            if symbolic and name.startswith("assets/"):
                member.type = tarfile.SYMTYPE
                member.linkname = "../../other-project/file"
                member.size = 0
            package.addfile(member, None if member.issym() else io.BytesIO(data))
        if extra:
            member = tarfile.TarInfo(".env")
            member.size = 6
            package.addfile(member, io.BytesIO(b"secret"))
    return memory.getvalue()


@pytest.fixture
def site(tmp_path, monkeypatch):
    root = tmp_path / "www" / "lensflow.icu"
    root.mkdir(parents=True)
    root.chmod(0o755)
    old = b"<!doctype html><title>Existing LensFlow</title>"
    (root / "index.html").write_bytes(old)
    (root / "index.html").chmod(0o755)
    (root / "assets").mkdir()
    (root / "assets" / "old-12345678.js").write_bytes(b"existing-unchanged")
    other = tmp_path / "www" / "other-project"
    other.mkdir()
    (other / "index.html").write_bytes(b"protected-other-project")
    release_parent = tmp_path / "releases"
    release_parent.mkdir()
    release = release_parent / "cloud-123456789abc-12345678"
    release.mkdir(mode=0o700)
    monkeypatch.setattr(web, "SITE_ROOT", root)
    monkeypatch.setattr(web, "RELEASE_PARENT", release_parent)
    monkeypatch.setattr(web, "SITE_OWNER", root.stat().st_uid)

    if os.name == "nt":
        # NTFS does not expose POSIX owner/mode bits. Preserve real regular-file,
        # boundary/reparse checks while adapting only POSIX metadata assertions.
        original = web._safe

        def portable_metadata(path, *, directory=False):
            value = original(path, directory=directory)
            path = Path(path)
            private = path == release or release in path.parents
            permissions = 0o700 if private and directory else 0o600 if private else 0o755 if directory or path.name == "index.html" else 0o644
            return SimpleNamespace(st_mode=stat.S_IFMT(value.st_mode) | permissions,
                                   st_uid=0, st_gid=0, st_size=value.st_size,
                                   st_dev=value.st_dev, st_ino=value.st_ino)

        monkeypatch.setattr(web, "_safe", portable_metadata)
        monkeypatch.setattr(web, "SITE_OWNER", 0)

    content = {"index.html": b'<!doctype html><script src="/assets/app-Abcd1234.js"></script>',
               "assets/app-Abcd1234.js": b"console.info('new-build')", "favicon.svg": b"<svg></svg>"}
    data = archive_bytes(content)
    archive = release / "lensflow-cloud-web.tar"
    archive.write_bytes(data)
    archive.chmod(0o600)
    plan = web.Plan(release.name, "a" * 16, sha(data), len(data), sha(old), len(old),
                    tuple(web.Entry(name, len(value), sha(value)) for name, value in content.items()))
    return SimpleNamespace(root=root, release=release, other=other, archive=archive, plan=plan,
                           old=old, content=content)


def test_stage_never_publishes_or_changes_any_site(site):
    result = web.stage(site.plan, site.archive)
    assert result["status"] == "WEB_STAGED_NOT_PUBLISHED"
    assert (site.root / "index.html").read_bytes() == site.old
    assert not (site.root / "assets/app-Abcd1234.js").exists()
    assert (site.plan.stage / "index.html").read_bytes() == site.content["index.html"]
    with pytest.raises(FileExistsError):
        web.stage(site.plan, site.archive)


@pytest.mark.parametrize("index_uid,allowed", [(0, True), (1002, True), (1003, False)])
def test_directory_owner_does_not_imply_public_entry_owner(site, monkeypatch, index_uid, allowed):
    original = web._safe
    monkeypatch.setattr(web, "SITE_OWNER", 1002)
    def metadata(path, *, directory=False):
        value = original(path, directory=directory)
        owner = 1002 if Path(path) == site.root else index_uid
        return SimpleNamespace(st_mode=value.st_mode, st_uid=owner, st_gid=0, st_size=value.st_size,
                               st_dev=value.st_dev, st_ino=value.st_ino)
    monkeypatch.setattr(web, "_safe", metadata)
    if allowed:
        assert web._index(site.plan, sha(site.old), len(site.old)).st_uid == index_uid
    else:
        with pytest.raises(RuntimeError, match="WEB_INDEX_OWNER_UNKNOWN"):
            web._index(site.plan, sha(site.old), len(site.old))
    assert (site.root / "index.html").read_bytes() == site.old


@pytest.mark.parametrize("unreadable", ["directory", "asset"])
def test_unreadable_existing_public_assets_refused_before_index_publish(site, monkeypatch, unreadable):
    web.stage(site.plan, site.archive)
    target = site.root / "assets/app-Abcd1234.js"
    target.write_bytes(site.content["assets/app-Abcd1234.js"])
    original = web._safe
    blocked = site.root / "assets" if unreadable == "directory" else target
    def unreadable_metadata(path, *, directory=False):
        metadata = original(path, directory=directory)
        if Path(path) == blocked:
            return SimpleNamespace(st_mode=stat.S_IFMT(metadata.st_mode) | (0o700 if directory else 0o600),
                                   st_uid=metadata.st_uid, st_gid=metadata.st_gid, st_size=metadata.st_size,
                                   st_dev=metadata.st_dev, st_ino=metadata.st_ino)
        return metadata
    monkeypatch.setattr(web, "_safe", unreadable_metadata)
    with pytest.raises(RuntimeError, match="NOT_TRAVERSABLE|NOT_READABLE"):
        web.publish(site.plan)
    assert (site.root / "index.html").read_bytes() == site.old
    assert not site.plan.backup.exists()


def test_publish_only_own_index_and_new_assets_keeps_old_assets_other_project(site):
    web.stage(site.plan, site.archive)
    result = web.publish(site.plan)
    assert result["status"] == "WEB_INDEX_PUBLISHED" and result["old_assets_deleted"] is False
    assert (site.root / "index.html").read_bytes() == site.content["index.html"]
    assert (site.plan.backup / "index.html").read_bytes() == site.old
    assert (site.root / "assets/old-12345678.js").read_bytes() == b"existing-unchanged"
    assert (site.other / "index.html").read_bytes() == b"protected-other-project"
    assert (site.root / "assets/app-Abcd1234.js").read_bytes() == site.content["assets/app-Abcd1234.js"]


def test_identical_assets_reused_without_overwrite(site):
    destination = site.root / "assets/app-Abcd1234.js"
    destination.write_bytes(site.content["assets/app-Abcd1234.js"])
    before = destination.stat().st_mtime_ns
    web.stage(site.plan, site.archive)
    result = web.publish(site.plan)
    assert "assets/app-Abcd1234.js" in result["reused_assets"]
    assert destination.stat().st_mtime_ns == before


@pytest.mark.parametrize("collision", ["assets/app-Abcd1234.js", "favicon.svg"])
def test_unknown_collision_stops_before_backup_or_public_writes(site, collision):
    destination = site.root / collision
    destination.write_bytes(b"unknown-resource")
    web.stage(site.plan, site.archive)
    with pytest.raises(RuntimeError, match="WEB_EXISTING_ASSET_COLLISION"):
        web.publish(site.plan)
    assert destination.read_bytes() == b"unknown-resource"
    assert not site.plan.backup.exists()
    assert (site.root / "index.html").read_bytes() == site.old


def test_explicit_favicon_replacement_observes_and_backs_up_exact_old_bytes(site):
    old = b"<svg>previous-site-favicon</svg>"
    (site.root / "favicon.svg").write_bytes(old)
    plan = replace(site.plan, root_replace_paths=("favicon.svg",))
    web.stage(plan, site.archive)
    result = web.publish(plan)
    assert result["replaced_root_files"] == ["favicon.svg"]
    observation = result["root_replacement_observations"][0]
    assert observation["old_sha256"] == sha(old) and observation["old_bytes"] == len(old)
    assert (plan.backup / "favicon.svg").read_bytes() == old
    assert (site.root / "favicon.svg").read_bytes() == site.content["favicon.svg"]
    assert (site.root / "assets/old-12345678.js").read_bytes() == b"existing-unchanged"
    web.rollback_index(plan)
    assert web.rollback_root_files(plan)["restored"] == ["favicon.svg"]
    assert (site.root / "favicon.svg").read_bytes() == old
    assert (site.root / "index.html").read_bytes() == site.old


def test_explicit_favicon_permission_does_not_allow_asset_collision(site):
    (site.root / "favicon.svg").write_bytes(b"old-favicon")
    (site.root / "assets/app-Abcd1234.js").write_bytes(b"unknown-script")
    plan = replace(site.plan, root_replace_paths=("favicon.svg",))
    web.stage(plan, site.archive)
    with pytest.raises(RuntimeError, match="WEB_EXISTING_ASSET_COLLISION"):
        web.publish(plan)
    assert (site.root / "favicon.svg").read_bytes() == b"old-favicon"
    assert not plan.backup.exists()


def test_root_owned_favicon_and_index_restore_under_site_owned_directory(site, monkeypatch):
    original = web._safe
    monkeypatch.setattr(web, "SITE_OWNER", 1002)

    def metadata(path, *, directory=False):
        value = original(path, directory=directory)
        return SimpleNamespace(st_mode=value.st_mode, st_uid=1002 if Path(path) == site.root else 0,
                               st_gid=0, st_size=value.st_size, st_dev=value.st_dev, st_ino=value.st_ino)

    monkeypatch.setattr(web, "_safe", metadata)
    old = b"root-owned-original-favicon"
    (site.root / "favicon.svg").write_bytes(old)
    plan = replace(site.plan, root_replace_paths=("favicon.svg",))
    web.stage(plan, site.archive)
    web.publish(plan)
    receipt = web._read_backup_receipt(plan)
    assert receipt["uid"] == receipt["root_replacements"][0]["uid"] == 0
    assert web.rollback_index(plan)["status"] == "WEB_OLD_INDEX_RESTORED"
    assert web.rollback_root_files(plan)["restored"] == ["favicon.svg"]
    assert (site.root / "index.html").read_bytes() == site.old
    assert (site.root / "favicon.svg").read_bytes() == old


def test_favicon_can_restore_after_failure_before_index_commit(site, monkeypatch):
    old = b"old-favicon"
    (site.root / "favicon.svg").write_bytes(old)
    plan = replace(site.plan, root_replace_paths=("favicon.svg",))
    web.stage(plan, site.archive)
    original = web._replace_root_file

    def stop_before_index(plan, relative, *args):
        if relative == "index.html":
            raise RuntimeError("SYNTHETIC_BEFORE_INDEX")
        return original(plan, relative, *args)

    monkeypatch.setattr(web, "_replace_root_file", stop_before_index)
    with pytest.raises(RuntimeError, match="SYNTHETIC_BEFORE_INDEX"):
        web.publish(plan)
    assert (site.root / "index.html").read_bytes() == site.old
    assert (site.root / "favicon.svg").read_bytes() == site.content["favicon.svg"]
    assert web.rollback_root_files(plan)["restored"] == ["favicon.svg"]
    assert (site.root / "favicon.svg").read_bytes() == old


def test_favicon_restore_refuses_unrelated_new_content(site):
    (site.root / "favicon.svg").write_bytes(b"old-favicon")
    plan = replace(site.plan, root_replace_paths=("favicon.svg",))
    web.stage(plan, site.archive)
    web.publish(plan)
    (site.root / "favicon.svg").write_bytes(b"another-owner-publish")
    with pytest.raises(RuntimeError, match="WEB_ROOT_FILE_CHANGED"):
        web.rollback_root_files(plan)
    assert (site.root / "favicon.svg").read_bytes() == b"another-owner-publish"


@pytest.mark.parametrize("paths", [("index.html",), ("assets/app-Abcd1234.js",), ("favicon.svg", "favicon.svg"), ("unknown.svg",)])
def test_root_replacement_scope_is_only_one_explicit_favicon(site, paths):
    plan = replace(site.plan, root_replace_paths=paths)
    with pytest.raises(RuntimeError, match="WEB_ROOT_REPLACEMENT_SCOPE"):
        plan.validate()


def test_changed_index_refuses_instead_of_overwriting(site):
    web.stage(site.plan, site.archive)
    (site.root / "index.html").write_bytes(b"newer-unrelated-release")
    with pytest.raises(RuntimeError, match="WEB_INDEX_CHANGED"):
        web.publish(site.plan)
    assert (site.root / "index.html").read_bytes() == b"newer-unrelated-release"


def test_atomic_commit_failure_keeps_old_index_and_private_backup(site, monkeypatch):
    web.stage(site.plan, site.archive)

    def fail_replace(*_args, **_kwargs):
        raise OSError("synthetic-rename-failure")

    monkeypatch.setattr(web.os, "replace", fail_replace)
    with pytest.raises(OSError, match="synthetic-rename"):
        web.publish(site.plan)
    assert (site.root / "index.html").read_bytes() == site.old
    assert (site.plan.backup / "index.html").read_bytes() == site.old
    assert (site.root / "assets/old-12345678.js").read_bytes() == b"existing-unchanged"


def test_rollback_exact_new_index_only_keeps_all_assets(site):
    web.stage(site.plan, site.archive)
    web.publish(site.plan)
    result = web.rollback_index(site.plan)
    assert result["status"] == "WEB_OLD_INDEX_RESTORED" and result["database_changed"] is False
    assert (site.root / "index.html").read_bytes() == site.old
    assert (site.root / "assets/app-Abcd1234.js").exists()
    assert (site.root / "assets/old-12345678.js").exists()


def test_rollback_refuses_newer_release(site):
    web.stage(site.plan, site.archive)
    web.publish(site.plan)
    (site.root / "index.html").write_bytes(b"newer-release")
    with pytest.raises(RuntimeError, match="WEB_INDEX_CHANGED"):
        web.rollback_index(site.plan)
    assert (site.root / "index.html").read_bytes() == b"newer-release"


def test_rollback_refuses_changed_private_backup(site):
    web.stage(site.plan, site.archive)
    web.publish(site.plan)
    (site.plan.backup / "index.html").write_bytes(b"bad-backup")
    with pytest.raises(RuntimeError, match="WEB_BACKUP_CHANGED"):
        web.rollback_index(site.plan)


@pytest.mark.parametrize("path", ["../other-project/index.html", "/etc/passwd", ".env", "assets/.env",
                                  "data/private.json", "assets/plain.js", "effects-preview.html", "assets/secret.pem"])
def test_manifest_rejects_unapproved_paths(site, path):
    plan = replace(site.plan, entries=site.plan.entries + (web.Entry(path, 1, "a" * 64),))
    with pytest.raises(RuntimeError, match="WEB_UNAPPROVED_PUBLIC_PATH"):
        plan.validate()


def test_no_arbitrary_release_target(site):
    plan = replace(site.plan, release_directory="../other-project")
    with pytest.raises(RuntimeError, match="WEB_RELEASE_NAMESPACE"):
        web.stage(plan, site.archive)


def test_archive_extra_member_or_symbolic_link_refused(site):
    for kwargs, reason in [({"extra": True}, "WEB_ARCHIVE_MEMBER_SET"),
                           ({"symbolic": True}, "WEB_ARCHIVE_MEMBER_TYPE_OR_SIZE")]:
        data = archive_bytes(site.content, **kwargs)
        site.archive.write_bytes(data)
        plan = replace(site.plan, archive_sha256=sha(data), archive_bytes=len(data))
        with pytest.raises(RuntimeError, match=reason):
            web.stage(plan, site.archive)
        assert not plan.stage.exists()


def test_changed_archive_or_staged_file_refused(site):
    site.archive.write_bytes(site.archive.read_bytes()[:-1] + b"X")
    with pytest.raises(RuntimeError, match="WEB_ARCHIVE_IDENTITY"):
        web.stage(site.plan, site.archive)
    site.archive.write_bytes(archive_bytes(site.content))
    web.stage(site.plan, site.archive)
    (site.plan.stage / "index.html").write_bytes(b"changed-staging")
    with pytest.raises(RuntimeError, match="WEB_STAGED_FILE_CHANGED"):
        web.publish(site.plan)
    assert (site.root / "index.html").read_bytes() == site.old


def test_symbolic_asset_parent_refused(site):
    # This test may be skipped when the OS disallows creating a test symlink.
    original = site.root / "assets"
    preserved = site.root / "preserved-assets"
    original.rename(preserved)
    try:
        original.symlink_to(site.other, target_is_directory=True)
    except OSError:
        pytest.skip("OS symlink privilege unavailable")
    web.stage(site.plan, site.archive)
    with pytest.raises(RuntimeError, match="WEB_PATH_SYMLINK_OR_ESCAPE|WEB_SYMLINK_OR_REPARSE"):
        web.publish(site.plan)
    assert not (site.other / "app-Abcd1234.js").exists()


def test_actual_frozen_archive_member_manifest_matches_publisher_policy(site):
    artifact = ROOT / "artifacts/cloud-release/web/20261110T122218154338Z-8288ec270bb8"
    release = json.loads((artifact / "release.json").read_text(encoding="utf-8"))
    site.archive.write_bytes((artifact / "lensflow-cloud-web.tar").read_bytes())
    plan = replace(site.plan, archive_sha256=release["archiveSHA256"], archive_bytes=release["archiveBytes"],
                   entries=tuple(web.Entry(**row) for row in release["outputs"]))
    content = web.validate_archive(plan, site.archive)
    assert len(content) == len(release["outputs"]) and "index.html" in content
    assert not any("verification" in path or path.startswith("data/") for path in content)
