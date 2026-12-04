"""Validate and retain server-origin waveform samples.

File version: 0.5.7
"""

from collections import deque
import re

CHANNELS = ("respiration", "heartbeat")
WAVE_HISTORY_SECONDS = 22.0  # 20-second view plus the browser playback margin
MAX_SAMPLES = 8
NANOSECONDS = 1_000_000_000


def device_nanoseconds(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,20}", value):
        return None
    number = int(value)
    return number if 0 < number < 2**64 else None


def decode_channel(payload, capture_ns):
    if not isinstance(payload, dict) or (
        payload.get("status") != "available"
        or payload.get("unit") != "normalized"
        or payload.get("clock_domain") != "device_capture_ns"
    ):
        return None

    first = device_nanoseconds(payload.get("start_ns"))
    offsets = payload.get("offsets_ns")
    samples = payload.get("samples")
    rate = payload.get("sample_rate_hz")
    if (
        first is None
        or type(rate) not in (int, float)
        or not 1 <= rate <= 1_000
        or not isinstance(offsets, list)
        or not isinstance(samples, list)
        or not 1 <= len(samples) == len(offsets) <= MAX_SAMPLES
        or not all(type(offset) is int and 0 <= offset < 2**32 for offset in offsets)
        or offsets[0] != 0
        or any(b <= a for a, b in zip(offsets, offsets[1:]))
        or first + offsets[-1] != capture_ns
        or not all(type(sample) in (int, float) and -1 <= sample <= 1 for sample in samples)
    ):
        return None

    confidence = payload.get("confidence")
    if type(confidence) not in (int, float) or not 0 <= confidence <= 1:
        confidence = None
    return first, offsets, samples, confidence, 1.5 * NANOSECONDS / rate


class InferenceWaveforms:
    """Track independently timed channels within the current inference stream."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.anchor = None
        self.report = dict.fromkeys(CHANNELS, "waiting_result")
        self.last_sample_ns = dict.fromkeys(CHANNELS)
        self.current = dict.fromkeys(CHANNELS)
        self.points = {name: deque(maxlen=2048) for name in CHANNELS}

    def update(self, frame, now, device_clock=None):
        self.current = dict.fromkeys(CHANNELS)
        self.report = dict.fromkeys(CHANNELS, "extension_absent")
        version = frame.get("waveforms_version")
        payload = frame.get("waveforms")
        capture_ns = device_nanoseconds(frame.get("device_capture_timestamp_ns"))
        if type(version) is not int or version != 1 or not isinstance(payload, dict) or capture_ns is None:
            return
        for name in CHANNELS:
            part = payload.get(name)
            self.report[name] = ("missing_track" if not isinstance(part, dict)
                                 or part.get("status") == "unavailable" else "invalid_samples")
            channel = decode_channel(part, capture_ns)
            if channel is not None:
                self.report[name] = "no_new_samples"
                self._append(name, channel, capture_ns, now, device_clock)

    def _append(self, name, channel, capture_ns, now, device_clock):
        first, offsets, values, confidence, gap_threshold = channel
        if self.anchor is None:
            # Translate the device time origin once for the browser's rolling
            # clock. Intervals and positions within the waveform use device ns.
            self.anchor = device_clock or (capture_ns, now)
        device_origin, display_origin = self.anchor
        previous_ns = self.last_sample_ns[name]
        for offset, value in zip(offsets, values):
            ns = first + offset
            if previous_ns is not None and ns <= previous_ns:
                continue
            point_time = display_origin + (ns - device_origin) / NANOSECONDS
            if previous_ns is not None and ns - previous_ns > gap_threshold:
                gap_time = display_origin + ((previous_ns - device_origin) + (ns - device_origin)) / (2 * NANOSECONDS)
                self.points[name].append([gap_time, None, None])
            self.points[name].append([point_time, value, confidence])
            previous_ns = ns
            self.current[name] = {"confidence": confidence}
            self.report[name] = "receiving"
        self.last_sample_ns[name] = previous_ns

    def snapshot(self, now, fresh):
        visible = {}
        for name, points in self.points.items():
            while points and now - points[0][0] > WAVE_HISTORY_SECONDS:
                points.popleft()
            current = self.current[name] if fresh else None
            visible[name] = {
                "current": current is not None,
                "report": self.report[name] if fresh or not self.points[name] else "stale",
                "confidence": current["confidence"] if current else None,
                "points": list(points),
            }
        return visible
