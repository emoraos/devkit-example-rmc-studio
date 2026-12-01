"""Bind one selected capture to its radar topics.

EmoraOS Dev Kit Manager discovers the hardware. Its Python SDK owns the MQTT
connection. This module validates the selected capture and names its radar streams.

File version: 0.4.7
"""

from dataclasses import dataclass
import re
from typing import Any

TOKEN = re.compile(r"[A-Za-z0-9_-]{1,256}")


def _token(value: Any, name: str) -> str:
    if not isinstance(value, str) or TOKEN.fullmatch(value) is None:
        raise ValueError(f"{name} must be a Finnox topic token")
    return value


@dataclass(frozen=True)
class CaptureSelection:
    """One device instance and capture selected through the SDK catalog."""

    gateway_id: str
    device_id: str
    instance_id: str
    capture_id: str

    def __post_init__(self) -> None:
        for name in ("gateway_id", "device_id", "instance_id", "capture_id"):
            _token(getattr(self, name), name)

    @property
    def radar_prefix(self) -> str:
        return f"finnox/v1/{self.gateway_id}/dev/{self.device_id}/radar/"

    @property
    def iq_topic(self) -> str:
        return f"{self.radar_prefix}radar.iq/stream/{self.capture_id}/json"

    @property
    def vitals_root(self) -> str:
        return f"{self.radar_prefix}radar.vitals/stream/"

    @property
    def capture_events_topic(self) -> str:
        return f"{self.radar_prefix}radar.capture/events"

    def streams(self, mode: str) -> list[tuple[str, str | None]]:
        """SDK stream subscriptions as (capability, stream ID or None for all)."""
        if mode not in {"cloud", "vitals", "studio", "mic"}:
            raise ValueError(f"Unsupported mode: {mode}")
        streams: list[tuple[str, str | None]] = [] if mode == "mic" else [("radar.iq", self.capture_id)]
        if mode in {"vitals", "studio"}:
            streams.append(("radar.vitals", None))
        return streams

    def subscriptions(self, mode: str) -> list[tuple[str, int]]:
        """The MQTT topic filters of streams(mode), all QoS 0."""
        topics = {"radar.iq": self.iq_topic, "radar.vitals": f"{self.vitals_root}+/json"}
        return [(topics[capability], 0) for capability, _ in self.streams(mode)]
