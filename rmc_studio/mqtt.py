"""Radar stream lifecycle on the EmoraOS Dev Kit Manager Python SDK connection layer.

RMC Studio has no MQTT client of its own. ``emoraos_manager.Client`` reads the access
file, connects, reconnects with a 1-30 s backoff and subscribes again; this
module moves its stream events into a decoder. It does not parse radar payloads.

File version: 0.5.5
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import re
import threading
from typing import TYPE_CHECKING, Any, Iterator

from .access import CaptureSelection

if TYPE_CHECKING:
    from emoraos_manager import Client

    from .radar import RadarStreams

SDK_REQUIREMENT = ">=0.4,<0.5"


def require_sdk() -> Any:
    """Return the ``emoraos_manager`` module when it provides reconnecting stream subscriptions."""
    try:
        import emoraos_manager as sdk
    except ImportError as error:
        raise RuntimeError(f"Radar modes need the EmoraOS Dev Kit Manager Python SDK (emoraos-manager{SDK_REQUIREMENT})") from error
    version = getattr(sdk, "__version__", "")
    parts = tuple(int(value) for value in re.findall(r"[0-9]+", version)[:2])
    if parts != (0, 4) or not callable(getattr(getattr(sdk, "Client", None), "subscribe_stream", None)):
        raise RuntimeError(f"Radar modes need emoraos-manager{SDK_REQUIREMENT}; found {version or 'unknown'}")
    return sdk


def open_client(access: str | Path, *, timeout: float = 8) -> Client:
    """Connect a viewer or operator SDK client with a Finnox app access file."""
    sdk = require_sdk()
    try:
        return sdk.Client(access, timeout=timeout)
    except sdk.FinnoxError as error:
        raise RuntimeError(f"{error.reason} [{error.code}] {error.next_step}") from None


class StreamPump:
    """Deliver SDK stream events to one decoder and mirror the connection state."""

    def __init__(self, subscriptions: list[Any], decoder: Any, *, idle: float = 0.02) -> None:
        self.subscriptions, self.decoder, self.idle = subscriptions, decoder, idle
        self._stop = threading.Event()
        self._links: tuple[Any, ...] | None = None
        self._thread = threading.Thread(target=self._run, name="rmc-stream", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive() and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)

    def sync(self) -> None:
        """Map subscription states to the decoder network state."""
        states = {subscription.state for subscription in self.subscriptions}
        if "denied" in states:
            self.decoder.set_network("access")
        elif states == {"ready"}:
            links = tuple(subscription.link for subscription in self.subscriptions)
            if self._links is not None and links != self._links:
                # Subscribed again on a new connection: data of the old one is not current.
                self.decoder.set_network("reconnecting")
            self._links = links
            self.decoder.set_network("connected")
        else:
            self.decoder.set_network("connecting" if self._links is None else "reconnecting")

    def drain(self) -> int:
        delivered = 0
        for subscription in self.subscriptions:
            while (event := subscription.next(timeout=0.001)) is not None:
                self.decoder.receive(event.topic, event.raw)
                delivered += 1
        return delivered

    def _run(self) -> None:
        while not self._stop.is_set():
            self.sync()
            if not self.drain():
                self._stop.wait(self.idle)


@contextmanager
def radar_subscription(
    client: Client,
    selection: CaptureSelection,
    *,
    mode: str = "vitals",
    timeout: float = 8,
) -> Iterator[RadarStreams]:
    """Open ready radar streams on an SDK client and release them on exit.

    Args:
        client: Open ``emoraos_manager.Client`` (viewer or operator) for the selection's gateway.
        selection: Exact gateway, device instance and capture.
        mode: "cloud" for raw IQ; "vitals" or "studio" also subscribes to rates.
        timeout: Maximum wait for the stream subscriptions, in seconds.

    Yields:
        A stream decoder whose snapshot contains current observations. After a
        lost connection the SDK reconnects; the decoder reports "reconnecting",
        drops the old data and continues with the new connection.

    Raises:
        ValueError: The client and selection gateways differ or mode is unsupported.
        RuntimeError: The client has no stream subscriptions (SDK missing the required subscription API).
        TimeoutError: The subscriptions were not acknowledged within the wait.
    """
    if client.connection.gateway_id != selection.gateway_id:
        raise ValueError("The stream selection belongs to a different Finnox gateway")
    if mode not in {"cloud", "vitals", "studio"}:
        raise ValueError(f"Unsupported radar mode: {mode}")
    if not callable(getattr(client, "subscribe_stream", None)):
        raise RuntimeError(f"Radar modes need emoraos-manager{SDK_REQUIREMENT}")

    from .radar import RadarStreams
    from .radar.comparison import LocalComparison
    from .radar.private_calibration import query_calibration

    comparison = LocalComparison() if mode in {"vitals", "studio"} and selection.device_id.startswith("rmc_") else None
    stream = RadarStreams(
        selection.gateway_id,
        selection.device_id,
        selection.instance_id,
        selection.capture_id,
        mode,
        service_instance=getattr(client, "service_instance", None),
        comparison=comparison,
    )
    subscriptions: list[Any] = []
    device = None
    status_thread = None
    calibration_thread = None
    status_stop = threading.Event()
    capture_events = None
    pump = None
    try:
        for capability, stream_id in selection.streams(mode):
            subscriptions.append(client.subscribe_stream(selection.device_id, capability, stream_id))
        pump = StreamPump(subscriptions, stream)
        pump.start()
        if not stream.ready.wait(timeout):
            raise TimeoutError(f"MQTT subscription was not ready (state: {stream.network})")
        device_type = getattr(require_sdk(), "Device", None)
        if callable(getattr(device_type, "subscribe_events", None)) and selection.device_id.startswith("rmc_"):
            device = client.device(selection.device_id[4:], timeout=timeout)

            def capture_event(event):
                stream.receive(event.topic, event.raw)

            # The SDK dispatches this subscription's queue to the callback.
            capture_events = device.subscribe_events("radar.capture", capture_event)
        if mode in {"studio", "vitals"} and selection.device_id.startswith("rmc_"):
            def observe_status():
                # Never block the IQ pump on an SDK management request.
                handle = device
                while not status_stop.is_set():
                    try:
                        if handle is None:
                            handle = client.device(selection.device_id[4:], timeout=1)
                        info = handle.refresh(timeout=1)
                        stream.observe_manager(info.raw)
                    except require_sdk().FinnoxError:
                        handle = None  # Reacquire after SDK reconnect; old observations expire.
                    if status_stop.wait(2):
                        break

            status_thread = threading.Thread(target=observe_status, name="rmc-link-status", daemon=True)
            status_thread.start()
        if comparison is not None:
            def observe_calibration():
                while not status_stop.is_set():
                    try:
                        if stream.capture_stopped:
                            return
                        stream.observe_calibration(
                            *query_calibration(selection, getattr(client, "service_instance", None))
                        )
                    finally:
                        status_stop.wait(.5)

            calibration_thread = threading.Thread(
                target=observe_calibration, name="rmc-active-calibration", daemon=True
            )
            calibration_thread.start()
        yield stream
    finally:
        status_stop.set()
        if status_thread is not None:
            status_thread.join(timeout=3)
        if calibration_thread is not None:
            calibration_thread.join(timeout=2)
        if capture_events is not None:
            capture_events.close()
        if pump is not None:
            pump.stop()
        if comparison is not None:
            comparison.close()
        for subscription in subscriptions:
            subscription.close()
