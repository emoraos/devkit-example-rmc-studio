"""Broker transport for RMC Studio.

The transport attaches callbacks to a decoder. It does not parse radar payloads
or implement a second hardware protocol.

File version: 0.2.1
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, Iterator

from .access import AccessFile, CaptureSelection

if TYPE_CHECKING:
    from .radar import RadarStreams


def create_client(access: AccessFile) -> Any:
    """Create a Paho MQTT 5 client with the access-file credentials."""

    try:
        import paho.mqtt.client as mqtt
    except ImportError as error:
        raise RuntimeError("paho-mqtt 2.x is required for radar examples") from error
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv5)
    if access.username:
        client.username_pw_set(access.username, access.password)
    if access.tls:
        client.tls_set()
    return client


def connect(access: AccessFile, decoder: Any) -> Any:
    """Connect a decoder to its Broker and start the Paho network loop."""

    client = create_client(access)
    client.on_connect = decoder.connect_ack
    client.on_subscribe = decoder.subscribe_ack
    client.on_disconnect = decoder.disconnected
    client.on_message = decoder.on_message
    client.connect_async(access.host, access.port, keepalive=10)
    client.loop_start()
    return client


@contextmanager
def radar_subscription(
    access: AccessFile,
    selection: CaptureSelection,
    *,
    mode: str = "vitals",
    timeout: float = 8,
) -> Iterator[RadarStreams]:
    """Open a ready radar stream and release MQTT resources on exit.

    Args:
        access: Connection details for the Finnox MQTT broker.
        selection: Exact gateway, device instance and capture.
        mode: "cloud" for raw IQ; "vitals" or "studio" also subscribes to rates.
        timeout: Maximum wait for the MQTT subscription acknowledgement, in seconds.

    Yields:
        A stream decoder whose snapshot contains current observations.

    Raises:
        ValueError: Access and selection gateways differ or mode is unsupported.
        TimeoutError: The subscriptions were not acknowledged within the wait.
    """
    if access.gateway_id != selection.gateway_id:
        raise ValueError("The stream selection belongs to a different Finnox gateway")
    if mode not in {"cloud", "vitals", "studio"}:
        raise ValueError(f"Unsupported radar mode: {mode}")

    from .radar import RadarStreams

    stream = RadarStreams(
        selection.gateway_id,
        selection.device_id,
        selection.instance_id,
        selection.capture_id,
        mode,
    )
    client = connect(access, stream)
    try:
        if not stream.ready.wait(timeout):
            raise TimeoutError(f"MQTT subscription was not ready (state: {stream.network})")
        yield stream
    finally:
        try:
            client.disconnect()
        finally:
            client.loop_stop()
