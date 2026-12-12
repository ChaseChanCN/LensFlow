"""Versioned parameters for non-destructive JPEG editing."""

from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    TypeAdapter,
    field_validator,
    model_serializer,
    model_validator,
)


class EditParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    exposure_ev: Annotated[float, Field(strict=True, allow_inf_nan=False, ge=-2, le=2)] = 0
    contrast: Annotated[float, Field(strict=True, allow_inf_nan=False, ge=-100, le=100)] = 0
    saturation: Annotated[float, Field(strict=True, allow_inf_nan=False, ge=-100, le=100)] = 0

    @field_validator("schema_version", mode="before")
    @classmethod
    def integer_version(cls, value):
        if type(value) is not int:
            raise ValueError("schema_version must be an integer")
        return value


UnitFloat = Annotated[float, Field(strict=True, allow_inf_nan=False, ge=0, le=1)]


class CropRectangle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: UnitFloat
    y: UnitFloat
    width: Annotated[float, Field(strict=True, allow_inf_nan=False, gt=0, le=1)]
    height: Annotated[float, Field(strict=True, allow_inf_nan=False, gt=0, le=1)]

    @model_validator(mode="after")
    def inside_image(self):
        if self.x + self.width > 1 or self.y + self.height > 1:
            raise ValueError("Crop must lie inside the transformed image")
        return self


class GeometryParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rotation_quadrants: Annotated[int, Field(strict=True, ge=0, le=3)] = 0
    flip_horizontal: Annotated[bool, Field(strict=True)] = False
    flip_vertical: Annotated[bool, Field(strict=True)] = False
    crop: CropRectangle | None = None


class EditParametersV2(EditParameters):
    schema_version: Literal[2] = 2
    geometry: GeometryParameters = Field(default_factory=GeometryParameters)


class GeometryParametersV3(GeometryParameters):
    straighten_degrees: Annotated[float, Field(strict=True, allow_inf_nan=False, ge=-45, le=45)] = 0

    @model_serializer(mode="wrap")
    def serialize_geometry(self, handler):
        result = handler(self)
        if self.straighten_degrees == 0:
            result.pop("straighten_degrees", None)
        return result


Adjustment = Annotated[int, Field(strict=True, ge=-100, le=100)]
Amount = Annotated[int, Field(strict=True, ge=0, le=100)]
Hue = Annotated[int, Field(strict=True, ge=0, le=360)]
CurveChannel = Literal["rgb", "red", "green", "blue"]
CurvePoints = tuple[Amount, Amount, Amount, Amount, Amount]
CURVE_POINT_LIMIT = 24
CURVE_MIN_DISTANCE = 0.001
ColorBand = Literal["red", "orange", "yellow", "green", "aqua", "blue", "purple", "magenta"]
ToneBand = Literal["shadows", "midtones", "highlights"]


class CurvePoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: UnitFloat
    y: UnitFloat


class FreeCurve(BaseModel):
    model_config = ConfigDict(extra="forbid")
    points: Annotated[list[CurvePoint], Field(min_length=2, max_length=CURVE_POINT_LIMIT)]

    @model_validator(mode="after")
    def valid_inputs(self):
        if self.points[0].x != 0 or self.points[-1].x != 1:
            raise ValueError("Curve input endpoints must be 0 and 1")
        if any(
            right.x - left.x < CURVE_MIN_DISTANCE - 1e-9
            for left, right in zip(self.points, self.points[1:])
        ):
            raise ValueError("Curve inputs must increase without overlapping")
        return self


class ColorMix(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hue: Adjustment = 0
    saturation: Adjustment = 0
    luminance: Adjustment = 0


Byte = Annotated[int, Field(strict=True, ge=0, le=255)]
POINT_COLOR_LIMIT = 6


def chromatic_rgb(rgb):
    if max(rgb) - min(rgb) < 8:
        raise ValueError("Point color requires a chromatic sample")
    return rgb


ChromaticRGB = Annotated[tuple[Byte, Byte, Byte], AfterValidator(chromatic_rgb)]


class PointColor(ColorMix):
    rgb: ChromaticRGB
    range: Amount = 50


class ColorGrade(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hue: Hue = 0
    saturation: Amount = 0


class LocalMask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    feather: Annotated[int, Field(strict=True, ge=5, le=100)]
    exposure_ev: Annotated[float, Field(strict=True, allow_inf_nan=False, ge=-2, le=2)]
    temperature: Adjustment


class LinearMask(LocalMask):
    angle: Hue
    position: Amount


class RadialMask(LocalMask):
    center_x: Amount
    center_y: Amount
    radius_x: Annotated[int, Field(strict=True, ge=5, le=100)]
    radius_y: Annotated[int, Field(strict=True, ge=5, le=100)]
    angle: Hue
    invert: Annotated[bool, Field(strict=True)] = False


class LuminanceMask(LocalMask):
    lower: Amount
    upper: Amount
    invert: Annotated[bool, Field(strict=True)] = False

    @model_validator(mode="after")
    def ordered_bounds(self):
        if self.lower >= self.upper:
            raise ValueError("Luminance mask lower bound must be below its upper bound")
        return self


class ColorRangeMask(LocalMask):
    samples: Annotated[list[ChromaticRGB], Field(min_length=1, max_length=POINT_COLOR_LIMIT)]
    range: Amount = 50
    invert: Annotated[bool, Field(strict=True)] = False


class BrushPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: UnitFloat
    y: UnitFloat


class BrushStroke(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["paint", "erase"]
    size: Annotated[int, Field(strict=True, ge=1, le=36)]
    feather: Annotated[int, Field(strict=True, ge=5, le=100)]
    flow: Annotated[int, Field(strict=True, ge=1, le=100)]
    density: Annotated[int, Field(strict=True, ge=1, le=100)] = 100
    auto_mask: Annotated[int, Field(strict=True, ge=1, le=100)] | None = None
    points: Annotated[list[BrushPoint], Field(min_length=1, max_length=256)]

    @model_validator(mode="after")
    def controls_for_paint(self):
        if self.mode == "erase" and self.density != 100:
            raise ValueError("Brush density only applies to paint strokes")
        if self.mode == "erase" and self.auto_mask is not None:
            raise ValueError("Automatic brush masking only applies to paint strokes")
        return self


BRUSH_GROUP_LIMIT = 8
BRUSH_STROKE_LIMIT = 64
BRUSH_POINT_LIMIT = 4096


class BrushAdjustments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exposure_ev: Annotated[float, Field(strict=True, allow_inf_nan=False, ge=-2, le=2)] = 0
    temperature: Adjustment = 0


class LegacyBrushMask(BrushAdjustments):
    strokes: Annotated[list[BrushStroke], Field(min_length=1, max_length=BRUSH_STROKE_LIMIT)]


class BrushGroup(BrushAdjustments):
    id: Annotated[str, Field(strict=True, pattern=r"^[a-z0-9-]{1,48}$")]
    name: Annotated[str, Field(strict=True, min_length=1, max_length=32)]
    enabled: Annotated[bool, Field(strict=True)]
    amount: Amount = 100
    strokes: Annotated[list[BrushStroke], Field(max_length=BRUSH_STROKE_LIMIT)]

    @field_validator("name")
    @classmethod
    def nonblank_name(cls, name: str) -> str:
        if not name.strip():
            raise ValueError("Brush group name cannot be blank")
        return name


class AdvancedAdjustments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    highlights: Adjustment = 0
    shadows: Adjustment = 0
    whites: Adjustment = 0
    blacks: Adjustment = 0
    temperature: Adjustment = 0
    tint: Adjustment = 0
    vibrance: Adjustment = 0
    texture: Adjustment = 0
    clarity: Adjustment = 0
    dehaze: Adjustment = 0
    vignette: Adjustment = 0
    vignette_midpoint: Amount = 50
    vignette_feather: Amount = 50
    vignette_roundness: Adjustment = 0
    vignette_highlights: Amount = 0
    grain: Amount = 0
    grain_size: Amount = 50
    grain_roughness: Amount = 50
    glow: Amount = 0
    glow_radius: Amount = 50
    glow_threshold: Annotated[int, Field(strict=True, ge=40, le=98)] = 72
    glow_warmth: Adjustment = 0
    sharpening: Amount = 0
    sharpening_radius: Amount = 50
    sharpening_detail: Amount = 50
    sharpening_masking: Amount = 0
    luminance_noise: Amount = 0
    luminance_noise_detail: Amount = 50
    luminance_noise_contrast: Amount = 0
    color_noise: Amount = 0
    color_noise_detail: Amount = 50
    color_noise_smoothness: Amount = 0
    curves: dict[CurveChannel, CurvePoints | FreeCurve] = Field(default_factory=dict)
    mixer: dict[ColorBand, ColorMix] = Field(default_factory=dict)
    point_colors: Annotated[list[PointColor], Field(max_length=POINT_COLOR_LIMIT)] = Field(
        default_factory=list
    )
    grading: dict[ToneBand, ColorGrade] = Field(default_factory=dict)
    grading_blending: Amount = 50
    grading_balance: Adjustment = 0
    linear_mask: LinearMask | None = None
    radial_mask: RadialMask | None = None
    luminance_mask: LuminanceMask | None = None
    color_range_mask: ColorRangeMask | None = None
    brush_masks: Annotated[list[BrushGroup], Field(max_length=BRUSH_GROUP_LIMIT)] = Field(
        default_factory=list
    )

    @model_validator(mode="before")
    @classmethod
    def upgrade_legacy_brush_mask(cls, value):
        if not isinstance(value, dict) or "brush_mask" not in value:
            return value
        upgraded = {**value}
        legacy = upgraded.pop("brush_mask")
        if legacy is not None:
            groups = upgraded.get("brush_masks", [])
            if not isinstance(groups, list) or groups:
                raise ValueError("Only one brush mask format may be supplied")
            brush = LegacyBrushMask.model_validate(legacy)
            upgraded["brush_masks"] = [
                {"id": "brush-1", "name": "画笔 1", "enabled": True, **brush.model_dump()}
            ]
        return upgraded

    @field_validator("brush_masks")
    @classmethod
    def limit_brush_groups(cls, groups: list[BrushGroup]) -> list[BrushGroup]:
        if len({group.id for group in groups}) != len(groups):
            raise ValueError("Brush group IDs must be unique")
        if sum(len(group.strokes) for group in groups) > BRUSH_STROKE_LIMIT:
            raise ValueError("Brush groups exceed the total stroke limit")
        point_count = sum(len(stroke.points) for group in groups for stroke in group.strokes)
        if point_count > BRUSH_POINT_LIMIT:
            raise ValueError("Brush groups exceed the total point limit")
        return groups

    @field_validator("curves")
    @classmethod
    def monotonic_outputs(cls, curves):
        for points in curves.values():
            if isinstance(points, tuple) and any(
                left > right for left, right in zip(points, points[1:])
            ):
                raise ValueError("Curve output points must be nondecreasing")
        return curves


class EditParametersV3(EditParametersV2):
    schema_version: Literal[3]
    geometry: GeometryParametersV3 = Field(default_factory=GeometryParametersV3)
    advanced: AdvancedAdjustments


def legacy_version(value):
    if isinstance(value, dict) and "schema_version" not in value:
        return {**value, "schema_version": 1}
    return value


AnyEditParameters = Annotated[
    EditParameters | EditParametersV2 | EditParametersV3, BeforeValidator(legacy_version)
]
edit_parameters_adapter = TypeAdapter(AnyEditParameters)


def parse_edit_parameters(value):
    return edit_parameters_adapter.validate_python(value)


class ImageEditRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edit: AnyEditParameters = Field(default_factory=EditParameters)
