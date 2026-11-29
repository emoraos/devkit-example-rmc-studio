# File version: 0.4.0
import base64
import json
import math
from types import SimpleNamespace
import unittest

import numpy as np
from radar import C, Profile, PhaseTrace, estimate, spectrum
from rmc_studio.access import CaptureSelection
from rmc_studio.cli import parser
from rmc_studio.radar import (
    RadarProfile,
    RadarStreams as PackagedRadarStreams,
    estimate_points,
    parse_metrics,
)
from rmc_studio.radar.cloud_filter import CloudFilter
from rmc_studio.web import __name__ as web_package_name
from streams import RadarStreams

DIGEST = "a" * 64
RF = {
    "source": "active_readback", "sha256": DIGEST,
    "sample_hz": 3.57e6, "start_hz": 58e9, "bandwidth_hz": 4e9,
    "slope_hz_s": 4.16e13, "frame_hz": 40,
    "rx_mask": 3, "tx_mask": 3, "mimo": 1, "first_tx": 0,
}
PROFILE = {"rf_profile": RF, "radar_config_version": "acf1-sha256:" + DIGEST}


def iq(x=0, y=0, phase=0):
    angles = 2*math.pi*2.34e-3/(C/60e9)
    rows = np.arange(2)[:, None, None] * angles * y
    cols = -np.arange(2)[None, :, None] * angles * x
    wave = 1200*np.exp(1j*(2*math.pi*19*np.arange(256)[None,None,:]/256+rows+cols+phase))
    return np.stack((wave.real, wave.imag), axis=-1).astype("<i2").tobytes()


class RadarTest(unittest.TestCase):
    def test_public_imports_and_capture_streams_are_stable(self):
        self.assertIs(Profile, RadarProfile)
        self.assertIs(estimate, estimate_points)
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

    def test_marked_left_right_and_elevation(self):
        profile = Profile.from_frame(PROFILE)
        for x, y in [(-.32,.21),(.32,.21),(-.32,-.21),(.32,-.21)]:
            p = estimate(*spectrum(iq(x,y)), profile)[0]
            distance = 19*profile.range_bin_m
            np.testing.assert_allclose(p["xyz_m"], np.array([math.sqrt(1-x*x-y*y),x,y])*distance,
                                       rtol=0, atol=.0004)

    def test_cloud_confirms_filters_and_expires_tracks_without_mixing_echoes(self):
        def echo(x, y, level=30):
            xyz = [x, y, 0.2]
            return {"xyz_m": xyz, "range_m": math.hypot(*xyz), "level_db": level}

        cloud = CloudFilter()
        cloud.update([echo(2, .3), echo(2.6, -.6), echo(3.9, .8)], 0, .05, 40)
        self.assertEqual(cloud.snapshot(0), [])
        cloud.update([echo(2.58, -.52, 40), echo(2.04, .46)], .10, .05, 40)
        points = cloud.snapshot(.10)
        self.assertEqual([point["track_id"] for point in points], [1, 2])
        self.assertTrue(.3 < points[0]["xyz_m"][1] < .46)
        self.assertTrue(-.6 < points[1]["xyz_m"][1] < -.52)
        cloud.update([], .20, .05, 40)
        self.assertEqual(cloud.snapshot(.24), points)
        self.assertTrue(0 < cloud.snapshot(.49)[0]["opacity"] < 1)
        self.assertEqual(cloud.snapshot(.53), [])
        slow = CloudFilter()
        slow.update([echo(2, .3)], 0, .05, 1)
        slow.update([echo(2, .3)], 1, .05, 1)
        self.assertEqual(len(slow.snapshot(1.8)), 1)
        self.assertEqual(slow.snapshot(2.81), [])

    def test_profile_must_match_active_digest_and_layout(self):
        with self.assertRaises(ValueError):
            Profile.from_frame(dict(PROFILE, radar_config_version="unverified"))
        with self.assertRaises(ValueError):
            Profile.from_frame(dict(PROFILE, rf_profile=dict(RF, first_tx=1)))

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
            send(streams.iq_topic, PROFILE | {
                "schema":"finnox.cap.radar.iq.sample/1", "stream_id":"capture", "sequence":index,
                "device_time":{"clock_domain":"radar_boot_us","value":index*25_000},
                "quality":{"valid":True},"data":{"shape":[2,2,256,2],"axes":["rx","chirp","sample","iq"],
                "dtype":"int16_le","encoding":"base64","values":base64.b64encode(iq(phase=phase)).decode()},
            })
        self.assertEqual(streams.snapshot()["phase"], [[0,0]])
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

        send(streams.iq_topic, PROFILE | {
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
        snapshot = streams.snapshot()
        self.assertEqual(len(streams.topics), 2)
        self.assertIsNotNone(snapshot["profile"])
        self.assertEqual(snapshot["states"]["cloud"], "live")
        self.assertEqual(snapshot["states"]["vitals"], "live")
        self.assertEqual(snapshot["metrics"]["heart_rate"]["value"], 68)


if __name__ == '__main__':
    unittest.main()
