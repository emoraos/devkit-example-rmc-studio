"""Contracts for discovery and the reusable MQTT subscription.

File version: 0.2.1
"""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from rmc_studio.access import AccessFile, CaptureSelection
from rmc_studio.discovery import discover_rmc, select_capture
from rmc_studio.mqtt import radar_subscription


class DiscoveryTest(unittest.TestCase):
    def test_select_fresh_capture_for_exact_uid(self):
        uid = "0123456789ABCDEF01234567"
        radar = SimpleNamespace(
            fixture=False, enabled=True, id="rmc_" + uid, instance_id="current",
            raw={"adapter_id": "rmc.usb", "session": {
                "session_id": "capture_1", "state": {"capture": "receiving"},
                "outputs": {"raw": True},
            }},
        )
        client = Mock()
        client.connection.gateway_id = "example"
        client.devices.return_value = (
            radar,
            SimpleNamespace(fixture=True, raw=radar.raw),
            SimpleNamespace(fixture=False, raw={"adapter_id": "wireless"}),
        )
        client.device.return_value.refresh.return_value = radar
        self.assertEqual(discover_rmc(client), (radar,))
        self.assertEqual(
            select_capture(client, uid, "example"),
            CaptureSelection("example", radar.id, "current", "capture_1"),
        )
        client.device.assert_called_once_with(uid)
        client.device.return_value.refresh.assert_called_once_with()
        radar.raw["session"]["outputs"]["raw"] = False
        with self.assertRaisesRegex(ValueError, "raw IQ"):
            select_capture(client, uid, "example")
        with self.assertRaisesRegex(ValueError, "different"):
            select_capture(client, uid, "other_gateway")

    def test_mqtt_context_releases_after_caller_exception_and_timeout(self):
        access = AccessFile("finnox.app.access/1", "example", "localhost", 1883)
        selection = CaptureSelection("example", "rmc_example", "device", "capture")
        with patch("rmc_studio.mqtt.connect") as connect:
            def ack(_access, stream):
                stream.ready.set()
                return connect.return_value
            connect.side_effect = ack
            with self.assertRaisesRegex(LookupError, "problem"):
                with radar_subscription(access, selection, mode="cloud") as stream:
                    self.assertEqual(stream.topics, [(selection.iq_topic, 0)])
                    raise LookupError("problem")
            connect.return_value.disconnect.assert_called_once_with()
            connect.return_value.loop_stop.assert_called_once_with()
            connect.reset_mock()
            connect.side_effect = None
            with self.assertRaises(TimeoutError):
                with radar_subscription(access, selection, timeout=0):
                    self.fail("The context must await the subscription")
            connect.return_value.disconnect.assert_called_once_with()
            connect.return_value.loop_stop.assert_called_once_with()
