"""Loopback server tests.

File version: 0.3.2
"""

import json
import threading
import unittest
from urllib.request import urlopen

from rmc_studio.server import WEB_ROOT, listener


class ServerTest(unittest.TestCase):
    def test_assets_and_microphone_policy_are_served(self):
        server = listener("mic", "zh", None)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            with urlopen(base + "/", timeout=2) as reply:
                page = reply.read().decode()
                self.assertIn("RMC Studio", page)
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
                self.assertEqual(json.load(reply), {"mode": "mic", "language": "zh"})
        finally:
            server.shutdown()
            server.server_close()
        thread.join(timeout=2)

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


if __name__ == "__main__":
    unittest.main()
