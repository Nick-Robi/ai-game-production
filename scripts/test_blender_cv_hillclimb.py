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

from scripts import blender_cv_hillclimb as hc


def _angle(iou: float, chamfer: float, edge: float, lab: float, **extra: object) -> dict[str, object]:
    out: dict[str, object] = {"valid": True, "iou": iou, "chamfer_px": chamfer, "edge_overlap": edge, "lab_delta_e": lab}
    out.update(extra)
    return out


class BlenderCvHillclimbTests(unittest.TestCase):
    def test_outside_game_and_distinct_blends_enforced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                hc.validate_outside_game(root / "game/assets/work.blend", "work_blend", repo_root=root)
            same = root / "work.blend"
            same.write_bytes(b"v0")
            with self.assertRaises(ValueError):
                hc.HillClimbRunner(work_blend=same, best_blend=same, evidence_root=root / "ev", repo_root=root)

    def test_depth_npy_allow_pickle_false_stdlib_and_nonfinite_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            c_npy, t_npy = root / "curr.npy", root / "tgt.npy"
            hc.save_depth_npy(t_npy, [[1.5000, 1.5000], [1.5000, 1.5000]])
            hc.save_depth_npy(c_npy, [[1.5002, 1.5001], [1.5002, 1.5003]])
            for backend in ("stdlib", "auto"):
                res = hc.evaluate_depth_residual(c_npy, t_npy, depth_tol_mm=0.35, backend=backend)
                self.assertTrue(res["valid"], res)
                self.assertTrue(res["passed"], res)
                self.assertLessEqual(res["depth_p95_mm"], 0.35)

            nan_npy = root / "nan.npy"
            hc.save_depth_npy(nan_npy, [[float("nan"), 1.5], [1.5, 1.5]])
            res_nan = hc.evaluate_depth_residual(nan_npy, t_npy, backend="stdlib")
            self.assertFalse(res_nan["valid"])
            self.assertFalse(res_nan["passed"])

            inf_npy = root / "inf.npy"
            hc.save_depth_npy(inf_npy, [[float("inf"), 1.5], [1.5, 1.5]])
            res_inf = hc.evaluate_depth_residual(inf_npy, t_npy, backend="stdlib")
            self.assertFalse(res_inf["valid"])

            obj_hdr = b"{'descr': '|O', 'fortran_order': False, 'shape': (1, 1), }\n"
            obj_npy = root / "pickle_obj.npy"
            obj_npy.write_bytes(b"\x93NUMPY\x01\x00" + struct.pack("<H", len(obj_hdr)) + obj_hdr + b"\x00\x00")
            with self.assertRaises(ValueError):
                hc.load_depth_npy(obj_npy, backend="stdlib")

    def test_preflight_circuit_breaker_blocks_low_score_and_hard_caps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work, best, ev = root / "work.blend", root / "best.blend", root / "ev"
            work.write_bytes(b"base")
            runner = hc.HillClimbRunner(work_blend=work, best_blend=best, evidence_root=ev, repo_root=root)
            calls = 0

            def _step(*_args: object) -> hc.IterationOutcome:
                nonlocal calls
                calls += 1
                return hc.IterationOutcome(decision="KEEP", error_score=0.01)

            rep_low = runner.run(preflight_fn=lambda _w, _d: {"valid": True, "score": 4.9, "hard_cap_defects": []}, step_fn=_step)
            self.assertEqual(rep_low["status"], "PREFLIGHT_BLOCKED")
            self.assertFalse(rep_low["preflight_ok"])
            self.assertFalse(best.exists())
            self.assertEqual(calls, 0)

            rep_cap = runner.run(preflight_fn=lambda _w, _d: {"valid": True, "score": 8.5, "hard_cap_defects": ["inverted_normals"]}, step_fn=_step)
            self.assertEqual(rep_cap["status"], "PREFLIGHT_BLOCKED")
            self.assertEqual(calls, 0)

    def test_runner_atomic_promote_rollback_damping_taboo_and_non_overwriting_iters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work, best, ev = root / "work.blend", root / "best.blend", root / "ev"
            work.write_bytes(b"seed-v0")
            runner = hc.HillClimbRunner(
                work_blend=work, best_blend=best, evidence_root=ev, max_iters=6,
                patience=3, error_threshold=0.04, damp_factor=0.5, min_step_scale=0.125,
                taboo_cooldown=2, repo_root=root,
            )
            seen_taboo: list[list[str]] = []

            def _step(idx: int, wpath: Path, _idir: Path, _scale: float, taboo: list[str]) -> hc.IterationOutcome:
                seen_taboo.append(list(taboo))
                if idx == 1:
                    wpath.write_bytes(b"good-v1")
                    return hc.IterationOutcome(decision="KEEP", error_score=0.20, directive_key="jaw_width", normal_p95_deg=3.1, depth_p95_mm=0.20)
                if idx == 2:
                    wpath.write_bytes(b"bad-v2")
                    return hc.IterationOutcome(decision="REVERT", error_score=0.25, directive_key="nose_bridge")
                if idx == 3:
                    wpath.write_bytes(b"nan-v3")
                    return hc.IterationOutcome(decision="KEEP", error_score=0.10, directive_key="cheek_l", normal_p95_deg=float("nan"))
                wpath.write_bytes(b"converged-v4")
                return hc.IterationOutcome(decision="KEEP", error_score=0.03, directive_key="jaw_line", normal_p95_deg=2.0, depth_p95_mm=0.15)

            summary = runner.run(preflight_fn=lambda _w, _d: {"valid": True, "score": 7.2, "hard_cap_defects": []}, step_fn=_step)
            self.assertEqual(summary["status"], "CONVERGED")
            self.assertEqual(summary["iterations_run"], 4)
            self.assertEqual(best.read_bytes(), b"converged-v4")
            self.assertEqual(work.read_bytes(), b"converged-v4")
            self.assertEqual(summary["history"][0]["promoted"], True)
            self.assertEqual(summary["history"][1]["rolled_back"], True)
            self.assertAlmostEqual(summary["history"][1]["step_scale_after"], 0.5)
            self.assertEqual(summary["history"][2]["decision"], "REVERT")
            self.assertAlmostEqual(summary["history"][2]["step_scale_after"], 0.25)
            self.assertIn("nose_bridge", seen_taboo[2])
            self.assertIn("cheek_l", seen_taboo[3])
            run_dir = Path(summary["run_dir"])
            for i in range(1, 5):
                self.assertTrue((run_dir / f"iter_{i:02d}" / "iteration_receipt.json").is_file())

    def test_verify_gate_antitamper_off_front_and_cli_exit_codes(self) -> None:
        good_compare = {
            "valid": True,
            "angle_count": 2,
            "overall_status": "IMPROVED",
            "regressed_angles": [],
            "angles": {
                "front": {"valid": True, "status": "IMPROVED", "prev": _angle(0.82, 4.0, 0.78, 6.0), "curr": _angle(0.86, 3.2, 0.82, 5.1)},
                "side_90": {"valid": True, "status": "HOLD", "prev": _angle(0.80, 4.5, 0.75, 5.5), "curr": _angle(0.801, 4.45, 0.751, 5.4)},
            },
        }
        good_gap = {"valid": True, "clip_mm": 0.5, "max_gap_mm": 4.0, "worst_clip_pct": 0.2, "views": {"front": {"valid": True, "clip_pct": 0.1}, "side_90": {"valid": True, "clip_pct": 0.2}}}
        rep_ok = hc.hill_climb_gate(compare_data=good_compare, gap_data=good_gap, normal_p95_deg=3.5, depth_p95_mm=0.25)
        self.assertTrue(rep_ok["valid"], rep_ok)
        self.assertEqual(rep_ok["decision"], "KEEP")

        tampered = json.loads(json.dumps(good_compare))
        tampered["valid"] = "true"
        tampered["angle_count"] = 5
        rep_tamper = hc.hill_climb_gate(compare_data=tampered)
        self.assertFalse(rep_tamper["valid"])
        self.assertEqual(rep_tamper["decision"], "HOLD")
        self.assertTrue(any("literal bool" in r for r in rep_tamper["invalid_reasons"]))
        self.assertTrue(any("angle_count" in r for r in rep_tamper["invalid_reasons"]))

        bad_gap = {"valid": True, "clip_mm": 3.0, "max_gap_mm": 2.0, "worst_clip_pct": 0.0, "views": {"side_90": {"valid": True, "clip_pct": 0.4}}}
        rep_gap = hc.hill_climb_gate(compare_data=good_compare, gap_data=bad_gap)
        self.assertFalse(rep_gap["valid"])
        self.assertTrue(any("max_gap_mm" in r for r in rep_gap["invalid_reasons"]))
        self.assertTrue(any("worst_clip_pct" in r for r in rep_gap["invalid_reasons"]))

        off_front_cmp = json.loads(json.dumps(good_compare))
        off_front_cmp["overall_status"] = "REGRESS"
        off_front_cmp["regressed_angles"] = ["side_90"]
        off_front_cmp["angles"]["side_90"]["status"] = "REGRESS"
        off_front_cmp["angles"]["side_90"]["curr"] = _angle(0.70, 6.0, 0.65, 8.0)
        rep_off = hc.hill_climb_gate(compare_data=off_front_cmp)
        self.assertEqual(rep_off["decision"], "REVERT")
        self.assertEqual(rep_off["off_front_regressions"], ["side_90"])

        rep_res = hc.hill_climb_gate(compare_data=good_compare, normal_p95_deg=5.2, depth_p95_mm=0.45)
        self.assertEqual(rep_res["decision"], "REVERT")
        self.assertIn("normal_p95_deg", rep_res["regressed_angles"])
        self.assertIn("depth_p95_mm", rep_res["regressed_angles"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cmp_p, gap_p, qa_p = root / "cmp.json", root / "gap.json", root / "qa.json"
            work_b, best_b, ev_d = root / "w.blend", root / "b.blend", root / "ev"
            work_b.write_bytes(b"blend")
            cmp_p.write_text(json.dumps(good_compare), encoding="utf-8")
            gap_p.write_text(json.dumps(good_gap), encoding="utf-8")
            qa_p.write_text(json.dumps({"valid": True, "score": 7.5, "hard_cap_defects": []}), encoding="utf-8")
            step_py = root / "emit_step.py"
            step_py.write_text("import json; print(json.dumps({'decision': 'KEEP', 'error_score': 0.02, 'directive_key': 'brow'}))", encoding="utf-8")
            step_cmd = json.dumps([sys.executable, str(step_py), "{work_blend}"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(hc.main(["verify-gate", "--compare-json", str(cmp_p), "--gap-json", str(gap_p)]), 0)
                self.assertEqual(hc.main(["run-step", "--work-blend", str(work_b), "--best-blend", str(best_b), "--evidence-root", str(ev_d), "--qa-json", str(qa_p), "--step-cmd", step_cmd]), 0)
                qa_p.write_text(json.dumps({"valid": True, "score": 3.0, "hard_cap_defects": []}), encoding="utf-8")
                self.assertEqual(hc.main(["run-step", "--work-blend", str(work_b), "--best-blend", str(best_b), "--evidence-root", str(ev_d), "--qa-json", str(qa_p)]), 1)

    def test_verify_gate_delegates_normals_and_directives_to_cv_depth_oracle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cmp_p = root / "cmp.json"
            cmp_p.write_text(
                json.dumps({
                    "valid": True,
                    "angle_count": 1,
                    "overall_status": "IMPROVED",
                    "regressed_angles": [],
                    "angles": {
                        "front": {"valid": True, "status": "IMPROVED", "prev": _angle(0.82, 4.0, 0.78, 6.0), "curr": _angle(0.86, 3.2, 0.82, 5.1)},
                    },
                }),
                encoding="utf-8",
            )
            t_d, c_d = root / "td.npy", root / "cd.npy"
            t_n, c_n_ok, c_n_bad = root / "tn.npy", root / "cn_ok.npy", root / "cn_bad.npy"
            hc.save_depth_npy(t_d, [[1.5] * 4 for _ in range(4)])
            hc.save_depth_npy(c_d, [[1.5001] * 4 for _ in range(4)])
            hc.save_normal_npy(t_n, [[[0.0, 0.0, 1.0]] * 4 for _ in range(4)])
            hc.save_normal_npy(c_n_ok, [[[0.0, 0.0, 1.0]] * 4 for _ in range(4)])
            hc.save_normal_npy(c_n_bad, [[[0.25, 0.0, 0.968]] * 4 for _ in range(4)])
            out_ok = root / "gate_ok.json"
            with contextlib.redirect_stdout(io.StringIO()):
                rc_ok = hc.main([
                    "verify-gate", "--compare-json", str(cmp_p),
                    "--curr-depth-npy", str(c_d), "--target-depth-npy", str(t_d),
                    "--curr-normal", str(c_n_ok), "--target-normal", str(t_n),
                    "--emit-directives", "--out-json", str(out_ok),
                ])
                rc_bad = hc.main([
                    "verify-gate", "--compare-json", str(cmp_p),
                    "--curr-normal", str(c_n_bad), "--target-normal", str(t_n),
                ])
            self.assertEqual(rc_ok, 0)
            self.assertEqual(rc_bad, 1)
            doc = json.loads(out_ok.read_text(encoding="utf-8"))
            self.assertEqual(doc["decision"], "KEEP")
            self.assertTrue(doc["directives"]["passed"])


if __name__ == "__main__":
    unittest.main()
