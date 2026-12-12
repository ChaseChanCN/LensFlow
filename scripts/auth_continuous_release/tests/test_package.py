"""Disposable supply-chain checks. No Docker, network, SSH or live source freeze."""

import io
import json
import tarfile

import pytest

from scripts.auth_continuous_release import package as api
from scripts.staging_v2.build_manifest import SOURCE_ROOTS
from scripts.staging_v2.common import canonical, sha


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "repo"
    for name in SOURCE_ROOTS:
        target = root / name
        if target.suffix:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("# fixture build input", encoding="utf-8")
        else:
            target.mkdir(parents=True)
            (target / "fixture.py").write_text("# fixture source", encoding="utf-8")
    for name in (api.OPERATOR, api.DOCKERFILE):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("# supplementary fixture input", encoding="utf-8")
    return root


def test_new_context_is_bound_to_current_base_and_is_unbuilt(source):
    folder, report = api.package_api(source)
    assert report["baseImageID"] == "sha256:61dc2d95d0d3c682855bcc19687ee061065153d19088186cd0fff1231fc2e2d0"
    assert report["status"] == "CONTINUOUS_API_CONTEXT_VERIFIED_NOT_BUILT"
    assert not any(report[key] for key in ("remoteUsed", "built", "deployed", "dependenciesChanged"))
    assert report["operatorSHA256"] == api.file_sha(source / api.OPERATOR)
    assert report["dockerfileSHA256"] == api.file_sha(source / api.DOCKERFILE)
    assert (folder / "build-inputs.json").read_bytes() == canonical(report["inputs"])
    assert report["inputsSHA256"] == sha((folder / "build-inputs.json").read_bytes())
    assert json.loads((folder / "source-manifest.json").read_bytes())["sourceSHA256"] == report["sourceSHA256"]
    api.verify_context(folder / "context.tar", report["inputs"])
    assert not list(folder.rglob("grant*"))


def test_create_only_artifacts_and_dirty_tree_snapshot(source):
    first, before = api.package_api(source)
    (source / api.OPERATOR).write_text("# next reviewed operator", encoding="utf-8")
    second, after = api.package_api(source)
    assert first != second
    assert before["sourceSHA256"] == after["sourceSHA256"]
    assert before["operatorSHA256"] != after["operatorSHA256"]
    assert before["releaseSHA256"] != after["releaseSHA256"]
    assert json.loads((first / "release.json").read_bytes()) == before


def test_source_change_during_packaging_never_produces_release_receipt(source, monkeypatch):
    original = api.verify_context

    def mutate(path, inputs):
        original(path, inputs)
        (source / api.OPERATOR).write_text("# changed after packing", encoding="utf-8")

    monkeypatch.setattr(api, "verify_context", mutate)
    with pytest.raises(RuntimeError, match="SOURCE_CHANGED_DURING_PACKAGE"):
        api.package_api(source)
    assert not list((source / "deploy/auth-continuous/packages").rglob("release.json"))


def test_private_bytes_are_rejected_before_artifact_creation(source):
    (source / api.OPERATOR).write_text("-----BEGIN RSA PRIVATE KEY-----", encoding="utf-8")
    with pytest.raises(ValueError, match="PRIVATE_CONTENT"):
        api.package_api(source)
    assert not (source / "deploy/auth-continuous/packages").exists()


@pytest.mark.parametrize("kind", ["payload", "symlink", "extra", "duplicate"])
def test_archive_content_links_extra_and_duplicate_are_refused(source, tmp_path, kind):
    folder, report = api.package_api(source)
    bad = tmp_path / "bad.tar"
    with tarfile.open(folder / "context.tar") as original, tarfile.open(bad, "w:") as target:
        for index, member in enumerate(original.getmembers()):
            body = original.extractfile(member).read()
            if index == 0 and kind == "symlink":
                member.type, member.linkname, member.size = tarfile.SYMTYPE, "/etc/shadow", 0
                target.addfile(member)
            else:
                if index == 0 and kind == "payload":
                    body = b"X" * len(body)
                target.addfile(member, io.BytesIO(body))
            if index == 0 and kind == "duplicate":
                target.addfile(member, io.BytesIO(body))
        if kind == "extra":
            target.addfile(tarfile.TarInfo("../outside"), io.BytesIO(b""))
    with pytest.raises(RuntimeError):
        api.verify_context(bad, report["inputs"])
