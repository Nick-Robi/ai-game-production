import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.character_studio import adversarial_visual_oracles as app


class Regression(unittest.TestCase):
    def test_turntable(self):
        views = [dict(yaw_deg=i*22.5, elevation_deg=e, solidity=0.6, focal_contrast_ratio=2)
                 for i in range(16) for e in (0, 25)]
        audit = app.audit_16_angle_turntable
        self.assertEqual(audit(views + [views[0]])["status"], "FAIL")
        self.assertEqual(audit(views)["status"], "PASS")
        for key in ("solidity", "focal_contrast_ratio", "limb_separation_score", "upper_focal_std"):
            bad = [dict(views[0], **{key: float("nan")}), *views[1:]]
            self.assertEqual(audit(bad)["status"], "FAIL")

    def test_votes(self):
        a = dict(judge_model="one", ab_winner="LEFT", ba_winner="RIGHT")
        b = dict(judge_model="two", ab_winner="RIGHT", ba_winner="LEFT")
        with patch.object(app, "detect_model_family", side_effect=str):
            for votes, winner in (([a, b], "TIE"), ([b, a], "TIE"), ([a], "A"), ([b], "B"), ([], "NONE")):
                self.assertEqual(app.aggregate_swapped_vlm_votes(votes, generator_model="other")["winner"], winner)


if __name__ == "__main__":
    unittest.main()
