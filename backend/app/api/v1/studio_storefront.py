"""Public storefront browsing and company-admin merchandising."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import NotFoundException
from app.deps import get_current_user
from app.models.user import User
from app.schemas.studio_storefront import (
    STUDIO_ID_PATTERN,
    ChangeProjectAvailability,
    SaveStorefront,
    SaveStudioCategories,
    SaveStudioDesign,
    SaveStudioProject,
    StorefrontRevision,
)
from app.services import studio_storefront as stores
from app.services.customer_media import HEADERS

router = APIRouter(tags=["studio storefront"])
CompanyId = Annotated[int, Path(ge=1, le=2**31 - 1)]
EntryId = Annotated[str, Path(pattern=STUDIO_ID_PATTERN)]


def image_path(company_id, asset_id):
    return f"/api/v1/studio-storefront-media/{company_id}/{asset_id}"


def image_response(content, *, public=False):
    headers = {"Cache-Control": "public, no-cache"} if public else dict(HEADERS)
    headers["X-Content-Type-Options"] = "nosniff"
    return Response(content, media_type="image/jpeg", headers=headers)


def project_card(company_id, project):
    return {
        "id": project.id,
        "name": project.name,
        "bookable": project.listed,
        "cover_path": image_path(company_id, project.sample_asset_ids[0]),
    }


@router.get("/companies/{company_id}/storefront")
def public_storefront(company_id: CompanyId, response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    catalog = stores.public_catalog(db, company_id)
    names = {category.id: category.name for category in catalog.categories}
    projects = {
        project.id: project for category in catalog.categories for project in category.projects
    }
    return {
        "company_id": company_id,
        "introduction": catalog.introduction if "introduction" in catalog.modules else "",
        "address": catalog.address if "introduction" in catalog.modules else "",
        "cover_path": image_path(company_id, catalog.cover_asset_id)
        if catalog.cover_asset_id and "cover" in catalog.modules
        else None,
        "modules": catalog.modules,
        "bookable": stores.reachable_bookings(catalog),
        "featured": [
            project_card(company_id, projects[project_id])
            for project_id in catalog.featured_project_ids
            if project_id in projects
        ]
        if "featured" in catalog.modules
        else [],
        "gallery_paths": [
            image_path(company_id, asset_id) for asset_id in catalog.gallery_asset_ids
        ]
        if "gallery" in catalog.modules
        else [],
        "notice": catalog.notice if "notice" in catalog.modules else "",
        "categories": [
            {
                "id": category.id,
                "name": category.name,
                "parent_id": category.parent_id,
                "parent_name": names.get(category.parent_id),
                "projects": [project_card(company_id, project) for project in category.projects],
            }
            for category in catalog.categories
            if category.projects
        ],
    }


@router.get("/companies/{company_id}/shoot-projects/{project_id}")
def public_project(
    company_id: CompanyId, project_id: EntryId, response: Response, db: Session = Depends(get_db)
):
    response.headers["Cache-Control"] = "no-store"
    category, project = stores.published_project(db, company_id, project_id)
    snapshot = stores.project_snapshot(category, project)
    return {
        **snapshot.model_dump(),
        "company_id": company_id,
        "bookable": project.listed,
        "booking_version": stores.project_version(snapshot),
        "sample_paths": [image_path(company_id, asset_id) for asset_id in project.sample_asset_ids],
    }


@router.get("/studio-storefront-media/{company_id}/{asset_id}")
def public_media(company_id: CompanyId, asset_id: EntryId, db: Session = Depends(get_db)):
    if asset_id not in stores.asset_ids(stores.public_catalog(db, company_id), public=True):
        raise NotFoundException("Studio image")
    return image_response(stores.read_asset(db, company_id, asset_id), public=True)


@router.get("/company/storefront")
def get_workspace(
    response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    response.headers.update(HEADERS)
    return stores.workspace(db, stores.admin_company(db, user))


@router.put("/company/storefront")
def save_workspace(
    request: SaveStorefront,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    return stores.save_workspace(
        db, stores.admin_company(db, user, write=True), request, actor_id=user.id
    )


@router.put("/company/storefront/projects/{project_id}")
def save_project(
    project_id: EntryId,
    request: SaveStudioProject,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    company_id = stores.admin_company(db, user, write=True)
    return stores.save_project(db, company_id, project_id, request, user.id)


@router.patch("/company/storefront/projects/{project_id}/availability")
def project_availability(
    project_id: EntryId,
    request: ChangeProjectAvailability,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    company_id = stores.admin_company(db, user, write=True)
    return stores.change_project_availability(db, company_id, project_id, request, user.id)


@router.put("/company/storefront/categories")
def save_categories(
    request: SaveStudioCategories,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    return stores.save_categories(db, stores.admin_company(db, user, write=True), request, user.id)


@router.put("/company/storefront/design")
def save_design(
    request: SaveStudioDesign,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    return stores.save_design(db, stores.admin_company(db, user, write=True), request, user.id)


@router.post("/company/storefront/projects/{project_id}/pause")
def pause_project(
    project_id: EntryId,
    request: StorefrontRevision,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    company_id = stores.admin_company(db, user, write=True)
    return stores.pause_project(db, company_id, project_id, request.expected_revision)


@router.post("/company/storefront/assets", status_code=201)
def upload_image(
    file: UploadFile,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    response.headers.update(HEADERS)
    stores.admin_company(db, user)
    content = stores.normalize_sample(file.file.read(stores.MAX_UPLOAD_BYTES + 1))
    company_id = stores.admin_company(db, user, write=True)
    return {"id": stores.upload_asset(db, company_id, content)}


@router.get("/company/storefront/assets/{asset_id}")
def private_media(
    asset_id: EntryId, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return image_response(stores.read_asset(db, stores.admin_company(db, user), asset_id))


@router.delete("/company/storefront/assets/{asset_id}", status_code=204)
def remove_image(
    asset_id: EntryId, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    stores.delete_asset(db, stores.admin_company(db, user, write=True), asset_id)
    return Response(status_code=204, headers=HEADERS)
