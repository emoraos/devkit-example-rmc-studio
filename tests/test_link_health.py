"""File version: 0.5.1"""
import unittest

from rmc_studio.radar.streams import RadarStreams


class LinkHealthTest(unittest.TestCase):
    def setUp(self):
        self.now = 1.0
        self.radar = RadarStreams("gw","rmc_123","instance","demo","vitals",lambda: self.now)
        self.radar.set_network("connected")

    def result(self, generation, sequence):
        stream = f"demo_ws{generation}"
        return self.radar.result(self.radar.result_root+stream+"/json", {
            "capture_session":"demo", "stream_id":stream, "result_sequence":sequence,
            "status":"warming_up",
        })

    def test_gaps_and_arrival_timing_per_generation(self):
        self.result(1,1)
        self.now += .8
        self.result(1,4)
        self.result(1,3)
        h=self.radar.snapshot()["link_health"]
        self.assertEqual((h["result_count"], h["result_gaps"]),(2,2))
        self.assertAlmostEqual(h["result_interval_s"], .8)
        self.result(2,25)
        h=self.radar.snapshot()["link_health"]
        self.assertEqual((h["result_count"],h["result_gaps"],h["result_interval_s"]),(1,0,None))

    def test_manager_scope_and_expiry(self):
        device={"id":"rmc_123","instance_id":"instance","session":{
            "session_id":"demo","outputs":{"inference":True},"state":{
                "inference":"error","error":"INFERENCE_V3_URL"}}}
        self.radar.observe_manager(device)
        self.assertEqual(self.radar.snapshot()["link_health"]["ws_error"],"INFERENCE_V3_URL")
        self.now+=11
        self.assertIsNone(self.radar.snapshot()["link_health"]["ws_error"])
        device["session"]["outputs"]["inference"]=False
        self.radar.observe_manager(device)
        self.assertEqual(self.radar.snapshot()["link_health"]["ws_phase"],"disabled")
        self.radar.observe_manager(dict(device,instance_id="old"))
        self.assertIsNone(self.radar.snapshot()["link_health"]["ws_phase"])
