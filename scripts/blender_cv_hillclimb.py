#!/usr/bin/env python3
from __future__ import annotations

import argparse, json, math, os, re, shlex, shutil, subprocess, sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import cv_depth_oracle as _cv_oracle

SCHEMA_VERSION, REPO_ROOT = "1.0.0", Path(__file__).resolve().parents[1]
DEFAULT_NORMAL_TOL_DEG = _cv_oracle.DEFAULT_NORMAL_TOL_DEG
DEFAULT_DEPTH_TOL_MM = _cv_oracle.DEFAULT_DEPTH_TOL_MM
DEFAULT_MAX_ASYM_PX = _cv_oracle.DEFAULT_MAX_ASYM_PX
DIRECTIVE_KEY_RE, _PLACEHOLDER_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$"), re.compile(r"\{([a-z_]+)\}")
FRONT_ANGLE_TOKENS = frozenset({"0", "0deg", "front", "front_0", "front0", "frontal"})
_REPORT_META_KEYS = frozenset({"valid", "angle_count", "regressed_angles", "overall_status", "schema_version", "command", "backend", "output_image"})
_VALID_STATUSES = frozenset({"IMPROVE", "IMPROVED", "PASS", "KEEP", "HOLD", "NEUTRAL", "REGRESS", "REGRESSED", "FAIL", "REVERT"})
_REGRESS_STATUSES = frozenset({"REGRESS", "REGRESSED", "FAIL", "REVERT"})

resolve_cv_backend = _cv_oracle.resolve_cv_backend
save_depth_npy = _cv_oracle.save_depth_npy
save_normal_npy = _cv_oracle.save_normal_npy
evaluate_depth_residual = _cv_oracle.evaluate_depth_residual
evaluate_normal_residual = _cv_oracle.evaluate_normal_residual
emit_edit_directives = _cv_oracle.emit_edit_directives


def load_depth_npy(path: Path | str, *, backend: str = "auto") -> list[list[float]]:
    # WHY(invariant): `GEMINI.md` zero-pickle policy requires `allow_pickle=False` on every `.npy` load.
    return _cv_oracle.load_depth_npy(path, backend=backend)


def _is_finite(val: Any) -> bool: return not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(float(val))
def _is_strict_int(val: Any) -> bool: return isinstance(val, int) and not isinstance(val, bool)
def _req_float(val: Any, name: str, *, lo: float | None = None, hi: float | None = None) -> float:
    if not _is_finite(val): raise ValueError(f"{name} must be finite, got {val!r}")
    fv = float(val)
    if (lo is not None and fv < lo) or (hi is not None and fv > hi): raise ValueError(f"{name}={fv} out of bounds [{lo}, {hi}]")
    return fv
def _req_int(val: Any, name: str, *, lo: int) -> int:
    if not _is_strict_int(val) or int(val) < lo: raise ValueError(f"{name} must be int >= {lo}, got {val!r}")
    return int(val)
def validate_outside_game(path: Path | str, name: str, *, repo_root: Path = REPO_ROOT) -> Path:
    raw = str(path).strip()
    if not raw: raise ValueError(f"{name} path must be non-empty")
    p = Path(raw)
    resolved = p.resolve() if p.is_absolute() else (repo_root / p).resolve()
    try: resolved.relative_to((repo_root / "game").resolve()); in_game = True
    except ValueError: in_game = False
    if in_game: raise ValueError(f"{name} must stay strictly outside game/: {p}")
    return p
def validate_directive_key(key: str) -> str:
    if not isinstance(key, str): raise ValueError(f"directive_key must be str, got {type(key).__name__}")
    if key and not DIRECTIVE_KEY_RE.fullmatch(key): raise ValueError(f"Invalid directive_key {key!r}")
    return key
def parse_command_template(cmd_template: str | list[str]) -> list[str]:
    if isinstance(cmd_template, list):
        if not cmd_template or not all(isinstance(t, str) and t != "" for t in cmd_template): raise ValueError("Command argv list must contain non-empty strings")
        return list(cmd_template)
    if not isinstance(cmd_template, str) or not cmd_template.strip(): raise ValueError("Command template must be a non-empty string or argv list")
    raw = cmd_template.strip()
    if raw.startswith("["):
        parsed = json.loads(raw)
        if not isinstance(parsed, list) or not parsed or not all(isinstance(t, str) and t != "" for t in parsed): raise ValueError("JSON command template must be a non-empty list of strings")
        return list(parsed)
    use_posix = os.name != "nt"
    tokens = shlex.split(raw, posix=use_posix)
    if not use_posix: tokens = [t[1:-1] if len(t) >= 2 and t[0] == t[-1] and t[0] in ('"', "'") else t for t in tokens]
    if not tokens: raise ValueError("Parsed command template produced empty argv")
    return tokens
def render_command_argv(cmd_template: str | list[str], variables: dict[str, str]) -> list[str]:
    def _sub(m: re.Match[str]) -> str:
        if m.group(1) not in variables: raise ValueError(f"Unknown command placeholder '{{{m.group(1)}}}'")
        return str(variables[m.group(1)])
    out: list[str] = []
    for tok in parse_command_template(cmd_template):
        if ("{" in tok or "}" in tok) and _PLACEHOLDER_RE.search(tok) is None: raise ValueError(f"Malformed placeholder syntax in token: {tok!r}")
        out.append(_PLACEHOLDER_RE.sub(_sub, tok))
    return out
def atomic_copy_file(src: Path, dst: Path) -> Path:
    if not src.is_file(): raise FileNotFoundError(f"Missing source blend file: {src}")
    if src.resolve() == dst.resolve(): raise ValueError(f"Source and destination must be distinct: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True); tmp = dst.parent / f".{dst.name}.tmp.{os.getpid()}"
    try:
        shutil.copy2(src, tmp)
        # WHY(invariant): Atomic `os.replace` on distinct `src`/`dst` prevents partial `best_blend` writes on crash or revert.
        os.replace(tmp, dst)
    except Exception: tmp.unlink(missing_ok=True); raise
    return dst
def create_fresh_evidence_dir(evidence_root: Path | str, prefix: str = "hillclimb") -> Path:
    root = Path(evidence_root); root.mkdir(parents=True, exist_ok=True); stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    for seq in range(1, 10000):
        cand = root / f"{prefix}_{stamp}_{seq:04d}"
        try: cand.mkdir(parents=False, exist_ok=False); return cand
        except FileExistsError: continue
    raise RuntimeError(f"Unable to allocate fresh evidence directory under {root}")
def evaluate_preflight_qa(qa_report: Any, *, min_score: float = 5.0) -> tuple[bool, list[str]]:
    min_sc = _req_float(min_score, "min_score", lo=0.0, hi=10.0)
    if not isinstance(qa_report, dict): return False, ["qa_report must be a dict"]
    reasons: list[str] = []
    if qa_report.get("valid") is not True: reasons.append("qa_report.valid is not literal True")
    defects = qa_report.get("hard_cap_defects")
    if not isinstance(defects, list): reasons.append("qa_report.hard_cap_defects must be a list")
    elif defects: reasons.append(f"hard_cap_defects present: {defects}")
    score = qa_report.get("score")
    if not _is_finite(score): reasons.append(f"qa_report.score must be finite, got {score!r}")
    elif float(score) < min_sc: reasons.append(f"qa_report.score={float(score):.2f} < {min_sc:.2f}")
    return not reasons, reasons


@dataclass
class IterationOutcome:
    decision: str
    error_score: float
    directive_key: str = ""
    normal_p95_deg: float | None = None
    depth_p95_mm: float | None = None
    off_front_regressions: list[str] = field(default_factory=list)
    gate_report: dict[str, Any] = field(default_factory=dict)


class HillClimbRunner:
    def __init__(self, *, work_blend: Path | str, best_blend: Path | str, evidence_root: Path | str, max_iters: int = 12, patience: int = 3, error_threshold: float = 0.05, min_qa_score: float = 5.0, normal_tol_deg: float = DEFAULT_NORMAL_TOL_DEG, depth_tol_mm: float = DEFAULT_DEPTH_TOL_MM, initial_step_scale: float = 1.0, damp_factor: float = 0.5, min_step_scale: float = 0.0625, taboo_cooldown: int = 2, repo_root: Path = REPO_ROOT) -> None:
        self.max_iters, self.patience = _req_int(max_iters, "max_iters", lo=1), _req_int(patience, "patience", lo=1)
        self.error_threshold, self.min_qa_score = _req_float(error_threshold, "error_threshold", lo=0.0), _req_float(min_qa_score, "min_qa_score", lo=0.0, hi=10.0)
        self.normal_tol_deg, self.depth_tol_mm = _req_float(normal_tol_deg, "normal_tol_deg", lo=0.0), _req_float(depth_tol_mm, "depth_tol_mm", lo=0.0)
        self.step_scale, self.damp_factor = _req_float(initial_step_scale, "initial_step_scale", lo=1e-9), _req_float(damp_factor, "damp_factor", lo=1e-6, hi=1.0 - 1e-6)
        self.min_step_scale, self.taboo_cooldown = _req_float(min_step_scale, "min_step_scale", lo=1e-9, hi=self.step_scale), _req_int(taboo_cooldown, "taboo_cooldown", lo=0)
        self.work_blend, self.best_blend, self.evidence_root = validate_outside_game(work_blend, "work_blend", repo_root=repo_root), validate_outside_game(best_blend, "best_blend", repo_root=repo_root), validate_outside_game(evidence_root, "evidence_root", repo_root=repo_root)
        if self.work_blend.resolve() == self.best_blend.resolve(): raise ValueError(f"work_blend and best_blend must be distinct: {self.work_blend}")
        self.taboo_map: dict[str, int] = {}

    def _tick_taboo(self) -> None:
        for k in list(self.taboo_map):
            if self.taboo_map[k] <= 1: del self.taboo_map[k]
            else: self.taboo_map[k] -= 1

    def run(self, *, preflight_fn: Callable[[Path, Path], dict[str, Any]], step_fn: Callable[[int, Path, Path, float, list[str]], IterationOutcome], initial_error: float = float("inf")) -> dict[str, Any]:
        if isinstance(initial_error, bool) or not isinstance(initial_error, (int, float)) or math.isnan(float(initial_error)) or float(initial_error) < 0.0: raise ValueError(f"Invalid initial_error: {initial_error!r}")
        run_dir = create_fresh_evidence_dir(self.evidence_root, prefix="hillclimb")
        pdir = run_dir / "preflight"; pdir.mkdir(parents=False, exist_ok=False)
        qa_rep = preflight_fn(self.work_blend, pdir)
        qa_ok, qa_reasons = evaluate_preflight_qa(qa_rep, min_score=self.min_qa_score)
        (pdir / "qa_preflight.json").write_text(json.dumps(qa_rep, indent=2) + "\n", encoding="utf-8")
        if not qa_ok:
            summary = {"schema_version": SCHEMA_VERSION, "status": "PREFLIGHT_BLOCKED", "run_dir": str(run_dir), "preflight_ok": False, "preflight_reasons": qa_reasons, "iterations_run": 0, "best_error": None, "best_blend": str(self.best_blend), "history": []}
            (run_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
            return summary
        atomic_copy_file(self.work_blend, self.best_blend)
        best_err, streak, history, stop_reason = float(initial_error), 0, [], "MAX_ITERS_REACHED"
        for idx in range(1, self.max_iters + 1):
            idir = run_dir / f"iter_{idx:02d}"; idir.mkdir(parents=False, exist_ok=False)
            out = step_fn(idx, self.work_blend, idir, self.step_scale, sorted(self.taboo_map))
            dkey, dec = validate_directive_key(out.directive_key), str(out.decision).strip().upper()
            err = float(out.error_score) if not isinstance(out.error_score, bool) else float("nan")
            bad_res = (not math.isfinite(err)) or (out.normal_p95_deg is not None and (not _is_finite(out.normal_p95_deg) or float(out.normal_p95_deg) > self.normal_tol_deg)) or (out.depth_p95_mm is not None and (not _is_finite(out.depth_p95_mm) or float(out.depth_p95_mm) > self.depth_tol_mm))
            if bad_res: dec = "REVERT"
            promoted = rolled_back = False
            if dec == "KEEP" and err < best_err:
                atomic_copy_file(self.work_blend, self.best_blend); best_err, streak, promoted = err, 0, True; self._tick_taboo()
            elif dec == "REVERT":
                atomic_copy_file(self.best_blend, self.work_blend); self.step_scale *= self.damp_factor; streak, rolled_back = streak + 1, True
                if dkey and self.taboo_cooldown > 0: self.taboo_map[dkey] = self.taboo_cooldown
            else:
                atomic_copy_file(self.best_blend, self.work_blend); streak, rolled_back = streak + 1, True; self._tick_taboo()
            rec = {"iter": idx, "iter_dir": str(idir), "decision": dec, "error_score": err if math.isfinite(err) else None, "best_error": best_err if math.isfinite(best_err) else None, "promoted": promoted, "rolled_back": rolled_back, "step_scale_after": round(self.step_scale, 6), "directive_key": dkey, "off_front_regressions": list(out.off_front_regressions), "active_taboo": sorted(self.taboo_map)}
            history.append(rec); (idir / "iteration_receipt.json").write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
            if math.isfinite(best_err) and best_err <= self.error_threshold: stop_reason = "ERROR_THRESHOLD_MET"; break
            if self.step_scale < self.min_step_scale: stop_reason = "STEP_SCALE_EXHAUSTED"; break
            if streak >= self.patience: stop_reason = "PATIENCE_EXHAUSTED"; break
        summary = {"schema_version": SCHEMA_VERSION, "status": "CONVERGED" if stop_reason == "ERROR_THRESHOLD_MET" else stop_reason, "run_dir": str(run_dir), "preflight_ok": True, "preflight_reasons": [], "iterations_run": len(history), "best_error": best_err if math.isfinite(best_err) else None, "final_step_scale": round(self.step_scale, 6), "best_blend": str(self.best_blend), "active_taboo": sorted(self.taboo_map), "history": history}
        (run_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        return summary


def _check_valid_bool(obj: dict[str, Any], label: str) -> str | None:
    if "valid" not in obj: return None
    return f"{label}: 'valid' must be literal bool, got {type(obj['valid']).__name__}" if type(obj["valid"]) is not bool else (None if obj["valid"] is True else f"{label}: marked valid=false")
def _extract_angle_metrics(raw: Any, label: str) -> tuple[dict[str, float] | None, str | None]:
    if not isinstance(raw, dict): return None, f"{label}: expected dict"
    if (err := _check_valid_bool(raw, label)) is not None: return None, err
    if "empty_mask" in raw and (type(raw["empty_mask"]) is not bool or raw["empty_mask"]): return None, f"{label}: empty or non-bool empty_mask"
    out: dict[str, float] = {}
    for k, lo, hi in (("iou", 0.0, 1.0), ("edge_overlap", 0.0, 1.0), ("chamfer_px", 0.0, None)):
        if k not in raw or not _is_finite(raw[k]) or float(raw[k]) < lo or (hi is not None and float(raw[k]) > hi): return None, f"{label}: invalid '{k}'"
        out[k] = float(raw[k])
    lab_key = "lab_delta_e" if "lab_delta_e" in raw else ("lab_de_mean" if "lab_de_mean" in raw else "")
    if not lab_key or not _is_finite(raw[lab_key]) or float(raw[lab_key]) < 0.0: return None, f"{label}: invalid lab_delta_e/lab_de_mean"
    out["lab_delta_e"] = float(raw[lab_key]); return out, None
def _validate_report_consistency(rep: Any, label: str, inv: list[str], require_angles: bool) -> tuple[dict[str, Any] | None, set[str], str | None]:
    if not isinstance(rep, dict): inv.append(f"{label} must be a dict."); return None, set(), None
    angles = rep.get("angles") if "angles" in rep else (None if require_angles else {k: v for k, v in rep.items() if k not in _REPORT_META_KEYS})
    if not isinstance(angles, dict) or not angles: inv.append(f"{label} missing non-empty 'angles' dict."); return None, set(), None
    if (ve := _check_valid_bool(rep, label)) is not None: inv.append(ve)
    if "angle_count" in rep and (not _is_strict_int(rep["angle_count"]) or rep["angle_count"] != len(angles)): inv.append(f"{label} angle_count={rep['angle_count']!r} != len(angles)={len(angles)}.")
    os_norm = None
    if "overall_status" in rep:
        if not isinstance(rep["overall_status"], str) or rep["overall_status"].strip().upper() not in _VALID_STATUSES: inv.append(f"{label} invalid overall_status={rep['overall_status']!r}.")
        else: os_norm = rep["overall_status"].strip().upper()
    decl_reg: set[str] = set()
    if "regressed_angles" in rep:
        ra = rep["regressed_angles"]
        if not isinstance(ra, list) or not all(isinstance(a, str) and a in angles for a in ra): inv.append(f"{label} regressed_angles must list valid angle names.")
        else:
            decl_reg = set(ra)
            if os_norm in _REGRESS_STATUSES and not decl_reg: inv.append(f"{label} overall_status={os_norm} with empty regressed_angles.")
            if decl_reg and os_norm is not None and os_norm not in _REGRESS_STATUSES: inv.append(f"{label} non-empty regressed_angles conflicts with overall_status={os_norm}.")
    for aname, entry in angles.items():
        if isinstance(entry, dict) and "status" in entry:
            sv = entry["status"]
            if not isinstance(sv, str) or sv.strip().upper() not in _VALID_STATUSES: inv.append(f"{label}.{aname}: invalid status={sv!r}.")
            elif sv.strip().upper() in _REGRESS_STATUSES:
                if "regressed_angles" in rep and isinstance(rep["regressed_angles"], list) and aname not in decl_reg: inv.append(f"{label}.{aname}: REGRESS omitted from regressed_angles.")
                decl_reg.add(aname)
                if os_norm is not None and os_norm not in _REGRESS_STATUSES: inv.append(f"{label}.{aname}: REGRESS conflicts with overall_status={os_norm}.")
    return angles, decl_reg, os_norm


def hill_climb_gate(*, compare_data: Any = None, prev_data: Any = None, curr_data: Any = None, gap_data: Any = None, normal_p95_deg: float | None = None, depth_p95_mm: float | None = None, normal_tol_deg: float = DEFAULT_NORMAL_TOL_DEG, depth_tol_mm: float = DEFAULT_DEPTH_TOL_MM, iou_tol: float = 0.005, chamfer_tol: float = 0.25, edge_tol: float = 0.005, lab_tol: float = 0.5, max_clip_pct: float = 0.5) -> dict[str, Any]:
    improved, held, regressed, off_front, reasons, inv, per_angle, decl_reg, os_reg, pairs = [], [], [], [], [], [], {}, set(), False, []
    if compare_data is not None and (prev_data is not None or curr_data is not None): inv.append("Supply either compare_data or prev_data+curr_data, not both.")
    elif compare_data is not None:
        angs, dr, os_s = _validate_report_consistency(compare_data, "compare_data", inv, True)
        decl_reg |= dr; os_reg = os_s in _REGRESS_STATUSES
        for a, info in (angs or {}).items():
            if not isinstance(info, dict) or (ve := _check_valid_bool(info, a)) is not None: inv.append(ve or f"{a}: malformed angle entry."); continue
            pm, pe = _extract_angle_metrics(info.get("prev"), f"{a}.prev"); cm, ce = _extract_angle_metrics(info.get("curr"), f"{a}.curr")
            if pe or ce or pm is None or cm is None: inv.append(pe or ce or f"{a}: invalid metrics")
            else: pairs.append((a, pm, cm))
    elif prev_data is not None or curr_data is not None:
        pa, _, _ = _validate_report_consistency(prev_data, "prev_data", inv, False); ca, dr, os_s = _validate_report_consistency(curr_data, "curr_data", inv, False)
        decl_reg |= dr; os_reg = os_s in _REGRESS_STATUSES
        if pa is not None and ca is not None:
            if set(pa) != set(ca): inv.append("Angle set mismatch between prev_data and curr_data.")
            for a in sorted(set(pa) & set(ca)):
                pm, pe = _extract_angle_metrics(pa[a], f"{a}.prev"); cm, ce = _extract_angle_metrics(ca[a], f"{a}.curr")
                if pe or ce or pm is None or cm is None: inv.append(pe or ce or f"{a}: invalid metrics")
                else: pairs.append((a, pm, cm))
    for a, pm, cm in pairs:
        dl = {"delta_iou": cm["iou"] - pm["iou"], "delta_chamfer_px": cm["chamfer_px"] - pm["chamfer_px"], "delta_edge_overlap": cm["edge_overlap"] - pm["edge_overlap"], "delta_lab_delta_e": cm["lab_delta_e"] - pm["lab_delta_e"]}
        rlist = [m for cond, m in ((dl["delta_iou"] < -iou_tol, f"iou {dl['delta_iou']:+.4f}"), (dl["delta_chamfer_px"] > chamfer_tol, f"chamfer {dl['delta_chamfer_px']:+.3f}px"), (dl["delta_edge_overlap"] < -edge_tol, f"edge {dl['delta_edge_overlap']:+.4f}"), (dl["delta_lab_delta_e"] > lab_tol, f"lab {dl['delta_lab_delta_e']:+.3f}")) if cond]
        if rlist:
            st = "REGRESS"; regressed.append(a); reasons.append(f"{a}: REGRESS ({', '.join(rlist)})")
            if a.strip().lower().replace("-", "_") not in FRONT_ANGLE_TOKENS: off_front.append(a)
        elif dl["delta_iou"] > iou_tol or dl["delta_chamfer_px"] < -chamfer_tol or dl["delta_edge_overlap"] > edge_tol or dl["delta_lab_delta_e"] < -lab_tol: st = "IMPROVED"; improved.append(a)
        else: st = "HOLD"; held.append(a)
        per_angle[a] = {"status": st, "deltas": dl, "reasons": rlist}
    for da in sorted(decl_reg - set(regressed)): inv.append(f"{da}: declared REGRESS contradicts computed metrics.")
    if os_reg and not regressed: inv.append("overall_status=REGRESS without matching regressed angles.")
    if gap_data is not None:
        if not isinstance(gap_data, dict): inv.append("gap_data must be a dict.")
        else:
            if (ge := _check_valid_bool(gap_data, "gap_data")) is not None: inv.append(ge)
            if "clip_mm" in gap_data and "max_gap_mm" in gap_data and _is_finite(gap_data["clip_mm"]) and _is_finite(gap_data["max_gap_mm"]) and float(gap_data["max_gap_mm"]) <= float(gap_data["clip_mm"]): inv.append("gap_data max_gap_mm must exceed clip_mm.")
            views = gap_data.get("views")
            if not isinstance(views, dict) or not views: inv.append("gap_data missing non-empty 'views' dict.")
            else:
                clips: list[float] = []
                for vn, vi in views.items():
                    ve = _check_valid_bool(vi, f"gap:{vn}") if isinstance(vi, dict) else None
                    if not isinstance(vi, dict) or ve is not None or not _is_finite(vi.get("clip_pct")) or not (0.0 <= float(vi["clip_pct"]) <= 100.0): inv.append(ve or f"gap:{vn}: invalid clip_pct."); continue
                    cv = float(vi["clip_pct"]); clips.append(cv)
                    if cv > max_clip_pct:
                        regressed.append(f"gap:{vn}"); reasons.append(f"gap:{vn}: clip_pct {cv:.2f}% > {max_clip_pct:.2f}%")
                        if vn.strip().lower().replace("-", "_") not in FRONT_ANGLE_TOKENS: off_front.append(f"gap:{vn}")
                if "worst_clip_pct" in gap_data and gap_data["worst_clip_pct"] is not None:
                    if not _is_finite(gap_data["worst_clip_pct"]) or (clips and abs(float(gap_data["worst_clip_pct"]) - max(clips)) > 1e-4): inv.append(f"gap_data worst_clip_pct={gap_data['worst_clip_pct']!r} conflicts with views max.")
    for label, val, tol in (("normal_p95_deg", normal_p95_deg, normal_tol_deg), ("depth_p95_mm", depth_p95_mm, depth_tol_mm)):
        if val is not None:
            if not _is_finite(val) or float(val) < 0.0: inv.append(f"{label} must be finite >= 0, got {val!r}.")
            elif float(val) > tol: regressed.append(label); reasons.append(f"{label}={float(val):.4f} > {tol:.4f}")
    reasons.extend(inv)
    if regressed: decision, valid = "REVERT", len(inv) == 0
    elif inv or not per_angle:
        decision, valid = "HOLD", False
        if not per_angle and not inv: reasons.append("No multi-angle metrics supplied (Default-FAIL hold).")
    elif improved: decision, valid = "KEEP", True
    else: decision, valid = "HOLD", True; reasons.append("No angle improved beyond tolerance.")
    return {"schema_version": SCHEMA_VERSION, "command": "verify-gate", "valid": valid, "decision": decision, "angle_count": len(per_angle), "improved_angles": improved, "held_angles": held, "regressed_angles": regressed, "off_front_regressions": off_front, "invalid_reasons": inv, "reasons": reasons, "per_angle_deltas": per_angle}


def _run_json_cmd(cmd_template: str | list[str], variables: dict[str, str]) -> dict[str, Any]:
    proc = subprocess.run(render_command_argv(cmd_template, variables), shell=False, capture_output=True, text=True, check=False)
    if proc.returncode != 0: raise RuntimeError(f"Command failed (rc={proc.returncode}): {proc.stderr[-800:]}")
    return json.loads(proc.stdout)


def _oracle_residuals(args: argparse.Namespace) -> tuple[float | None, float | None, dict[str, Any] | None]:
    depth_mm = (lambda d: d["depth_p95_mm"] if d["valid"] else float("nan"))(evaluate_depth_residual(args.curr_depth_npy, args.target_depth_npy, depth_tol_mm=args.depth_tol_mm)) if (args.curr_depth_npy and args.target_depth_npy) else None
    norm_deg = args.normal_p95_deg if getattr(args, "normal_p95_deg", None) is not None else ((lambda n: n["normal_p95_deg"] if n["valid"] else float("nan"))(evaluate_normal_residual(args.curr_normal, args.target_normal, normal_tol_deg=args.normal_tol_deg)) if (args.curr_normal and args.target_normal) else None)
    directives = emit_edit_directives(curr_depth_npy=args.curr_depth_npy, target_depth_npy=args.target_depth_npy, curr_normal=args.curr_normal, target_normal=args.target_normal, depth_tol_mm=args.depth_tol_mm, normal_tol_deg=args.normal_tol_deg, max_asym_px=args.max_asym_px) if (args.emit_directives and ((args.curr_depth_npy and args.target_depth_npy) or (args.curr_normal and args.target_normal))) else None
    return depth_mm, norm_deg, directives


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="blender_cv_hillclimb.py", description="Out-of-process Blender 5.3 -> host Python CV depth/normal hill-climb runner & Default-FAIL anti-tamper gate.")
    sub = p.add_subparsers(dest="command", required=True)
    rs = sub.add_parser("run-step", help="Execute stateful CV hill-climb loop with pre-flight circuit breaker, atomic promotion, and taboo damping.")
    for fl in ("--work-blend", "--best-blend", "--evidence-root"): rs.add_argument(fl, required=True)
    for fl in ("--qa-json", "--qa-cmd", "--step-cmd", "--curr-depth-npy", "--target-depth-npy", "--curr-normal", "--target-normal", "--out-json"): rs.add_argument(fl, default=None)
    rs.add_argument("--emit-directives", action="store_true"); rs.add_argument("--max-asym-px", type=float, default=DEFAULT_MAX_ASYM_PX)
    rs.add_argument("--max-iters", type=int, default=12); rs.add_argument("--patience", type=int, default=3); rs.add_argument("--taboo-cooldown", type=int, default=2)
    rs.add_argument("--error-threshold", type=float, default=0.05); rs.add_argument("--min-qa-score", type=float, default=5.0); rs.add_argument("--normal-tol-deg", type=float, default=DEFAULT_NORMAL_TOL_DEG)
    rs.add_argument("--depth-tol-mm", type=float, default=DEFAULT_DEPTH_TOL_MM); rs.add_argument("--damp-factor", type=float, default=0.5); rs.add_argument("--min-step-scale", type=float, default=0.0625); rs.add_argument("--initial-error", type=float, default=float("inf"))
    vg = sub.add_parser("verify-gate", help="Cross-check multi-angle CV & gap reports for anti-tamper KEEP/HOLD/REVERT gating.")
    for fl in ("--compare-json", "--prev-json", "--curr-json", "--gap-json", "--curr-depth-npy", "--target-depth-npy", "--curr-normal", "--target-normal", "--out-json"): vg.add_argument(fl, default=None)
    vg.add_argument("--emit-directives", action="store_true"); vg.add_argument("--max-asym-px", type=float, default=DEFAULT_MAX_ASYM_PX)
    vg.add_argument("--normal-p95-deg", type=float, default=None); vg.add_argument("--normal-tol-deg", type=float, default=DEFAULT_NORMAL_TOL_DEG); vg.add_argument("--depth-tol-mm", type=float, default=DEFAULT_DEPTH_TOL_MM); vg.add_argument("--max-clip-pct", type=float, default=0.5)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    out_path = validate_outside_game(args.out_json, "out_json") if args.out_json else None
    if args.command == "verify-gate":
        depth_mm, norm_deg, directives = _oracle_residuals(args)
        rep = hill_climb_gate(compare_data=json.loads(Path(args.compare_json).read_text(encoding="utf-8")) if args.compare_json else None, prev_data=json.loads(Path(args.prev_json).read_text(encoding="utf-8")) if args.prev_json else None, curr_data=json.loads(Path(args.curr_json).read_text(encoding="utf-8")) if args.curr_json else None, gap_data=json.loads(Path(args.gap_json).read_text(encoding="utf-8")) if args.gap_json else None, normal_p95_deg=norm_deg, depth_p95_mm=depth_mm, normal_tol_deg=args.normal_tol_deg, depth_tol_mm=args.depth_tol_mm, max_clip_pct=args.max_clip_pct)
        if directives is not None:
            rep["directives"] = directives
            if directives["symmetry"] and directives["symmetry"].get("dent_detected"):
                rep["regressed_angles"].append("symmetry_dent"); rep["reasons"].append(f"symmetry_dent={directives['symmetry']['max_asym_px']}px > {args.max_asym_px}px"); rep["decision"] = "REVERT"
        if out_path: out_path.parent.mkdir(parents=True, exist_ok=True); out_path.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(rep, indent=2))
        return 0 if (rep["valid"] and rep["decision"] == "KEEP") else 1
    if not args.qa_json and not args.qa_cmd: raise SystemExit("Supply --qa-json or --qa-cmd for pre-flight circuit breaker gating.")
    runner = HillClimbRunner(work_blend=args.work_blend, best_blend=args.best_blend, evidence_root=args.evidence_root, max_iters=args.max_iters, patience=args.patience, error_threshold=args.error_threshold, min_qa_score=args.min_qa_score, normal_tol_deg=args.normal_tol_deg, depth_tol_mm=args.depth_tol_mm, damp_factor=args.damp_factor, min_step_scale=args.min_step_scale, taboo_cooldown=args.taboo_cooldown)
    _preflight = lambda work, pdir: json.loads(Path(args.qa_json).read_text(encoding="utf-8")) if args.qa_json else _run_json_cmd(args.qa_cmd, {"work_blend": str(work), "preflight_dir": str(pdir)})
    def _step(idx: int, work: Path, idir: Path, scale: float, taboo: list[str]) -> IterationOutcome:
        depth_mm, norm_deg, directives = _oracle_residuals(args)
        if directives is not None: (idir / "directives.json").write_text(json.dumps(directives, indent=2) + "\n", encoding="utf-8")
        if not args.step_cmd: return IterationOutcome(decision="HOLD", error_score=float("inf"), normal_p95_deg=norm_deg, depth_p95_mm=depth_mm)
        doc = _run_json_cmd(args.step_cmd, {"iter": str(idx), "work_blend": str(work), "iter_dir": str(idir), "step_scale": f"{scale:.6f}", "taboo": ",".join(taboo)})
        return IterationOutcome(decision=str(doc.get("decision", "HOLD")), error_score=float(doc.get("error_score", float("inf"))), directive_key=str(doc.get("directive_key", "")), normal_p95_deg=doc.get("normal_p95_deg", norm_deg), depth_p95_mm=doc.get("depth_p95_mm", depth_mm), off_front_regressions=list(doc.get("off_front_regressions") or []))
    summary = runner.run(preflight_fn=_preflight, step_fn=_step, initial_error=args.initial_error)
    if out_path: out_path.parent.mkdir(parents=True, exist_ok=True); out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if summary["preflight_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
