"""S1-Build synthetic archive/metadata tests. No Engine, network or credentials."""

import gzip
import io
import json
import tarfile
import zipfile

import pytest

from scripts.staging_v2.build_release import resource_gate
from scripts.staging_v2.common import Refused, canonical, sha
from scripts.staging_v2.dependency_audit import closure, wheel_metadata
from scripts.staging_v2.image_archive import verify_archive
from scripts.staging_v2.package_source import add
from scripts.staging_v2.prepare_supplement import choose, owned_folder, trusted_url
from scripts.staging_v2.release_context import dependencies


def test_project_extras_not_proved_by_base_wheel_hashes():
    p = {
        "server": {
            "name": "server",
            "version": "1",
            "requiresDist": ["speed>=2; extra=='standard'"],
        }
    }
    assert closure(p, ["server"])["satisfied"]
    result = closure(p, ["server[standard]"])
    assert not result["satisfied"] and result["missing"][0]["name"] == "speed"
    p["speed"] = {"name": "speed", "version": "2", "requiresDist": []}
    assert closure(p, ["server[standard]"])["satisfied"]


def test_no_silent_frozen_version_upgrade():
    p = {
        "server": {"name": "server", "version": "1", "requiresDist": ["common>=2"]},
        "common": {"name": "common", "version": "1", "requiresDist": []},
    }
    assert closure(p, ["server"])["versionConflicts"]


def test_linux_marker_and_direct_url_guard():
    p = {
        "server": {
            "name": "server",
            "version": "1",
            "requiresDist": ["windows-only; sys_platform=='win32'"],
        }
    }
    assert closure(p, ["server"])["satisfied"]
    p["server"]["requiresDist"] = ["evil @ https://unapproved.invalid/a.whl"]
    with pytest.raises(Refused):
        closure(p, ["server"])


@pytest.mark.parametrize(
    "url",
    [
        "http://pypi.org/a",
        "https://pypi.org.evil.invalid/a",
        "https://user:password@pypi.org/a",
        "https://pypi.org/a?key=value",
        "file:///tmp/x",
        "https://example.invalid/a",
        "https://pypi.org:8443/a",
    ],
)
def test_download_source_allowlist(url):
    with pytest.raises(Refused):
        trusted_url(url)


def wheel(
    tmp,
    filename="demo-1.0-cp312-cp312-manylinux_2_17_x86_64.whl",
    tag="cp312-cp312-manylinux_2_17_x86_64",
    python=">=3.10",
):
    path = tmp / filename
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(
            "demo-1.0.dist-info/METADATA",
            f"Name: demo\nVersion: 1.0\nRequires-Python: {python}\n",
        )
        z.writestr("demo-1.0.dist-info/WHEEL", f"Wheel-Version: 1.0\nTag: {tag}\n")
    return path


@pytest.mark.parametrize(
    "tag",
    [
        "cp312-cp312-win_amd64",
        "cp313-cp313-manylinux_2_17_x86_64",
        "cp312-cp312-manylinux_2_40_x86_64",
        "cp312-cp312-manylinux_2_17_aarch64",
        "cp312-cp312-musllinux_1_2_x86_64",
    ],
)
def test_wheel_platform_abi_glibc_rejected(tmp_path, tag):
    with pytest.raises(Refused):
        wheel_metadata(wheel(tmp_path, "demo-1.0-" + tag + ".whl", tag))


def test_wheel_tags_and_requires_python(tmp_path):
    assert wheel_metadata(wheel(tmp_path))["version"] == "1.0"
    with pytest.raises(Refused):
        wheel_metadata(wheel(tmp_path, python=">=3.13"))
    with pytest.raises(Refused):
        wheel_metadata(wheel(tmp_path, tag="py3-none-any"))


def test_latest_compatible_stable_binary_only():
    file = {
        "filename": "demo-1.0-py3-none-any.whl",
        "packagetype": "bdist_wheel",
        "yanked": False,
        "url": "https://files.pythonhosted.org/demo.whl",
        "size": 100,
        "digests": {"sha256": "a" * 64},
    }
    source = {
        "releases": {
            "1.0": [file],
            "2.0": [{**file, "yanked": True}],
            "3.0b1": [{**file, "filename": "demo-3.0b1-py3-none-any.whl"}],
        }
    }
    assert choose(source, "demo>=1")["filename"] == file["filename"]
    with pytest.raises(Refused):
        choose(source, "demo>=4")


@pytest.mark.parametrize(
    "path",
    ["../outside", ".cache/other/x", ".cache/staging-build/../../outside", "/tmp/x"],
)
def test_cache_scope(tmp_path, path):
    with pytest.raises(Refused):
        owned_folder(tmp_path, path)


def filesystem():
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as tar:
        add(tar, "public.txt", b"synthetic-image-layer")
    return out.getvalue()


def config(layer):
    return {
        "os": "linux",
        "architecture": "amd64",
        "config": {
            "User": "10001:10001",
            "WorkingDir": "/app/backend",
            "Env": ["PATH=/usr/bin"],
            "Cmd": ["python", "-m", "scripts.staging_v2.runtime", "serve"],
            "Labels": {
                "org.lensflow.source.format": "LENSFLOW_SOURCE_MANIFEST_V2",
                "org.lensflow.source.sha256": "f" * 64,
            },
        },
        "rootfs": {"type": "layers", "diff_ids": ["sha256:" + sha(layer)]},
        "history": [],
    }


def make_archive(path, kind="docker", mutate=None):
    layer = filesystem()
    value = config(layer)
    if mutate:
        mutate(value)
    body = canonical(value)
    identity = "sha256:" + sha(body)
    entries = {}
    if kind == "docker":
        entries = {
            sha(body) + ".json": body,
            "layer/layer.tar": layer,
            "manifest.json": canonical(
                [
                    {
                        "Config": sha(body) + ".json",
                        "Layers": ["layer/layer.tar"],
                        "RepoTags": ["synthetic:test"],
                    }
                ]
            ),
        }
    else:
        compressed = gzip.compress(layer, mtime=0)
        descriptor = lambda raw, mt: {
            "mediaType": mt,
            "size": len(raw),
            "digest": "sha256:" + sha(raw),
        }
        manifest = canonical(
            {
                "schemaVersion": 2,
                "config": descriptor(body, "application/vnd.oci.image.config.v1+json"),
                "layers": [
                    descriptor(
                        compressed, "application/vnd.oci.image.layer.v1.tar+gzip"
                    )
                ],
            }
        )
        index = canonical(
            {
                "schemaVersion": 2,
                "manifests": [
                    descriptor(manifest, "application/vnd.oci.image.manifest.v1+json")
                ],
            }
        )
        entries = {
            "oci-layout": canonical({"imageLayoutVersion": "1.0.0"}),
            "index.json": index,
            "blobs/sha256/" + sha(body): body,
            "blobs/sha256/" + sha(manifest): manifest,
            "blobs/sha256/" + sha(compressed): compressed,
        }
    with tarfile.open(path, "w") as tar:
        for name, data in entries.items():
            add(tar, name, data)
    return identity, entries


@pytest.mark.parametrize("kind", ["docker", "oci"])
def test_image_archive_valid_config_layers_digests(tmp_path, kind):
    path = tmp_path / "image.tar"
    identity, _ = make_archive(path, kind)
    result = verify_archive(path, identity, "f" * 64)
    assert result["format"] == (
        "DOCKER_IMAGE_ARCHIVE" if kind == "docker" else "OCI_IMAGE_LAYOUT_ARCHIVE"
    )
    assert len(result["ociManifestDigests"]) == (0 if kind == "docker" else 1)
    assert result["registryDigest"] == "REGISTRY_DIGEST_NOT_AVAILABLE"
    assert not result["imageSourceFilesVerified"] and not result["runtimeExecuted"]


@pytest.mark.parametrize("field,value", [("architecture", "arm64"), ("os", "windows")])
def test_archive_wrong_arch_os(tmp_path, field, value):
    path = tmp_path / "image.tar"
    make_archive(path, mutate=lambda c: c.update({field: value}))
    with pytest.raises(Refused):
        verify_archive(path, source="f" * 64)


@pytest.mark.parametrize(
    "change", ["root", "cmd", "entry", "label", "credential", "history", "diff"]
)
def test_archive_bad_metadata_and_secrets(tmp_path, change):
    def mutate(c):
        if change == "root":
            c["config"]["User"] = "0"
        if change == "cmd":
            c["config"]["Cmd"] = ["sh"]
        if change == "entry":
            c["config"]["Entrypoint"] = ["sh"]
        if change == "label":
            c["config"]["Labels"]["org.lensflow.source.sha256"] = "e" * 64
        if change == "credential":
            c["config"]["Env"].append("WECHAT_APP_SECRET=synthetic-only")
        if change == "history":
            c["history"] = [{"created_by": "ENV JWT_SECRET_KEY=synthetic-only"}]
        if change == "diff":
            c["rootfs"]["diff_ids"] = ["sha256:" + "e" * 64]

    path = tmp_path / "image.tar"
    make_archive(path, mutate=mutate)
    with pytest.raises(Refused):
        verify_archive(path, source="f" * 64)


@pytest.mark.parametrize(
    "fault", ["missing", "tamper", "duplicate", "escape", "link", "wrongid"]
)
def test_archive_integrity(tmp_path, fault):
    path = tmp_path / "image.tar"
    _identity, entries = make_archive(path, "oci")
    if fault == "wrongid":
        with pytest.raises(Refused):
            verify_archive(path, "sha256:" + "0" * 64)
        return
    blob = next(n for n in entries if n.startswith("blobs/"))
    if fault == "missing":
        del entries[blob]
    if fault == "tamper":
        entries[blob] = b"x" * len(entries[blob])
    with tarfile.open(path, "w") as tar:
        for n, d in entries.items():
            add(tar, n, d)
        if fault == "duplicate":
            add(tar, "index.json", entries["index.json"])
        if fault == "escape":
            add(tar, "../outside", b"x")
        if fault == "link":
            item = tarfile.TarInfo("evil")
            item.type = tarfile.SYMTYPE
            item.linkname = "/outside"
            tar.addfile(item)
    with pytest.raises(Refused):
        verify_archive(path)


def test_source_tar_cannot_be_called_an_image(tmp_path):
    path = tmp_path / "source.tar"
    with tarfile.open(path, "w") as tar:
        add(tar, "source.py", b"public")
    with pytest.raises(Refused):
        verify_archive(path)


@pytest.mark.parametrize(
    "free,memory",
    [
        (4 * 1024**3, 4 * 1024**3),
        (20 * 1024**3, 1024**3),
        (float("nan"), None),
        (True, None),
    ],
)
def test_actual_host_resource_gate(free, memory):
    with pytest.raises(Refused):
        resource_gate(free, memory)


def test_approved_supplement_actual_local_bytes():
    _, d = dependencies()
    assert (
        d["frozenWheels"] == 49 and d["totalWheels"] == 53 and d["closure"]["satisfied"]
    )


def actual_shape():
    from scripts.staging_v2.common import ROOT
    from scripts.staging_v2.tests.test_safeguards import resolved_compose

    c = resolved_compose()
    for s in c["services"].values():
        s["networks"] = {n: {} for n in reversed(s["networks"])}
        mounts = []
        for raw in s["volumes"]:
            parts = raw.split(":")
            source, target = parts[:2]
            readonly = len(parts) == 3
            mounts.append(
                {
                    "type": "bind" if source.startswith("./") else "volume",
                    "source": str(ROOT / "deploy/staging-v2" / source[2:])
                    if source.startswith("./")
                    else source,
                    "target": target,
                    "read_only": readonly,
                }
            )
        s["volumes"] = mounts
        if "ports" in s:
            s["ports"] = [
                {
                    "host_ip": "127.0.0.1",
                    "published": "33829",
                    "target": 8080,
                    "protocol": "tcp",
                }
            ]
    return c


def test_actual_compose_shape_adapter_is_not_actual_parser_claim():
    from scripts.staging_v2.compose_check import check

    result = check(actual_shape(), "sha256:" + "a" * 64, "f" * 64)
    assert result["apiImageId"] == "sha256:" + "a" * 64
    assert not result["actualComposeParser"]
    # Synthetic fixture exercises the adapter; only an actual CLI invocation can provide evidence.


@pytest.mark.parametrize(
    "fault", ["public", "socket", "env", "dbtrust", "source", "image", "command"]
)
def test_compose_json_security_guards(fault):
    from scripts.staging_v2.compose_check import check

    c = actual_shape()
    if fault == "public":
        c["services"]["proxy"]["ports"][0]["host_ip"] = "0.0.0.0"
    if fault == "socket":
        c["services"]["api"]["volumes"][0] = {
            "type": "bind",
            "source": "/var/run/docker.sock",
            "target": "/host.sock",
            "read_only": True,
        }
    if fault == "env":
        c["services"]["api"]["environment"]["AWS_ACCESS_KEY_ID"] = "synthetic-only"
    if fault == "dbtrust":
        c["services"]["db"]["environment"]["POSTGRES_HOST_AUTH_METHOD"] = "trust"
    if fault == "source":
        c["services"]["api"]["environment"]["LENSFLOW_SOURCE_SHA256"] = "e" * 64
    if fault == "image":
        c["services"]["api"]["image"] = "sha256:" + "b" * 64
    if fault == "command":
        c["services"]["db"]["command"] = ["sh"]
    with pytest.raises(Refused):
        check(c, "sha256:" + "a" * 64, "f" * 64)


def test_docker_child_does_not_inherit_credentials_or_remote_context(
    tmp_path, monkeypatch
):
    import subprocess
    from types import SimpleNamespace

    from scripts.staging_v2.build_release import Engine

    binary = tmp_path / "docker.exe"
    binary.write_bytes(b"synthetic-test-binary")
    monkeypatch.setenv("WECHAT_APP_SECRET", "synthetic-only")
    monkeypatch.setenv("DOCKER_HOST", "tcp://unapproved.invalid:2375")
    monkeypatch.setenv("BUILDX_BUILDER", "unknown-remote")

    def run(argv, **kwargs):
        assert kwargs["shell"] is False
        assert argv[1:3] == ["--host", "npipe:////./pipe/docker_engine"]
        assert not {"WECHAT_APP_SECRET", "DOCKER_HOST", "BUILDX_BUILDER"}.intersection(
            kwargs["env"]
        )
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr(subprocess, "run", run)
    engine = Engine(str(binary), "npipe:////./pipe/docker_engine", tmp_path)
    engine.run(["version"])
    assert "synthetic-only" not in json.dumps(engine.records)


def test_config_digest_is_not_containerd_image_handle(tmp_path):
    path = tmp_path / "image.tar"
    config_digest, _entries = make_archive(path, "oci")
    result = verify_archive(path, config_digest, "f" * 64)
    assert result["configDigest"] == config_digest and "imageId" not in result
    assert result["ociIndexJSONDigest"] != config_digest
    with pytest.raises(Refused):
        verify_archive(path, result["ociIndexJSONDigest"])
    with pytest.raises(Refused):
        verify_archive(path, config_digest, expected_rootfs=["sha256:" + "0" * 64])


@pytest.mark.parametrize("bad_reference", [False, True])
def test_oci_nested_index_attestation_full_digest_chain(tmp_path, bad_reference):
    path = tmp_path / "image.tar"
    config_digest, entries = make_archive(path, "oci")
    original = json.loads(entries["index.json"])
    selected = original["manifests"][0]
    descriptor = lambda raw, media: {
        "digest": "sha256:" + sha(raw),
        "size": len(raw),
        "mediaType": media,
    }

    def blob(raw):
        entries["blobs/sha256/" + sha(raw)] = raw

    config = canonical(
        {
            "architecture": "unknown",
            "os": "unknown",
            "config": {},
            "rootfs": {"type": "layers", "diff_ids": []},
        }
    )
    statement = canonical(
        {"predicateType": "https://slsa.dev/provenance/v0.2", "subject": []}
    )
    blob(config)
    blob(statement)
    attest = canonical(
        {
            "schemaVersion": 2,
            "config": descriptor(config, "application/vnd.oci.image.config.v1+json"),
            "layers": [descriptor(statement, "application/vnd.in-toto+json")],
        }
    )
    blob(attest)
    attached = descriptor(attest, "application/vnd.oci.image.manifest.v1+json")
    attached["annotations"] = {
        "vnd.docker.reference.type": "attestation-manifest",
        "vnd.docker.reference.digest": "sha256:" + "0" * 64
        if bad_reference
        else selected["digest"],
    }
    nested = canonical({"schemaVersion": 2, "manifests": [selected, attached]})
    blob(nested)
    entries["index.json"] = canonical(
        {
            "schemaVersion": 2,
            "manifests": [
                descriptor(nested, "application/vnd.oci.image.index.v1+json")
            ],
        }
    )
    with tarfile.open(path, "w") as tar:
        for name, data in entries.items():
            add(tar, name, data)
    if bad_reference:
        with pytest.raises(Refused):
            verify_archive(path)
    else:
        result = verify_archive(path, config_digest, "f" * 64)
        assert (
            len(result["ociIndexDigestChain"]) == 2
            and len(result["attestationManifestDigests"]) == 1
        )


@pytest.mark.parametrize("tamper", [False, True])
def test_registry_config_chain_does_not_equate_engine_index_id(tamper):
    from types import SimpleNamespace

    from scripts.staging_v2.build_release import registry_identity

    manifest = canonical(
        {"schemaVersion": 2, "config": {"digest": "sha256:" + "c" * 64}}
    )
    md = "sha256:" + sha(manifest)
    index = canonical(
        {
            "schemaVersion": 2,
            "manifests": [
                {
                    "digest": md,
                    "size": len(manifest),
                    "platform": {"os": "linux", "architecture": "amd64"},
                }
            ],
        }
    )
    root = "sha256:" + sha(index)

    class Registry:
        def run(self, args, **kw):
            data = index if args[-1].endswith(root) else manifest
            if tamper and data is manifest:
                data = b"x" * len(data)
            return SimpleNamespace(returncode=0, stdout=data)

    if tamper:
        with pytest.raises(Refused):
            registry_identity(Registry(), "postgres@" + root)
    else:
        result = registry_identity(Registry(), "postgres@" + root)
        assert result["indexDigest"] == root and result["configDigest"] != root


@pytest.mark.parametrize("size,can_overlap", [(1, False), (2, True)])
def test_bounded_pool_must_allow_request_and_background_session_overlap(
    size, can_overlap
):
    from sqlalchemy.exc import TimeoutError
    from sqlalchemy.pool import QueuePool

    class Connection:
        def rollback(self):
            pass

        def close(self):
            pass

    pool = QueuePool(Connection, pool_size=size, max_overflow=0, timeout=0.01)
    request = pool.connect()
    try:
        if can_overlap:
            background = pool.connect()
            background.close()
        else:
            with pytest.raises(TimeoutError):
                pool.connect()
    finally:
        request.close()
        pool.dispose()


def test_single_slot_runtime_config_is_rejected():
    from scripts.staging_v2.compose_check import check

    c = actual_shape()
    c["services"]["api"]["environment"]["DB_POOL_SIZE"] = "1"
    with pytest.raises(Refused):
        check(c, "sha256:" + "a" * 64, "f" * 64)
