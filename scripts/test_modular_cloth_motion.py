import math
import sys
import unittest
from pathlib import Path

try:
    from scripts.modular_cloth_motion import (
        audit_swept_folds_sequence,
        bake_moving_frame_inertia,
        build_csr_adjacency_with_self_loops,
        compute_cuff_band_indentation,
        swept_folds,
        validate_cleanroom_cuda_graph_config,
        weld_index_seams,
    )
except ModuleNotFoundError:
    _SCRATCH_DIR = str(Path(__file__).resolve().parent)
    if _SCRATCH_DIR not in sys.path:
        sys.path.insert(0, _SCRATCH_DIR)
    from modular_cloth_motion import (
        audit_swept_folds_sequence,
        bake_moving_frame_inertia,
        build_csr_adjacency_with_self_loops,
        compute_cuff_band_indentation,
        swept_folds,
        validate_cleanroom_cuda_graph_config,
        weld_index_seams,
    )


def _signed_area_z(verts, tri):
    a = verts[tri[0]]
    b = verts[tri[1]]
    c = verts[tri[2]]
    return 0.5 * ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))


def _max_vertex_delta(frame_a, frame_b):
    return max(
        math.dist(pa, pb)
        for pa, pb in zip(frame_a, frame_b)
    )


def _rotate_y(point, angle_rad):
    c = math.cos(angle_rad)
    s = math.sin(angle_rad)
    return (
        c * point[0] + s * point[2],
        point[1],
        -s * point[0] + c * point[2],
    )


class TestModularClothMotion(unittest.TestCase):
    def test_swept_folds_catches_mid_frame_inversion_with_positive_endpoints(self):
        verts_t0 = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 2.0, 0.0)]
        verts_t1 = [(0.0, 0.0, 0.0), (-2.0, 0.0, 0.0), (0.0, -1.0, 0.0)]
        triangles = [(0, 1, 2)]

        self.assertGreater(_signed_area_z(verts_t0, triangles[0]), 0.0)
        self.assertGreater(_signed_area_z(verts_t1, triangles[0]), 0.0)

        result = swept_folds(verts_t0, verts_t1, triangles)
        self.assertFalse(result["valid"])
        self.assertEqual(result["folded_triangles"], [0])
        self.assertAlmostEqual(result["min_signed_area"], -0.125, places=5)
        self.assertAlmostEqual(result["worst_t"], 0.5, places=3)

        explicit_res = swept_folds(
            verts_t0,
            verts_t1,
            triangles,
            rest_normals=[(0.0, 0.0, 1.0)],
        )
        self.assertFalse(explicit_res["valid"])
        self.assertEqual(explicit_res["folded_triangles"], [0])
        self.assertAlmostEqual(explicit_res["worst_t"], 0.5, places=3)

    def test_swept_folds_passes_rigid_translation_and_rotation(self):
        verts_t0 = [(0.0, 0.0, 0.0), (0.2, 0.0, 0.0), (0.0, 0.2, 0.0)]
        verts_translated = [(x + 1.5, y - 0.3, z + 0.7) for x, y, z in verts_t0]
        verts_rotated = [_rotate_y(p, math.radians(45.0)) for p in verts_t0]
        triangles = [(0, 1, 2)]

        res_trans = swept_folds(verts_t0, verts_translated, triangles)
        self.assertTrue(res_trans["valid"])
        self.assertEqual(res_trans["folded_triangles"], [])
        self.assertGreater(res_trans["min_signed_area"], 0.0)

        res_rot = swept_folds(verts_t0, verts_rotated, triangles)
        self.assertTrue(res_rot["valid"])
        self.assertEqual(res_rot["folded_triangles"], [])
        self.assertGreater(res_rot["min_signed_area"], 0.0)

    def test_swept_folds_catches_endpoint_flip(self):
        verts_t0 = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)]
        verts_t1 = [(0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)]
        result = swept_folds(verts_t0, verts_t1, [(0, 1, 2)])
        self.assertFalse(result["valid"])
        self.assertEqual(result["folded_triangles"], [0])
        self.assertLess(result["min_signed_area"], 0.0)

    def test_weld_index_seams_avoids_spatial_arm_torso_false_weld(self):
        vertices = [
            (0.0, 1.0, 0.0),
            (0.0, 1.0, 0.0),
            (0.0, 1.0, 0.0),
            (0.0005, 1.0, 0.0),
            (0.0, 0.8, 0.0),
            (0.0002, 0.8, 0.0),
        ]
        welded, vmap = weld_index_seams(vertices, [(0, 1), (1, 2), (4, 5)])

        self.assertEqual(vmap[0], vmap[1])
        self.assertEqual(vmap[1], vmap[2])
        self.assertEqual(vmap[4], vmap[5])
        self.assertNotEqual(vmap[0], vmap[3])
        self.assertEqual(len(welded), 3)
        self.assertAlmostEqual(welded[vmap[3]][0], 0.0005, places=9)
        self.assertAlmostEqual(welded[vmap[4]][0], 0.0001, places=9)

    def test_bake_moving_frame_inertia_periodic_loop_closure(self):
        n_frames = 50
        base_verts = [(0.0, 1.2, 0.0), (0.15, 1.2, 0.0), (0.0, 1.0, 0.05)]
        frame_verts = []
        root_accels = []
        for idx in range(n_frames):
            theta = 2.0 * math.pi * idx / (n_frames - 1)
            sway = 0.02 * math.sin(theta)
            frame_verts.append([(x + sway, y, z) for x, y, z in base_verts])
            root_accels.append((2.5 * math.sin(theta), 0.4 * math.cos(theta), 0.0))

        baked = bake_moving_frame_inertia(
            frame_verts,
            root_accels,
            dt=1.0 / 120.0,
            overlap_frames=6,
            damping=0.92,
        )

        self.assertEqual(len(baked), n_frames)
        loop_gap = _max_vertex_delta(baked[0], baked[-1])
        self.assertLessEqual(loop_gap, 1e-6)

        mid_displacement = _max_vertex_delta(baked[25], frame_verts[25])
        self.assertGreater(mid_displacement, 1e-5)

        seam_step = _max_vertex_delta(baked[0], baked[1])
        pre_seam_step = _max_vertex_delta(baked[-2], baked[-1])
        self.assertLess(abs(seam_step - pre_seam_step), 0.005)

    def test_cuff_band_indentation_bed_bulge_and_far_field(self):
        r0 = 0.05
        half_width = 0.01
        limit_m = 0.0026
        load = 0.8
        softness = 0.7
        axial_offsets = [0.0, 1.92 * half_width, 3.6 * half_width]
        vertices = [(r0, y, 0.0) for y in axial_offsets]
        normals = [(1.0, 0.0, 0.0) for _ in axial_offsets]

        displaced = compute_cuff_band_indentation(
            vertices,
            normals,
            axis_origin=(0.0, 0.0, 0.0),
            axis_dir=(0.0, 1.0, 0.0),
            half_width_m=half_width,
            limit_m=limit_m,
            load=load,
            softness=softness,
        )

        expected_depth = limit_m * (1.0 - math.exp(-12.0 * load * softness))
        center_delta = displaced[0][0] - r0
        self.assertLess(center_delta, 0.0)
        self.assertLessEqual(abs(center_delta), limit_m + 1e-12)
        self.assertAlmostEqual(abs(center_delta), expected_depth, places=7)

        shoulder_delta = displaced[1][0] - r0
        self.assertGreater(shoulder_delta, 0.0)
        self.assertAlmostEqual(shoulder_delta, 0.14 * expected_depth, places=7)

        far_delta = displaced[2][0] - r0
        self.assertEqual(far_delta, 0.0)

    def test_cuff_band_indentation_respects_radius_and_half_width_caps(self):
        narrow_r = 0.01
        res_radius_cap = compute_cuff_band_indentation(
            [(narrow_r, 0.0, 0.0)],
            [(1.0, 0.0, 0.0)],
            axis_origin=(0.0, 0.0, 0.0),
            axis_dir=(0.0, 1.0, 0.0),
            half_width_m=0.01,
            limit_m=0.005,
            load=1.0,
            softness=1.0,
        )
        self.assertAlmostEqual(narrow_r - res_radius_cap[0][0], 0.105 * narrow_r, places=7)

        narrow_half = 0.002
        res_width_cap = compute_cuff_band_indentation(
            [(0.05, 0.0, 0.0)],
            [(1.0, 0.0, 0.0)],
            axis_origin=(0.0, 0.0, 0.0),
            axis_dir=(0.0, 1.0, 0.0),
            half_width_m=narrow_half,
            limit_m=0.005,
            load=1.0,
            softness=1.0,
        )
        self.assertAlmostEqual(0.05 - res_width_cap[0][0], 0.62 * narrow_half, places=7)

    def test_csr_adjacency_with_self_loops(self):
        csr = build_csr_adjacency_with_self_loops([(0, 1), (1, 2), (1, 0)], 4)
        self.assertEqual(csr["row_ptr"], [0, 2, 5, 7, 8])
        self.assertEqual(csr["neighbors"], [0, 1, 0, 1, 2, 1, 2, 3])
        self.assertAlmostEqual(csr["inv_degree"][0], 0.5, places=9)
        self.assertAlmostEqual(csr["inv_degree"][1], 1.0 / 3.0, places=9)
        self.assertAlmostEqual(csr["inv_degree"][2], 0.5, places=9)
        self.assertAlmostEqual(csr["inv_degree"][3], 1.0, places=9)

    def test_validate_cleanroom_cuda_graph_config(self):
        clean_cfg = {
            "float32_matmul_precision": "highest",
            "allow_tf32": False,
            "cuda_graph_names": ("forces", "initial", "recording"),
            "weights_license": "Apache-2.0",
            "solver_module": "scripts.modular_cloth_motion",
            "dependencies": ["torch", "warp-lang"],
        }
        pass_res = validate_cleanroom_cuda_graph_config(clean_cfg)
        self.assertTrue(pass_res["valid"])
        self.assertEqual(pass_res["status"], "PASS")
        self.assertEqual(pass_res["errors"], [])

        tf32_cfg = dict(clean_cfg, float32_matmul_precision="high")
        tf32_res = validate_cleanroom_cuda_graph_config(tf32_cfg)
        self.assertFalse(tf32_res["valid"])
        self.assertEqual(tf32_res["status"], "FAIL")

        med_cfg = dict(clean_cfg, float32_matmul_precision="medium")
        self.assertFalse(validate_cleanroom_cuda_graph_config(med_cfg)["valid"])

        gpl_cfg = dict(clean_cfg, dependencies=["nedo_sim", "torch"])
        gpl_res = validate_cleanroom_cuda_graph_config(gpl_cfg)
        self.assertFalse(gpl_res["valid"])
        self.assertTrue(any("nedo_sim" in err for err in gpl_res["errors"]))

        blender_gpl_cfg = dict(clean_cfg, solver_module="nedo-blender.cloth")
        self.assertFalse(validate_cleanroom_cuda_graph_config(blender_gpl_cfg)["valid"])

        bad_graphs_cfg = dict(clean_cfg, cuda_graph_names=("forces", "recording"))
        self.assertFalse(validate_cleanroom_cuda_graph_config(bad_graphs_cfg)["valid"])

        bad_lic_cfg = dict(clean_cfg, weights_license="GPL-3.0")
        self.assertFalse(validate_cleanroom_cuda_graph_config(bad_lic_cfg)["valid"])

    def test_rom_audit_120_frame_swept_fold_sequence_detection(self):
        triangles = [(0, 1, 2)]
        clean_frames = []
        for idx in range(120):
            angle = math.radians(idx * 0.5)
            base = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 2.0, 0.0)]
            clean_frames.append([_rotate_y(p, angle) for p in base])

        clean_audit = audit_swept_folds_sequence(clean_frames, triangles)
        self.assertTrue(clean_audit["valid"])
        self.assertEqual(clean_audit["swept_fold_count"], 0)
        self.assertEqual(clean_audit["failed_frame_pairs"], [])

        faulty_frames = list(clean_frames)
        faulty_frames[60] = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 2.0, 0.0)]
        faulty_frames[61] = [(0.0, 0.0, 0.0), (-2.0, 0.0, 0.0), (0.0, -1.0, 0.0)]

        faulty_audit = audit_swept_folds_sequence(faulty_frames, triangles)
        self.assertFalse(faulty_audit["valid"])
        self.assertGreaterEqual(faulty_audit["swept_fold_count"], 1)
        self.assertIn((60, 61), faulty_audit["failed_frame_pairs"])
        self.assertLess(faulty_audit["min_signed_area"], 0.0)


if __name__ == "__main__":
    unittest.main()
