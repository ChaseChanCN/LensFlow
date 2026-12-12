"""Hue, saturation and lightness selection mirrored by frontend/src/utils/pointColor.ts."""

import numpy as np


def _hsl(r, g, b):
    maximum = np.maximum(np.maximum(r, g), b)
    minimum = np.minimum(np.minimum(r, g), b)
    chroma = maximum - minimum
    lightness = (maximum + minimum) / 2
    divisor = np.maximum(chroma, 1e-12)
    hue = (
        np.where(
            maximum == r,
            ((g - b) / divisor + 6) % 6,
            np.where(maximum == g, (b - r) / divisor + 2, (r - g) / divisor + 4),
        )
        * 60
    )
    saturation = chroma / np.maximum(1 - np.abs(2 * lightness - 1), 1e-12)
    return hue, saturation, lightness, chroma


def _smooth(start, end, value):
    t = np.clip((value - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


def _range_weights(rgb, width, feather=0.5):
    anchor_h, anchor_s, anchor_l, _ = _hsl(*(value / 255 for value in rgb))
    hue_limit, saturation_limit, lightness_limit = (
        8 + 72 * width,
        0.12 + 0.64 * width,
        0.10 + 0.55 * width,
    )
    edge = 1 - feather

    def match(hue, saturation, lightness):
        distance = np.abs(hue - anchor_h)
        return (
            (1 - _smooth(hue_limit * edge, hue_limit, np.minimum(distance, 360 - distance)))
            * (
                1
                - _smooth(saturation_limit * edge, saturation_limit, np.abs(saturation - anchor_s))
            )
            * (1 - _smooth(lightness_limit * edge, lightness_limit, np.abs(lightness - anchor_l)))
        )

    return match


def color_range_transform(mask):
    samples = [_range_weights(rgb, mask.range / 100, mask.feather / 100) for rgb in mask.samples]

    def weights(pixels):
        hue, saturation, lightness, chroma = _hsl(*np.moveaxis(pixels, -1, 0))
        weight = np.zeros_like(hue)
        for match in samples:
            np.maximum(weight, match(hue, saturation, lightness), out=weight)
        weight *= _smooth(0.02, 0.10, chroma)
        return 1 - weight if mask.invert else weight

    return weights


def point_color_transform(samples):
    active = [
        (sample, _range_weights(sample.rgb, sample.range / 100))
        for sample in samples
        if sample.hue or sample.saturation or sample.luminance
    ]
    if not active:
        return None

    def adjust(pixels):
        hue, saturation, lightness, chroma = _hsl(*np.moveaxis(pixels, -1, 0))
        hue_shift = np.zeros_like(hue)
        saturation_shift = np.zeros_like(hue)
        luminance_shift = np.zeros_like(hue)
        chromatic_weight = _smooth(0.02, 0.10, chroma)
        for sample, match in active:
            weight = match(hue, saturation, lightness) * chromatic_weight
            hue_shift += sample.hue * weight
            saturation_shift += sample.saturation * weight
            luminance_shift += sample.luminance * weight
        selected = (hue_shift != 0) | (saturation_shift != 0) | (luminance_shift != 0)
        hue = (hue + hue_shift * 0.6) % 360
        saturation = np.clip(saturation * (1 + saturation_shift / 100), 0, 1)
        lightness = np.clip(
            lightness + luminance_shift * 0.004 * (1 - np.abs(2 * lightness - 1)), 0, 1
        )
        amplitude = saturation * np.minimum(lightness, 1 - lightness)
        for channel, offset in enumerate((0, 8, 4)):
            k = (offset + hue / 30) % 12
            target = lightness - amplitude * np.maximum(-1, np.minimum(np.minimum(k - 3, 9 - k), 1))
            pixels[..., channel] = np.where(selected, target, pixels[..., channel])

    return adjust
