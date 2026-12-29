import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import modular_hair_worker as app


class Regression(unittest.TestCase):
    def test_volume(self):
        sample = [(1, 0, 0)]
        with self.assertRaises(ValueError):
            app.compute_side_volume_preservation(sample, [], lambda _: True)
        with self.assertRaises(ValueError):
            app.compute_side_volume_preservation(sample, sample, lambda _: False)
        self.assertEqual(app.compute_side_volume_preservation(sample, sample, lambda _: True), 1)

    def test_shading(self):
        tol = dict(min_uv_dilation_px=16, shared_skin_lut_required=True, max_grazing_luminance_delta_pct=1,
                   max_position_delta_m=0.001, min_normal_dot=0.99, max_weight_linf_delta=0.01)
        contract = dict(contract_id="x", tolerances=tol, archetypes={"x": {"vertex_count": 1}})
        ring = [dict(xyz_m=[1, 0, 0], normal_xyz=[0, 1, 0])]
        head = dict(vertices=ring, shared_skin_lut=True, uv_dilation_px=16, grazing_luminance_delta_pct=0.5)
        with patch.object(app, "load_neck_seam_contract", return_value=contract):
            for key, value in (("shared_skin_lut", False), ("shared_skin_lut", "false"),
                               ("uv_dilation_px", 1), ("grazing_luminance_delta_pct", float("nan"))):
                self.assertFalse(app.validate_neck_seam_parity(head, dict(head, **{key: value}), "x")["valid"])
            data = app.validate_neck_seam_parity(ring, ring, "x")
            self.assertTrue(data["valid"])
            self.assertFalse(data["shading_verified"])
            self.assertIsNone(data["metrics"]["shared_skin_lut"])
            self.assertTrue(app.validate_neck_seam_parity(head, head, "x")["shading_verified"])


if __name__ == "__main__":
    unittest.main()
