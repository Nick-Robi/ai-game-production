#!/usr/bin/env python3
from __future__ import annotations

import math
from pathlib import Path
import statistics
import sys
from typing import Any, Mapping, Sequence

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.grading_rubric import detect_model_family

SCHEMA_VERSION = "1.0.0"
OBLIQUE_VIEWS_DEG: tuple[float, ...] = (-35.0, 35.0)
TURNTABLE_YAW_STEPS, TURNTABLE_YAW_STEP_DEG, TURNTABLE_ELEVATIONS_DEG = 16, 22.5, (0.0, 25.0)
REQUIRED_VLM_STRIPS: tuple[str, ...] = ("untextured_clay", "zebra_curvature", "wireframe", "neutral_lit_turntable")
MAX_NORMAL_GRAD_VAR, MAX_DIHEDRAL_DISCONTINUITY_DEG = 0.35, 28.0
MAX_SILHOUETTE_SOLIDITY, MIN_SILHOUETTE_SOLIDITY, MIN_LIMB_SEPARATION_SCORE = 0.86, 0.25, 0.14
MIN_FOCAL_CONTRAST_RATIO, MIN_UPPER_FOCAL_STD = 1.25, 0.035
MIN_ROUGHNESS_SEPARATION, MAX_NAKED_BASE_AO_DELTA = 0.25, 0.03
DRESSED_CONTACT_AO_RANGE_PCT: tuple[float, float] = (15.0, 45.0)


def _vsub(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]: return (float(a[0]) - float(b[0]), float(a[1]) - float(b[1]), float(a[2]) - float(b[2]))
def _vdot(a: Sequence[float], b: Sequence[float]) -> float: return float(a[0]) * float(b[0]) + float(a[1]) * float(b[1]) + float(a[2]) * float(b[2])
def _vcross(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]: return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def _vnorm(a: Sequence[float]) -> float: return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
def _vunit(a: Sequence[float]) -> tuple[float, float, float]:
    n = _vnorm(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else (0.0, 0.0, 1.0)
def _triangulate(faces: Sequence[Sequence[int]]) -> list[tuple[int, int, int]]:
    return [(int(f[0]), int(f[k]), int(f[k + 1])) for f in faces if len(f) >= 3 for k in range(1, len(f) - 1)]


def srgb_to_oklch(rgb: Sequence[float]) -> dict[str, float]:
    raw = [float(rgb[0]), float(rgb[1]), float(rgb[2])]
    scale = 255.0 if max(raw) > 1.0 else 1.0
    sr, sg, sb = (max(0.0, min(1.0, c / scale)) for c in raw)
    lr, lg, lb = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (sr, sg, sb))
    l_c = math.cbrt(0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb)
    m_c = math.cbrt(0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb)
    s_c = math.cbrt(0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb)
    ok_l = 0.2104542553 * l_c + 0.7936177850 * m_c - 0.0040720468 * s_c
    ok_a = 1.9779984951 * l_c - 2.4285922050 * m_c + 0.4505937099 * s_c
    ok_b = 0.0259040371 * l_c + 0.7827717662 * m_c - 0.8086757660 * s_c
    return {"L": round(ok_l, 6), "C": round(math.sqrt(ok_a * ok_a + ok_b * ok_b), 6), "H": round((math.degrees(math.atan2(ok_b, ok_a)) + 360.0) % 360.0, 4)}


def audit_zebra_curvature_flow(
    vertices: Sequence[Sequence[float]],
    faces: Sequence[Sequence[int]],
    *,
    vertex_normals: Sequence[Sequence[float]] | None = None,
    smooth_zone_face_indices: Sequence[int] | None = None,
    oblique_views_deg: Sequence[float] = OBLIQUE_VIEWS_DEG,
    max_normal_grad_var: float = MAX_NORMAL_GRAD_VAR,
    max_dihedral_discontinuity_deg: float = MAX_DIHEDRAL_DISCONTINUITY_DEG,
) -> dict[str, Any]:
    pts = [(float(v[0]), float(v[1]), float(v[2])) for v in vertices]
    tris = _triangulate(faces)
    if not pts or not tris:
        return {"status": "FAIL", "normal_grad_var": 0.0, "max_dihedral_deg": 0.0, "errors": ["Empty mesh geometry"], "hard_cap_defects": ["placeholder_or_stub_artifact"]}
    mins, maxs = [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]
    char_r = max(0.5 * math.sqrt(sum((maxs[i] - mins[i]) ** 2 for i in range(3))), 1e-6)
    centroids: list[tuple[float, float, float]] = []
    normals: list[tuple[float, float, float]] = []
    for i0, i1, i2 in tris:
        p0, p1, p2 = pts[i0], pts[i1], pts[i2]
        centroids.append(tuple((p0[k] + p1[k] + p2[k]) / 3.0 for k in range(3)))
        if vertex_normals is not None:
            n0, n1, n2 = vertex_normals[i0], vertex_normals[i1], vertex_normals[i2]
            normals.append(_vunit(tuple(n0[k] + n1[k] + n2[k] for k in range(3))))
        else:
            normals.append(_vunit(_vcross(_vsub(p1, p0), _vsub(p2, p0))))
    zone_set = set(smooth_zone_face_indices) if smooth_zone_face_indices is not None else set(range(len(tris)))
    edge_faces: dict[tuple[int, int], list[int]] = {}
    for f_idx, (i0, i1, i2) in enumerate(tris):
        if f_idx in zone_set:
            for a, b in ((i0, i1), (i1, i2), (i2, i0)):
                edge_faces.setdefault((a, b) if a < b else (b, a), []).append(f_idx)
    view_dirs = [_vunit((math.sin(math.radians(yaw)), -math.cos(math.radians(yaw)), 0.15)) for yaw in oblique_views_deg]
    grad_mags: list[float] = []
    zebra_jumps: list[float] = []
    max_dihedral = 0.0
    for adj in edge_faces.values():
        if len(adj) != 2:
            continue
        f0, f1 = adj
        n0, n1 = normals[f0], normals[f1]
        if not any(_vdot(n0, vd) > 0.05 or _vdot(n1, vd) > 0.05 for vd in view_dirs):
            continue
        max_dihedral = max(max_dihedral, math.degrees(math.acos(max(-1.0, min(1.0, _vdot(n0, n1))))))
        dist = max(_vnorm(_vsub(centroids[f0], centroids[f1])), 1e-6 * char_r)
        grad_mags.append(_vnorm(_vsub(n0, n1)) * char_r / dist)
        for vd in view_dirs:
            d0, d1 = 2.0 * _vdot(n0, vd), 2.0 * _vdot(n1, vd)
            zebra_jumps.append(abs((d0 * n0[2] - vd[2]) - (d1 * n1[2] - vd[2])))
    if len(grad_mags) < 2:
        return {"status": "FAIL", "normal_grad_var": 0.0, "max_dihedral_deg": round(max_dihedral, 4), "errors": ["Insufficient oblique-visible smooth adjacency"], "hard_cap_defects": ["unverified_evidence"]}
    grad_var = statistics.pvariance(grad_mags)
    zebra_var = statistics.pvariance(zebra_jumps) if len(zebra_jumps) >= 2 else 0.0
    errors: list[str] = []
    defects: set[str] = set()
    if grad_var > max_normal_grad_var:
        errors.append(f"Zebra curvature Var(||grad N||) {grad_var:.4f} > {max_normal_grad_var:.4f}")
        defects.add("inverted_or_broken_normals")
    if max_dihedral > max_dihedral_discontinuity_deg:
        errors.append(f"Oblique smooth-zone dihedral discontinuity {max_dihedral:.2f} deg > {max_dihedral_discontinuity_deg:.1f} deg")
        defects.add("retro_low_poly_sm64_tier")
    return {
        "schema_version": SCHEMA_VERSION, "status": "FAIL" if errors else "PASS",
        "edges_evaluated": len(grad_mags), "oblique_views_deg": list(oblique_views_deg),
        "normal_grad_var": round(grad_var, 6), "max_dihedral_deg": round(max_dihedral, 4),
        "zebra_reflection_var": round(zebra_var, 6), "errors": errors, "hard_cap_defects": sorted(defects),
    }


def _convex_hull_area_2d(points: Sequence[tuple[float, float]]) -> float:
    pts = sorted(set(points))
    if len(pts) < 3:
        return 0.0
    cross = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo: list[tuple[float, float]] = []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    hi: list[tuple[float, float]] = []
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    hull = lo[:-1] + hi[:-1]
    return 0.5 * abs(sum(hull[i][0] * hull[(i + 1) % len(hull)][1] - hull[(i + 1) % len(hull)][0] * hull[i][1] for i in range(len(hull))))


def project_mesh_to_16_angle_turntable(
    vertices: Sequence[Sequence[float]],
    faces: Sequence[Sequence[int]],
    vertex_luminances: Sequence[float],
    *,
    grid_res: int = 40,
) -> list[dict[str, Any]]:
    pts = [(float(v[0]), float(v[1]), float(v[2])) for v in vertices]
    lums = [float(v) for v in vertex_luminances]
    tris = _triangulate(faces)
    views: list[dict[str, Any]] = []
    for elev_deg in TURNTABLE_ELEVATIONS_DEG:
        ce, se = math.cos(math.radians(elev_deg)), math.sin(math.radians(elev_deg))
        for step in range(TURNTABLE_YAW_STEPS):
            yaw_deg = round(step * TURNTABLE_YAW_STEP_DEG, 3)
            cy, sy = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
            proj = [(x * cy - y * sy, z * ce - (x * sy + y * cy) * se) for x, y, z in pts]
            u0, u1 = min(p[0] for p in proj), max(p[0] for p in proj)
            v0, v1 = min(p[1] for p in proj), max(p[1] for p in proj)
            scale = (grid_res - 2) / max(u1 - u0, v1 - v0, 1e-6)
            grid = [[0] * grid_res for _ in range(grid_res)]
            for i0, i1, i2 in tris:
                ax, ay = (proj[i0][0] - u0) * scale + 0.5, (proj[i0][1] - v0) * scale + 0.5
                bx, by = (proj[i1][0] - u0) * scale + 0.5, (proj[i1][1] - v0) * scale + 0.5
                cx, cy_p = (proj[i2][0] - u0) * scale + 0.5, (proj[i2][1] - v0) * scale + 0.5
                denom = (by - cy_p) * (ax - cx) + (cx - bx) * (ay - cy_p)
                if abs(denom) < 1e-9:
                    grid[min(grid_res - 1, max(0, int(ay)))][min(grid_res - 1, max(0, int(ax)))] = 1
                    continue
                for gy in range(max(0, int(min(ay, by, cy_p))), min(grid_res - 1, int(math.ceil(max(ay, by, cy_p)))) + 1):
                    py = gy + 0.5
                    for gx in range(max(0, int(min(ax, bx, cx))), min(grid_res - 1, int(math.ceil(max(ax, bx, cx)))) + 1):
                        px = gx + 0.5
                        w0 = ((by - cy_p) * (px - cx) + (cx - bx) * (py - cy_p)) / denom
                        w1 = ((cy_p - ay) * (px - cx) + (ax - cx) * (py - cy_p)) / denom
                        if w0 >= -1e-4 and w1 >= -1e-4 and (w0 + w1) <= 1.0001:
                            grid[gy][gx] = 1
            occ = [(float(x), float(y)) for y in range(grid_res) for x in range(grid_res) if grid[y][x]]
            hull_area = _convex_hull_area_2d(occ)
            solidity = min(1.0, len(occ) / hull_area) if hull_area > 1e-6 else 1.0
            active_rows = split_rows = 0
            for row in grid:
                runs = sum(1 for x in range(grid_res) if row[x] and (x == 0 or not row[x - 1]))
                if runs > 0:
                    active_rows += 1
                    split_rows += int(runs >= 2)
            cut_v = v0 + 0.70 * (v1 - v0)
            views.append({
                "yaw_deg": yaw_deg,
                "elevation_deg": elev_deg,
                "solidity": round(solidity, 4),
                "limb_separation_score": round(max(1.0 - solidity, (split_rows / active_rows) if active_rows else 0.0), 4),
                "upper_30_luminances": [lums[i] for i, (_, pv) in enumerate(proj) if pv >= cut_v],
                "lower_70_luminances": [lums[i] for i, (_, pv) in enumerate(proj) if pv < cut_v],
            })
    return views


def _focal_metrics(view: Mapping[str, Any]) -> tuple[float, float]:
    if "focal_contrast_ratio" in view:
        return float(view["focal_contrast_ratio"]), float(view.get("upper_focal_std", MIN_UPPER_FOCAL_STD))
    up, lo = [float(x) for x in view.get("upper_30_luminances", ())], [float(x) for x in view.get("lower_70_luminances", ())]
    if len(up) < 2 or len(lo) < 2 or not all(map(math.isfinite, up + lo)):
        return 0.0, 0.0
    up_std, lo_std = statistics.pstdev(up), statistics.pstdev(lo)
    c_ratio = (up_std + 0.01) / (lo_std + 0.01)
    l_prio = (statistics.fmean(up) + 0.05) / (statistics.fmean(lo) + 0.05)
    return math.sqrt(max(0.0, c_ratio * l_prio)), up_std


def audit_16_angle_turntable(
    views: Sequence[Mapping[str, Any]],
    *,
    max_solidity: float = MAX_SILHOUETTE_SOLIDITY,
    min_solidity: float = MIN_SILHOUETTE_SOLIDITY,
    min_limb_separation: float = MIN_LIMB_SEPARATION_SCORE,
    min_focal_contrast_ratio: float = MIN_FOCAL_CONTRAST_RATIO,
) -> dict[str, Any]:
    errors: list[str] = []
    defects: set[str] = set()
    expected = {(round(s * TURNTABLE_YAW_STEP_DEG, 1), round(e, 1)) for e in TURNTABLE_ELEVATIONS_DEG for s in range(TURNTABLE_YAW_STEPS)}
    seen: set[tuple[float, float]] = set()
    solidities, limb_seps, focal_ratios, focal_stds = [], [], [], []
    for view in views:
        try:
            key = (round(float(view["yaw_deg"]) % 360.0, 1), round(float(view["elevation_deg"]), 1))
            sol = float(view["solidity"])
            separation = float(view.get("limb_separation_score", 1.0 - sol))
            ratio, up_std = _focal_metrics(view)
            if key not in expected or key in seen or not all(map(math.isfinite, (sol, separation, ratio, up_std))):
                raise ValueError("unexpected, repeated or non-finite view")
        except (ArithmeticError, KeyError, TypeError, ValueError) as exc:
            errors.append(f"Invalid turntable view: {exc}")
            defects.add("unverified_evidence")
            continue
        seen.add(key)
        solidities.append(sol)
        limb_seps.append(separation)
        focal_ratios.append(ratio)
        focal_stds.append(up_std)
    if expected - seen:
        errors.append(f"Incomplete 16-angle x 2-elevation turntable: missing {len(expected - seen)} view(s)")
        defects.add("unverified_evidence")
    mean_sol = statistics.fmean(solidities) if solidities else 1.0
    mean_sep = statistics.fmean(limb_seps) if limb_seps else 0.0
    mean_focal = statistics.fmean(focal_ratios) if focal_ratios else 0.0
    min_std = min(focal_stds) if focal_stds else 0.0
    if mean_sol > max_solidity or mean_sol < min_solidity:
        errors.append(f"Silhouette solidity {mean_sol:.3f} outside readable band [{min_solidity:.2f}, {max_solidity:.2f}]")
        defects.add("silhouette_mismatch")
    if mean_sep < min_limb_separation:
        errors.append(f"Negative-space limb separation {mean_sep:.3f} < {min_limb_separation:.2f}")
        defects.add("silhouette_mismatch")
    if mean_focal < min_focal_contrast_ratio or min_std < MIN_UPPER_FOCAL_STD:
        errors.append(f"Upper-30% Head/Chest focal contrast {mean_focal:.3f} (std={min_std:.3f}) < {min_focal_contrast_ratio:.2f}")
        defects.update({"silhouette_mismatch", "improper_texture_mapping"})
    return {
        "schema_version": SCHEMA_VERSION, "status": "FAIL" if errors else "PASS", "views_evaluated": len(views),
        "mean_solidity": round(mean_sol, 4), "mean_limb_separation": round(mean_sep, 4),
        "mean_focal_contrast_ratio": round(mean_focal, 4), "min_upper_focal_std": round(min_std, 4),
        "errors": errors, "hard_cap_defects": sorted(defects),
    }


def audit_material_and_ao_hygiene(
    materials: Mapping[str, Mapping[str, Any]],
    *,
    naked_base_ao_delta: float,
    dressed_contact_darkening_pct: Mapping[str, float],
    min_roughness_separation: float = MIN_ROUGHNESS_SEPARATION,
    max_naked_ao_delta: float = MAX_NAKED_BASE_AO_DELTA,
) -> dict[str, Any]:
    errors: list[str] = []
    defects: set[str] = set()
    if len(materials) < 2:
        errors.append("Material roughness audit requires at least 2 distinct material classes")
        defects.add("unverified_evidence")
    oklch_summary: dict[str, dict[str, float]] = {}
    roughnesses: list[float] = []
    for mat_name, spec in materials.items():
        r_val = float(spec["roughness"])
        if not math.isfinite(r_val) or not (0.0 <= r_val <= 1.0):
            errors.append(f"{mat_name}: roughness {r_val} outside [0.0, 1.0]")
            defects.add("improper_texture_mapping")
        roughnesses.append(r_val)
        oklch_summary[mat_name] = srgb_to_oklch(spec["albedo_srgb"])
    rough_span = (max(roughnesses) - min(roughnesses)) if len(roughnesses) >= 2 else 0.0
    if rough_span < min_roughness_separation:
        errors.append(f"Roughness cluster separation {rough_span:.3f} < {min_roughness_separation:.2f} (uniform plastic)")
        defects.add("improper_texture_mapping")
    ao_delta = float(naked_base_ao_delta)
    if not math.isfinite(ao_delta) or ao_delta < 0.0 or ao_delta >= max_naked_ao_delta:
        errors.append(f"Naked base-body AO delta {ao_delta:.4f} >= {max_naked_ao_delta:.2f}")
        defects.add("baked_lighting_in_albedo")
    if len(dressed_contact_darkening_pct) < 3:
        errors.append(f"Expected >= 3 dressed contact darkening bands, got {len(dressed_contact_darkening_pct)}")
        defects.add("baked_lighting_in_albedo")
    lo_ao, hi_ao = DRESSED_CONTACT_AO_RANGE_PCT
    for band, pct in dressed_contact_darkening_pct.items():
        val = float(pct)
        if not math.isfinite(val) or not (lo_ao <= val <= hi_ao):
            errors.append(f"Dressed contact band {band!r} darkening {val:.2f}% outside [{lo_ao:.0f}%, {hi_ao:.0f}%]")
            defects.add("baked_lighting_in_albedo")
    return {
        "schema_version": SCHEMA_VERSION, "status": "FAIL" if errors else "PASS",
        "roughness_separation": round(rough_span, 4), "material_oklch": oklch_summary,
        "naked_base_ao_delta": round(ao_delta, 5),
        "dressed_contact_darkening_pct": {k: round(float(v), 3) for k, v in dressed_contact_darkening_pct.items()},
        "errors": errors, "hard_cap_defects": sorted(defects),
    }


def build_swapped_vlm_grading_packet(
    candidate_a_strips: Mapping[str, str],
    candidate_b_strips: Mapping[str, str],
    *,
    generator_model: str,
    judge_model: str,
    packet_id: str,
) -> dict[str, Any]:
    errors: list[str] = []
    gen_family, judge_family = detect_model_family(generator_model), detect_model_family(judge_model)
    if gen_family == "unknown" or judge_family == "unknown":
        errors.append(f"Unknown model family (generator={gen_family}, judge={judge_family})")
    elif gen_family == judge_family:
        errors.append(f"Cross-family VLM judge required: generator and judge both belong to {gen_family}")
    for label, strips in (("candidate_a", candidate_a_strips), ("candidate_b", candidate_b_strips)):
        missing = [k for k in REQUIRED_VLM_STRIPS if not str(strips.get(k, "")).strip()]
        if missing:
            errors.append(f"{label} missing required VLM strips: {', '.join(missing)}")
    return {
        "schema_version": SCHEMA_VERSION, "status": "FAIL" if errors else "PASS", "packet_id": packet_id,
        "generator_model": generator_model, "generator_family": gen_family,
        "judge_model": judge_model, "judge_family": judge_family,
        "trials": [
            {"trial_id": f"{packet_id}:AB", "order": ("A", "B"), "ASSET_LEFT": dict(candidate_a_strips), "ASSET_RIGHT": dict(candidate_b_strips)},
            {"trial_id": f"{packet_id}:BA", "order": ("B", "A"), "ASSET_LEFT": dict(candidate_b_strips), "ASSET_RIGHT": dict(candidate_a_strips)},
        ],
        "errors": errors, "hard_cap_defects": ["unverified_evidence"] if errors else [],
    }


def aggregate_swapped_vlm_votes(paired_votes: Sequence[Mapping[str, Any]], *, generator_model: str) -> dict[str, Any]:
    gen_family = detect_model_family(generator_model)
    tallies = {"A": 0, "B": 0, "TIE": 0}
    consistent = biased = same_fam = 0
    errors: list[str] = ["Unknown generator model family"] if gen_family == "unknown" else []
    for vote in paired_votes:
        j_fam = detect_model_family(str(vote.get("judge_model", "")))
        if j_fam == "unknown" or j_fam == gen_family:
            same_fam += 1
            continue
        ab, ba = str(vote.get("ab_winner", "")).strip().upper(), str(vote.get("ba_winner", "")).strip().upper()
        if ab not in ("LEFT", "RIGHT", "TIE") or ba not in ("LEFT", "RIGHT", "TIE"):
            biased += 1
            continue
        ab_c = "A" if ab == "LEFT" else ("B" if ab == "RIGHT" else "TIE")
        ba_c = "B" if ba == "LEFT" else ("A" if ba == "RIGHT" else "TIE")
        if ab_c != ba_c:
            biased += 1
            continue
        consistent += 1
        tallies[ab_c] += 1
    if consistent == 0:
        errors.append("Zero consistent cross-family position-swapped VLM votes survived bias filtering")
    leaders = [candidate for candidate, count in tallies.items() if count == max(tallies.values())]
    winner = "NONE" if not consistent else leaders[0] if len(leaders) == 1 else "TIE"
    return {
        "schema_version": SCHEMA_VERSION, "status": "FAIL" if errors else "PASS", "generator_family": gen_family,
        "consistent_votes": consistent, "position_biased_discarded": biased, "same_family_rejected": same_fam,
        "tallies": tallies, "winner": winner, "errors": errors, "hard_cap_defects": ["unverified_evidence"] if errors else [],
    }


def render_adversarial_oracle_strips_in_blender(mesh_obj: Any, out_dir: Path, *, resolution: int = 512) -> dict[str, str]:
    import bpy  # WHY(platform): Defer bpy import so adversarial_visual_oracles runs on headless Linux CI.

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    from scripts.character_studio.oracle_render import inspect_strips

    views = [
        [(step * TURNTABLE_YAW_STEP_DEG, elevation) for step in range(TURNTABLE_YAW_STEPS)]
        for elevation in TURNTABLE_ELEVATIONS_DEG
    ]
    return inspect_strips(bpy, mesh_obj, out_dir, int(resolution), REQUIRED_VLM_STRIPS, views)
