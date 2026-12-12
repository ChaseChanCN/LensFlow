"""Rasterize ordered paint and erase strokes in cropped photo coordinates."""

import math
from collections.abc import Callable

import numpy as np

from app.schemas.image_edit import BrushGroup, BrushStroke
from app.services.brush_auto_mask import brush_grid_size, restrict_brush_to_color


def brush_correction_sampler(
    groups: list[BrushGroup],
    geometry: tuple[int, int],
    size: tuple[int, int],
    reference: np.ndarray | None = None,
) -> Callable[[int, int], tuple[np.ndarray | None, np.ndarray | None]] | None:
    """Combine group corrections before sampling the weight maps at export size."""
    active = [
        group
        for group in groups
        if (
            group.enabled
            and group.amount
            and group.strokes
            and (group.exposure_ev or group.temperature)
        )
    ]
    if not active:
        return None
    if len(active) == 1:
        group = active[0]
        coverage = rasterize_brush(group.strokes, *geometry, reference)
        weight_at = brush_stripe_sampler(coverage, *size)
        factor = group.amount / 100
        exposure, temperature = group.exposure_ev * factor, group.temperature * factor

        def sample_single(top: int, bottom: int):
            # Match the original single-mask calculation at JPEG rounding boundaries.
            weight = weight_at(top, bottom)
            return (
                weight * exposure if exposure else None,
                weight * temperature if temperature else None,
            )

        return sample_single

    exposure = temperature = None
    for group in active:
        coverage = rasterize_brush(group.strokes, *geometry, reference)
        factor = group.amount / 100
        group_exposure, group_temperature = group.exposure_ev * factor, group.temperature * factor
        if group_exposure:
            if exposure is None:
                exposure = coverage * group_exposure
            else:
                exposure += coverage * group_exposure
        if group_temperature:
            if temperature is None:
                temperature = coverage * group_temperature
            else:
                temperature += coverage * group_temperature
    exposure_at = brush_stripe_sampler(exposure, *size) if exposure is not None else None
    temperature_at = brush_stripe_sampler(temperature, *size) if temperature is not None else None

    def sample_groups(top: int, bottom: int):
        return (
            exposure_at(top, bottom) if exposure_at is not None else None,
            temperature_at(top, bottom) if temperature_at is not None else None,
        )

    return sample_groups


def rasterize_brush(
    strokes: list[BrushStroke],
    photo_width: int,
    photo_height: int,
    reference: np.ndarray | None = None,
) -> np.ndarray:
    width, height = brush_grid_size((photo_width, photo_height))
    result = np.zeros((height, width), dtype=np.float32)
    for stroke in strokes:
        if stroke.auto_mask is not None and reference is None:
            continue
        coverage = np.zeros_like(result)
        radius = max(1, min(width, height) * stroke.size / 200)
        feather = radius * stroke.feather / 100
        inner = radius - feather
        start = stroke.points[0]
        for end in stroke.points:
            ax, ay = start.x * width - 0.5, start.y * height - 0.5
            bx, by = end.x * width - 0.5, end.y * height - 0.5
            start = end
            left = max(0, math.ceil(min(ax, bx) - radius))
            right = min(width, math.floor(max(ax, bx) + radius) + 1)
            top = max(0, math.ceil(min(ay, by) - radius))
            bottom = min(height, math.floor(max(ay, by) + radius) + 1)
            x = np.arange(left, right, dtype=np.float32)[None, :] - ax
            y = np.arange(top, bottom, dtype=np.float32)[:, None] - ay
            dx, dy = bx - ax, by - ay
            length_squared = dx * dx + dy * dy
            along = np.clip((x * dx + y * dy) / length_squared, 0, 1) if length_squared else 0
            distance = np.hypot(x - along * dx, y - along * dy)
            t = np.clip((distance - inner) / feather, 0, 1)
            tile = coverage[top:bottom, left:right]
            np.maximum(tile, 1 - t * t * (3 - 2 * t), out=tile)
        if stroke.auto_mask is not None and reference is not None:
            restrict_brush_to_color(coverage, reference, stroke.points[0], stroke.auto_mask)
        coverage *= stroke.flow / 100
        if stroke.mode == "erase":
            result *= 1 - coverage
        else:
            result += np.maximum(0, stroke.density / 100 - result) * coverage
    return result


def brush_stripe_sampler(coverage: np.ndarray, photo_width: int, photo_height: int):
    """Sample only the current render stripe, keeping full-size memory bounded."""
    height, width = coverage.shape
    x = (np.arange(photo_width, dtype=np.float32) + 0.5) * (width / photo_width) - 0.5
    x = np.clip(x, 0, width - 1)
    left = x.astype(np.intp)
    right = np.minimum(left + 1, width - 1)
    fx = x - left.astype(np.float32)

    def sample(top: int, bottom: int) -> np.ndarray:
        y = (np.arange(top, bottom, dtype=np.float32) + 0.5) * (height / photo_height) - 0.5
        y = np.clip(y, 0, height - 1)
        upper = y.astype(np.intp)
        lower = np.minimum(upper + 1, height - 1)
        fy = (y - upper.astype(np.float32))[:, None]
        a = coverage[upper[:, None], left] * (1 - fx) + coverage[upper[:, None], right] * fx
        b = coverage[lower[:, None], left] * (1 - fx) + coverage[lower[:, None], right] * fx
        return a * (1 - fy) + b * fy

    return sample
