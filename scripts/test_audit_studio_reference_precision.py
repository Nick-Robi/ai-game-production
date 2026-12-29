import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import reference_image_audit as app


class Regression(unittest.TestCase):
    def test_exact_thresholds(self):
        raw = [False] * 1024
        raw[100:599] = [True] * 499
        pixels = [(128, 128, 128, 0)] * 1024
        for ceiling, valid in [(200 / 499, True), (.4, False)]:
            for value, category in [(0, "black-crush"), (255, "white-clip")]:
                pixels[100:102] = [(value, value, value, 255)] * 2
                result = app.audit_reference_impl(
                    Path(__file__), decode_png=lambda _: dict(width=32, height=32, pixels=pixels, has_alpha=True),
                    extract_silhouette_mask=lambda *a, **kw: (raw, "alpha"), fill_silhouette_holes=lambda m, w, h: m,
                    mask_geometry_stats=lambda m, w, h: (sum(m), [3, 3, 27, 27], None), min_res=1,
                    max_fg_crushed_pct=ceiling, max_fg_clipped_pct=ceiling,
                )
                self.assertEqual(any(category in error for error in result["errors"]), not valid)


if __name__ == "__main__":
    unittest.main()
