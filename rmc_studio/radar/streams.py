"""Decode the existing Finnox MQTT radar topics into UI-ready snapshots.

File version: 0.4.0
"""

from __future__ import annotations

import base64
from collections import deque
from dataclasses import asdict
import json
import threading
import time
from typing import Any, Callable

from rmc_studio.access import CaptureSelection

from .cloud_filter import CloudFilter
from .point_cloud import estimate_points, spectrum
from .profile import RX_Y_MM, TX_X_MM, RadarProfile
from .signal import PhaseTrace
from .vitals import VitalsTracker

MAX_MESSAGE_BYTES = 8192


class RadarStreams:
    """Receive MQTT callbacks for one capture and expose a fresh snapshot."""

    def __init__(
        self,
        gateway: str,
        device: str,
        instance: str,
        capture: str,
        mode: str,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.selection = CaptureSelection(gateway, device, instance, capture)
        self.instance = instance
        self.device = device
        self.capture = capture
        self.mode = mode
        self.iq_topic = self.selection.iq_topic
        self.result_root = self.selection.vitals_root
        self.topics = self.selection.subscriptions(mode)
        self.clock = clock
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.network = "connecting"
        self.reset()

    def reset(self) -> None:
        self.last_iq: float | None = None
        self.profile: RadarProfile | None = None
        self.packet: int | None = None
        self.rf_error = False
        self.clear_cloud()
        self.trace = PhaseTrace()
        self.phase_samples: deque[list[float]] = deque(maxlen=1200)
        self.vitals = VitalsTracker(
            self.result_root, self.capture, clock=self.clock
        )

    def clear_cloud(self) -> None:
        self.cloud_filter = CloudFilter()
        self.unresolved: list[dict] = []
        self.last_cloud = None

    @property
    def stream(self) -> str | None:
        return self.vitals.stream

    @property
    def result_sequence(self) -> int | None:
        return self.vitals.result_sequence

    @property
    def last_result(self) -> float | None:
        return self.vitals.last_result

    @property
    def result_state(self) -> str | None:
        return self.vitals.result_state

    @property
    def metrics(self) -> dict[str, dict[str, float | None]]:
        return self.vitals.metrics

    @property
    def rate_samples(self) -> deque[list[float | None]]:
        return self.vitals.rate_samples

    @property
    def last_generation(self) -> int:
        return self.vitals.last_generation

    def set_network(self, state: str) -> None:
        """Follow the SDK connection: connecting, connected, reconnecting or access."""
        with self.lock:
            if state == self.network:
                return
            if self.network == "connected":
                self.reset()  # Observations of a lost connection are not current.
            self.network = state
            if state == "connected":
                self.ready.set()
            else:
                self.ready.clear()

    def disconnected(self, *_: Any) -> None:
        self.set_network("reconnecting")

    def on_message(self, _client: Any, _: Any, message: Any) -> None:
        """Compatibility entry for a Paho-style message with topic, retain and payload."""
        if message.retain or len(message.payload) > MAX_MESSAGE_BYTES:
            return
        try:
            frame = json.loads(message.payload)
        except (TypeError, ValueError):
            return
        self.receive(message.topic, frame)

    def receive(self, topic: str, frame: Any) -> None:
        """Decode one stream message already filtered by the SDK for this service."""
        try:
            if (
                not isinstance(frame, dict)
                or frame.get("device_id") != self.device
                or frame.get("instance_id") != self.instance
                or frame.get("fixture") is not False
            ):
                return
            with self.lock:
                if self.network != "connected":
                    return
                now = self.clock()
                if (
                    topic == self.iq_topic
                    and frame.get("stream_id") == self.capture
                    and frame.get("schema") == "finnox.cap.radar.iq.sample/1"
                ):
                    self.iq(frame, now)
                elif (
                    self.mode in {"vitals", "studio"}
                    and frame.get("schema") == "finnox.cap.radar.vitals.sample/1"
                ):
                    self.result(topic, frame, now)
        except (
            KeyError,
            TypeError,
            ValueError,
            AttributeError,
            OverflowError,
        ):
            return

    def result(
        self, topic: str, frame: dict[str, Any], now: float | None = None
    ) -> str | None:
        """Compatibility method for callers that feed decoded result messages."""

        return self.vitals.update(topic, frame, self.clock() if now is None else now)

    def iq(self, frame: dict[str, Any], now: float) -> None:
        data = frame["data"]
        if (
            data["shape"] != [2, 2, 256, 2]
            or data["axes"] != ["rx", "chirp", "sample", "iq"]
            or data["dtype"] != "int16_le"
            or data["encoding"] != "base64"
            or frame["quality"]["valid"] is not True
        ):
            return
        raw = base64.b64decode(data["values"], validate=True)
        if len(raw) != 4096:
            return
        packet = int(frame["sequence"])
        timestamp = int(frame["device_time"]["value"])
        if (
            not 0 <= packet < 2**32
            or timestamp < 0
            or frame["device_time"]["clock_domain"] != "radar_boot_us"
        ):
            return
        try:
            profile = RadarProfile.from_frame(frame)
        except (ValueError, KeyError, TypeError):
            self.rf_error = True
            self.clear_cloud()
            self.trace.reset()
            self.phase_samples.clear()
            self.last_iq, self.profile = now, None
            return
        if self.profile != profile or self.packet is None:
            self.clear_cloud()
            self.trace.reset()
            self.phase_samples.clear()
        elif packet != (self.packet + 1) % 2**32:
            if packet == self.packet:
                return
            self.trace.reset()
            self.phase_samples.clear()
        self.profile, self.packet, self.last_iq, self.rf_error = (
            profile,
            packet,
            now,
            False,
        )
        if self.mode == "cloud":
            if self.last_cloud is None or now - self.last_cloud >= 0.09:
                bins, power = spectrum(raw)
                self.update_cloud(bins, power, profile, now)
        else:
            bins, power = spectrum(raw)
            if self.mode == "studio" and (
                self.last_cloud is None or now - self.last_cloud >= 0.09
            ):
                self.update_cloud(bins, power, profile, now)
            sample = self.trace.update(bins, power, timestamp, profile.frame_hz)
            if sample is None or sample[0] == 0:
                self.phase_samples.clear()
            if sample is not None:
                self.phase_samples.append(sample)
                while (
                    len(self.phase_samples) > 1
                    and sample[0] - self.phase_samples[0][0] > 20
                ):
                    self.phase_samples.popleft()

    def update_cloud(self, bins, power, profile: RadarProfile, now: float) -> None:
        points = estimate_points(bins, power, profile)
        self.cloud_filter.update(points, now, profile.range_bin_m, profile.frame_hz)
        self.unresolved = [point for point in points if point["xyz_m"] is None]
        self.last_cloud = now

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            now = self.clock()
            iq = self.last_iq is not None and now - self.last_iq < 2
            metrics, rates = self.vitals.snapshot(now)
            fresh = self.vitals.fresh(now)
            if self.network != "connected":
                state = self.network
                cloud_state = vitals_state = state
            elif self.mode in {"cloud", "studio"}:
                state = "rf" if iq and self.rf_error else "live" if iq else "wait_iq"
                cloud_state = state
                vitals_state = (
                    "live" if self.vitals.result_state == "valid" else "quality"
                ) if fresh else (
                    "stale" if self.vitals.last_result is not None else "wait_result"
                )
            else:
                state = (
                    "live" if self.vitals.result_state == "valid" else "quality"
                ) if fresh else ("stale" if self.vitals.last_result is not None else "wait_result")
                cloud_state = state
                vitals_state = state
            return {
                "state": state,
                "states": {"cloud": cloud_state, "vitals": vitals_state},
                "profile": asdict(self.profile) if iq and self.profile else None,
                "geometry": [TX_X_MM, RX_Y_MM],
                "points": (
                    self.cloud_filter.snapshot(now) + (
                        self.unresolved if self.last_cloud is not None and now - self.last_cloud < 0.25 else []
                    )
                ) if iq else [],
                "phase": list(self.phase_samples) if iq else [],
                "phase_range": (
                    self.trace.bin * self.profile.range_bin_m
                    if iq and self.profile and self.trace.bin is not None
                    else None
                ),
                "metrics": metrics,
                "rates": rates,
            }
