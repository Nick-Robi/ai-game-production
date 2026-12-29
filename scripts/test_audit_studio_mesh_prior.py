import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import character_mesh_segment as app


class Regression(unittest.TestCase):
    def test_profile_hands(self):
        for profile, height in [("chibi", .75), ("stylized_humanoid", .43), ("realistic_humanoid", .47)]:
            rows, protected = app.classify_face_priors([(.2, 0, height)], [(0, -1, 0)], profile=profile)
            self.assertEqual(max(rows[0], key=rows[0].get), "hands")
            self.assertFalse(protected)
        scores, eyes = app.classify_face_priors([(0, 0, .75)], [(0, -1, 0)], profile="chibi")
        self.assertEqual(eyes, {0})
        self.assertGreater(scores[0]["face_zone"], scores[0]["hands"])
        self.assertIsNot(app.ANATOMICAL_PROFILES["custom"], app.ANATOMICAL_PROFILES["stylized_humanoid"])


if __name__ == "__main__":
    unittest.main()
