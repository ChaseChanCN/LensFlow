"""Verify the observed storefront and booking lifecycle over authenticated HTTP."""

from copy import deepcopy
from io import BytesIO
from uuid import uuid4

import pytest
from alembic.config import Config
from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import create_access_token
from app.models.booking import Booking
from app.models.company import Company, CompanyMembership
from app.models.user import User
from app.schemas.studio_storefront import SaveStorefront
from app.services.schema_readiness import schema_ready
from app.services.studio_storefront import save_workspace

MANAGE = "/api/v1/company/storefront"


def test_migrated_schema_accepts_a_first_draft_and_preserves_legacy_booking(tmp_path, monkeypatch):
    path = tmp_path / "storefront-migration.sqlite"
    monkeypatch.setattr(settings, "db_sqlite_path", path.as_posix())
    config = Config("alembic.ini")
    migrated = create_engine("sqlite:///" + path.as_posix())
    try:
        command.upgrade(config, "h2e6f9c3d012")
        with Session(migrated) as db:
            user = User(name="Storefront migration", role="photographer")
            db.add(user)
            db.flush()
            studio = Company(
                name="Migration studio",
                normalized_name="migration studio",
                founder_user_id=user.id,
                status="approved",
            )
            db.add(studio)
            db.flush()
            company_id = studio.id
            db.execute(
                text("""
                INSERT INTO bookings
                    (client_id, company_id, shoot_type, contact_info, status,
                     created_at, updated_at)
                VALUES (:user, :company, 'legacy portrait', 'fixture', 'pending',
                        CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
            """),
                {"user": user.id, "company": company_id},
            )
            db.commit()

        command.upgrade(config, "head")
        assert schema_ready(migrated)
        with Session(migrated) as db:
            old = db.query(Booking).one()
            assert old.shoot_type == "legacy portrait" and old.shoot_project_id is None
            assert old.shoot_project_snapshot is None
            workspace = save_workspace(
                db,
                company_id,
                SaveStorefront(
                    expected_revision=0,
                    publish=False,
                    catalog={"introduction": "First draft"},
                ),
            )
            assert workspace["revision"] == 1
            assert workspace["draft"]["introduction"] == "First draft"
    finally:
        migrated.dispose()


@pytest.fixture
def studios():
    with SessionLocal() as db:
        people = {
            name: User(name=name, role="client" if name == "customer" else "photographer")
            for name in ("owner_a", "owner_b", "staff", "customer")
        }
        db.add_all(people.values())
        db.flush()
        company_ids = {}
        for name in ("owner_a", "owner_b"):
            company = Company(
                name=name,
                normalized_name=name,
                status="approved",
                founder_user_id=people[name].id,
            )
            db.add(company)
            db.flush()
            company_ids[name] = company.id
            db.add(
                CompanyMembership(
                    company_id=company.id,
                    user_id=people[name].id,
                    role="company_admin",
                    status="active",
                )
            )
        db.add(
            CompanyMembership(
                company_id=company_ids["owner_a"],
                user_id=people["staff"].id,
                role="staff",
                status="active",
            )
        )
        db.commit()
        return company_ids, {
            name: {
                "Authorization": "Bearer " + create_access_token(str(user.id), {"role": user.role})
            }
            for name, user in people.items()
        }


def upload(client, auth):
    raw = BytesIO()
    Image.new("RGB", (240, 320), "#43607e").save(raw, "PNG")
    response = client.post(
        MANAGE + "/assets",
        headers=auth,
        files={
            "file": ("isolated.png", raw.getvalue(), "image/png"),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def catalog(asset):
    return {
        "introduction": "本地验收门店",
        "address": "门店地址",
        "cover_asset_id": None,
        "categories": [
            {
                "id": uuid4().hex,
                "name": "人像写真",
                "projects": [
                    {
                        "id": uuid4().hex,
                        "name": "自然光肖像",
                        "introduction": "适合个人写真",
                        "shooting_guide": "沟通风格后，在窗边进行拍摄",
                        "delivery_notes": "线上选片后交付六张精修照片。",
                        "sample_asset_ids": [asset],
                        "listed": True,
                    }
                ],
            }
        ],
    }


def save(client, auth, data, revision, *, publish=False):
    return client.put(
        MANAGE,
        headers=auth,
        json={
            "catalog": data,
            "expected_revision": revision,
            "publish": publish,
        },
    )


def test_only_published_catalog_and_its_assets_become_public(client, studios):
    ids, auth = studios
    root = f"/api/v1/companies/{ids['owner_a']}"
    asset = upload(client, auth["owner_a"])
    data = catalog(asset)
    project = data["categories"][0]["projects"][0]
    media = f"/api/v1/studio-storefront-media/{ids['owner_a']}/{asset}"
    project_url = root + "/shoot-projects/" + project["id"]
    assert client.get(MANAGE, headers=auth["staff"]).status_code == 403
    assert client.get(MANAGE + f"/assets/{asset}", headers=auth["owner_b"]).status_code == 404
    assert save(client, auth["owner_b"], data, 0).status_code == 422
    bad = deepcopy(data)
    bad["categories"][0]["projects"][0]["shooting_guide"] = ""
    assert save(client, auth["owner_a"], bad, 0, publish=True).status_code == 422
    saved = save(client, auth["owner_a"], data, 0)
    assert saved.status_code == 200, saved.text
    assert saved.json()["revision"] == 1 and saved.json()["published"] is None
    assert client.get(root + "/storefront").json()["categories"] == []
    assert client.get(project_url).status_code == client.get(media).status_code == 404
    assert (
        client.get(MANAGE + f"/assets/{asset}", headers=auth["owner_a"]).headers["content-type"]
        == "image/jpeg"
    )
    assert save(client, auth["owner_a"], data, 0, publish=True).status_code == 409
    published = save(client, auth["owner_a"], data, 1, publish=True)
    assert published.status_code == 200, published.text
    public = client.get(root + "/storefront").json()
    assert public["company_id"] == ids["owner_a"] and public["address"] == "门店地址"
    assert public["categories"][0]["projects"] == [
        {
            "id": project["id"],
            "name": "自然光肖像",
            "bookable": True,
            "cover_path": media,
        }
    ]
    assert client.get(project_url).json()["shooting_guide"] == project["shooting_guide"]
    assert client.get(project_url).json()["delivery_notes"] == project["delivery_notes"]
    assert client.get(media).headers["content-type"] == "image/jpeg"
    assert client.delete(MANAGE + f"/assets/{asset}", headers=auth["owner_a"]).status_code == 409

    data["categories"] = []
    assert save(client, auth["owner_a"], data, 2).status_code == 200
    assert client.get(project_url).status_code == 200
    assert save(client, auth["owner_a"], data, 3, publish=True).status_code == 200
    assert client.get(project_url).status_code == client.get(media).status_code == 404
    assert client.delete(MANAGE + f"/assets/{asset}", headers=auth["owner_a"]).status_code == 204


def test_project_booking_remains_linked_after_shop_changes(client, studios):
    ids, auth = studios
    asset = upload(client, auth["owner_a"])
    data = catalog(asset)
    shooting = data["categories"][0]["projects"][0]
    assert save(client, auth["owner_a"], data, 0, publish=True).status_code == 200
    order_url = "/api/v1/customer/service-orders"
    headers = {**auth["customer"], "Idempotency-Key": "studio.project.booking.1"}
    request = {
        "company_id": ids["owner_a"],
        "shoot_project_id": shooting["id"],
        "shoot_type": shooting["name"],
        "contact_info": "isolated studio contact",
    }

    for changes in ({"company_id": ids["owner_b"]}, {"shoot_type": "其他名称"}):
        response = client.post(order_url, headers=headers, json={**request, **changes})
        assert response.status_code == 422, response.text

    response = client.post(order_url, headers=headers, json=request)
    assert response.status_code == 201, response.text
    booked = response.json()
    assert booked["booking"]["shoot_project_id"] == shooting["id"]
    assert booked["booking"]["shoot_project_category"] == "人像写真"
    assert booked["service_order"]["shoot_type"] == "自然光肖像"

    shooting["name"] = "停用后重命名"
    shooting["listed"] = False
    assert save(client, auth["owner_a"], data, 1, publish=True).status_code == 200
    assert client.post(order_url, headers=headers, json=request).json() == booked
    assert (
        client.post(
            order_url,
            headers={**headers, "Idempotency-Key": "studio.project.booking.2"},
            json=request,
        ).json()["code"]
        == "SHOOT_PROJECT_UNAVAILABLE"
    )

    booking_url = "/api/v1/bookings/" + str(booked["booking"]["id"])
    assert (
        client.patch(booking_url, headers=auth["owner_a"], json={"shoot_type": "改名"}).status_code
        == 409
    )
    assert (
        client.patch(booking_url, headers=auth["owner_a"], json={"location": "棚内"}).status_code
        == 200
    )
    assert client.get(booking_url, headers=auth["owner_a"]).json()["shoot_type"] == "自然光肖像"
    legacy = client.post(
        order_url,
        headers={**headers, "Idempotency-Key": "studio.legacy.booking.1"},
        json={
            "company_id": ids["owner_a"],
            "shoot_type": "历史入口",
            "contact_info": "legacy contact",
        },
    )
    assert legacy.status_code == 201
    assert legacy.json()["booking"]["shoot_project_id"] is None


def test_pause_removes_only_the_selected_live_project(client, studios):
    ids, auth = studios
    updated = catalog(upload(client, auth["owner_a"]))
    projects = updated["categories"][0]["projects"]
    portrait = projects[0]
    family = {**portrait, "id": uuid4().hex, "name": "家庭纪实"}
    projects.append(family)
    assert save(client, auth["owner_a"], updated, 0, publish=True).status_code == 200

    original_intro = updated["introduction"]
    updated["introduction"] = "尚未发布的门店介绍"
    family["name"] = "尚未发布的家庭纪实"
    assert save(client, auth["owner_a"], updated, 1).status_code == 200

    action = MANAGE + f"/projects/{portrait['id']}/pause"
    assert (
        client.post(
            action,
            headers=auth["staff"],
            json={"expected_revision": 2},
        ).status_code
        == 403
    )
    assert (
        client.post(
            action,
            headers=auth["owner_b"],
            json={"expected_revision": 0},
        ).status_code
        == 404
    )
    assert (
        client.post(
            action,
            headers=auth["owner_a"],
            json={"expected_revision": 1},
        ).status_code
        == 409
    )
    paused = client.post(action, headers=auth["owner_a"], json={"expected_revision": 2})
    assert paused.status_code == 200, paused.text
    result = paused.json()
    assert result["revision"] == 3
    assert result["draft"]["introduction"] == "尚未发布的门店介绍"
    draft_projects = result["draft"]["categories"][0]["projects"]
    assert draft_projects[0]["listed"] is False
    assert draft_projects[1]["name"] == "尚未发布的家庭纪实"
    catalog_url = f"/api/v1/companies/{ids['owner_a']}"
    public = client.get(catalog_url + "/storefront").json()
    assert public["introduction"] == original_intro
    assert [item["name"] for item in public["categories"][0]["projects"]] == ["家庭纪实"]
    assert client.get(catalog_url + f"/shoot-projects/{portrait['id']}").status_code == 404
    response = client.post(
        "/api/v1/customer/service-orders",
        json={
            "company_id": ids["owner_a"],
            "shoot_project_id": portrait["id"],
            "shoot_type": portrait["name"],
            "contact_info": "隔离测试联系方式",
        },
        headers={**auth["customer"], "Idempotency-Key": "paused.project.test"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "SHOOT_PROJECT_UNAVAILABLE"


def test_project_publication_preserves_other_edits_and_booked_plan(client, studios):
    ids, auth = studios
    owner = auth["owner_a"]
    shop = f"/api/v1/companies/{ids['owner_a']}"
    data = catalog(upload(client, owner))
    category = data["categories"][0]
    portrait = category["projects"][0]
    portrait["plan"] = {"quote_mode": "fixed", "price_fen": 39800, "retouched_count": 6}
    family = {**portrait, "id": uuid4().hex, "name": "家庭纪实"}
    category["projects"].append(family)
    assert save(client, owner, data, 0).status_code == 200

    url = MANAGE + f"/projects/{portrait['id']}"
    detail = shop + f"/shoot-projects/{portrait['id']}"
    family_detail = shop + f"/shoot-projects/{family['id']}"
    form = {"category_id": category["id"], "project": portrait, "publish": True}

    assert (
        client.put(url, headers=auth["staff"], json={**form, "expected_revision": 1}).status_code
        == 403
    )
    published = client.put(url, headers=owner, json={**form, "expected_revision": 1})
    assert published.status_code == 200, published.text
    assert client.get(family_detail).status_code == 404
    assert not client.get(shop + "/storefront").json()["introduction"]
    first = client.get(detail).json()
    assert first["bookable"] is True and first["plan"]["price_fen"] == 39800

    booking_url = "/api/v1/customer/service-orders"
    booking_form = {
        "company_id": ids["owner_a"],
        "shoot_project_id": portrait["id"],
        "shoot_type": portrait["name"],
        "contact_info": "隔离测试",
        "shoot_project_version": first["booking_version"],
    }
    booked_headers = {**auth["customer"], "Idempotency-Key": "studio.lifecycle.first"}
    booked = client.post(booking_url, headers=booked_headers, json=booking_form)
    assert booked.status_code == 201, booked.text
    original = booked.json()
    assert original["booking"]["shoot_project_snapshot"]["plan"]["price_fen"] == 39800

    availability = url + "/availability"
    pause = {"action": "pause", "expected_revision": 2}
    assert client.patch(availability, headers=owner, json=pause).status_code == 200
    assert client.get(detail).json()["bookable"] is False
    assert client.get(first["sample_paths"][0]).status_code == 200
    available_headers = {**auth["customer"], "Idempotency-Key": "studio.lifecycle.second"}
    assert (
        client.post(booking_url, headers=available_headers, json=booking_form).json()["code"]
        == "SHOOT_PROJECT_UNAVAILABLE"
    )
    portrait["plan"] = {"quote_mode": "fixed", "price_fen": 49800, "retouched_count": 8}
    assert (
        client.put(
            url, headers=owner, json={**form, "publish": False, "expected_revision": 3}
        ).status_code
        == 200
    )
    resume = {"action": "resume", "expected_revision": 3}
    assert client.patch(availability, headers=owner, json=resume).status_code == 409
    resumed = client.patch(availability, headers=owner, json={**resume, "expected_revision": 4})
    assert resumed.status_code == 200, resumed.text
    assert client.get(detail).json() == first
    assert client.get(family_detail).status_code == 404
    assert client.put(url, headers=owner, json={**form, "expected_revision": 5}).status_code == 200
    assert client.get(detail).json()["plan"]["price_fen"] == 49800
    assert (
        client.post(booking_url, headers=available_headers, json=booking_form).json()["code"]
        == "SHOOT_PROJECT_CHANGED"
    )
    assert client.post(booking_url, headers=booked_headers, json=booking_form).json() == original
    detail_order = client.get(
        booking_url + "/" + original["service_order"]["id"], headers=auth["customer"]
    )
    assert detail_order.json()["shoot_project_snapshot"]["plan"]["retouched_count"] == 6

    archived = client.patch(
        availability, headers=owner, json={"action": "archive", "expected_revision": 6}
    )
    assert archived.status_code == 200, archived.text
    assert client.get(detail).status_code == 404
    assert archived.json()["activity"][0]["action"] == "archive_project"
    restored = client.patch(
        availability, headers=owner, json={"action": "restore", "expected_revision": 7}
    )
    assert restored.status_code == 200, restored.text
    assert client.get(detail).status_code == 404
    assert (
        client.get(
            booking_url + "/" + original["service_order"]["id"], headers=auth["customer"]
        ).status_code
        == 200
    )


def test_design_and_category_publication_are_scoped_to_existing_public_projects(client, studios):
    ids, auth = studios
    owner = auth["owner_a"]
    company = ids["owner_a"]
    public_path = f"/api/v1/companies/{company}/storefront"
    data = catalog(upload(client, owner))
    category = data["categories"][0]
    portrait = category["projects"][0]
    gallery = upload(client, owner)
    image_path = f"/api/v1/studio-storefront-media/{company}/{gallery}"
    assert save(client, owner, data, 0, publish=True).status_code == 200

    parent = uuid4().hex
    category_edit = {
        "expected_revision": 1,
        "publish": True,
        "categories": [
            {"id": parent, "name": "写真", "project_ids": []},
            {
                "id": category["id"],
                "name": "个人肖像",
                "parent_id": parent,
                "project_ids": [portrait["id"]],
            },
        ],
    }
    assert client.put(MANAGE + "/categories", headers=owner, json=category_edit).status_code == 200
    visible = client.get(public_path).json()
    assert visible["categories"][0]["parent_name"] == "写真"
    assert visible["categories"][0]["name"] == "个人肖像"
    assert client.get(image_path).status_code == 404
    assert client.get(f"/api/v1/studio-profiles?ids={company}").json()["items"][0][
        "has_bookable_projects"
    ]

    unpublished = {**portrait, "name": "待更新肖像"}
    assert (
        client.put(
            MANAGE + f"/projects/{portrait['id']}",
            headers=owner,
            json={"category_id": category["id"], "project": unpublished, "expected_revision": 2},
        ).status_code
        == 200
    )
    design = {
        "introduction": "门店介绍新内容",
        "modules": ["featured", "notice", "gallery", "catalog"],
        "featured_project_ids": [portrait["id"]],
        "gallery_asset_ids": [gallery],
        "notice": "到店前请确认档期。",
    }
    payload = {"design": design, "expected_revision": 3, "publish": False}
    assert client.put(MANAGE + "/design", headers=owner, json=payload).status_code == 200
    assert client.get(public_path).json() == visible
    assert client.get(image_path).status_code == 404
    applied = client.put(
        MANAGE + "/design",
        headers=owner,
        json={**payload, "expected_revision": 4, "publish": True},
    )
    assert applied.status_code == 200, applied.text
    live = client.get(public_path).json()
    assert live["modules"] == design["modules"] and live["notice"] == design["notice"]
    assert live["featured"][0]["name"] == portrait["name"]
    assert live["categories"] == visible["categories"]
    assert live["gallery_paths"] == [image_path] and client.get(image_path).status_code == 200
    assert applied.json()["draft"]["categories"][1]["projects"][0]["name"] == unpublished["name"]
