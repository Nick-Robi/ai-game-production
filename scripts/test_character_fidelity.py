import json
from pathlib import Path
import subprocess
import unittest

from scripts.character_retopo_pipeline import resolve_blender_binary


@unittest.skipUnless(resolve_blender_binary(), "Blender required")
class CharacterFidelityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        probe = Path(__file__).parent / "character_studio" / "fidelity_probe.py"
        run = subprocess.run(
            [str(resolve_blender_binary()), "--background", "--factory-startup",
             "--python-exit-code", "1", "--python", str(probe)],
            capture_output=True, text=True, timeout=120,
        )
        if run.returncode:
            raise AssertionError(run.stdout + run.stderr)
        cls.report = json.loads(next(s[9:] for s in run.stdout.splitlines() if s.startswith("FIDELITY=")))

    def test_transformed_artist_cage(self):
        self.assertEqual(self.report["version"], [5, 3])
        self.assertTrue(self.report["independent"])
        self.assertGreater(self.report["projection"], 1e-5)
        valid = self.report["valid"]
        self.assertEqual(valid["status"], "PASS", valid)
        self.assertEqual(valid["metrics"]["quad_ratio"], 1)
        self.assertGreater(valid["metrics"]["marked_seams"], 0)
        self.assertEqual(valid["metrics"]["uncut_marked_seams"], 0)
        self.assertIn("cage", self.report["missing_cage"])

    def test_thin_feature_in_each_direction(self):
        for case, key in (("thin", "source_to_candidate"), ("extra", "candidate_to_source")):
            with self.subTest(case=case):
                report = self.report[case]
                self.assertEqual(report["status"], "FAIL")
                self.assertIn(key + " deviation", report["errors"])
                self.assertGreater(report["metrics"][key]["max"], .02)
                self.assertGreater(min(report["metrics"]["silhouette_iou"]), .95)

    def test_uv_controls(self):
        self.assertIn("missing active UV map", self.report["no_uv"]["errors"])
        self.assertIn("uv_overlap_pairs", self.report["overlap"]["errors"])
        self.assertEqual(self.report["distortion"]["errors"], ["UV distortion"])
        self.assertIn("collapsed UV or surface triangle", self.report["pinched"]["errors"])
        for case in ("overlap", "distortion", "no_uv", "pinched"):
            self.assertEqual(self.report[case]["status"], "FAIL")

    def test_artist_seam_on_rounded_head(self):
        rounded = self.report["rounded"]
        self.assertEqual(rounded["status"], "PASS", rounded)
        self.assertEqual(rounded["metrics"]["marked_seams"], 104)
        self.assertEqual(self.report["retained_seams"], 24)
        self.assertEqual(rounded["metrics"]["uncut_marked_seams"], 0)
        self.assertIn("uncut_marked_seams", self.report["uncut"]["errors"])

    def test_geometry_controls(self):
        self.assertIn("nonmanifold_edges", self.report["open"]["errors"])
        self.assertIn("silhouette IoU", self.report["shifted"]["errors"])
        self.assertIn("collapsed", self.report["collapse"]["errors"][0])
        self.assertIn("candidate_to_source shading", self.report["inverted"]["errors"])
        self.assertIn("quad flow", self.report["triangles"]["errors"])
        for case in ("collapse", "inverted", "triangles", "open", "shifted"):
            self.assertEqual(self.report[case]["status"], "FAIL")
