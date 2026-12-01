"""Remote rate parsing, ordering, gaps and freshness.

File version: 0.4.7
"""

from __future__ import annotations

from collections import deque
import math
import re
import time
from typing import Any, Callable

from rmc_studio.access import TOKEN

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
        self.result_sequence: int | None = None
        self.last_generation = 0
        self.result_state: str | None = None
        self.low_confidence = False
        self.metrics: dict[str, dict[str, float | None]] = {}
        self.rate_samples: deque[list[float | None]] = deque(maxlen=360)

    def update(
        self, topic: str, frame: dict[str, Any], now: float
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
            self.result_sequence = None
        elif self.result_sequence is not None and sequence <= self.result_sequence:
            return "rejected"
        self.last_generation = int(generation[1])
        if self.result_sequence is not None and (
            sequence != self.result_sequence + 1
            or (last is not None and now - last > 3)
        ):
            self.rate_samples.append([now - 0.001, None, None])
        self.stream = stream
        self.result_sequence = sequence
        self.last_result = now
        self.result_state = frame.get("status")
        self.metrics = parse_metrics(frame)
        self.low_confidence = (
            self.result_state == "low_confidence" or frame.get("reason") == "low_confidence"
        )
        if self.result_state != "valid":
            for reading in self.metrics.values():
                reading["value"] = None
                if not self.low_confidence:
                    reading["confidence"] = None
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
