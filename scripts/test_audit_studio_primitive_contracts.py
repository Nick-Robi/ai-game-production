import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import parametric_3d_dsl as app


class Regression(unittest.TestCase):
    def setUp(self):
        self.box = dict(primitive="accessory_box", center_xyz=(0, 0, 0), half_extents_xyz=(2, 3, 1),
                        rot_deg_xyz=(15, 30, 90), chamfer_mm=0)

    def test_single_dispatch(self):
        batch = dict(primitives=[self.box])
        self.assertTrue(app.validate_recipe_dict(batch)["valid"])
        for wrong in (batch, dict(self.box, **batch)):
            try:
                with self.assertRaises(ValueError):
                    app.build_primitive(wrong)
            except KeyError:
                self.fail("Builder dispatched on an unvalidated key")
        self.assertFalse(app.validate_recipe_dict(dict(self.box, **batch))["valid"])

    def test_chart_area(self):
        for bevel, count in [(0, 6), (.25, 26)]:
            mesh = app.build_primitive(dict(self.box, chamfer_mm=bevel))
            self.assertEqual(len(mesh["uvs"]), len(mesh["vertices"]))
            self.assertEqual(mesh["non_manifold_edges"], 0)
            self.assertEqual(len(mesh.get("corner_uvs", [])), len(mesh["faces"]))
            side = 3 if bevel == 0 else 6
            cells = set()
            for a, b, c in mesh["corner_uvs"]:
                self.assertGreater((b[0]-a[0])*(c[1]-a[1]) - (c[0]-a[0])*(b[1]-a[1]), 1e-8)
                tile = {(int(u * side), int(v * side)) for u, v in (a, b, c)}
                self.assertEqual(len(tile), 1)
                cells.update(tile)
            self.assertEqual(len(cells), count)


if __name__ == "__main__":
    unittest.main()
