from __future__ import annotations

import itertools
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest import mock
from scripts.calibration_diff_oracle import PNG_SIG
from scripts.character_retopo_pipeline import check_nonempty_glb_geometry, probe_optional_native_libs, resolve_blender_binary
from scripts.character_studio.canonical_base_fixture import build_canonical_base
from scripts.migrate_garments_to_base import main as migrate_cli_main, migrate_garment_between_blends, migrate_garment_to_base_version
from scripts.modular_garment_worker import (
    DEFAULT_LOD_CLEARANCE_MM, PLEAT_MAX_DIHEDRAL_DEG, RIGID_MAX_DIHEDRAL_DEG, RIGID_MAX_STRETCH_PCT,
    _tri_normal_area, _vadd, _vcross, _vdot, _vmul, _vnorm, _vsub,
    apply_rigid_rivet_morph, bake_eroded_body_cull_mask, compute_green_coordinates, compute_mesh_bounds_mm,
    deform_biharmonic_rbf, deform_with_green_coordinates, find_boundary_rim_vertices, inflate_lod_clearance,
    measure_dihedral_angles_deg, measure_rigid_isometry, measure_submm_clearance_mm, require_non_empty_mesh,
    resolve_interaction_states, select_cloth_drape_backend, transfer_skin_weights_barycentric, unwrap_garment_uvs,
    validate_rim_solidify_mm,
)
from scripts.visual_pipeline import decode_png


def _make_closed_cylinder(z_levels: list[tuple[float, float, float]], n_seg: int) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    verts: list[tuple[float, float, float]] = []
    for z, rx, ry in z_levels:
        for i in range(n_seg):
            ang = 2.0 * math.pi * i / n_seg
            verts.append((rx * math.cos(ang), ry * math.sin(ang), z))
    bot_c = len(verts)
    verts.append((0.0, 0.0, z_levels[0][0]))
    top_c = len(verts)
    verts.append((0.0, 0.0, z_levels[-1][0]))
    tris: list[tuple[int, int, int]] = []
    for r in range(len(z_levels) - 1):
        b0, b1 = r * n_seg, (r + 1) * n_seg
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            tris.append((b0 + i, b0 + ni, b1 + ni))
            tris.append((b0 + i, b1 + ni, b1 + i))
    top_base = (len(z_levels) - 1) * n_seg
    for i in range(n_seg):
        ni = (i + 1) % n_seg
        tris.append((bot_c, ni, i))
        tris.append((top_c, top_base + i, top_base + ni))
    return verts, tris


def _make_pleated_skirt(n_pleats: int = 8, z_bot: float = 0.50, z_top: float = 0.90) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    n_ring = n_pleats * 2
    z_rings = [(z_bot, 0.16, 0.022), (0.5 * (z_bot + z_top), 0.145, 0.018), (z_top, 0.13, 0.012)]
    verts: list[tuple[float, float, float]] = []
    for z, r_base, amp in z_rings:
        for i in range(n_ring):
            ang = 2.0 * math.pi * i / n_ring
            rad = r_base + (amp if i % 2 == 0 else -amp)
            verts.append((rad * math.cos(ang), rad * math.sin(ang), z))
    tris: list[tuple[int, int, int]] = []
    for r in range(len(z_rings) - 1):
        b0, b1 = r * n_ring, (r + 1) * n_ring
        for i in range(n_ring):
            ni = (i + 1) % n_ring
            tris.append((b0 + i, b0 + ni, b1 + ni))
            tris.append((b0 + i, b1 + ni, b1 + i))
    return verts, tris


def _make_rigid_buckle(center: tuple[float, float, float], half: tuple[float, float, float] = (0.012, 0.008, 0.004)) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    cx, cy, cz = center
    hx, hy, hz = half
    verts = [
        (cx - hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz - hz), (cx + hx, cy + hy, cz - hz), (cx - hx, cy + hy, cz - hz),
        (cx - hx, cy - hy, cz + hz), (cx + hx, cy - hy, cz + hz), (cx + hx, cy + hy, cz + hz), (cx - hx, cy + hy, cz + hz),
    ]
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (0, 4, 7, 3)]
    tris = [t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))]
    return verts, tris


def _seg_tri_intersect(p0: tuple[float, float, float], p1: tuple[float, float, float], v0: tuple[float, float, float], v1: tuple[float, float, float], v2: tuple[float, float, float]) -> bool:
    d, e1, e2 = _vsub(p1, p0), _vsub(v1, v0), _vsub(v2, v0)
    h = _vcross(d, e2)
    a = _vdot(e1, h)
    if abs(a) < 1e-12: return False
    f, s = 1.0 / a, _vsub(p0, v0)
    u = f * _vdot(s, h)
    if u <= 1e-6 or u >= 1.0 - 1e-6: return False
    q = _vcross(s, e1)
    v = f * _vdot(d, q)
    if v <= 1e-6 or u + v >= 1.0 - 1e-6: return False
    return 1e-6 < f * _vdot(e2, q) < 1.0 - 1e-6

def _count_non_adjacent_self_intersections(verts: list[tuple[float, float, float]], tris: list[tuple[int, int, int]]) -> int:
    hits = 0
    for i, ti in enumerate(tris):
        si = set(ti)
        for tj in tris[i + 1 :]:
            if not si.intersection(tj) and any(_seg_tri_intersect(verts[edge[k]], verts[edge[k - 1]], verts[a], verts[b], verts[c]) for edge, (a, b, c) in ((ti, tj), (tj, ti)) for k in range(3)):
                hits += 1
    return hits


class ModularGarmentKernelTests(unittest.TestCase):
    def test_imports_without_bpy_backend_router_rim_and_lod_clearance(self) -> None:
        self.assertNotIn("bpy", sys.modules)
        ci_route = select_cloth_drape_backend("auto", gpu_available=False, available_modules=set())
        self.assertEqual(ci_route["backend"], "blender_builtin_shrinkwrap_cloth")
        self.assertTrue(ci_route["fallback_used"])
        cuda_route = select_cloth_drape_backend("auto", gpu_available=True, available_modules={"ac9_cloth_sim"})
        self.assertEqual(cuda_route["backend"], "ac9_cloth_sim")
        self.assertTrue(cuda_route["requires_gpu"])
        ppf_route = select_cloth_drape_backend("ppf-contact-solver", gpu_available=True, available_modules={"ppf_contact_solver"})
        self.assertEqual(ppf_route["backend"], "ppf-contact-solver")
        self.assertTrue(ppf_route["out_of_process"])
        newton_route = select_cloth_drape_backend("newton-blender", gpu_available=True, available_modules={"newton_blender"})
        self.assertEqual(newton_route["backend"], "newton-blender")
        self.assertTrue(newton_route["out_of_process"])

        self.assertEqual(validate_rim_solidify_mm(2.2), 2.2)
        with self.assertRaises(ValueError):
            validate_rim_solidify_mm(0.8)
        with self.assertRaises(ValueError):
            validate_rim_solidify_mm(4.5)

        skirt_v, skirt_f = _make_pleated_skirt(n_pleats=6)
        rim = find_boundary_rim_vertices(skirt_f, ring_depth=1)
        self.assertEqual(len(rim), 24)
        self.assertLess(len(rim), len(skirt_v))

        radii: list[float] = []
        for lod in ("lod0", "lod1", "lod2", "lod3"):
            inf_v = inflate_lod_clearance(skirt_v, skirt_f, lod_level=lod)
            radii.append(sum(math.hypot(v[0], v[1]) for v in inf_v) / len(inf_v))
        self.assertEqual(DEFAULT_LOD_CLEARANCE_MM, {"lod0": 0.0, "lod1": 0.5, "lod2": 1.2, "lod3": 2.5})
        self.assertLess(radii[0], radii[1])
        self.assertLess(radii[1], radii[2])
        self.assertLess(radii[2], radii[3])

        src0 = [(x, y, z) for x in (-0.1, 0.1) for y in (-0.1, 0.1) for z in (0.0, 0.2)]
        src1 = [(x * 1.15, y * 1.10, z + 0.02) for x, y, z in src0]
        tight_pts = [(0.05, 0.05, 0.10), (0.05, 0.05, 1.20)]
        warped = deform_biharmonic_rbf(tight_pts, src0, src1, attenuation_radius=0.25)
        self.assertAlmostEqual(warped[0][0], 0.05 * 1.15, places=3)
        self.assertLess(_vnorm(_vsub(warped[1], tight_pts[1])), 1e-4)

    def test_rigid_hardware_isometry_under_100pct_stretch_and_shear(self) -> None:
        tri_rest = ((0.0, 0.0, 0.0), (0.10, 0.0, 0.0), (0.0, 0.10, 0.0))
        ang = math.radians(37.0)
        ca, sa = math.cos(ang), math.sin(ang)

        def rot_shift(p: tuple[float, float, float]) -> tuple[float, float, float]:
            return (p[0] * ca - p[2] * sa + 0.05, p[1] + 0.03, p[0] * sa + p[2] * ca + 0.02)

        tri_def = (rot_shift((0.0, 0.0, 0.0)), rot_shift((0.20, 0.06, 0.0)), rot_shift((0.08, 0.18, 0.0)))
        uvw = (0.3, 0.4, 0.3)
        anchor0 = _vadd(_vadd(_vmul(tri_rest[0], uvw[0]), _vmul(tri_rest[1], uvw[1])), _vmul(tri_rest[2], uvw[2]))
        buckle_v, buckle_f = _make_rigid_buckle(_vadd(anchor0, (0.0, 0.0, 0.005)))

        riveted_v = apply_rigid_rivet_morph(buckle_v, tri_rest, tri_def, uvw)
        iso = measure_rigid_isometry(buckle_v, riveted_v, buckle_f)
        self.assertTrue(iso["passes"], msg=str(iso))
        self.assertLessEqual(iso["max_edge_stretch_pct"], RIGID_MAX_STRETCH_PCT)
        self.assertLessEqual(iso["max_dihedral_drift_deg"], RIGID_MAX_DIHEDRAL_DEG)

        e1_0, e2_0 = _vsub(tri_rest[1], tri_rest[0]), _vsub(tri_rest[2], tri_rest[0])
        n0, _ = _tri_normal_area(*tri_rest)
        e1_1, e2_1 = _vsub(tri_def[1], tri_def[0]), _vsub(tri_def[2], tri_def[0])
        n1, _ = _tri_normal_area(*tri_def)
        naive_v = []
        for pt in buckle_v:
            rel = _vsub(pt, tri_rest[0])
            su, sv, sw = rel[0] / _vnorm(e1_0), rel[1] / _vnorm(e2_0), _vdot(rel, n0)
            naive_v.append(_vadd(tri_def[0], _vadd(_vadd(_vmul(e1_1, su), _vmul(e2_1, sv)), _vmul(n1, sw))))
        naive_iso = measure_rigid_isometry(buckle_v, naive_v, buckle_f)
        self.assertFalse(naive_iso["passes"])
        self.assertGreater(naive_iso["max_edge_stretch_pct"], 20.0)

    def test_self_intersection_count_is_independent_of_triangle_order(self) -> None:
        verts = [(0, 0, 0), (6, 0, 0), (0, 6, 0), (1, 1, -1), (1, 1, 1), (2, 1, 1)]
        faces = [(0, 1, 2), (3, 4, 5)]
        for pair in (faces, faces[::-1]):
            self.assertEqual(_count_non_adjacent_self_intersections(verts, pair), 1)
        verts[3] = (1, 2, 1)
        self.assertEqual(_count_non_adjacent_self_intersections(verts, faces), 0)

    def test_pleated_skirt_green_coordinates_hip_expansion_gate(self) -> None:
        cage_v0, cage_f = _make_closed_cylinder([(0.40, 0.24, 0.24), (0.65, 0.23, 0.23), (0.85, 0.22, 0.22), (1.00, 0.21, 0.21)], n_seg=12)
        skirt_v0, skirt_f = _make_pleated_skirt(n_pleats=8, z_bot=0.50, z_top=0.90)
        gc = compute_green_coordinates(skirt_v0, cage_v0, cage_f)
        for row in gc["phi"]:
            self.assertAlmostEqual(sum(row), 1.0, places=7)
        rest_repro = deform_with_green_coordinates(gc, cage_v0)
        max_repro_err = max(_vnorm(_vsub(a, b)) for a, b in zip(skirt_v0, rest_repro))
        self.assertLess(max_repro_err, 1e-8)

        cage_v1 = []
        for x, y, z in cage_v0:
            hip_w = math.exp(-((z - 0.70) / 0.28) ** 2)
            scale = 1.0 + 0.40 * hip_w
            cage_v1.append((x * scale, y * scale, z))
        skirt_v1 = deform_with_green_coordinates(gc, cage_v1)

        ang0 = measure_dihedral_angles_deg(skirt_v0, skirt_f)
        ang1 = measure_dihedral_angles_deg(skirt_v1, skirt_f)
        drifts = [abs(ang1[e] - ang0[e]) for e in ang0 if e in ang1]
        mean_drift = sum(drifts) / len(drifts)
        self.assertLessEqual(mean_drift, PLEAT_MAX_DIHEDRAL_DEG)
        self.assertEqual(_count_non_adjacent_self_intersections(skirt_v1, skirt_f), 0)
        r0 = sum(math.hypot(v[0], v[1]) for v in skirt_v0) / len(skirt_v0)
        r1 = sum(math.hypot(v[0], v[1]) for v in skirt_v1) / len(skirt_v1)
        self.assertGreater(r1 / r0, 1.18)
        mid0 = sum(math.hypot(v[0], v[1]) for v in skirt_v0 if abs(v[2] - 0.70) < 0.02)
        mid1 = sum(math.hypot(v[0], v[1]) for v in skirt_v1 if abs(v[2] - 0.70) < 0.02)
        self.assertGreater(mid1 / mid0, 1.24)

    def test_2x2x2_combinatorial_style_state_matrix_and_eroded_cull_png(self) -> None:
        parts = [
            {"part_id": "shirt_01", "slot_id": "top", "body_cull_regions": ["chest_upper", "back_upper"]},
            {"part_id": "pants_01", "slot_id": "bottom", "body_cull_regions": ["thigh_left", "thigh_right"]},
            {"part_id": "boots_01", "slot_id": "footwear", "body_cull_regions": ["foot_left", "foot_right"]},
            {"part_id": "jacket_01", "slot_id": "outerwear", "body_cull_regions": ["upper_arm_left", "upper_arm_right"]},
            {"part_id": "gloves_01", "slot_id": "gloves", "body_cull_regions": ["hand_left", "hand_right"]},
        ]
        seen_signatures: set[str] = set()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            combos = list(itertools.product(("tucked", "untucked"), ("over_pants", "under_pants"), ("open", "closed")))
            self.assertEqual(len(combos), 8)
            for idx, (waist, ankle, placket) in enumerate(combos):
                res = resolve_interaction_states(parts, {
                    "waist_hem": waist, "ankle_cuff": ankle, "front_placket": placket,
                    "wrist_cuff": "over_gloves" if idx % 2 == 0 else "under_gloves",
                    "collar_neck": "open", "thigh_pocket": "flush",
                })
                self.assertTrue(res["valid"], msg=str(res))
                self.assertEqual(res["unresolved_conflicts"], [])
                sig = json.dumps({"m": res["morph_weights"], "c": res["zone_cull_masks"]}, sort_keys=True)
                seen_signatures.add(sig)
                png_path = root / f"cull_{idx}.png"
                mask = bake_eroded_body_cull_mask(res["body_cull_regions"], png_path, width=128, height=128, erode_px=3)
                self.assertTrue(png_path.is_file())
                self.assertTrue(png_path.read_bytes().startswith(PNG_SIG))
                decoded = decode_png(png_path)
                self.assertEqual((decoded["width"], decoded["height"]), (128, 128))
                self.assertGreater(mask["raw_culled_px"], mask["eroded_culled_px"])
                self.assertGreater(mask["eroded_culled_px"], 0)
                self.assertEqual(mask["bitmask_32"], res["body_cull_bitmask_32"])
                self.assertTrue(mask["component_local_micro_ao"])
        self.assertEqual(len(seen_signatures), 8)

    def test_base_mesh_v10_to_v11_auto_migration_pure_python_and_cli(self) -> None:
        base_v0_v, base_v0_f = _make_closed_cylinder([(0.60, 0.12, 0.09), (0.75, 0.14, 0.10), (0.85, 0.15, 0.10), (0.95, 0.06, 0.06)], n_seg=10)
        base_v1_v, base_v1_f = _make_closed_cylinder([(0.60, 0.12, 0.09), (0.70, 0.136, 0.099), (0.76, 0.146, 0.102), (0.81, 0.153, 0.103), (0.86, 0.155, 0.103), (0.95, 0.06, 0.06)], n_seg=10)
        cage_v0, cage_f = _make_closed_cylinder([(0.52, 0.28, 0.24), (0.78, 0.30, 0.25), (1.04, 0.26, 0.22)], n_seg=10)
        garment_v, garment_f = _make_pleated_skirt(n_pleats=6, z_bot=0.66, z_top=0.84)
        garment_v = [(x * 1.28, y * 1.05, z) for x, y, z in garment_v]
        t0, t1, t2 = garment_f[0]
        anchor = _vadd(_vadd(_vmul(garment_v[t0], 0.3), _vmul(garment_v[t1], 0.4)), _vmul(garment_v[t2], 0.3))
        buckle_v, buckle_f = _make_rigid_buckle(_vadd(anchor, (0.008, 0.0, 0.0)))

        def weights_for(verts: list[tuple[float, float, float]]) -> list[dict[str, float]]:
            return [{"upperChest": 0.6, "chest": 0.4} if v[2] >= 0.78 else {"chest": 0.5, "spine": 0.5} for v in verts]

        base_v0 = {"base_version": "1.0.0", "vertices": base_v0_v, "faces": base_v0_f, "cage_vertices": cage_v0, "cage_faces": cage_f, "skin_weights": weights_for(base_v0_v)}
        base_v1 = {"base_version": "1.1.0", "vertices": base_v1_v, "faces": base_v1_f, "skin_weights": weights_for(base_v1_v)}
        cull_regions = ["chest_upper", "chest_lower", "back_upper", "back_lower"]
        orig_mask = bake_eroded_body_cull_mask(cull_regions, width=128, height=128, erode_px=3)
        garment = {
            "garment_id": "tunic_v1", "vertices": garment_v, "faces": garment_f,
            "body_cull_regions": cull_regions, "body_cull_bitmask_32": orig_mask["bitmask_32"], "erode_px": 3,
            "rigid_hardware": [{"id": "shoulder_clasp", "vertices": buckle_v, "faces": buckle_f, "anchor_triangle_index": 0, "barycentric_uvw": [0.3, 0.4, 0.3], "single_bone": "upperChest"}],
        }
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rep = migrate_garment_to_base_version(garment, base_v0, base_v1, target_clearance_mm=1.5, out_dir=root / "direct")
            self.assertTrue(rep["valid"], msg=str(rep["errors"]))
            self.assertGreater(rep["base_v1_topology"]["faces"], rep["base_v0_topology"]["faces"])
            self.assertLessEqual(rep["max_pleat_drift_deg"], PLEAT_MAX_DIHEDRAL_DEG)
            self.assertLessEqual(rep["max_rigid_stretch_pct"], RIGID_MAX_STRETCH_PCT)
            self.assertLessEqual(rep["max_rigid_dihedral_drift_deg"], RIGID_MAX_DIHEDRAL_DEG)
            self.assertGreaterEqual(rep["min_clearance_mm"], 1.5)
            self.assertLessEqual(rep["max_skin_influences"], 4)
            self.assertLess(rep["skin_weight_norm_error"], 1e-4)
            self.assertTrue(rep["uv_cull_mask_preserved"])

            g_json, b0_json, b1_json = root / "g.json", root / "b0.json", root / "b1.json"
            g_json.write_text(json.dumps(garment), encoding="utf-8")
            b0_json.write_text(json.dumps(base_v0), encoding="utf-8")
            b1_json.write_text(json.dumps(base_v1), encoding="utf-8")
            rc = migrate_cli_main(["migrate", "--garment", str(g_json), "--base-v0", str(b0_json), "--base-v1", str(b1_json), "--out-dir", str(root / "cli_out")])
            self.assertEqual(rc, 0)
            self.assertTrue((root / "cli_out" / "migration_report.json").is_file())

    def test_lazy_native_fallbacks_empty_mesh_guard_and_submm_bvh_hygiene(self) -> None:
        self.assertNotIn("igl", sys.modules)
        self.assertNotIn("pymeshlab", sys.modules)
        self.assertNotIn("xatlas", sys.modules)
        with self.assertRaises(ValueError):
            require_non_empty_mesh([], [(0, 1, 2)], "empty_hair")
        with self.assertRaises(ValueError):
            compute_mesh_bounds_mm([], "empty_garment")
        with self.assertRaises(ValueError):
            inflate_lod_clearance([], [], "lod1")
        with self.assertRaises(ValueError):
            transfer_skin_weights_barycentric([], [(0.0, 0.0, 0.0)], [(0, 0, 0)], [{"hips": 1.0}])
        with self.assertRaises(ValueError):
            measure_submm_clearance_mm([], [(0.0, 0.0, 0.0), (0.001, 0.0, 0.0), (0.0, 0.001, 0.0)], [(0, 1, 2)])
        self.assertTrue(check_nonempty_glb_geometry({"meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}], "accessors": [{"count": 0}]}))

        eyelet_v = [(0.0, 0.0, 0.0), (0.0002, 0.0, 0.0), (0.0, 0.0002, 0.0)]
        eyelet_f = [(0, 1, 2)]
        with mock.patch.dict(sys.modules, {"igl": None, "pymeshlab": None, "xatlas": None}):
            clr = measure_submm_clearance_mm([(0.00005, 0.00005, 0.0006)], eyelet_v, eyelet_f, min_clearance_mm=0.5)
            self.assertEqual(clr["backend"], "stdlib_mm_bvh")
            self.assertTrue(clr["passes"])
            self.assertAlmostEqual(clr["min_clearance_mm"], 0.6, places=4)
            uv_res = unwrap_garment_uvs(eyelet_v, eyelet_f)
            self.assertEqual(uv_res["backend"], "stdlib_lscm_fallback")
            self.assertEqual(len(uv_res["uvs"]), 3)
        self.assertEqual(set(probe_optional_native_libs().keys()), {"igl", "pymeshlab", "xatlas"})


@unittest.skipUnless(resolve_blender_binary(), "Blender not found")
class ModularGarmentLiveBlenderTests(unittest.TestCase):
    def test_live_blender_v10_to_v11_migration_and_ci_drape(self) -> None:
        blender_bin = resolve_blender_binary()
        assert blender_bin is not None
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            v10_dir, v11_dir, mig_dir = root / "v10", root / "v11", root / "migrated"
            res10 = build_canonical_base(v10_dir, archetype="stylized_anime_vrm", base_version="1.0.0", bump_shoulder_loops=False)
            res11 = build_canonical_base(v11_dir, archetype="stylized_anime_vrm", base_version="1.1.0", bump_shoulder_loops=True)
            blend10 = v10_dir / res10["artifacts"]["blend"]
            blend11 = v11_dir / res11["artifacts"]["blend"]

            garment_v, garment_f = _make_pleated_skirt(n_pleats=6, z_bot=0.96, z_top=1.06)
            n_ring = 12
            garment_v = [
                ((0.128 + 0.008 * (idx // n_ring) + (0.004 if (idx % n_ring) % 2 == 0 else -0.004)) * math.cos(2.0 * math.pi * (idx % n_ring) / n_ring),
                 (0.128 + 0.008 * (idx // n_ring) + (0.004 if (idx % n_ring) % 2 == 0 else -0.004)) * math.sin(2.0 * math.pi * (idx % n_ring) / n_ring) - 0.003,
                 v[2])
                for idx, v in enumerate(garment_v)
            ]
            t0, t1, t2 = garment_f[0]
            anchor = _vadd(_vadd(_vmul(garment_v[t0], 0.3), _vmul(garment_v[t1], 0.4)), _vmul(garment_v[t2], 0.3))
            buckle_v, buckle_f = _make_rigid_buckle(_vadd(anchor, (0.01, 0.0, 0.0)))
            garment = {
                "garment_id": "blender_tunic_v1", "vertices": garment_v, "faces": garment_f,
                "body_cull_regions": ["chest_upper", "chest_lower", "abdomen"], "erode_px": 3,
                "rigid_hardware": [{"id": "chest_buckle", "vertices": buckle_v, "faces": buckle_f, "anchor_triangle_index": 0, "barycentric_uvw": [0.3, 0.4, 0.3], "single_bone": "chest"}],
            }
            rep = migrate_garment_between_blends(garment, blend10, blend11, out_dir=mig_dir, target_clearance_mm=1.5)
            self.assertTrue(rep["valid"], msg=str(rep))
            self.assertEqual(rep["base_v1_topology"]["faces"], rep["base_v0_topology"]["faces"] + 32)
            self.assertGreaterEqual(rep["min_clearance_mm"], 1.5)
            self.assertLessEqual(rep["max_rigid_stretch_pct"], RIGID_MAX_STRETCH_PCT)
            self.assertLessEqual(rep["max_skin_influences"], 4)

            repo_root = Path(__file__).resolve().parents[1]
            probe = "\n".join([
                "import bpy, json, sys",
                f"sys.path.insert(0, {str(repo_root)!r})",
                "from scripts.modular_garment_worker import drape_garment_in_blender",
                "bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])",
                "data = json.loads(open(sys.argv[-2], encoding='utf-8').read())",
                "mesh = bpy.data.meshes.new('MigratedTunic')",
                "mesh.from_pydata(data['vertices'], [], data['faces'])",
                "mesh.update()",
                "obj = bpy.data.objects.new('MigratedTunic', mesh)",
                "bpy.context.collection.objects.link(obj)",
                "res = drape_garment_in_blender('MigratedTunic', 'BaseBody_stylized_anime_vrm', rim_solidify_mm=2.0, lod_level='lod1')",
                "print('DRAPE_JSON:' + json.dumps(res, sort_keys=True))",
            ])
            proc = subprocess.run([str(blender_bin), "--background", "--factory-startup", "--python-exit-code", "1", "--python-expr", probe, "--", str(mig_dir / "migrated_garment.json"), str(blend11)], capture_output=True, text=True, check=True)
            drape_res = json.loads(next(ln for ln in proc.stdout.splitlines() if ln.startswith("DRAPE_JSON:")).split("DRAPE_JSON:", 1)[1])
            self.assertEqual(drape_res["backend"], "blender_builtin_shrinkwrap_cloth")
            self.assertEqual(drape_res["rim_solidify_mm"], 2.0)
            self.assertGreater(drape_res["rim_vertex_count"], 0)
            self.assertGreater(drape_res["evaluated_faces"], len(garment_f))


if __name__ == "__main__":
    unittest.main()
