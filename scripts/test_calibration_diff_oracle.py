import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts import calibration_diff_oracle as cdo
from scripts import visual_pipeline as vp


def _rect_rgba(w: int, h: int, x0: int, y0: int, x1: int, y1: int, fg: tuple[int, int, int, int] = (120, 140, 160, 255), bg: tuple[int, int, int, int] = (0, 0, 0, 0)) -> bytes:
    buf = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            px = fg if (x0 <= x <= x1 and y0 <= y <= y1) else bg
            off = (y * w + x) * 4
            buf[off : off + 4] = bytes(px)
    return bytes(buf)


def _rect_mask(w: int, h: int, x0: int, y0: int, x1: int, y1: int) -> list[bool]:
    return [(x0 <= x <= x1 and y0 <= y <= y1) for y in range(h) for x in range(w)]


def _make_calibration_spec() -> dict:
    return {
        "schema_version": "1.0.0",
        "archetype": "stylized_anime_vrm",
        "height_cm": 162.0,
        "head_ratio": 6.5,
        "head_height_mm": 249.2,
        "ipd_mm": 62.0,
        "max_eyeline_error_mm": 2.1,
        "datum_heights_cm": {
            "sole": 0.0, "ankle": 8.5, "knee": 45.0, "hip": 82.0, "belt": 95.0, "waist": 99.0,
            "bust": 118.0, "shoulder": 132.0, "chin": 139.0, "eye": 150.5, "crown": 162.0,
        },
        "joints_54_or_55": [
            {"joint_id": f"joint_{i:02d}", "position_m": [0.0, round(0.03 * i, 3), 0.0], "parent_id": None if i == 0 else f"joint_{i - 1:02d}"}
            for i in range(54)
        ],
        "cross_sheet_discrepancies": [
            {"feature": "hem_length", "authority_rule": "full_body_proportions", "offset_px": 43.0},
            {"feature": "collar_pin", "authority_rule": "part_sheet_detail", "offset_px": 4.0},
        ],
        "palette_oklch_srgb": [
            {"name": f"swatch_{i}", "oklch": [round(0.2 + 0.07 * i, 2), 0.08, float(i * 35)], "srgb_hex": f"#{i + 1:02x}55aa"}
            for i in range(9)
        ],
        "asymmetry_rules": [
            {"feature": "hair_parting", "side": "left", "rule": "part on character left", "never_mirror": True}
        ],
        "detail_crops": [
            {"roi_id": f"roi_{i}", "source_view": "head_front" if i < 2 else "body_front", "bbox_norm_xywh": [0.1, 0.1, 0.3, 0.3], "purpose": f"crop_{i}"}
            for i in range(5)
        ],
        "views_8": [
            {"view_id": vid, "scope": scope, "angle": angle, "image_path": f"sheets/{vid}.png", "mirrored": False}
            for vid, scope, angle in cdo.REQUIRED_VIEWS
        ],
    }


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = vp.main(argv)
    return rc, json.loads(buf.getvalue())


class CalibrationDiffOracleTests(unittest.TestCase):
    def test_png_encode_decode_roundtrip_rgba_and_rgb(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rgba = bytes([10, 20, 30, 255, 200, 150, 100, 128, 0, 255, 0, 255, 5, 15, 25, 0])
            rgba_path = root / "rt_rgba.png"
            rgba_path.write_bytes(cdo.encode_png(2, 2, rgba))
            dec = cdo.decode_png_rgba(rgba_path)
            self.assertEqual((dec["width"], dec["height"], dec["color_type"]), (2, 2, 6))
            self.assertEqual(dec["rgba_bytes"], rgba)
            self.assertEqual(dec["pixels"], [(10, 20, 30, 255), (200, 150, 100, 128), (0, 255, 0, 255), (5, 15, 25, 0)])

            rgb = bytes([11, 22, 33, 44, 55, 66, 77, 88, 99, 110, 120, 130])
            rgb_path = root / "rt_rgb.png"
            rgb_path.write_bytes(cdo.encode_png(2, 2, rgb))
            dec_rgb = cdo.decode_png_rgba(rgb_path)
            self.assertEqual((dec_rgb["width"], dec_rgb["height"], dec_rgb["color_type"]), (2, 2, 2))
            self.assertEqual(dec_rgb["pixels"][0], (11, 22, 33, 255))
            self.assertEqual(dec_rgb["pixels"][3], (110, 120, 130, 255))

            with self.assertRaises(ValueError):
                cdo.encode_png(0, 2, b"")
            with self.assertRaises(ValueError):
                cdo.encode_png(2, 2, b"\x00\x01")

    def test_exact_match_iou_chamfer_and_diff_colors(self) -> None:
        w, h = 32, 32
        mask = _rect_mask(w, h, 8, 4, 23, 27)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            diff_path = root / "exact_diff.png"
            diff = cdo.emit_signed_diff_map(mask, mask, w, h, diff_path)
            self.assertEqual((diff["fn"], diff["fp"]), (0, 0))
            self.assertEqual(diff["tp"], 16 * 24)
            self.assertEqual(diff["tn"], w * h - 16 * 24)
            dec = cdo.decode_png_rgba(diff_path)
            self.assertEqual(dec["pixels"][4 * w + 8], cdo.DIFF_TP_RGBA)
            self.assertEqual(dec["pixels"][0], cdo.DIFF_TN_RGBA)

            ch = cdo.compute_chamfer_mm(mask, mask, w, h, mm_per_px=0.5)
            self.assertEqual(ch["mean_mm"], 0.0)
            self.assertEqual(ch["p95_mm"], 0.0)
            self.assertEqual(ch["max_hausdorff_mm"], 0.0)

            ref_png, ren_png = root / "ref.png", root / "ren.png"
            rgba = _rect_rgba(w, h, 8, 4, 23, 27)
            ref_png.write_bytes(cdo.encode_png(w, h, rgba))
            ren_png.write_bytes(cdo.encode_png(w, h, rgba))
            res = cdo.audit_multimodal_diff(ref_png, ren_png, mm_per_px=0.5)
            self.assertTrue(res["valid"], res["errors"])
            self.assertEqual(res["metrics"]["iou"], 1.0)
            self.assertEqual(res["metrics"]["soft_iou_loss"], 0.0)
            self.assertEqual(res["metrics"]["chamfer_mm"]["mean_mm"], 0.0)
            self.assertEqual(res["metrics"]["sobel_edge_distance"]["mean_px"], 0.0)
            self.assertEqual(res["metrics"]["weighted_total_loss"], 0.0)

    def test_shifted_mask_diff_colors_bands_and_chamfer_mm(self) -> None:
        w, h = 32, 32
        ref_mask = _rect_mask(w, h, 6, 4, 17, 27)
        ren_mask = _rect_mask(w, h, 10, 4, 21, 27)
        with tempfile.TemporaryDirectory() as tmp:
            diff_path = Path(tmp) / "shifted_diff.png"
            diff = cdo.emit_signed_diff_map(ref_mask, ren_mask, w, h, diff_path)
            self.assertEqual(diff["fn"], 4 * 24)
            self.assertEqual(diff["fp"], 4 * 24)
            self.assertEqual(diff["tp"], 8 * 24)
            dec = cdo.decode_png_rgba(diff_path)
            self.assertEqual(dec["pixels"][10 * w + 7], cdo.DIFF_FN_RGBA)
            self.assertEqual(dec["pixels"][10 * w + 12], cdo.DIFF_TP_RGBA)
            self.assertEqual(dec["pixels"][10 * w + 20], cdo.DIFF_FP_RGBA)
            self.assertEqual(dec["pixels"][0], cdo.DIFF_TN_RGBA)

        bands = cdo.compute_band_metrics(ref_mask, ren_mask, w, h, bands=8)
        self.assertEqual(len(bands), 8)
        self.assertEqual(bands[0]["iou"], 1.0)
        self.assertEqual(bands[1]["fn_px"], 16)
        self.assertEqual(bands[1]["fp_px"], 16)
        self.assertEqual(bands[1]["signed_width_delta_px"], 0)
        self.assertAlmostEqual(bands[1]["centroid_x_offset_px"], 4.0, places=3)

        wider_mask = _rect_mask(w, h, 6, 4, 20, 27)
        wide_bands = cdo.compute_band_metrics(ref_mask, wider_mask, w, h, bands=8)
        self.assertEqual(wide_bands[2]["signed_width_delta_px"], 3)

        ch = cdo.compute_chamfer_mm(ref_mask, ren_mask, w, h, mm_per_px=0.5)
        self.assertGreater(ch["mean_mm"], 0.0)
        self.assertAlmostEqual(ch["p95_mm"], 2.0, places=3)
        self.assertAlmostEqual(ch["max_hausdorff_mm"], 2.0, places=3)

    def test_flipped_normal_map_fails_even_with_perfect_silhouette_iou(self) -> None:
        w, h = 24, 24
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sil = _rect_rgba(w, h, 4, 4, 19, 19)
            ref_p, ren_p = root / "ref.png", root / "ren.png"
            ref_p.write_bytes(cdo.encode_png(w, h, sil))
            ren_p.write_bytes(cdo.encode_png(w, h, sil))

            ref_norm_p, ok_norm_p, flip_norm_p = root / "n_ref.png", root / "n_ok.png", root / "n_flip.png"
            ref_norm_p.write_bytes(cdo.encode_png(w, h, _rect_rgba(w, h, 4, 4, 19, 19, fg=(128, 128, 255, 255), bg=(128, 128, 255, 255))))
            ok_norm_p.write_bytes(cdo.encode_png(w, h, _rect_rgba(w, h, 4, 4, 19, 19, fg=(128, 128, 255, 255), bg=(128, 128, 255, 255))))
            flip_norm_p.write_bytes(cdo.encode_png(w, h, _rect_rgba(w, h, 4, 4, 19, 19, fg=(128, 128, 0, 255), bg=(128, 128, 255, 255))))

            ok_res = cdo.audit_multimodal_diff(ref_p, ren_p, ref_normal_path=ref_norm_p, ren_normal_path=ok_norm_p)
            self.assertTrue(ok_res["valid"], ok_res["errors"])
            self.assertEqual(ok_res["metrics"]["iou"], 1.0)
            self.assertLess(ok_res["metrics"]["cos_normal_error_deg"], 1.0)

            bad_res = cdo.audit_multimodal_diff(ref_p, ren_p, ref_normal_path=ref_norm_p, ren_normal_path=flip_norm_p)
            self.assertEqual(bad_res["metrics"]["iou"], 1.0)
            self.assertFalse(bad_res["valid"])
            self.assertGreater(bad_res["metrics"]["cos_normal_error_deg"], 175.0)
            self.assertTrue(any("Normal angular error" in e for e in bad_res["errors"]))

    def test_ssi_depth_invariance_and_landmark_reprojection(self) -> None:
        w, h = 24, 24
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sil = _rect_rgba(w, h, 4, 4, 19, 19)
            ref_p, ren_p = root / "ref.png", root / "ren.png"
            ref_p.write_bytes(cdo.encode_png(w, h, sil))
            ren_p.write_bytes(cdo.encode_png(w, h, sil))

            ref_buf, affine_buf, inv_buf = bytearray(w * h * 4), bytearray(w * h * 4), bytearray(w * h * 4)
            for y in range(h):
                for x in range(w):
                    off = (y * w + x) * 4
                    base = 40 + (x - 4) * 10 if (4 <= x <= 19 and 4 <= y <= 19) else 0
                    aff = int(round(0.5 * base + 60)) if base else 0
                    inv = (255 - base) if base else 0
                    ref_buf[off : off + 4] = bytes((base, base, base, 255))
                    affine_buf[off : off + 4] = bytes((aff, aff, aff, 255))
                    inv_buf[off : off + 4] = bytes((inv, inv, inv, 255))

            ref_d, aff_d, inv_d = root / "d_ref.png", root / "d_aff.png", root / "d_inv.png"
            ref_d.write_bytes(cdo.encode_png(w, h, ref_buf))
            aff_d.write_bytes(cdo.encode_png(w, h, affine_buf))
            inv_d.write_bytes(cdo.encode_png(w, h, inv_buf))

            res_aff = cdo.audit_multimodal_diff(
                ref_p, ren_p, mm_per_px=0.5, ref_depth_path=ref_d, ren_depth_path=aff_d,
                landmarks_ref_2d=[[10.0, 10.0], [14.0, 14.0]], landmarks_proj_2d=[[10.0, 12.0], [18.0, 14.0]],
            )
            self.assertTrue(res_aff["valid"], res_aff["errors"])
            self.assertLess(res_aff["metrics"]["ssi_depth_error"]["l1"], 0.005)
            self.assertLess(res_aff["metrics"]["ssi_depth_error"]["l2"], 0.005)
            self.assertAlmostEqual(res_aff["metrics"]["landmark_reproj_mm"]["mean_mm"], 1.5, places=3)
            self.assertAlmostEqual(res_aff["metrics"]["landmark_reproj_mm"]["max_mm"], 2.0, places=3)

            res_inv = cdo.audit_multimodal_diff(ref_p, ren_p, ref_depth_path=ref_d, ren_depth_path=inv_d)
            self.assertGreater(res_inv["metrics"]["ssi_depth_error"]["l1"], 0.10)

    def test_calibrate_eight_views_valid_and_failure_gates(self) -> None:
        spec = _make_calibration_spec()
        ok = cdo.calibrate_eight_views(spec, strict_schema=True)
        self.assertTrue(ok["valid"], ok["errors"])
        self.assertEqual(ok["metrics"]["max_discrepancy_px"], 43.0)
        self.assertTrue(any("+43 px" in w for w in ok["warnings"]))

        bad_eye = copy.deepcopy(spec)
        bad_eye["max_eyeline_error_mm"] = 2.15
        res_eye = cdo.calibrate_eight_views(bad_eye, strict_schema=True)
        self.assertFalse(res_eye["valid"])
        self.assertTrue(any("max_eyeline_error_mm" in e for e in res_eye["errors"]))

        bad_mirror = copy.deepcopy(spec)
        for v in bad_mirror["views_8"]:
            if v["view_id"] == "body_left":
                v["mirrored"] = True
        res_mir = cdo.calibrate_eight_views(bad_mirror, strict_schema=True)
        self.assertFalse(res_mir["valid"])
        self.assertTrue(any("mirrored" in e for e in res_mir["errors"]))

        bad_ratio = copy.deepcopy(spec)
        bad_ratio["head_ratio"] = 7.8
        res_ratio = cdo.calibrate_eight_views(bad_ratio, strict_schema=True)
        self.assertFalse(res_ratio["valid"])
        self.assertTrue(any("head_ratio" in e for e in res_ratio["errors"]))

        bad_datum = copy.deepcopy(spec)
        bad_datum["datum_heights_cm"]["knee"] = 90.0
        res_datum = cdo.calibrate_eight_views(bad_datum, strict_schema=True)
        self.assertFalse(res_datum["valid"])
        self.assertTrue(any("Datum ordering" in e for e in res_datum["errors"]))

    def test_visual_pipeline_cli_integration(self) -> None:
        w, h = 24, 24
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref_p, ren_p = root / "ref.png", root / "ren.png"
            ref_p.write_bytes(cdo.encode_png(w, h, _rect_rgba(w, h, 4, 4, 19, 19)))
            ren_p.write_bytes(cdo.encode_png(w, h, _rect_rgba(w, h, 4, 4, 19, 19)))

            diff_p = root / "sil_diff.png"
            rc, sil_out = _run_cli(["audit-silhouette", str(ren_p), str(ref_p), "--emit-diff-map", str(diff_p), "--vertical-bands", "4", "--contour-chamfer-mm", "0.5"])
            self.assertEqual(rc, 0)
            self.assertTrue(diff_p.is_file())
            self.assertEqual(len(sil_out["metrics"]["vertical_bands"]), 4)
            self.assertEqual(sil_out["metrics"]["contour_chamfer_mm"]["mean_mm"], 0.0)

            rc_flag, sil_flag = _run_cli(["audit-silhouette", str(ren_p), str(ref_p), "--contour-chamfer-mm"])
            self.assertEqual(rc_flag, 0)
            self.assertEqual(sil_flag["metrics"]["contour_chamfer_mm"]["mm_per_px"], 1.0)

            spec_p, bad_spec_p, out_p = root / "cal.json", root / "cal_bad.json", root / "cal_out.json"
            spec = _make_calibration_spec()
            spec_p.write_text(json.dumps(spec), encoding="utf-8")
            rc_cal, cal_out = _run_cli(["calibrate-views", str(spec_p), "--strict-schema", "--out", str(out_p)])
            self.assertEqual(rc_cal, 0)
            self.assertTrue(cal_out["valid"])
            self.assertTrue(out_p.is_file())

            spec["max_eyeline_error_mm"] = 2.5
            bad_spec_p.write_text(json.dumps(spec), encoding="utf-8")
            rc_bad, bad_out = _run_cli(["calibrate-views", str(bad_spec_p)])
            self.assertEqual(rc_bad, 1)
            self.assertFalse(bad_out["valid"])

            n_ref, n_flip, lm_p = root / "nr.png", root / "nf.png", root / "lm.json"
            n_ref.write_bytes(cdo.encode_png(w, h, _rect_rgba(w, h, 4, 4, 19, 19, fg=(128, 128, 255, 255), bg=(128, 128, 255, 255))))
            n_flip.write_bytes(cdo.encode_png(w, h, _rect_rgba(w, h, 4, 4, 19, 19, fg=(128, 128, 0, 255), bg=(128, 128, 255, 255))))
            lm_p.write_text(json.dumps({"landmarks_ref_2d": [[8, 8]], "landmarks_proj_2d": [[8, 8]]}), encoding="utf-8")

            rc_mm_ok, mm_ok = _run_cli(["audit-multimodal-diff", str(ref_p), str(ren_p), "--ref-normal", str(n_ref), "--ren-normal", str(n_ref), "--landmarks-json", str(lm_p)])
            self.assertEqual(rc_mm_ok, 0)
            self.assertEqual(mm_ok["metrics"]["weighted_total_loss"], 0.0)

            rc_mm_bad, mm_bad = _run_cli(["audit-multimodal-diff", str(ref_p), str(ren_p), "--ref-normal", str(n_ref), "--ren-normal", str(n_flip)])
            self.assertEqual(rc_mm_bad, 1)
            self.assertFalse(mm_bad["valid"])
            self.assertEqual(mm_bad["metrics"]["iou"], 1.0)


if __name__ == "__main__":
    unittest.main()
