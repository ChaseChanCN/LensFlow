"""Package the already built B-only Web; never publish or read private env files."""

import hashlib
import json
import tarfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    frontend = ROOT / "frontend"
    inputs = list((frontend / "src").rglob("*")) + [frontend / name for name in (
        "package.json", "package-lock.json", "index.html", "vite.config.ts", "tsconfig.json", "tsconfig.app.json")]
    source = [{"path": p.relative_to(frontend).as_posix(), "sha256": sha(p)}
              for p in sorted(inputs) if p.is_file()]
    identity = hashlib.sha256(json.dumps(source, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    folder = ROOT / "artifacts/roadshow/web" / (datetime.now(UTC).strftime("%Y%m%d-%H%M%S") + "-" + identity[:12])
    folder.mkdir(parents=True, exist_ok=False)
    dist = frontend / "dist"
    assert (dist / "index.html").is_file()
    files = sorted(p for p in dist.rglob("*") if p.is_file())
    assert files and not any(p.is_symlink() or ".env" in p.parts for p in files)
    archive = folder / "lensflow-roadshow-web.tar"
    with tarfile.open(archive, "x") as package:
        for path in files:
            package.add(path, arcname=path.relative_to(dist).as_posix(), recursive=False)
    outputs = [{"path": p.relative_to(dist).as_posix(), "sha256": sha(p), "bytes": p.stat().st_size} for p in files]
    with tarfile.open(archive, "r") as package:
        assert package.getnames() == [r["path"] for r in outputs]
        for row in outputs:
            assert hashlib.sha256(package.extractfile(row["path"]).read()).hexdigest() == row["sha256"]
    report = {"status": "WEB_PACKAGE_VERIFIED_NOT_PUBLISHED", "sourceSHA256": identity,
              "archiveSHA256": sha(archive), "archiveBytes": archive.stat().st_size,
              "sourceFiles": source, "outputs": outputs, "remoteUsed": False}
    (folder / "release.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("status", "sourceSHA256", "archiveSHA256", "archiveBytes")}))
    print(str(folder))


if __name__ == "__main__":
    main()
