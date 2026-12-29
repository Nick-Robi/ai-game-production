import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import outline_and_material_baker as app


class Regression(unittest.TestCase):
    def test_reflected_bitangent(self):
        uv = app.oct_encode((0, 1, 0))
        for sign in (-1, 1):
            for scale in (-2, 2):
                matrix = ((scale, 0, 0), (0, 1, 0), (0, 0, 1))
                normal, tangent = app.skin_normal_and_tangent((0, 0, 1), (1, 0, 0, sign), matrix)
                self.assertEqual(app.decode_skinned_outline_normal(uv, normal, tangent), (0, sign, 0))


if __name__ == "__main__":
    unittest.main()
