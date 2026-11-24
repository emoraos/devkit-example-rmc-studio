"""Version-manifest fallback tests.

File version: 0.2.0
"""

from pathlib import Path
import tempfile
import unittest

from tools import version_manifest


class VersionManifestTest(unittest.TestCase):
    def test_extracted_source_uses_bounded_filesystem_scan(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "module.py").write_text(
                '"""Example.\n\nFile version: 0.2.0\n"""\n', encoding="utf-8"
            )
            (root / "VERSION_MANIFEST.json").write_text("{}\n", encoding="utf-8")
            (root / ".venv").mkdir()
            (root / ".venv" / "ignored.py").write_text("", encoding="utf-8")
            previous = version_manifest.ROOT
            try:
                version_manifest.ROOT = root
                self.assertEqual(
                    version_manifest.files(),
                    ["VERSION_MANIFEST.json", "src/module.py"],
                )
            finally:
                version_manifest.ROOT = previous


if __name__ == "__main__":
    unittest.main()
