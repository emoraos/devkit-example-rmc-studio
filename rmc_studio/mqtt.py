"""Broker transport for RMC Studio.

The transport attaches callbacks to a decoder. It does not parse radar payloads
or implement a second hardware protocol.

File version: 0.2.0
"""

from __future__ import annotations

from typing import Any

from .access import AccessFile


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
