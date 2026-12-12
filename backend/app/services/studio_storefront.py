"""Publishing and booking share the company lock and the same public catalog."""

import logging
from datetime import timezone
from hashlib import sha256
from io import BytesIO
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import ValidationError
from sqlalchemy import text

from app.core.exceptions import (
    AppException,
    ConflictException,
    NotFoundException,
    ValidationException,
)
from app.models.company import Company
from app.models.studio_storefront import (
    StudioStorefront,
    StudioStorefrontActivity,
    StudioStorefrontAsset,
)
from app.schemas.studio_storefront import (
    BookedProject,
    CatalogCategory,
    CatalogProject,
    StorefrontCatalog,
)
from app.services.storage import get_storage
from app.services.tenancy import approved_company, company_admin

logger = logging.getLogger(__name__)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_STUDIO_ASSETS = 600


def admin_company(db, user, *, write=False):
    company_id = company_admin(db, user).company_id
    if write:
        if db.get_bind().dialect.name == "sqlite":
            # SQLite has no SELECT FOR UPDATE. Acquire its writer lock before reading the draft.
            db.execute(text("UPDATE companies SET id=id WHERE id=:id"), {"id": company_id})
        approved_company(db, company_id, lock=True)
        company_admin(db, user)
    return company_id


def public_catalog(db, company_id):
    row = (
        db.query(StudioStorefront.published)
        .select_from(Company)
        .outerjoin(StudioStorefront, StudioStorefront.company_id == Company.id)
        .filter(Company.id == company_id, Company.status == "approved")
        .first()
    )
    if row is None:
        raise NotFoundException("Studio")
    return StorefrontCatalog.model_validate(row.published or {})


def published_project(db, company_id, project_id):
    category, project = project_entry(public_catalog(db, company_id), project_id)
    if project is None:
        raise NotFoundException("Shoot project")
    return category, project


def project_entry(catalog, project_id):
    for category in catalog.categories:
        for project in category.projects:
            if project.id == project_id:
                return category, project
    return None, None


def project_snapshot(category, project):
    return BookedProject(
        id=project.id,
        name=project.name,
        category=category.name,
        plan=project.plan,
        introduction=project.introduction,
        shooting_guide=project.shooting_guide,
        delivery_notes=project.delivery_notes,
    )


def project_version(snapshot):
    return sha256(snapshot.model_dump_json().encode()).hexdigest()[:32]


def reachable_bookings(catalog):
    featured = set(catalog.featured_project_ids) if "featured" in catalog.modules else set()
    return any(
        project.listed and ("catalog" in catalog.modules or project.id in featured)
        for category in catalog.categories
        for project in category.projects
    )


def booking_project(db, company_id, project_id, title, version=None):
    category, project = project_entry(public_catalog(db, company_id), project_id)
    if project is None or not project.listed:
        raise AppException(
            "SHOOT_PROJECT_UNAVAILABLE",
            "该项目已下架或不可预约，请返回门店重新选择。",
            status_code=422,
        )
    snapshot = project_snapshot(category, project)
    if snapshot.name != title or (version is not None and version != project_version(snapshot)):
        raise AppException(
            "SHOOT_PROJECT_CHANGED", "拍摄方案有更新，请重新核对后预约。", status_code=422
        )
    return snapshot


def asset_ids(catalog, *, public=False):
    ids = {
        asset_id
        for category in catalog.categories
        for project in category.projects
        for asset_id in project.sample_asset_ids
    }
    if catalog.cover_asset_id and (not public or "cover" in catalog.modules):
        ids.add(catalog.cover_asset_id)
    if not public or "gallery" in catalog.modules:
        ids.update(catalog.gallery_asset_ids)
    return ids


def publishable_catalog(catalog):
    categories = [
        category.model_copy(
            update={
                "projects": [
                    project
                    for project in category.projects
                    if project.listed and not project.retired
                ],
            }
        )
        for category in catalog.categories
    ]
    public = public_categories(catalog, categories)
    for category in public.categories:
        for project in category.projects:
            validate_listed_project(project, category.name)
    return public


def replace_categories(catalog, categories):
    try:
        return StorefrontCatalog.model_validate(
            {
                **catalog.model_dump(exclude={"categories"}),
                "categories": categories,
            }
        )
    except ValidationError as error:
        raise ValidationException(error.errors()[0]["msg"].removeprefix("Value error, ")) from None


def public_categories(catalog, categories):
    needed = {category.parent_id for category in categories if category.projects}
    visible = [category for category in categories if category.projects or category.id in needed]
    if any(not category.name for category in visible):
        raise ValidationException("请填写将公开展示的分类名称")
    names = {(category.parent_id, category.name.casefold()) for category in visible}
    if len(names) != len(visible):
        raise ValidationException("同级公开分类的名称不能重复")
    return replace_categories(catalog, visible)


def validate_listed_project(project: CatalogProject, category_name: str):
    if not project.name or not project.introduction or not project.shooting_guide:
        label = project.name or category_name
        raise ValidationException(f"请补齐「{label}」的项目名称、介绍及拍摄说明")
    if not project.sample_asset_ids:
        raise ValidationException(f"请为「{project.name}」上传至少一张样片")


def workspace(db, company_id):
    row = db.get(StudioStorefront, company_id)
    assets = (
        db.query(StudioStorefrontAsset.id)
        .filter_by(company_id=company_id)
        .order_by(StudioStorefrontAsset.id)
        .all()
    )
    activity = (
        db.query(StudioStorefrontActivity)
        .filter_by(company_id=company_id)
        .order_by(StudioStorefrontActivity.revision.desc())
        .limit(20)
        .all()
    )
    return {
        "revision": row.revision if row else 0,
        "draft": StorefrontCatalog.model_validate(row.draft if row else {}).model_dump(),
        "published": StorefrontCatalog.model_validate(row.published).model_dump()
        if row and row.published is not None
        else None,
        "asset_ids": [asset.id for asset in assets],
        "activity": [
            {
                "revision": item.revision,
                "actor_id": item.actor_id,
                "action": item.action,
                "label": item.label,
                "created_at": item.created_at.replace(tzinfo=timezone.utc),
            }
            for item in activity
        ],
    }


def workspace_at_revision(db, company_id, expected_revision):
    row = db.get(StudioStorefront, company_id, populate_existing=True)
    current_revision = row.revision if row else 0
    if expected_revision != current_revision:
        raise ConflictException("另一处已保存门店，请先重新载入最新版本。")
    return row


def commit_workspace(db, row, revision, *, actor_id=None, action=None, label=None):
    row.revision = revision + 1
    if action is not None:
        db.add(
            StudioStorefrontActivity(
                company_id=row.company_id,
                revision=row.revision,
                actor_id=actor_id,
                action=action,
                label=label,
            )
        )
    db.flush()
    result = workspace(db, row.company_id)
    db.commit()
    return result


def validate_assets(db, company_id, referenced):
    if referenced and db.query(StudioStorefrontAsset).filter(
        StudioStorefrontAsset.company_id == company_id, StudioStorefrontAsset.id.in_(referenced)
    ).count() != len(referenced):
        raise ValidationException("部分图片已移除或不属于此门店，请重新选择")


def editable_workspace(db, company_id, revision):
    row = workspace_at_revision(db, company_id, revision)
    if row is None:
        row = StudioStorefront(company_id=company_id, draft={})
        db.add(row)
    return (
        row,
        StorefrontCatalog.model_validate(row.draft),
        StorefrontCatalog.model_validate(row.published or {}),
    )


def save_workspace(db, company_id, request, *, actor_id=None):
    row, _, _ = editable_workspace(db, company_id, request.expected_revision)
    validate_assets(db, company_id, asset_ids(request.catalog))
    published = publishable_catalog(request.catalog) if request.publish else None
    row.draft = request.catalog.model_dump()
    if published is not None:
        row.published = published.model_dump()
    return commit_workspace(
        db,
        row,
        request.expected_revision,
        actor_id=actor_id,
        action="publish_storefront" if request.publish and actor_id else None,
        label="门店",
    )


def ensure_category(catalog, category, source):
    by_id = {item.id: item for item in catalog.categories}
    needed = {category.id, category.parent_id}
    extra = [
        item.model_copy(update={"projects": []})
        for item in source.categories
        if item.id in needed and item.id not in by_id
    ]
    return replace_categories(catalog, [*catalog.categories, *extra]) if extra else catalog


def put_project(catalog, project_id, category_id=None, project=None):
    categories = []
    for category in catalog.categories:
        projects = []
        inserted = False
        for existing in category.projects:
            if existing.id != project_id:
                projects.append(existing)
            elif category.id == category_id and project is not None:
                projects.append(project)
                inserted = True
        if category.id == category_id and project is not None and not inserted:
            projects.append(project)
        categories.append(category.model_copy(update={"projects": projects}))
    return replace_categories(catalog, categories)


def save_project(db, company_id, project_id, request, actor_id):
    row, draft, public = editable_workspace(db, company_id, request.expected_revision)
    category = next((item for item in draft.categories if item.id == request.category_id), None)
    _, existing = project_entry(draft, project_id)
    _, published = project_entry(public, project_id)
    if request.project.id != project_id or category is None or not category.name:
        raise ValidationException("请先保存项目所属的拍摄分类")
    if existing and existing.retired == "archived":
        raise ValidationException("请先将项目从归档恢复到草稿")
    validate_assets(db, company_id, set(request.project.sample_asset_ids))
    project = request.project.model_copy(
        update={
            "listed": published.listed if published else request.publish,
            "retired": None if request.publish else (existing.retired if existing else None),
        }
    )
    draft = put_project(draft, project_id, category.id, project)
    row.draft = draft.model_dump()
    if request.publish:
        validate_listed_project(project, category.name)
        if not any(item.id == category.id for item in public.categories) and published:
            without_project = put_project(public, project_id)
            public = public_categories(without_project, without_project.categories)
        public = ensure_category(public, category, draft)
        public = put_project(public, project_id, category.id, project)
        row.published = public_categories(public, public.categories).model_dump()
    return commit_workspace(
        db,
        row,
        request.expected_revision,
        actor_id=actor_id,
        action="publish_project" if request.publish else None,
        label=project.name,
    )


def change_project_availability(db, company_id, project_id, request, actor_id):
    row, draft, public = editable_workspace(db, company_id, request.expected_revision)
    draft_category, project = project_entry(draft, project_id)
    live_category, live = project_entry(public, project_id)
    action = request.action
    if action in ("pause", "resume", "withdraw") and live is None:
        raise NotFoundException("Published shoot project")
    if project is None and live is None:
        raise NotFoundException("Shoot project")
    if action == "restore" and (not project or project.retired != "archived"):
        raise ValidationException("该项目不在归档中")
    if project is None:
        draft = ensure_category(draft, live_category, public)
        draft_category, project = live_category, live
    if action in ("pause", "resume"):
        listed = action == "resume"
        public = put_project(
            public, project_id, live_category.id, live.model_copy(update={"listed": listed})
        )
        project = project.model_copy(update={"listed": listed})
    else:
        retired = {"withdraw": "withdrawn", "archive": "archived", "restore": None}[action]
        project = project.model_copy(update={"retired": retired, "listed": False})
        if live:
            public = put_project(public, project_id)
    row.draft = put_project(draft, project_id, draft_category.id, project).model_dump()
    if row.published is not None:
        row.published = public_categories(public, public.categories).model_dump()
    return commit_workspace(
        db,
        row,
        request.expected_revision,
        actor_id=actor_id,
        action=action + "_project",
        label=project.name or "未命名项目",
    )


def save_categories(db, company_id, request, actor_id):
    row, draft, public = editable_workspace(db, company_id, request.expected_revision)
    before = {category.id: category for category in draft.categories}
    edited = []
    for placement in request.categories:
        projects = {
            project.id: project
            for project in before.pop(placement.id, CatalogCategory(id=placement.id)).projects
        }
        if set(placement.project_ids) != projects.keys() or not placement.name:
            raise ValidationException("请填写分类名称，并保留分类中已有的项目")
        edited.append(
            CatalogCategory(
                id=placement.id,
                name=placement.name,
                parent_id=placement.parent_id,
                projects=[projects[project_id] for project_id in placement.project_ids],
            )
        )
    if any(category.projects for category in before.values()):
        raise ValidationException("请先调整分类下项目的归属")
    draft = replace_categories(draft, edited)
    row.draft = draft.model_dump()
    if request.publish:
        live = {category.id: category for category in public.categories}
        reordered = []
        for category in draft.categories:
            previous = live.pop(category.id, None)
            projects = {project.id: project for project in previous.projects} if previous else {}
            ordered = [projects.pop(item.id) for item in category.projects if item.id in projects]
            reordered.append(
                category.model_copy(update={"projects": [*ordered, *projects.values()]})
            )
        row.published = public_categories(public, [*reordered, *live.values()]).model_dump()
    return commit_workspace(
        db,
        row,
        request.expected_revision,
        actor_id=actor_id,
        action="publish_categories" if request.publish else None,
        label="分类与陈列",
    )


def save_design(db, company_id, request, actor_id):
    row, draft, public = editable_workspace(db, company_id, request.expected_revision)
    design = request.design.model_dump()
    validate_assets(
        db, company_id, {design["cover_asset_id"], *design["gallery_asset_ids"]} - {None}
    )
    row.draft = draft.model_copy(update=design).model_dump()
    if request.publish:
        live_ids = {project.id for category in public.categories for project in category.projects}
        if (
            "featured" in request.design.modules
            and not set(request.design.featured_project_ids) <= live_ids
        ):
            raise ValidationException("请选择公开展示中的项目作为精选")
        row.published = public.model_copy(update=design).model_dump()
    return commit_workspace(
        db,
        row,
        request.expected_revision,
        actor_id=actor_id,
        action="publish_design" if request.publish else None,
        label="门店装修",
    )


def pause_project(db, company_id, project_id, expected_revision):
    row = workspace_at_revision(db, company_id, expected_revision)
    if row is None or row.published is None:
        raise NotFoundException("Published shoot project")
    public = StorefrontCatalog.model_validate(row.published)
    if project_entry(public, project_id)[1] is None:
        raise NotFoundException("Published shoot project")
    public = put_project(public, project_id)

    # This action operates on the live snapshot. Only the matching draft's availability changes.
    draft = StorefrontCatalog.model_validate(row.draft)
    for category in draft.categories:
        for project in category.projects:
            if project.id == project_id:
                project.listed = False
    row.published = public_categories(public, public.categories).model_dump()
    row.draft = draft.model_dump()
    return commit_workspace(db, row, expected_revision)


def normalize_sample(raw):
    if not raw or len(raw) > MAX_UPLOAD_BYTES:
        raise ValidationException("请选择 10 MB 以内的 JPG、PNG 或 WebP 图片")
    try:
        with Image.open(BytesIO(raw)) as source:
            if (
                source.format not in {"JPEG", "PNG", "WEBP"}
                or getattr(source, "is_animated", False)
                or source.width * source.height > 24_000_000
            ):
                raise ValueError
            source.load()
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((1800, 1800))
            output = BytesIO()
            image.save(output, format="JPEG", quality=88, optimize=True)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ValidationException("图片无法读取，请使用静态 JPG、PNG 或 WebP 图片") from None


def upload_asset(db, company_id, content):
    if (
        db.query(StudioStorefrontAsset).filter_by(company_id=company_id).count()
        >= MAX_STUDIO_ASSETS
    ):
        raise ValidationException("门店图片已达上限，请先清理未使用的图片")
    storage = get_storage()
    asset_id = uuid4().hex
    key = storage.save("studio-" + asset_id + ".jpg", content, "image/jpeg")
    db.add(
        StudioStorefrontAsset(
            id=asset_id, company_id=company_id, storage_key=key, size_bytes=len(content)
        )
    )
    try:
        db.commit()
    except Exception:
        # A failed commit can have reached the database. Retain its file if the outcome is unknown.
        logger.exception("Could not confirm storage registration for storefront asset %s", asset_id)
        raise
    return asset_id


def read_asset(db, company_id, asset_id):
    asset = db.query(StudioStorefrontAsset).filter_by(company_id=company_id, id=asset_id).first()
    if asset is None:
        raise NotFoundException("Studio image")
    try:
        with get_storage().open_read(asset.storage_key) as source:
            content = source.read(asset.size_bytes + 1)
    except (FileNotFoundError, OSError):
        raise NotFoundException("Studio image") from None
    if len(content) != asset.size_bytes:
        raise NotFoundException("Studio image")
    return content


def delete_asset(db, company_id, asset_id):
    asset = db.query(StudioStorefrontAsset).filter_by(company_id=company_id, id=asset_id).first()
    if asset is None:
        raise NotFoundException("Studio image")
    row = db.get(StudioStorefront, company_id, populate_existing=True)
    if row and any(
        asset_id in asset_ids(StorefrontCatalog.model_validate(snapshot))
        for snapshot in (row.draft, row.published)
        if snapshot is not None
    ):
        raise ConflictException("该图片仍在门店草稿或已发布内容中使用。")
    key = asset.storage_key
    db.delete(asset)
    db.commit()
    try:
        if not get_storage().delete(key):
            logger.warning("Could not remove storage for storefront asset %s", asset_id)
    except OSError:
        logger.exception("Could not remove storage for storefront asset %s", asset_id)
