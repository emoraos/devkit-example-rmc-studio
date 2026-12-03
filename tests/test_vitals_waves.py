"""Timestamped vitals waveform regressions.

File version: 0.5.4
"""

import base64
import json
import math
import unittest

import numpy as np

from rmc_studio.radar.point_cloud import spectrum
from rmc_studio.radar.signal import PhaseWaveform
from rmc_studio.radar.streams import RadarStreams


def iq(phase: float) -> bytes:
    samples = np.arange(256)
    wave = 1200 * np.exp(
        1j * (2 * math.pi * 19 * samples / 256 + phase)
    )
    wave = np.broadcast_to(wave, (2, 2, 256))
    return np.stack((wave.real, wave.imag), axis=-1).astype("<i2").tobytes()


def iq_frame(stream: RadarStreams, sequence: int, timestamp_us: int, phase: float) -> dict:
    return {
        "device_id": stream.device,
        "instance_id": stream.instance,
        "fixture": False,
        "schema": "finnox.cap.radar.iq.sample/1",
        "stream_id": stream.capture,
        "sequence": sequence,
        "device_time": {
            "clock_domain": "radar_boot_us",
            "value": timestamp_us,
        },
        "quality": {"valid": True},
        "data": {
            "shape": [2, 2, 256, 2],
            "axes": ["rx", "chirp", "sample", "iq"],
            "dtype": "int16_le",
            "encoding": "base64",
            "values": base64.b64encode(iq(phase)).decode(),
        },
        "point_cloud": {"status": "valid", "points": []},
    }


def tone_amplitude(rows: np.ndarray, column: int, frequency: float) -> float:
    times = rows[:, 0]
    values = rows[:, column] - rows[:, column].mean()
    carrier = np.exp(-2j * math.pi * frequency * times)
    return float(2 * abs(np.mean(values * carrier)))


class VitalsWaveTest(unittest.TestCase):
    def test_timestamp_aware_bands_follow_synthetic_phase_carriers(self):
        waveform = PhaseWaveform()
        jitter_us = (0, 1000, -500, 750, -250)
        timestamp_us = 1_000_000
        server_time = 100.0
        rows = []
        for index in range(800):
            if index:
                timestamp_us += 25_000 + jitter_us[index % len(jitter_us)]
                server_time += 0.025
            elapsed = (timestamp_us - 1_000_000) / 1e6
            phase = (
                0.8 * math.sin(2 * math.pi * 0.25 * elapsed)
                + 0.2 * math.sin(2 * math.pi * 1.5 * elapsed)
            )
            row = waveform.update(
                *spectrum(iq(phase)),
                timestamp_us,
                server_time,
            )
            self.assertIsNotNone(row)
            rows.append(row)

        recent = np.asarray(rows[-320:], dtype=float)
        self.assertTrue(np.all(np.diff(recent[:, 0]) >= 0))
        self.assertGreater(
            tone_amplitude(recent, 2, 0.25),
            10 * tone_amplitude(recent, 2, 1.5),
        )
        self.assertGreater(
            tone_amplitude(recent, 3, 1.5),
            5 * tone_amplitude(recent, 3, 0.25),
        )
        self.assertTrue(np.all(np.isfinite(recent[:, :4])))

    def test_gap_keeps_history_and_stop_clears_it(self):
        now = [50.0]
        stream = RadarStreams(
            "demo",
            "rmc_demo",
            "instance",
            "capture",
            "vitals",
            clock=lambda: now[0],
            service_instance="service",
        )
        stream.set_network("connected")
        for sequence in range(5):
            elapsed = sequence * 0.025
            stream.receive(
                stream.iq_topic,
                iq_frame(
                    stream,
                    sequence,
                    1_000_000 + sequence * 25_000,
                    0.6 * math.sin(2 * math.pi * 0.25 * elapsed),
                ),
            )
            now[0] += 0.025

        result_stream = "capture_ws1"
        stream.receive(
            stream.result_root + result_stream + "/json",
            {
                "device_id": stream.device,
                "instance_id": stream.instance,
                "fixture": False,
                "schema": "finnox.cap.radar.vitals.sample/1",
                "capture_session": stream.capture,
                "stream_id": result_stream,
                "result_sequence": 0,
                "status": "low_confidence",
                "metrics": {
                    "heart_rate": {
                        "value": 72,
                        "valid": True,
                        "confidence": 0.3,
                    },
                    "respiratory_rate": {
                        "value": 15,
                        "valid": True,
                        "confidence": 0.4,
                    },
                },
            },
        )
        for sequence in range(5, 10):
            elapsed = sequence * 0.025
            stream.receive(
                stream.iq_topic,
                iq_frame(
                    stream,
                    sequence,
                    1_000_000 + sequence * 25_000,
                    (
                        0.6 * math.sin(2 * math.pi * 0.25 * elapsed)
                        + 0.1 * math.sin(2 * math.pi * 1.5 * elapsed)
                    ),
                ),
            )
            now[0] += 0.025

        before_gap = stream.snapshot()
        self.assertEqual(before_gap["wave_time"], now[0])
        diagnostic = stream.waveform.snapshot(now[0])
        self.assertEqual(len(diagnostic[0]), 6)
        self.assertNotIn("waves", before_gap)
        self.assertEqual(diagnostic[-1][4:], [None, None])
        self.assertFalse(before_gap["inference_waves"]["heartbeat"]["points"])
        self.assertTrue(
            any(
                abs(row[2]) > 0.01 or abs(row[3]) > 0.01
                for row in diagnostic
                if row[1] is not None
            )
        )

        now[0] += 1.0
        stream.receive(
            stream.iq_topic,
            iq_frame(stream, 20, 2_500_000, 0.2),
        )
        after_gap = stream.waveform.snapshot(now[0])
        self.assertGreater(len(after_gap), len(diagnostic))
        self.assertEqual(sum(row[1] is None for row in after_gap), 1)
        self.assertIsNotNone(after_gap[-1][1])

        stream.receive(
            stream.selection.capture_events_topic,
            {
                "device_id": stream.device,
                "instance_id": stream.instance,
                "fixture": False,
                "schema": "finnox.cap.radar.capture.event/1",
                "capture_session": stream.capture,
                "service_instance": "service",
                "device_uid": stream.device[4:],
                "event": "stopped",
            },
        )
        stopped = stream.snapshot()
        self.assertEqual(stopped["state"], "capture_stopped")
        self.assertFalse(stopped["inference_waves"]["respiration"]["points"])
        self.assertEqual(stopped["phase"], [])
        self.assertEqual(stopped["phase_diagnostics"], {"points": [], "current": False, "range_bin": None})

    def test_wave_confidence_comes_only_from_service_results(self):
        waveform = PhaseWaveform()
        row = waveform.update(
            *spectrum(iq(0.0)),
            1_000_000,
            10.0,
        )
        self.assertEqual(row[-2:], [None, None])

        now = [10.0]
        stream = RadarStreams(
            "demo",
            "radar",
            "instance",
            "capture",
            "vitals",
            clock=lambda: now[0],
        )
        stream.set_network("connected")
        self.assertEqual(
            stream.result(
                stream.result_root + "capture_ws1/json",
                {
                    "stream_id": "capture_ws1",
                    "capture_session": "capture",
                    "result_sequence": 0,
                    "status": "valid",
                    "metrics": {
                        "heart_rate": {
                            "valid": False,
                            "confidence": 0.6,
                        },
                        "respiratory_rate": {
                            "value": 14,
                            "valid": True,
                        },
                    },
                },
            ),
            "applied",
        )
        stream.receive(stream.iq_topic, iq_frame(stream, 0, 1_000_000, 0.0))
        snapshot = stream.snapshot()
        self.assertIsNone(snapshot["metrics"]["heart_rate"]["value"])
        self.assertFalse(snapshot["inference_waves"]["heartbeat"]["points"])
        self.assertEqual(stream.waveform.snapshot(now[0])[-1][4:], [None, None])

        now[0] += 6
        stream.receive(stream.iq_topic, iq_frame(stream, 1, 1_025_000, 0.1))
        latest = stream.waveform.snapshot(now[0])[-1]
        self.assertIsNotNone(latest[1])
        self.assertEqual(latest[4:], [None, None])
        json.dumps(stream.snapshot(), allow_nan=False)


if __name__ == "__main__":
    unittest.main()
