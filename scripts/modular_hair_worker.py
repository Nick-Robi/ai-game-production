from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from scripts.skeleton_canonical_56 import classify_spring_bones

HAIR_SLOTS: tuple[str, ...] = ("hair_base_cap", "hair_crown", "hair_bangs", "hair_sides", "hair_back", "hair_tail")
HAIR_SLOT_SET: frozenset[str] = frozenset(HAIR_SLOTS)
SCALP_ZONES: tuple[str, ...] = ("zone_crown_L", "zone_crown_R", "zone_top", "zone_occiput_back", "zone_temples")
CUT_VARIANTS: tuple[str, ...] = ("full", "crown_cut", "low_cap")

DEFAULT_CUT_HIDDEN_ZONES: dict[str, frozenset[str]] = {
    "full": frozenset(),
    "crown_cut": frozenset({"zone_top", "zone_crown_L", "zone_crown_R"}),
    "low_cap": frozenset({"zone_top", "zone_crown_L", "zone_crown_R", "zone_occiput_back"}),
}

ARCHETYPE_HAIR_PROFILES: dict[str, dict[str, Any]] = {
    "stylized_anime_vrm": {
        "archetype": "stylized_anime_vrm", "geometry_mode": "opaque_ribbon_tubes", "shader_profile": "mtoon_stylized",
        "bang_stencil_enabled": True, "anyhair_lod_cards": None, "alpha_pipeline": None, "neck_seam_vertex_count": 24,
        "stencil_passes": (
            {"pass_index": 1, "name": "Face", "stencil_ref": 1, "op": "replace", "write_mask": 255},
            {"pass_index": 2, "name": "BrowsLashesIris", "stencil_ref": 2, "op": "replace", "write_mask": 255},
            {"pass_index": 3, "name": "FrontBangs", "stencil_ref": 3, "compare_ref": 2, "eye_reveal_alpha": 0.35},
            {"pass_index": 4, "name": "HairVolumeAndOutline", "stencil_ref": 0, "cull_mode": "back"},
        ),
    },
    "realistic_mhr": {
        "archetype": "realistic_mhr", "geometry_mode": "anyhair_3lod_cards", "shader_profile": "pbr_realistic",
        "bang_stencil_enabled": False, "stencil_passes": (), "anyhair_lod_cards": 3, "neck_seam_vertex_count": 32,
        "alpha_pipeline": {"depth_prepass": True, "msaa_alpha_to_coverage": True, "blue_noise_dither_taa": True},
        "lod_card_budgets": {"lod0_max_tris": 18000, "lod1_max_tris": 9000, "lod2_max_tris": 3500},
    },
}

CANONICAL_BODY_COLLIDERS: tuple[dict[str, Any], ...] = (
    {"id": "head_sphere", "bone": "head", "shape": "sphere", "offset_m": [0.0, 0.04, 0.0], "radius_m": 0.095},
    {"id": "neck_capsule", "bone": "neck", "shape": "capsule", "offset_m": [0.0, 0.0, 0.0], "tail_m": [0.0, 0.075, 0.0], "radius_m": 0.052},
    {"id": "upper_chest_capsule", "bone": "upperChest", "shape": "capsule", "offset_m": [-0.075, 0.03, 0.0], "tail_m": [0.075, 0.03, 0.0], "radius_m": 0.105},
    {"id": "left_shoulder_capsule", "bone": "leftShoulder", "shape": "capsule", "offset_m": [0.0, 0.0, 0.0], "tail_m": [0.09, -0.015, 0.0], "radius_m": 0.055},
    {"id": "right_shoulder_capsule", "bone": "rightShoulder", "shape": "capsule", "offset_m": [0.0, 0.0, 0.0], "tail_m": [-0.09, -0.015, 0.0], "radius_m": 0.055},
    {"id": "left_upper_arm_capsule", "bone": "leftUpperArm", "shape": "capsule", "offset_m": [0.0, 0.0, 0.0], "tail_m": [0.22, 0.0, 0.0], "radius_m": 0.048},
    {"id": "right_upper_arm_capsule", "bone": "rightUpperArm", "shape": "capsule", "offset_m": [0.0, 0.0, 0.0], "tail_m": [-0.22, 0.0, 0.0], "radius_m": 0.048},
)

_NECK_SEAM_CONTRACT_PATH = Path(__file__).resolve().parent.parent / ".agents" / "skills" / "character-artist" / "resources" / "neck_seam_v1.json"
_NECK_SEAM_CACHE: dict[str, Any] | None = None


def load_neck_seam_contract(path: Path | None = None) -> dict[str, Any]:
    global _NECK_SEAM_CACHE
    if path is not None:
        return json.loads(path.read_text(encoding="utf-8"))
    if _NECK_SEAM_CACHE is None:
        _NECK_SEAM_CACHE = json.loads(_NECK_SEAM_CONTRACT_PATH.read_text(encoding="utf-8"))
    return _NECK_SEAM_CACHE


def get_archetype_hair_profile(archetype: str) -> dict[str, Any]:
    if archetype not in ARCHETYPE_HAIR_PROFILES:
        raise ValueError(f"Unsupported hair archetype {archetype!r}; expected {tuple(ARCHETYPE_HAIR_PROFILES)}")
    return dict(ARCHETYPE_HAIR_PROFILES[archetype])


def _normalize3(vec: Sequence[float]) -> tuple[float, float, float]:
    mag = math.sqrt(vec[0] * vec[0] + vec[1] * vec[1] + vec[2] * vec[2])
    return (0.0, 1.0, 0.0) if mag <= 1e-12 else (vec[0] / mag, vec[1] / mag, vec[2] / mag)


def _as_mat4_rows(mat: Sequence[Any]) -> list[list[float]]:
    if len(mat) == 16 and not isinstance(mat[0], (list, tuple)):
        flat = [float(x) for x in mat]
        return [flat[r * 4 : (r + 1) * 4] for r in range(4)]
    if len(mat) == 4 and all(len(row) == 4 for row in mat):
        return [[float(x) for x in row] for row in mat]
    raise ValueError("Expected 16-element flat or 4x4 nested matrix")


def _mat4_mul_point(mat: Sequence[Sequence[float]], pt: Sequence[float]) -> tuple[float, float, float]:
    x, y, z = float(pt[0]), float(pt[1]), float(pt[2])
    rx = mat[0][0] * x + mat[0][1] * y + mat[0][2] * z + mat[0][3]
    ry = mat[1][0] * x + mat[1][1] * y + mat[1][2] * z + mat[1][3]
    rz = mat[2][0] * x + mat[2][1] * y + mat[2][2] * z + mat[2][3]
    rw = mat[3][0] * x + mat[3][1] * y + mat[3][2] * z + mat[3][3]
    return (rx / rw, ry / rw, rz / rw) if (abs(rw) > 1e-12 and abs(rw - 1.0) > 1e-12) else (rx, ry, rz)


def _invert_mat4(mat: Sequence[Sequence[float]]) -> list[list[float]]:
    aug = [list(map(float, mat[r])) + [1.0 if r == c else 0.0 for c in range(4)] for r in range(4)]
    for col in range(4):
        pivot = max(range(col, 4), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) <= 1e-12:
            raise ValueError("Singular 4x4 matrix cannot be inverted")
        if pivot != col:
            aug[col], aug[pivot] = aug[pivot], aug[col]
        div = aug[col][col]
        aug[col] = [val / div for val in aug[col]]
        for r in range(4):
            if r != col and aug[r][col] != 0.0:
                f = aug[r][col]
                aug[r] = [aug[r][c] - f * aug[col][c] for c in range(8)]
    return [row[4:] for row in aug]


def make_hat_cavity_sdf(
    center_xyz: Sequence[float], euler_xyz_deg: Sequence[float], radii_xyz_m: Sequence[float],
    *, falloff_mm: float = 12.0, rim_y_m: float = 0.0,
) -> dict[str, Any]:
    cx, cy, cz = float(center_xyz[0]), float(center_xyz[1]), float(center_xyz[2])
    ax, ay, az = (math.radians(float(a)) for a in euler_xyz_deg)
    sx, cx_r, sy, cy_r, sz, cz_r = math.sin(ax), math.cos(ax), math.sin(ay), math.cos(ay), math.sin(az), math.cos(az)
    mat_inv = _invert_mat4([
        [cz_r * cy_r, cz_r * sy * sx - sz * cx_r, cz_r * sy * cx_r + sz * sx, cx],
        [sz * cy_r, sz * sy * sx + cz_r * cx_r, sz * sy * cx_r - cz_r * sx, cy],
        [-sy, cy_r * sx, cy_r * cx_r, cz],
        [0.0, 0.0, 0.0, 1.0],
    ])
    out: dict[str, Any] = {
        "matrix_inv_4x4": [round(val, 9) for row in mat_inv for val in row],
        "radii_xyz_m": [float(radii_xyz_m[0]), float(radii_xyz_m[1]), float(radii_xyz_m[2])],
        "falloff_mm": float(falloff_mm),
    }
    if rim_y_m != 0.0:
        out["rim_y_m"] = float(rim_y_m)
    return out


def assign_scalp_zones(vertices: Sequence[Sequence[float]], *, center: Sequence[float] = (0.0, 0.0, 0.0)) -> list[str]:
    cx, cy, cz = float(center[0]), float(center[1]), float(center[2])
    zones: list[str] = []
    for v in vertices:
        nx, ny, nz = _normalize3((float(v[0]) - cx, float(v[1]) - cy, float(v[2]) - cz))
        if ny >= 0.70:
            zones.append("zone_top")
        elif nz <= -0.35:
            zones.append("zone_occiput_back")
        elif ny <= 0.22 and abs(nx) >= 0.40:
            zones.append("zone_temples")
        else:
            zones.append("zone_crown_L" if nx >= 0.0 else "zone_crown_R")
    return zones


def build_cut_variant_indices(
    vertices: Sequence[Sequence[float]], faces: Sequence[Sequence[int]], zones: Sequence[str] | None = None,
) -> dict[str, list[tuple[int, ...]]]:
    vert_zones = list(zones) if zones is not None else assign_scalp_zones(vertices)
    if len(vert_zones) != len(vertices):
        raise ValueError(f"Zone count {len(vert_zones)} does not match vertex count {len(vertices)}")
    return {
        name: [tuple(int(i) for i in f) for f in faces if all(vert_zones[int(i)] not in DEFAULT_CUT_HIDDEN_ZONES[name] for i in f)]
        for name in CUT_VARIANTS
    }


def apply_hat_cavity_sdf_crush(
    vertices: Sequence[Sequence[float]], hat_cavity_sdf: Mapping[str, Any],
    *, inset_mm: float = 2.5, rim_y_m: float | None = None,
) -> dict[str, Any]:
    mat_inv = _as_mat4_rows(hat_cavity_sdf["matrix_inv_4x4"])
    mat_fwd = _invert_mat4(mat_inv)
    rx, ry, rz = (float(r) for r in hat_cavity_sdf["radii_xyz_m"])
    if rx <= 0.0 or ry <= 0.0 or rz <= 0.0:
        raise ValueError("hat_cavity_sdf radii_xyz_m must be strictly positive")
    falloff_m = max(0.0, float(hat_cavity_sdf.get("falloff_mm", 0.0)) * 0.001)
    inset_m = max(0.0, float(inset_mm) * 0.001)
    eff_rim_y = float(hat_cavity_sdf.get("rim_y_m", 0.0)) if rim_y_m is None else float(rim_y_m)
    rx_in, ry_in, rz_in = max(1e-4, rx - inset_m), max(1e-4, ry - inset_m), max(1e-4, rz - inset_m)

    out_verts: list[tuple[float, float, float]] = []
    crushed_indices: list[int] = []
    max_disp_mm, outside_shell_after = 0.0, 0
    for idx, v in enumerate(vertices):
        px, py, pz = float(v[0]), float(v[1]), float(v[2])
        hx, hy, hz = _mat4_mul_point(mat_inv, (px, py, pz))
        if hy >= eff_rim_y:
            w_brim = 1.0
        elif falloff_m > 0.0 and hy > eff_rim_y - falloff_m:
            u = (hy - (eff_rim_y - falloff_m)) / falloff_m
            w_brim = u * u * (3.0 - 2.0 * u)
        else:
            w_brim = 0.0
        nx, ny, nz = hx, hy, hz
        if w_brim > 0.0:
            d_target = math.sqrt((hx / rx_in) ** 2 + (hy / ry_in) ** 2 + (hz / rz_in) ** 2)
            if d_target > 1.0:
                nx, ny, nz = hx + (hx / d_target - hx) * w_brim, hy + (hy / d_target - hy) * w_brim, hz + (hz / d_target - hz) * w_brim
                crushed_indices.append(idx)
        wx, wy, wz = _mat4_mul_point(mat_fwd, (nx, ny, nz)) if w_brim > 0.0 else (px, py, pz)
        max_disp_mm = max(max_disp_mm, math.sqrt((wx - px) ** 2 + (wy - py) ** 2 + (wz - pz) ** 2) * 1000.0)
        if ny >= eff_rim_y and math.sqrt((nx / rx) ** 2 + (ny / ry) ** 2 + (nz / rz) ** 2) > 1.0 + 1e-6:
            outside_shell_after += 1
        out_verts.append((wx, wy, wz))
    return {
        "vertices": out_verts, "crushed_count": len(crushed_indices), "crushed_indices": crushed_indices,
        "outside_shell_count": outside_shell_after, "inset_mm": float(inset_mm), "max_displacement_mm": round(max_disp_mm, 4),
    }


def compute_side_volume_preservation(
    orig_vertices: Sequence[Sequence[float]], crushed_vertices: Sequence[Sequence[float]],
    side_predicate: Callable[[Sequence[float]], bool], *, center: Sequence[float] = (0.0, 0.0, 0.0),
) -> float:
    cx, cy, cz = float(center[0]), float(center[1]), float(center[2])
    if len(orig_vertices) != len(crushed_vertices):
        raise ValueError("Volume preservation requires matching vertex counts")
    orig_vol = new_vol = 0.0
    for orig, new in zip(orig_vertices, crushed_vertices):
        if side_predicate(orig):
            r0 = math.sqrt((orig[0] - cx) ** 2 + (orig[1] - cy) ** 2 + (orig[2] - cz) ** 2)
            r1 = math.sqrt((new[0] - cx) ** 2 + (new[1] - cy) ** 2 + (new[2] - cz) ** 2)
            orig_vol += r0 * r0 * r0
            new_vol += r1 * r1 * r1
    if orig_vol <= 1e-12:
        raise ValueError("No measurable side volume")
    return new_vol / orig_vol


def validate_rectified_strip_uvs(
    strands_uv: Sequence[Sequence[Sequence[float]]], *, root_tol: float = 0.05, tip_tol: float = 0.05, max_u_drift: float = 0.25,
) -> dict[str, Any]:
    errors: list[str] = []
    monotonic_count = 0
    if not strands_uv:
        errors.append("No hair strand UV strips provided")
    for s_idx, strip in enumerate(strands_uv):
        if len(strip) < 2:
            errors.append(f"Strand {s_idx}: requires at least 2 UV samples (root to tip)")
            continue
        us, vs = [float(uv[0]) for uv in strip], [float(uv[1]) for uv in strip]
        if any(u < -1e-6 or u > 1.0 + 1e-6 or v < -1e-6 or v > 1.0 + 1e-6 for u, v in zip(us, vs)):
            errors.append(f"Strand {s_idx}: UV coordinates out of [0, 1] range")
        elif vs[0] > root_tol:
            errors.append(f"Strand {s_idx}: root V={vs[0]:.4f} exceeds tolerance {root_tol}")
        elif vs[-1] < 1.0 - tip_tol:
            errors.append(f"Strand {s_idx}: tip V={vs[-1]:.4f} below {1.0 - tip_tol:.4f}")
        elif any(vs[k + 1] < vs[k] - 1e-6 for k in range(len(vs) - 1)) or vs[-1] <= vs[0]:
            errors.append(f"Strand {s_idx}: V axis is not monotonic root->tip")
        elif max(us) - min(us) > max_u_drift + 1e-6:
            errors.append(f"Strand {s_idx}: U drift {max(us) - min(us):.4f} exceeds {max_u_drift}")
        else:
            monotonic_count += 1
    return {"valid": len(errors) == 0, "strand_count": len(strands_uv), "monotonic_strands": monotonic_count, "errors": errors}


def build_hair_spring_metadata(
    bone_names: Sequence[str], *, parent_map: Mapping[str, str | None] | None = None,
    max_chains: int = 16, max_dynamic_joints: int = 64,
    stiffness: float = 0.85, drag: float = 0.35, gravity_power: float = 0.25, hit_radius_m: float = 0.025,
) -> dict[str, Any]:
    classified = classify_spring_bones(bone_names, parent_map=parent_map, max_chains=max_chains, max_dynamic_joints=max_dynamic_joints)
    collider_ids = [c["id"] for c in CANONICAL_BODY_COLLIDERS]
    chains = [
        {**chain, "stiffness": float(stiffness), "drag": float(drag), "gravity_power": float(gravity_power), "hit_radius_m": float(hit_radius_m), "collider_group_ids": collider_ids}
        for chain in classified["chains"]
    ]
    return {
        "valid": classified["valid"], "lod_level": "LOD0",
        "chain_count": classified["chain_count"], "dynamic_joint_count": classified["dynamic_joint_count"],
        "max_chains": max_chains, "max_dynamic_joints": max_dynamic_joints,
        "spring_bone_chains": chains, "collider_groups": list(CANONICAL_BODY_COLLIDERS), "errors": list(classified["errors"]),
    }


def validate_neck_seam_parity(
    head_ring: Sequence[Mapping[str, Any]] | Mapping[str, Any], body_ring: Sequence[Mapping[str, Any]] | Mapping[str, Any],
    archetype: str, *, uv_dilation_px: int | None = None, shared_skin_lut: bool | None = None,
    grazing_luminance_delta_pct: float | None = None, contract_path: Path | None = None,
) -> dict[str, Any]:
    contract = load_neck_seam_contract(contract_path)
    tol, arch_spec = contract["tolerances"], contract["archetypes"].get(archetype)
    errors: list[str] = []
    if arch_spec is None:
        return {"valid": False, "contract_id": contract["contract_id"], "archetype": archetype, "errors": [f"Unknown archetype {archetype!r}"], "metrics": {}}
    head_verts = list(head_ring["vertices"]) if isinstance(head_ring, Mapping) else list(head_ring)
    body_verts = list(body_ring["vertices"]) if isinstance(body_ring, Mapping) else list(body_ring)
    expected_n = int(arch_spec["vertex_count"])
    if len(head_verts) != expected_n:
        errors.append(f"Head neck ring count {len(head_verts)} != expected {expected_n} for {archetype}")
    if len(body_verts) != expected_n:
        errors.append(f"Body neck ring count {len(body_verts)} != expected {expected_n} for {archetype}")
    rings = [ring if isinstance(ring, Mapping) else {} for ring in (head_ring, body_ring)]
    verified = True

    def measurements(key, explicit):
        nonlocal verified
        values = [ring[key] for ring in rings if key in ring]
        if explicit is not None:
            values.append(explicit)
        elif len(values) < 2:
            verified = False
        if key == "shared_skin_lut":
            if any(type(v) is not bool for v in values):
                errors.append("Neck seam shared_skin_lut must be boolean")
            return [v is True for v in values]
        if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in values):
            errors.append(f"Neck seam invalid {key}")
            return []
        return values

    eff_dilation = min(measurements("uv_dilation_px", uv_dilation_px), default=None)
    luts = measurements("shared_skin_lut", shared_skin_lut)
    eff_lut = all(luts) if luts else None
    eff_luma = max(measurements("grazing_luminance_delta_pct", grazing_luminance_delta_pct), default=None)
    max_pos_delta, min_normal_dot, max_weight_delta = 0.0, 1.0, 0.0
    for idx, (hv, bv) in enumerate(zip(head_verts, body_verts)):
        if hv.get("index", idx) != idx or bv.get("index", idx) != idx:
            errors.append(f"Neck seam clockwise index mismatch at vertex {idx}")
            break
        hp, bp = hv["xyz_m"], bv["xyz_m"]
        max_pos_delta = max(max_pos_delta, math.sqrt((hp[0] - bp[0]) ** 2 + (hp[1] - bp[1]) ** 2 + (hp[2] - bp[2]) ** 2))
        hn, bn = _normalize3(hv["normal_xyz"]), _normalize3(bv["normal_xyz"])
        min_normal_dot = min(min_normal_dot, hn[0] * bn[0] + hn[1] * bn[1] + hn[2] * bn[2])
        hw, bw = hv.get("weights", {}), bv.get("weights", {})
        for bone in set(hw.keys()) | set(bw.keys()):
            max_weight_delta = max(max_weight_delta, abs(float(hw.get(bone, 0.0)) - float(bw.get(bone, 0.0))))
    if max_pos_delta > float(tol["max_position_delta_m"]):
        errors.append(f"Neck seam position delta {max_pos_delta:.2e} m exceeds {tol['max_position_delta_m']:.2e} m")
    if min_normal_dot < float(tol["min_normal_dot"]):
        errors.append(f"Neck seam min normal dot {min_normal_dot:.6f} below {tol['min_normal_dot']}")
    if max_weight_delta > float(tol["max_weight_linf_delta"]):
        errors.append(f"Neck seam weight L_inf delta {max_weight_delta:.2e} exceeds {tol['max_weight_linf_delta']:.2e}")
    if eff_dilation is not None and eff_dilation < int(tol["min_uv_dilation_px"]):
        errors.append(f"Neck seam UV dilation {eff_dilation} px below {tol['min_uv_dilation_px']} px")
    if tol.get("shared_skin_lut_required") and eff_lut is False:
        errors.append("Neck seam requires shared_skin_lut=true")
    if eff_luma is not None and eff_luma > float(tol["max_grazing_luminance_delta_pct"]):
        errors.append(f"Neck seam grazing luminance delta {eff_luma:.3f}% exceeds {tol['max_grazing_luminance_delta_pct']}%")
    return {
        "valid": len(errors) == 0, "contract_id": contract["contract_id"], "archetype": archetype, "expected_vertex_count": expected_n,
        "shading_verified": verified and not errors,
        "metrics": {"max_position_delta_m": max_pos_delta, "min_normal_dot": min_normal_dot, "max_weight_linf_delta": max_weight_delta, "uv_dilation_px": eff_dilation, "shared_skin_lut": eff_lut, "grazing_luminance_delta_pct": eff_luma},
        "errors": errors,
    }


def package_hair_slots(
    slots: Mapping[str, Mapping[str, Any]], *, archetype: str = "stylized_anime_vrm", anchor_bone: str = "head",
    anchor_offset_m: Sequence[float] = (0.0, 0.0, 0.0), spring_bones: Sequence[str] = (),
    spring_parent_map: Mapping[str, str | None] | None = None,
) -> dict[str, Any]:
    profile = get_archetype_hair_profile(archetype)
    errors: list[str] = []
    if anchor_bone != "head":
        errors.append(f"Hair slots must anchor to 'head', got {anchor_bone!r}")
    if any(abs(float(c)) > 1e-6 for c in anchor_offset_m):
        errors.append(f"Hair anchor offset must be (0,0,0), got {tuple(anchor_offset_m)}")
    unknown = [s for s in slots if s not in HAIR_SLOT_SET]
    if unknown:
        errors.append(f"Unknown hair slot(s): {', '.join(unknown)}")
    packaged: dict[str, Any] = {}
    for slot_id in HAIR_SLOTS:
        if slot_id not in slots:
            continue
        spec = slots[slot_id]
        verts, faces = spec.get("vertices", ()), spec.get("faces", ())
        zones = assign_scalp_zones(verts) if verts else []
        cut_variants = build_cut_variant_indices(verts, faces, zones) if verts and faces else {v: [] for v in CUT_VARIANTS}
        uv_report = validate_rectified_strip_uvs(spec["strands_uv"]) if "strands_uv" in spec else None
        if uv_report is not None and not uv_report["valid"]:
            errors.extend(f"{slot_id}: {e}" for e in uv_report["errors"])
        packaged[slot_id] = {
            "slot_id": slot_id, "anchor_bone": anchor_bone, "anchor_xyz_m": [0.0, 0.0, 0.0],
            "vertex_count": len(verts), "face_count": len(faces), "scalp_zones_present": sorted(set(zones)),
            "cut_variant_face_counts": {k: len(v) for k, v in cut_variants.items()}, "uv_validation": uv_report,
        }
    spring_meta = build_hair_spring_metadata(spring_bones, parent_map=spring_parent_map) if spring_bones else None
    if spring_meta is not None and not spring_meta["valid"]:
        errors.extend(spring_meta["errors"])
    return {
        "valid": len(errors) == 0, "archetype": archetype, "render_profile": profile, "anchor_bone": anchor_bone,
        "anchor_xyz_m": [0.0, 0.0, 0.0], "slot_count": len(packaged), "slots": packaged, "spring_metadata": spring_meta, "errors": errors,
    }


def apply_hat_suppression_in_blender(obj: Any, hat_cavity_sdf: Mapping[str, Any], *, inset_mm: float = 2.5) -> dict[str, Any]:
    import bpy

    if obj is None or getattr(obj, "type", None) != "MESH":
        raise ValueError("Expected a Blender MESH object")
    mesh = obj.data
    res = apply_hat_cavity_sdf_crush([(v.co.x, v.co.y, v.co.z) for v in mesh.vertices], hat_cavity_sdf, inset_mm=inset_mm)
    for v, new_co in zip(mesh.vertices, res["vertices"]):
        v.co = new_co
    mesh.update()
    if getattr(bpy.context, "view_layer", None) is not None:
        bpy.context.view_layer.update()
    return res
