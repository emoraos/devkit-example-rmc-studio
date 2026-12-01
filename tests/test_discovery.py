"""Contracts for discovery and the reusable MQTT subscription.

File version: 0.4.8
"""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from rmc_studio.access import CaptureSelection
from rmc_studio.discovery import discover_rmc, select_capture
from rmc_studio.mqtt import StreamPump, radar_subscription
from test_sdk_transport import iq_frame


class Subscription:
    def __init__(self, capability, stream_id, state):
        self.capability, self.stream_id, self.state, self.link = capability, stream_id, state, 1
        self.closed = False

    def next(self, timeout):
        return None

    def close(self):
        self.closed, self.state = True, "closed"


class SdkClient:
    """The two SDK calls radar_subscription uses: connection and subscribe_stream."""

    def __init__(self, state="ready"):
        self.connection = SimpleNamespace(gateway_id="example")
        self.state, self.subscriptions = state, []

    def subscribe_stream(self, device_id, capability, stream_id=None):
        self.subscriptions.append(Subscription(capability, stream_id, self.state))
        return self.subscriptions[-1]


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

    @patch("rmc_studio.mqtt.require_sdk", return_value=SimpleNamespace())
    def test_stream_context_releases_after_caller_exception_and_timeout(self, _sdk):
        selection = CaptureSelection("example", "rmc_example", "device", "capture")
        client = SdkClient()
        with self.assertRaisesRegex(LookupError, "problem"):
            with radar_subscription(client, selection, mode="cloud") as stream:
                self.assertEqual(stream.topics, [(selection.iq_topic, 0)])
                self.assertEqual(stream.network, "connected")
                raise LookupError("problem")
        self.assertEqual([(s.capability, s.stream_id) for s in client.subscriptions], [("radar.iq", "capture")])
        self.assertTrue(all(s.closed for s in client.subscriptions))
        waiting = SdkClient(state="subscribing")
        with self.assertRaisesRegex(TimeoutError, "connecting"):
            with radar_subscription(waiting, selection, timeout=.1):
                self.fail("The context must await the subscription")
        self.assertEqual([(s.capability, s.stream_id) for s in waiting.subscriptions],
                         [("radar.iq", "capture"), ("radar.vitals", None)])
        self.assertTrue(all(s.closed for s in waiting.subscriptions))
        with self.assertRaisesRegex(ValueError, "different"):
            with radar_subscription(SdkClient(), CaptureSelection("other", "rmc_example", "device", "capture")):
                pass
        with self.assertRaisesRegex(RuntimeError, "emoraos-manager"):
            with radar_subscription(SimpleNamespace(connection=client.connection), selection):
                pass

    def test_capture_stop_uses_optional_sdk_event_subscription_and_clears_study(self):
        selection = CaptureSelection("example", "rmc_DEMO", "instance", "capture")
        client = SdkClient()
        client.service_instance = "service_one"
        client.device = Mock()
        device = client.device.return_value
        event_subscription = Subscription("radar.capture", None, "ready")
        device.subscribe_events.return_value = event_subscription
        sdk = SimpleNamespace(Device=SimpleNamespace(subscribe_events=lambda *args: None))
        with (
            patch("rmc_studio.mqtt.require_sdk", return_value=sdk),
            patch("rmc_studio.mqtt.StreamPump", wraps=StreamPump) as pump,
        ):
            with radar_subscription(client, selection, mode="studio") as stream:
                self.assertNotIn(event_subscription, pump.call_args.args[0])
                client.device.assert_called_once_with("DEMO", timeout=8)
                capability, receive = device.subscribe_events.call_args.args
                self.assertEqual(capability, "radar.capture")
                sample = iq_frame(0, device_id=selection.device_id)
                stream.receive(selection.iq_topic, sample)
                self.assertEqual(stream.snapshot()["states"]["cloud"], "live")
                event = {
                    "schema": "finnox.cap.radar.capture.event/1", "event": "stopped",
                    "device_id": selection.device_id, "device_uid": "DEMO",
                    "instance_id": "instance", "service_instance": "service_one",
                    "capture_session": "capture", "fixture": False,
                }
                for key in ("device_uid", "instance_id", "service_instance", "capture_session"):
                    receive(SimpleNamespace(topic=selection.capture_events_topic, raw=event | {key: "wrong"}))
                    self.assertEqual(stream.snapshot()["states"]["cloud"], "live")
                receive(SimpleNamespace(topic=selection.iq_topic, raw=event))
                self.assertEqual(stream.snapshot()["states"]["cloud"], "live")
                receive(SimpleNamespace(topic=selection.capture_events_topic, raw=event))
                stream.receive(selection.iq_topic, iq_frame(1, device_id=selection.device_id))
                snapshot = stream.snapshot()
                self.assertEqual(snapshot["state"], "capture_stopped")
                self.assertEqual(snapshot["points"], [])
                self.assertEqual(snapshot["phase"], [])
        self.assertTrue(event_subscription.closed)
