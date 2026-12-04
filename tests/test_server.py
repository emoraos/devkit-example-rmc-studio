"""Loopback server tests.

File version: 0.5.8
"""

import json
from pathlib import Path
from queue import Queue
import subprocess
import sys
import threading
from types import SimpleNamespace
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

from rmc_studio import __version__
from rmc_studio.server import ASSETS, PACKAGE_ROOT, WEB_ROOT, listener


class ServerTest(unittest.TestCase):
    def test_allowed_assets_are_direct_descendants_of_the_package(self):
        for path, _ in ASSETS.values():
            with self.subTest(path=path):
                self.assertNotIn("..", path.relative_to(PACKAGE_ROOT).parts)
                self.assertTrue(path.is_file())

    def test_assets_and_microphone_policy_are_served(self):
        server = listener("mic", "zh", None)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(base + "/", timeout=2) as reply:
                page = reply.read().decode()
                self.assertIn("RMC Studio", page)
                self.assertIn("Finnox Technology (Shenzhen) Co., Ltd", page)
                self.assertIn('id="features"', page)
                self.assertEqual(reply.headers["Permissions-Policy"], "microphone=(self)")
            with urlopen(base + "/app.mjs", timeout=2) as reply:
                self.assertEqual(reply.read(), (WEB_ROOT / "ui.mjs").read_bytes())
            with urlopen(base + "/point-cloud.mjs", timeout=2) as reply:
                self.assertIn("cloudAxes", reply.read().decode())
            with urlopen(base + "/stereo/direction.mjs", timeout=2) as reply:
                self.assertEqual(reply.read(), (WEB_ROOT.parent / "stereo/direction.mjs").read_bytes())
            with urlopen(base + "/mic-polar.mjs", timeout=2) as reply:
                self.assertEqual(reply.read(), (WEB_ROOT / "mic-polar.mjs").read_bytes())
            with urlopen(base + "/data.json", timeout=2) as reply:
                self.assertEqual(json.load(reply), {"mode": "mic", "language": "zh", "studio_version": __version__})
            for path in ("/__init__.py", "/stereo/__init__.py", "/stereo/%2e%2e/__init__.py"):
                with self.subTest(path=path), self.assertRaises(HTTPError) as rejected:
                    urlopen(base + path, timeout=2)
                self.assertEqual(rejected.exception.code, 404)
        finally:
            server.shutdown()
            server.server_close()
        thread.join(timeout=2)

    @unittest.skipUnless(sys.platform == "win32", "Windows extended path behavior")
    def test_windows_extended_launch_serves_stereo_module(self):
        script = str(Path(__file__).resolve().parents[1] / "launch.py")
        if not script.startswith("\\\\?\\"):
            script = ("\\\\?\\UNC\\" + script[2:] if script.startswith("\\\\")
                      else "\\\\?\\" + script)
        command = [sys.executable, script, "--mode", "mic"]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as child:
            listen = Queue()
            reader = threading.Thread(target=lambda: listen.put(child.stdout.readline()), daemon=True)
            reader.start()
            try:
                startup = listen.get(timeout=10).strip()
                prefix = "RMC Studio: http://127.0.0.1:"
                self.assertTrue(startup.startswith(prefix), startup)
                base = startup.removeprefix("RMC Studio: ")
                with urlopen(base + "/stereo/direction.mjs", timeout=5) as reply:
                    self.assertEqual(reply.status, 200)
                    self.assertEqual(reply.read(), (PACKAGE_ROOT / "stereo/direction.mjs").read_bytes())
                with self.assertRaises(HTTPError) as rejected:
                    urlopen(base + "/stereo/__init__.py", timeout=5)
                self.assertEqual(rejected.exception.code, 404)
            finally:
                child.terminate()
                child.wait(timeout=5)
                reader.join(timeout=2)

    def test_integrated_mode_allows_the_microphone_feature(self):
        server = listener("studio", "en", None)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(f"http://127.0.0.1:{server.server_port}/", timeout=2) as reply:
                self.assertEqual(reply.headers["Permissions-Policy"], "microphone=(self)")
        finally:
            server.shutdown()
            server.server_close()
        thread.join(timeout=2)

    def test_browser_snapshot_allows_display_fields_only(self):
        private = SimpleNamespace(snapshot=lambda: {
            "profile": {"unexpected": True}, "geometry": [1, 2],
            "rf_profile": {"unexpected": True}, "radar_config_version": "private",
            "mode": "mic", "language": "en", "state": "wait_iq", "points": [],
            "wave_time": 12.5, "waves": [[11.0, 0.1, 0.02, -0.01, 0.7, None]],
            "inference_waves": {"respiration": {"current": True, "points": [[11.0, .1, None]]}},
        })
        server = listener("studio", "zh", private)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urlopen(f"http://127.0.0.1:{server.server_port}/data.json", timeout=2) as reply:
                self.assertEqual(json.load(reply), {
                    "mode": "studio", "language": "zh", "studio_version": __version__, "state": "wait_iq", "points": [],
                    "wave_time": 12.5,
                    "inference_waves": {"respiration": {"current": True, "points": [[11.0, .1, None]]}},
                })
        finally:
            server.shutdown()
            server.server_close()
        thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
