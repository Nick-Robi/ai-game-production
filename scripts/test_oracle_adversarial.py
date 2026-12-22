#!/usr/bin/env python3
from __future__ import annotations

import copy
import math
from pathlib import Path
import sys
import unittest
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import grading_rubric as gr
from scripts.character_studio import adversarial_visual_oracles as avo
from scripts.character_studio import modular_rom_audit as mra
from scripts.character_studio.canonical_rig_preset import MODULAR_ROM_POSES_12
from scripts.modular_character_guards import MODULAR_GRADING_HARD_CAPS
from scripts.skeleton_canonical_56 import CANONICAL_64_SET


def _build_uv_sphere(
    center: tuple[float, float, float],
    radii: tuple[float, float, float],
    n_lon: int = 16,
    n_lat: int = 10,
) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]], list[tuple[float, float, float]]]:
    cx, cy, cz = center
    rx, ry, rz = radii
    verts: list[tuple[float, float, float]] = [(cx, cy, cz + rz)]
    norms: list[tuple[float, float, float]] = [(0.0, 0.0, 1.0)]
    for la in range(1, n_lat):
        phi = math.pi * la / n_lat
        sp, cp = math.sin(phi), math.cos(phi)
        for lo in range(n_lon):
            th = 2.0 * math.pi * lo / n_lon
            nx, ny, nz = sp * math.cos(th), sp * math.sin(th), cp
            verts.append((cx + rx * nx, cy + ry * ny, cz + rz * nz))
            n_mag = math.sqrt((nx / rx) ** 2 + (ny / ry) ** 2 + (nz / rz) ** 2)
            norms.append(((nx / rx) / n_mag, (ny / ry) / n_mag, (nz / rz) / n_mag))
    south_idx = len(verts)
    verts.append((cx, cy, cz - rz))
    norms.append((0.0, 0.0, -1.0))
    tris: list[tuple[int, int, int]] = []
    for lo in range(n_lon):
        lo_n = (lo + 1) % n_lon
        tris.append((0, 1 + lo, 1 + lo_n))
    for la in range(n_lat - 2):
        r0, r1 = 1 + la * n_lon, 1 + (la + 1) * n_lon
        for lo in range(n_lon):
            lo_n = (lo + 1) % n_lon
            tris.append((r0 + lo, r1 + lo, r1 + lo_n))
            tris.append((r0 + lo, r1 + lo_n, r0 + lo_n))
    last_r = 1 + (n_lat - 2) * n_lon
    for lo in range(n_lon):
        lo_n = (lo + 1) % n_lon
        tris.append((last_r + lo, south_idx, last_r + lo_n))
    return verts, tris, norms


def _append_box(
    verts: list[tuple[float, float, float]],
    tris: list[tuple[int, int, int]],
    lums: list[float],
    lo: tuple[float, float, float],
    hi: tuple[float, float, float],
    lum_vals: tuple[float, float],
) -> None:
    base = len(verts)
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    corners = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    verts.extend(corners)
    lums.extend([lum_vals[0], lum_vals[1], lum_vals[0], lum_vals[1], lum_vals[1], lum_vals[0], lum_vals[1], lum_vals[0]])
    quads = (
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7),
    )
    for a, b, c, d in quads:
        tris.append((base + a, base + b, base + c))
        tris.append((base + a, base + c, base + d))


def _build_humanoid_silhouette_mesh(*, flat_value: bool = False) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]], list[float]]:
    verts: list[tuple[float, float, float]] = []
    tris: list[tuple[int, int, int]] = []
    lums: list[float] = []
    head_l = (0.48, 0.50) if flat_value else (0.18, 0.80)
    chest_l = (0.48, 0.50) if flat_value else (0.24, 0.72)
    lower_l = (0.47, 0.51) if flat_value else (0.30, 0.36)
    parts = [
        ((-0.09, -0.09, 1.42), (0.09, 0.09, 1.64), head_l),
        ((-0.04, -0.04, 1.33), (0.04, 0.04, 1.42), head_l),
        ((-0.14, -0.09, 0.88), (0.14, 0.09, 1.33), chest_l),
        ((-0.44, -0.045, 0.86), (-0.18, 0.045, 1.24), lower_l),
        ((0.18, -0.045, 0.86), (0.44, 0.045, 1.24), lower_l),
        ((-0.13, -0.06, 0.00), (-0.04, 0.06, 0.86), lower_l),
        ((0.04, -0.06, 0.00), (0.13, 0.06, 0.86), lower_l),
    ]
    for lo, hi, lum_pair in parts:
        _append_box(verts, tris, lums, lo, hi, lum_pair)
    return verts, tris, lums


def _build_boxy_visual_hull_mesh() -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]], list[float]]:
    verts: list[tuple[float, float, float]] = []
    tris: list[tuple[int, int, int]] = []
    lums: list[float] = []
    _append_box(verts, tris, lums, (-0.28, -0.14, 0.0), (0.28, 0.14, 1.64), (0.35, 0.65))
    return verts, tris, lums


def _build_clean_lod_observations() -> dict[str, dict[str, dict[str, Any]]]:
    return {
        lod: {
            pose: {"camera_views": {"front": 0, "back": 0, "left": 0, "right": 0}, "min_signed_sdf_mm": 2.4}
            for pose in MODULAR_ROM_POSES_12
        }
        for lod in mra.LOD_LEVELS
    }


def _build_dynamic_120_frames(*, explode_skirt: bool = False) -> tuple[list[dict[str, Any]], list[tuple[int, int, float]]]:
    rest_r = 0.20
    base_ring = [(rest_r, 0.0, 0.60), (0.0, rest_r, 0.60), (-rest_r, 0.0, 0.60), (0.0, -rest_r, 0.60)]
    rest_edge_len = math.dist(base_ring[0], base_ring[1])
    spring_edges = [(0, 1, rest_edge_len), (1, 2, rest_edge_len), (2, 3, rest_edge_len), (3, 0, rest_edge_len)]
    frames: list[dict[str, Any]] = []
    for pname, count in mra.DYNAMIC_PROFILES:
        for t in range(count):
            phase = 2.0 * math.pi * 1.4 * (t / 60.0)
            sway = 0.012 * math.sin(phase)
            stretch = 1.0 + 0.025 * math.sin(phase)
            pts = [(x * stretch + sway, y * stretch, z) for x, y, z in base_ring]
            if explode_skirt and pname == "sprint_hard_stop" and t == 20:
                pts[0] = (pts[0][0] + 0.095, pts[0][1] + 0.045, pts[0][2] + 0.03)
            frames.append({"profile": pname, "vertices": pts, "magenta_pixels": 0})
    return frames, spring_edges


def _build_clean_baseline_fixture() -> dict[str, Any]:
    cheek_v, cheek_f, cheek_n = _build_uv_sphere((0.0, 0.0, 1.52), (0.10, 0.11, 0.12))
    hum_v, hum_f, hum_l = _build_humanoid_silhouette_mesh(flat_value=False)
    dyn_frames, spring_edges = _build_dynamic_120_frames(explode_skirt=False)
    return {
        "lod_observations": _build_clean_lod_observations(),
        "fit_audits": [
            {"garment_class": "fitted", "clearance_samples_mm": [2.2, 3.4, 4.1, 5.2], "body_cull_margin_mm": 4.0},
            {"garment_class": "tailored", "clearance_samples_mm": [4.2, 6.8, 9.5, 11.4], "body_cull_margin_mm": 5.5},
            {"garment_class": "loose", "clearance_samples_mm": [3.0, 8.0, 15.0], "body_cull_margin_mm": 6.0, "silhouette_volume_delta_pct": 3.8},
        ],
        "joint_volume_areas": {
            "squat_120": {"left_knee": 0.91, "right_knee": 0.90},
            "overhead_reach_150": {"left_shoulder": 1.07, "right_shoulder": 1.06},
            "forearm_pronation_90": {"left_forearm": 0.94, "right_forearm": 0.95},
        },
        "dynamic_frames": dyn_frames,
        "spring_edges": spring_edges,
        "surface_mesh": {"vertices": cheek_v, "faces": cheek_f, "vertex_normals": cheek_n},
        "turntable_views": avo.project_mesh_to_16_angle_turntable(hum_v, hum_f, hum_l, grid_res=36),
        "materials": {
            "skin": {"roughness": 0.46, "albedo_srgb": [214, 172, 148]},
            "cloth": {"roughness": 0.84, "albedo_srgb": [62, 74, 96]},
            "hair": {"roughness": 0.34, "albedo_srgb": [48, 42, 46]},
            "metal": {"roughness": 0.18, "albedo_srgb": [182, 186, 194]},
        },
        "naked_base_ao_delta": 0.009,
        "dressed_contact_darkening_pct": {"collar_neck": 27.0, "waist_hem": 31.5, "cuff_wrist_ankle": 21.0},
    }


def _evaluate_full_oracle_suite(fixture: dict[str, Any]) -> dict[str, Any]:
    rom = mra.evaluate_multi_lod_rom(
        fixture["lod_observations"],
        fit_audits=fixture["fit_audits"],
        joint_volume_areas=fixture["joint_volume_areas"],
    )
    dyn = mra.evaluate_dynamic_120_frames(fixture["dynamic_frames"], spring_edges=fixture["spring_edges"])
    surf = fixture["surface_mesh"]
    zebra = avo.audit_zebra_curvature_flow(
        surf["vertices"], surf["faces"], vertex_normals=surf.get("vertex_normals")
    )
    turntable = avo.audit_16_angle_turntable(fixture["turntable_views"])
    mat_ao = avo.audit_material_and_ao_hygiene(
        fixture["materials"],
        naked_base_ao_delta=fixture["naked_base_ao_delta"],
        dressed_contact_darkening_pct=fixture["dressed_contact_darkening_pct"],
    )
    sub = {"rom": rom, "dynamic": dyn, "zebra": zebra, "turntable": turntable, "material_ao": mat_ao}
    failed = [name for name, res in sub.items() if res["status"] != "PASS"]
    defects = sorted({d for res in sub.values() for d in res.get("hard_cap_defects", [])})
    return {"status": "FAIL" if failed else "PASS", "failed_oracles": failed, "hard_cap_defects": defects, "results": sub}


def _count_nonmanifold_edges(faces: list[tuple[int, int, int]]) -> int:
    counts: dict[tuple[int, int], int] = {}
    for a, b, c in faces:
        for u, v in ((a, b), (b, c), (c, a)):
            k = (u, v) if u < v else (v, u)
            counts[k] = counts.get(k, 0) + 1
    return sum(1 for n in counts.values() if n != 2)


class AdversarialOracleMutationSuiteTests(unittest.TestCase):
    def test_clean_baseline_passes_all_oracles(self) -> None:
        res = _evaluate_full_oracle_suite(_build_clean_baseline_fixture())
        self.assertEqual(res["status"], "PASS", res)
        self.assertEqual(res["failed_oracles"], [])
        self.assertEqual(res["hard_cap_defects"], [])

    def test_six_of_six_red_team_sabotaged_fixtures_hard_rejected(self) -> None:
        base = _build_clean_baseline_fixture()

        box_v, box_f, box_l = _build_boxy_visual_hull_mesh()
        sab_boxy = copy.deepcopy(base)
        sab_boxy["surface_mesh"] = {"vertices": box_v, "faces": box_f}
        sab_boxy["turntable_views"] = avo.project_mesh_to_16_angle_turntable(box_v, box_f, box_l, grid_res=36)

        sab_marshmallow = copy.deepcopy(base)
        sab_marshmallow["fit_audits"][1]["clearance_samples_mm"] = [21.5, 23.0, 24.4, 25.2]

        sab_wobbly = copy.deepcopy(base)
        wv, wf, wn = _build_uv_sphere((0.0, 0.0, 1.52), (0.10, 0.11, 0.12))
        self.assertEqual(_count_nonmanifold_edges(wf), 0)
        perturbed_normals = [
            avo._vunit((n[0] + (0.36 if i % 2 == 0 else -0.36), n[1], n[2] + (0.28 if i % 3 == 0 else -0.28)))
            for i, n in enumerate(wn)
        ]
        sab_wobbly["surface_mesh"] = {"vertices": wv, "faces": wf, "vertex_normals": perturbed_normals}

        sab_spring = copy.deepcopy(base)
        sab_spring["dynamic_frames"], sab_spring["spring_edges"] = _build_dynamic_120_frames(explode_skirt=True)

        sab_plastic = copy.deepcopy(base)
        for mat_name, r_val in (("skin", 0.48), ("cloth", 0.52), ("hair", 0.50), ("metal", 0.46)):
            sab_plastic["materials"][mat_name]["roughness"] = r_val
            for ch in sab_plastic["materials"][mat_name]["albedo_srgb"]:
                self.assertTrue(30 <= ch <= 240)

        sab_flat = copy.deepcopy(base)
        fv, ff, fl = _build_humanoid_silhouette_mesh(flat_value=True)
        for lum in fl:
            self.assertTrue(30 <= round(lum * 255) <= 240)
        sab_flat["turntable_views"] = avo.project_mesh_to_16_angle_turntable(fv, ff, fl, grid_res=36)

        sabotaged_cases: tuple[tuple[str, dict[str, Any], str, str], ...] = (
            ("boxy_visual_hull", sab_boxy, "turntable", "silhouette_mismatch"),
            ("marshmallow_25mm_jacket", sab_marshmallow, "rom", "marshmallow_fit_violation"),
            ("wobbly_cheek_normals", sab_wobbly, "zebra", "inverted_or_broken_normals"),
            ("exploding_spring_skirt", sab_spring, "dynamic", "broken_skin_weights"),
            ("uniform_plastic_roughness", sab_plastic, "material_ao", "improper_texture_mapping"),
            ("flat_value_hierarchy", sab_flat, "turntable", "silhouette_mismatch"),
        )
        caught = 0
        for name, fixture, expected_oracle, expected_defect in sabotaged_cases:
            with self.subTest(sabotage=name):
                report = _evaluate_full_oracle_suite(fixture)
                self.assertEqual(report["status"], "FAIL", f"{name} falsely passed!")
                self.assertIn(expected_oracle, report["failed_oracles"])
                self.assertIn(expected_defect, report["hard_cap_defects"])
                if name == "boxy_visual_hull":
                    self.assertIn("zebra", report["failed_oracles"])
                caught += 1
        self.assertEqual(caught, 6)

    def test_deform_only_vertex_group_filter_avoids_non_deform_crash(self) -> None:
        vgroups = ["hips", "rim_solidify", "spine", "pin_collar", "leftUpperArm", "cull_chest_upper", "seam_hem"]
        filtered = mra.filter_deform_vertex_groups(vgroups, CANONICAL_64_SET)
        self.assertEqual(filtered["deform_groups"], ["hips", "spine", "leftUpperArm"])
        self.assertEqual(filtered["deform_indices"], [0, 2, 4])
        self.assertEqual(filtered["excluded_groups"], ["rim_solidify", "pin_collar", "cull_chest_upper", "seam_hem"])
        self.assertEqual(filtered["index_to_bone"], {0: "hips", 2: "spine", 4: "leftUpperArm"})

    def test_multi_lod_magenta_sdf_joint_volume_and_cull_margin_guards(self) -> None:
        lods = _build_clean_lod_observations()
        lods["lod3"]["squat_120"]["camera_views"]["back"] = [(120, 120, 120), (255, 0, 255), (252, 3, 250)]
        res_mag = mra.evaluate_multi_lod_rom(lods)
        self.assertEqual(res_mag["status"], "FAIL")
        self.assertEqual(res_mag["total_magenta_pixels"], 2)
        self.assertIn("garment_poke_through_in_rom", res_mag["hard_cap_defects"])

        lods_sdf = _build_clean_lod_observations()
        lods_sdf["lod2"]["high_kick_110"]["min_signed_sdf_mm"] = -1.9
        res_sdf = mra.evaluate_multi_lod_rom(lods_sdf)
        self.assertEqual(res_sdf["status"], "FAIL")
        self.assertIn("garment_poke_through_in_rom", res_sdf["hard_cap_defects"])

        res_cull = mra.audit_fit_envelope("fitted", [2.5, 4.0], body_cull_margin_mm=9.5)
        self.assertEqual(res_cull["status"], "FAIL")
        self.assertIn("marshmallow_fit_violation", res_cull["hard_cap_defects"])

        res_loose = mra.audit_fit_envelope("loose", [3.0, 7.0], silhouette_volume_delta_pct=11.2)
        self.assertEqual(res_loose["status"], "FAIL")
        self.assertIn("marshmallow_fit_violation", res_loose["hard_cap_defects"])

        res_collapse = mra.audit_joint_volume({"squat_120": {"left_knee": 0.78}})
        self.assertEqual(res_collapse["status"], "FAIL")
        res_bulge = mra.audit_joint_volume({"overhead_reach_150": {"left_shoulder": 1.19}})
        self.assertEqual(res_bulge["status"], "FAIL")

    def test_swapped_vlm_protocol_rejects_same_family_and_position_bias(self) -> None:
        strips_a = {k: f"renders/a_{k}.png" for k in avo.REQUIRED_VLM_STRIPS}
        strips_b = {k: f"renders/b_{k}.png" for k in avo.REQUIRED_VLM_STRIPS}
        same_pkt = avo.build_swapped_vlm_grading_packet(
            strips_a, strips_b, generator_model="gemini-4-neon", judge_model="gemini-4-carbon", packet_id="pkt-1"
        )
        self.assertEqual(same_pkt["status"], "FAIL")

        ok_pkt = avo.build_swapped_vlm_grading_packet(
            strips_a, strips_b, generator_model="gemini-4-neon", judge_model="claude-opus-5-5", packet_id="pkt-2"
        )
        self.assertEqual(ok_pkt["status"], "PASS")
        self.assertEqual(ok_pkt["trials"][0]["order"], ("A", "B"))
        self.assertEqual(ok_pkt["trials"][1]["order"], ("B", "A"))

        votes = [
            {"judge_model": "gemini-4-carbon", "ab_winner": "LEFT", "ba_winner": "RIGHT"},
            {"judge_model": "claude-opus-5-5", "ab_winner": "LEFT", "ba_winner": "LEFT"},
            {"judge_model": "gpt-6.2-astra", "ab_winner": "LEFT", "ba_winner": "RIGHT"},
        ]
        agg = avo.aggregate_swapped_vlm_votes(votes, generator_model="gemini-4-neon")
        self.assertEqual(agg["status"], "PASS")
        self.assertEqual(agg["same_family_rejected"], 1)
        self.assertEqual(agg["position_biased_discarded"], 1)
        self.assertEqual(agg["consistent_votes"], 1)
        self.assertEqual(agg["winner"], "A")

        only_biased = avo.aggregate_swapped_vlm_votes(
            [{"judge_model": "claude-opus-5-5", "ab_winner": "LEFT", "ba_winner": "LEFT"}],
            generator_model="gemini-4-neon",
        )
        self.assertEqual(only_biased["status"], "FAIL")
        self.assertEqual(only_biased["consistent_votes"], 0)

    def test_grading_rubric_enforces_all_modular_hard_caps(self) -> None:
        for flag, expected_cap in MODULAR_GRADING_HARD_CAPS.items():
            with self.subTest(flag=flag, cap=expected_cap):
                self.assertIn(flag, gr.HARD_CAP_DEFECTS)
                self.assertEqual(gr.HARD_CAP_DEFECTS[flag], expected_cap)
                report = {
                    "schema_version": "1.0.0",
                    "grading_id": f"grade-{flag}",
                    "domain": "stylized_3d_character",
                    "artifact_paths": ["game/assets/characters/hero/hero.glb"],
                    "author_role": "character_artist",
                    "reviewer_role": "qa_lead",
                    "author_model": "gemini-4-neon",
                    "reviewer_model": "claude-opus-5-5",
                    "raw_score": 9.5,
                    "previous_score": None,
                    "evidence": [
                        {"type": "oracle", "ref": "modular_rom_audit.py -> FAIL", "verified": True},
                        {"type": "render", "ref": "renders/turntable_16.png", "verified": True},
                    ],
                    "defect_flags": [flag],
                    "defects": [],
                    "gaps_to_10": [f"Resolve {flag} across all modular LODs and poses."],
                    "market_benchmark_parity_proof": "",
                    "rationale": (
                        f"Modular character audit flagged {flag} during adversarial verification, "
                        "preventing commercial hero parity."
                    ),
                }
                res = gr.evaluate_grading_report(report)
                self.assertTrue(res["valid"], res["errors"])
                self.assertEqual(res["final_score"], expected_cap)
                self.assertEqual(res["verdict"], "FAIL")
                self.assertEqual(res["action"], "DISCARD")


if __name__ == "__main__":
    unittest.main()
