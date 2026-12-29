#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
from typing import Any, Collection, Mapping, Sequence

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.character_studio.canonical_rig_preset import MODULAR_ROM_POSES_12, apply_rom_pose, reset_pose
from scripts.modular_cloth_motion import audit_swept_folds_sequence
from scripts.skeleton_canonical_56 import CANONICAL_64_SET

SCHEMA_VERSION = "1.0.0"
LOD_LEVELS: tuple[str, ...] = ("lod0", "lod1", "lod2", "lod3")
MAGENTA_RGB: tuple[int, int, int] = (255, 0, 255)
MAX_SIGNED_PENETRATION_MM = -1.5
MAX_BODY_CULL_MARGIN_MM = 8.0
MAX_JOINT_COLLAPSE_PCT = 18.0
MAX_JOINT_DQS_BULGE_PCT = 15.0
DYNAMIC_FPS = 60.0
DYNAMIC_PROFILES: tuple[tuple[str, int], ...] = (("rapid_pivot_180", 40), ("sprint_hard_stop", 40), ("jump_hard_impact", 40))
MAX_VERTEX_ACCEL_MPS2, MAX_SPRING_STRAIN_PCT = 80.0, 15.0
FIT_ENVELOPE_RULES: dict[str, dict[str, float]] = {
    "fitted": {"min_mm": 1.5, "max_mm": 6.0},
    "tailored": {"min_mm": 3.0, "max_mm": 14.0},
    "loose": {"min_mm": 1.5, "max_volume_delta_pct": 8.0},
}


def _finite_float(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def _percentile(sorted_vals: Sequence[float], pct: float) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def _vec3_dist(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((float(a[i]) - float(b[i])) ** 2 for i in range(3)))


def polygon_loop_area_3d(ring_points: Sequence[Sequence[float]]) -> float:
    if len(ring_points) < 3:
        raise ValueError("polygon loop requires at least 3 vertices")
    pts = [(float(p[0]), float(p[1]), float(p[2])) for p in ring_points]
    c = tuple(sum(p[i] for p in pts) / len(pts) for i in range(3))
    ax = ay = az = 0.0
    for idx in range(len(pts)):
        u = tuple(pts[idx][i] - c[i] for i in range(3))
        v = tuple(pts[(idx + 1) % len(pts)][i] - c[i] for i in range(3))
        ax += u[1] * v[2] - u[2] * v[1]
        ay += u[2] * v[0] - u[0] * v[2]
        az += u[0] * v[1] - u[1] * v[0]
    return 0.5 * math.sqrt(ax * ax + ay * ay + az * az)


def filter_deform_vertex_groups(vertex_group_names: Sequence[str], deform_bone_names: Collection[str]) -> dict[str, Any]:
    deform_set = set(deform_bone_names)
    kept_n, kept_i, excl_n, excl_i = [], [], [], []
    for idx, name in enumerate(vertex_group_names):
        if name in deform_set:
            kept_n.append(name)
            kept_i.append(idx)
        else:
            excl_n.append(name)
            excl_i.append(idx)
    return {"deform_groups": kept_n, "deform_indices": kept_i, "excluded_groups": excl_n, "excluded_indices": excl_i, "index_to_bone": dict(zip(kept_i, kept_n))}


def count_magenta_leak_pixels(rgb_pixels: Sequence[Sequence[int]], *, tolerance: int = 12) -> int:
    tol = max(0, int(tolerance))
    return sum(
        1 for px in rgb_pixels
        if len(px) >= 3 and int(px[0]) >= 255 - tol and int(px[1]) <= tol and int(px[2]) >= 255 - tol
    )


def _resolve_magenta_count(obs: Mapping[str, Any]) -> int:
    if "camera_views" in obs:
        if not isinstance(obs["camera_views"], Mapping) or not obs["camera_views"]:
            raise ValueError("camera_views must contain measurements")
        total = 0
        for view_val in obs["camera_views"].values():
            if type(view_val) is int and view_val >= 0:
                total += view_val
            elif isinstance(view_val, Sequence) and view_val and not isinstance(view_val, (str, bytes)):
                total += count_magenta_leak_pixels(view_val)
            else:
                raise ValueError("camera_views values must be int counts or RGB pixel sequences")
        return total
    if "rgb_pixels" in obs and isinstance(obs["rgb_pixels"], Sequence):
        return count_magenta_leak_pixels(obs["rgb_pixels"])
    raw = obs.get("magenta_pixels")
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
        raise ValueError("pose observation requires non-negative int magenta_pixels or camera_views")
    return raw


def audit_fit_envelope(
    garment_class: str,
    clearance_samples_mm: Sequence[float],
    *,
    body_cull_margin_mm: float = 0.0,
    silhouette_volume_delta_pct: float | None = None,
) -> dict[str, Any]:
    gclass = garment_class.strip().lower()
    if gclass not in FIT_ENVELOPE_RULES:
        raise ValueError(f"Unknown garment_class {garment_class!r}; expected {tuple(FIT_ENVELOPE_RULES)}")
    vals = sorted(_finite_float(v, "clearance_mm") for v in clearance_samples_mm)
    if not vals:
        raise ValueError("clearance_samples_mm must be non-empty")
    cull_margin = _finite_float(body_cull_margin_mm, "body_cull_margin_mm")
    rules = FIT_ENVELOPE_RULES[gclass]
    min_mm, max_mm = vals[0], vals[-1]
    median_mm, p95_mm = _percentile(vals, 50.0), _percentile(vals, 95.0)
    errors: list[str] = []
    defects: set[str] = set()
    if min_mm < rules["min_mm"]:
        errors.append(f"{gclass} min clearance {min_mm:.2f} mm < {rules['min_mm']:.2f} mm floor")
        defects.add("garment_poke_through_in_rom")
    if "max_mm" in rules and max_mm > rules["max_mm"]:
        errors.append(f"{gclass} max clearance {max_mm:.2f} mm > {rules['max_mm']:.2f} mm anti-marshmallow ceiling")
        defects.add("marshmallow_fit_violation")
    if gclass == "loose":
        if silhouette_volume_delta_pct is None:
            errors.append("loose garment requires silhouette_volume_delta_pct measurement")
            defects.add("marshmallow_fit_violation")
        else:
            vol_delta = _finite_float(silhouette_volume_delta_pct, "silhouette_volume_delta_pct")
            if abs(vol_delta) > rules["max_volume_delta_pct"]:
                errors.append(f"loose silhouette volume delta {vol_delta:+.2f}% exceeds +/-{rules['max_volume_delta_pct']:.1f}%")
                defects.add("marshmallow_fit_violation")
    if cull_margin < 0.0 or cull_margin > MAX_BODY_CULL_MARGIN_MM:
        errors.append(f"body_cull_margin_mm {cull_margin:.2f} mm outside [0.0, {MAX_BODY_CULL_MARGIN_MM:.1f}] mm")
        defects.add("marshmallow_fit_violation")
    return {
        "status": "FAIL" if errors else "PASS", "garment_class": gclass,
        "min_mm": round(min_mm, 4), "median_mm": round(median_mm, 4), "p95_mm": round(p95_mm, 4), "max_mm": round(max_mm, 4),
        "body_cull_margin_mm": round(cull_margin, 4),
        "silhouette_volume_delta_pct": None if silhouette_volume_delta_pct is None else round(float(silhouette_volume_delta_pct), 4),
        "errors": errors, "hard_cap_defects": sorted(defects),
    }


def audit_joint_volume(joint_loop_areas: Mapping[str, Mapping[str, Any]], *, max_collapse_pct: float = MAX_JOINT_COLLAPSE_PCT, max_bulge_pct: float = MAX_JOINT_DQS_BULGE_PCT) -> dict[str, Any]:
    if not joint_loop_areas or any(not isinstance(row, Mapping) or not row for row in joint_loop_areas.values()):
        return {"status": "FAIL", "max_collapse_pct": 0.0, "max_bulge_pct": 0.0, "errors": ["joint_loop_areas empty"], "hard_cap_defects": ["broken_skin_weights"]}
    worst_collapse = worst_bulge = 0.0
    errors: list[str] = []
    for pose_name, joints in joint_loop_areas.items():
        for joint_name, entry in joints.items():
            if isinstance(entry, Mapping):
                rest_a = _finite_float(entry["rest_area"], f"{pose_name}.{joint_name}.rest_area")
                posed_a = _finite_float(entry["posed_area"], f"{pose_name}.{joint_name}.posed_area")
                ratio = (posed_a / rest_a) if rest_a > 1e-12 else 0.0
            else:
                ratio = _finite_float(entry, f"{pose_name}.{joint_name}")
            if ratio <= 0.0:
                errors.append(f"{pose_name}/{joint_name}: non-positive loop area ratio {ratio:.4f}")
                worst_collapse = 100.0
                continue
            collapse_pct, bulge_pct = max(0.0, (1.0 - ratio) * 100.0), max(0.0, (ratio - 1.0) * 100.0)
            worst_collapse, worst_bulge = max(worst_collapse, collapse_pct), max(worst_bulge, bulge_pct)
            if collapse_pct > max_collapse_pct:
                errors.append(f"{pose_name}/{joint_name}: volume collapse {collapse_pct:.2f}% > {max_collapse_pct:.1f}%")
            if bulge_pct > max_bulge_pct:
                errors.append(f"{pose_name}/{joint_name}: DQS bulge {bulge_pct:.2f}% > {max_bulge_pct:.1f}%")
    return {
        "status": "FAIL" if errors else "PASS", "max_collapse_pct": round(worst_collapse, 4),
        "max_bulge_pct": round(worst_bulge, 4), "errors": errors, "hard_cap_defects": ["broken_skin_weights"] if errors else [],
    }


def evaluate_multi_lod_rom(
    lod_observations: Mapping[str, Mapping[str, Mapping[str, Any]]], *,
    fit_audits: Sequence[Mapping[str, Any]] = (), joint_volume_areas: Mapping[str, Mapping[str, Any]] | None = None,
    required_lods: Sequence[str] = LOD_LEVELS, required_poses: Sequence[str] | None = None,
) -> dict[str, Any]:
    poses = tuple(required_poses) if required_poses is not None else tuple(MODULAR_ROM_POSES_12.keys())
    errors: list[str] = []
    defects: set[str] = set()
    per_lod: dict[str, dict[str, Any]] = {}
    total_magenta, global_min_sdf = 0, math.inf
    for lod in required_lods:
        lod_poses = lod_observations.get(lod)
        if not isinstance(lod_poses, Mapping):
            errors.append(f"Missing required LOD observation: {lod}")
            defects.add("unverified_evidence")
            continue
        lod_magenta, lod_min_sdf, failed_poses = 0, math.inf, []
        for pose_name in poses:
            obs = lod_poses.get(pose_name)
            if not isinstance(obs, Mapping):
                errors.append(f"{lod}: missing required ROM pose {pose_name!r}")
                defects.add("unverified_evidence")
                failed_poses.append(pose_name)
                continue
            if obs.get("unverified"):
                errors.append(f"{lod}/{pose_name}: {obs['unverified']}")
                defects.add("unverified_evidence")
                failed_poses.append(pose_name)
                continue
            leaks = _resolve_magenta_count(obs)
            if "non_masked_sdf_mm" in obs:
                sdfs = [_finite_float(v, f"{lod}.{pose_name}.sdf") for v in obs["non_masked_sdf_mm"]]
                if not sdfs:
                    raise ValueError(f"{lod}.{pose_name}.non_masked_sdf_mm cannot be empty")
                min_sdf = min(sdfs)
            else:
                min_sdf = _finite_float(obs.get("min_signed_sdf_mm"), f"{lod}.{pose_name}.min_signed_sdf_mm")
            lod_magenta, total_magenta = lod_magenta + leaks, total_magenta + leaks
            lod_min_sdf, global_min_sdf = min(lod_min_sdf, min_sdf), min(global_min_sdf, min_sdf)
            if leaks > 0:
                errors.append(f"{lod}/{pose_name}: {leaks} leaked #FF00FF under-skin magenta pixels")
                defects.add("garment_poke_through_in_rom")
                failed_poses.append(pose_name)
            if min_sdf < MAX_SIGNED_PENETRATION_MM:
                errors.append(f"{lod}/{pose_name}: signed SDF penetration {min_sdf:.2f} mm < {MAX_SIGNED_PENETRATION_MM:.1f} mm")
                defects.add("garment_poke_through_in_rom")
                if pose_name not in failed_poses:
                    failed_poses.append(pose_name)
        per_lod[lod] = {"status": "FAIL" if failed_poses else "PASS", "magenta_pixels": lod_magenta, "min_signed_sdf_mm": None if not math.isfinite(lod_min_sdf) else round(lod_min_sdf, 4), "failed_poses": failed_poses}
    fit_results: list[dict[str, Any]] = []
    for item in fit_audits:
        res = audit_fit_envelope(str(item["garment_class"]), item["clearance_samples_mm"], body_cull_margin_mm=float(item.get("body_cull_margin_mm", 0.0)), silhouette_volume_delta_pct=item.get("silhouette_volume_delta_pct"))
        fit_results.append(res)
        errors.extend(res["errors"])
        defects.update(res["hard_cap_defects"])
    joint_res = audit_joint_volume(joint_volume_areas) if joint_volume_areas is not None else None
    if joint_res is not None:
        errors.extend(joint_res["errors"])
        defects.update(joint_res["hard_cap_defects"])
    return {
        "schema_version": SCHEMA_VERSION, "status": "FAIL" if errors else "PASS", "lods_checked": list(required_lods),
        "poses_checked": len(poses), "total_magenta_pixels": total_magenta,
        "min_signed_sdf_mm": None if not math.isfinite(global_min_sdf) else round(global_min_sdf, 4),
        "per_lod": per_lod, "fit_results": fit_results, "joint_volume": joint_res, "errors": errors, "hard_cap_defects": sorted(defects),
    }


def evaluate_dynamic_120_frames(
    frame_trajectories: Sequence[Mapping[str, Any]], *, spring_edges: Sequence[tuple[int, int, float]] = (),
    triangles: Sequence[tuple[int, int, int]] = (), rest_normals: Sequence[tuple[float, float, float]] | None = None,
    fps: float = DYNAMIC_FPS, max_accel_mps2: float = MAX_VERTEX_ACCEL_MPS2, max_strain_pct: float = MAX_SPRING_STRAIN_PCT,
) -> dict[str, Any]:
    errors: list[str] = []
    defects: set[str] = set()
    expected_total = sum(count for _, count in DYNAMIC_PROFILES)
    if len(frame_trajectories) != expected_total:
        errors.append(f"Expected {expected_total} continuous frames at {fps:.0f} Hz, got {len(frame_trajectories)}")
        defects.add("unverified_evidence")
    inv_dt2 = _finite_float(fps, "fps") ** 2
    by_profile: dict[str, list[Mapping[str, Any]]] = {name: [] for name, _ in DYNAMIC_PROFILES}
    for frame in frame_trajectories:
        pname = str(frame.get("profile", ""))
        if pname in by_profile:
            by_profile[pname].append(frame)
        else:
            errors.append(f"Unknown dynamic motion profile {pname!r}")
    max_accel = max_strain = 0.0
    total_magenta = total_swept_folds = 0
    profile_summary: dict[str, dict[str, Any]] = {}
    for pname, req_frames in DYNAMIC_PROFILES:
        frames = by_profile[pname]
        if len(frames) != req_frames:
            errors.append(f"Profile {pname}: expected {req_frames} frames, got {len(frames)}")
            defects.add("unverified_evidence")
        p_accel = p_strain = 0.0
        p_magenta = p_swept_folds = 0
        positions: list[list[tuple[float, float, float]]] = []
        for idx, frame in enumerate(frames):
            leaks = _resolve_magenta_count(frame)
            p_magenta, total_magenta = p_magenta + leaks, total_magenta + leaks
            verts_raw = frame.get("vertices")
            if not isinstance(verts_raw, Sequence) or not verts_raw:
                errors.append(f"{pname}[{idx}]: missing non-empty vertices array")
                defects.add("unverified_evidence")
                continue
            pts = [(_finite_float(v[0], "vx"), _finite_float(v[1], "vy"), _finite_float(v[2], "vz")) for v in verts_raw]
            positions.append(pts)
            for i0, i1, rest_len in frame.get("spring_edges", spring_edges):
                rlen = _finite_float(rest_len, "rest_length")
                if rlen > 1e-9:
                    p_strain = max(p_strain, abs(_vec3_dist(pts[int(i0)], pts[int(i1)]) - rlen) / rlen * 100.0)
        for t in range(1, len(positions) - 1):
            p0, p1, p2 = positions[t - 1], positions[t], positions[t + 1]
            if len(p0) != len(p1) or len(p1) != len(p2):
                errors.append(f"{pname}[{t}]: vertex count changed mid-trajectory")
                defects.add("broken_skin_weights")
                continue
            for v in range(len(p1)):
                a = tuple((p2[v][i] - 2.0 * p1[v][i] + p0[v][i]) * inv_dt2 for i in range(3))
                p_accel = max(p_accel, math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]))
        if triangles and len(positions) >= 2 and len({len(p) for p in positions}) == 1:
            fold_audit = audit_swept_folds_sequence(positions, triangles, rest_normals=rest_normals)
            p_swept_folds = int(fold_audit["swept_fold_count"])
            total_swept_folds += p_swept_folds
            if p_swept_folds > 0:
                errors.append(f"{pname}: {p_swept_folds} inter-frame swept cloth triangle fold(s)")
                defects.add("garment_poke_through_in_rom")
        max_accel, max_strain = max(max_accel, p_accel), max(max_strain, p_strain)
        if p_accel > max_accel_mps2:
            errors.append(f"{pname}: peak vertex acceleration {p_accel:.2f} m/s^2 > {max_accel_mps2:.1f} m/s^2")
            defects.add("broken_skin_weights")
        if p_strain > max_strain_pct:
            errors.append(f"{pname}: peak spring-edge strain {p_strain:.2f}% > {max_strain_pct:.1f}%")
            defects.add("broken_skin_weights")
        if p_magenta > 0:
            errors.append(f"{pname}: {p_magenta} leaked #FF00FF magenta pixels during dynamic motion")
            defects.add("garment_poke_through_in_rom")
        profile_summary[pname] = {"frames": len(frames), "max_vertex_accel_mps2": round(p_accel, 4), "max_spring_strain_pct": round(p_strain, 4), "magenta_pixels": p_magenta, "swept_fold_count": p_swept_folds}
    return {
        "schema_version": SCHEMA_VERSION, "status": "FAIL" if errors else "PASS", "fps": fps,
        "total_frames": len(frame_trajectories), "max_vertex_accel_mps2": round(max_accel, 4),
        "max_spring_strain_pct": round(max_strain, 4), "total_magenta_pixels": total_magenta,
        "swept_fold_count": total_swept_folds, "profiles": profile_summary, "errors": errors, "hard_cap_defects": sorted(defects),
    }


def run_blender_multi_lod_rom_audit(armature_obj: Any, body_lods: Mapping[str, Any], garment_lods: Mapping[str, Any], *, cull_mask_groups: Collection[str] = (), measure_visibility=None) -> dict[str, Any]:
    import bpy  # WHY(platform): Defer bpy import so modular_rom_audit runs on headless Linux CI without Blender.
    from mathutils.bvhtree import BVHTree

    deform_bones = {b.name for b in armature_obj.data.bones if getattr(b, "use_deform", True)} or set(CANONICAL_64_SET)
    observations: dict[str, dict[str, dict[str, Any]]] = {}
    vg_filters: dict[str, dict[str, Any]] = {}
    for lod in LOD_LEVELS:
        if lod not in body_lods or lod not in garment_lods:
            continue
        body_obj, garm_obj = body_lods[lod], garment_lods[lod]
        vg_filters[lod] = filter_deform_vertex_groups([g.name for g in garm_obj.vertex_groups], deform_bones)
        mask_idx = {g.index for g in garm_obj.vertex_groups if g.name in cull_mask_groups}
        observations[lod] = {}
        for pose_name in MODULAR_ROM_POSES_12:
            pose = apply_rom_pose(armature_obj, pose_name, mesh_obj=body_obj)
            deps = bpy.context.evaluated_depsgraph_get()
            b_ev, g_ev = body_obj.evaluated_get(deps).to_mesh(), garm_obj.evaluated_get(deps).to_mesh()
            try:
                tree = BVHTree.FromPolygons([body_obj.matrix_world @ v.co for v in b_ev.vertices], [tuple(t.vertices) for t in b_ev.loop_triangles], all_triangles=True)
                sdfs: list[float] = []
                for v in g_ev.vertices:
                    if any(g.group in mask_idx and g.weight > 0.5 for g in v.groups):
                        continue
                    pt = garm_obj.matrix_world @ v.co
                    hit, normal, _, dist = tree.find_nearest(pt)
                    if hit is not None and normal is not None:
                        sdfs.append((1.0 if (pt - hit).dot(normal) >= 0.0 else -1.0) * float(dist) * 1000.0)
                views = measure_visibility(lod, pose_name) if measure_visibility is not None else None
                if not views or not sdfs or pose.get("missing_bones"):
                    problems = []
                    if not views:
                        problems.append("missing visibility")
                    if not sdfs:
                        problems.append("missing clearance")
                    if pose.get("missing_bones"):
                        problems.append(f"missing bones {pose['missing_bones']}")
                    observations[lod][pose_name] = {"unverified": ", ".join(problems)}
                else:
                    observations[lod][pose_name] = {"camera_views": views, "non_masked_sdf_mm": sdfs}
            finally:
                body_obj.evaluated_get(deps).to_mesh_clear()
                garm_obj.evaluated_get(deps).to_mesh_clear()
        reset_pose(armature_obj, mesh_obj=body_obj)
    report = evaluate_multi_lod_rom(observations)
    report["vertex_group_filters"] = vg_filters
    return report


def _main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate Multi-LOD ROM and 120-frame dynamic audit JSON.")
    parser.add_argument("input_json", type=Path)
    payload = json.loads(parser.parse_args(argv).input_json.read_text(encoding="utf-8"))
    rom = evaluate_multi_lod_rom(payload["lod_observations"], fit_audits=payload.get("fit_audits", ()), joint_volume_areas=payload.get("joint_volume_areas"))
    out: dict[str, Any] = {"rom": rom}
    if "dynamic_120_frames" in payload:
        out["dynamic"] = evaluate_dynamic_120_frames(payload["dynamic_120_frames"], spring_edges=payload.get("spring_edges", ()), triangles=payload.get("triangles", ()))
    print(json.dumps(out, indent=2))
    return 0 if rom["status"] == "PASS" and out.get("dynamic", {}).get("status", "PASS") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(_main())
