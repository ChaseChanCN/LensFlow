"""Color-connected brush coverage in the original, geometrically framed sRGB image."""

import math

import numpy as np
from PIL import Image, ImageDraw

from app.schemas.image_edit import BrushGroup, BrushPoint

_LONG_SIDE = 512


def brush_grid_size(geometry: tuple[int, int]) -> tuple[int, int]:
    width, height = geometry
    scale = _LONG_SIDE / max(geometry)
    return max(1, math.floor(width * scale + 0.5)), max(1, math.floor(height * scale + 0.5))


def needs_brush_reference(groups: list[BrushGroup]) -> bool:
    return any(
        group.enabled
        and group.amount
        and (group.exposure_ev or group.temperature)
        and any(stroke.auto_mask is not None for stroke in group.strokes)
        for group in groups
    )


def make_brush_reference(image: Image.Image, geometry: tuple[int, int]) -> np.ndarray:
    with image.resize(brush_grid_size(geometry), Image.Resampling.BOX) as reduced:
        red, green, blue = np.moveaxis(np.asarray(reduced, dtype=np.float32) / 255, -1, 0)
    return np.stack(
        (
            (red * 0.2126 + green * 0.7152 + blue * 0.0722) * 0.65,
            (red - green) * 0.7,
            (blue - green) * 0.7,
        ),
        axis=-1,
    )


def restrict_brush_to_color(
    coverage: np.ndarray, reference: np.ndarray, point: BrushPoint, tolerance: int
) -> None:
    height, width = coverage.shape
    x, y = min(width - 1, int(point.x * width)), min(height - 1, int(point.y * height))
    distance = np.sqrt(np.sum((reference - reference[y, x]) ** 2, axis=-1))
    core = 0.018 + tolerance * 0.0015
    feather = 0.028 + tolerance * 0.0008
    fade = np.clip((distance - core) / feather, 0, 1)
    candidates = (coverage > 0) & (fade < 1)
    if not candidates[y, x]:
        coverage.fill(0)
        return
    # Flood fill updates its input in place, so use an owned pixel buffer.
    with Image.frombytes("L", (width, height), candidates.astype(np.uint8).tobytes()) as connected:
        ImageDraw.floodfill(connected, (x, y), 2)
        coverage *= (np.asarray(connected) == 2) * (1 - fade * fade * (3 - 2 * fade))
