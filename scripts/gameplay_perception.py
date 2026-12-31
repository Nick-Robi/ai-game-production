#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.engine_qa_pipeline import decode_frame

SCHEMA_VERSION = "1.0.0"
DEFAULT_HUD_PARITY_TOLERANCE = 0.05
DEFAULT_VISUAL_CHANGE_THRESHOLD = 0.04
DEFAULT_REPEAT_THRESHOLD = 3
DEFAULT_REVISIT_MAX_DELTA = 0.05
SETTLED_PLAY_STATES = frozenset({"finished", "idle", "settled"})


def _rgb_dist(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _frame_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_rest_state_settled(
    state_payload: dict[str, Any],
    hud_spec: dict[str, Any] | None = None,
    *,
    require_settled: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    unsettled: list[str] = []
    must_prove = require_settled or bool((hud_spec or {}).get("require_settled") is True)
    ui_settled = state_payload.get("ui_settled") if isinstance(state_payload, dict) else None
    if ui_settled is False:
        errors.append("ui_not_settled:explicit_unsettled_state")
    elif ui_settled is not None and not isinstance(ui_settled, bool):
        errors.append("ui_not_settled:invalid_ui_settled_flag")
    has_anim_key = isinstance(state_payload, dict) and ("animations" in state_payload or "active_animations" in state_payload)
    for key in ("animations", "active_animations"):
        if not isinstance(state_payload, dict) or key not in state_payload:
            continue
        raw = state_payload[key]
        if not isinstance(raw, list):
            errors.append(f"ui_not_settled:invalid_{key}_list")
            continue
        for idx, item in enumerate(raw):
            if isinstance(item, str) and item.strip():
                unsettled.append(item.strip())
                errors.append(f"ui_not_settled:active_animation:{item.strip()}")
            elif isinstance(item, dict):
                name = str(item.get("animationName") or item.get("name") or f"anim_{idx}").strip()
                pstate = str(item.get("playState") or item.get("play_state") or item.get("state") or "running").strip().lower()
                if pstate not in SETTLED_PLAY_STATES:
                    unsettled.append(name)
                    errors.append(f"ui_not_settled:active_animation:{name}:{pstate}")
            else:
                errors.append(f"ui_not_settled:invalid_animation_entry:{idx}")
    if must_prove and ui_settled is not True and not has_anim_key:
        errors.append("ui_not_settled:missing_settlement_proof")
    return {"settled": not errors, "active_animations": unsettled, "errors": errors}


def check_frame_not_blank(frame: dict[str, Any]) -> dict[str, Any]:
    pixels: list[tuple[int, int, int, int]] = frame["pixels"]
    total = len(pixels)
    if total == 0:
        return {"valid": False, "blank": True, "reason": "empty_frame", "luma_stddev": 0.0, "magenta_ratio": 0.0}
    lumas = [0.2126 * p[0] + 0.7152 * p[1] + 0.0722 * p[2] for p in pixels]
    mean_l = sum(lumas) / total
    stddev = math.sqrt(sum((v - mean_l) ** 2 for v in lumas) / total)
    magenta_ratio = sum(1 for r, g, b, _ in pixels if r >= 230 and g <= 25 and b >= 230) / total
    stats = {"luma_mean": round(mean_l, 2), "luma_stddev": round(stddev, 4), "magenta_ratio": round(magenta_ratio, 4)}
    if stddev < 1.5 and (mean_l <= 5.0 or mean_l >= 250.0 or stddev < 0.25):
        return {"valid": False, "blank": True, "reason": "uniform_or_blank_frame", **stats}
    if magenta_ratio >= 0.15:
        return {"valid": False, "blank": False, "reason": "missing_shader_magenta_frame", **stats}
    return {"valid": True, "blank": False, "reason": "ok", **stats}


def _validate_roi(width: int, height: int, roi: list[int] | tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    if not isinstance(roi, (list, tuple)) or len(roi) != 4:
        raise ValueError(f"ROI must be [x, y, w, h], got {roi!r}")
    x, y, w, h = int(roi[0]), int(roi[1]), int(roi[2]), int(roi[3])
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > width or y + h > height:
        raise ValueError(f"ROI {[x, y, w, h]} out of bounds for {width}x{height} frame")
    return x, y, w, h


def measure_bar_fill_ratio(
    frame: dict[str, Any],
    roi: list[int] | tuple[int, int, int, int],
    *,
    fill_rgb: tuple[int, int, int] | list[int],
    bg_rgb: tuple[int, int, int] | list[int] | None = None,
    color_tolerance: float = 45.0,
    orientation: str = "horizontal",
) -> dict[str, Any]:
    width, height = int(frame["width"]), int(frame["height"])
    x, y, w, h = _validate_roi(width, height, roi)
    pixels: list[tuple[int, int, int, int]] = frame["pixels"]
    target = (int(fill_rgb[0]), int(fill_rgb[1]), int(fill_rgb[2]))
    bg = (int(bg_rgb[0]), int(bg_rgb[1]), int(bg_rgb[2])) if bg_rgb is not None else None
    if orientation not in ("horizontal", "vertical"):
        raise ValueError(f"Unsupported bar orientation: {orientation}")

    def _is_filled(px: tuple[int, int, int, int]) -> bool:
        rgb = (px[0], px[1], px[2])
        d_fill = _rgb_dist(rgb, target)
        return d_fill <= color_tolerance and (bg is None or d_fill < _rgb_dist(rgb, bg))

    filled_pixels = active_slices = 0
    outer, inner, denom = ((range(x, x + w), range(y, y + h), h) if orientation == "horizontal" else (range(y, y + h), range(x, x + w), w))
    for o in outer:
        hits = 0
        for i in inner:
            px = pixels[i * width + o] if orientation == "horizontal" else pixels[o * width + i]
            if _is_filled(px):
                hits += 1
                filled_pixels += 1
        if hits * 2 >= denom:
            active_slices += 1
    slice_ratio = active_slices / (w if orientation == "horizontal" else h)
    total_pixels = w * h
    return {
        "roi": [x, y, w, h], "orientation": orientation, "fill_ratio": round(slice_ratio, 4),
        "pixel_fill_ratio": round(filled_pixels / total_pixels, 4), "filled_pixels": filled_pixels, "total_pixels": total_pixels,
    }


def compute_frame_delta(
    frame_a: dict[str, Any], frame_b: dict[str, Any], *, roi: list[int] | tuple[int, int, int, int] | None = None,
) -> dict[str, Any]:
    wa, ha, wb, hb = int(frame_a["width"]), int(frame_a["height"]), int(frame_b["width"]), int(frame_b["height"])
    if (wa, ha) != (wb, hb):
        raise ValueError(f"Frame dimension mismatch: {wa}x{ha} vs {wb}x{hb}")
    x, y, w, h = _validate_roi(wa, ha, roi) if roi is not None else (0, 0, wa, ha)
    pa, pb = frame_a["pixels"], frame_b["pixels"]
    diff_sum, changed, count = 0.0, 0, w * h
    for cy in range(y, y + h):
        row = cy * wa
        for cx in range(x, x + w):
            a, b = pa[row + cx], pb[row + cx]
            dr, dg, db = abs(a[0] - b[0]), abs(a[1] - b[1]), abs(a[2] - b[2])
            diff_sum += (dr + dg + db) / (3.0 * 255.0)
            if max(dr, dg, db) >= 16:
                changed += 1
    return {"roi": [x, y, w, h], "mean_abs_delta": round(diff_sum / count, 6), "changed_pixel_ratio": round(changed / count, 6)}


def _nested_get(payload: dict[str, Any], dotted_key: str) -> Any:
    cur: Any = payload
    for part in dotted_key.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(f"Missing state field: {dotted_key}")
        cur = cur[part]
    return cur


def audit_hud_parity(
    frame_path: Path,
    state_payload: dict[str, Any],
    hud_spec: dict[str, Any],
    *,
    tolerance: float | None = None,
    require_settled: bool = False,
) -> dict[str, Any]:
    tol = DEFAULT_HUD_PARITY_TOLERANCE if tolerance is None else float(tolerance)
    errors: list[str] = []
    checks: list[dict[str, Any]] = []
    mismatches: list[dict[str, Any]] = []
    settlement = check_rest_state_settled(state_payload, hud_spec, require_settled=require_settled)
    if not settlement["settled"]:
        errors.extend(settlement["errors"])
    frame = decode_frame(Path(frame_path))
    blank_check = check_frame_not_blank(frame)
    if not blank_check["valid"]:
        errors.append(f"frame_rejected:{blank_check['reason']}")
    bars = hud_spec.get("bars")
    if not isinstance(bars, list) or not bars:
        errors.append("hud_spec_missing_bars")
        bars = []
    for idx, bar in enumerate(bars):
        if not isinstance(bar, dict):
            errors.append(f"invalid_bar_spec:{idx}")
            continue
        name = str(bar.get("name") or f"bar_{idx}")
        try:
            if "expected_ratio" in bar:
                expected = max(0.0, min(1.0, float(bar["expected_ratio"])))
            else:
                val, mx = float(_nested_get(state_payload, str(bar["value_key"]))), float(_nested_get(state_payload, str(bar["max_key"])))
                if mx <= 0.0:
                    raise ValueError(f"non_positive_max:{bar['max_key']}")
                expected = max(0.0, min(1.0, val / mx))
            measured = measure_bar_fill_ratio(
                frame, bar["roi"], fill_rgb=bar["fill_rgb"], bg_rgb=bar.get("bg_rgb"),
                color_tolerance=float(bar.get("color_tolerance", 45.0)), orientation=str(bar.get("orientation", "horizontal")),
            )
            delta = abs(measured["fill_ratio"] - expected)
            bar_ok = delta <= tol
            rec = {
                "name": name, "expected_ratio": round(expected, 4), "observed_ratio": measured["fill_ratio"],
                "delta": round(delta, 4), "tolerance": round(tol, 4), "passed": bar_ok, "roi": measured["roi"],
            }
            checks.append(rec)
            if not bar_ok:
                mismatches.append(rec)
                errors.append(f"hud_parity_mismatch:{name}:expected={expected:.4f}:observed={measured['fill_ratio']:.4f}:delta={delta:.4f}")
        except (KeyError, TypeError, ValueError) as exc:
            errors.append(f"bar_check_error:{name}:{exc}")
    passed = not errors
    return {
        "schema_version": SCHEMA_VERSION, "verdict": "PASS" if passed else "FAIL", "passed": passed,
        "frame": str(frame_path), "backend": str(hud_spec.get("backend", "software_rasterizer")),
        "frame_check": blank_check, "rest_state_check": settlement, "checks": checks, "mismatches": mismatches, "errors": errors,
    }


def detect_stale_vision(
    trace_events: list[dict[str, Any]],
    *,
    visual_change_threshold: float = DEFAULT_VISUAL_CHANGE_THRESHOLD,
    repeat_threshold: int = DEFAULT_REPEAT_THRESHOLD,
) -> dict[str, Any]:
    if not isinstance(trace_events, list) or not trace_events:
        return {
            "schema_version": SCHEMA_VERSION, "verdict": "FAIL", "passed": False,
            "action_history_overrides_vision": False, "stale_observation_events": [], "override_incidents": [],
            "errors": ["empty_trace_events"],
        }
    stale_obs: list[dict[str, Any]] = []
    override_incidents: list[dict[str, Any]] = []
    prev_frame: dict[str, Any] | None = None
    last_frame_hash: str | None = None
    prev_action: str | None = None
    watch_action: str | None = None
    watch_start_step: int | None = None
    watch_delta, watch_streak = 0.0, 0

    for idx, ev in enumerate(trace_events):
        step, action = int(ev.get("step", idx)), str(ev.get("action") or "")
        obs_hash, frame_hash, visual_delta = ev.get("observation_hash"), str(ev.get("frame_hash") or ""), ev.get("visual_delta")
        if ev.get("frame_path"):
            fp = Path(str(ev["frame_path"]))
            cur_frame = decode_frame(fp)
            frame_hash = frame_hash or _frame_sha256(fp)
            if visual_delta is None and prev_frame is not None:
                visual_delta = compute_frame_delta(prev_frame, cur_frame)["mean_abs_delta"]
            prev_frame = cur_frame
        delta_val = float(visual_delta) if visual_delta is not None else 0.0
        if obs_hash and last_frame_hash and str(obs_hash) != last_frame_hash:
            stale_obs.append({"step": step, "expected_frame_hash": last_frame_hash, "used_observation_hash": str(obs_hash)})
        if delta_val >= visual_change_threshold and prev_action is not None:
            if action == prev_action:
                if watch_action != action:
                    watch_action, watch_start_step, watch_delta, watch_streak = action, step, delta_val, 1
                else:
                    watch_streak += 1
            else:
                watch_action, watch_streak = None, 0
        elif watch_action is not None:
            watch_streak = (watch_streak + 1) if action == watch_action else 0
            if watch_streak == 0:
                watch_action = None
        if watch_action is not None and watch_streak == repeat_threshold:
            override_incidents.append({
                "start_step": watch_start_step, "detected_step": step, "repeated_action": watch_action,
                "consecutive_repeats_after_change": watch_streak, "trigger_visual_delta": round(watch_delta, 4),
            })
        prev_action = action
        if frame_hash:
            last_frame_hash = frame_hash

    errors = ([f"stale_observation_hash:{len(stale_obs)}"] if stale_obs else []) + (
        [f"action_history_overrides_vision:{len(override_incidents)}"] if override_incidents else []
    )
    passed = not errors
    return {
        "schema_version": SCHEMA_VERSION, "verdict": "PASS" if passed else "FAIL", "passed": passed,
        "steps_audited": len(trace_events), "action_history_overrides_vision": bool(override_incidents),
        "stale_observation_events": stale_obs, "override_incidents": override_incidents, "errors": errors,
    }


def audit_revisit(
    before_frame_path: Path,
    after_frame_path: Path,
    before_state: dict[str, Any],
    after_state: dict[str, Any],
    *,
    max_visual_delta: float = DEFAULT_REVISIT_MAX_DELTA,
    landmark_rois: dict[str, list[int]] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    f_before, f_after = decode_frame(Path(before_frame_path)), decode_frame(Path(after_frame_path))
    for label, frm in (("before", f_before), ("after", f_after)):
        chk = check_frame_not_blank(frm)
        if not chk["valid"]:
            errors.append(f"{label}_frame_invalid:{chk['reason']}")
    global_delta = compute_frame_delta(f_before, f_after)
    if global_delta["mean_abs_delta"] > max_visual_delta:
        errors.append(f"revisit_global_visual_drift:{global_delta['mean_abs_delta']:.4f}>{max_visual_delta:.4f}")
    roi_deltas: dict[str, dict[str, Any]] = {}
    for name, roi in (landmark_rois or {}).items():
        d = compute_frame_delta(f_before, f_after, roi=roi)
        roi_deltas[name] = d
        if d["mean_abs_delta"] > max_visual_delta:
            errors.append(f"revisit_landmark_visual_drift:{name}:{d['mean_abs_delta']:.4f}>{max_visual_delta:.4f}")
    b_lm = before_state.get("landmarks") if isinstance(before_state.get("landmarks"), dict) else {}
    a_lm = after_state.get("landmarks") if isinstance(after_state.get("landmarks"), dict) else {}
    errors.extend(f"revisit_landmark_state_drift:{lid}" for lid, lval in b_lm.items() if lid not in a_lm or a_lm[lid] != lval)
    b_fl = before_state.get("persistent_flags") if isinstance(before_state.get("persistent_flags"), dict) else {}
    a_fl = after_state.get("persistent_flags") if isinstance(after_state.get("persistent_flags"), dict) else {}
    errors.extend(f"revisit_persistent_flag_reset:{fk}" for fk, fv in b_fl.items() if fk not in a_fl or a_fl[fk] != fv)
    removed = {str(x) for x in (before_state.get("removed_objects") or [])}
    resurrected = sorted(removed & {str(x) for x in (after_state.get("active_objects") or [])})
    errors.extend(f"revisit_object_resurrected:{obj}" for obj in resurrected)
    passed = not errors
    return {
        "schema_version": SCHEMA_VERSION, "verdict": "PASS" if passed else "FAIL", "passed": passed,
        "global_delta": global_delta, "landmark_roi_deltas": roi_deltas, "resurrected_objects": resurrected, "errors": errors,
    }


def _format_markdown(command: str, payload: dict[str, Any]) -> str:
    lines = [f"# Gameplay Perception `{command}`: {payload['verdict']}"]
    lines.extend(f"- ERROR: `{err}`" for err in (payload.get("errors") or []))
    if not payload.get("errors"):
        lines.append("- All perception checks passed.")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gameplay_perception.py",
        description="Semantic HUD parity, rest-state settlement, Action-History-Overrides-Vision, and Nostos revisit auditor.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p1 = sub.add_parser("audit-hud-parity", help="Cross-check rendered HUD bar pixel fill ratios against authoritative state JSON.")
    p1.add_argument("--frame", type=Path, required=True)
    p1.add_argument("--state", type=Path, required=True)
    p1.add_argument("--spec", type=Path, required=True)
    p1.add_argument("--tolerance", type=float, default=None)
    p1.add_argument("--require-settled", action="store_true")
    p1.add_argument("--format", choices=("json", "markdown"), default="json")

    p2 = sub.add_parser("detect-stale-vision", help="Detect Action-History-Overrides-Vision repetition loops and stale observation hashes.")
    p2.add_argument("--trace", type=Path, required=True)
    p2.add_argument("--visual-change-threshold", type=float, default=DEFAULT_VISUAL_CHANGE_THRESHOLD)
    p2.add_argument("--repeat-threshold", type=int, default=DEFAULT_REPEAT_THRESHOLD)
    p2.add_argument("--format", choices=("json", "markdown"), default="json")

    p3 = sub.add_parser("audit-revisit", help="Verify Nostos spatial revisit visual and persistent-object consistency.")
    p3.add_argument("--before-frame", type=Path, required=True)
    p3.add_argument("--after-frame", type=Path, required=True)
    p3.add_argument("--before-state", type=Path, required=True)
    p3.add_argument("--after-state", type=Path, required=True)
    p3.add_argument("--max-visual-delta", type=float, default=DEFAULT_REVISIT_MAX_DELTA)
    p3.add_argument("--format", choices=("json", "markdown"), default="json")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "audit-hud-parity":
        res = audit_hud_parity(
            args.frame, json.loads(args.state.read_text(encoding="utf-8")),
            json.loads(args.spec.read_text(encoding="utf-8")),
            tolerance=args.tolerance, require_settled=bool(args.require_settled),
        )
    elif args.command == "detect-stale-vision":
        raw = json.loads(args.trace.read_text(encoding="utf-8"))
        events = raw["events"] if isinstance(raw, dict) and isinstance(raw.get("events"), list) else raw
        res = detect_stale_vision(events, visual_change_threshold=args.visual_change_threshold, repeat_threshold=args.repeat_threshold)
    else:
        before_st = json.loads(args.before_state.read_text(encoding="utf-8"))
        after_st = json.loads(args.after_state.read_text(encoding="utf-8"))
        rois = before_st.get("landmark_rois") if isinstance(before_st.get("landmark_rois"), dict) else None
        res = audit_revisit(args.before_frame, args.after_frame, before_st, after_st, max_visual_delta=args.max_visual_delta, landmark_rois=rois)
    print(_format_markdown(args.command, res) if args.format == "markdown" else json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
