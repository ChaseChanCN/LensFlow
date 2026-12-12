"""Editable storefront and project fields. Images are tenant-owned asset IDs."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

STUDIO_ID_PATTERN = r"^[a-f0-9]{32}$"
AssetId = Annotated[str, StringConstraints(pattern=STUDIO_ID_PATTERN)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)]
Intro = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
StorefrontModule = Literal["introduction", "cover", "featured", "catalog", "gallery", "notice"]
MAX_CATALOG_CATEGORIES = 64
MAX_ACTIVE_PROJECTS = 64
MAX_CATALOG_RECORDS = 240


class ShootingPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quote_mode: Literal["consultation", "fixed", "starting_at"] = "consultation"
    price_fen: int | None = Field(default=None, ge=0, le=100_000_000, strict=True)
    format: Label = ""
    duration_minutes: int | None = Field(default=None, ge=1, le=1440, strict=True)
    participants: Label = ""
    makeup: ShortText = ""
    wardrobe: ShortText = ""
    retouched_count: int | None = Field(default=None, ge=0, le=1000, strict=True)
    delivery_days: int | None = Field(default=None, ge=1, le=365, strict=True)

    @model_validator(mode="after")
    def check_quote(self):
        if (self.quote_mode == "consultation") != (self.price_fen is None):
            raise ValueError("固定价和起步价须填写金额，按需求报价无需填写金额")
        return self


class BookedProject(BaseModel):
    id: AssetId
    name: Label
    category: Label
    introduction: Intro
    shooting_guide: Intro
    delivery_notes: Intro
    plan: ShootingPlan | None = None


class CatalogProject(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: AssetId
    name: Label = ""
    introduction: Intro = ""
    shooting_guide: Intro = ""
    delivery_notes: Intro = ""
    sample_asset_ids: list[AssetId] = Field(default_factory=list, max_length=6)
    listed: bool = False
    retired: Literal["withdrawn", "archived"] | None = None
    plan: ShootingPlan | None = None

    @model_validator(mode="after")
    def unique_samples(self):
        if len(self.sample_asset_ids) != len(set(self.sample_asset_ids)):
            raise ValueError("同一项目的样片不能重复")
        return self


class CatalogCategory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: AssetId
    name: Label = ""
    parent_id: AssetId | None = None
    projects: list[CatalogProject] = Field(default_factory=list, max_length=MAX_CATALOG_RECORDS)


class StorefrontDesign(BaseModel):
    model_config = ConfigDict(extra="forbid")

    introduction: Intro = ""
    address: ShortText = ""
    cover_asset_id: AssetId | None = None
    modules: list[StorefrontModule] = Field(
        default_factory=lambda: ["introduction", "cover", "catalog"], max_length=6
    )
    featured_project_ids: list[AssetId] = Field(default_factory=list, max_length=8)
    gallery_asset_ids: list[AssetId] = Field(default_factory=list, max_length=8)
    notice: Intro = ""

    @model_validator(mode="after")
    def unique_design_entries(self):
        for items in (self.modules, self.featured_project_ids, self.gallery_asset_ids):
            if len(items) != len(set(items)):
                raise ValueError("装修模块、精选项目和主题样片中的条目不能重复")
        return self


class StorefrontCatalog(StorefrontDesign):
    categories: list[CatalogCategory] = Field(
        default_factory=list, max_length=MAX_CATALOG_CATEGORIES
    )

    @model_validator(mode="after")
    def unique_entries(self):
        categories = [category.id for category in self.categories]
        projects = [project for category in self.categories for project in category.projects]
        if sum(project.retired != "archived" for project in projects) > MAX_ACTIVE_PROJECTS:
            raise ValueError(f"一个门店最多可维护 {MAX_ACTIVE_PROJECTS} 个未归档拍摄项目")
        if len(projects) > MAX_CATALOG_RECORDS:
            raise ValueError("门店拍摄项目及归档记录已达上限")
        project_ids = {project.id for project in projects}
        if len(categories) != len(set(categories)) or len(projects) != len(project_ids):
            raise ValueError("分类和项目编号不能重复")
        root_ids = {category.id for category in self.categories if category.parent_id is None}
        if any(
            category.parent_id and category.parent_id not in root_ids
            for category in self.categories
        ):
            raise ValueError("只能在一级分类下添加二级分类")
        return self


class StorefrontRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: int = Field(ge=0)


class SaveStorefront(StorefrontRevision):
    publish: bool
    catalog: StorefrontCatalog


class SaveStudioProject(StorefrontRevision):
    category_id: AssetId
    project: CatalogProject
    publish: bool = False


class ChangeProjectAvailability(StorefrontRevision):
    action: Literal["pause", "resume", "withdraw", "archive", "restore"]


class CategoryPlacement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: AssetId
    name: Label
    parent_id: AssetId | None = None
    project_ids: list[AssetId] = Field(max_length=MAX_CATALOG_RECORDS)


class SaveStudioCategories(StorefrontRevision):
    categories: list[CategoryPlacement] = Field(max_length=MAX_CATALOG_CATEGORIES)
    publish: bool = False


class SaveStudioDesign(StorefrontRevision):
    design: StorefrontDesign
    publish: bool = False
