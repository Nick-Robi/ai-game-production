import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import skill_scout as app


class Regression(unittest.TestCase):
    def test_license_declaration(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for claim, result in (("MIT AND GPL-3.0-only", "HOLD"), ("MIT OR ISC", "HOLD"), ("MIT", "PASS")):
                (root / "SKILL.md").write_text(f"---\nname: example\nlicense: {claim}\n---\nbody\n")
                info = app.detect_license(root, root)
                self.assertEqual(app.decide_verdict(info, {"findings": []}, 30)[0], result)
            (root / "LICENSE").write_text("GNU General Public License")
            self.assertEqual(app.detect_license(root, root)["spdx"], "GPL-3.0")


if __name__ == "__main__":
    unittest.main()
