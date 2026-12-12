"""Reset only this checkout's owned, offline local test data, preserving its schema.

No remote database or media deletion. Random credentials use Windows DPAPI.
"""

import argparse
import ctypes
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".demo/data"


def protect(value):
    class Blob(ctypes.Structure):
        _fields_ = [("size", ctypes.c_ulong), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    buffer = ctypes.create_string_buffer(value)
    source = Blob(len(value), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    target = Blob()
    if not ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(source),
        "LensFlow local fixtures",
        None,
        None,
        None,
        1,
        ctypes.byref(target),
    ):
        raise RuntimeError("Credential protection failed")
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        ctypes.windll.kernel32.LocalFree(target.data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recovery", required=True, type=Path)
    parser.add_argument("--execute-owned-local-reset", action="store_true", required=True)
    parser.add_argument("--rehearse", action="store_true")
    args = parser.parse_args()
    if os.name != "nt":
        raise RuntimeError("Only the owned Windows test environment is supported")
    owner = json.loads((ROOT / ".demo/owner.json").read_text(encoding="utf-8"))
    if owner != {"kind": "lensflow-local-demo-v1", "project_root": str(ROOT)}:
        raise RuntimeError("Local owner mismatch")
    for path in [ROOT / ".demo", DATA, *DATA.rglob("*")]:
        if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(ROOT):
            raise RuntimeError("Local data contains external paths")
    database = DATA / "lensflow.sqlite"
    if database.stat().st_nlink != 1:
        raise RuntimeError("Database has another hardlink")
    recovery = args.recovery.resolve()
    if recovery.is_relative_to(ROOT) or not recovery.is_dir():
        raise RuntimeError("Recovery must be an existing external directory")
    json.loads((recovery / "backup-restore-verification.json").read_text(encoding="utf-8"))
    manifest = json.loads((recovery / "backup-manifest.json").read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        path = DATA / entry["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise RuntimeError("Source changed since reviewed backup; reset refused")
    # Refuse a concurrently used database before creating any reset artifacts.
    with sqlite3.connect(database, timeout=1) as check:
        check.execute("BEGIN EXCLUSIVE")
        assert check.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "f2b4c6d8e090",
        )
        check.rollback()
    destination = recovery / ("reset-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    destination.mkdir()
    shutil.copytree(DATA, destination / "data")
    for entry in manifest["files"]:
        copied = destination / "data" / entry["path"]
        assert hashlib.sha256(copied.read_bytes()).hexdigest() == entry["sha256"]
    with (
        sqlite3.connect(database) as source,
        sqlite3.connect(destination / "before.sqlite") as target,
    ):
        source.backup(target)
        assert target.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert not target.execute("PRAGMA foreign_key_check").fetchall()
        revision = target.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        tables = [
            row[0]
            for row in target.execute("SELECT name FROM sqlite_master WHERE type='table'")
            if not row[0].startswith("sqlite_")
        ]
        counts = {
            table: target.execute('SELECT COUNT(*) FROM "' + table + '"').fetchone()[0]
            for table in tables
        }
    shutil.copy2(destination / "before.sqlite", destination / "restored.sqlite")
    assert (
        hashlib.sha256((destination / "before.sqlite").read_bytes()).digest()
        == hashlib.sha256((destination / "restored.sqlite").read_bytes()).digest()
    )
    data = DATA
    if args.rehearse:
        data = destination / "rehearsal-data"
        shutil.copytree(DATA, data)
        database = data / "lensflow.sqlite"
    key = secrets.token_urlsafe(64)
    env = os.environ.copy()
    env.update(
        APP_ENV="test",
        APP_DEBUG="false",
        DB_TYPE="sqlite",
        DB_SQLITE_PATH=database.as_posix(),
        STORAGE_TYPE="local",
        STORAGE_LOCAL_PATH=(data / "uploads").as_posix(),
        JWT_SECRET_KEY=key,
        SMS_ENABLED="false",
        EMAIL_ENABLED="false",
        WECHAT_AUTH_ENABLED="false",
        BARK_DEVICE_KEY="",
        WECHAT_WORK_WEBHOOK_URL="",
    )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT / "backend",
        env=env,
        stdin=subprocess.DEVNULL,
        check=True,
    )
    os.environ.update(env)
    sys.path.insert(0, str(ROOT / "backend"))
    from app.core.database import SessionLocal, engine
    from app.core.security import hash_password
    from app.models import Base
    from app.models.sms_auth import PhoneIdentity
    from app.models.user import User
    from app.services.customer_workflow import utcnow
    from scripts.create_admin import AdminInput, provision_admin

    credentials = []
    # Rotate before ID reuse so an interrupted reset cannot revive an old JWT.
    (data / "jwt.key").write_text(key, encoding="ascii")
    with engine.begin() as connection:
        for table in reversed(Base.metadata.sorted_tables):
            connection.execute(table.delete())
    with SessionLocal() as db:
        for phone, name, label in [
            ("15819452836", "平台管理员", "platform_admin"),
            ("13431592836", "时隙管理员", "company_admin"),
            ("15976936554", "时隙摄影师", "photographer"),
        ]:
            password = secrets.token_urlsafe(24)
            user = User(
                name=name, role="client", phone="+86" + phone, password_hash=hash_password(password)
            )
            db.add(user)
            db.flush()
            db.add(
                PhoneIdentity(
                    phone=user.phone,
                    user_id=user.id,
                    verified_at=utcnow(),
                    verification_method="controlled_fixture",
                )
            )
            credentials.append(
                {
                    "phone": phone,
                    "password": password,
                    "user_id": user.id,
                    "intended_identity": label,
                }
            )
        db.commit()
        provision_admin(db, AdminInput(phone="15819452836"))
    (data / "identity-accounts.dpapi").write_bytes(
        protect(json.dumps(credentials, ensure_ascii=False).encode("utf-8"))
    )
    old = data / "accounts.json"
    if old.exists():
        old.unlink()  # The validated external backup retains it.
    with sqlite3.connect(database) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert not connection.execute("PRAGMA foreign_key_check").fetchall()
        after = {
            table: connection.execute('SELECT COUNT(*) FROM "' + table + '"').fetchone()[0]
            for table in tables
        }
    report = {
        "database": database.as_posix(),
        "backup": destination.as_posix(),
        "before_revision": revision,
        "after_revision": "f3c4a7b9d10e",
        "before_counts": counts,
        "after_counts": after,
        "credentials": "Current Windows user DPAPI",
        "phone_verification": "controlled_fixture; NOT PHONE_VERIFIED",
        "old_sessions": "JWT signing key rotated before ID reuse",
        "media": "preserved",
        "company_workflow": "not yet applied",
    }
    (destination / "reset-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (
        recovery / ("latest-reset-rehearsal.json" if args.rehearse else "latest-reset.json")
    ).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Owned local reset complete; three controlled fixtures; credentials protected.")


if __name__ == "__main__":
    main()
