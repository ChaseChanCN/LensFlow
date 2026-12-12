"""Shared tone curve interpolation for the JPEG renderer."""

import numpy as np

from app.schemas.image_edit import FreeCurve

_INPUT_SAMPLES = np.linspace(0, 1, 4097)


def tone_curve(curve):
    if curve is None:
        return lambda values: values
    if not isinstance(curve, FreeCurve):
        outputs = np.asarray(curve) / 100
        return lambda values: np.interp(values, (0, 0.25, 0.5, 0.75, 1), outputs)

    x = np.array([point.x for point in curve.points])
    y = np.array([point.y for point in curve.points])
    widths = np.diff(x)
    secants = np.diff(y) / widths
    slopes = np.zeros_like(y)
    slopes[0], slopes[-1] = secants[0], secants[-1]
    left, right = secants[:-1], secants[1:]
    same_direction = left * right > 0
    slopes[1:-1][same_direction] = (
        2
        * left[same_direction]
        * right[same_direction]
        / (left[same_direction] + right[same_direction])
    )
    segment = np.searchsorted(x[1:-1], _INPUT_SAMPLES, side="left")
    width = widths[segment]
    t = (_INPUT_SAMPLES - x[segment]) / width
    t2, t3 = t * t, t * t * t
    samples = (
        (2 * t3 - 3 * t2 + 1) * y[segment]
        + (t3 - 2 * t2 + t) * width * slopes[segment]
        + (-2 * t3 + 3 * t2) * y[segment + 1]
        + (t3 - t2) * width * slopes[segment + 1]
    )

    def apply(values):
        # Direct indices into the uniform table work for a whole render stripe.
        position = np.clip(values.astype(np.float64), 0, 1) * (_INPUT_SAMPLES.size - 1)
        index = np.minimum(position.astype(np.intp), _INPUT_SAMPLES.size - 2)
        return samples[index] + (samples[index + 1] - samples[index]) * (position - index)

    return apply
