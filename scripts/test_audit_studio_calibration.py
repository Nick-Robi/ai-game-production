import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import calibration_diff_oracle as app


class Regression(unittest.TestCase):
    def test_schema_types(self):
        doc = dict(schema_version="1.0.0", archetype="stylized_anime_vrm", height_cm=160, head_height_mm=200,
                   head_ratio=8, ipd_mm=60, max_eyeline_error_mm=1, joints_54_or_55=[{}] * 54,
                   datum_heights_cm={key: i * 16 for i, key in enumerate(app.DATUM_ORDER)}, cross_sheet_discrepancies=[],
                   palette_oklch_srgb=[dict(srgb_hex="#112233")] * 9, asymmetry_rules=[dict(never_mirror=True)],
                   detail_crops=[dict(source_view="head_front")] * 5,
                   views_8=[dict(view_id=v, scope=s, angle=a, mirrored=False, image_path="synthetic")
                            for v, s, a in app.REQUIRED_VIEWS])
        self.assertTrue(app.calibrate_eight_views(doc, strict_schema=True)["valid"])
        for field in ("palette_oklch_srgb", "asymmetry_rules", "detail_crops"):
            for value in (None, {}, "bad"):
                for strict in (True, False):
                    self.assertFalse(app.calibrate_eight_views(dict(doc, **{field: value}), strict_schema=strict)["valid"])

    def test_finite_limits(self):
        image = dict(width=4, height=4, pixels=[(1, 2, 3, 255)] * 16, has_alpha=True)
        with patch.object(app, "decode_png_rgba", return_value=image), patch.object(app, "_extract_mask", return_value=[True] * 16):
            for key in ("max_weighted_loss", "max_normal_error_deg"):
                for bound in (float("nan"), float("inf"), -1, 0):
                    report = app.audit_multimodal_diff(Path("ref"), Path("render"), vertical_bands=0, **{key: bound})
                    self.assertEqual(report["valid"], bound == 0)


if __name__ == "__main__":
    unittest.main()
