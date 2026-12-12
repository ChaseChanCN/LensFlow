"""Disposable source/context supply-chain checks; never invoke Docker."""

import io
import tarfile

import pytest

from scripts.cloud_release import package_api as api
from scripts.staging_v2.build_manifest import SOURCE_ROOTS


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


def test_context_binds_operator_and_current_source(source):
    folder, report = api.package_api(source)
    assert report["status"] == "API_CONTEXT_VERIFIED_NOT_BUILT"
    assert not report["built"] and not report["remoteUsed"] and not report["deployed"]
    assert report["baseImageID"] == api.BASE_IMAGE_ID
    assert api.OPERATOR in {r["path"] for r in report["inputs"]}
    assert report["operatorSHA256"] == api.file_sha(source / api.OPERATOR)
    api.verify_context(folder / "context.tar", report["inputs"])
    assert not any(
        ".env" in r["path"] or ".demo" in r["path"] for r in report["inputs"]
    )


def test_private_supplemental_content_and_path_collision_fail_closed(source):
    (source / api.OPERATOR).write_text("-----BEGIN RSA PRIVATE KEY-----")
    with pytest.raises(ValueError, match="PRIVATE_CONTENT"):
        api.package_api(source)


def test_source_change_after_freeze_is_refused(source, monkeypatch):
    original = api.verify_context

    def mutate(path, inputs):
        original(path, inputs)
        (source / api.OPERATOR).write_text("# changed after archive")

    monkeypatch.setattr(api, "verify_context", mutate)
    with pytest.raises(RuntimeError, match="SOURCE_CHANGED"):
        api.package_api(source)
    assert not list((source / "artifacts").rglob("release.json"))


@pytest.mark.parametrize("kind", ["modified_payload", "symlink", "extra_member"])
def test_context_tar_payload_links_and_extra_members_are_refused(
    source, tmp_path, kind
):
    folder, report = api.package_api(source)
    bad = tmp_path / "tampered.tar"
    with (
        tarfile.open(folder / "context.tar") as original,
        tarfile.open(bad, "w:") as target,
    ):
        for index, member in enumerate(original.getmembers()):
            body = original.extractfile(member).read()
            if index == 0 and kind == "symlink":
                member.type, member.linkname, member.size = (
                    tarfile.SYMTYPE,
                    "/etc/shadow",
                    0,
                )
                target.addfile(member)
            else:
                if index == 0 and kind == "modified_payload":
                    body = b"X" * len(body)
                target.addfile(member, io.BytesIO(body))
        if kind == "extra_member":
            member = tarfile.TarInfo("../outside")
            target.addfile(member, io.BytesIO(b""))
    with pytest.raises(RuntimeError):
        api.verify_context(bad, report["inputs"])
