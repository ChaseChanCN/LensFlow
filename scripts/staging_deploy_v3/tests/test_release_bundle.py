import hashlib
import io
import json
import tarfile
from pathlib import Path

import pytest

from scripts.staging_deploy_v3.release_bundle import (
    FORMAT,
    SOURCE,
    Entry,
    assemble,
    safe_file,
    verify_outer,
)
from scripts.staging_v2.common import Refused


def fixture(tmp_path, data=b"approved public fixture\n"):
    source = "fixture/source.txt"
    path = tmp_path / source
    path.parent.mkdir()
    path.write_bytes(data)
    row = Entry(
        source, "config/source.txt", len(data), hashlib.sha256(data).hexdigest(), True
    )
    return row, {source}, {"format": FORMAT, "sourceSHA256": SOURCE}


def expected_from_output(folder):
    value = json.loads((folder / "MANIFEST.json").read_text())
    result = value["payloadFiles"]
    for name in ["MANIFEST.json", "README.md", "CHECKSUMS.sha256"]:
        data = (folder / name).read_bytes()
        result[name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    return result


def test_small_candidate_is_create_only_regular_tar_and_explicitly_not_deployment(
    tmp_path,
):
    row, allowed, identity = fixture(tmp_path)
    name = "artifacts/staging-deploy-v3/release-candidate-test"
    result = assemble(tmp_path, [row], identity, name, allowed=allowed)
    folder = tmp_path / name
    proof = json.loads((folder / "bundle-identity.json").read_text())
    assert result["members"] == 4
    assert (
        result["remoteUploadedBytes"] == 0
        and result["remoteDeploymentApproved"] is False
    )
    assert proof["status"] == "VERIFIED_OFFLINE_RELEASE_CANDIDATE_ONLY"
    assert (
        verify_outer(
            folder / "lensflow-staging-v3-candidate.tar", expected_from_output(folder)
        )["archiveSHA256"]
        == result["archiveSHA256"]
    )
    with tarfile.open(folder / "lensflow-staging-v3-candidate.tar") as archive:
        assert all(
            member.isfile() and not member.issym() and not member.islnk()
            for member in archive
        )
    with pytest.raises(FileExistsError):
        assemble(tmp_path, [row], identity, name, allowed=allowed)


@pytest.mark.parametrize(
    "name",
    [
        "../outside",
        "/absolute",
        "C:/outside",
        "unknown/file",
        ".agentwork/runtime-private.json",
        ".env",
        "customer.jpg",
        "test.sqlite",
    ],
)
def test_arbitrary_secret_media_or_escaped_paths_are_never_allowlisted(tmp_path, name):
    with pytest.raises(Refused, match="SOURCE_NOT_IN_EXPLICIT_ALLOWLIST"):
        safe_file(tmp_path, name)


def test_source_changed_after_plan_cannot_be_packaged(tmp_path):
    row, allowed, identity = fixture(tmp_path)
    (tmp_path / row.source).write_bytes(b"different payload")
    with pytest.raises(Refused, match="INPUT_CHANGED_BEFORE_PACKAGING"):
        assemble(
            tmp_path,
            [row],
            identity,
            "artifacts/staging-deploy-v3/release-candidate-test",
            allowed=allowed,
        )


@pytest.mark.parametrize(
    "payload",
    [
        b"-----BEGIN PRIVATE KEY-----\n",
        b"eyJ" + b"x" * 20 + b"." + b"y" * 20 + b"." + b"z" * 20,
    ],
)
def test_public_text_with_private_key_or_bearer_token_is_refused(tmp_path, payload):
    row, allowed, identity = fixture(tmp_path, payload)
    with pytest.raises(Refused, match="PRIVATE_CONTENT_REFUSED"):
        assemble(
            tmp_path,
            [row],
            identity,
            "artifacts/staging-deploy-v3/release-candidate-test",
            allowed=allowed,
        )


def test_filesystem_link_metadata_is_refused_before_open(tmp_path, monkeypatch):
    row, allowed, _ = fixture(tmp_path)
    original = Path.is_symlink
    monkeypatch.setattr(
        Path, "is_symlink", lambda self: self == tmp_path / "fixture" or original(self)
    )
    with pytest.raises(Refused, match="BUNDLE_LINK_REFUSED"):
        safe_file(tmp_path, row.source, allowed)


@pytest.mark.parametrize(
    "kind", [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.CHRTYPE, tarfile.DIRTYPE]
)
def test_archive_links_devices_and_directories_are_refused(tmp_path, kind):
    archive_path = tmp_path / "bad.tar"
    with tarfile.open(archive_path, "w") as archive:
        info = tarfile.TarInfo("config/source.txt")
        info.type = kind
        info.linkname = "../../outside"
        archive.addfile(info)
    with pytest.raises(Refused, match="CANDIDATE_TAR_MEMBER_REFUSED"):
        verify_outer(
            archive_path,
            {
                "config/source.txt": {
                    "bytes": 0,
                    "sha256": hashlib.sha256(b"").hexdigest(),
                }
            },
        )


def test_outer_verification_refuses_duplicate_unknown_missing_and_tampered_members(
    tmp_path,
):
    expected = {
        "config/source.txt": {"bytes": 1, "sha256": hashlib.sha256(b"a").hexdigest()}
    }
    cases = [
        [("config/source.txt", b"a"), ("config/source.txt", b"a")],
        [("unknown.txt", b"a")],
        [],
        [("config/source.txt", b"b")],
    ]
    for index, entries in enumerate(cases):
        target = tmp_path / f"bad-{index}.tar"
        with tarfile.open(target, "w") as archive:
            for name, data in entries:
                info = tarfile.TarInfo(name)
                info.mode = 0o644
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
        with pytest.raises(Refused):
            verify_outer(target, expected)


def test_generated_metadata_names_cannot_be_overwritten(tmp_path):
    row, allowed, identity = fixture(tmp_path)
    with pytest.raises(Refused, match="CANDIDATE_MEMBER_COLLISION"):
        assemble(
            tmp_path,
            [Entry(row.source, "MANIFEST.json", row.size, row.digest)],
            identity,
            "artifacts/staging-deploy-v3/release-candidate-test",
            allowed=allowed,
        )


def test_output_scope_does_not_allow_existing_project_or_parent_directory(tmp_path):
    row, allowed, identity = fixture(tmp_path)
    for name in [
        "docs/history",
        "../outside",
        "artifacts/staging-deploy-v3/release-candidate-test/../../../../outside",
    ]:
        with pytest.raises(Refused):
            assemble(tmp_path, [row], identity, name, allowed=allowed)
