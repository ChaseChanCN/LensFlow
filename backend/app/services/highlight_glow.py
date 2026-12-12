"""A bounded, color-preserving highlight halo on the finished sRGB frame."""

import math

import numpy as np
from PIL import Image

from app.schemas.image_edit import AdvancedAdjustments
from app.services.brush_mask import brush_stripe_sampler

_MAX_SIDE = 384
_LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def _emit_highlights(
    image: Image.Image, grid_width: int, grid_height: int, threshold: int
) -> np.ndarray:
    width, height = image.size
    x_edges = np.linspace(0, width, grid_width + 1)
    columns = np.floor(x_edges).astype(np.intp)
    x_fractions = (x_edges - columns)[:, None]
    dx, dy = width / grid_width, height / grid_height
    low = threshold / 100
    knee = min(0.16, 1 - low)
    field = np.zeros((grid_height, grid_width, 3), dtype=np.float32)
    for row in range(grid_height):
        top, bottom = row * dy, (row + 1) * dy
        first, last = math.floor(top), min(height, math.ceil(bottom))
        with image.crop((0, first, width, last)) as tile:
            rgb = np.asarray(tile, dtype=np.float32) / 255
        t = np.clip((rgb @ _LUMA - low) / knee, 0, 1)
        if not t.any():
            continue
        weights = np.minimum(bottom, np.arange(first, last) + 1) - np.maximum(
            top, np.arange(first, last)
        )
        emission = rgb * (t * t * (3 - 2 * t))[..., None]
        line = np.sum(emission * weights[:, None, None], axis=0)
        # The integral at a fractional pixel edge interpolates that pixel's area.
        integral = np.pad(np.cumsum(line, axis=0), ((1, 0), (0, 0)))
        samples = integral[columns] + x_fractions * line[np.minimum(columns, width - 1)]
        field[row] = np.diff(samples, axis=0) / (dx * dy)
    return field


def _box_blur(source: np.ndarray, axis: int, radius: float) -> np.ndarray:
    pixels = np.moveaxis(source, axis, 0)
    length = pixels.shape[0]
    whole = math.floor(radius)
    fraction = radius - whole
    padding = whole + 1
    padded = np.pad(pixels, ((padding, padding), (0, 0), (0, 0)), mode="edge")
    integral = np.cumsum(padded, axis=0, dtype=np.float64)
    step = 2 * whole + 1
    summed = integral[step : step + length] - integral[:length]
    summed += fraction * (padded[:length] + padded[step + 1 : step + 1 + length])
    blurred = np.maximum(0, summed / (2 * radius + 1)).astype(np.float32)
    return np.moveaxis(blurred, 0, axis)


def apply_highlight_glow(
    image: Image.Image, edit: AdvancedAdjustments, frame: tuple[int, int]
) -> None:
    if not edit.glow:
        return
    width, height = image.size
    scale = min(1, _MAX_SIDE / max(frame))
    grid_width, grid_height = (max(1, math.floor(side * scale + 0.5)) for side in frame)
    field = _emit_highlights(image, grid_width, grid_height, edit.glow_threshold)
    if not field.any():
        return
    radius = max(
        0.8, min(grid_width, grid_height) * (0.004 + 0.074 * (edit.glow_radius / 100) ** 1.65)
    )
    for _ in range(3):
        field = _box_blur(_box_blur(field, 1, radius), 0, radius)

    sampling = [brush_stripe_sampler(field[..., channel], width, height) for channel in range(3)]
    strength = edit.glow * 0.01
    warmth = edit.glow_warmth * 0.0025
    gain = (strength * (1 + warmth), strength, strength * (1 - warmth))
    for top in range(0, height, 128):
        bottom = min(top + 128, height)
        with image.crop((0, top, width, bottom)) as tile:
            stripe = np.array(tile, dtype=np.float32)
        for channel, sample in enumerate(sampling):
            color = stripe[..., channel]
            color += (255 - color) * np.minimum(1, sample(top, bottom) * gain[channel])
        with Image.fromarray(np.rint(stripe).astype(np.uint8)) as rendered:
            image.paste(rendered, (0, top))
