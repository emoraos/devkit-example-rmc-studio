# File version: 0.5.4
import base64
import json
import math
from types import SimpleNamespace
import unittest

import numpy as np
from radar import PhaseTrace, decode_point_cloud, spectrum
from rmc_studio.access import CaptureSelection
from rmc_studio.cli import parser
from rmc_studio.radar import (
    RadarStreams as PackagedRadarStreams,
    parse_metrics,
)
from rmc_studio.radar.cloud_filter import CloudFilter
from rmc_studio.web import __name__ as web_package_name
from streams import RadarStreams

POINT = {"range_m": 2.1, "xyz_m": [2.0, .4, -.2], "level_db": 29.0}
PROJECTED = {"point_cloud": {"status": "valid", "points": [POINT]}}


def iq(phase=0):
    wave = 1200 * np.exp(1j * (2 * math.pi * 19 * np.arange(256) / 256 + phase))
    wave = np.broadcast_to(wave, (2, 2, 256))
    return np.stack((wave.real, wave.imag), axis=-1).astype("<i2").tobytes()


class RadarTest(unittest.TestCase):
    def test_public_imports_and_capture_streams_are_stable(self):
        self.assertIs(RadarStreams, PackagedRadarStreams)
        selection = CaptureSelection("demo","radar","instance","capture")
        self.assertEqual(selection.streams("cloud"), [("radar.iq", "capture")])
        self.assertEqual(selection.streams("vitals"), [("radar.iq", "capture"), ("radar.vitals", None)])
        self.assertEqual(selection.streams("mic"), [])
        self.assertEqual(
            selection.subscriptions("vitals"),
            [(selection.iq_topic,0),(selection.vitals_root+"+/json",0)],
        )
        self.assertEqual(
            selection.subscriptions("studio"),
            [(selection.iq_topic,0),(selection.vitals_root+"+/json",0)],
        )
        self.assertEqual(parser().parse_args([]).mode, "studio")
        self.assertEqual(web_package_name, "rmc_studio.web")

    def test_invalid_metrics_and_access_tokens_are_rejected(self):
        metrics = parse_metrics({"metrics":{
            "heart_rate":{"value":72,"valid":True,"confidence":1.2},
            "respiratory_rate":{"value":-1,"valid":True},
        }})
        self.assertEqual(metrics["heart_rate"], {"value":72.0,"confidence":None})
        self.assertEqual(metrics["respiratory_rate"]["value"], None)
        with self.assertRaises(ValueError):
            CaptureSelection("bad topic","radar","instance","capture")

    def test_projected_cloud_preserves_body_coordinates_and_missing_direction(self):
        unresolved = POINT | {"xyz_m": None}
        decoded = decode_point_cloud({"status": "valid", "points": [
            POINT | {"private_extension": "ignored"}, unresolved,
        ]})
        self.assertEqual(decoded, [POINT, unresolved])
        self.assertEqual(decode_point_cloud({"status": "valid", "points": []}), [])
        self.assertIsNone(decode_point_cloud({"status": "unavailable", "points": []}))
        self.assertIsNone(decode_point_cloud(None))
        for xyz in ([5, 3], [float("nan"), 1, 0], [True, 0, 0]):
            self.assertIsNone(decode_point_cloud({"status": "valid", "points": [POINT | {"xyz_m": xyz}]}))

    def test_cloud_confirms_filters_and_expires_tracks_without_mixing_echoes(self):
        def echo(x, y, level=30):
            xyz = [x, y, 0.2]
            return {"xyz_m": xyz, "range_m": math.hypot(*xyz), "level_db": level}

        cloud = CloudFilter()
        cloud.update([echo(2, .3), echo(2.6, -.6), echo(3.9, .8)], 0, .03)
        self.assertEqual(cloud.snapshot(0), [])
        cloud.update([echo(2.58, -.52, 40), echo(2.04, .46)], .10, .03)
        points = cloud.snapshot(.10)
        self.assertEqual([point["track_id"] for point in points], [1, 2])
        self.assertTrue(.3 < points[0]["xyz_m"][1] < .46)
        self.assertTrue(-.6 < points[1]["xyz_m"][1] < -.52)
        cloud.update([], .20, .03)
        self.assertEqual(cloud.snapshot(.24), points)
        self.assertTrue(0 < cloud.snapshot(.49)[0]["opacity"] < 1)
        self.assertEqual(cloud.snapshot(.53), [])
        slow = CloudFilter()
        slow.update([echo(2, .3)], 0, 1)
        slow.update([echo(2, .3)], 1, 1)
        self.assertEqual(len(slow.snapshot(1.8)), 1)
        self.assertEqual(slow.snapshot(2.81), [])

    def test_phase_unwrap_and_gaps(self):
        trace = PhaseTrace()
        self.assertEqual(trace.update(*spectrum(iq(phase=3)), 100_000, 40), [0,0])
        t, phase = trace.update(*spectrum(iq(phase=3.4)), 125_000, 40)
        self.assertAlmostEqual(t, .025)
        self.assertAlmostEqual(phase, .4, places=3)
        self.assertEqual(trace.update(*spectrum(iq(phase=1.23)), 250_000, 40), [0,0])

    def test_source_topics_identity_quality_and_new_stream(self):
        now = [100.]
        streams = RadarStreams("demo", "radar", "instance", "capture", "vitals", clock=lambda:now[0])
        streams.network = "connected"
        def send(topic, value):
            result = {"device_id":"radar","instance_id":"instance","fixture":False} | value
            streams.on_message(None, None, SimpleNamespace(topic=topic, retain=False,
                                                            payload=json.dumps(result).encode()))
        for index, phase in [(1,2.9),(2,3.3),(4,.2)]:
            send(streams.iq_topic, PROJECTED | {
                "schema":"finnox.cap.radar.iq.sample/1", "stream_id":"capture", "sequence":index,
                "device_time":{"clock_domain":"radar_boot_us","value":index*25_000},
                "quality":{"valid":True},"data":{"shape":[2,2,256,2],"axes":["rx","chirp","sample","iq"],
                "dtype":"int16_le","encoding":"base64","values":base64.b64encode(iq(phase=phase)).decode()},
            })
        snapshot = streams.snapshot()
        self.assertEqual(len(snapshot["phase"]), 3)
        self.assertEqual(snapshot["phase"][0], [100.0, 0.0])
        self.assertAlmostEqual(snapshot["phase"][1][1], .4, places=3)
        self.assertEqual(snapshot["phase"][-1], [100.0, 0.0])
        self.assertEqual(streams.waveform.snapshot(now[0])[-2][1:], [None] * 5)
        self.assertFalse(snapshot["inference_waves"]["respiration"]["points"])
        diagnostic = snapshot["phase_diagnostics"]
        self.assertEqual(diagnostic["range_bin"], snapshot["phase_bin"])
        self.assertTrue(diagnostic["current"])
        self.assertTrue(any(y is None for _,y in diagnostic["points"]))
        for generation, sequence in [(1,"0"),(1,"2"),(2,"0"),(1,"3"),(3,"18446744073709551616")]:
            now[0]+=.5
            stream=f"capture_ws{generation}"
            send(streams.result_root+stream+"/json",{
                "schema":"finnox.cap.radar.vitals.sample/1","capture_session":"capture",
                "stream_id":stream,"result_sequence":sequence,"status":"valid","metrics":{
                    "heart_rate":{"value":72,"valid":True,"confidence":.8},
                    "respiratory_rate":{"value":15,"valid":False},
                },
            })
        self.assertEqual(streams.stream,"capture_ws2")
        self.assertEqual(len(streams.snapshot()["rates"]),1)
        self.assertEqual(streams.snapshot()["metrics"]["respiratory_rate"]["value"],None)
        now[0]+=6
        self.assertEqual(streams.snapshot()["state"],"stale")
        self.assertEqual(streams.snapshot()["rates"],[])
        streams.disconnected()
        self.assertEqual(streams.snapshot()["state"],"reconnecting")
        cloud=RadarStreams("demo","radar","instance","capture","cloud")
        self.assertEqual(cloud.topics,[(cloud.iq_topic,0)])

    def test_integrated_studio_decodes_iq_and_results_together(self):
        now = [200.]
        streams = RadarStreams("demo", "radar", "instance", "capture", "studio", clock=lambda: now[0])
        streams.network = "connected"

        def send(topic, value):
            result = {"device_id": "radar", "instance_id": "instance", "fixture": False} | value
            streams.on_message(
                None,
                None,
                SimpleNamespace(
                    topic=topic,
                    retain=False,
                    payload=json.dumps(result).encode(),
                ),
            )

        send(streams.iq_topic, PROJECTED | {
            "schema": "finnox.cap.radar.iq.sample/1",
            "stream_id": "capture",
            "sequence": 0,
            "device_time": {"clock_domain": "radar_boot_us", "value": 25_000},
            "quality": {"valid": True},
            "data": {
                "shape": [2,2,256,2],
                "axes": ["rx","chirp","sample","iq"],
                "dtype": "int16_le",
                "encoding": "base64",
                "values": base64.b64encode(iq()).decode(),
            },
        })
        send(streams.result_root + "capture_ws1/json", {
            "schema": "finnox.cap.radar.vitals.sample/1",
            "capture_session": "capture",
            "stream_id": "capture_ws1",
            "result_sequence": 0,
            "status": "valid",
            "metrics": {
                "heart_rate": {"value": 68, "valid": True, "confidence": .7},
                "respiratory_rate": {"value": 14, "valid": True},
            },
        })
        now[0] += .11
        streams.iq({
            **PROJECTED, "sequence": 1,
            "device_time": {"clock_domain": "radar_boot_us", "value": 55_000},
            "quality": {"valid": True},
            "data": {
                "shape": [2, 2, 256, 2], "axes": ["rx", "chirp", "sample", "iq"],
                "dtype": "int16_le", "encoding": "base64",
                "values": base64.b64encode(iq(phase=.3)).decode(),
            },
        }, now[0])
        snapshot = streams.snapshot()
        self.assertEqual(len(streams.topics), 2)
        self.assertEqual(snapshot["phase_bin"], 19)
        self.assertNotIn("profile", snapshot)
        self.assertNotIn("geometry", snapshot)
        self.assertEqual(snapshot["states"]["cloud"], "live")
        self.assertEqual(snapshot["states"]["vitals"], "live")
        self.assertEqual(snapshot["metrics"]["heart_rate"]["value"], 68)
        self.assertEqual(snapshot["points"][0]["xyz_m"], POINT["xyz_m"])
        streams.iq({
            "sequence": 2, "device_time": {"clock_domain": "radar_boot_us", "value": 85_000},
            "quality": {"valid": True},
            "data": {
                "shape": [2, 2, 256, 2], "axes": ["rx", "chirp", "sample", "iq"],
                "dtype": "int16_le", "encoding": "base64",
                "values": base64.b64encode(iq(phase=.6)).decode(),
            },
        }, now[0] + .03)
        without_projection = streams.snapshot()
        self.assertEqual(without_projection["states"]["cloud"], "cloud_unavailable")
        self.assertEqual(without_projection["points"], [])
        self.assertGreater(len(without_projection["phase"]), 1)


    def test_vitals_state_matches_current_input_and_explicit_result_quality(self):
        for mode in ("vitals", "studio"):
            with self.subTest(mode=mode):
                now = [10.]
                stream = RadarStreams("demo", "radar", "instance", "capture", mode,
                                      clock=lambda: now[0])
                def current_state():
                    return stream.snapshot()["states"]["vitals"]

                self.assertEqual(current_state(), "connecting")
                stream.set_network("connected")
                self.assertEqual(current_state(), "wait_iq")
                stream.iq(PROJECTED | {
                    "sequence": 0,
                    "device_time": {"clock_domain": "radar_boot_us", "value": 31_250},
                    "quality": {"valid": True},
                    "data": {
                        "shape": [2, 2, 256, 2], "axes": ["rx", "chirp", "sample", "iq"],
                        "dtype": "int16_le", "encoding": "base64",
                        "values": base64.b64encode(iq()).decode(),
                    },
                }, now[0])
                self.assertEqual(current_state(), "wait_result")
                scenarios = (
                    ({"status": "waiting_for_data"}, "wait_iq"),
                    ({"status": "warming_up"}, "vitals_warming_up"),
                    ({"status": "measuring", "metrics": {
                        "heart_rate": {"valid": True, "value": 73, "confidence": .45},
                    }}, "vitals_measuring"),
                    ({"status": "invalid"}, "vitals_unavailable"),
                    ({"status": "unavailable", "metrics": {
                        "heart_rate": {"valid": False, "confidence": 0},
                    }}, "vitals_unavailable"),
                    ({"status": "unavailable", "reason": "low_confidence"}, "vitals_low_confidence"),
                    ({"status": "valid", "metrics": {
                        "heart_rate": {"valid": True, "value": 73},
                    }}, "live"),
                )
                for seq, (result, expected) in enumerate(scenarios):
                    self.assertEqual(stream.result(stream.result_root + "capture_ws1/json", {
                        "stream_id": "capture_ws1", "capture_session": "capture",
                        "result_sequence": seq, **result,
                    }), "applied")
                    self.assertEqual(current_state(), expected)
                    if expected == "vitals_measuring":
                        self.assertIsNone(stream.snapshot()["metrics"]["heart_rate"]["value"])
                        self.assertIsNone(stream.snapshot()["metrics"]["heart_rate"]["confidence"])
                self.assertEqual(stream.snapshot()["metrics"]["heart_rate"]["value"], 73)
                now[0] += 6
                self.assertEqual(current_state(), "stale")
                self.assertEqual(stream.snapshot()["metrics"], {})
                self.assertEqual(stream.snapshot()["rates"], [])
                stream.set_network("reconnecting")
                self.assertEqual(current_state(), "reconnecting")
                stream.set_network("connected")
                self.assertEqual(current_state(), "wait_iq")


if __name__ == '__main__':
    unittest.main()
