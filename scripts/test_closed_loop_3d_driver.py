from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.closed_loop_3d_driver import (
    MAX_OUTER_CALLS,
    main,
    optimize_component,
    render_mesh_ortho_and_oblique,
)
from scripts.parametric_3d_dsl import (
    build_accessory_box,
    build_beret,
    build_eyelash_ribbon,
    build_hair_lock,
    build_primitive,
    build_strap_ribbon,
    lint_recipe_source,
    validate_recipe_dict,
    verify_manifold_mesh,
)


class TestParametricDSLAndManifoldBuilders(unittest.TestCase):
    def test_ast_linter_rejects_raw_vertex_and_face_literals(self) -> None:
        bad_raw = "vertices = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]\nfaces = [(0, 1, 2)]\n"
        res_raw = lint_recipe_source(bad_raw)
        self.assertFalse(res_raw["valid"])
        self.assertTrue(any("vertices" in err for err in res_raw["errors"]))
        self.assertTrue(any("faces" in err for err in res_raw["errors"]))
        long_pts = "pts = [" + ", ".join(f"({i}, {i + 1}, {i + 2})" for i in range(9)) + "]\n"
        res_long = lint_recipe_source(long_pts)
        self.assertFalse(res_long["valid"])
        self.assertTrue(any("exceeds limit 8" in err for err in res_long["errors"]))
        good_src = (
            "part = build_beret((0.0, 10.0, 0.0), (45.0, 20.0, 40.0), (10.0, 0.0, -15.0), 8.0)\n"
            "lock = build_hair_lock([(0, 40, 0), (10, 15, 8), (15, -15, 4), (8, -40, -2)], (16, 20, 4), 10.0, 20.0)\n"
        )
        res_good = lint_recipe_source(good_src)
        self.assertTrue(res_good["valid"], res_good["errors"])
        self.assertEqual(res_good["primitive_calls"], 2)

    def test_json_recipe_validator_rejects_raw_mesh_and_accepts_typed_primitives(self) -> None:
        bad_json = {"primitive": "beret", "center_xyz": [0, 0, 0], "radii_xyz": [10, 5, 10], "tilt_deg_xyz": [0, 0, 0], "rim_band_mm": 4.0, "raw_mesh": {"triangles": [[0, 1, 2]]}}
        res_bad = validate_recipe_dict(bad_json)
        self.assertFalse(res_bad["valid"])
        self.assertTrue(any("raw_mesh" in err for err in res_bad["errors"]))
        good_json = {
            "primitives": [
                {"primitive": "beret", "center_xyz": [0.0, 10.0, 0.0], "radii_xyz": [42.0, 18.0, 38.0], "tilt_deg_xyz": [8.0, -5.0, -12.0], "rim_band_mm": 6.0},
                {"primitive": "hair_lock", "bezier_ctrl_pts_4": [[0, 35, 5], [12, 10, 12], [18, -15, 6], [10, -38, -4]], "width_profile_3": [16.0, 20.0, 4.0], "thickness_mm": 9.0, "twist_deg": 18.0},
            ]
        }
        res_good = validate_recipe_dict(good_json)
        self.assertTrue(res_good["valid"], res_good["errors"])
        self.assertEqual(res_good["primitive_count"], 2)

    def test_all_five_parametric_builders_are_watertight_manifold(self) -> None:
        meshes = [
            build_hair_lock([(0, 40, 0), (14, 15, 10), (20, -15, 6), (10, -40, -4)], (18.0, 24.0, 5.0), 10.0, 25.0, cross_section="diamond", spans=8),
            build_hair_lock([(0, 40, 0), (14, 15, 10), (20, -15, 6), (10, -40, -4)], (18.0, 24.0, 5.0), 10.0, -15.0, cross_section="hexagon", spans=6),
            build_beret((4.0, 6.0, -2.0), (45.0, 20.0, 38.0), (12.0, -6.0, -15.0), 7.5, u_segs=20, v_segs=10),
            build_eyelash_ribbon([(-16, 4, 20), (-6, 8, 22), (6, 8, 21), (18, 5, 18)], 3.0, 4.5, spans=8),
            build_accessory_box((0.0, 0.0, 0.0), (18.0, 12.0, 8.0), (15.0, -20.0, 10.0), 2.5),
            build_accessory_box((0.0, 0.0, 0.0), (12.0, 10.0, 6.0), (0.0, 0.0, 0.0), 0.0),
            build_strap_ribbon([(-25, 20, 10), (-10, 0, 18), (10, -5, 16), (25, -20, 8)], 12.0, 3.0, spans=10),
        ]
        for mesh in meshes:
            self.assertEqual(mesh["non_manifold_edges"], 0, mesh["part_id"])
            self.assertEqual(mesh["degenerate_faces"], 0, mesh["part_id"])
            self.assertEqual(len(mesh["uvs"]), len(mesh["vertices"]))
            self.assertEqual(len(mesh["normals"]), len(mesh["vertices"]))
            topo = verify_manifold_mesh(mesh["vertices"], mesh["faces"])
            self.assertTrue(topo["valid"], f"{mesh['part_id']}: {topo}")
            self.assertTrue(topo["consistent_winding"])
            self.assertGreater(topo["signed_volume"], 0.0, mesh["part_id"])
        vs = [uv[1] for uv in meshes[0]["uvs"]]
        self.assertAlmostEqual(min(vs), 0.0, places=6)
        self.assertAlmostEqual(max(vs), 1.0, places=6)
        broken = verify_manifold_mesh([(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)], [(0, 1, 2)])
        self.assertFalse(broken["valid"])
        self.assertEqual(broken["boundary_edges"], 3)


class TestClosedLoopMultimodalConvergence(unittest.TestCase):
    def test_beret_multimodal_convergence_and_unseen_oblique_generalization(self) -> None:
        gt_params = [6.0, 8.0, -4.0, 44.0, 20.0, 38.0, 12.0, -8.0, -16.0, 7.0]

        def build_fn(vec: list[float]) -> dict:
            return build_beret((vec[0], vec[1], vec[2]), (vec[3], vec[4], vec[5]), (vec[6], vec[7], vec[8]), vec[9], u_segs=18, v_segs=8)

        gt_mesh = build_fn(gt_params)
        gt_ortho = render_mesh_ortho_and_oblique(gt_mesh, views=("front", "right"), width=64, height=64, mm_per_px=1.8)
        gt_oblique = render_mesh_ortho_and_oblique(gt_mesh, views=("oblique_pos35", "oblique_neg35"), width=64, height=64, mm_per_px=1.8)
        init_params = [-6.0, -4.0, 5.0, 34.0, 28.0, 48.0, -4.0, 6.0, 4.0, 12.0]
        bounds = [
            (-18.0, 22.0), (-16.0, 22.0), (-18.0, 18.0),
            (26.0, 58.0), (12.0, 34.0), (24.0, 56.0),
            (-25.0, 30.0), (-25.0, 25.0), (-32.0, 20.0), (2.0, 16.0),
        ]
        with tempfile.TemporaryDirectory(prefix="cmaes_beret_cache_") as cdir:
            res = optimize_component(
                "stylized_beret", build_fn, init_params, bounds, gt_ortho,
                max_gens=55, pop_size=24, sigma0=0.25, seed=7, cache_dir=cdir,
                outer_calls_used=1, eval_views=gt_oblique, run_oracle_audit=True,
            )
            self.assertFalse(res["cache_hit"])
            self.assertLessEqual(res["generations_run"], 60)
            self.assertLessEqual(res["outer_loop_handoff"]["outer_calls_used"], MAX_OUTER_CALLS)
            self.assertEqual(res["topology"]["non_manifold_edges"], 0)
            self.assertEqual(res["topology"]["degenerate_faces"], 0)
            self.assertLessEqual(res["mean_ortho_chamfer_mm"], 1.5, f"Beret ortho chamfer too high: {res['mean_ortho_chamfer_mm']}")
            self.assertLessEqual(res["mean_eval_chamfer_mm"], 2.5, f"Beret unseen oblique chamfer too high: {res['mean_eval_chamfer_mm']}")
            self.assertLessEqual(res["mean_normal_error_deg"], 12.0, f"Beret normal error too high: {res['mean_normal_error_deg']}")
            self.assertIn("front", res["oracle_audit"])
            self.assertIn("right", res["oracle_audit"])
            cached = optimize_component(
                "stylized_beret", build_fn, init_params, bounds, gt_ortho,
                max_gens=55, pop_size=24, sigma0=0.25, seed=7, cache_dir=cdir,
                outer_calls_used=1, eval_views=gt_oblique, run_oracle_audit=True,
            )
            self.assertTrue(cached["cache_hit"])
            self.assertEqual(cached["canonical_mesh_sha256"], res["canonical_mesh_sha256"])

    def test_asymmetric_hair_lock_multimodal_convergence_and_unseen_oblique(self) -> None:
        gt_params = [18.0, 14.0, 14.0, 24.0, -14.0, 8.0, 14.0, -40.0, -4.0, 22.0, 11.0, 22.0]

        def build_fn(vec: list[float]) -> dict:
            pts = [
                (6.0, 40.0, 8.0),
                (vec[0], vec[1], vec[2]),
                (vec[3], vec[4], vec[5]),
                (vec[6], vec[7], vec[8]),
            ]
            return build_hair_lock(pts, (16.0, vec[9], 5.0), vec[10], vec[11], cross_section="diamond", spans=8)

        gt_mesh = build_fn(gt_params)
        gt_ortho = render_mesh_ortho_and_oblique(gt_mesh, views=("front", "right"), width=64, height=64, mm_per_px=1.8)
        gt_oblique = render_mesh_ortho_and_oblique(gt_mesh, views=("oblique_pos35", "oblique_neg35"), width=64, height=64, mm_per_px=1.8)
        init_params = [8.0, 22.0, 4.0, 12.0, -6.0, 16.0, 4.0, -30.0, 6.0, 15.0, 16.0, -8.0]
        bounds = [
            (0.0, 34.0), (0.0, 32.0), (-4.0, 28.0),
            (4.0, 38.0), (-30.0, 4.0), (-6.0, 24.0),
            (-6.0, 30.0), (-50.0, -20.0), (-18.0, 14.0),
            (10.0, 34.0), (5.0, 20.0), (-35.0, 50.0),
        ]
        res = optimize_component(
            "asymmetric_hair_lock", build_fn, init_params, bounds, gt_ortho,
            max_gens=58, pop_size=24, sigma0=0.25, seed=13, outer_calls_used=1,
            eval_views=gt_oblique, run_oracle_audit=True,
        )
        self.assertLessEqual(res["generations_run"], 60)
        self.assertEqual(res["topology"]["non_manifold_edges"], 0)
        self.assertEqual(res["topology"]["degenerate_faces"], 0)
        self.assertLessEqual(res["mean_ortho_chamfer_mm"], 1.5, f"Hair lock ortho chamfer too high: {res['mean_ortho_chamfer_mm']}")
        self.assertLessEqual(res["mean_eval_chamfer_mm"], 2.5, f"Hair lock unseen oblique chamfer too high: {res['mean_eval_chamfer_mm']}")
        self.assertLessEqual(res["mean_normal_error_deg"], 12.0, f"Hair lock normal error too high: {res['mean_normal_error_deg']}")

    def test_outer_loop_budget_cap_stagnation_handoff_and_cli(self) -> None:
        box_a = build_accessory_box((-20.0, 0.0, 0.0), (14.0, 14.0, 10.0), (0.0, 0.0, 0.0), 2.0)
        box_b = build_accessory_box((22.0, 0.0, 0.0), (14.0, 14.0, 10.0), (0.0, 0.0, 0.0), 2.0)
        combined = {
            "vertices": box_a["vertices"] + box_b["vertices"],
            "faces": box_a["faces"] + [(i + len(box_a["vertices"]), j + len(box_a["vertices"]), k + len(box_a["vertices"])) for i, j, k in box_b["faces"]],
            "normals": box_a["normals"] + box_b["normals"],
            "part_id": "two_part_target",
        }
        targets = render_mesh_ortho_and_oblique(combined, views=("front",), width=48, height=48, mm_per_px=2.0)
        single_fn = lambda v: build_accessory_box((v[0], 0.0, 0.0), (14.0, 14.0, 10.0), (0.0, 0.0, 0.0), 2.0)
        with self.assertRaises(ValueError):
            optimize_component("over_cap", single_fn, [-20.0], [(-22.0, -18.0)], targets, outer_calls_used=MAX_OUTER_CALLS + 1)
        handoff_res = optimize_component(
            "single_box_missing_twin", single_fn, [-20.0], [(-22.0, -18.0)], targets,
            max_gens=20, pop_size=16, sigma0=0.1, seed=3, outer_calls_used=2, run_oracle_audit=False,
        )
        ho = handoff_res["outer_loop_handoff"]
        self.assertTrue(ho["stagnated"])
        self.assertGreater(ho["fn_blob_mm2"], 60.0)
        self.assertEqual(ho["recommended_primitive_action"], "add_secondary_primitive")
        self.assertEqual(ho["outer_calls_used"], 2)
        self.assertEqual(ho["outer_budget_remaining"], 2)
        with tempfile.TemporaryDirectory(prefix="closed_loop_cli_") as tmp:
            root = Path(tmp)
            recipe_p = root / "recipe.json"
            recipe_p.write_text(json.dumps({"primitive": "accessory_box", "center_xyz": [0, 0, 0], "half_extents_xyz": [12, 10, 8], "rot_deg_xyz": [0, 0, 0], "chamfer_mm": 2.0}), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["lint-dsl", str(recipe_p)])
            self.assertEqual(rc, 0)
            self.assertTrue(json.loads(buf.getvalue())["valid"])
            spec_p = root / "opt_spec.json"
            spec_p.write_text(json.dumps({
                "component_id": "cli_box",
                "template": {"primitive": "accessory_box", "center_xyz": [0.0, 0.0, 0.0], "half_extents_xyz": [16.0, 12.0, 10.0], "rot_deg_xyz": [0.0, 0.0, 0.0], "chamfer_mm": 2.0},
                "param_mapping": [["center_xyz", 0], ["center_xyz", 1]],
                "target_params": [5.0, -4.0], "initial_params": [-6.0, 6.0], "bounds": [[-15.0, 15.0], [-15.0, 15.0]],
                "views": ["front", "right"], "width": 48, "height": 48, "mm_per_px": 2.0, "max_gens": 25, "pop_size": 16, "seed": 5,
            }), encoding="utf-8")
            out_p = root / "opt_out.json"
            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = main(["optimize", "--spec", str(spec_p), "--out", str(out_p)])
            self.assertEqual(rc2, 0)
            self.assertTrue(out_p.is_file())
            self.assertLessEqual(json.loads(out_p.read_text(encoding="utf-8"))["mean_ortho_chamfer_mm"], 1.5)
            built = build_primitive(json.loads(recipe_p.read_text(encoding="utf-8")))
            self.assertEqual(built["non_manifold_edges"], 0)


if __name__ == "__main__":
    unittest.main()
