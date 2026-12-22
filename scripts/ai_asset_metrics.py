from __future__ import annotations

import math
from typing import Any, Callable

METRIC_FAMILIES: tuple[str, ...] = (
    "silhouette_iou", "chamfer_normal", "atlasfield_topology", "quadloom_retopo", "uv_packing",
    "relighting_delta", "rig_lbs_weights", "manybody_motion", "engine_import", "cost_per_accepted_asset",
)
REFERENCE_CATEGORIES: tuple[str, ...] = (
    "hard_surface_prop", "architectural_module", "organic_object",
    "humanoid_character", "creature", "clothing_accessories",
)
MAX_FOOT_SLIDE_CM = 1.0
MAX_LBS_INFLUENCES = 4
SUPPORTED_ENGINES: tuple[str, ...] = ("godot", "unity", "unreal", "web", "custom")
QUADLOOM_ROLES: tuple[str, ...] = ("planner", "constructor", "critic")
QUADLOOM_ID_KEYS: tuple[str, ...] = ("agent_id", "actor_id", "worker_id", "instance_id", "id")

DEFAULT_THRESHOLDS: dict[str, dict[str, Any]] = {
    "silhouette_iou": {"min_iou": 0.85},
    "chamfer_normal": {"max_chamfer_distance": 0.02, "min_normal_cosine": 0.85},
    "atlasfield_topology": {"max_false_bridges": 0, "max_detached_shells": 0, "min_uv_seam_continuity": 0.95},
    "quadloom_retopo": {"min_role_score": 0.75, "min_edge_flow": 0.80, "max_irregular_valence_ratio": 0.15, "min_flexion_loop_coverage": 0.90},
    "uv_packing": {"max_uv_overlap_ratio": 0.005, "max_geodesic_distortion": 0.15, "max_texel_density_cv": 0.20, "max_texel_density_range": 2.0},
    "relighting_delta": {"max_albedo_delta": 0.08, "max_normal_delta": 0.10},
    "rig_lbs_weights": {"max_joint_count": 256, "max_influences": MAX_LBS_INFLUENCES, "max_unnormalized_vertex_ratio": 0.001},
    "manybody_motion": {"max_foot_slide_cm": MAX_FOOT_SLIDE_CM, "max_interpenetration_ratio": 0.01, "max_root_drift_cm": 5.0, "min_contact_locking_ratio": 0.95},
    "engine_import": {"max_import_errors": 0, "max_import_warnings": 5, "max_draw_calls": 64, "max_material_count": 16},
    "cost_per_accepted_asset": {},
}

def _is_num(v: Any) -> bool: return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
def _is_int(v: Any) -> bool: return isinstance(v, int) and not isinstance(v, bool)
def _clamp01(v: float) -> float: return 0.0 if v <= 0.0 else (1.0 if v >= 1.0 else v)
def _inv1(v: int | None) -> float: return 1.0 / (1.0 + v) if v is not None else 0.0
def _hi_ok(val: float | int | None, cap: float | int | None, key: str, errs: list[str]) -> None:
    if val is not None and cap is not None and val > cap: errs.append(f"above_threshold:{key}")
def _lo_ok(val: float | int | None, floor: float | int | None, key: str, errs: list[str]) -> None:
    if val is not None and floor is not None and val < floor: errs.append(f"below_threshold:{key}")

def _prep(family: str, data: Any, thresholds: dict[str, Any] | None) -> tuple[dict[str, Any] | None, dict[str, Any], list[str]]:
    errs: list[str] = []
    cfg = dict(DEFAULT_THRESHOLDS[family])
    if thresholds is not None:
        if isinstance(thresholds, dict): cfg.update(thresholds)
        else: errs.append("invalid_thresholds_object")
    return (data if isinstance(data, dict) else None), cfg, errs

def _req_num(d: dict[str, Any], k: str, errs: list[str], *, lo: float | None = None, hi: float | None = None) -> float | None:
    if k not in d: errs.append(f"missing:{k}"); return None
    v = d[k]
    if not _is_num(v): errs.append(f"invalid_number:{k}"); return None
    fv = float(v)
    if (lo is not None and fv < lo) or (hi is not None and fv > hi): errs.append(f"out_of_range:{k}"); return None
    return fv

def _req_int(d: dict[str, Any], k: str, errs: list[str], *, lo: int = 0, hi: int | None = None) -> int | None:
    if k not in d: errs.append(f"missing:{k}"); return None
    v = d[k]
    if not _is_int(v): errs.append(f"invalid_int:{k}"); return None
    if v < lo or (hi is not None and v > hi): errs.append(f"out_of_range:{k}"); return None
    return v

def _thr_num(cfg: dict[str, Any], k: str, errs: list[str], *, lo: float | None = None, hi: float | None = None) -> float | None:
    v = cfg.get(k)
    if not _is_num(v) or (lo is not None and float(v) < lo) or (hi is not None and float(v) > hi):
        errs.append(f"invalid_threshold:{k}"); return None
    return float(v)

def _thr_int(cfg: dict[str, Any], k: str, errs: list[str], *, lo: int = 0, hi: int | None = None) -> int | None:
    v = cfg.get(k)
    if not _is_int(v) or v < lo or (hi is not None and v > hi):
        errs.append(f"invalid_threshold:{k}"); return None
    return v

def _result(family: str, score: float, metrics: dict[str, Any], used: dict[str, Any], errs: list[str]) -> dict[str, Any]:
    passed = not errs
    return {
        "family": family, "status": "PASS" if passed else "FAIL", "passed": passed,
        "score": round(_clamp01(score), 6) if _is_num(score) else 0.0,
        "metrics": metrics, "thresholds": used, "errors": errs,
    }

def evaluate_silhouette_iou(data: Any, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    doc, cfg, errs = _prep("silhouette_iou", data, thresholds)
    if doc is None: return _result("silhouette_iou", 0.0, {}, cfg, ["invalid_payload"])
    min_iou = _thr_num(cfg, "min_iou", errs, lo=0.0, hi=1.0)
    iou: float | None = None
    if "iou" in doc:
        iou = _req_num(doc, "iou", errs, lo=0.0, hi=1.0)
    elif "intersection" in doc and "union" in doc:
        inter, union = _req_num(doc, "intersection", errs, lo=0.0), _req_num(doc, "union", errs, lo=0.0)
        if inter is not None and union is not None and union > 0.0 and inter <= union: iou = inter / union
        else: errs.append("invalid_intersection_union")
    else:
        errs.append("missing:iou")
    _lo_ok(iou, min_iou, "iou", errs)
    return _result("silhouette_iou", iou or 0.0, {"iou": iou}, cfg, errs)

def evaluate_chamfer_normal(data: Any, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    doc, cfg, errs = _prep("chamfer_normal", data, thresholds)
    if doc is None: return _result("chamfer_normal", 0.0, {}, cfg, ["invalid_payload"])
    max_cd = _thr_num(cfg, "max_chamfer_distance", errs, lo=0.0)
    min_nc = _thr_num(cfg, "min_normal_cosine", errs, lo=-1.0, hi=1.0)
    cd, nc = _req_num(doc, "chamfer_distance", errs, lo=0.0), _req_num(doc, "normal_cosine", errs, lo=-1.0, hi=1.0)
    _hi_ok(cd, max_cd, "chamfer_distance", errs); _lo_ok(nc, min_nc, "normal_cosine", errs)
    cd_s = ((1.0 if cd == 0.0 else 0.0) if max_cd == 0.0 else _clamp01(1.0 - cd / (2.0 * max_cd))) if (cd is not None and max_cd is not None) else 0.0
    return _result("chamfer_normal", 0.5 * (cd_s + (_clamp01(nc) if nc is not None else 0.0)), {"chamfer_distance": cd, "normal_cosine": nc}, cfg, errs)

def evaluate_atlasfield_topology(data: Any, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    doc, cfg, errs = _prep("atlasfield_topology", data, thresholds)
    if doc is None: return _result("atlasfield_topology", 0.0, {}, cfg, ["invalid_payload"])
    max_b, max_s = _thr_int(cfg, "max_false_bridges", errs), _thr_int(cfg, "max_detached_shells", errs)
    min_uv = _thr_num(cfg, "min_uv_seam_continuity", errs, lo=0.0, hi=1.0)
    bridges, shells = _req_int(doc, "false_bridge_count", errs), _req_int(doc, "detached_shell_count", errs)
    cont = _req_num(doc, "uv_seam_continuity_ratio", errs, lo=0.0, hi=1.0)
    _hi_ok(bridges, max_b, "false_bridge_count", errs); _hi_ok(shells, max_s, "detached_shell_count", errs)
    _lo_ok(cont, min_uv, "uv_seam_continuity_ratio", errs)
    score = (_inv1(bridges) + _inv1(shells) + (cont or 0.0)) / 3.0
    return _result("atlasfield_topology", score, {"false_bridge_count": bridges, "detached_shell_count": shells, "uv_seam_continuity_ratio": cont}, cfg, errs)

def _extract_role_id(entry: dict[str, Any]) -> str | None:
    for key in QUADLOOM_ID_KEYS:
        val = entry.get(key)
        if isinstance(val, str) and val.strip(): return "".join(val.casefold().split())
    return None

def evaluate_quadloom_retopo(data: Any, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    doc, cfg, errs = _prep("quadloom_retopo", data, thresholds)
    if doc is None: return _result("quadloom_retopo", 0.0, {}, cfg, ["invalid_payload"])
    min_rs = _thr_num(cfg, "min_role_score", errs, lo=0.0, hi=1.0)
    min_ef = _thr_num(cfg, "min_edge_flow", errs, lo=0.0, hi=1.0)
    max_iv = _thr_num(cfg, "max_irregular_valence_ratio", errs, lo=0.0, hi=1.0)
    min_fl = _thr_num(cfg, "min_flexion_loop_coverage", errs, lo=0.0, hi=1.0)
    rs_flag = doc.get("roles_separated")
    if (rs_flag is not None and (not isinstance(rs_flag, bool) or not rs_flag)) or doc.get("collapsed") is True: errs.append("quadloom_roles_collapsed")
    roles_raw, role_scores, role_ids = doc.get("roles"), {}, {}
    if not isinstance(roles_raw, dict):
        errs.append("quadloom_roles_missing")
    else:
        for role in QUADLOOM_ROLES:
            entry = roles_raw.get(role)
            if not isinstance(entry, dict):
                errs.append(f"missing_role:{role}"); role_scores[role] = role_ids[role] = None; continue
            rs = _req_num(entry, "score", errs, lo=0.0, hi=1.0)
            _lo_ok(rs, min_rs, f"role_score:{role}", errs)
            rid = _extract_role_id(entry)
            if rid is None: errs.append(f"missing_role_id:{role}")
            role_scores[role], role_ids[role] = rs, rid
        valid_ids = [rid for rid in role_ids.values() if rid is not None]
        if len(valid_ids) == len(QUADLOOM_ROLES) and len(set(valid_ids)) != len(QUADLOOM_ROLES):
            errs.append("quadloom_roles_collapsed")
    ef, iv, fl = _req_num(doc, "edge_flow_score", errs, lo=0.0, hi=1.0), _req_num(doc, "irregular_valence_ratio", errs, lo=0.0, hi=1.0), _req_num(doc, "flexion_loop_coverage", errs, lo=0.0, hi=1.0)
    _lo_ok(ef, min_ef, "edge_flow_score", errs); _hi_ok(iv, max_iv, "irregular_valence_ratio", errs); _lo_ok(fl, min_fl, "flexion_loop_coverage", errs)
    parts = [*[role_scores.get(r) or 0.0 for r in QUADLOOM_ROLES], ef or 0.0, (1.0 - iv) if iv is not None else 0.0, fl or 0.0]
    distinct = len({v for v in role_ids.values() if v}) == len(QUADLOOM_ROLES)
    return _result("quadloom_retopo", sum(parts) / len(parts), {"role_scores": role_scores, "roles_distinct": distinct, "edge_flow_score": ef, "irregular_valence_ratio": iv, "flexion_loop_coverage": fl}, cfg, errs)

def evaluate_uv_packing(data: Any, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    doc, cfg, errs = _prep("uv_packing", data, thresholds)
    if doc is None: return _result("uv_packing", 0.0, {}, cfg, ["invalid_payload"])
    max_ov, max_gd = _thr_num(cfg, "max_uv_overlap_ratio", errs, lo=0.0, hi=1.0), _thr_num(cfg, "max_geodesic_distortion", errs, lo=0.0)
    max_cv, max_rng = _thr_num(cfg, "max_texel_density_cv", errs, lo=0.0), _thr_num(cfg, "max_texel_density_range", errs, lo=1.0)
    ov, gd, cv = _req_num(doc, "uv_overlap_ratio", errs, lo=0.0, hi=1.0), _req_num(doc, "geodesic_distortion", errs, lo=0.0), _req_num(doc, "texel_density_cv", errs, lo=0.0)
    td_range: float | None = None
    if "texel_density_min" in doc or "texel_density_max" in doc:
        td_min, td_max = _req_num(doc, "texel_density_min", errs, lo=0.0), _req_num(doc, "texel_density_max", errs, lo=0.0)
        if td_min is not None and td_max is not None:
            if td_min <= 0.0 or td_max < td_min: errs.append("invalid_texel_density_range")
            else: td_range = td_max / td_min; _hi_ok(td_range, max_rng, "texel_density_range", errs)
    _hi_ok(ov, max_ov, "uv_overlap_ratio", errs); _hi_ok(gd, max_gd, "geodesic_distortion", errs); _hi_ok(cv, max_cv, "texel_density_cv", errs)
    score = (((1.0 - ov) if ov is not None else 0.0) + (_clamp01(1.0 - gd) if gd is not None else 0.0) + (_clamp01(1.0 - cv) if cv is not None else 0.0)) / 3.0
    return _result("uv_packing", score, {"uv_overlap_ratio": ov, "geodesic_distortion": gd, "texel_density_cv": cv, "texel_density_range": td_range}, cfg, errs)

def evaluate_relighting_delta(data: Any, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    doc, cfg, errs = _prep("relighting_delta", data, thresholds)
    if doc is None: return _result("relighting_delta", 0.0, {}, cfg, ["invalid_payload"])
    max_a, max_n = _thr_num(cfg, "max_albedo_delta", errs, lo=0.0), _thr_num(cfg, "max_normal_delta", errs, lo=0.0)
    a_d, n_d = _req_num(doc, "albedo_max_delta", errs, lo=0.0), _req_num(doc, "normal_max_delta", errs, lo=0.0)
    rig_count = _req_int(doc, "rig_count", errs, lo=2) if "rig_count" in doc else None
    _hi_ok(a_d, max_a, "albedo_max_delta", errs); _hi_ok(n_d, max_n, "normal_max_delta", errs)
    score = 0.5 * ((_clamp01(1.0 - a_d) if a_d is not None else 0.0) + (_clamp01(1.0 - n_d) if n_d is not None else 0.0))
    return _result("relighting_delta", score, {"albedo_max_delta": a_d, "normal_max_delta": n_d, "rig_count": rig_count}, cfg, errs)

def evaluate_rig_lbs_weights(data: Any, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    doc, cfg, errs = _prep("rig_lbs_weights", data, thresholds)
    if doc is None: return _result("rig_lbs_weights", 0.0, {}, cfg, ["invalid_payload"])
    max_j = _thr_int(cfg, "max_joint_count", errs, lo=1)
    max_i = _thr_int(cfg, "max_influences", errs, lo=1, hi=MAX_LBS_INFLUENCES)
    max_u = _thr_num(cfg, "max_unnormalized_vertex_ratio", errs, lo=0.0, hi=1.0)
    joints, inf, unnorm = _req_int(doc, "joint_count", errs, lo=1), _req_int(doc, "max_influences_per_vertex", errs, lo=1), _req_num(doc, "unnormalized_vertex_ratio", errs, lo=0.0, hi=1.0)
    _hi_ok(joints, max_j, "joint_count", errs); _hi_ok(inf, max_i, "max_influences_per_vertex", errs); _hi_ok(unnorm, max_u, "unnormalized_vertex_ratio", errs)
    score = 0.5 * ((1.0 if (inf is not None and inf <= MAX_LBS_INFLUENCES) else 0.0) + ((1.0 - unnorm) if unnorm is not None else 0.0))
    return _result("rig_lbs_weights", score, {"joint_count": joints, "max_influences_per_vertex": inf, "unnormalized_vertex_ratio": unnorm}, cfg, errs)

def evaluate_manybody_motion(data: Any, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    doc, cfg, errs = _prep("manybody_motion", data, thresholds)
    if doc is None: return _result("manybody_motion", 0.0, {}, cfg, ["invalid_payload"])
    max_fs = _thr_num(cfg, "max_foot_slide_cm", errs, lo=0.0, hi=MAX_FOOT_SLIDE_CM)
    max_ip = _thr_num(cfg, "max_interpenetration_ratio", errs, lo=0.0, hi=1.0)
    max_rd, min_cl = _thr_num(cfg, "max_root_drift_cm", errs, lo=0.0), _thr_num(cfg, "min_contact_locking_ratio", errs, lo=0.0, hi=1.0)
    fs, ip = _req_num(doc, "foot_slide_cm", errs, lo=0.0), _req_num(doc, "interpenetration_ratio", errs, lo=0.0, hi=1.0)
    rd, cl = _req_num(doc, "root_drift_cm", errs, lo=0.0), _req_num(doc, "contact_locking_ratio", errs, lo=0.0, hi=1.0)
    _hi_ok(fs, max_fs, "foot_slide_cm", errs); _hi_ok(ip, max_ip, "interpenetration_ratio", errs)
    _hi_ok(rd, max_rd, "root_drift_cm", errs); _lo_ok(cl, min_cl, "contact_locking_ratio", errs)
    rd_s = ((1.0 if rd == 0.0 else 0.0) if max_rd == 0.0 else _clamp01(1.0 - rd / (2.0 * max_rd))) if (rd is not None and max_rd is not None) else 0.0
    score = 0.25 * ((_clamp01(1.0 - fs / MAX_FOOT_SLIDE_CM) if fs is not None else 0.0) + ((1.0 - ip) if ip is not None else 0.0) + rd_s + (cl or 0.0))
    return _result("manybody_motion", score, {"foot_slide_cm": fs, "interpenetration_ratio": ip, "root_drift_cm": rd, "contact_locking_ratio": cl}, cfg, errs)

def evaluate_engine_import(data: Any, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    doc, cfg, errs = _prep("engine_import", data, thresholds)
    if doc is None: return _result("engine_import", 0.0, {}, cfg, ["invalid_payload"])
    max_e, max_w = _thr_int(cfg, "max_import_errors", errs), _thr_int(cfg, "max_import_warnings", errs)
    max_dc, max_mc = _thr_int(cfg, "max_draw_calls", errs), _thr_int(cfg, "max_material_count", errs)
    engine = doc.get("engine").strip().lower() if isinstance(doc.get("engine"), str) else ""
    if engine not in SUPPORTED_ENGINES: errs.append("invalid_engine_target")
    imp_e, imp_w, dc, mc = _req_int(doc, "import_errors", errs), _req_int(doc, "import_warnings", errs), _req_int(doc, "draw_calls", errs), _req_int(doc, "material_count", errs)
    for val, cap, name in ((imp_e, max_e, "import_errors"), (imp_w, max_w, "import_warnings"), (dc, max_dc, "draw_calls"), (mc, max_mc, "material_count")):
        _hi_ok(val, cap, name, errs)
    dc_s = (1.0 if dc <= max_dc else (0.0 if dc == 0 else max_dc / dc)) if (dc is not None and max_dc is not None) else 0.0
    mc_s = (1.0 if mc <= max_mc else (0.0 if mc == 0 else max_mc / mc)) if (mc is not None and max_mc is not None) else 0.0
    return _result("engine_import", 0.25 * (_inv1(imp_e) + _inv1(imp_w) + dc_s + mc_s), {"engine": engine or None, "import_errors": imp_e, "import_warnings": imp_w, "draw_calls": dc, "material_count": mc}, cfg, errs)

def _audit_attempt_records(records: Any, attempts: int | None, accepted: int | None, primary_gpu: float | None, retry_gpu: float | None, manual_s: float | None, errs: list[str]) -> None:
    if not isinstance(records, list) or not records: errs.append("invalid_attempt_records"); return
    if attempts is not None and len(records) != attempts: errs.append("attempt_records_count_mismatch")
    rec_total = rec_retry = rec_manual = 0.0
    rec_accepted, saw_accepted, saw_manual = 0, False, False
    for idx, rec in enumerate(records):
        if not isinstance(rec, dict): errs.append(f"invalid_attempt_record:{idx}"); return
        gpu = rec.get("gpu_seconds")
        if not _is_num(gpu) or float(gpu) < 0.0: errs.append(f"invalid_attempt_gpu_seconds:{idx}"); return
        fgpu = float(gpu); rec_total += fgpu
        if "is_retry" in rec:
            if not isinstance(rec["is_retry"], bool): errs.append(f"invalid_attempt_is_retry:{idx}"); return
            rec_retry += fgpu if rec["is_retry"] else 0.0
        elif rec.get("kind") in ("primary", "retry"):
            rec_retry += fgpu if rec["kind"] == "retry" else 0.0
        elif isinstance(rec.get("accepted"), bool):
            rec_retry += fgpu if not rec["accepted"] else 0.0
        elif isinstance(rec.get("status"), str) and rec["status"].strip().lower() != "accepted":
            rec_retry += fgpu
        if isinstance(rec.get("accepted"), bool): saw_accepted = True; rec_accepted += int(rec["accepted"])
        elif isinstance(rec.get("status"), str): saw_accepted = True; rec_accepted += int(rec["status"].strip().lower() == "accepted")
        if "manual_correction_seconds" in rec:
            ms = rec["manual_correction_seconds"]
            if not _is_num(ms) or float(ms) < 0.0: errs.append(f"invalid_attempt_manual_seconds:{idx}"); return
            saw_manual = True; rec_manual += float(ms)
    if saw_accepted and accepted is not None and rec_accepted != accepted: errs.append("attempt_records_accepted_mismatch")
    if primary_gpu is not None and retry_gpu is not None:
        rep_total = primary_gpu + retry_gpu
        tol = max(1e-6, 1e-4 * max(rec_total, rep_total))
        if retry_gpu + tol < rec_retry: errs.append("under_reported_retry_gpu_seconds")
        if abs(rep_total - rec_total) > tol: errs.append("attempt_records_gpu_mismatch")
    if saw_manual and manual_s is not None and manual_s + max(1e-6, 1e-4 * max(rec_manual, manual_s)) < rec_manual:
        errs.append("under_reported_manual_correction_seconds")

def evaluate_cost_per_accepted_asset(data: Any, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    doc, cfg, errs = _prep("cost_per_accepted_asset", data, thresholds)
    if doc is None: return _result("cost_per_accepted_asset", 0.0, {}, cfg, ["invalid_payload"])
    attempts, accepted = _req_int(doc, "attempts", errs, lo=1), _req_int(doc, "accepted_count", errs, lo=1)
    primary_gpu, retry_gpu = _req_num(doc, "primary_gpu_seconds", errs, lo=0.0), _req_num(doc, "retry_gpu_seconds", errs, lo=0.0)
    manual_s = _req_num(doc, "manual_correction_seconds", errs, lo=0.0)
    gpu_rate, op_rate = _req_num(doc, "gpu_rate_usd_per_hr", errs, lo=0.0), _req_num(doc, "operator_rate_usd_per_hr", errs, lo=0.0)
    if attempts is not None and accepted is not None and attempts < accepted: errs.append("attempts_less_than_accepted")
    if "attempt_records" in doc: _audit_attempt_records(doc["attempt_records"], attempts, accepted, primary_gpu, retry_gpu, manual_s, errs)
    total_gpu = (primary_gpu + retry_gpu) if (primary_gpu is not None and retry_gpu is not None) else None
    if "total_gpu_seconds" in doc:
        rep_total = _req_num(doc, "total_gpu_seconds", errs, lo=0.0)
        if rep_total is not None and total_gpu is not None and abs(rep_total - total_gpu) > max(1e-6, 1e-4 * max(rep_total, total_gpu)):
            errs.append("total_gpu_seconds_mismatch")
    metrics: dict[str, Any] = {
        "attempts": attempts, "accepted_count": accepted, "primary_gpu_seconds": primary_gpu, "retry_gpu_seconds": retry_gpu,
        "manual_correction_seconds": manual_s, "total_gpu_seconds": None, "retry_amplification": None,
        "gpu_seconds_per_accepted": None, "time_per_accepted_asset_s": None, "cost_per_accepted_asset_usd": None,
    }
    if any(v is None for v in (attempts, accepted, total_gpu, manual_s, gpu_rate, op_rate)) or accepted is None or accepted <= 0:
        return _result("cost_per_accepted_asset", 0.0, metrics, cfg, errs)
    retry_amp, gpu_per_acc = attempts / accepted, total_gpu / accepted
    time_per_acc = (total_gpu + manual_s) / accepted
    cost_per_acc = ((total_gpu / 3600.0) * gpu_rate + (manual_s / 3600.0) * op_rate) / accepted
    if not all(math.isfinite(x) for x in (total_gpu, retry_amp, gpu_per_acc, time_per_acc, cost_per_acc)):
        errs.append("non_finite_cost_metric"); return _result("cost_per_accepted_asset", 0.0, metrics, cfg, errs)
    metrics.update({"total_gpu_seconds": round(total_gpu, 6), "retry_amplification": round(retry_amp, 6), "gpu_seconds_per_accepted": round(gpu_per_acc, 6), "time_per_accepted_asset_s": round(time_per_acc, 6), "cost_per_accepted_asset_usd": round(cost_per_acc, 6)})
    for t_key, m_val in (("max_retry_amplification", retry_amp), ("max_time_per_accepted_s", time_per_acc), ("max_cost_per_accepted_usd", cost_per_acc)):
        if cfg.get(t_key) is not None: _hi_ok(m_val, _thr_num(cfg, t_key, errs, lo=0.0), t_key, errs)
    return _result("cost_per_accepted_asset", (1.0 / retry_amp) if (not errs and retry_amp >= 1.0) else 0.0, metrics, cfg, errs)

FAMILY_EVALUATORS: dict[str, Callable[[Any, dict[str, Any] | None], dict[str, Any]]] = {
    "silhouette_iou": evaluate_silhouette_iou, "chamfer_normal": evaluate_chamfer_normal,
    "atlasfield_topology": evaluate_atlasfield_topology, "quadloom_retopo": evaluate_quadloom_retopo,
    "uv_packing": evaluate_uv_packing, "relighting_delta": evaluate_relighting_delta,
    "rig_lbs_weights": evaluate_rig_lbs_weights, "manybody_motion": evaluate_manybody_motion,
    "engine_import": evaluate_engine_import, "cost_per_accepted_asset": evaluate_cost_per_accepted_asset,
}

def evaluate_all_metrics(run_doc: Any, thresholds: dict[str, Any] | None = None) -> dict[str, Any]:
    source = {} if not isinstance(run_doc, dict) else (run_doc["metrics"] if isinstance(run_doc.get("metrics"), dict) else ({} if "metrics" in run_doc else run_doc))
    thr_map = thresholds if isinstance(thresholds, dict) else {}
    family_scores = {fam: FAMILY_EVALUATORS[fam](source.get(fam), thr_map.get(fam)) for fam in METRIC_FAMILIES}
    failed = [fam for fam in METRIC_FAMILIES if not family_scores[fam]["passed"]]
    cost_m = family_scores["cost_per_accepted_asset"]["metrics"]
    return {
        "family_scores": family_scores, "overall_pass": not failed, "failed_families": failed,
        "summary": {
            "total_families": len(METRIC_FAMILIES), "passed_count": len(METRIC_FAMILIES) - len(failed), "failed_count": len(failed),
            "mean_score": round(sum(family_scores[fam]["score"] for fam in METRIC_FAMILIES) / len(METRIC_FAMILIES), 6),
            "cost_per_accepted_asset_usd": cost_m.get("cost_per_accepted_asset_usd"),
            "time_per_accepted_asset_s": cost_m.get("time_per_accepted_asset_s"),
            "retry_amplification": cost_m.get("retry_amplification"),
        },
    }
