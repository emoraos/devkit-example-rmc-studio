"""Regression coverage for provenance, timing and lifetime of service waves.

File version: 0.5.7
"""

import json
import unittest

from rmc_studio.radar.vitals import VitalsTracker

ORIGIN = 18_123_456_789_012_345
STEP = 25_000_000
TOPIC = "vitals_root/"


def part(first, samples, confidence):
    return {
        "status": "available", "unit": "normalized",
        "clock_domain": "device_capture_ns",
        "start_ns": str(ORIGIN + first * STEP),
        "sample_rate_hz": 40,
        "offsets_ns": [n * STEP for n in range(len(samples))],
        "samples": samples, "confidence": confidence,
    }


class InferenceWavesTest(unittest.TestCase):
    def setUp(self):
        self.tracker = VitalsTracker(TOPIC, "capture")

    def update(self, sequence, now, last, payload=None, *, generation=1, status="valid", wave_version=1):
        stream = f"capture_ws{generation}"
        frame = {
            "stream_id": stream, "capture_session": "capture", "result_sequence": sequence,
            "status": status, "waveforms_version": wave_version,
            "device_capture_timestamp_ns": str(ORIGIN + last * STEP),
            "metrics": {"heart_rate": {"valid": True, "value": 70, "confidence": .91}},
        }
        if payload is not None:
            frame["waveforms"] = payload
        return self.tracker.update(f"{TOPIC}{stream}/json", frame, now)

    def output(self, now):
        return self.tracker.waveforms.snapshot(now, self.tracker.fresh(now))

    def test_tracks_service_clock_without_retiming_overlaps_or_hiding_low_confidence(self):
        self.assertEqual(self.update(0, 10, 1, {
            "respiration": part(0, [.1, .2], None),
            "heartbeat": part(0, [.3, -.2], .35),
        }, status="measuring"), "applied")
        out = self.output(10)
        self.assertIsNone(self.tracker.snapshot(10)[0]["heart_rate"]["value"])
        self.assertEqual(out["heartbeat"], {
            "current": True, "report": "receiving", "confidence": .35, "points": [[9.975, .3, .35], [10.0, -.2, .35]],
        })
        self.update(1, 10.6, 2, {"heartbeat": part(1, [1.0, .4], .41)})
        self.update(2, 10.9, 4, {"heartbeat": part(4, [.6], .6)})
        out = self.output(11)
        heart = out["heartbeat"]["points"]
        self.assertEqual([row[1] for row in heart], [.3, -.2, .4, None, .6])
        self.assertAlmostEqual(heart[-1][0] - heart[1][0], .075, places=8)
        self.assertAlmostEqual(heart[-2][0] - heart[-3][0], .025, places=8)
        self.assertFalse(out["respiration"]["current"])
        self.assertEqual(len(out["respiration"]["points"]), 2)
        json.dumps(out, allow_nan=False)

    def test_missing_and_malformed_channels_keep_prior_valid_points_until_the_window_expires(self):
        self.update(0, 10, 0, {"heartbeat": part(0, [.3], .35)})
        self.update(1, 10.1, 1, {
            "respiration": part(1, [.1], None),
            "heartbeat": part(1, [float("nan")], .5),
        })
        out = self.output(12)
        self.assertTrue(out["respiration"]["current"])
        self.assertFalse(out["heartbeat"]["current"])
        self.assertEqual([row[1] for row in out["heartbeat"]["points"]], [.3])
        out = self.output(16)
        self.assertFalse(out["respiration"]["current"])
        self.assertEqual(len(out["respiration"]["points"]), 1)
        self.assertEqual(len(self.output(31.5)["heartbeat"]["points"]), 1)
        self.assertEqual(self.output(32.1)["heartbeat"]["points"], [])

    def test_rejects_bad_device_timing_and_stale_streams(self):
        self.update(0, 10, 1, {"heartbeat": part(0, [.3, .7], .4)})
        self.assertEqual(self.update(0, 11, 3, {"heartbeat": part(3, [.5], .7)}), "rejected")
        self.update(1, 11, 2, {"heartbeat": part(0, [.1, .2], .4)})
        self.assertFalse(self.output(11)["heartbeat"]["current"])
        self.assertEqual(len(self.output(11)["heartbeat"]["points"]), 2)
        self.update(0, 12, 3, generation=2)
        self.assertFalse(self.output(12)["heartbeat"]["points"])
        self.assertEqual(self.update(2, 12.1, 5, {"heartbeat": part(5, [.8], .7)}), "rejected")
        self.update(1, 13, 6, {"heartbeat": part(6, [.8], .5)}, generation=2, wave_version=True)
        self.assertFalse(self.output(13)["heartbeat"]["points"])


    def test_v3_rate_trend_uses_device_time_and_v4_preserves_wave_values(self):
        from rmc_studio.radar.vitals import VitalsTracker

        tracker = VitalsTracker("vitals/", "capture")
        device_time = 9_007_199_254_740_991
        for sequence, offset, arrival, value in ((1, 0, 10.0, 14.0), (2, 300000000, 11.7, 16.0)):
            tracker.update("vitals/capture_ws1/json", {
                "stream_id": "capture_ws1", "capture_session": "capture",
                "result_sequence": sequence, "device_capture_timestamp_ns": str(device_time + offset),
                "status": "valid", "source": {"protocol": "v3"},
                "metrics": {"respiratory_rate": {"valid": True, "value": value}},
            }, arrival)
        trend = tracker.rate_trends(11.7)
        self.assertTrue(trend["enabled"])
        self.assertEqual(trend["points"], [[10.0, None, 14.0], [10.3, None, 16.0]])
        self.assertEqual(tracker.waveforms.snapshot(11.7, True)["respiration"]["points"], [])

        samples = [-.74,.13,.99]
        ns = device_time + 1_000_000_000
        tracker.update("vitals/capture_ws2/json", {
            "stream_id": "capture_ws2", "capture_session": "capture",
            "result_sequence": 0, "device_capture_timestamp_ns": str(ns),
            "status": "measuring", "source": {"protocol": "v4"}, "waveforms_version": 1,
            "waveforms": {"respiration": {
                "status": "available", "unit": "normalized", "clock_domain": "device_capture_ns",
                "sample_rate_hz": 40, "start_ns": str(ns - 75_000_000),
                "offsets_ns": [0,25_000_000,75_000_000], "samples": samples, "confidence": None,
            }},
        }, 12.2)
        self.assertFalse(tracker.rate_trends(12.2)["enabled"])
        out = tracker.waveforms.snapshot(12.2, True)["respiration"]["points"]
        self.assertEqual([y for _,y,_ in out if y is not None], samples)
        times = [x for x,y,_ in out if y is not None]
        self.assertAlmostEqual(times[-1]-times[0],.075,places=8)
        self.assertTrue(any(y is None for _,y,_ in out))

    def test_v3_waveform_extension_does_not_enable_rate_only_mode(self):
        from rmc_studio.radar.vitals import VitalsTracker

        tracker = VitalsTracker("vitals/", "capture")
        tracker.update("vitals/capture_ws1/json", {
            "stream_id": "capture_ws1", "capture_session": "capture",
            "result_sequence": 0, "status": "measuring", "source": {"protocol": "v3"},
            "waveforms_version": 1,
        }, 10.0)
        self.assertFalse(tracker.rate_trends(10.0)["enabled"])
        self.assertTrue(tracker.waveform_extension)
