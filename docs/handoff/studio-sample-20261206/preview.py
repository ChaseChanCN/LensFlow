"""Run the studio sample against the normal APIs, on a dedicated loopback database."""

import argparse
import hashlib
import json
import os
import secrets
import socket
import sys
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

BUNDLE = Path(__file__).resolve().parent
ROOT = BUNDLE.parents[2]
SESSION = ROOT / ".agentwork" / BUNDLE.name
EMAIL = "studio-sample@example.com"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def stable_id(*parts):
    key = "/".join(parts)
    return uuid5(NAMESPACE_URL, f"lensflow/{BUNDLE.name}/{key}").hex


def build_catalog(manifest, assets, sources):
    categories = []
    featured = []
    for collection in manifest["collections"]:
        parent_id = stable_id("category", collection["name"])
        categories.append({"id": parent_id, "name": collection["name"], "projects": []})
        for theme in collection["themes"]:
            category_id = stable_id("category", collection["name"], theme["name"])
            project_id = stable_id("project", collection["name"], theme["name"])
            credits = "、".join(
                f"{sources[key]['author']}（{sources[key]['id']}）"
                if sources[key]["author"]
                else sources[key]["id"]
                for key in theme["photos"]
            )
            project = {
                "id": project_id,
                "name": theme["project_name"],
                "introduction": (
                    theme["introduction"] + "\n\n网络示意图 · Pexels " + credits + "。"
                ),
                "shooting_guide": theme["shooting_guide"],
                "delivery_notes": theme["delivery_notes"],
                "plan": theme["plan"],
                "sample_asset_ids": [assets[key] for key in theme["photos"]],
                "listed": True,
            }
            categories.append(
                {
                    "id": category_id,
                    "name": theme["name"],
                    "parent_id": parent_id,
                    "projects": [project],
                }
            )
            if theme["name"] == collection["featured"]:
                featured.append(project_id)
    return {
        "introduction": manifest["introduction"],
        "notice": manifest["notice"],
        "modules": ["introduction", "catalog", "featured", "notice", "gallery"],
        "gallery_asset_ids": [assets[key] for key in manifest["gallery"]],
        "featured_project_ids": featured,
        "categories": categories,
    }


def prepare_sources():
    manifest = read_json(BUNDLE / "catalog.json")
    photos = read_json(BUNDLE / "photo-sources.json")
    sources = {item["key"]: item for item in photos}
    assets = BUNDLE / "assets"
    if len(sources) != len(photos):
        raise ValueError("Photo keys must be unique")
    for key, photo in sources.items():
        if (
            photo["filename"] != key + ".jpg"
            or Path(photo["filename"]).name != photo["filename"]
        ):
            raise ValueError("Invalid asset name")
        if not (assets / photo["filename"]).is_file():
            raise FileNotFoundError(photo["filename"])
    return manifest, sources


def seed(db, manifest, sources, password):
    from app.core.security import hash_password
    from app.models.company import Company, CompanyMembership
    from app.models.email_identity import EmailIdentity
    from app.models.sms_auth import PhoneIdentity
    from app.models.studio_storefront import StudioStorefront, StudioStorefrontAsset
    from app.models.user import User
    from app.schemas.studio_storefront import SaveStorefront
    from app.services import studio_storefront as stores
    from app.services.customer_workflow import utcnow

    admin = db.query(User).filter_by(email=EMAIL).one_or_none()
    if admin is None:
        admin = User(
            name="样本门店管理员",
            email=EMAIL,
            role="photographer",
            password_hash=hash_password(password),
        )
        db.add(admin)
        db.flush()
        db.add(
            PhoneIdentity(
                phone="+8613800138000",
                user_id=admin.id,
                verified_at=utcnow(),
                verification_method="controlled_fixture",
            )
        )
        db.add(
            EmailIdentity(
                id=uuid4().hex, email=EMAIL, user_id=admin.id, verified_at=utcnow()
            )
        )
        company = Company(
            name=manifest["studio_name"],
            normalized_name=manifest["studio_name"].casefold(),
            founder_user_id=admin.id,
            status="approved",
            description="隔离演示门店 · 全品类样本",
        )
        db.add(company)
        db.flush()
        db.add(
            CompanyMembership(
                company_id=company.id,
                user_id=admin.id,
                role="company_admin",
                status="active",
            )
        )
        db.commit()
    else:
        company = db.query(Company).filter_by(founder_user_id=admin.id).one()
    if company.name != manifest["studio_name"]:
        raise ValueError("The isolated database belongs to a different sample")
    row = db.get(StudioStorefront, company.id)
    if row is not None:
        return company.id

    # Reuse uploaded files if the program stopped before committing the catalog.
    registered = {}
    for asset in db.query(StudioStorefrontAsset).filter_by(company_id=company.id):
        blob = stores.read_asset(db, company.id, asset.id)
        registered[hashlib.sha256(blob).digest()] = asset.id
    asset_ids = {}
    for key, photo in sources.items():
        content = stores.normalize_sample(
            (BUNDLE / "assets" / photo["filename"]).read_bytes()
        )
        digest = hashlib.sha256(content).digest()
        if digest not in registered:
            registered[digest] = stores.upload_asset(db, company.id, content)
        asset_ids[key] = registered[digest]
    request = SaveStorefront(
        expected_revision=0,
        publish=True,
        catalog=build_catalog(manifest, asset_ids, sources),
    )
    stores.save_workspace(db, company.id, request, actor_id=admin.id)
    return company.id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5197)
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Validate the bundle without opening a database",
    )
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Port must be in the range 1024–65535")
    sys.path.insert(0, str(ROOT / "backend"))
    manifest, sources = prepare_sources()
    from app.schemas.studio_storefront import StorefrontCatalog

    catalog = StorefrontCatalog.model_validate(
        build_catalog(
            manifest, {key: stable_id("asset", key) for key in sources}, sources
        )
    )
    if args.validate:
        print(
            json.dumps(
                {
                    "categories": len(catalog.categories),
                    "projects": sum(
                        len(category.projects) for category in catalog.categories
                    ),
                    "photos": len(sources),
                }
            )
        )
        return

    dist = (ROOT / "frontend" / "dist").resolve()
    if not (dist / "index.html").is_file():
        raise RuntimeError("Build the Web workspace before starting the preview")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", args.port))
        SESSION.mkdir(parents=True, exist_ok=True)
        database = (SESSION / "sample.sqlite").resolve()
        storage = (SESSION / "uploads").resolve()
        if database.parent != SESSION.resolve() or storage.parent != SESSION.resolve():
            raise RuntimeError("Preview persistence must stay inside its workspace")
        os.environ.update(
            {
                "APP_ENV": "test",
                "APP_DEBUG": "false",
                "DB_TYPE": "sqlite",
                "DB_SQLITE_PATH": str(database),
                "STORAGE_TYPE": "local",
                "STORAGE_LOCAL_PATH": str(storage),
                "JWT_SECRET_KEY": secrets.token_hex(48),
                "SMS_ENABLED": "false",
                "WECHAT_AUTH_ENABLED": "false",
                "STAGING_SYNTHETIC_LOGIN_ENABLED": "false",
                "NOTIFICATIONS_ENABLED": "false",
                "BARK_DEVICE_KEY": "",
                "WECHAT_WORK_WEBHOOK_URL": "",
            }
        )

        import uvicorn
        from alembic import command
        from alembic.config import Config
        from app.core.config import settings
        from app.core.database import SessionLocal, engine
        from app.main import app
        from starlette.responses import FileResponse

        if (
            settings.app_env != "test"
            or Path(engine.url.database).resolve() != database
        ):
            raise RuntimeError("Failed to isolate the sample database")
        config = Config(str(ROOT / "backend" / "alembic.ini"))
        config.set_main_option("script_location", str(ROOT / "backend" / "alembic"))
        command.upgrade(config, "head")

        credentials = SESSION / "preview-account.json"
        if not credentials.exists():
            credentials.write_text(
                json.dumps(
                    {
                        "email": EMAIL,
                        "password": secrets.token_urlsafe(20),
                    }
                )
                + "\n",
                encoding="utf-8",
            )
        with SessionLocal() as db:
            company_id = seed(db, manifest, sources, read_json(credentials)["password"])

        @app.get("/{spa_path:path}", include_in_schema=False)
        def serve_frontend(spa_path: str):
            requested = (dist / spa_path).resolve()
            if requested.is_relative_to(dist) and requested.is_file():
                return FileResponse(requested)
            return FileResponse(dist / "index.html")

        origin = f"http://127.0.0.1:{args.port}"
        print(
            json.dumps(
                {
                    "workbench": origin + "/company/storefront",
                    "api_base": origin + "/api/v1",
                    "company_id": company_id,
                    "credentials": str(credentials),
                }
            ),
            flush=True,
        )
        try:
            uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(
                sockets=[listener]
            )
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
