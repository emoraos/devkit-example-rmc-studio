"""Remote rate parsing, ordering, gaps, confidence and freshness.

File version: 0.5.6
"""

from __future__ import annotations

from collections import deque
import math
import re
import time
from typing import Any, Callable

from rmc_studio.access import TOKEN

from .inference_waves import InferenceWaveforms, device_nanoseconds

FRESH_SECONDS = 5.0
HISTORY_SECONDS = 60.0


def _number(value: Any, *, positive: bool = False) -> float | None:
    if type(value) not in (int, float) or not math.isfinite(value):
        return None
    if positive and value <= 0:
        return None
    return float(value)


def parse_metrics(frame: dict[str, Any]) -> dict[str, dict[str, float | None]]:
    """Parse heart and respiratory rate values and optional confidence."""

    parsed: dict[str, dict[str, float | None]] = {}
    metrics = frame.get("metrics", {})
    if not isinstance(metrics, dict):
        metrics = {}
    for name in ("heart_rate", "respiratory_rate"):
        reading = metrics.get(name, {})
        if not isinstance(reading, dict):
            reading = {}
        valid = reading.get("valid") is True
        parsed[name] = {
            "value": _number(reading.get("value"), positive=True) if valid else None,
            "confidence": _number(reading.get("confidence")),
        }
        confidence = parsed[name]["confidence"]
        if confidence is not None and not 0 <= confidence <= 1:
            parsed[name]["confidence"] = None
    return parsed


class VitalsTracker:
    """Track result streams independently from the browser view."""

    def __init__(
        self,
        result_root: str,
        capture_id: str,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.result_root = result_root
        self.capture_id = capture_id
        self.clock = clock
        self.reset()

    def reset(self) -> None:
        self.last_result: float | None = None
        self.stream: str | None = None
        self.result_count = 0
        self.result_gaps = 0
        self.last_interval = None
        self.result_sequence: int | None = None
        self.last_generation = 0
        self.result_state: str | None = None
        self.low_confidence = False
        self.metrics: dict[str, dict[str, float | None]] = {}
        self.waveforms = InferenceWaveforms()
        self.protocol: str | None = None
        self.waveform_extension = False
        self.rate_clock = None
        self.last_rate_ns = None
        self.timed_rates: deque[list[float | None]] = deque(maxlen=360)
        self.rate_samples: deque[list[float | None]] = deque(maxlen=360)

    def update(
        self, topic: str, frame: dict[str, Any], now: float, device_clock=None
    ) -> str | None:
        """Consume one result; return ``applied`` or ``rejected`` when relevant."""

        stream = frame.get("stream_id")
        sequence = frame.get("result_sequence")
        if isinstance(sequence, str) and re.fullmatch(r"[0-9]{1,20}", sequence):
            sequence = int(sequence)
        if (
            not isinstance(stream, str)
            or TOKEN.fullmatch(stream) is None
            or topic != f"{self.result_root}{stream}/json"
            or frame.get("capture_session") != self.capture_id
            or type(sequence) is not int
            or not 0 <= sequence < 2**64
        ):
            return "rejected"
        generation = re.fullmatch(
            re.escape(self.capture_id) + r"_ws([1-9][0-9]*)", stream
        )
        if generation is None or int(generation[1]) < self.last_generation:
            return "rejected"
        last = self.last_result
        if stream != self.stream:
            self.rate_samples.clear()
            self.waveforms.reset()
            self.rate_clock = self.last_rate_ns = None
            self.timed_rates.clear()
            self.protocol = None
            self.waveform_extension = False
            self.result_sequence = None
            self.result_count = self.result_gaps = 0
            self.last_interval = None
        elif self.result_sequence is not None and sequence <= self.result_sequence:
            return "rejected"
        sequence_gap = self.result_sequence is not None and sequence != self.result_sequence + 1
        self.last_generation = int(generation[1])
        if self.result_sequence is not None and (
            sequence != self.result_sequence + 1
            or (last is not None and now - last > 3)
        ):
            self.rate_samples.append([now - 0.001, None, None])
        if self.result_sequence is not None:
            self.result_gaps += sequence - self.result_sequence - 1
            self.last_interval = now - last
        self.result_count += 1
        self.stream = stream
        self.result_sequence = sequence
        self.last_result = now
        self.result_state = frame.get("status")
        source = frame.get("source")
        protocol = source.get("protocol") if isinstance(source, dict) else None
        if protocol in ("v3", "v4"):
            self.protocol = protocol
        if type(frame.get("waveforms_version")) is int and frame["waveforms_version"] == 1:
            self.waveform_extension = True
        self.metrics = parse_metrics(frame)
        self.waveforms.update(frame, now, device_clock)
        self.low_confidence = (
            self.result_state == "low_confidence" or frame.get("reason") == "low_confidence"
        )
        if self.result_state != "valid":
            for reading in self.metrics.values():
                reading["value"] = None
                if not self.low_confidence:
                    reading["confidence"] = None
        captured = device_nanoseconds(frame.get("device_capture_timestamp_ns"))
        if captured is not None and (self.last_rate_ns is None or captured > self.last_rate_ns):
            if self.rate_clock is None:
                self.rate_clock = device_clock or (captured, now)
            origin_ns, origin = self.rate_clock
            time_at = origin + (captured - origin_ns) / 1e9
            if sequence_gap and self.timed_rates:
                self.timed_rates.append([(time_at + self.timed_rates[-1][0]) / 2, None, None])
            self.timed_rates.append([time_at, self.metrics["heart_rate"]["value"],
                                     self.metrics["respiratory_rate"]["value"]])
            self.last_rate_ns = captured
        self.rate_samples.append(
            [
                now,
                self.metrics["heart_rate"]["value"],
                self.metrics["respiratory_rate"]["value"],
            ]
        )
        return "applied"

    def fresh(self, now: float | None = None) -> bool:
        if self.last_result is None:
            return False
        current = self.clock() if now is None else now
        return current - self.last_result < FRESH_SECONDS

    def rate_trends(self, now: float) -> dict:
        """Device-timed values, with gaps, for a rate-only inference stream."""
        enabled = self.protocol == "v3" and not self.waveform_extension
        rows = [row for row in self.timed_rates if now - row[0] <= HISTORY_SECONDS]
        return {"enabled": enabled, "points": rows if enabled else []}

    def snapshot(self, now: float | None = None) -> tuple[
        dict[str, dict[str, float | None]], list[list[float | None]]
    ]:
        current = self.clock() if now is None else now
        if not self.fresh(current):
            return {}, []
        rates = [
            [timestamp - current, heart, respiratory]
            for timestamp, heart, respiratory in self.rate_samples
            if current - timestamp <= HISTORY_SECONDS
        ]
        return self.metrics, rates
