#!/usr/bin/env python3
from __future__ import annotations

import argparse, json, math
from pathlib import Path
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = "1.0.0"
DEFAULT_FPS, DEFAULT_MAX_SLIDE_CM = 60.0, 1.0
DEFAULT_MAX_SINK_MM, DEFAULT_MAX_FLOAT_MM = 2.0, 2.0
DEFAULT_MAX_POS_MM, DEFAULT_MAX_ROT_DEG = 1.0, 0.5
STANDING_NEAR_M, STANDING_SPEED_MPS, FUKUCHI_MARGIN = 0.025, 0.25, 1.25
FUKUCHI_KNEE_BASE_DEG: dict[str, float] = {"walk": 5.34, "jog": 5.22, "stairs": 10.04}
MOVE_ALIAS: dict[str, str] = {
    "idle": "walk", "sit": "walk", "start": "walk", "stop": "walk", "turn": "walk",
    "walk": "walk", "jog": "jog", "run": "jog", "walkrun": "jog", "stairs": "stairs",
}
GROUNDED_MOVES = frozenset({"walk", "idle", "stairs", "sit", "start", "stop", "turn"})
_SLIDE_DIRS = tuple((math.cos(i * math.pi / 32.0), math.sin(i * math.pi / 32.0)) for i in range(32))

def _is_finite(v: Any) -> bool: return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(float(v))
def _req_float(v: Any, name: str, *, lo: float | None = None, hi: float | None = None) -> float:
    if not _is_finite(v): raise ValueError(f"{name} must be finite, got {v!r}")
    fv = float(v)
    if (lo is not None and fv < lo) or (hi is not None and fv > hi): raise ValueError(f"{name}={fv} out of bounds [{lo}, {hi}]")
    return fv
def _vec3(raw: Any, label: str) -> tuple[float, float, float]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 3: raise ValueError(f"{label} must be a 3-element numeric vector")
    return (_req_float(raw[0], f"{label}[0]"), _req_float(raw[1], f"{label}[1]"), _req_float(raw[2], f"{label}[2]"))
def _sub3(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]: return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _dot3(a: tuple[float, float, float], b: tuple[float, float, float]) -> float: return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _cross3(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]: return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def _norm3(a: tuple[float, float, float]) -> float: return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
def _lerp3(a: tuple[float, float, float], b: tuple[float, float, float], t: float) -> tuple[float, float, float]: return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)
def fukuchi_knee_ceiling_deg(move: str) -> float: return round(FUKUCHI_KNEE_BASE_DEG[MOVE_ALIAS.get(move.strip().lower(), "walk")] * FUKUCHI_MARGIN, 4)


def ground_height_at(ground: Any, x: float, z: float) -> float:
    if _is_finite(ground): return float(ground)
    if not isinstance(ground, Mapping): return 0.0
    base = _req_float(ground.get("floor", 0.0), "ground.floor")
    slope = ground.get("slope_xz")
    if isinstance(slope, (list, tuple)) and len(slope) == 2:
        base += _req_float(slope[0], "ground.slope_xz[0]") * x + _req_float(slope[1], "ground.slope_xz[1]") * z
    for idx, step in enumerate(ground.get("steps") or ()):
        if not isinstance(step, Mapping): continue
        xr, zr, top = step.get("x"), step.get("z"), _req_float(step.get("top", base), f"ground.steps[{idx}].top")
        if isinstance(xr, (list, tuple)) and len(xr) == 2 and isinstance(zr, (list, tuple)) and len(zr) == 2 and float(xr[0]) <= x <= float(xr[1]) and float(zr[0]) <= z <= float(zr[1]):
            base = max(base, top)
    return base


def _contact_runs(flags: Sequence[bool]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    start: int | None = None
    for idx, flag in enumerate(flags):
        if flag and start is None: start = idx
        elif not flag and start is not None: out.append((start, idx)); start = None
    if start is not None: out.append((start, len(flags)))
    return out


def _xz_diameter_m(points: Sequence[tuple[float, float, float]]) -> float:
    m = len(points)
    if m < 2: return 0.0
    if m <= 128:
        best_sq = 0.0
        for i in range(m):
            xi, zi = points[i][0], points[i][2]
            for j in range(i + 1, m):
                d2 = (points[j][0] - xi) ** 2 + (points[j][2] - zi) ** 2
                if d2 > best_sq: best_sq = d2
        return math.sqrt(best_sq)
    return max(max(p[0] * dx + p[2] * dz for p in points) - min(p[0] * dx + p[2] * dz for p in points) for dx, dz in _SLIDE_DIRS)


def _extract_foot_probes(frames: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, list[tuple[float, float, float]]]]:
    first_feet = frames[0].get("feet")
    if not isinstance(first_feet, Mapping) or not first_feet: raise ValueError("Each clip frame must provide a non-empty 'feet' mapping")
    probes: dict[str, dict[str, list[tuple[float, float, float]]]] = {}
    for side, raw_side in first_feet.items():
        if isinstance(raw_side, Mapping): zones = sorted(raw_side.keys())
        elif isinstance(raw_side, (list, tuple)) and len(raw_side) == 3 and _is_finite(raw_side[0]): zones = ["sole"]
        else: raise ValueError(f"Unsupported feet[{side!r}] format in frame 0")
        probes[str(side)] = {z: [] for z in zones}
    for f_idx, frame in enumerate(frames):
        feet = frame.get("feet")
        if not isinstance(feet, Mapping): raise ValueError(f"Frame {f_idx} missing 'feet' mapping")
        for side, zmap in probes.items():
            raw_side = feet.get(side)
            if list(zmap) == ["sole"] and isinstance(raw_side, (list, tuple)) and len(raw_side) == 3:
                zmap["sole"].append(_vec3(raw_side, f"frames[{f_idx}].feet.{side}"))
            elif isinstance(raw_side, Mapping):
                for z in zmap:
                    if z not in raw_side: raise ValueError(f"Frame {f_idx} missing feet.{side}.{z}")
                    zmap[z].append(_vec3(raw_side[z], f"frames[{f_idx}].feet.{side}.{z}"))
            else: raise ValueError(f"Frame {f_idx} inconsistent feet.{side}")
    return probes


def _densify_half_steps(pts: Sequence[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    out: list[tuple[float, float, float]] = []
    for i in range(len(pts) - 1): out.extend((pts[i], _lerp3(pts[i], pts[i + 1], 0.5)))
    out.append(pts[-1])
    return out


def _extract_knee_bends_deg(frames: Sequence[Mapping[str, Any]]) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    sample = frames[0]
    if isinstance(sample.get("knee_bend_deg"), Mapping):
        for side in sorted(str(k) for k in sample["knee_bend_deg"]):
            out[side] = [_req_float(f["knee_bend_deg"][side], f"frames[{i}].knee_bend_deg.{side}") for i, f in enumerate(frames)]
        return out
    if isinstance(sample.get("joints"), Mapping):
        j0 = sample["joints"]
        for side, keys in (("left", ("LeftUpperLeg", "LeftLowerLeg", "LeftFoot")), ("right", ("RightUpperLeg", "RightLowerLeg", "RightFoot"))):
            if all(k in j0 for k in keys):
                series: list[float] = []
                for i, f in enumerate(frames):
                    jm = f.get("joints")
                    if not isinstance(jm, Mapping): raise ValueError(f"Frame {i} missing 'joints'")
                    hip, knee, ankle = (_vec3(jm[k], f"frames[{i}].joints.{k}") for k in keys)
                    thigh, shank = _sub3(knee, hip), _sub3(ankle, knee)
                    series.append(math.degrees(math.atan2(_norm3(_cross3(thigh, shank)), _dot3(thigh, shank))))
                out[side] = series
    return out


def audit_clip(
    clip_data: Mapping[str, Any], *, move: str | None = None, fps: float | None = None,
    max_slide_cm: float = DEFAULT_MAX_SLIDE_CM, max_sink_mm: float = DEFAULT_MAX_SINK_MM,
    max_float_mm: float = DEFAULT_MAX_FLOAT_MM, knee_ceil_deg: float | None = None,
) -> dict[str, Any]:
    if not isinstance(clip_data, Mapping) or not isinstance(clip_data.get("frames"), list) or len(clip_data["frames"]) < 3:
        raise ValueError("clip_data.frames must be a list of at least 3 frames")
    frames = clip_data["frames"]
    eff_fps = _req_float(fps if fps is not None else clip_data.get("fps", DEFAULT_FPS), "fps", lo=1.0)
    eff_move = str(move if move is not None else clip_data.get("move", "walk")).strip().lower() or "walk"
    slide_lim_cm, sink_lim_mm, float_lim_mm = _req_float(max_slide_cm, "max_slide_cm", lo=0.0), _req_float(max_sink_mm, "max_sink_mm", lo=0.0), _req_float(max_float_mm, "max_float_mm", lo=0.0)
    knee_lim = _req_float(knee_ceil_deg, "knee_ceil_deg", lo=0.0) if knee_ceil_deg is not None else fukuchi_knee_ceiling_deg(eff_move)
    contact_tol_m, ground = max(sink_lim_mm, float_lim_mm) / 1000.0, clip_data.get("ground", clip_data.get("floor", 0.0))

    probes = _extract_foot_probes(frames)
    n_frames, dt_half, n_dense = len(frames), 0.5 / eff_fps, 2 * len(frames) - 1
    max_sink_found_mm = max_slide_found_cm = max_stand_float_mm = 0.0
    worst_slide_detail = ""
    side_touch_dense: dict[str, list[bool]] = {}
    side_min_h_dense: dict[str, list[float]] = {}

    for side, zmap in probes.items():
        dense_touch, dense_min_h, dense_stand = [False] * n_dense, [float("inf")] * n_dense, [False] * n_dense
        for zone, pts in zmap.items():
            d_pts = _densify_half_steps(pts)
            d_h = [p[1] - ground_height_at(ground, p[0], p[2]) for p in d_pts]
            d_c = [h <= contact_tol_m for h in d_h]
            for i, h_val in enumerate(d_h):
                if -h_val * 1000.0 > max_sink_found_mm: max_sink_found_mm = -h_val * 1000.0
                if h_val < dense_min_h[i]: dense_min_h[i] = h_val
                if d_c[i]: dense_touch[i] = True
                lo_i, hi_i = max(0, i - 1), min(n_dense - 1, i + 1)
                if h_val < STANDING_NEAR_M and (_norm3(_sub3(d_pts[hi_i], d_pts[lo_i])) / (dt_half * max(1, hi_i - lo_i))) < STANDING_SPEED_MPS:
                    dense_stand[i] = True
            for a, b in _contact_runs(d_c):
                diam_cm = _xz_diameter_m(d_pts[a:b]) * 100.0
                if diam_cm > max_slide_found_cm: max_slide_found_cm, worst_slide_detail = diam_cm, f"{side}.{zone} f{a / 2.0:.1f}-{(b - 1) / 2.0:.1f}"
        dilated = [any(dense_touch[max(0, i - 4) : min(n_dense, i + 5)]) for i in range(n_dense)]
        for i in range(n_dense):
            if dense_stand[i] and not dilated[i] and dense_min_h[i] * 1000.0 > max_stand_float_mm: max_stand_float_mm = dense_min_h[i] * 1000.0
        side_touch_dense[side], side_min_h_dense[side] = dense_touch, dense_min_h

    planted_mismatches = sum(1 for f_idx, frame in enumerate(frames) if isinstance(frame.get("planted"), Mapping) for side, claimed in frame["planted"].items() if claimed is True and side in side_min_h_dense and side_min_h_dense[side][2 * f_idx] > contact_tol_m)
    airborne_samples, max_grounded_air_mm = 0, 0.0
    if eff_move in GROUNDED_MOVES:
        for i in range(n_dense):
            if not any(side_touch_dense[s][i] for s in side_touch_dense):
                airborne_samples += 1
                max_grounded_air_mm = max(max_grounded_air_mm, min(side_min_h_dense[s][i] for s in side_min_h_dense) * 1000.0)
    effective_float_mm = max(max_stand_float_mm, max_grounded_air_mm)

    fps_scale, max_knee_delta_deg, worst_knee = (60.0 / eff_fps) ** 2, 0.0, ""
    for side, series in _extract_knee_bends_deg(frames).items():
        for i in range(1, len(series) - 1):
            d2 = abs(series[i + 1] - 2.0 * series[i] + series[i - 1]) * fps_scale
            if d2 > max_knee_delta_deg: max_knee_delta_deg, worst_knee = d2, f"{side}@f{i}"

    checks: list[dict[str, Any]] = [
        {"rule": "foot_slide_cm", "value": round(max_slide_found_cm, 4), "limit": f"<= {slide_lim_cm}", "ok": max_slide_found_cm <= slide_lim_cm, "detail": worst_slide_detail},
        {"rule": "ground_sink_mm", "value": round(max_sink_found_mm, 4), "limit": f"<= {sink_lim_mm}", "ok": max_sink_found_mm <= sink_lim_mm, "detail": ""},
        {"rule": "ground_float_mm", "value": round(effective_float_mm, 4), "limit": f"<= {float_lim_mm}", "ok": effective_float_mm <= float_lim_mm and planted_mismatches == 0, "detail": f"airborne_samples={airborne_samples} planted_mismatches={planted_mismatches}"},
        {"rule": "knee_bend_speed_deg", "value": round(max_knee_delta_deg, 4), "limit": f"<= {knee_lim}", "ok": max_knee_delta_deg <= knee_lim, "detail": worst_knee or "no_knee_data"},
    ]
    grf_y_vals = [_req_float(f["grf_y_bw"], f"frames[{i}].grf_y_bw") for i, f in enumerate(frames) if "grf_y_bw" in f]
    if grf_y_vals: checks.append({"rule": "grf_non_pull_bw", "value": round(min(grf_y_vals), 4), "limit": ">= -0.03", "ok": min(grf_y_vals) >= -0.03, "detail": ""})
    failures = [f"{c['rule']}: {c['value']} violates {c['limit']} ({c['detail']})" for c in checks if not c["ok"]]
    return {
        "schema_version": SCHEMA_VERSION, "command": "audit-clip", "valid": True, "verdict": "PASS" if not failures else "FAIL",
        "move": eff_move, "fps": eff_fps, "frame_count": n_frames,
        "metrics": {"max_slide_cm": round(max_slide_found_cm, 4), "max_sink_mm": round(max_sink_found_mm, 4), "max_float_mm": round(effective_float_mm, 4), "max_knee_delta_deg": round(max_knee_delta_deg, 4), "knee_ceiling_deg": knee_lim, "airborne_samples": airborne_samples, "planted_mismatches": planted_mismatches},
        "checks": checks, "failures": failures,
    }


def _quat_norm(raw: Any, label: str) -> tuple[float, float, float, float]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 4: raise ValueError(f"{label} must be a 4-element quaternion [x, y, z, w]")
    q = tuple(_req_float(v, f"{label}[{i}]") for i, v in enumerate(raw))
    mag = math.sqrt(sum(c * c for c in q))
    if mag < 1e-8: raise ValueError(f"{label} has near-zero norm")
    return (q[0] / mag, q[1] / mag, q[2] / mag, q[3] / mag)


def _quat_mul(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    return (a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0], a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2])


def _quat_angle_deg(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    return math.degrees(2.0 * math.acos(min(1.0, abs(sum(x * y for x, y in zip(a, b))))))


def _quat_slerp(a: tuple[float, float, float, float], b: tuple[float, float, float, float], t: float) -> tuple[float, float, float, float]:
    dot = sum(x * y for x, y in zip(a, b))
    if dot < 0.0: b, dot = (-b[0], -b[1], -b[2], -b[3]), -dot
    if dot > 0.999999:
        out = tuple(a[i] + (b[i] - a[i]) * t for i in range(4))
        mag = math.sqrt(sum(c * c for c in out))
        return (out[0] / mag, out[1] / mag, out[2] / mag, out[3] / mag)
    theta = math.acos(min(1.0, dot))
    w0, w1 = math.sin((1.0 - t) * theta) / math.sin(theta), math.sin(t * theta) / math.sin(theta)
    return (w0 * a[0] + w1 * b[0], w0 * a[1] + w1 * b[1], w0 * a[2] + w1 * b[2], w0 * a[3] + w1 * b[3])


def _frame_joints_local(frame: Mapping[str, Any], label: str) -> dict[str, tuple[float, float, float]]:
    joints = frame.get("joints")
    if not isinstance(joints, Mapping) or not joints: raise ValueError(f"{label} missing non-empty 'joints'")
    raw_root = frame.get("root_pos")
    rx, rz = (_vec3(raw_root, f"{label}.root_pos")[0], _vec3(raw_root, f"{label}.root_pos")[2]) if raw_root is not None else (0.0, 0.0)
    return {str(n): (v[0] - rx, v[1], v[2] - rz) for n, val in joints.items() for v in (_vec3(val, f"{label}.joints.{n}"),)}


def _frame_quats(frame: Mapping[str, Any], label: str) -> dict[str, tuple[float, float, float, float]]:
    rots = frame.get("rotations")
    return {str(n): _quat_norm(v, f"{label}.rotations.{n}") for n, v in rots.items()} if isinstance(rots, Mapping) else {}


def audit_transition(
    source_clip: Mapping[str, Any], target_clip: Mapping[str, Any], *,
    source_frame: int = -1, target_frame: int = 0, max_pos_mm: float = DEFAULT_MAX_POS_MM, max_rot_deg: float = DEFAULT_MAX_ROT_DEG,
) -> dict[str, Any]:
    sf, tf = source_clip.get("frames"), target_clip.get("frames")
    if not isinstance(sf, list) or len(sf) < 2 or not isinstance(tf, list) or len(tf) < 2:
        raise ValueError("Both source and target clips require at least 2 frames for half-frame seam verification")
    pos_lim, rot_lim = _req_float(max_pos_mm, "max_pos_mm", lo=0.0), _req_float(max_rot_deg, "max_rot_deg", lo=0.0)
    si, ti = (source_frame if source_frame >= 0 else len(sf) + source_frame), (target_frame if target_frame >= 0 else len(tf) + target_frame)
    if not (1 <= si < len(sf)) or not (0 <= ti < len(tf) - 1):
        raise ValueError(f"Join indices out of half-frame range: source={si}/{len(sf)}, target={ti}/{len(tf)}")

    sp_prev, sp_join = _frame_joints_local(sf[si - 1], "source[prev]"), _frame_joints_local(sf[si], "source[join]")
    tp_join, tp_next = _frame_joints_local(tf[ti], "target[join]"), _frame_joints_local(tf[ti + 1], "target[next]")
    shared_joints = sorted(set(sp_join) & set(tp_join))
    if not shared_joints: raise ValueError("No overlapping joint names between source and target clips")
    int_pos_mm, half_pos_mm, worst_pos = 0.0, 0.0, ""
    for j in shared_joints:
        gap = _norm3(_sub3(sp_join[j], tp_join[j])) * 1000.0
        if gap > int_pos_mm: int_pos_mm, worst_pos = gap, j
        h_mm = _norm3(_sub3(_lerp3(sp_prev[j], sp_join[j], 1.5), _lerp3(tp_join[j], tp_next[j], 0.5))) * 1000.0
        if h_mm > half_pos_mm: half_pos_mm, worst_pos = h_mm, f"{j}@half"

    sq_prev, sq_join = _frame_quats(sf[si - 1], "source[prev]"), _frame_quats(sf[si], "source[join]")
    tq_join, tq_next = _frame_quats(tf[ti], "target[join]"), _frame_quats(tf[ti + 1], "target[next]")
    shared_rots = sorted(set(sq_join) & set(tq_join) & set(sq_prev) & set(tq_next))
    int_rot_deg, half_rot_deg, worst_rot, ident = 0.0, 0.0, "", (0.0, 0.0, 0.0, 1.0)
    for j in shared_rots:
        ang = _quat_angle_deg(sq_join[j], tq_join[j])
        if ang > int_rot_deg: int_rot_deg, worst_rot = ang, j
        q_step = _quat_mul(sq_join[j], (-sq_prev[j][0], -sq_prev[j][1], -sq_prev[j][2], sq_prev[j][3]))
        h_ang = _quat_angle_deg(_quat_mul(_quat_slerp(ident, q_step, 0.5), sq_join[j]), _quat_slerp(tq_join[j], tq_next[j], 0.5))
        if h_ang > half_rot_deg: half_rot_deg, worst_rot = h_ang, f"{j}@half"

    checks = [
        {"rule": "seam_pos_mm", "value": round(int_pos_mm, 4), "limit": f"<= {pos_lim}", "ok": int_pos_mm <= pos_lim, "detail": worst_pos},
        {"rule": "half_frame_pos_mm", "value": round(half_pos_mm, 4), "limit": f"<= {pos_lim}", "ok": half_pos_mm <= pos_lim, "detail": worst_pos},
        {"rule": "seam_rot_deg", "value": round(int_rot_deg, 4), "limit": f"<= {rot_lim}", "ok": int_rot_deg <= rot_lim, "detail": worst_rot},
        {"rule": "half_frame_rot_deg", "value": round(half_rot_deg, 4), "limit": f"<= {rot_lim}", "ok": half_rot_deg <= rot_lim, "detail": worst_rot},
    ]
    failures = [f"{c['rule']}: {c['value']} violates {c['limit']} ({c['detail']})" for c in checks if not c["ok"]]
    return {
        "schema_version": SCHEMA_VERSION, "command": "audit-transition", "valid": True, "verdict": "PASS" if not failures else "FAIL",
        "source_frame": si, "target_frame": ti, "joints_checked": len(shared_joints), "rotations_checked": len(shared_rots),
        "metrics": {"seam_pos_mm": round(int_pos_mm, 4), "half_frame_pos_mm": round(half_pos_mm, 4), "seam_rot_deg": round(int_rot_deg, 4), "half_frame_rot_deg": round(half_rot_deg, 4)},
        "checks": checks, "failures": failures,
    }


def _load_json(path: str | Path) -> dict[str, Any]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict): raise ValueError(f"{path}: expected top-level JSON object")
    return raw


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="locomotion_oracle.py", description="Zero-shared-code biomechanical locomotion clip and half-frame seam continuity oracle.")
    sub = p.add_subparsers(dest="command", required=True)
    pc = sub.add_parser("audit-clip", help="Audit a JSON locomotion trace for slide, sink/float, and Fukuchi knee ceilings.")
    pc.add_argument("clip_json"); pc.add_argument("--move", default=None); pc.add_argument("--fps", type=float, default=None)
    pc.add_argument("--max-slide-cm", type=float, default=DEFAULT_MAX_SLIDE_CM); pc.add_argument("--max-sink-mm", type=float, default=DEFAULT_MAX_SINK_MM)
    pc.add_argument("--max-float-mm", type=float, default=DEFAULT_MAX_FLOAT_MM); pc.add_argument("--knee-ceil-deg", type=float, default=None); pc.add_argument("--out-json", default=None)
    pt = sub.add_parser("audit-transition", help="Audit integer and half-frame seam continuity between two clips.")
    pt.add_argument("source_json"); pt.add_argument("target_json"); pt.add_argument("--source-frame", type=int, default=-1); pt.add_argument("--target-frame", type=int, default=0)
    pt.add_argument("--max-pos-mm", type=float, default=DEFAULT_MAX_POS_MM); pt.add_argument("--max-rot-deg", type=float, default=DEFAULT_MAX_ROT_DEG); pt.add_argument("--out-json", default=None)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    if args.command == "audit-clip":
        report = audit_clip(_load_json(args.clip_json), move=args.move, fps=args.fps, max_slide_cm=args.max_slide_cm, max_sink_mm=args.max_sink_mm, max_float_mm=args.max_float_mm, knee_ceil_deg=args.knee_ceil_deg)
    else:
        report = audit_transition(_load_json(args.source_json), _load_json(args.target_json), source_frame=args.source_frame, target_frame=args.target_frame, max_pos_mm=args.max_pos_mm, max_rot_deg=args.max_rot_deg)
    if args.out_json:
        out = Path(args.out_json); out.parent.mkdir(parents=True, exist_ok=True); out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
