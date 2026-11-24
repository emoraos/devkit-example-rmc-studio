"""Parse Finnox access files and bind one selected capture.

Finnox owns hardware discovery. This module validates the discovery result that
Finnox passes to an example and keeps its MQTT identity separate from signal
decoding.

File version: 0.2.0
"""

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any

MAX_ACCESS_BYTES = 16_384
TOKEN = re.compile(r"[A-Za-z0-9_-]{1,256}")


def _token(value: Any, name: str) -> str:
    if not isinstance(value, str) or TOKEN.fullmatch(value) is None:
        raise ValueError(f"{name} must be a Finnox topic token")
    return value


@dataclass(frozen=True)
class AccessFile:
    """Validated Broker settings from a Finnox app access file."""

    schema: str
    gateway_id: str
    host: str
    port: int
    username: str | None = None
    password: str = field(default="", repr=False)
    tls: bool = False

    @classmethod
    def from_mapping(cls, value: Any) -> "AccessFile":
        if not isinstance(value, dict):
            raise ValueError("Finnox app access must be an object")
        schema = value.get("schema")
        if schema != "finnox.app.access/1":
            raise ValueError("Expected a Finnox app access file")
        gateway = _token(value.get("gateway_id"), "gateway_id")
        host = value.get("host")
        port = value.get("port")
        username = value.get("username")
        password = value.get("password", "")
        tls = value.get("tls", False)
        if not isinstance(host, str) or not host or len(host) > 253:
            raise ValueError("host must be a non-empty Broker hostname or address")
        if type(port) is not int or not 1 <= port <= 65_535:
            raise ValueError("port must be an integer from 1 to 65535")
        if username is not None and (not isinstance(username, str) or not username):
            raise ValueError("username must be a non-empty string when present")
        if not isinstance(password, str):
            raise ValueError("password must be a string")
        if type(tls) is not bool:
            raise ValueError("tls must be a boolean")
        return cls(schema, gateway, host, port, username, password, tls)


def load_access(path: str | Path) -> AccessFile:
    """Read one bounded access file without accepting trailing data."""

    with Path(path).open("rb") as source:
        raw = source.read(MAX_ACCESS_BYTES + 1)
    if len(raw) > MAX_ACCESS_BYTES:
        raise ValueError("Finnox app access file is too large")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Finnox app access file is not valid UTF-8 JSON") from error
    return AccessFile.from_mapping(value)


@dataclass(frozen=True)
class CaptureSelection:
    """One device instance and capture selected through Finnox discovery."""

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

    def subscriptions(self, mode: str) -> list[tuple[str, int]]:
        if mode not in {"cloud", "vitals", "studio", "mic"}:
            raise ValueError(f"Unsupported mode: {mode}")
        topics = [] if mode == "mic" else [(self.iq_topic, 0)]
        if mode in {"vitals", "studio"}:
            topics.append((f"{self.vitals_root}+/json", 0))
        return topics
