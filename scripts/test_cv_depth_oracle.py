from __future__ import annotations

import contextlib
import io
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import cv_depth_oracle as oracle


def _box_depth(h: int, w: int, val: float = 1.5, pad: int = 2) -> list[list[float]]:
    return [[val if (pad <= r < h - pad and pad <= c < w - pad) else 0.0 for c in range(w)] for r in range(h)]


def _uniform_normals(h: int, w: int, vec: tuple[float, float, float]) -> list[list[list[float]]]:
    return [[list(vec) for _ in range(w)] for _ in range(h)]


class CvDepthOracleTests(unittest.TestCase):
    def test_depth_residual_pass_fail_and_zero_pickle_reject(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tgt = root / "tgt.npy"
            ok = root / "ok.npy"
            bad = root / "bad.npy"
            oracle.save_depth_npy(tgt, [[1.5000, 1.5000], [1.5000, 1.5000]])
            oracle.save_depth_npy(ok, [[1.5002, 1.5001], [1.5002, 1.5003]])
            oracle.save_depth_npy(bad, [[1.5015, 1.5012], [1.5014, 1.5018]])

            for backend in ("stdlib", "auto"):
                res_ok = oracle.evaluate_depth_residual(ok, tgt, depth_tol_mm=0.35, backend=backend)
                self.assertTrue(res_ok["valid"], res_ok)
                self.assertTrue(res_ok["passed"], res_ok)
                self.assertLessEqual(res_ok["depth_p95_mm"], 0.35)

                res_bad = oracle.evaluate_depth_residual(bad, tgt, depth_tol_mm=0.35, backend=backend)
                self.assertTrue(res_bad["valid"])
                self.assertFalse(res_bad["passed"])
                self.assertGreater(res_bad["depth_p95_mm"], 0.35)

            obj_hdr = b"{'descr': '|O', 'fortran_order': False, 'shape': (1, 1), }\n"
            obj_p = root / "evil.npy"
            obj_p.write_bytes(b"\x93NUMPY\x01\x00" + struct.pack("<H", len(obj_hdr)) + obj_hdr + b"\x00\x00")
            with self.assertRaises(ValueError):
                oracle.load_depth_npy(obj_p, backend="stdlib")

    def test_normal_residual_pass_fail_and_nonfinite_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tgt = root / "n_tgt.npy"
            ok = root / "n_ok.npy"
            bad = root / "n_bad.npy"
            nan_p = root / "n_nan.npy"
            oracle.save_normal_npy(tgt, _uniform_normals(4, 4, (0.0, 0.0, 1.0)))
            a_ok = math.radians(2.5)
            a_bad = math.radians(9.0)
            oracle.save_normal_npy(ok, _uniform_normals(4, 4, (math.sin(a_ok), 0.0, math.cos(a_ok))))
            oracle.save_normal_npy(bad, _uniform_normals(4, 4, (math.sin(a_bad), 0.0, math.cos(a_bad))))
            nan_grid = _uniform_normals(4, 4, (0.0, 0.0, 1.0))
            nan_grid[1][1] = [float("nan"), 0.0, 1.0]
            oracle.save_normal_npy(nan_p, nan_grid)

            for backend in ("stdlib", "auto"):
                r_ok = oracle.evaluate_normal_residual(ok, tgt, normal_tol_deg=4.5, backend=backend)
                self.assertTrue(r_ok["valid"], r_ok)
                self.assertTrue(r_ok["passed"], r_ok)
                self.assertAlmostEqual(r_ok["normal_p95_deg"], 2.5, places=2)

                r_bad = oracle.evaluate_normal_residual(bad, tgt, normal_tol_deg=4.5, backend=backend)
                self.assertTrue(r_bad["valid"])
                self.assertFalse(r_bad["passed"])
                self.assertGreater(r_bad["normal_p95_deg"], 4.5)

            r_nan = oracle.evaluate_normal_residual(nan_p, tgt, backend="stdlib")
            self.assertFalse(r_nan["valid"])
            self.assertFalse(r_nan["passed"])

    def test_emit_directives_part_mapping_and_symmetry_dent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tgt_d = _box_depth(16, 16, 1.5000, pad=2)
            cur_d = _box_depth(16, 16, 1.5000, pad=2)
            for r in range(10, 13):
                for c in range(2, 8):
                    cur_d[r][c] = 0.0
            for r in range(5, 8):
                for c in range(6, 10):
                    cur_d[r][c] = 1.5030
            part_map = [[5.0 if r >= 9 else 4.0 for _ in range(16)] for r in range(16)]
            tp, cp, pp = root / "t.npy", root / "c.npy", root / "p.npy"
            oracle.save_depth_npy(tp, tgt_d)
            oracle.save_depth_npy(cp, cur_d)
            oracle.save_depth_npy(pp, part_map)

            res = oracle.emit_edit_directives(
                curr_depth_npy=cp,
                target_depth_npy=tp,
                part_id_map=pp,
                depth_tol_mm=0.35,
                max_asym_px=4.0,
                backend="stdlib",
            )
            self.assertTrue(res["valid"])
            self.assertFalse(res["passed"])
            self.assertTrue(res["symmetry"]["dent_detected"])
            self.assertGreater(res["symmetry"]["max_asym_px"], 4.0)
            self.assertGreaterEqual(res["directive_count"], 2)
            ops = {d["recommended_bpy_op"] for d in res["edit_directives"]}
            self.assertIn("sculpt_symmetrize_jaw_cheek", ops)
            self.assertTrue({"sculpt_inflate_region", "silhouette_push_out"} & ops)

    def test_cli_subcommands_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            t_d, c_d = root / "td.npy", root / "cd.npy"
            t_n, c_n = root / "tn.npy", root / "cn.npy"
            out_p = root / "dir.json"
            oracle.save_depth_npy(t_d, _box_depth(8, 8, 1.5, pad=1))
            oracle.save_depth_npy(c_d, _box_depth(8, 8, 1.5001, pad=1))
            oracle.save_normal_npy(t_n, _uniform_normals(8, 8, (0.0, 0.0, 1.0)))
            oracle.save_normal_npy(c_n, _uniform_normals(8, 8, (0.0, 0.0, 1.0)))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(oracle.main(["compare-depth", str(c_d), str(t_d), "--backend", "stdlib"]), 0)
                self.assertEqual(oracle.main(["compare-normals", str(c_n), str(t_n), "--backend", "stdlib"]), 0)
                self.assertEqual(
                    oracle.main([
                        "emit-directives",
                        "--curr-depth-npy", str(c_d),
                        "--target-depth-npy", str(t_d),
                        "--curr-normal", str(c_n),
                        "--target-normal", str(t_n),
                        "--backend", "stdlib",
                        "--out-json", str(out_p),
                    ]),
                    0,
                )
            self.assertTrue(json.loads(out_p.read_text(encoding="utf-8"))["passed"])


if __name__ == "__main__":
    unittest.main()
