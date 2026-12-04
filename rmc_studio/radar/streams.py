"""Decode the existing Finnox MQTT radar topics into UI-ready snapshots.

File version: 0.5.7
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
from .signal import PhaseWaveform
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
        comparison=None,
    ) -> None:
        self.selection = CaptureSelection(gateway, device, instance, capture)
        self.instance = instance
        self.device = device
        self.capture = capture
        self.mode = mode
        self.service_instance = service_instance
        self.comparison = comparison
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
        if self.comparison:
            self.comparison.reset()
        self.device_clock = None
        self.manager_status = {}
        self.manager_checked = None
        self.last_iq: float | None = None
        self.packet: int | None = None
        self.device_time: int | None = None
        self.iq_interval_us: int | None = None
        self.clear_cloud()
        self.waveform = PhaseWaveform(history_seconds=22.0)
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
    def phase_samples(self) -> list[list[float]]:
        return self.waveform.phase_samples

    @property
    def last_generation(self) -> int:
        return self.vitals.last_generation

    def set_network(self, state: str) -> None:
        """Follow the SDK connection: connecting, connected, reconnecting or access."""
        with self.lock:
            if state == self.network:
                return
            if self.network == "connected" and state != "connected":
                if self.comparison:
                    self.comparison.reset()
                self.device_clock = None
                self.manager_status = {}
                self.manager_checked = None
                self.waveform.mark_break(self.clock())
                self.last_iq = None
                self.packet = None
                self.device_time = None
                self.iq_interval_us = None
                self.clear_cloud()
                self.vitals.reset()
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

        return self.vitals.update(topic, frame, self.clock() if now is None else now, self.device_clock)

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
        interval_limit = (
            1.8 * self.iq_interval_us if self.iq_interval_us is not None else 1_800_000
        )
        if (
            interval_us is None
            or not 0 < interval_us <= interval_limit
            or now - self.last_iq >= 2
        ):
            self.clear_cloud()
            if self.last_iq is not None:
                self.waveform.mark_break(now)
            interval_us = None
        elif packet != (self.packet + 1) % 2**32:
            self.waveform.mark_break(now)
            interval_us = None
        self.iq_interval_us = interval_us
        self.packet, self.device_time, self.last_iq = packet, timestamp, now
        if self.device_clock is None:
            self.device_clock = timestamp * 1000, now
        if self.comparison:
            self.comparison.receive(raw, timestamp, packet, now)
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
            self.waveform.update(bins, power, timestamp, now)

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

    def observe_manager(self, device: dict[str, Any]) -> None:
        """Publish only diagnostic fields belonging to this device and capture."""
        session = device.get("session") or {}
        with self.lock:
            if self.capture_stopped:
                return
            if (device.get("id") != self.device or device.get("instance_id") != self.instance
                    or session.get("session_id") != self.capture):
                self.manager_status = {}
                self.manager_checked = None
                return
            state = session.get("state") or {}
            enabled = (session.get("outputs") or {}).get("inference")
            phase = state.get("inference")
            phases = {"connecting", "configuring", "connected", "streaming", "warming_up",
                      "waiting_for_data", "measuring", "valid", "low_confidence", "invalid",
                      "reconnecting", "stopped", "error", "disabled"}
            self.manager_status = {
                "phase": "disabled" if enabled is False else phase if phase in phases else None,
                "error": "INFERENCE_V3_URL" if state.get("error") == "INFERENCE_V3_URL" else None,
            }
            self.manager_checked = self.clock()

    def observe_calibration(self, calibration, unavailable):
        with self.lock:
            if self.comparison and not self.capture_stopped:
                self.comparison.calibrate(calibration, unavailable)

    def link_health(self, now: float) -> dict[str, Any]:
        manager_age = None if self.manager_checked is None else max(0, now - self.manager_checked)
        # SDK status is sampled independently of the stream; age it out on read failures.
        manager = self.manager_status if manager_age is not None and manager_age < 10 else {}
        return {
            "mqtt": self.network, "ws_phase": manager.get("phase"),
            "inference_protocol": self.vitals.protocol,
            "waveform_extension": self.vitals.waveform_extension,
            "ws_error": manager.get("error"), "manager_age_s": manager_age,
            "iq_age_s": None if self.last_iq is None else max(0, now - self.last_iq),
            "result_age_s": None if self.last_result is None else max(0, now - self.last_result),
            "result_interval_s": self.vitals.last_interval,
            "result_count": self.vitals.result_count, "result_gaps": self.vitals.result_gaps,
        }

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            now = self.clock()
            iq = self.last_iq is not None and now - self.last_iq < 2
            if self.last_iq is not None and not iq:
                self.waveform.mark_break(now)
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
                "wave_time": now,
                "comparison": (
                    self.comparison.snapshot(now, self.vitals.waveforms.anchor or self.device_clock)
                    if self.comparison and not self.capture_stopped else None
                ),
                "link_health": self.link_health(now),
                "inference_waves": self.vitals.waveforms.snapshot(now, self.vitals.fresh(now)),
                "phase_diagnostics": {
                    "current": iq and self.waveform.phase_bin is not None,
                    "range_bin": self.waveform.phase_bin if iq else None,
                    "points": [row[:2] for row in self.waveform.snapshot(now)],
                },
                "phase": self.waveform.phase_samples if iq else [],
                "phase_bin": self.waveform.phase_bin if iq else None,
                "metrics": metrics,
                "inference_rate_trends": self.vitals.rate_trends(now),
                "rates": rates,
            }
