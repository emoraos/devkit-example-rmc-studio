"""IQ spectrum and validation of Manager-projected point clouds.

File version: 0.4.6
"""

from __future__ import annotations

import math
from typing import Iterable

import numpy as np

SAMPLES = 256
MAX_POINTS = 8
WINDOW = np.hanning(SAMPLES)


def spectrum(raw: bytes) -> tuple[np.ndarray, np.ndarray]:
    """Return complex range bins and mean power for one RMC IQ frame."""

    if len(raw) != 4096:
        raise ValueError("Expected 4096 bytes of [rx, chirp, sample, iq] int16 LE")
    pair = np.frombuffer(raw, dtype="<i2").reshape(2, 2, SAMPLES, 2)
    signal = pair[..., 0] + 1j * pair[..., 1]
    signal -= signal.mean(axis=-1, keepdims=True)
    bins = np.fft.fft(signal * WINDOW)[..., : SAMPLES // 2] / WINDOW.sum()
    return bins, np.mean(np.abs(bins) ** 2, axis=(0, 1))


def peaks(power: Iterable[float]) -> list[int]:
    """Return up to eight local range peaks above a bounded noise floor."""

    values = np.asarray(tuple(power), dtype=float)
    if values.ndim != 1 or len(values) < 5 or not np.isfinite(values).all():
        raise ValueError("Power spectrum must be a finite one-dimensional array")
    threshold = max(1.0, float(np.median(values[3:]))) * 8
    return sorted(
        (
            index
            for index in range(3, len(values) - 1)
            if values[index] > max(threshold, values[index - 1])
            and values[index] >= values[index + 1]
        ),
        key=lambda index: values[index],
        reverse=True,
    )[:8]


def decode_point_cloud(payload: object) -> list[dict] | None:
    """Read one projected cloud. None means that the projection is unavailable.

    The body axes are +X forward from the radar face, +Y left and +Z up.
    From the target side, TX0 - TX1 spans the radar's +x (body +Y) and
    RX1 - RX0 spans its +y (body +Z). The radar +z is body +X.
    """
    if not isinstance(payload, dict) or payload.get("status") != "valid":
        return None
    points = payload.get("points")
    if not isinstance(points, list) or len(points) > MAX_POINTS:
        return None

    def finite(value: object) -> bool:
        try:
            return type(value) in (int, float) and math.isfinite(value)
        except OverflowError:
            return False

    result = []
    for point in points:
        if not isinstance(point, dict):
            return None
        radius, level, xyz = (point.get(key) for key in ("range_m", "level_db", "xyz_m"))
        if not finite(radius) or radius < 0 or not finite(level) or "xyz_m" not in point:
            return None
        if xyz is not None and (
            not isinstance(xyz, list) or len(xyz) != 3 or not all(map(finite, xyz))
        ):
            return None
        result.append({"range_m": radius, "level_db": level, "xyz_m": xyz})
    return result
