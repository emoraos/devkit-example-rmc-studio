"""Process lifecycle of the RMC Studio CLI.

File version: 0.2.1
"""

import os
from pathlib import Path
import signal
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CliSignalTest(unittest.TestCase):
    def test_sigterm_leaves_through_the_cleanup_path(self):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        child = subprocess.Popen([sys.executable, "-m", "rmc_studio", "--mode", "mic"], cwd=ROOT, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertTrue(child.stdout.readline().startswith("RMC Studio: http://127.0.0.1:"))
            child.send_signal(signal.SIGTERM)
            self.assertEqual(child.wait(timeout=10), 0)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
            child.stdout.close()
            child.stderr.close()


if __name__ == "__main__":
    unittest.main()
