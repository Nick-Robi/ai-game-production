#!/usr/bin/env python3
from __future__ import annotations
import argparse, functools, json, math, struct, sys, zlib
from pathlib import Path
from typing import Any
if __package__ in (None, ""): sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.perception_io import (
    MAX_INPUT_BYTES, PNG_SIG, frame_mae_images, load_cached_frame, load_frame,
    load_json_obj, load_rgba_image, load_trace, preload_step_frames, validate_img_dict, write_ppm_p6,
)

SCHEMA_VERSION = "1.0.0"
DEFAULT_HUD_PARITY_TOLERANCE = 0.12
DEFAULT_FRAME_CHANGE_THRESHOLD = 0.05
DEFAULT_MIN_REPEAT_STREAK = 3
DEFAULT_MAX_LANDMARK_DRIFT = 0.10
DEFAULT_MIN_REVISIT_SIMILARITY = 0.88
_SAFE_ERRORS = (ValueError, OSError, zlib.error, struct.error, TypeError)

def _is_int(v: Any) -> bool: return isinstance(v, int) and not isinstance(v, bool)
def _is_finite(v: Any) -> bool: return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
def _is_str(v: Any) -> bool: return isinstance(v, str) and bool(v.strip())
def _fail(check: str, flag: str, errors: list[str], **extra: Any) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "check": check, "valid": False, "verdict": "FAIL",
            **extra, "defect_flags": [flag], "errors": errors}
def _guard(check: str, flag: str, **extra: Any) -> Any:
    def wrap(fn: Any) -> Any:
        @functools.wraps(fn)
        def inner(*args: Any, **kwargs: Any) -> dict[str, Any]:
            try: return fn(*args, **kwargs)
            except _SAFE_ERRORS as exc:
                ext = dict(extra)
                if check == "audit_hud_parity":
                    f = kwargs.get("field", "hp_ratio")
                    ext["field"] = f if _is_str(f) else "hp_ratio"
                return _fail(check, flag, [str(exc)], **ext)
        return inner
    return wrap
def _parse_int_csv(raw: str, count: int, label: str) -> tuple[int, ...]:
    if not _is_str(raw): raise ValueError(f"invalid_{label}:empty")
    parts = [part.strip() for part in raw.split(",")]
    if len(parts) != count: raise ValueError(f"invalid_{label}_arity:expected={count}:got={len(parts)}")
    try: return tuple(int(part) for part in parts)
    except ValueError as exc: raise ValueError(f"invalid_{label}_int:{raw}") from exc
def _values_equal(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool): return type(a) is type(b) and a == b
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_values_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_values_equal(a[k], b[k]) for k in a)
    return a == b
def _parse_roi(raw: Any, width: int, height: int, label: str) -> tuple[int, int, int, int]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 4 or not all(_is_int(v) for v in raw):
        raise ValueError(f"invalid_{label}:expected_4_ints")
    x, y, w, h = int(raw[0]), int(raw[1]), int(raw[2]), int(raw[3])
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > width or y + h > height:
        raise ValueError(f"out_of_bounds_{label}:roi={[x, y, w, h]}:frame={width}x{height}")
    return (x, y, w, h)
def _parse_rgb(raw: Any, label: str) -> tuple[int, int, int]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 3 or not all(_is_int(v) and 0 <= v <= 255 for v in raw):
        raise ValueError(f"invalid_{label}:expected_rgb_0_255")
    return (int(raw[0]), int(raw[1]), int(raw[2]))
def _parse_point2(raw: Any) -> tuple[float, float]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 2 or not all(_is_finite(v) for v in raw):
        raise ValueError("invalid_landmark_coords")
    return (float(raw[0]), float(raw[1]))
def _measure_roi(
    img: dict[str, Any], roi: tuple[int, int, int, int], rgb: tuple[int, int, int], tol: int
) -> tuple[float, float]:
    width, pixels, (rx, ry, rw, rh), (tr, tg, tb) = int(img["width"]), img["pixels"], roi, rgb
    total_hits = filled_cols = 0
    for cx in range(rx, rx + rw):
        hits = sum(
            1 for cy in range(ry, ry + rh) for r, g, b, a in (pixels[cy * width + cx],)
            if a >= 128 and abs(r - tr) + abs(g - tg) + abs(b - tb) <= tol
        )
        total_hits += hits; filled_cols += int(hits * 2 >= rh)
    return filled_cols / rw, total_hits / (rw * rh)
def _check_digit(img: dict[str, Any], spec: Any, def_tol: float, def_ctol: int) -> tuple[Any, list[str], str | None]:
    if not isinstance(spec, dict): return None, ["invalid_digit_expectation:not_object"], "invalid_hud_audit_input"
    d_exp, d_tol = spec.get("expected_active_ratio"), spec.get("tolerance", def_tol)
    d_ctol, errs = spec.get("color_tol", def_ctol), []
    if not _is_finite(d_exp) or not (0.0 <= float(d_exp) <= 1.0): errs.append(f"invalid_digit_expected_ratio:{d_exp}")
    if not _is_finite(d_tol) or float(d_tol) <= 0.0: errs.append(f"invalid_digit_tolerance:{d_tol}")
    if not _is_int(d_ctol) or not (0 <= int(d_ctol) <= 765): errs.append(f"invalid_digit_color_tol:{d_ctol}")
    try:
        d_roi = _parse_roi(spec.get("roi"), img["width"], img["height"], "digit_roi")
        d_rgb = _parse_rgb(spec.get("ink_rgb", [255, 255, 255]), "digit_ink_rgb")
    except ValueError as exc: return None, [*errs, str(exc)], "invalid_hud_audit_input"
    if errs: return None, errs, "invalid_hud_audit_input"
    _, d_obs = _measure_roi(img, d_roi, d_rgb, int(d_ctol))
    d_delta = abs(d_obs - float(d_exp)); ok = d_delta <= float(d_tol)
    info = {"valid": ok, "roi": list(d_roi), "observed_active_ratio": round(d_obs, 4),
            "expected_active_ratio": round(float(d_exp), 4), "delta": round(d_delta, 4), "tolerance": float(d_tol)}
    if ok: return info, [], None
    return info, [f"digit_readout_mismatch:obs={d_obs:.4f}:exp={float(d_exp):.4f}"], "stale_hud_visual_mismatch"

@_guard("audit_hud_parity", "invalid_hud_audit_input")
def audit_hud_parity(
    frame: Path | str | dict[str, Any], state: dict[str, Any] | Path | str, *,
    roi: tuple[int, int, int, int] | list[int] | None = None,
    fill_rgb: tuple[int, int, int] | list[int] | None = None,
    color_tol: int = 45, tolerance: float | None = None, field: str = "hp_ratio",
    spec: dict[str, Any] | Path | str | None = None, require_settled: bool = False,
) -> dict[str, Any]:
    if not _is_str(field):
        return _fail("audit_hud_parity", "invalid_hud_audit_input", ["invalid_field"], field="hp_ratio")
    if isinstance(frame, dict): img = validate_img_dict(frame)
    elif isinstance(frame, (Path, str)): img = load_frame(frame)
    else: raise ValueError("invalid_frame_input")
    if isinstance(state, dict): doc = state
    elif isinstance(state, (Path, str)): doc = load_json_obj(state, "state")
    else: raise ValueError("invalid_state_input")
    sdoc = load_json_obj(spec, "spec") if isinstance(spec, (Path, str)) else (spec if isinstance(spec, dict) else {})
    bar = sdoc["bars"][0] if isinstance(sdoc.get("bars"), list) and sdoc["bars"] and isinstance(sdoc["bars"][0], dict) else sdoc
    if require_settled and (doc.get("ui_settled") is False or bool(doc.get("running_animations") or doc.get("active_tweens"))):
        return _fail("audit_hud_parity", "ui_not_settled", ["ui_animation_not_settled"], field=field, frame_sha256=img.get("frame_sha256"))
    tol, errors = (DEFAULT_HUD_PARITY_TOLERANCE if tolerance is None else tolerance), []
    if not _is_int(color_tol) or not (0 <= color_tol <= 765): errors.append(f"invalid_color_tol:{color_tol}")
    if not _is_finite(tol) or float(tol) <= 0.0: errors.append(f"invalid_tolerance:{tol}")
    exp_raw = doc.get(field)
    if not _is_finite(exp_raw) or not (0.0 <= float(exp_raw) <= 1.0): errors.append(f"invalid_expected_ratio:{field}")
    roi_t = rgb_t = None
    try: roi_t = _parse_roi(roi if roi is not None else (doc.get("hud_roi") or bar.get("roi") or bar.get("hud_roi")), img["width"], img["height"], "roi")
    except ValueError as exc: errors.append(str(exc))
    try: rgb_t = _parse_rgb(fill_rgb if fill_rgb is not None else (doc.get("fill_rgb") or bar.get("fill_rgb") or [220, 40, 40]), "fill_rgb")
    except ValueError as exc: errors.append(str(exc))
    if errors or roi_t is None or rgb_t is None:
        return _fail("audit_hud_parity", "invalid_hud_audit_input", errors,
                     field=field, frame_sha256=img.get("frame_sha256"))
    expected, tol_f = float(exp_raw), float(tol)
    col_fill, px_fill = _measure_roi(img, roi_t, rgb_t, color_tol)
    raw_delta = abs(col_fill - expected); delta = round(raw_delta, 4); flags: list[str] = []
    if raw_delta > tol_f:
        flags.append("stale_hud_visual_mismatch")
        errors.append(f"hud_fill_mismatch:field={field}:obs={col_fill:.4f}:exp={expected:.4f}:delta={delta:.4f}")
    digit_check = None
    if doc.get("digit_expectation") is not None:
        digit_check, d_errs, d_flag = _check_digit(img, doc["digit_expectation"], tol_f, color_tol)
        errors.extend(d_errs)
        if d_flag and d_flag not in flags: flags.append(d_flag)
    valid = not errors
    return {"schema_version": SCHEMA_VERSION, "check": "audit_hud_parity", "valid": valid,
            "verdict": "PASS" if valid else "FAIL", "field": field, "roi": list(roi_t), "fill_rgb": list(rgb_t),
            "color_tol": color_tol, "expected_ratio": round(expected, 4), "observed_fill": round(col_fill, 4),
            "horizontal_column_fill_ratio": round(col_fill, 4), "pixel_fill_ratio": round(px_fill, 4),
            "delta": delta, "tolerance": tol_f, "digit_check": digit_check,
            "frame_sha256": img.get("frame_sha256"), "defect_flags": flags, "errors": errors}

def _parse_step(
    idx: int, step: Any, root: Path | None, cache: dict[Path, dict[str, Any]], errs: list[str],
    preloaded: list[dict[str, Any] | None] | None = None,
) -> dict[str, Any] | None:
    if not isinstance(step, dict) or not _is_str(step.get("action")):
        errs.append(f"invalid_step_entry:{idx}"); return None
    sid = step.get("step", idx)
    if not _is_int(sid): errs.append(f"invalid_step_id:{idx}"); return None
    ok, progress, img, vd, fh = True, False, None, None, None
    if "progress_made" in step:
        raw_p = step["progress_made"]
        if type(raw_p) is not bool:
            errs.append(f"invalid_progress_made_type:step={sid}:{type(raw_p).__name__}"); ok = False
        else: progress = raw_p
    if "frame_path" in step:
        if preloaded is not None:
            pf = preloaded[idx] if idx < len(preloaded) else None
            if isinstance(pf, dict):
                try: img = validate_img_dict(pf)
                except _SAFE_ERRORS as exc: errs.append(f"frame_load_error:step={sid}:{exc}"); ok = False
            else: errs.append(f"frame_load_error:step={sid}:preloaded_frame_missing"); ok = False
        else:
            try: img = load_cached_frame(step["frame_path"], root, cache)
            except _SAFE_ERRORS as exc: errs.append(f"frame_load_error:step={sid}:{exc}"); ok = False
    if "visual_delta" in step:
        raw_vd = step["visual_delta"]
        if not _is_finite(raw_vd) or float(raw_vd) < 0.0:
            errs.append(f"invalid_visual_delta:step={sid}:{raw_vd}"); ok = False
        else: vd = float(raw_vd)
    if "frame_hash" in step:
        raw_fh = step["frame_hash"]
        if not _is_str(raw_fh): errs.append(f"invalid_frame_hash:step={sid}:{raw_fh!r}"); ok = False
        else: fh = raw_fh
    return {"sid": sid, "action": step["action"], "progress": progress, "img": img, "vd": vd, "fh": fh} if ok else None

@_guard("detect_stale_vision", "invalid_trace_input", stale_vision_detected=False)
def detect_stale_vision(
    trace: dict[str, Any] | Path | str, *, frame_change_threshold: float | None = None,
    min_repeat_streak: int | None = None, base_dir: Path | None = None,
    preloaded_frames: list[dict[str, Any] | None] | None = None,
) -> dict[str, Any]:
    doc, root = load_trace(trace, base_dir)
    thr = DEFAULT_FRAME_CHANGE_THRESHOLD if frame_change_threshold is None else frame_change_threshold
    min_s = DEFAULT_MIN_REPEAT_STREAK if min_repeat_streak is None else min_repeat_streak
    errors: list[str] = []
    if not _is_finite(thr) or not (0.0 < float(thr) <= 1.0): errors.append(f"invalid_frame_change_threshold:{thr}")
    if not _is_int(min_s) or int(min_s) < 1: errors.append(f"invalid_min_repeat_streak:{min_s}")
    steps = doc.get("steps")
    if not isinstance(steps, list) or not steps: errors.append("empty_or_invalid_steps")
    if errors: return _fail("detect_stale_vision", "invalid_trace_input", errors, stale_vision_detected=False)
    thr_f, min_i, cache, in_errs = float(thr), int(min_s), {}, []
    parsed = [_parse_step(i, st, root, cache, in_errs, preloaded_frames) for i, st in enumerate(steps)]
    step_shas = [p["img"].get("frame_sha256") if (p is not None and p["img"] is not None) else None for p in parsed]
    incidents, active, changes = [], None, 0
    for idx in range(1, len(parsed)):
        prev, cur = parsed[idx - 1], parsed[idx]
        if prev is None or cur is None:
            if active is not None and active["streak_length"] >= min_i: incidents.append(active)
            active = None; continue
        changed, delta = False, 0.0
        if prev["img"] is not None and cur["img"] is not None:
            try: delta = frame_mae_images(prev["img"], cur["img"]); changed = delta >= thr_f
            except ValueError as exc: in_errs.append(f"frame_compare_error:step={cur['sid']}:{exc}")
        elif cur["vd"] is not None: delta, changed = cur["vd"], cur["vd"] >= thr_f
        elif prev["fh"] is not None and cur["fh"] is not None:
            changed = prev["fh"] != cur["fh"]; delta = 1.0 if changed else 0.0
        changes += int(changed)
        action, prev_action, progress = cur["action"], prev["action"], cur["progress"]
        if active is not None:
            if action == active["repeated_action"] and not progress:
                active["streak_length"] += 1
                if changed: active["visual_delta"] = round(max(active["visual_delta"], delta), 4)
                continue
            if active["streak_length"] >= min_i: incidents.append(active)
            active = None
        if changed and action == prev_action:
            active = {"trigger_step": cur["sid"], "repeated_action": prev_action,
                      "streak_length": 0 if progress else 1, "visual_delta": round(delta, 4)}
    if active is not None and active["streak_length"] >= min_i: incidents.append(active)
    out_errs, flags = list(in_errs), (["invalid_trace_input"] if in_errs else [])
    detected, lead = bool(incidents), (incidents[0] if incidents else None)
    if lead is not None:
        s_t, a_t, k_t, d_t = lead["trigger_step"], lead["repeated_action"], lead["streak_length"], lead["visual_delta"]
        out_errs.append(f"stale_vision:step={s_t}:action={a_t}:streak={k_t}:delta={d_t}")
        flags.append("action_history_overrides_vision")
    valid = not out_errs
    return {"schema_version": SCHEMA_VERSION, "check": "detect_stale_vision", "valid": valid,
            "verdict": "PASS" if valid else "FAIL", "stale_vision_detected": detected, "steps_evaluated": len(steps),
            "visual_changes_detected": changes, "frame_change_threshold": thr_f, "min_repeat_streak": min_i,
            "trigger_step": lead["trigger_step"] if lead else None,
            "repeated_action": lead["repeated_action"] if lead else None,
            "streak_length": lead["streak_length"] if lead else 0,
            "visual_delta": lead["visual_delta"] if lead else 0.0,
            "step_frame_sha256s": step_shas, "incidents": incidents, "defect_flags": flags, "errors": out_errs}

def _parse_visit(
    idx: int, visit: Any, by_region: dict[str, list[Any]], root: Path | None, cache: dict[Any, dict[str, Any]],
    errs: list[str], frame_errors: dict[str, str] | None = None, frame_refs: dict[str, Any] | None = None,
) -> tuple[bool, str | None]:
    if not isinstance(visit, dict) or not _is_str(visit.get("region_id")):
        errs.append(f"invalid_visit_entry:{idx}"); return True, None
    rid = visit["region_id"]
    v_idx = visit["visit_index"] if "visit_index" in visit else (len(by_region.get(rid, [])) + 1)
    if not _is_int(v_idx): errs.append(f"invalid_visit_index:{rid}:{v_idx}"); return True, None
    bad_in, lms, inv_lms, objs, img = False, {}, set(), {}, None
    if "landmarks" in visit:
        raw_lms = visit["landmarks"]
        if not isinstance(raw_lms, dict): errs.append(f"invalid_landmarks:{rid}:v={v_idx}"); bad_in = True
        else:
            for nm, coords in raw_lms.items():
                if not _is_str(nm): errs.append(f"invalid_landmark_name:{rid}:v={v_idx}"); bad_in = True; continue
                try: lms[nm] = _parse_point2(coords)
                except ValueError as exc:
                    errs.append(f"landmark_invalid:{rid}:v={v_idx}:{nm}:{exc}"); inv_lms.add(nm); bad_in = True
    if "persistent_objects" in visit:
        raw_objs = visit["persistent_objects"]
        if not isinstance(raw_objs, dict): errs.append(f"invalid_persistent_objects:{rid}:v={v_idx}"); bad_in = True
        else:
            for oid, val in raw_objs.items():
                if not _is_str(oid): errs.append(f"invalid_persistent_object_key:{rid}:v={v_idx}"); bad_in = True
                else: objs[oid] = val
    if "frame_path" in visit:
        try: img = load_cached_frame(visit["frame_path"], root, cache, frame_errors, frame_refs=frame_refs)
        except _SAFE_ERRORS as exc: errs.append(f"revisit_frame_error:{rid}:v={v_idx}:{exc}"); bad_in = True
    by_region.setdefault(rid, []).append((int(v_idx), idx, {
        "visit_index": int(v_idx), "landmarks": lms, "invalid_lms": inv_lms, "persistent_objects": objs, "img": img,
    }))
    return bad_in, (img.get("frame_sha256") if img is not None else None)

@_guard("audit_revisit", "invalid_revisit_input")
def audit_revisit(
    trace: dict[str, Any] | Path | str, *, max_landmark_drift: float | None = None,
    min_similarity: float | None = None, base_dir: Path | None = None,
    frame_cache: dict[str, dict[str, Any]] | None = None, frame_errors: dict[str, str] | None = None,
    frame_refs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    doc, root = load_trace(trace, base_dir)
    md_raw = DEFAULT_MAX_LANDMARK_DRIFT if max_landmark_drift is None else max_landmark_drift
    ms_raw = DEFAULT_MIN_REVISIT_SIMILARITY if min_similarity is None else min_similarity
    errors: list[str] = []
    if not _is_finite(md_raw) or float(md_raw) < 0.0: errors.append(f"invalid_max_landmark_drift:{md_raw}")
    if not _is_finite(ms_raw) or not (0.0 <= float(ms_raw) <= 1.0): errors.append(f"invalid_min_similarity:{ms_raw}")
    visits = doc.get("visits")
    if not isinstance(visits, list) or not visits: errors.append("empty_or_invalid_visits")
    if errors: return _fail("audit_revisit", "invalid_revisit_input", errors)
    cache: dict[Any, dict[str, Any]] = dict(frame_cache) if frame_cache is not None else {}
    max_d, min_s, input_err, by_region, visit_shas = float(md_raw), float(ms_raw), False, {}, []
    for idx, visit in enumerate(visits):
        bad_i, v_sha = _parse_visit(idx, visit, by_region, root, cache, errors, frame_errors, frame_refs)
        input_err |= bad_i; visit_shas.append(v_sha)
    bad, revisited, max_obs_drift, min_obs_sim, reports = False, 0, 0.0, None, {}
    for rid, entries in by_region.items():
        ordered = [item[2] for item in sorted(entries, key=lambda t: (t[0], t[1]))]
        if len(ordered) < 2: continue
        revisited += 1; base, re_, r_drift, r_sim = ordered[0], [], 0.0, None
        base_lms, exp_objs, base_img = base["landmarks"], dict(base["persistent_objects"]), base["img"]
        seen_vidx = {base["visit_index"]}
        for cur in ordered[1:]:
            vn, cur_lms, cur_objs, cur_img = cur["visit_index"], cur["landmarks"], cur["persistent_objects"], cur["img"]
            if vn in seen_vidx: re_.append(f"duplicate_visit_index:{rid}:{vn}"); input_err = True
            seen_vidx.add(vn)
            if not (base_lms or exp_objs or (base_img is not None and cur_img is not None)):
                re_.append(f"empty_revisit_observation:{rid}:v={vn}"); input_err = True
            for nm, bc in base_lms.items():
                if nm in cur["invalid_lms"]: bad = True; continue
                if nm not in cur_lms: re_.append(f"landmark_missing:{rid}:v={vn}:{nm}"); bad = True; continue
                drift = math.hypot(bc[0] - cur_lms[nm][0], bc[1] - cur_lms[nm][1])
                r_drift, max_obs_drift = max(r_drift, drift), max(max_obs_drift, drift)
                if drift > max_d: re_.append(f"landmark_drift:{rid}:v={vn}:{nm}:{drift:.4f}>{max_d:.4f}"); bad = True
            for oid, ev in exp_objs.items():
                if oid not in cur_objs: re_.append(f"persistent_object_missing:{rid}:v={vn}:{oid}"); bad = True
                elif not _values_equal(cur_objs[oid], ev):
                    re_.append(f"persistent_object_reset:{rid}:v={vn}:{oid}:{ev!r}!={cur_objs[oid]!r}"); bad = True
            for oid, val in cur_objs.items(): exp_objs.setdefault(oid, val)
            if base_img is not None and cur_img is not None:
                try:
                    sim = 1.0 - frame_mae_images(base_img, cur_img)
                    r_sim = sim if r_sim is None else min(r_sim, sim)
                    min_obs_sim = sim if min_obs_sim is None else min(min_obs_sim, sim)
                    if sim < min_s: re_.append(f"frame_similarity_low:{rid}:v={vn}:{sim:.4f}<{min_s:.4f}"); bad = True
                except ValueError as exc: re_.append(f"revisit_frame_error:{rid}:v={vn}:{exc}"); bad = True
        errors.extend(re_)
        reports[rid] = {"visits": len(ordered), "valid": not re_, "max_drift": round(r_drift, 4),
                        "min_similarity": round(r_sim, 4) if r_sim is not None else None, "errors": re_}
    flags: list[str] = []
    if revisited == 0:
        errors.append(f"no_revisited_regions:regions_total={len(by_region)}"); flags.append("no_revisited_regions")
    if bad: flags.append("revisit_inconsistency")
    if input_err: flags.append("invalid_revisit_input")
    valid = not errors
    return {"schema_version": SCHEMA_VERSION, "check": "audit_revisit", "valid": valid,
            "verdict": "PASS" if valid else "FAIL", "regions_total": len(by_region), "revisited_regions": revisited,
            "max_landmark_drift": max_d, "min_similarity": min_s, "max_observed_drift": round(max_obs_drift, 4),
            "min_observed_similarity": round(min_obs_sim, 4) if min_obs_sim is not None else None,
            "visit_frame_sha256s": visit_shas, "region_reports": reports, "defect_flags": flags, "errors": errors}

def _format_markdown(cmd: str, p: dict[str, Any]) -> str:
    lines = [f"# Gameplay Perception `{cmd}`: {p.get('verdict', 'FAIL')}"]
    if cmd == "audit-hud-parity" and "observed_fill" in p:
        lines.append(f"- `{p['field']}`: obs={p['observed_fill']} exp={p['expected_ratio']} delta={p['delta']}")
    elif cmd == "detect-stale-vision" and "steps_evaluated" in p:
        lines.append(f"- Steps={p['steps_evaluated']} Stale={p['stale_vision_detected']} Streak={p['streak_length']}")
    elif cmd == "audit-revisit" and "regions_total" in p:
        lines.append(f"- Regions={p['regions_total']} Rev={p['revisited_regions']} Drift={p['max_observed_drift']}")
    lines += [f"- DEFECT: `{f}`" for f in p.get("defect_flags", [])] + [f"- ERROR: {e}" for e in p.get("errors", [])]
    return "\n".join(lines)

def build_parser() -> argparse.ArgumentParser:
    fmt = argparse.ArgumentParser(add_help=False)
    fmt.add_argument("--format", choices=("json", "markdown"), default="json")
    parser = argparse.ArgumentParser(prog="gameplay_perception", description="Semantic gameplay perception auditor.")
    sub = parser.add_subparsers(dest="command", required=True)
    p1 = sub.add_parser("audit-hud-parity", parents=[fmt], help="Verify HUD bar and digit readout match state.")
    p1.add_argument("--frame", required=True, type=Path); p1.add_argument("--state", required=True, type=Path)
    p1.add_argument("--roi", default=None); p1.add_argument("--fill-rgb", default=None)
    p1.add_argument("--color-tol", type=int, default=45); p1.add_argument("--field", default="hp_ratio")
    p1.add_argument("--tolerance", type=float, default=DEFAULT_HUD_PARITY_TOLERANCE)
    p1.add_argument("--spec", type=Path, default=None); p1.add_argument("--require-settled", action="store_true")
    p2 = sub.add_parser("detect-stale-vision", parents=[fmt], help="Detect action-history overriding visual changes.")
    p2.add_argument("--trace", required=True, type=Path)
    p2.add_argument("--frame-change-threshold", type=float, default=DEFAULT_FRAME_CHANGE_THRESHOLD)
    p2.add_argument("--min-repeat-streak", type=int, default=DEFAULT_MIN_REPEAT_STREAK)
    p3 = sub.add_parser("audit-revisit", parents=[fmt], help="Audit world-revisit landmark, object, and pixel parity.")
    p3.add_argument("--trace", required=True, type=Path)
    p3.add_argument("--max-landmark-drift", type=float, default=DEFAULT_MAX_LANDMARK_DRIFT)
    p3.add_argument("--min-similarity", type=float, default=DEFAULT_MIN_REVISIT_SIMILARITY)
    return parser

def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    try:
        if a.command == "audit-hud-parity":
            roi = _parse_int_csv(a.roi, 4, "roi") if a.roi is not None else None
            rgb = _parse_int_csv(a.fill_rgb, 3, "fill_rgb") if a.fill_rgb is not None else None
            res = audit_hud_parity(a.frame, a.state, roi=roi, fill_rgb=rgb, color_tol=a.color_tol,
                                   tolerance=a.tolerance, field=a.field, spec=a.spec, require_settled=a.require_settled)
        elif a.command == "detect-stale-vision":
            res = detect_stale_vision(a.trace, frame_change_threshold=a.frame_change_threshold,
                                      min_repeat_streak=a.min_repeat_streak)
        else:
            res = audit_revisit(a.trace, max_landmark_drift=a.max_landmark_drift, min_similarity=a.min_similarity)
    except _SAFE_ERRORS as exc:
        res = _fail(a.command.replace("-", "_"), "invalid_input", [str(exc)])
    print(_format_markdown(a.command, res) if a.format == "markdown" else json.dumps(res, indent=2))
    return 0 if res.get("valid") is True else 1
if __name__ == "__main__": raise SystemExit(main())
