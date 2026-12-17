import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.character_retopo_pipeline import resolve_blender_binary


class GuidedRigTests(unittest.TestCase):
    @unittest.skipUnless(resolve_blender_binary(), "Requires Blender 5.3")
    def test_guided_correction_replay_and_deformation(self):
        probe = Path(__file__).with_name("character_studio") / "rig_probe.py"
        with tempfile.TemporaryDirectory() as tmp:
            process = subprocess.run(
                [
                    str(resolve_blender_binary()),
                    "--background",
                    "--factory-startup",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(probe),
                    "--",
                    str(Path(tmp) / "rig.blend"),
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=120,
                errors="replace",
            )
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            line = next(s for s in process.stdout.splitlines() if s.startswith("RIG_RESULT "))
            result = json.loads(line.removeprefix("RIG_RESULT "))
            self.assertGreater(result["changed"], 0.005)
            self.assertLess(result["replay"], 1e-5)
            self.assertGreater(result["metrics"]["max_displacement"], 0.05)
            self.assertLessEqual(result["metrics"]["max_influences"], 4)
            self.assertEqual(result["metrics"]["flips"], 0)
            self.assertEqual(result["metrics"]["unweighted"], 0)
            self.assertGreater(result["controls"][0]["flips"], 0)
            self.assertLess(result["controls"][1]["min_area_ratio"], 0.01)
            self.assertEqual(result["controls"][2]["unweighted"], 1)
