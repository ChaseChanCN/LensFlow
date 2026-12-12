"""Single disposable nonroot operator: private input, owned DB, readonly source media."""

import hashlib
import json
import os
import re
import sys


def validate_input(payload):
    if not isinstance(payload, dict) or set(payload) != {
        "settings",
        "accounts",
        "scopeEnvironment",
        "allowSyntheticDelivery",
    }:
        raise ValueError("EXACT_OPERATOR_INPUT_REQUIRED")
    env = payload["scopeEnvironment"]
    if (
        set(env)
        != {"S1_NAMESPACE", "S1_OWNER_MARKER", "S1_WORKERS", "LENSFLOW_SOURCE_SHA256"}
        or not re.fullmatch(r"lensflow_s1_[a-f0-9]{16}", env.get("S1_NAMESPACE", ""))
        or not re.fullmatch(r"s1-owned:[a-f0-9]{64}", env.get("S1_OWNER_MARKER", ""))
        or env.get("S1_WORKERS") != "1"
        or env.get("LENSFLOW_SOURCE_SHA256")
        != "0e7ea60ad62cfa66a8c0651120833d2fd185cc648a99690c2e224d3d386d80e6"
    ):
        raise ValueError("EXACT_NONSECRET_OPERATOR_ENV_REQUIRED")
    roles = {"photographer", "client", "other-photographer", "other-client"}
    accounts = payload["accounts"]
    if (
        set(accounts) != roles
        or any(
            set(row) != {"email", "role", "password"}
            or row["email"] != key + "." + env["S1_NAMESPACE"] + "@example.com"
            or row["role"] != ("client" if key.endswith("client") else "photographer")
            or not re.fullmatch(r"[a-f0-9]{48}", row["password"])
            for key, row in accounts.items()
        )
        or payload["allowSyntheticDelivery"] is not True
    ):
        raise ValueError("FOUR_APPROVED_SYNTHETIC_ACCOUNTS_REQUIRED")
    settings = payload["settings"]
    if any(
        str(settings.get(key)) != value
        for key, value in {
            "APP_ENV": "staging",
            "NOTIFICATIONS_ENABLED": "false",
            "SMS_ENABLED": "false",
            "WECHAT_AUTH_ENABLED": "false",
            "AUTH_LEGACY_PASSWORD_ENABLED": "false",
            "STAGING_SYNTHETIC_LOGIN_ENABLED": "true",
            "DB_PG_NAME": env["S1_NAMESPACE"] + "_app",
            "DB_PG_USER": env["S1_NAMESPACE"] + "_app",
            "DB_PG_HOST": "db",
            "DB_POOL_SIZE": "2",
            "DB_MAX_OVERFLOW": "0",
        }.items()
    ):
        raise ValueError("EXACT_OWNED_OPERATOR_SETTINGS_REQUIRED")


def run(payload):
    validate_input(payload)
    # Settings receives secrets in RAM from stdin, never host env/argv or public output.
    from app.core import config

    values = payload["settings"]
    settings = config.Settings(
        _env_file=None, **{key.lower(): value for key, value in values.items()}
    )
    config.settings = settings
    os.environ.update(payload["scopeEnvironment"])
    from app.core.database import SessionLocal
    from app.core.security import hash_password
    from app.core.staging import validate_staging
    from app.models.order import Order
    from app.models.photo import Photo
    from app.models.user import User
    from app.services.staging_synthetic_auth import (
        database_identity,
        synthetic_accounts,
    )
    from app.services.storage import get_storage
    from sqlalchemy import func, select, text

    owned = validate_staging(settings)
    expected_identity = (
        settings.db_pg_name,
        settings.db_pg_user,
        settings.db_pg_user,
        payload["scopeEnvironment"]["S1_OWNER_MARKER"],
        False,
    )
    accounts = payload["accounts"]
    if {row["email"]: row["role"] for row in accounts.values()} != synthetic_accounts(
        owned["namespace"]
    ):
        raise ValueError("FOUR_SYNTHETIC_ACCOUNTS_REQUIRED")
    with SessionLocal() as db:
        if (
            database_identity(db) != expected_identity
            or db.scalar(select(func.count()).select_from(User)) != 0
        ):
            raise ValueError("NEW_OWNED_EMPTY_USER_TABLE_REQUIRED")
        for row in accounts.values():
            db.add(
                User(
                    email=row["email"],
                    name="SYNTHETIC_S1_V3",
                    role=row["role"],
                    password_hash=hash_password(row["password"]),
                )
            )
        db.commit()

    def hashes(ids):
        if (
            len(ids) != 2
            or len(set(ids)) != 2
            or not all(type(item) is int and item > 0 for item in ids)
        ):
            raise ValueError("BOUNDED_PHOTO_HASH_SCOPE_REQUIRED")
        result = []
        with SessionLocal() as db:
            if database_identity(db) != expected_identity:
                raise ValueError("CURRENT_DATABASE_IDENTITY_MISMATCH")
            for photo_id in ids:
                photo = db.get(Photo, photo_id)
                order = db.get(Order, photo.order_id)
                user = db.get(User, order.photographer_id)
                if (
                    synthetic_accounts(owned["namespace"]).get(user.email)
                    != "photographer"
                ):
                    raise ValueError("PHOTO_OUTSIDE_SYNTHETIC_OWNER")
                digest, length = hashlib.sha256(), 0
                with get_storage().open_read(photo.storage_key) as stream:
                    while chunk := stream.read(65536):
                        length += len(chunk)
                        if length > 2 * 1024**2:
                            raise ValueError("SOURCE_HASH_BUDGET_EXCEEDED")
                        digest.update(chunk)
                result.append(
                    {
                        "photo_id": photo_id,
                        "bytes": length,
                        "sha256": digest.hexdigest(),
                    }
                )
        return result

    import httpx

    from scripts.staging_deploy_v3.business import run as business

    with httpx.Client(
        base_url="http://proxy:8080",
        timeout=15,
        trust_env=False,
        follow_redirects=False,
        limits=httpx.Limits(max_connections=1),
    ) as client:
        result = business(
            client,
            accounts,
            hashes,
            allow_synthetic_delivery=payload["allowSyntheticDelivery"] is True,
        )
    with SessionLocal() as db:
        if database_identity(db) != expected_identity:
            raise ValueError("FINAL_DATABASE_IDENTITY_MISMATCH")
        metadata = db.execute(
            text(
                "SELECT current_database(),current_user,pg_encoding_to_char(encoding),datcollate,datctype "
                "FROM pg_database WHERE datname=current_database()"
            )
        ).one()
        revision = db.scalar(text("SELECT version_num FROM alembic_version"))
        version = db.scalar(text("SHOW server_version_num"))
        order_count = db.scalar(select(func.count()).select_from(Order))
        photo_count = db.scalar(select(func.count()).select_from(Photo))
        if revision != "d0f2a4b6c878" or not 160000 <= int(version) < 170000 or order_count != 3 or photo_count != 3:
            raise ValueError("FINAL_PG_VERSION_OR_SCHEMA_MISMATCH")
        result["database"] = {
            "database": metadata[0],
            "user": metadata[1],
            "encoding": metadata[2],
            "collation": metadata[3],
            "ctype": metadata[4],
            "revision": revision,
            "serverVersionNum": str(version),
            "ownerMarkerVerified": True,
            "applicationRoleSuperuser": False,
            "syntheticOrders": order_count, "originalPhotos": photo_count,
        }
    data = json.dumps(result, sort_keys=True, separators=(",", ":"))
    if (
        "Bearer " in data
        or "MediaGrant " in data
        or any(row["password"] in data for row in accounts.values())
    ):
        raise ValueError("CREDENTIAL_REFUSED_AT_OUTPUT_BOUNDARY")
    return data


def main():
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError("OPERATOR_INPUT_LIMIT")
        result = run(json.loads(raw))
    except Exception:  # noqa: BLE001 -- never emit SQL, connection values or raw exceptions
        print('{"status":"BOUNDED_OPERATOR_FAILED","rawDiagnosticPersisted":false}')
        return 2
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
