from __future__ import annotations

import copy
import math
import tempfile
import unittest
from pathlib import Path

from scripts.modular_hair_worker import (
    CUT_VARIANTS,
    HAIR_SLOTS,
    SCALP_ZONES,
    apply_hat_cavity_sdf_crush,
    assign_scalp_zones,
    build_cut_variant_indices,
    build_hair_spring_metadata,
    compute_side_volume_preservation,
    get_archetype_hair_profile,
    load_neck_seam_contract,
    make_hat_cavity_sdf,
    package_hair_slots,
    validate_neck_seam_parity,
    validate_rectified_strip_uvs,
)
from scripts.outline_and_material_baker import (
    OUTLINE_CHANNEL_TEXCOORD2,
    OUTLINE_CHANNEL_VRM,
    SKINNED_SEAM_MIN_DOT,
    VRM_SEAM_MIN_DOT,
    bake_vrm_smooth_normals,
    decode_skinned_outline_normal,
    derive_mtoon_palette_oklch,
    encode_texcoord2_octahedral_outlines,
    generate_face_sdf_map,
    oct_decode,
    oct_encode,
    oklch_to_srgb,
    skin_normal_and_tangent,
    srgb_to_oklch,
)
from scripts.visual_pipeline import decode_png


def _dot3(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _make_sphere_mesh(radius: float, rings: int = 8, segs: int = 16) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]]]:
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    for r in range(rings + 1):
        phi = math.pi * (r / rings)
        y = radius * math.cos(phi)
        rad_xz = radius * math.sin(phi)
        for s in range(segs):
            theta = 2.0 * math.pi * (s / segs)
            verts.append((rad_xz * math.sin(theta), y, rad_xz * math.cos(theta)))
    for r in range(rings):
        for s in range(segs):
            ns = (s + 1) % segs
            i0, i1 = r * segs + s, r * segs + ns
            i2, i3 = (r + 1) * segs + s, (r + 1) * segs + ns
            faces.append((i0, i2, i1))
            faces.append((i1, i2, i3))
    return verts, faces


def _make_synthetic_six_slot_hair() -> tuple[dict[str, dict[str, object]], list[tuple[float, float, float]]]:
    cap_v, cap_f = _make_sphere_mesh(0.102, rings=6, segs=12)
    crown_v, crown_f = _make_sphere_mesh(0.125, rings=8, segs=16)
    bangs_v = [(-0.04 + 0.02 * i, 0.075 - 0.025 * j, 0.118) for i in range(5) for j in range(4)]
    sides_v = [
        (side * (0.118 + 0.004 * j), 0.045 - 0.025 * j, -0.02 + 0.025 * k)
        for side in (-1.0, 1.0)
        for j in range(4)
        for k in range(3)
    ]
    back_v = [(-0.06 + 0.03 * i, 0.06 - 0.03 * j, -0.122) for i in range(5) for j in range(4)]
    tail_v = [(-0.02 + 0.02 * i, -0.06 - 0.035 * j, -0.115 - 0.01 * j) for i in range(3) for j in range(4)]
    valid_strip = [[(0.25 + 0.02 * (k % 2), k / 4.0) for k in range(5)]]
    quad_f = [(0, 1, 2)]
    slots: dict[str, dict[str, object]] = {
        "hair_base_cap": {"vertices": cap_v, "faces": cap_f, "strands_uv": valid_strip},
        "hair_crown": {"vertices": crown_v, "faces": crown_f, "strands_uv": valid_strip},
        "hair_bangs": {"vertices": bangs_v, "faces": quad_f, "strands_uv": valid_strip},
        "hair_sides": {"vertices": sides_v, "faces": quad_f, "strands_uv": valid_strip},
        "hair_back": {"vertices": back_v, "faces": quad_f, "strands_uv": valid_strip},
        "hair_tail": {"vertices": tail_v, "faces": quad_f, "strands_uv": valid_strip},
    }
    all_verts = cap_v + crown_v + bangs_v + sides_v + back_v + tail_v
    return slots, all_verts


def _build_split_mirrored_cube() -> tuple[
    list[tuple[float, float, float]],
    list[tuple[int, int, int]],
    list[tuple[float, float, float]],
    list[tuple[float, float, float, float]],
]:
    face_specs = (
        ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), ((-1, -1, 1), (0, -1, 1), (0, 1, 1), (-1, 1, 1)), -1.0),
        ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), ((0, -1, 1), (1, -1, 1), (1, 1, 1), (0, 1, 1)), 1.0),
        ((0.0, 0.0, -1.0), (-1.0, 0.0, 0.0), ((1, -1, -1), (0, -1, -1), (0, 1, -1), (1, 1, -1)), 1.0),
        ((0.0, 0.0, -1.0), (-1.0, 0.0, 0.0), ((0, -1, -1), (-1, -1, -1), (-1, 1, -1), (0, 1, -1)), -1.0),
        ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), ((1, -1, 1), (1, -1, -1), (1, 1, -1), (1, 1, 1)), 1.0),
        ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), ((-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)), -1.0),
        ((0.0, 1.0, 0.0), (1.0, 0.0, 0.0), ((-1, 1, 1), (0, 1, 1), (0, 1, -1), (-1, 1, -1)), -1.0),
        ((0.0, 1.0, 0.0), (1.0, 0.0, 0.0), ((0, 1, 1), (1, 1, 1), (1, 1, -1), (0, 1, -1)), 1.0),
        ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), ((-1, -1, -1), (0, -1, -1), (0, -1, 1), (-1, -1, 1)), -1.0),
        ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), ((0, -1, -1), (1, -1, -1), (1, -1, 1), (0, -1, 1)), 1.0),
    )
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []
    normals: list[tuple[float, float, float]] = []
    tangents: list[tuple[float, float, float, float]] = []
    for n, t, quad, tw in face_specs:
        base = len(verts)
        for p in quad:
            verts.append((float(p[0]), float(p[1]), float(p[2])))
            normals.append(n)
            tangents.append((t[0], t[1], t[2], tw))
        faces.append((base, base + 1, base + 2))
        faces.append((base, base + 2, base + 3))
    return verts, faces, normals, tangents


class TestModularHairWorker(unittest.TestCase):
    def test_both_archetypes_and_six_slot_packaging(self) -> None:
        stylized = get_archetype_hair_profile("stylized_anime_vrm")
        self.assertEqual(stylized["geometry_mode"], "opaque_ribbon_tubes")
        self.assertTrue(stylized["bang_stencil_enabled"])
        stencil_refs = [(p["name"], p["stencil_ref"]) for p in stylized["stencil_passes"][:3]]
        self.assertEqual(stencil_refs, [("Face", 1), ("BrowsLashesIris", 2), ("FrontBangs", 3)])

        realistic = get_archetype_hair_profile("realistic_mhr")
        self.assertEqual(realistic["geometry_mode"], "anyhair_3lod_cards")
        self.assertEqual(realistic["anyhair_lod_cards"], 3)
        self.assertTrue(realistic["alpha_pipeline"]["depth_prepass"])
        self.assertTrue(realistic["alpha_pipeline"]["msaa_alpha_to_coverage"])
        self.assertTrue(realistic["alpha_pipeline"]["blue_noise_dither_taa"])

        slots, _ = _make_synthetic_six_slot_hair()
        spring_bones = [
            "head",
            "hair_bangs_L_01",
            "hair_bangs_L_02",
            "hair_bangs_L_Tip",
            "hair_tail_01",
            "hair_tail_02",
            "hair_tail_03",
            "hair_tail_Tip",
        ]
        pkg = package_hair_slots(slots, archetype="stylized_anime_vrm", spring_bones=spring_bones)
        self.assertTrue(pkg["valid"], pkg["errors"])
        self.assertEqual(pkg["slot_count"], len(HAIR_SLOTS))
        self.assertEqual(pkg["anchor_bone"], "head")
        self.assertEqual(pkg["anchor_xyz_m"], [0.0, 0.0, 0.0])
        self.assertEqual(pkg["spring_metadata"]["chain_count"], 2)
        self.assertGreaterEqual(len(pkg["spring_metadata"]["collider_groups"]), 5)

    def test_rectified_strip_uv_validation_and_scalp_cut_variants(self) -> None:
        good = [[(0.10, 0.0), (0.12, 0.35), (0.11, 0.72), (0.12, 1.0)]]
        self.assertTrue(validate_rectified_strip_uvs(good)["valid"])
        bad_non_mono = [[(0.10, 0.0), (0.10, 0.65), (0.10, 0.45), (0.10, 1.0)]]
        self.assertFalse(validate_rectified_strip_uvs(bad_non_mono)["valid"])
        bad_inverted = [[(0.10, 1.0), (0.10, 0.5), (0.10, 0.0)]]
        self.assertFalse(validate_rectified_strip_uvs(bad_inverted)["valid"])

        verts, faces = _make_sphere_mesh(0.12, rings=10, segs=20)
        zones = assign_scalp_zones(verts)
        self.assertEqual(set(zones), set(SCALP_ZONES))
        variants = build_cut_variant_indices(verts, faces, zones)
        self.assertEqual(tuple(variants.keys()), CUT_VARIANTS)
        self.assertGreater(len(variants["full"]), len(variants["crown_cut"]))
        self.assertGreater(len(variants["crown_cut"]), len(variants["low_cap"]))

    def test_spring_bone_caps_and_end_leak_rejection(self) -> None:
        over_chains: list[str] = []
        for idx in range(17):
            over_chains.extend([f"hair_c{idx:02d}_01", f"hair_c{idx:02d}_Tip"])
        res_chains = build_hair_spring_metadata(over_chains)
        self.assertFalse(res_chains["valid"])

        over_joints: list[str] = []
        for idx in range(10):
            over_joints.extend([f"hair_j{idx:02d}_{seg:02d}" for seg in range(1, 7)] + [f"hair_j{idx:02d}_Tip"])
        res_joints = build_hair_spring_metadata(over_joints)
        self.assertFalse(res_joints["valid"])

        bad_end = build_hair_spring_metadata(["hair_side_01", "hair_side_end"])
        self.assertFalse(bad_end["valid"])

    def test_four_headgear_asymmetric_clipping_matrix(self) -> None:
        _, all_verts = _make_synthetic_six_slot_hair()
        headgear_matrix = {
            "tilted_beret_30deg": make_hat_cavity_sdf(
                (0.015, 0.035, 0.0), (0.0, 0.0, -30.0), (0.112, 0.095, 0.112), falloff_mm=10.0, rim_y_m=0.0
            ),
            "tight_beanie": make_hat_cavity_sdf(
                (0.0, 0.025, 0.0), (0.0, 0.0, 0.0), (0.106, 0.098, 0.108), falloff_mm=10.0, rim_y_m=0.0
            ),
            "deep_hood": make_hat_cavity_sdf(
                (0.0, 0.0, -0.01), (-15.0, 0.0, 0.0), (0.114, 0.118, 0.120), falloff_mm=12.0, rim_y_m=-0.04
            ),
            "full_helmet": make_hat_cavity_sdf(
                (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.110, 0.115, 0.115), falloff_mm=0.0, rim_y_m=-0.115
            ),
        }
        results: dict[str, dict[str, object]] = {}
        for name, sdf in headgear_matrix.items():
            res = apply_hat_cavity_sdf_crush(all_verts, sdf, inset_mm=2.5)
            results[name] = res
            self.assertEqual(res["outside_shell_count"], 0, f"{name} left vertices outside hat shell")
            self.assertGreater(res["crushed_count"], 0, f"{name} did not crush any hair vertices")

        beret_verts = results["tilted_beret_30deg"]["vertices"]
        right_preservation = compute_side_volume_preservation(
            all_verts,
            beret_verts,
            lambda p: p[0] < -0.02,
        )
        self.assertGreaterEqual(right_preservation, 0.85, f"Unoccluded right-side volume dropped to {right_preservation:.3f}")


class TestOutlineAndMaterialBaker(unittest.TestCase):
    def test_octahedral_roundtrip_all_octants(self) -> None:
        vectors = (
            (1.0, 0.0, 0.0),
            (-1.0, 0.0, 0.0),
            (0.0, 1.0, 0.0),
            (0.0, -1.0, 0.0),
            (0.0, 0.0, 1.0),
            (0.0, 0.0, -1.0),
            (0.57735, 0.57735, 0.57735),
            (-0.6, 0.0, -0.8),
            (0.3, -0.4, -0.866025),
            (-0.3, -0.4, 0.866025),
        )
        for v in vectors:
            mag = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
            unit = (v[0] / mag, v[1] / mag, v[2] / mag)
            rec = oct_decode(oct_encode(unit))
            self.assertGreaterEqual(_dot3(unit, rec), 0.999999)

    def test_mirrored_uv_and_skinned_outline_crack_free(self) -> None:
        verts, faces, normals, tangents = _build_split_mirrored_cube()
        encoded = encode_texcoord2_octahedral_outlines(verts, faces, normals, tangents)
        self.assertEqual(encoded["outline_channel"], OUTLINE_CHANNEL_TEXCOORD2)
        self.assertEqual(encoded["attribute"], "TEXCOORD_2")
        self.assertEqual(encoded["component_type"], "FLOAT32")
        self.assertFalse(encoded["uses_color_0"])

        twist_and_shear = (
            (0.0, -1.0, 0.012),
            (1.0, 0.015, 0.0),
            (0.0, 0.0, 1.0),
        )
        decoded_out: list[tuple[float, float, float]] = []
        for uv2, n, t in zip(encoded["texcoord2"], normals, tangents):
            sn, st = skin_normal_and_tangent(n, t, twist_and_shear)
            decoded_out.append(decode_skinned_outline_normal(uv2, sn, st))

        coincident_pairs = 0
        mirrored_pairs = 0
        min_pair_dot = 1.0
        for i in range(len(verts)):
            for j in range(i + 1, len(verts)):
                d2 = sum((verts[i][k] - verts[j][k]) ** 2 for k in range(3))
                if d2 <= 1e-12:
                    coincident_pairs += 1
                    if tangents[i][3] * tangents[j][3] < 0.0:
                        mirrored_pairs += 1
                    dot = _dot3(decoded_out[i], decoded_out[j])
                    min_pair_dot = min(min_pair_dot, dot)
                    self.assertGreaterEqual(dot, SKINNED_SEAM_MIN_DOT, f"Crack at seam pair ({i},{j}): dot={dot:.6f}")
        self.assertGreater(coincident_pairs, 20)
        self.assertGreater(mirrored_pairs, 10)
        self.assertGreaterEqual(min_pair_dot, SKINNED_SEAM_MIN_DOT)

        with tempfile.TemporaryDirectory() as tmp:
            mask_path = Path(tmp) / "outline_width_multiply.png"
            vrm = bake_vrm_smooth_normals(verts, faces, mask_size=64, out_mask_png=mask_path)
            self.assertTrue(vrm["valid"], vrm["errors"])
            self.assertEqual(vrm["outline_channel"], OUTLINE_CHANNEL_VRM)
            self.assertFalse(vrm["uses_color_0"])
            self.assertGreaterEqual(vrm["min_seam_dot"], VRM_SEAM_MIN_DOT)
            self.assertTrue(mask_path.exists())
            img = decode_png(mask_path)
            w = img["width"]
            eye_px = img["pixels"][int(0.38 * w) * w + int(0.36 * w)]
            nose_px = img["pixels"][int(0.48 * w) * w + int(0.50 * w)]
            lip_px = img["pixels"][int(0.72 * w) * w + int(0.50 * w)]
            outer_px = img["pixels"][2 * w + 2]
            self.assertEqual(eye_px[1], 0)
            self.assertEqual(nose_px[1], 0)
            self.assertEqual(lip_px[1], 0)
            self.assertEqual(outer_px[1], 255)

    def test_oklch_dual_materials_and_face_sdf_png(self) -> None:
        swatches = (
            (0.86, 0.72, 0.64),
            (0.22, 0.34, 0.78),
            (0.78, 0.24, 0.32),
            (0.25, 0.65, 0.42),
            (0.50, 0.50, 0.50),
        )
        for rgb in swatches:
            oklch = srgb_to_oklch(rgb)
            back = oklch_to_srgb(oklch)
            for a, b in zip(rgb, back):
                self.assertAlmostEqual(a, b, delta=1e-4)

        pal = derive_mtoon_palette_oklch((210, 155, 130))
        self.assertTrue(pal["delighted_range_ok"])
        lit_oklch = pal["oklch_dual_materials"]["mtoon_lit_oklch"]
        shade_oklch = pal["oklch_dual_materials"]["mtoon_shade_oklch"]
        self.assertAlmostEqual(shade_oklch[0], lit_oklch[0] * 0.68, delta=1e-4)
        self.assertGreater(shade_oklch[1], lit_oklch[1])
        self.assertLess(pal["outline_oklch"][0], shade_oklch[0])

        out_of_range = derive_mtoon_palette_oklch((255, 10, 10))
        self.assertFalse(out_of_range["delighted_range_ok"])

        with tempfile.TemporaryDirectory() as tmp:
            for sz in (64, 128):
                sdf_path = Path(tmp) / f"face_sdf_{sz}.png"
                sdf = generate_face_sdf_map(size=sz, out_path=sdf_path)
                self.assertTrue(sdf["valid"])
                self.assertTrue(sdf_path.exists())
                img = decode_png(sdf_path)
                self.assertEqual((img["width"], img["height"]), (sz, sz))
                self.assertLess(sdf["min_value"], 40)
                self.assertGreater(sdf["max_value"], 215)


class TestNeckSeamParity(unittest.TestCase):
    def test_five_point_neck_seam_parity_pass_and_faults(self) -> None:
        contract = load_neck_seam_contract()
        for archetype, expected_n in (("stylized_anime_vrm", 24), ("realistic_mhr", 32)):
            nominal = contract["archetypes"][archetype]["nominal_ring"]
            self.assertEqual(len(nominal), expected_n)
            ok = validate_neck_seam_parity(nominal, copy.deepcopy(nominal), archetype, uv_dilation_px=16)
            self.assertTrue(ok["valid"], ok["errors"])

        base_ring = contract["archetypes"]["stylized_anime_vrm"]["nominal_ring"]

        bad_count = validate_neck_seam_parity(base_ring[:-1], base_ring, "stylized_anime_vrm")
        self.assertFalse(bad_count["valid"])

        pos_gap = copy.deepcopy(base_ring)
        pos_gap[0]["xyz_m"][2] += 2e-5
        self.assertFalse(validate_neck_seam_parity(pos_gap, base_ring, "stylized_anime_vrm")["valid"])

        tilt_ring = copy.deepcopy(base_ring)
        ang = math.radians(2.0)
        tilt_ring[0]["normal_xyz"] = [math.sin(ang), 0.0, math.cos(ang)]
        self.assertFalse(validate_neck_seam_parity(tilt_ring, base_ring, "stylized_anime_vrm")["valid"])

        wt_ring = copy.deepcopy(base_ring)
        wt_ring[0]["weights"] = {"neck_01": 0.6501, "spine_03": 0.3499}
        self.assertFalse(validate_neck_seam_parity(wt_ring, base_ring, "stylized_anime_vrm")["valid"])

        self.assertFalse(validate_neck_seam_parity(base_ring, base_ring, "stylized_anime_vrm", uv_dilation_px=8)["valid"])


if __name__ == "__main__":
    unittest.main()
