"""Range spectrum and nominal point-cloud estimates from device-order IQ.

File version: 0.4.0
"""

from __future__ import annotations

import math
from typing import Iterable

import numpy as np

from .profile import C, RX_Y_MM, SAMPLES, TX_X_MM, RadarProfile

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


def estimate_points(
    bins: np.ndarray, power: np.ndarray, profile: RadarProfile
) -> list[dict[str, object]]:
    """Estimate reflector range and nominal X/Y/Z coordinates in metres.

    Output uses the RMC body frame in metres: +X forward, +Y left, +Z up.

    View the ADT6220A front face from the target side, with the radar facing
    the viewer. The CAD origin is the lower left of the 10 x 5.3 mm package,
    +x right in that view, +y up, and +z toward the target. Copper centres
    (x, y, z), in mm:
      T1 / TX0 (3.9416, 1.0601, 0), T2 / TX1 (1.6016, 1.0601, 0)
      R1 / RX0 (8.4879, 1.1795, 0), R2 / RX1 (8.4879, 3.5195, 0)
    TX0 - TX1 spans +x and RX1 - RX0 spans +y, both 2.3400 mm. The
    body axes use (X, Y, Z) = (z, x, y), with no reflection. Range and
    points are relative to the nominal radar origin, in body-aligned axes.
    The copper centres define geometry; target calibration validates the
    electrical phase centres, channel signs and mounted angular accuracy.
    """

    wave_m = C / profile.centre_hz
    points: list[dict[str, object]] = []
    for index in peaks(power):
        sample = bins[:, :, index]
        differences = (
            sample[:, 1].conj() * sample[:, 0],
            sample[0, :].conj() * sample[1, :],
        )
        magnitudes = [float(abs(pair).sum()) for pair in differences]
        coherent = all(
            magnitude > 0 and abs(pair.sum()) / magnitude >= 0.8
            for pair, magnitude in zip(differences, magnitudes)
        )
        radius = profile.range_bin_m * index
        dx, dy = (
            float(np.angle(pair.sum())) * wave_m / (2 * math.pi * distance / 1000)
            for pair, distance in zip(differences, (TX_X_MM, RX_Y_MM))
        )
        xyz = None
        if (
            coherent
            and 2 * max(TX_X_MM, RX_Y_MM) / 1000 <= wave_m
            and dx * dx + dy * dy <= 1
        ):
            forward = math.sqrt(1 - dx * dx - dy * dy)
            xyz = [radius * forward, radius * dx, radius * dy]
        points.append(
            {
                "range_m": radius,
                "xyz_m": xyz,
                "level_db": float(10 * np.log10(power[index])),
            }
        )
    return points


estimate = estimate_points
