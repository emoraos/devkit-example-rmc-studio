"""Continuous phase extraction for the vitals example.

File version: 0.4.6
"""

from __future__ import annotations

import math

import numpy as np

from .point_cloud import peaks


class PhaseTrace:
    """Unwrap RX0/TX0 phase at one selected range bin."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.bin: int | None = None
        self.angle: float | None = None
        self.origin_us: int | None = None
        self.previous_us: int | None = None
        self.interval_us: int | None = None
        self.phase = 0.0

    def update(
        self,
        bins: np.ndarray,
        power: np.ndarray,
        timestamp_us: int,
        frame_hz: float | None = None,
    ) -> list[float] | None:
        """Return ``(seconds, unwrapped radians)`` for a fresh IQ frame."""

        interval = None if self.previous_us is None else timestamp_us - self.previous_us
        limit = 1.8e6 / frame_hz if frame_hz else 1.8 * (self.interval_us or 1e6)
        if interval is not None and not 0 < interval <= limit:
            self.reset()
            interval = None
        if self.bin is None:
            candidates = peaks(power)
            if not candidates:
                return None
            self.bin = candidates[0]
            self.origin_us = timestamp_us
        channel = bins[0, 0]
        threshold = max(
            1.0, float(np.median(np.abs(channel[3:]) ** 2))
        ) * 8
        if abs(channel[self.bin]) ** 2 <= threshold:
            self.reset()
            return None
        angle = float(np.angle(channel[self.bin]))
        if self.angle is not None:
            self.phase += math.remainder(angle - self.angle, 2 * math.pi)
        self.angle, self.previous_us = angle, timestamp_us
        self.interval_us = interval
        return [(timestamp_us - self.origin_us) / 1e6, self.phase]
