import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import skeleton_canonical_56 as app


class Regression(unittest.TestCase):
    def test_rootless_cycle(self):
        valid = {"hair": "head", "hair_Tip": "hair"}
        for loop in ({"a": "a"}, {"a": "b", "b": "a"}, {**valid, "a": "b", "b": "a"}):
            result = app.classify_spring_bones(loop, parent_map=loop)
            self.assertFalse(result["valid"])
            self.assertIn("cycle", " ".join(result["errors"]))
        self.assertTrue(app.classify_spring_bones(valid, parent_map=valid)["valid"])
        self.assertTrue(app.classify_spring_bones(["hair_Tip"])["valid"])
        self.assertEqual(app._build_unity_map()["rightThumbDistal"], "RightThumbDistal")


if __name__ == "__main__":
    unittest.main()
