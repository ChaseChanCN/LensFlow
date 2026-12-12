"""Local disposable packaging tests; no browser, network or application DB."""

import json

import pytest

from scripts.cloud_release import package_web as web


@pytest.fixture
def frontend(tmp_path):
    root = tmp_path / "frontend"
    for name in ("src", "public", "dist/assets"):
        (root / name).mkdir(parents=True)
    for name in ("package.json", "package-lock.json", "tsconfig.json"):
        (root / name).write_text("{}", encoding="utf-8")
    (root / "vite.config.ts").write_text("// fixture", encoding="utf-8")
    (root / "src/main.ts").write_text("// fixture source", encoding="utf-8")
    (root / "index.html").write_text('<div id="root"></div>', encoding="utf-8")
    (root / "public/favicon.svg").write_text("<svg/>", encoding="utf-8")
    (root / "public/phase6-verification.html").write_text("debug", encoding="utf-8")
    (root / "public/old-particles.bin").write_bytes(b"old-public-copy")
    (root / "dist/favicon.svg").write_bytes((root / "public/favicon.svg").read_bytes())
    (root / "dist/phase6-verification.html").write_text("debug", encoding="utf-8")
    (root / "dist/old-particles.bin").write_bytes(b"old-public-copy")
    (root / "dist/index.html").write_text(
        '<link rel="icon" href="/favicon.svg"><script src="/assets/index.js"></script>',
        encoding="utf-8",
    )
    (root / "dist/assets/index.js").write_text('import "./chunk.js";', encoding="utf-8")
    (root / "dist/assets/chunk.js").write_text(
        "export const icon=`./logo.webp`;", encoding="utf-8"
    )
    (root / "dist/assets/logo.webp").write_bytes(b"fixture-asset")
    return root


def package(frontend):
    return web.package_web(
        frontend, frontend.parent / "out", require_build_freshness=False
    )


def test_only_application_closure_is_released_and_hashes_verified(frontend):
    folder, report = package(frontend)
    assert report["status"] == "WEB_PACKAGE_VERIFIED_NOT_PUBLISHED"
    assert {r["path"] for r in report["outputs"]} == {
        "index.html",
        "favicon.svg",
        "assets/index.js",
        "assets/chunk.js",
        "assets/logo.webp",
    }
    assert any(r["path"] == "phase6-verification.html" for r in report["excluded"])
    assert (frontend / "public/phase6-verification.html").is_file()
    assert not report["remoteUsed"] and not report["published"]
    assert json.loads((folder / "release.json").read_text())[
        "archiveSHA256"
    ] == web.sha(folder / "lensflow-cloud-web.tar")


@pytest.mark.parametrize(
    "kind", ["private", "pollution", "missing_asset", "debug_reference"]
)
def test_invalid_build_is_refused(frontend, kind):
    if kind == "private":
        (frontend / "dist/.env").write_text("not-a-real-secret")
    elif kind == "pollution":
        (frontend / "dist/assets/unreferenced.js").write_text("unused")
    elif kind == "missing_asset":
        (frontend / "dist/assets/chunk.js").unlink()
    else:
        (frontend / "dist/assets/chunk.js").write_text(
            'export const debug="/phase6-verification.html";'
        )
    with pytest.raises(RuntimeError):
        package(frontend)


def test_source_change_during_archive_is_refused(frontend, monkeypatch):
    original = web.verify_archive

    def mutate(archive, outputs):
        original(archive, outputs)
        (frontend / "src/main.ts").write_text(
            "// changed after freezing", encoding="utf-8"
        )

    monkeypatch.setattr(web, "verify_archive", mutate)
    with pytest.raises(RuntimeError, match="SOURCE_CHANGED"):
        package(frontend)
    assert not list((frontend.parent / "out").rglob("release.json"))


def test_path_escape_and_nonlocal_static_dependency_are_refused(frontend):
    assert (
        web.local_reference("assets/chunk.js", "assets/index.js") == "assets/chunk.js"
    )
    with pytest.raises(RuntimeError, match="BOUNDARY_ESCAPE"):
        web.safe_entry(frontend.parent, frontend)
    with pytest.raises(RuntimeError, match="ASSET_REFERENCE_ESCAPE"):
        web.local_reference("../../outside.js", "index.html")
    with pytest.raises(RuntimeError, match="EXTERNAL_STATIC"):
        web.local_reference("https://example.invalid/leak.js", "index.html")


def test_changed_archive_payload_is_refused(frontend):
    folder, report = package(frontend)
    bad = [dict(row) for row in report["outputs"]]
    bad[0]["sha256"] = "0" * 64
    with pytest.raises(RuntimeError, match="HASH_MISMATCH"):
        web.verify_archive(folder / "lensflow-cloud-web.tar", bad)
