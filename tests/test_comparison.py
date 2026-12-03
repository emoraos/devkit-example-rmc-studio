"""Local comparison requires a whole window inside a privately verified interval.

File version: 0.5.5
"""

import time
import unittest

import numpy as np

from rmc_studio.radar.comparison import Calibration, CalibrationWindow, LocalComparison, estimate_rate, select_echo
from rmc_studio.radar.vendor.openradar_range import range_resolution


class ComparisonTests(unittest.TestCase):
    def test_offsets_rates_and_calibration_bounds(self):
        profile = Calibration(("a" * 64, "ver1"), 256, 2.0e6, 1.8e13, 53e9, 40)
        start = 200_000
        count = 970
        seconds = np.arange(count) / profile.frame_hz
        moves = .001*np.sin(2*np.pi*.27*seconds) + .0002*np.sin(2*np.pi*1.28*seconds)
        phase = 4*np.pi*profile.centre_hz*moves/299_792_458.
        bins = 1.5 / range_resolution(profile.sample_count, profile.sample_hz/1000, profile.slope_hz_s/1e12)
        adc = 1200*np.exp(1j*(phase[:,None]+2*np.pi*bins*np.arange(256)/256))
        values = np.stack([adc.real, adc.imag],axis=-1).astype("<i2")
        stream = LocalComparison()
        try:
            for seq, row in enumerate(values):
                stream.receive(np.broadcast_to(row,(2,2,256,2)).tobytes(), start+seq*25_000, seq, 10+seconds[seq])
            end=start+(count-1)*25_000
            stream.calibrate(CalibrationWindow(profile, start+2_000_000, end, count-1))
            self.assertEqual(stream.snapshot(10+seconds[-1],(start*1000,10))["channels"],{})
            stream.calibrate(CalibrationWindow(profile, start, end, count+1))
            self.assertEqual(stream.snapshot(10+seconds[-1],(start*1000,10))["channels"],{})
            stream.calibrate(CalibrationWindow(profile, start, end, count-1))
            deadline=time.monotonic()+4
            while time.monotonic()<deadline:
                out=stream.snapshot(10+seconds[-1],(start*1000,10))
                if out["status"]=="available":
                    break
                time.sleep(.01)
            self.assertEqual(out["status"],"available")
            self.assertEqual(set(out["channels"]),{"respiration","heartbeat"})
            self.assertAlmostEqual(out["channels"]["respiration"]["rate"], .27*60, delta=2)
            self.assertAlmostEqual(out["channels"]["heartbeat"]["rate"], 1.28*60, delta=4)
            self.assertNotIn("sha256",out)
            self.assertNotIn("calibration",out)
            stream.receive(np.broadcast_to(values[-1],(2,2,256,2)).tobytes(),end+100_000,count+2,10+seconds[-1]+.1)
            self.assertEqual(stream.snapshot(10+seconds[-1]+.1,(start*1000,10))["channels"],{})
        finally:
            stream.close()

    def test_rejects_respiration_harmonic_without_inventing_a_cardiac_rate(self):
        seconds = np.arange(960) / 40
        harmonic = np.sin(2*np.pi*1.12*seconds)
        self.assertEqual(
            estimate_rate(harmonic, 1/40, (.8, 2.3), respiratory_hz=.28),
            (None,"respiration_overlap"),
        )

    def test_overlapping_analysis_appends_real_times_without_rewriting_history(self):
        stream = LocalComparison()
        try:
            stream._commit((np.array([100000, 125000, 150000]),
                            {"heartbeat":(72.0,"estimated",[.1,.2,.3])},8),40)
            stream._commit((np.array([125000, 150000, 175000, 200000]),
                            {"heartbeat":(71.0,"estimated",[.22,.33,.41,.52])},8),40)
            self.assertEqual(list(stream.history["heartbeat"]),
                             [(100000,.1),(125000,.2),(150000,.3),(175000,.41),(200000,.52)])
            stream._commit((np.array([200000, 225000, 250000]),
                            {"heartbeat":(76.0,"estimated",[.5,.6,.7])},9),40)
            self.assertEqual(list(stream.history["heartbeat"])[-3:],
                             [(212500,None),(225000,.6),(250000,.7)])
        finally:
            stream.close()

    def test_verified_range_selects_periodic_target_over_stronger_static_echo(self):
        seconds = np.arange(960) / 40
        for adc_rate, slope in ((1.9e6, 1.8e13), (2.4e6, 2.8e13)):
            profile = Calibration(("a"*64,"fixture"),256,adc_rate,slope,52e9,40)
            step = range_resolution(256, adc_rate/1000, slope/1e12)
            distance = 1.53
            moving_bin = distance / step
            static_bin = 2.18 / step
            grid = np.arange(256)/256
            motion = .45*np.sin(2*np.pi*.27*seconds)+.12*np.sin(2*np.pi*1.31*seconds)
            moving = 800*np.exp(1j*(2*np.pi*moving_bin*grid+motion[:,None]))
            static = 2400*np.exp(1j*2*np.pi*static_bin*grid)
            adc = np.stack([moving+static, .73*moving*np.exp(.7j)+static],axis=1)
            _, target = select_echo(adc, seconds, profile)
            self.assertAlmostEqual(target.distance_m, distance, delta=step/2)
            self.assertEqual(target.receiver_indices, (0,1))
