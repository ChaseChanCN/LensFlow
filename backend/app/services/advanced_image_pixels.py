"""Display-sRGB adjustments mirrored by frontend/src/utils/advancedImagePixels.ts."""

import math
from contextlib import nullcontext

import numpy as np
from PIL import Image

from app.schemas.image_edit import AdvancedAdjustments
from app.services.brush_auto_mask import make_brush_reference, needs_brush_reference
from app.services.brush_mask import brush_correction_sampler
from app.services.highlight_glow import apply_highlight_glow
from app.services.point_color import color_range_transform, point_color_transform
from app.services.tone_curve import tone_curve

_LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
_BANDS = ("red", "orange", "yellow", "green", "aqua", "blue", "purple", "magenta", "red")
_BAND_HUES = (0, 30, 60, 120, 180, 230, 275, 320, 360)
_AMOUNTS = (
    "highlights",
    "shadows",
    "whites",
    "blacks",
    "temperature",
    "tint",
    "vibrance",
    "texture",
    "clarity",
    "dehaze",
    "vignette",
    "grain",
    "sharpening",
    "luminance_noise",
    "color_noise",
)


def _smooth(low, high, value):
    t = np.clip((value - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def _grading_tint(grade):
    if grade is None or not grade.saturation:
        return np.zeros(3)
    angle = math.radians(grade.hue)
    rgb = np.cos(angle + np.array([0, -2 * math.pi / 3, 2 * math.pi / 3]))
    return (rgb - rgb @ _LUMA) * grade.saturation * 0.0014


def _neighbors(pixels, rows, columns, radius):
    left = np.maximum(columns - radius, 0)
    right = np.minimum(columns + radius, pixels.shape[1] - 1)
    top = np.maximum(rows - radius, 0)
    bottom = np.minimum(rows + radius, pixels.shape[0] - 1)
    return (
        pixels[rows[:, None], left] + pixels[rows[:, None], right] + pixels[top] + pixels[bottom]
    ) / 4


def _adjust_details(stripe, pixels, rows, edit, small, large, sharp_radius):
    columns = np.arange(pixels.shape[1])
    light = stripe @ _LUMA
    nearby = _neighbors(pixels, rows, columns, small)
    nearby_light = nearby @ _LUMA
    fine = light - nearby_light
    detail = np.zeros_like(fine)
    if edit.sharpening:
        reference = nearby_light
        if sharp_radius != small:
            lower = math.floor(sharp_radius)
            fraction = sharp_radius - lower
            start = (
                nearby_light if lower == small else _neighbors(pixels, rows, columns, lower) @ _LUMA
            )
            end = _neighbors(pixels, rows, columns, lower + 1) @ _LUMA if fraction else start
            reference = start + (end - start) * fraction
        sharp = light - reference
        masking = edit.sharpening_masking / 100
        gate = _smooth(0.016 + 0.07 * masking, 0.09 + 0.24 * masking, np.abs(sharp))
        boost = 1 + (edit.sharpening_detail - 50) * 0.012 * (1 - _smooth(0.02, 0.2, np.abs(sharp)))
        detail += sharp * edit.sharpening * 0.007 * (1 - masking * (1 - gate)) * boost
    if edit.luminance_noise:
        retain = 1 - edit.luminance_noise_contrast * 0.008 * _smooth(0.025, 0.13, np.abs(fine))
        limit = 0.18 - (edit.luminance_noise_detail - 50) * 0.002
        detail -= (
            fine * edit.luminance_noise * 0.008 * retain * (1 - _smooth(0.035, limit, np.abs(fine)))
        )
    if edit.texture or edit.clarity:
        wide = _neighbors(pixels, rows, columns, large) @ _LUMA
        detail += (nearby_light - wide) * edit.texture * 0.005
        detail += (light - wide) * edit.clarity * 0.006 * 4 * light * (1 - light)
    if edit.color_noise:
        limit = 0.2 - (edit.color_noise_detail - 50) * 0.002
        amount = edit.color_noise * 0.008 * (1 - _smooth(0.04, limit, np.abs(fine)))
        if edit.color_noise_smoothness:
            wider = _neighbors(pixels, rows, columns, small * 2)
            nearby += edit.color_noise_smoothness / 100 * (wider - nearby)
        chroma_difference = (nearby - stripe) - (nearby @ _LUMA - light)[..., None]
        stripe += amount[..., None] * chroma_difference
    stripe += detail[..., None]
    return np.clip(light + detail, 0, 1)


def _grain_noise(x, y):
    column = np.floor(x).astype(np.uint32)
    row = np.floor(y).astype(np.uint32)
    horizontal = _smooth(0, 1, x - column)
    vertical = _smooth(0, 1, y - row)

    def noise_at(x, y):
        hashed = ((x + 1) * np.uint32(0x1F123BB5)) ^ ((y + 1) * np.uint32(0x5F356495))
        hashed = (hashed ^ (hashed >> 16)) * np.uint32(0x45D9F3B)
        return (hashed ^ (hashed >> 16)).astype(np.float64) / 0xFFFFFFFF * 2 - 1

    top = noise_at(column, row) * (1 - horizontal) + noise_at(column + 1, row) * horizontal
    bottom = (
        noise_at(column, row + 1) * (1 - horizontal) + noise_at(column + 1, row + 1) * horizontal
    )
    return top * (1 - vertical) + bottom * vertical


def _mix_colors(pixels, table):
    r, g, b = np.moveaxis(pixels, -1, 0)
    maximum = np.maximum(np.maximum(r, g), b)
    minimum = np.minimum(np.minimum(r, g), b)
    chroma = maximum - minimum
    divisor = np.maximum(chroma, 0.02)
    hue = (
        np.where(
            maximum == r,
            ((g - b) / divisor + 6) % 6,
            np.where(maximum == g, (b - r) / divisor + 2, (r - g) / divisor + 4),
        )
        * 60
    )
    lightness = (maximum + minimum) / 2
    # Use a continuous hue table and constant time lookup over the eight bands.
    base_hue = hue.astype(np.intp)
    lower = table[base_hue % 360]
    adjustment = lower + (hue - base_hue)[..., None] * (table[(base_hue + 1) % 360] - lower)
    weight = _smooth(0.02, 0.18, chroma)
    headroom = 1 - np.abs(2 * lightness - 1)
    saturation = np.clip(
        chroma / np.maximum(headroom, 1e-12) * (1 + adjustment[..., 1] * weight / 100), 0, 1
    )
    lightness = np.clip(lightness + adjustment[..., 2] * weight * 0.004 * headroom, 0, 1)
    hue = (hue + adjustment[..., 0] * weight * 0.6 + 360) % 360
    amplitude = saturation * np.minimum(lightness, 1 - lightness)
    for channel, offset in enumerate((0, 8, 4)):
        k = (offset + hue / 30) % 12
        target = lightness - amplitude * np.maximum(-1, np.minimum(np.minimum(k - 3, 9 - k), 1))
        pixels[..., channel] = np.where(chroma > 0.02, target, pixels[..., channel])


def apply_advanced_pixels(
    image: Image.Image, edit: AdvancedAdjustments, *, brush_geometry: tuple[int, int] | None = None,
    brush_reference: np.ndarray | None = None,
) -> None:
    _apply_advanced_tone(image, edit, brush_geometry, brush_reference)
    if edit.glow:
        apply_highlight_glow(image, edit, brush_geometry or image.size)


def _apply_advanced_tone(
    image: Image.Image, edit: AdvancedAdjustments, brush_geometry: tuple[int, int] | None,
    brush_reference: np.ndarray | None,
) -> None:
    point_colors = point_color_transform(edit.point_colors)
    mask = edit.linear_mask
    radial = edit.radial_mask
    luminance = edit.luminance_mask
    width, height = image.size
    if brush_reference is None and needs_brush_reference(edit.brush_masks):
        brush_reference = make_brush_reference(image, brush_geometry or image.size)
    brush_weights = brush_correction_sampler(
        edit.brush_masks, brush_geometry or image.size, image.size, brush_reference
    )
    color_range = edit.color_range_mask
    color_weights = (
        color_range_transform(color_range)
        if color_range and (color_range.exposure_ev or color_range.temperature)
        else None
    )
    if not (
        any(getattr(edit, key) for key in _AMOUNTS)
        or edit.curves
        or edit.mixer
        or point_colors is not None
        or color_weights is not None
        or edit.grading
        or (mask and (mask.exposure_ev or mask.temperature))
        or (radial and (radial.exposure_ev or radial.temperature))
        or (luminance and (luminance.exposure_ev or luminance.temperature))
        or brush_weights is not None
    ):
        return
    composite_curve = tone_curve(edit.curves.get("rgb"))
    channel_curves = [tone_curve(edit.curves.get(key)) for key in ("red", "green", "blue")]
    spatial = any(
        (edit.sharpening, edit.luminance_noise, edit.color_noise, edit.texture, edit.clarity)
    )
    small = max(1, math.floor(max(width, height) / 1800 + 0.5))
    large = max(small * 2, math.floor(max(width, height) / 180 + 0.5))
    radius_offset = edit.sharpening_radius - 50
    sharp_radius = small * (1 + radius_offset * (0.012 if radius_offset < 0 else 0.035))
    halo = max(
        small if spatial else 0,
        large if edit.texture or edit.clarity else 0,
        math.ceil(sharp_radius) if edit.sharpening else 0,
        small * 2 if edit.color_noise and edit.color_noise_smoothness else 0,
    )
    x = (np.arange(width, dtype=np.float32) + 0.5) / width - 0.5
    midpoint = 0.5 + (edit.vignette_midpoint - 50) * 0.006
    feather_end = midpoint + 0.9 + (edit.vignette_feather - 50) * 0.012
    roundness = edit.vignette_roundness / 100
    vignette_x = 1 + roundness * (max(width / height, 1) - 1 if roundness >= 0 else 0.35)
    vignette_y = 1 + roundness * (max(height / width, 1) - 1 if roundness >= 0 else -0.35)
    grain_step = 1100 * 2 ** (-0.035 * edit.grain_size) / max(width, height)
    grain_x = (np.arange(width, dtype=np.float64) + 0.5) * grain_step
    roughness = edit.grain_roughness * 0.008
    if mask:
        axis_x, axis_y = math.cos(math.radians(mask.angle)), math.sin(math.radians(mask.angle))
        extent = abs(axis_x) + abs(axis_y)
        center, feather = mask.position / 100, mask.feather / 200
    if radial:
        radial_angle = math.radians(radial.angle)
        radial_sin, radial_cos = math.sin(radial_angle), math.cos(radial_angle)
        dx = x - (radial.center_x / 100 - 0.5)
    if luminance:
        low, high, fade = luminance.lower / 100, luminance.upper / 100, luminance.feather * 0.0035
        start_tone, end_tone = max(0, low - fade), min(1, high + fade)
    mix_table = None
    if any(mix.hue or mix.saturation or mix.luminance for mix in edit.mixer.values()):
        mix_table = np.stack(
            [
                np.interp(
                    np.arange(360),
                    _BAND_HUES,
                    [getattr(edit.mixer.get(band), key, 0) for band in _BANDS],
                )
                for key in ("hue", "saturation", "luminance")
            ],
            axis=1,
        ).astype(np.float32)
    graded = any(grade.saturation for grade in edit.grading.values())
    grading_padding = (edit.grading_blending - 50) * 0.002
    grading_shift = edit.grading_balance * 0.0022
    shadows_tint, midtones_tint, highlights_tint = (
        _grading_tint(edit.grading.get(band)) for band in ("shadows", "midtones", "highlights")
    )
    # Spatial passes sample from the same immutable source across adjacent stripes.
    with image.copy() if spatial else nullcontext(image) as source:
        for top in range(0, height, 128):
            bottom = min(top + 128, height)
            start = max(0, top - halo)
            with source.crop((0, start, width, min(height, bottom + halo))) as tile:
                pixels = np.asarray(tile, dtype=np.float32) / 255
            rows = np.arange(top - start, bottom - start)
            stripe = pixels[top - start : bottom - start].copy() if spatial else pixels
            light = (
                _adjust_details(stripe, pixels, rows, edit, small, large, sharp_radius)
                if spatial
                else stripe @ _LUMA
            )
            headroom = 4 * light * (1 - light)
            tone = (
                headroom
                * (
                    edit.highlights * 0.0021 * _smooth(0.40, 0.78, light)
                    + edit.shadows * 0.0021 * (1 - _smooth(0.18, 0.57, light))
                )
                + edit.whites * 0.0025 * _smooth(0.55, 1, light)
                + edit.blacks * 0.0022 * (1 - _smooth(0, 0.47, light))
                + edit.dehaze * 0.002 * (light - 0.65)
            )
            y = (np.arange(top, bottom, dtype=np.float32)[:, None] + 0.5) / height - 0.5
            temperature = edit.temperature * 0.002
            tint = edit.tint * 0.0015
            stripe += tone[..., None]
            local_exposure = None
            if mask and (mask.exposure_ev or mask.temperature):
                mask_weight = 1 - _smooth(
                    center - feather, center + feather, 0.5 + (x * axis_x + y * axis_y) / extent
                )
                temperature = temperature + mask_weight * mask.temperature * 0.002
                local_exposure = mask_weight * mask.exposure_ev
            if radial and (radial.exposure_ev or radial.temperature):
                dy = y - (radial.center_y / 100 - 0.5)
                radial_distance = np.hypot(
                    (dx * radial_cos + dy * radial_sin) / (radial.radius_x / 100),
                    (dy * radial_cos - dx * radial_sin) / (radial.radius_y / 100),
                )
                outside = _smooth(1 - radial.feather / 100, 1, radial_distance)
                weight = outside if radial.invert else 1 - outside
                temperature = temperature + weight * radial.temperature * 0.002
                radial_exposure = weight * radial.exposure_ev
                local_exposure = (
                    radial_exposure if local_exposure is None else local_exposure + radial_exposure
                )
            if luminance and (luminance.exposure_ev or luminance.temperature):
                shadow = _smooth(start_tone, low, light) if low > 0 else 1
                highlight = 1 - _smooth(high, end_tone, light) if high < 1 else 1
                weight = shadow * highlight
                if luminance.invert:
                    weight = 1 - weight
                temperature = temperature + weight * luminance.temperature * 0.002
                luminance_exposure = np.broadcast_to(weight * luminance.exposure_ev, light.shape)
                local_exposure = (
                    luminance_exposure
                    if local_exposure is None
                    else local_exposure + luminance_exposure
                )
            if brush_weights is not None:
                brush_exposure, brush_temperature = brush_weights(top, bottom)
                if brush_temperature is not None:
                    temperature = temperature + brush_temperature * 0.002
                if brush_exposure is not None:
                    local_exposure = (
                        brush_exposure
                        if local_exposure is None
                        else local_exposure + brush_exposure
                    )
            if local_exposure is not None:
                stripe *= (2 ** (local_exposure / 2.2))[..., None]
            stripe[..., 0] *= 1 + temperature + tint * 0.5
            stripe[..., 1] *= 1 - tint
            stripe[..., 2] *= 1 - temperature + tint * 0.5
            np.clip(stripe, 0, 1, out=stripe)

            if edit.vibrance:
                light = (stripe @ _LUMA)[..., None]
                r, g, b = np.moveaxis(stripe, -1, 0)
                maximum = np.maximum(np.maximum(r, g), b)
                minimum = np.minimum(np.minimum(r, g), b)
                chroma = (maximum - minimum)[..., None]
                gain = 1 + edit.vibrance * 0.008 * (1 - chroma if edit.vibrance > 0 else 1)
                stripe = np.clip(light + (stripe - light) * gain, 0, 1)
            if mix_table is not None:
                _mix_colors(stripe, mix_table)
            weight = color_weights(stripe) if color_weights else None
            if point_colors:
                point_colors(stripe)
            if weight is not None and color_range:
                gain = 2 ** (weight * color_range.exposure_ev / 2.2)
                warmth = weight * color_range.temperature * 0.002
                stripe[..., 0] *= gain * (1 + warmth)
                stripe[..., 1] *= gain
                stripe[..., 2] *= gain * (1 - warmth)
                np.clip(stripe, 0, 1, out=stripe)
            if graded:
                light = (stripe @ _LUMA) + grading_shift
                shadows = 1 - _smooth(0.12 - grading_padding, 0.57 + grading_padding, light)
                highlights = _smooth(0.43 - grading_padding, 0.88 + grading_padding, light)
                stripe += (
                    shadows[..., None] * shadows_tint
                    + (1 - shadows - highlights)[..., None] * midtones_tint
                    + highlights[..., None] * highlights_tint
                )
            for channel, curve in enumerate(channel_curves):
                stripe[..., channel] = curve(composite_curve(stripe[..., channel]))
            np.clip(stripe, 0, 1, out=stripe)
            if edit.vignette:
                edge = (
                    edit.vignette
                    * 0.006
                    * _smooth(midpoint, feather_end, 2 * np.hypot(x * vignette_x, y * vignette_y))
                )
                if edit.vignette < 0 and edit.vignette_highlights:
                    edge *= 1 - edit.vignette_highlights * 0.01 * _smooth(
                        0.58, 0.98, stripe @ _LUMA
                    )
                stripe += edge[..., None] * (stripe if edit.vignette < 0 else 1 - stripe)
            if edit.grain:
                light = stripe @ _LUMA
                grain_y = (np.arange(top, bottom, dtype=np.float64)[:, None] + 0.5) * grain_step
                noise = (1 - roughness) * _grain_noise(grain_x, grain_y)
                if roughness:
                    noise += roughness * _grain_noise(grain_x * 2.25 + 31, grain_y * 2.25 + 37)
                strength = edit.grain * 0.0016 * (0.35 + 0.65 * 4 * light * (1 - light))
                stripe += (noise * strength)[..., None]
                np.clip(stripe, 0, 1, out=stripe)
            with Image.fromarray(np.rint(stripe * 255).astype(np.uint8)) as rendered:
                image.paste(rendered, (0, top))
