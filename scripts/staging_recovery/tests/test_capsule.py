"""Archive safety and deterministic local packaging with synthetic source files."""

import hashlib
import io
import json
import socket
import subprocess
import tarfile

import pytest

from scripts.staging_recovery import package_candidate
from scripts.staging_recovery.common import CANDIDATE, NEW, OLD, Refused


@pytest.fixture(autouse=True)
def no_execution(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Execution forbidden")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)


def fixture(root, monkeypatch, member_name="backend/app/main.py", duplicate=False, link=False):
    monkeypatch.setattr(package_candidate, "audit", lambda root: {"ok": True})
    folder = root / OLD
    folder.mkdir(parents=True)
    bundle = root / "base.tar.gz"
    content = b"synthetic source"
    with tarfile.open(bundle, "w:gz") as archive:
        member = tarfile.TarInfo(member_name)
        member.size = len(content)
        if link:
            member.type, member.linkname = tarfile.SYMTYPE, "/etc/shadow"
        archive.addfile(member, io.BytesIO(content))
        if duplicate:
            archive.addfile(member, io.BytesIO(content))
    (folder / "source-only-candidate.json").write_text(
        json.dumps(
            {
                "file": "base.tar.gz",
                "sourceSHA": CANDIDATE,
                "sha256": hashlib.sha256(bundle.read_bytes()).hexdigest(),
            }
        )
    )
    (folder / "source-candidate10.json").write_text(
        json.dumps(
            {"entries": [{"file": member_name, "sha256": hashlib.sha256(content).hexdigest()}]}
        )
    )
    for name in ("scripts/staging_recovery", "deploy/staging-recovery"):
        (root / name).mkdir(parents=True)
    (root / "deploy/staging-recovery/profile.yml").write_text("synthetic: true")


def test_deterministic_capsule_and_no_overwrite(tmp_path, monkeypatch):
    first_root, second_root = tmp_path / "one", tmp_path / "two"
    for root in (first_root, second_root):
        fixture(root, monkeypatch)
    first, second = package_candidate.package(first_root), package_candidate.package(second_root)
    assert first["sourceSHA"] == second["sourceSHA"] and first["sha256"] == second["sha256"]
    assert first["sourceSHA"] != CANDIDATE
    assert not first["deployed"] and not first["built"] and not first["oldLauncherCompatible"]
    with pytest.raises(Refused):
        package_candidate.package(first_root)


@pytest.mark.parametrize("name", ["../outside", "/etc/shadow", "deploy/.env.staging", "key.pem"])
def test_dangerous_archive_name_refused(tmp_path, monkeypatch, name):
    fixture(tmp_path, monkeypatch, member_name=name)
    with pytest.raises(Refused):
        package_candidate.package(tmp_path)


@pytest.mark.parametrize("kwargs", [{"duplicate": True}, {"link": True}])
def test_duplicate_or_link_archive_refused(tmp_path, monkeypatch, kwargs):
    fixture(tmp_path, monkeypatch, **kwargs)
    with pytest.raises(Refused):
        package_candidate.package(tmp_path)


def test_private_overlay_refused(tmp_path, monkeypatch):
    fixture(tmp_path, monkeypatch)
    (tmp_path / "deploy/staging-recovery/private.pfx").write_text("synthetic sentinel")
    with pytest.raises(Refused):
        package_candidate.package(tmp_path)


def test_modified_base_source_refused(tmp_path, monkeypatch):
    fixture(tmp_path, monkeypatch)
    file = tmp_path / OLD / "source-candidate10.json"
    data = json.loads(file.read_text())
    data["entries"][0]["sha256"] = "0" * 64
    file.write_text(json.dumps(data))
    with pytest.raises(Refused):
        package_candidate.package(tmp_path)


def test_changed_frozen_evidence_prevents_packaging(tmp_path, monkeypatch):
    monkeypatch.setattr(package_candidate, "audit", lambda root: {"ok": False})
    with pytest.raises(Refused, match="FROZEN_EVIDENCE_CHANGED"):
        package_candidate.package(tmp_path)
    assert not (tmp_path / NEW).exists()
