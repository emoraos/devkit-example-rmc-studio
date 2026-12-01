"""Decode the existing Finnox MQTT radar topics into UI-ready snapshots.

File version: 0.4.7
"""

from __future__ import annotations

import base64
from collections import deque
import json
import threading
import time
from typing import Any, Callable

from rmc_studio.access import CaptureSelection

from .cloud_filter import CloudFilter
from .point_cloud import decode_point_cloud, spectrum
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
        *,
        service_instance: str | None = None,
    ) -> None:
        self.selection = CaptureSelection(gateway, device, instance, capture)
        self.instance = instance
        self.device = device
        self.capture = capture
        self.mode = mode
        self.service_instance = service_instance
        self.iq_topic = self.selection.iq_topic
        self.result_root = self.selection.vitals_root
        self.topics = self.selection.subscriptions(mode)
        self.clock = clock
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.network = "connecting"
        self.capture_stopped = False
        self.reset()

    def reset(self) -> None:
        self.last_iq: float | None = None
        self.packet: int | None = None
        self.device_time: int | None = None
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
        self.cloud_available = False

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
                if self.network != "connected" or self.capture_stopped:
                    return
                now = self.clock()
                if (
                    topic == self.selection.capture_events_topic
                    and frame.get("schema") == "finnox.cap.radar.capture.event/1"
                    and frame.get("event") == "stopped"
                    and frame.get("capture_session") == self.capture
                    and self.service_instance
                    and frame.get("service_instance") == self.service_instance
                    and self.device.startswith("rmc_")
                    and frame.get("device_uid") == self.device[4:]
                ):
                    self.reset()
                    self.capture_stopped = True
                elif (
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
        if packet == self.packet:
            return
        interval_us = None if self.device_time is None else timestamp - self.device_time
        if interval_us is None or not 0 < interval_us < 2_000_000 or now - self.last_iq >= 2:
            self.clear_cloud()
            self.trace.reset()
            self.phase_samples.clear()
            interval_us = None
        elif packet != (self.packet + 1) % 2**32:
            self.trace.reset()
            self.phase_samples.clear()
            interval_us = None
        self.packet, self.device_time, self.last_iq = packet, timestamp, now
        if self.mode in {"cloud", "studio"}:
            points = decode_point_cloud(frame.get("point_cloud"))
            if points is None:
                if self.cloud_available:
                    self.clear_cloud()
            else:
                self.cloud_available = True
                if self.last_cloud is None or now - self.last_cloud >= 0.09:
                    self.update_cloud(points, now, (interval_us or 0) / 1e6)
        if self.mode in {"vitals", "studio"}:
            bins, power = spectrum(raw)
            sample = self.trace.update(bins, power, timestamp)
            if sample is None or sample[0] == 0:
                self.phase_samples.clear()
            if sample is not None:
                self.phase_samples.append(sample)
                while (
                    len(self.phase_samples) > 1
                    and sample[0] - self.phase_samples[0][0] > 20
                ):
                    self.phase_samples.popleft()

    def update_cloud(self, points: list[dict], now: float, period_s: float) -> None:
        self.cloud_filter.update(points, now, period_s)
        self.unresolved = [point for point in points if point["xyz_m"] is None]
        self.last_cloud = now

    def vitals_state(self, now: float, has_iq: bool) -> str:
        if not self.vitals.fresh(now):
            if self.vitals.last_result is not None:
                return "stale"
            return "wait_result" if has_iq else "wait_iq"
        state = self.vitals.result_state
        if state == "valid" and any(
            reading["value"] is not None for reading in self.vitals.metrics.values()
        ):
            return "live"
        if state == "warming_up":
            return "vitals_warming_up"
        if self.vitals.low_confidence:
            return "vitals_low_confidence"
        if state == "measuring":
            return "vitals_measuring"
        if state == "waiting_for_data":
            return "wait_iq"
        return "vitals_unavailable"

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            now = self.clock()
            iq = self.last_iq is not None and now - self.last_iq < 2
            metrics, rates = self.vitals.snapshot(now)
            if self.capture_stopped or self.network != "connected":
                state = "capture_stopped" if self.capture_stopped else self.network
                cloud_state = vitals_state = state
            else:
                cloud_state = ("live" if self.cloud_available else "cloud_unavailable") if iq else "wait_iq"
                vitals_state = self.vitals_state(now, iq)
                state = vitals_state if self.mode == "vitals" else cloud_state
            return {
                "state": state,
                "states": {"cloud": cloud_state, "vitals": vitals_state},
                "points": (
                    self.cloud_filter.snapshot(now) + (
                        self.unresolved if self.last_cloud is not None and now - self.last_cloud < 0.25 else []
                    )
                ) if iq else [],
                "phase": list(self.phase_samples) if iq else [],
                "phase_bin": self.trace.bin if iq else None,
                "metrics": metrics,
                "rates": rates,
            }
