"""Timestamped phase extraction and physiological-band filtering.

File version: 0.5.0
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math

import numpy as np

from .point_cloud import peaks

WAVE_HISTORY_SECONDS = 20.0
RESPIRATION_BAND_HZ = (0.08, 0.75)
CARDIAC_BAND_HZ = (0.65, 3.2)
_MAX_WAVE_ROWS = 4096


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


@dataclass
class _Pole:
    value: float = 0.0

    def reset(self) -> None:
        self.value = 0.0


class BandpassPhaseFilter:
    """Four-pole timestamp-aware band-pass for an irregular phase sample stream.

    The phase is first high-passed and then low-passed through four poles. Each pole
    uses ``exp(-dt / tau),`` where ``dt`` comes from the radar device clock for
    that frame.  This keeps the filter meaningful when the browser/server is
    polled late or the acquisition interval jitters.
    """

    def __init__(self, low_hz: float, high_hz: float) -> None:
        if not 0 < low_hz < high_hz:
            raise ValueError("Band edges must be positive and ordered")
        self.high_tau = 1.0 / (2.0 * math.pi * low_hz)
        self.low_tau = 1.0 / (2.0 * math.pi * high_hz)
        self.high = [_Pole() for _ in range(4)]
        self.low = [_Pole() for _ in range(4)]

    def reset(self) -> None:
        for pole in (*self.high, *self.low):
            pole.reset()

    def update(self, value: float, dt: float) -> float:
        """Filter one phase value using its actual positive sample interval."""

        if not math.isfinite(value) or not math.isfinite(dt) or dt <= 0:
            raise ValueError("Filter input and interval must be finite; dt must be positive")
        high_alpha = math.exp(-dt / self.high_tau)
        low_alpha = math.exp(-dt / self.low_tau)
        filtered = value
        for pole in self.high:
            pole.value = high_alpha * pole.value + (1.0 - high_alpha) * filtered
            filtered -= pole.value
        for pole in self.low:
            pole.value = low_alpha * pole.value + (1.0 - low_alpha) * filtered
            filtered = pole.value
        return filtered


class PhaseWaveform:
    """Keep raw and band-limited phase history on the server monotonic clock.

    Rows contain ``[sample_time_s, phase_rad, respiration_phase_rad,
    cardiac_phase_rad, respiration_confidence, cardiac_confidence]``.  A gap
    is an explicit row with five ``None`` values after its sample time.  The
    two confidence values are copied from the service's rate estimates; they
    are not inferred from waveform amplitude or frequency.
    """

    def __init__(self, history_seconds: float = WAVE_HISTORY_SECONDS) -> None:
        if not math.isfinite(history_seconds) or history_seconds <= 0:
            raise ValueError("Wave history must be a positive finite duration")
        self.history_seconds = history_seconds
        self.rows: deque[list[float | None]] = deque(maxlen=_MAX_WAVE_ROWS)
        self.reset()

    def reset(self) -> None:
        """Clear all observations and analysis state."""

        self.trace = PhaseTrace()
        self.respiration = BandpassPhaseFilter(*RESPIRATION_BAND_HZ)
        self.cardiac = BandpassPhaseFilter(*CARDIAC_BAND_HZ)
        self.previous_us: int | None = None
        self.rows.clear()

    @property
    def phase_bin(self) -> int | None:
        return self.trace.bin

    @property
    def phase_samples(self) -> list[list[float]]:
        """Backwards-compatible raw phase view without gap markers."""

        return [[row[0], row[1]] for row in self.rows if row[1] is not None]

    def mark_break(self, now: float) -> bool:
        """Append one explicit gap while retaining the preceding observations."""

        if not math.isfinite(now):
            return False
        self.trace.reset()
        self.respiration.reset()
        self.cardiac.reset()
        self.previous_us = None
        if not self.rows or self.rows[-1][1] is None:
            self._trim(now)
            return False
        self.rows.append([now, None, None, None, None, None])
        self._trim(now)
        return True

    def update(
        self,
        bins: np.ndarray,
        power: np.ndarray,
        timestamp_us: int,
        sample_time: float,
        respiration_confidence: float | None = None,
        cardiac_confidence: float | None = None,
        frame_hz: float | None = None,
    ) -> list[float | None] | None:
        """Add one genuine IQ-derived phase point and its filtered bands."""

        if not math.isfinite(sample_time):
            return None
        sample = self.trace.update(bins, power, timestamp_us, frame_hz)
        if sample is None:
            self.mark_break(sample_time)
            return None
        dt = (
            None
            if self.previous_us is None
            else (timestamp_us - self.previous_us) / 1e6
        )
        if dt is None or not 0 < dt <= 0.5:
            respiration_phase = cardiac_phase = 0.0
        else:
            respiration_phase = self.respiration.update(sample[1], dt)
            cardiac_phase = self.cardiac.update(sample[1], dt)
        self.previous_us = timestamp_us
        row = [
            float(sample_time),
            float(sample[1]),
            respiration_phase,
            cardiac_phase,
            _confidence(respiration_confidence),
            _confidence(cardiac_confidence),
        ]
        self.rows.append(row)
        self._trim(sample_time)
        return row

    def snapshot(self, now: float) -> list[list[float | None]]:
        self._trim(now)
        return [row.copy() for row in self.rows]

    def _trim(self, now: float) -> None:
        if not math.isfinite(now):
            return
        oldest = now - self.history_seconds
        while self.rows and self.rows[0][0] < oldest:
            self.rows.popleft()


def _confidence(value: float | None) -> float | None:
    if value is None or not math.isfinite(value) or not 0 <= value <= 1:
        return None
    return float(value)
