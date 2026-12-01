"""RMC Studio on the EmoraOS Dev Kit Manager Python SDK connection layer (DESIGN-r2 D11).

File version: 0.4.6
"""

import base64
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

from rmc_studio import mqtt
from rmc_studio.access import CaptureSelection
from rmc_studio.mqtt import StreamPump, radar_subscription, require_sdk
from rmc_studio.radar import RadarStreams
from test_radar import PROJECTED, iq

ROOT = Path(__file__).resolve().parents[1]


def iq_frame(sequence, **fields):
    frame = dict(PROJECTED, schema="finnox.cap.radar.iq.sample/1", stream_id="capture", sequence=sequence,
                 device_id="radar", instance_id="instance", fixture=False, quality={"valid": True},
                 device_time={"clock_domain": "radar_boot_us", "value": 25_000 * (sequence + 1)},
                 data={"shape": [2, 2, 256, 2], "axes": ["rx", "chirp", "sample", "iq"], "dtype": "int16_le",
                       "encoding": "base64", "values": base64.b64encode(iq()).decode()})
    return {**frame, **fields}


class Subscription:
    def __init__(self, state="ready", link=1):
        self.state, self.link, self.events = state, link, []

    def next(self, timeout):
        return self.events.pop(0) if self.events else None


class Pump(unittest.TestCase):
    def setUp(self):
        self.decoder = RadarStreams("demo", "radar", "instance", "capture", "cloud")
        self.topic = self.decoder.iq_topic

    def test_states_follow_the_sdk_and_a_new_connection_drops_old_data(self):
        subscription = Subscription(state="subscribing", link=None)
        pump = StreamPump([subscription], self.decoder)
        pump.sync()
        self.assertEqual(self.decoder.network, "connecting")
        subscription.state, subscription.link = "ready", 1
        pump.sync()
        self.assertEqual(self.decoder.snapshot()["state"], "wait_iq")
        subscription.events.append(SimpleNamespace(topic=self.topic, raw=iq_frame(0)))
        self.assertEqual(pump.drain(), 1)
        self.assertEqual(self.decoder.snapshot()["state"], "live")
        subscription.state, subscription.link = "reconnecting", None
        pump.sync()
        self.assertEqual(self.decoder.snapshot()["state"], "reconnecting")
        self.assertIsNone(self.decoder.last_iq)
        subscription.state, subscription.link = "ready", 2
        pump.sync()
        self.assertEqual(self.decoder.snapshot()["state"], "wait_iq")
        # Resubscribed between two polls: still a new connection, so old data goes.
        subscription.events.append(SimpleNamespace(topic=self.topic, raw=iq_frame(1)))
        pump.drain()
        self.assertEqual(self.decoder.snapshot()["state"], "live")
        subscription.link = 3
        pump.sync()
        self.assertEqual(self.decoder.snapshot()["state"], "wait_iq")
        subscription.state = "denied"
        pump.sync()
        self.assertEqual(self.decoder.snapshot()["state"], "access")

    def test_decoder_keeps_its_own_identity_checks(self):
        pump = StreamPump([Subscription()], self.decoder)
        pump.sync()
        for wrong in (dict(instance_id="old"), dict(device_id="other"), dict(fixture=True), dict(stream_id="other")):
            pump.subscriptions[0].events.append(SimpleNamespace(topic=self.topic, raw=iq_frame(0, **wrong)))
        pump.drain()
        self.assertIsNone(self.decoder.last_iq)


class Packaging(unittest.TestCase):
    def test_no_own_mqtt_client_or_access_parser(self):
        sources = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "rmc_studio").rglob("*.py"))
        self.assertNotIn("paho", sources)
        self.assertNotIn("load_access", sources)
        self.assertNotIn("AccessFile", sources)
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('radar = ["emoraos-manager>=0.4,<0.5"]', pyproject)

    def test_sdk_without_reconnecting_streams_is_refused(self):
        old = ModuleType("emoraos_manager")
        old.__version__, old.Client = "0.3.9", type("Client", (), {})
        with patch.dict(sys.modules, {"emoraos_manager": old}):
            with self.assertRaisesRegex(RuntimeError, r"emoraos-manager>=0.4,<0.5; found 0.3.9"):
                require_sdk()
        old.__version__ = "0.4.0"
        with patch.dict(sys.modules, {"emoraos_manager": old}):
            with self.assertRaisesRegex(RuntimeError, "found 0.4.0"):
                require_sdk()
        with patch.dict(sys.modules, {"emoraos_manager": None, "finnox": old}):
            with self.assertRaisesRegex(RuntimeError, "EmoraOS Dev Kit Manager Python SDK"):
                require_sdk()
        self.assertTrue(callable(require_sdk().Client.subscribe_stream))

    def test_cli_reports_sdk_connection_errors_and_exits_1(self):
        from contextlib import redirect_stderr
        from io import StringIO

        from rmc_studio.cli import main

        with tempfile.TemporaryDirectory() as tmp, redirect_stderr(StringIO()) as err:
            with self.assertRaises(SystemExit) as stop:
                main(["--mode", "cloud", "--access", str(Path(tmp) / "missing.json"),
                      "--device", "rmc_x", "--instance", "i", "--capture", "c"])
        self.assertEqual(stop.exception.code, 1)
        self.assertIn("Cannot start RMC Studio:", err.getvalue())
        self.assertIn("[INVALID_ACCESS_FILE]", err.getvalue())


MOSQUITTO = shutil.which("mosquitto") or ("/usr/local/sbin/mosquitto" if Path("/usr/local/sbin/mosquitto").exists() else None)


@unittest.skipUnless(MOSQUITTO, "Mosquitto is not installed")
class RealBroker(unittest.TestCase):
    """The real SDK and Mosquitto: frames flow, a broker restart is survived."""

    def setUp(self):
        import paho.mqtt.client as paho

        self.paho = paho
        self.tmp = tempfile.TemporaryDirectory()
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.config = Path(self.tmp.name) / "mosquitto.conf"
        self.config.write_text(f"listener {self.port} 127.0.0.1\nallow_anonymous true\npersistence false\n")
        self.access = Path(self.tmp.name) / "viewer-access.json"
        self.access.write_text(json.dumps(dict(schema="finnox.app.access/1", gateway_id="demo", client_scope="viewer",
                                               host="127.0.0.1", port=self.port, username="v", password="v", tls=False)))
        self.start()

    def start(self):
        self.broker = subprocess.Popen([MOSQUITTO, "-c", str(self.config)], stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)
        until = time.monotonic() + 5
        while True:
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", self.port)) == 0:
                    break
            self.assertLess(time.monotonic(), until)
            time.sleep(.02)
        self.service = self.paho.Client(self.paho.CallbackAPIVersion.VERSION2, protocol=self.paho.MQTTv5)
        self.service.connect("127.0.0.1", self.port)
        self.service.loop_start()
        health = json.dumps(dict(schema="finnox.gateway.health/1", service_instance="service_one", online=True))
        self.service.publish("finnox/v1/demo/sys/health", health, qos=1, retain=True).wait_for_publish(2)

    def stop(self):
        self.service.disconnect()
        self.service.loop_stop()
        self.broker.terminate()
        self.broker.wait(5)

    def tearDown(self):
        self.stop()
        self.tmp.cleanup()

    def send(self, selection, sequence):
        frame = dict(iq_frame(sequence), device_id=selection.device_id, service_instance="service_one")
        self.service.publish(selection.iq_topic, json.dumps(frame), qos=0).wait_for_publish(2)

    def wait_state(self, stream, state, timeout=6):
        until = time.monotonic() + timeout
        while stream.snapshot()["state"] != state:
            if time.monotonic() > until:
                self.fail(f"state {stream.snapshot()['state']!r}, expected {state!r}")
            time.sleep(.02)

    def test_frames_flow_and_resume_after_a_broker_restart(self):
        with mqtt.open_client(self.access) as client:
            selection = CaptureSelection("demo", "radar", "instance", "capture")
            with radar_subscription(client, selection, mode="cloud", timeout=3) as stream:
                self.assertEqual(stream.snapshot()["state"], "wait_iq")
                self.send(selection, 0)
                self.wait_state(stream, "live", 2)
                self.stop()
                self.wait_state(stream, "reconnecting", 3)
                self.assertEqual(stream.snapshot()["points"], [])
                self.start()
                self.wait_state(stream, "wait_iq", 6)  # SDK reconnected and resubscribed.
                self.send(selection, 1)
                self.wait_state(stream, "live", 2)
                self.assertFalse(client.connection.closed)
        self.assertTrue(client.connection.closed)


if __name__ == "__main__":
    unittest.main()
