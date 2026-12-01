"""Resolve a radar capture through the public EmoraOS Dev Kit Manager Python SDK.

File version: 0.4.3
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .access import CaptureSelection

if TYPE_CHECKING:  # The SDK is imported by the caller (rmc_studio.mqtt.open_client).
    from emoraos_manager import Client, DeviceInfo


def discover_rmc(client: Client) -> tuple[DeviceInfo, ...]:
    """List real RMC Module devices from one SDK catalog snapshot."""
    return tuple(
        device
        for device in client.devices()
        if not device.fixture and device.raw.get("adapter_id") == "rmc.usb"
    )


def select_capture(client: Client, uid: str, gateway_id: str) -> CaptureSelection:
    """Get the current raw-IQ capture for a full hardware UID.

    Args:
        client: Open viewer or operator SDK client.
        uid: Full device hardware UID copied from the catalog.
        gateway_id: Gateway from the app access file used for the stream.

    Returns:
        The device ID, current connection instance and capture ID.

    Raises:
        ValueError: The gateway differs or the device has no active raw capture.
        FinnoxError: The SDK cannot read this exact device instance.
    """
    if client.connection.gateway_id != gateway_id:
        raise ValueError("The SDK and stream access file target different Finnox gateways")
    device = client.device(uid).refresh()
    raw = device.raw
    session = raw.get("session") or {}
    state = session.get("state") or {}
    outputs = session.get("outputs") or {}
    if (
        device.fixture
        or not device.enabled
        or raw.get("adapter_id") != "rmc.usb"
        or state.get("capture") != "receiving"
        or outputs.get("raw") is not True
        or not session.get("session_id")
    ):
        raise ValueError("Start raw IQ capture for this RMC Module in EmoraOS Dev Kit Manager first")
    return CaptureSelection(gateway_id, device.id, device.instance_id, session["session_id"])
