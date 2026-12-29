import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.character_studio import rig_solvers as app


class Regression(unittest.TestCase):
    def test_tangent(self):
        for t in ((0, 0, 1, -1), (0, 0, -1, 1), (0.8, 0, 0.6, 1), (1, 0, 0, -1)):
            x, y, z, sign = app.repair_degenerate_tangents([(0, 0, 1)], [t])[0]
            self.assertAlmostEqual(z, 0)
            self.assertAlmostEqual(x*x + y*y, 1)
            self.assertEqual(sign, t[3])


if __name__ == "__main__":
    unittest.main()
