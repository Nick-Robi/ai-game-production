#!/usr/bin/env python3
from __future__ import annotations
import hashlib, math, re, sys; from fractions import Fraction; from pathlib import Path; from typing import Any
if __package__ in (None, ""): sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import gameplay_perception as gp, perception_io as pio
SCHEMA_VERSION, MAX_STEP_DT_SECONDS, DEFAULT_DT_SECONDS, MAX_INT_QUANTITY = "1.0.0", 3600.0, 1.0, 1_000_000
HARD_MAX_REPRO_SECONDS = DEFAULT_MAX_REPRO_SECONDS = 10.0; DELTA_EPS, _EPS_F = 1e-6, Fraction(1, 1_000_000)
_SR_ACTS, _VITAL_KEYS = ("save_game", "reload_game"), ("hp", "max_hp", "potions")
SHA256_HEX_RE, _is_bool = re.compile(r"^[0-9a-fA-F]{64}$"), (lambda v: type(v) is bool)
STEP_ALIAS_KEYS = ("room", "hp", "potions", "max_hp", "goal_reached", "saved", "reloaded")
POTION_ANIM_TOKENS = frozenset({"potion_drink_animation", "heal_animation", "potion_vfx", "heal_vfx"})
POTION_SFX_TOKENS, _SAVED_KS = frozenset({"potion_drink_sfx", "heal_sfx"}), tuple(f"saved_{k}" for k in _VITAL_KEYS)
_PERSIST_PFXS = ("potion_save_step_mismatch:", "potion_reload_step_mismatch:", "uncorroborated_saved_")
_HUD_KEYS = (("before", "before_hud_audit"), ("after", "hud_audit"), ("reloaded", "reloaded_hud_audit"))
def is_int(v: Any) -> bool: return isinstance(v, int) and not isinstance(v, bool)
def is_fin(v: Any) -> bool:
    try: return isinstance(v, (int, float, Fraction)) and not isinstance(v, bool) and math.isfinite(float(v))
    except (OverflowError, ValueError, TypeError): return False
def is_pos_dt(v: Any) -> bool: return is_fin(v) and 0.0 < float(v) <= MAX_STEP_DT_SECONDS
def step_dt(s: Any, d: float = DEFAULT_DT_SECONDS) -> float:
    return float(s["dt_seconds"]) if isinstance(s, dict) and "dt_seconds" in s else float(d)
def ne(v: Any) -> bool: return isinstance(v, str) and bool(v.strip())
def is_sha256(v: Any) -> bool: return ne(v) and bool(SHA256_HEX_RE.fullmatch(v.strip()))
_whole = lambda v: is_fin(v) and (is_int(v) or _frac(v).denominator == 1)
_frac = lambda v: v if isinstance(v, Fraction) else Fraction(str(v) if isinstance(v, float) else v)
_add_num = lambda a, b: int(r) if (r := _frac(a) + _frac(b)).denominator == 1 else r
_sub_num = lambda a, b: int(r) if (r := _frac(a) - _frac(b)).denominator == 1 else r
_gt_eps = lambda a, b: _frac(a) > _frac(b) + (0 if (_whole(a) and _whole(b)) else _EPS_F)
_close = lambda x, y: is_fin(x) and is_fin(y) and abs(_frac(x) - _frac(y)) <= (0 if _whole(x) and _whole(y) else _EPS_F)
_ieq, _is_p_err = (lambda x, y: is_int(x) and is_int(y) and int(x) == int(y)), (lambda e: e.startswith(_PERSIST_PFXS))
_VITAL_SPECS = (("hp", _close, is_fin), ("potions", _ieq, is_int), ("max_hp", _close, is_fin))
_vmatch = lambda e, v: all(fn(e[k], v.get(k)) for k, fn, _ in _VITAL_SPECS if k in e)
_RES_ABS = {"room": ne, "goal_reached": _is_bool, "saved": _is_bool, "reloaded": _is_bool, "hp": lambda v: is_fin(v) and
    v >= 0, "max_hp": lambda v: is_fin(v) and v > 0, "potions": lambda v: is_int(v) and 0 <= int(v) <= MAX_INT_QUANTITY}
_RES_DEL = {**_RES_ABS, "hp": is_fin, "max_hp": is_fin, "potions": lambda v: is_int(v) and abs(v) <= MAX_INT_QUANTITY}
def effective_repro_limit(raw: Any) -> tuple[float | None, str | None]: return ((min(float(raw), HARD_MAX_REPRO_SECONDS
    ), None) if (is_fin(raw) and float(raw) > 0) else (None, f"invalid_max_repro_seconds:{raw!r}"))
def adj_ok(a: Any) -> bool: return isinstance(a, dict) and bool(a) and all(ne(k) and isinstance(v, list) and all(map(ne
    , v)) for k, v in a.items())
def chests_ok(r: Any) -> bool: return isinstance(r, dict) and all(ne(k) and isinstance(v, dict) and all(ne(c) and s in
    ("closed", "opened") for c, s in v.items()) for k, v in r.items())
def landmarks_ok(raw: Any) -> bool:
    return isinstance(raw, dict) and all(ne(k) and isinstance(v, dict) and all(ne(n) and isinstance(pt, (list, tuple))
        and len(pt) == 2 and all(map(is_fin, pt)) for n, pt in v.items()) for k, v in raw.items())
def validate_oracle_opts(d: dict[str, Any]) -> list[str]:
    q = lambda v: is_int(v) and 1 <= int(v) <= MAX_INT_QUANTITY
    return [f"invalid_{k}" for k, ok in (("max_stall_steps", q), ("min_repeat_streak", q), ("max_landmark_drift", lambda
        v: is_fin(v) and v >= 0), ("frame_change_threshold", lambda v: is_fin(v) and 0 < v <= 1), ("min_similarity",
        lambda v: is_fin(v) and 0 <= v <= 1), ("required_checkpoints", lambda v: isinstance(v, list) and bool(v) and
        all(map(ne, v)))) if k in d and not ok(d[k])]
def max_stall(steps: list[dict[str, Any]]) -> int:
    best = cur = 0; prev: Any = None
    for s in steps:
        if not isinstance(s, dict): cur, prev = 0, None; continue
        cur, prev = ((cur + 1) if (s.get("progress_made") is False or (prev is not None and all(k in prev and k in s and
            prev[k] == s[k] for k in ("frame_hash", "position")))) else 0), s; best = max(best, cur)
    return best
def val_changed(a: Any, b: Any) -> bool:
    return (not _close(a, b)) if (is_fin(a) and is_fin(b)) else (type(a) is not type(b) or a != b)
def advance_eff_state(eff_state: dict[str, Any], step: Any) -> dict[str, Any]:
    if not isinstance(step, dict): return dict(eff_state)
    nxt, (st, sd) = dict(eff_state), (step[k] if isinstance(step.get(k), dict) else {} for k in ("state", "state_delta")
        ); nm = lambda k, v: v.strip() if isinstance(v, str) else (int(v) if k == "potions" and is_int(v) else v)
    seen = {k for k, ok in _RES_ABS.items() if k in step and k not in st and ok(step[k]) and not nxt.__setitem__(k,
        nm(k, step[k]))}; [nxt.__setitem__(k, nm(k, v)) for k, v in st.items() if k not in _RES_ABS or _RES_ABS[k](v)]
    for k, dv in sd.items():
        if k in st or k in seen or dv is None or (k in _RES_DEL and not _RES_DEL[k](dv)): continue
        if k in nxt and is_fin(nxt[k]) and is_fin(dv): nxt[k] = _add_num(nxt[k], dv)
        elif k not in _VITAL_KEYS and (k not in _RES_ABS or _RES_ABS[k](dv)): nxt[k] = nm(k, dv)
    return nxt
def add_flag(flags: list[str], fl: str) -> None: fl and fl not in flags and flags.append(fl)
def merge_res(res: dict[str, Any], flags: list[str], errors: list[str]) -> None:
    [add_flag(flags, str(fl)) for fl in res.get("defect_flags", [])]; errors.extend(map(str, res.get("errors", [])))
def resp(valid: bool, errors: list[str], **extra: Any) -> dict[str, Any]: return {"schema_version": SCHEMA_VERSION,
    "valid": valid, "verdict": "PASS" if valid else "FAIL", **extra, "errors": errors}
def file_sha256(path: Path | str) -> str: return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def file_sha_opt(path: Path | str | None, *, require_nonempty: bool = False) -> str | None:
    p = Path(path) if (path is not None and ne(str(path))) else None
    try: return file_sha256(p) if (p and p.is_file() and (not require_nonempty or p.stat().st_size > 0)) else None
    except OSError: return None
def res_path(raw: Path | str, base: Path | None) -> Path:
    return (base.resolve() / p) if (not (p := Path(raw)).is_absolute() and base is not None) else p
def parse_roi_vals(raw: Any) -> tuple[int, int, int, int] | None:
    return tuple(int(x) for x in v) if (isinstance(v := ([raw.get(k) for k in "xywh"] if isinstance(raw, dict) else raw
        ), (list, tuple)) and len(v) == 4 and all(map(is_int, v)) and int(v[0]) >= 0 <= int(v[1]) and int(v[2]) > 0 <
        int(v[3])) else None
def parse_rgb_vals(raw: Any) -> tuple[int, int, int] | None: return tuple(int(v) for v in raw) if (isinstance(raw, (
    list, tuple)) and len(raw) == 3 and all(is_int(v) and 0 <= int(v) <= 255 for v in raw)) else None
_res_fp, _norm_fp, _dedup_fps, _resolve_img = pio._res_fp, pio._norm_fp, pio._dedup_fps, pio._resolve_img
_collect_fps = lambda td, tk, sd, b, ex=(), fr=None: _dedup_fps([td.get(tk), sd.get("frame_path") if isinstance(sd,
    dict) else None, *ex], b, fr)
def potion_frame_paths(pot: Any) -> tuple[Any, Any, Any]: return (tuple(pot.get(t) or (pot[k].get("frame_path") if
    isinstance(pot.get(k), dict) else None) for k, t in (("before", "before_frame_path"), ("after", "frame_path"), (
    "reloaded", "reloaded_frame_path"))) if isinstance(pot, dict) else (None, None, None))
def validate_potion_cycle(hpc: Any, prefix: str, errs: list[str]) -> None:
    if not isinstance(hpc, dict): errs.append(f"invalid_{prefix}:expected_object"); return
    rl, g, d, t = hpc.get("reloads"), hpc.get, (lambda v: isinstance(v, dict)), hpc.get("tolerance")
    errs.extend([*(f"invalid_{prefix}_{k}:expected_object" for k in ("before", "after", "reloaded") if not d(g(k))), *(
        m for b, m in (("reloads" in hpc and not (isinstance(rl, list) and all(map(d, rl))), f"invalid_{prefix}_reloads"
        ), ("roi" in hpc and parse_roi_vals(hpc["roi"]) is None, "invalid_potion_roi"), ("fill_rgb" in hpc and
        parse_rgb_vals(hpc["fill_rgb"]) is None, "invalid_potion_fill_rgb"), (t is not None and (not is_fin(t) or float(
        t) <= 0), "invalid_potion_tolerance")) if b)])
def revisit_obs(rev_cfg: Any, ev_rev: Any, base: Path | None) -> Any:
    if not isinstance(rev_cfg, dict): return None
    evd = ev_rev if isinstance(ev_rev, dict) else {}; sh = evd.get("visit_frame_sha256s")
    return {"visits": [{**{k: v.get(k) for k in ("region_id", "visit_index", "landmarks", "persistent_objects")},
        "frame_sha256": (sh[i] if (isinstance(sh, list) and i < len(sh)) else (file_sha_opt(res_path(v["frame_path"],
        base)) if ne(v.get("frame_path")) else None))} for i, v in enumerate(rev_cfg["visits"] if isinstance(rev_cfg.get
        ("visits"), list) else ()) if isinstance(v, dict)], **{k: evd.get(k) for k in ("revisited_regions",
        "max_observed_drift", "min_observed_similarity", "valid", "defect_flags")}}
def potion_obs(potion_cfg: Any, ev_p: Any, base: Path | None, *, cycle_audits: list[Any] | None = None) -> Any:
    evd, h = (ev_p if isinstance(ev_p, dict) else {}), (lambda p: file_sha_opt(res_path(p, base)) if ne(p) else None)
    st, gf = (lambda d: {x: v for x, v in d.items() if x != "frame_path"} if isinstance(d, dict) else None), (
        lambda a, k, f: a[k].get(f) if isinstance(a.get(k), dict) else None)
    fl = lambda a: {f"{p}_observed_fill": gf(a, k, "observed_fill") for p, k in _HUD_KEYS}
    raw = potion_cfg if isinstance(potion_cfg, list) else ([potion_cfg] if isinstance(potion_cfg, dict) else [])
    if not (dicts := [c for c in raw if isinstance(c, dict)]): return None
    cs = [{**{k: st(c.get(k)) for k in ("before", "after", "reloaded")}, **({f"{p}_frame_sha256": gf(ta, k,
        "frame_sha256") for p, k in _HUD_KEYS} if ca else {f"{p}_frame_sha256": h(fp) for (p, _), fp in zip(_HUD_KEYS,
        potion_frame_paths(c))}), **({"extra_frame_sha256s": {k: [a.get("frame_sha256") for a in v] for k, v in
        ex_a.items() if v}} if isinstance(ex_a, dict) and ex_a else {}), **({"reloads": [{"frame_sha256": gf(ras[j],
        "reloaded_hud_audit", "frame_sha256") if (ca and j < len(ras)) else (None if ca else h(x.get("frame_path"))),
        **(st(x) or {})} for j, x in enumerate(x for x in rl_c if isinstance(x, dict))]} if isinstance(rl_c, list) else
        {}), **({"checks": la.get("checks"), **fl(la)} if ca else {}), **({"consumed_step": c["consumed_step"]} if
        "consumed_step" in c else {})} for idx, c in enumerate(dicts) for ca in (cycle_audits[idx] if (cycle_audits is
        not None and idx < len(cycle_audits)) else None,) for ta, la, ras in ((ca["top"], ca["lead"], ca["reloads"]) if
        ca else ({}, evd, []),) for ex_a, rl_c in ((ta.get("extra_hud_audits") if isinstance(ta, dict) else None, c.get(
        "reloads")),)]
    return ({"cycles": cs} if isinstance(potion_cfg, list) else {**cs[0]}) | {"checks": evd.get("checks"), **fl(evd)}
_has_potion_feedback = lambda raw: (lambda lo: (lambda chk: chk(("animation", "vfx"), POTION_ANIM_TOKENS) and chk((
    "sfx", "audio"), POTION_SFX_TOKENS))(lambda cats, toks: any((isinstance(x, str) and lo(x) in toks) or (isinstance(x,
    dict) and lo(x.get("source_action")) == "use_potion" and lo(x.get("category") or x.get("type")) in cats and lo(x.get
    ("event_type") or x.get("name") or x.get("event")) in toks) for x in (raw if isinstance(raw, (list, tuple)) else ()
    ))))(lambda v: str(v or "").strip().lower())
def _safe_hud(fp: Any, r: float, roi_t: Any, rgb_t: Any, tol: Any, dig: Any = None) -> dict[str, Any]:
    fail = lambda m: resp(False, [m], check="audit_hud_parity", defect_flags=["stale_hud_visual_mismatch"])
    if isinstance(fp, ValueError) or (not isinstance(fp, dict) and not ne(str(fp))): return fail(str(fp) if isinstance(
        fp, ValueError) else "empty_frame_path")
    try: return gp.audit_hud_parity(fp, {"hp_ratio": r, "hud_roi": [*roi_t], "fill_rgb": [*rgb_t], **({
        "digit_expectation": dig} if dig else {})}, tolerance=tol)
    except (ValueError, TypeError, OSError) as exc: return fail(str(exc))
_ratio = lambda n, d: float(_frac(n) / _frac(d)) if (is_fin(n) and is_fin(d) and d > 0 and 0 <= n <= d) else -1.0
_nested_extra = lambda sub, pr: ([] if (raw := sub.get("frame_path")) is None else ([Path("")] if not ne(raw) else (
    [] if (pr is None or (not isinstance(pr, dict) and _norm_fp(raw) == _norm_fp(pr))) else [raw])))
_fv = lambda s, k, v: any(isinstance(x, dict) and x.get(k) is v for x in (s, s.get("state"), s.get("state_delta")))
_flag_false, _flag_true = (lambda s, k: _fv(s, k, False)), (lambda s, k: _fv(s, k, True))
_win_sr = lambda sl, oi, nxt, p=None, r=None: (lambda it: ([e for a, e in it if a[0] == "s"], [e for a, e in it if a[0]
    != "s"]))([(a, (wi, int(w["step"]) if ("step" in w and is_int(w["step"])) else wi, w, p[wi] if p else {}, r[wi] if r
    else {})) for wi in range(oi + 1, nxt) if isinstance(w := sl[wi], dict) and (a := str(w.get("action", "")).strip())
    in _SR_ACTS])
_save_preserves = lambda e: (not (isinstance(sd := e[2].get("state_delta"), dict) and any((not is_fin(sd[k]) or not
    _close(sd[k], 0)) for k, _, _ in _VITAL_SPECS if k in sd)) and all(fn(e[4][k], e[3][k]) for k, fn, chk in
    _VITAL_SPECS if k in e[4] and k in e[3] and chk(e[4][k]) and chk(e[3][k])))
_is_pre_restore = lambda b, a, st: ((is_int(a.get("potions")) and is_int(st.get("potions")) and int(st["potions"]) >
    int(a["potions"])) or (is_fin(b.get("hp")) and is_fin(st.get("hp")) and is_int(b.get("potions")) and is_int(st.get(
    "potions")) and _close(st["hp"], b["hp"]) and int(st["potions"]) == int(b["potions"])))
def _map_potion_cycles(sl: list[Any], cycles: Any, is_sim: bool = False) -> dict[int, dict[str, Any]]:
    if not isinstance(sl, list) or not isinstance(cycles, list) or not cycles: return {}
    sf, up = (lambda i, s: int(s["step"]) if ("step" in s and is_int(s["step"])) else i), (lambda s: str(s.get("action"
        , "")).strip() == "use_potion"); sid_oi, c_oi = {sf(i, s): (i, s) for i, s in enumerate(sl) if isinstance(s,
        dict)}, {}; p_raw = [i for i, s in enumerate(sl) if isinstance(s, dict) and up(s) and (not is_sim or s.get(
        "progress_made") is True)]
    for ci, c in ((i, c) for i, c in enumerate(cycles) if isinstance(c, dict)):
        k = (p_raw[ci] if ci < len(p_raw) else None) if "consumed_step" not in c else (ca[0] if ((ca := sid_oi.get(int(
            rc)) if is_int(rc := c["consumed_step"]) else None) and up(ca[1])) else None)
        k is not None and c_oi.setdefault(k, c)
    return c_oi
def _seed_potion_step(eff: dict[str, Any], s: dict[str, Any], cyc: Any, stage: str, prev_eff: Any = None) -> None:
    if not isinstance(cyc, dict): return
    b, a, st, sd = *(cyc[k] if isinstance(cyc.get(k), dict) else {} for k in ("before", "after")), *(s[k] if isinstance(
        s.get(k), dict) else {} for k in ("state", "state_delta")); pe = eff if prev_eff is None else prev_eff
    be = {**b, "max_hp": b.get("max_hp", a.get("max_hp"))}
    if stage == "before":
        not (is_fin(be.get("hp")) and is_fin(be.get("max_hp")) and _gt_eps(be["hp"], be["max_hp"])) and [eff.__setitem__
            (k, int(be[k]) if k == "potions" else be[k]) for k in (*[k for k in _VITAL_KEYS if k in sd], *(["max_hp"] *
            ("hp" in sd))) if k not in eff and k in be and _RES_ABS[k](be[k])]; return
    (s.get("progress_made") is True and a and not any(k in a and not _RES_ABS[k](a[k]) for k in _VITAL_KEYS) and not (
        "hp" in a and "max_hp" in a and _gt_eps(a["hp"], a["max_hp"])) and not any(k in pe and not fn(pe[k], be.get(k))
        for k, fn, _ in _VITAL_SPECS) and not any(any(k in x and not fn(x[k], a.get(k)) for x in (s, st)) or (k in sd
        and not (_RES_DEL[k](sd[k]) and chk(be.get(k)) and chk(a.get(k)) and fn(_sub_num(a[k], be[k]), sd[k]))) for k,
        fn, chk in _VITAL_SPECS)) and [eff.__setitem__(k, int(a[k]) if k == "potions" else a[k]) for k in _VITAL_KEYS if
        k in a and not any(k in x for x in (s, st, sd))]
def _build_potion_eff(sl: list[dict[str, Any]], cycles: list[dict[str, Any]], is_sim: bool = False) -> Any:
    c_oi, by_sid, ps, eff, pre_e, post_e = _map_potion_cycles(sl, cycles, is_sim), {}, [], {}, [], []
    for oi, s in enumerate(sl):
        pe = dict(eff)
        if isinstance(s, dict):
            (cyc := c_oi.get(oi)) is not None and _seed_potion_step(eff, s, cyc, "before"); pe = dict(eff); sid = (int(
                s["step"]) if ("step" in s and is_int(s["step"])) else oi); by_sid[sid] = (oi, s, pe); eff = (
                advance_eff_state(eff, s)); cyc is not None and _seed_potion_step(eff, s, cyc, "after", pe); str(s.get(
                "action", "")).strip() == "use_potion" and (not is_sim or s.get("progress_made") is True) and ps.append(
                (oi, sid, s, pe))
        pre_e.append(pe); post_e.append(dict(eff))
    return by_sid, ps, pre_e, post_e
_sr_mk = lambda e, k: e[2].get("progress_made") is True and _flag_true(e[2], k) and not _flag_false(e[2], k)
_sv_ok, _rl_ok = (lambda e: _sr_mk(e, "saved") and _save_preserves(e)), (lambda e: _sr_mk(e, "reloaded"))
_lat_sv = lambda svs, lim: (px[-1] if (px := [x for x in svs if (lim is None or x[0] < lim) and _sr_mk(x, "saved")])
    and _sv_ok(px[-1]) else None)
_vit_mut_ok = lambda oi, lim, sl, pre_e, post_e, saves: all(isinstance(w := sl[m], dict) and (not any((k in pre_e[m]) !=
    (k in post_e[m]) or (k in pre_e[m] and chk(pre_e[m][k]) and chk(post_e[m][k]) and not fn(pre_e[m][k], post_e[m][k]))
    for k, fn, chk in _VITAL_SPECS) or ((_rl_ok((m, m, w, post_e[m], pre_e[m])) and (lm := _lat_sv(saves, m)) is not
    None and _vmatch(post_e[m], lm[3])) if (act := str(w.get("action", "")).strip()) == "reload_game" else (act !=
    "save_game" and w.get("progress_made") is True))) for m in range(oi + 1, lim))
_corrob_save = lambda oi, ecs, se, re_, svs, ev, a, sl, pre_e, post_e: bool(se is not None and se[0] > oi and _sv_ok(se)
    and (not is_int(ecs) or se[1] > int(ecs)) and (re_ is None or se[0] < re_[0]) and isinstance(sl[oi], dict) and sl[oi
    ].get("progress_made") is True and (ls := _lat_sv(svs, None if re_ is None else re_[0])) is not None and se[0] == ls
    [0] and all(k in post_e[oi] and chk(a.get(k)) and fn(post_e[oi][k], a[k]) and k in se[3] and chk(ev.get(k)) and fn(
    se[3][k], ev[k]) for k, fn, chk in _VITAL_SPECS) and _vit_mut_ok(oi, se[0], sl, pre_e, post_e, svs))
def _check_persist(csid: Any, oi: int, nxt: int, cyc: dict[str, Any], sl: list[Any], post_e: Any, pre_e: Any) -> Any:
    a, raw_rl, top_rl = (cyc["after"] if isinstance(cyc.get("after"), dict) else {}), cyc.get("reloads"), cyc.get(
        "reloaded"); has_rl = isinstance(raw_rl, list) and bool(raw_rl); base_r = [x for x in raw_rl if isinstance(x,
        dict)] if has_rl else ([top_rl] if isinstance(top_rl, dict) else []); ex_b = [x for x in base_r if x.get(
        "save_reload_executed") is True]; recs = list(enumerate(ex_b)) + ([(0, top_rl)] if (has_rl and isinstance(
        top_rl, dict) and top_rl.get("save_reload_executed") is True and (not base_r or top_rl != base_r[0])) else [])
    saves, rels = _win_sr(sl, oi, nxt, post_e, pre_e); win_s, has_sr = {s[1]: s for s in saves}, bool(saves or rels)
    ps, pr = f"potion_save_step_mismatch:{csid}", f"potion_reload_step_mismatch:{csid}"
    out = [*([pr] * (has_sr and len(ex_b) > len(rels))), *([ps] * any(not _save_preserves(x) for x in saves))]
    for rj, rr in recs:
        has_s, any_s, r_ent = all(k in rr for k in _SAVED_KS), any(k in rr for k in _SAVED_KS), (rels[rj] if rj < len(
            rels) else None); lat_s = _lat_sv(saves, None if r_ent is None else r_ent[0]); has_sr and r_ent is None and(
            out.append(pr)); s_ent = (win_s[int(ss)] if (is_int(ss := rr["save_step"]) and int(ss) in win_s) else
            out.append(ps)) if "save_step" in rr else (lat_s if has_sr else None); omit_ok = (not any_s and has_sr and
            s_ent is not None and _corrob_save(oi, csid, s_ent, r_ent, saves, s_ent[3], a, sl, pre_e, post_e))
        exp_v = {k: (rr[f"saved_{k}"] if has_s else (s_ent[3].get(k) if omit_ok else a.get(k))) for k in _VITAL_KEYS}
        if "save_step" in rr: s_ent and not ((r_ent is None or s_ent[0] < r_ent[0]) and _sv_ok(s_ent) and (not has_sr or
            (lat_s is not None and s_ent[0] == lat_s[0])) and _vmatch(s_ent[3], exp_v)) and out.append(ps)
        elif has_sr and (not s_ent or not _vmatch(s_ent[3], exp_v)): out.append(ps)
        r_ent and not (_rl_ok(r_ent) and _vmatch(r_ent[3], rr) and _vmatch(r_ent[3], exp_v)) and out.append(pr)
        has_s and out.extend(f"uncorroborated_saved_{k}_change:{csid}" for lim in (s_ent[0] if (s_ent and oi < s_ent[0]
            < nxt) else nxt,) for iv in ([post_e[j] for j in range(oi + 1, lim) if isinstance(sl[j], dict) and sl[j].get
            ("progress_made") is True and str(sl[j].get("action", "")).strip() not in _SR_ACTS],) for k, fn, chk in
            _VITAL_SPECS if chk(exp_v[k]) and (cs := ([a[k]] if chk(a.get(k)) else []) + [e[k] for e in iv if chk(e.get(
            k))]) and not any(fn(exp_v[k], v) for v in cs))
        s_ent and oi < s_ent[0] < nxt and not _vit_mut_ok(oi, s_ent[0], sl, pre_e, post_e, saves) and out.append(
            f"uncorroborated_saved_state_change:{csid}")
    out.extend(pr for r_ent in rels[len(ex_b):] for ls, rv in ((_lat_sv(saves, r_ent[0]), r_ent[3]),) if not _rl_ok(
        r_ent) or ls is None or not _vmatch(rv, ls[3]) or not _corrob_save(oi, csid, ls, r_ent, saves, ls[3], a, sl,
        pre_e, post_e) or any(k in rv and (not is_fin(rv[k]) or rv[k] <= 0) for k in ("hp", "max_hp")))
    return list(dict.fromkeys(out))
def bind_potion_cycles_to_steps(steps: list[dict[str, Any]], cycles: list[dict[str, Any]], flags: list[str],
    errors: list[str], *, is_sim: bool = False) -> tuple[list[int | None], list[list[str]], str | None]:
    sl = steps if isinstance(steps, list) else []; by_sid, ps, pre_e, post_e = _build_potion_eff(sl, cycles, is_sim)
    if ps and not cycles: m = "missing_health_potion_cycle_for_use_potion_step"; add_flag(flags,
        "missing_health_potion_cycle"); errors.append(m); return [], [], m
    if not cycles: return [], [], None
    u_ords, seen, bound, b_errs = [oi for oi, _, _, _ in ps], set(), [], []
    for ci, cyc in enumerate(cycles):
        ce: list[str] = []; csid: int | None = None; ent: Any = None; ap = ce.append
        if not isinstance(cyc, dict): bound.append(None); b_errs.append(ce); continue
        if "consumed_step" in cyc:
            if (ca := by_sid.get(int(rc)) if is_int(rc := cyc["consumed_step"]) else None) and str(ca[1].get("action",
                "")).strip() == "use_potion": csid, ent = int(rc), ca
            else: ap(f"unmatched_potion_consumed_step:{rc}")
        elif ci < len(ps): oi, csid, st_o, pe = ps[ci]; ent = (oi, st_o, pe)
        else: ap(f"unmatched_potion_cycle:{ci}")
        csid is not None and (ap(f"duplicate_potion_cycle_for_step:{csid}") if csid in seen else seen.add(csid))
        if ent is not None:
            oi, step, pe = ent; b, a, st, sd = *(cyc[k] if isinstance(cyc.get(k), dict) else {} for k in ("before",
                "after")), *(step[k] if isinstance(step.get(k), dict) else {} for k in ("state", "state_delta"))
            b_eff, ag = {**b, "max_hp": b.get("max_hp", a.get("max_hp"))}, a.get
            step.get("progress_made") is not True and ap(f"potion_step_no_progress:{csid}")
            [ap(m) for k, fn, chk in _VITAL_SPECS for m in (*([f"potion_step_{k}_mismatch:{csid}"] * any(k in x and not
                fn(x[k], ag(k)) for x in (st, step))), *([f"potion_step_{k}_delta_mismatch:{csid}"] * (k in sd and not (
                chk(b_eff.get(k)) and chk(ag(k)) and fn(_sub_num(a[k], b_eff[k]), sd[k])))), *([
                f"potion_before_{k}_mismatch:{csid}"] * (oi > 0 and k in pe and not fn(pe[k], b_eff.get(k)))))]
            ce.extend(_check_persist(csid, oi, next((u for u in u_ords if u > oi), len(sl)), cyc, sl, post_e, pre_e))
        ce and (any(not _is_p_err(e) for e in ce) and add_flag(flags, "potion_step_mismatch"), any(_is_p_err(e) for e in
            ce) and add_flag(flags, "save_reload_progression_lost"), errors.extend(ce))
        bound.append(csid); b_errs.append(ce)
    if not (unver := sorted(s for _, s, _, _ in ps if s not in seen)): return bound, b_errs, None
    m = f"unverified_use_potion_steps:{unver}"; add_flag(flags, "missing_health_potion_cycle"); errors.append(m)
    return bound, b_errs, m
def _verify_health_potion_cycle(before: dict[str, Any], after: dict[str, Any], reloaded: dict[str, Any],
    frame_path: Any, *, roi: Any, fill_rgb: Any = (220, 40, 40), tolerance: float | None = None,
    before_frame_path: Any = None, reloaded_frame_path: Any = None, cycle_consumed_step: Any = None,
    extra_before_frames: Any = None, extra_after_frames: Any = None, extra_reloaded_frames: Any = None,
    _corrob: bool = False, _saved: dict[str, Any] | None = None) -> Any:
    errors = [f"invalid_potion_{n}:expected_object" for n, v in (("before", before), ("after", after), ("reloaded",
        reloaded)) if not isinstance(v, dict)]; flags: list[str] = []; b, a, r = (x if isinstance(x, dict) else {} for x
        in (before, after, reloaded)); ea = errors.append; bp, ap, bhp, ahp, mhp = (b.get("potions"), a.get("potions"),
        b.get("hp"), a.get("hp"), a.get("max_hp")); bmhp, roi_t, rgb_t = (b.get("max_hp", mhp), parse_roi_vals(roi),
        parse_rgb_vals(fill_rgb)); q_ok = lambda v, lo=0: is_int(v) and lo <= int(v) <= MAX_INT_QUANTITY
    inv_ok, hp_ok = (q_ok(bp, 1) and q_ok(ap) and int(ap) == int(bp) - 1), (is_fin(bhp) and is_fin(ahp) and is_fin(mhp)
        and is_fin(bmhp) and mhp > 0 and bmhp == mhp and 0 <= bhp < ahp <= mhp)
    bfp, rfp = (b.get("frame_path") if before_frame_path is None else before_frame_path), (r.get("frame_path") if
        reloaded_frame_path is None else reloaded_frame_path); ex_b, ex_a, ex_r = (_nested_extra(d, p) if x is None else
        list(x) for d, p, x in ((b, before_frame_path, extra_before_frames), (a, frame_path, extra_after_frames), (r,
        reloaded_frame_path, extra_reloaded_frames))); b_hud = a_hud = r_hud = None; extra_auds, hud_ok = {}, False
    if not roi_t or not rgb_t or (not isinstance(bfp, (dict, ValueError)) and not ne(str(bfp or ""))):
        ea("invalid_hud_roi" if not roi_t else ("invalid_fill_rgb" if not rgb_t else "missing_before_frame_path"))
    else:
        sh, dig, br, ar, rr_r = (lambda fp, rat, d=None: _safe_hud(fp, rat, roi_t, rgb_t, tolerance, d)), a.get(
            "digit_expectation"), _ratio(bhp, mhp), _ratio(ahp, mhp), _ratio(r.get("hp"), r.get("max_hp"))
        b_hud, a_hud, r_hud = sh(bfp, br), sh(frame_path, ar, dig), (sh(rfp, rr_r) if rfp is not None else None)
        eb_a, ea_a, er_a = [sh(e, br) for e in ex_b], [sh(e, ar, dig) for e in ex_a], [sh(e, rr_r) for e in ex_r]
        extra_auds, all_b, all_a = {k: v for k, v in (("before", eb_a), ("after", ea_a), ("reloaded", er_a)) if v}, [
            b_hud, *eb_a], [a_hud, *ea_a]; bad_h = [f"{pfx}{e}" for pfx, auds in (("before:", all_b), ("", all_a), (
            "reloaded:", ([r_hud] if r_hud else []) + er_a)) for aud in auds if aud.get("valid") is not True for e in
            aud.get("errors", [])]; hud_ok = not bad_h; errors.extend(bad_h)
        if hud_ok and (oa := min(float(x["observed_fill"]) for x in all_a)) - (ob := max(float(x["observed_fill"]) for x
            in all_b)) < max(1.0 / roi_t[2], 0.01):
            hud_ok = False; ea(f"hud_bar_did_not_increase:before={ob:.4f}:after={oa:.4f}")
    fb_ok, rel_ok, rhp, rp, rmhp = (_has_potion_feedback(a.get("feedback_events")), r.get("save_reload_executed") is
        True, r.get("hp"), r.get("potions"), r.get("max_hp")); has_all_s, any_s = all(k in r for k in _SAVED_KS), any(
        k in r for k in _SAVED_KS); partial_s, eff_cs = (any_s and not has_all_s), r.get("consumed_step",
        cycle_consumed_step); ehp, emhp, ep = ([r[k] for k in _SAVED_KS] if has_all_s else ([_saved.get(k) for k in
        _VITAL_KEYS] if (not partial_s and _corrob is True and isinstance(_saved, dict)) else (ahp, mhp, ap)))
    pre_restore = has_all_s and (_corrob is not True) and _is_pre_restore(b, a, {"hp": ehp, "potions": ep})
    per_ok = (not partial_s and not pre_restore and q_ok(rp) and q_ok(ep) and _close(rmhp, emhp) and _close(rhp, ehp)
        and 0 < _frac(rhp) <= _frac(rmhp) and int(rp) == int(ep))
    pre_pot = (pre_restore or r.get("saved_after_potion") is not True or ("consumed_step" in r and (not is_int(
        r["consumed_step"]) or (cycle_consumed_step is not None and (not is_int(cycle_consumed_step) or int(
        r["consumed_step"]) != int(cycle_consumed_step))))) or ("save_step" in r and not (is_int(r["save_step"]) and
        is_int(eff_cs) and int(r["save_step"]) > int(eff_cs))))
    [(add_flag(flags, fl), msg and ea(msg)) for ok, fl, msg in ((not partial_s, "", "incomplete_saved_state_tuple"),
        (hud_ok, "stale_hud_visual_mismatch", ""), (inv_ok, "inventory_not_consumed", f"inventory_not_consumed:{bp}->"
        f"{ap}"), (hp_ok, "hp_math_invalid", f"hp_math_invalid:{bhp}->{ahp}/{mhp}"), (fb_ok, "missing_feedback_event",
        "missing_feedback_event"), (rel_ok, "save_reload_not_executed", "save_reload_not_executed"), (per_ok,
        "save_reload_progression_lost", f"save_reload_lost:({ehp},{ep},{emhp})->({rhp},{rp},{rmhp})"), (not pre_pot,
        "potion_saved_before_consumption", "potion_saved_before_consumption")) if not ok]
    checks = {"inventory_decreased": inv_ok, "authoritative_hp_increased": hp_ok, "hud_visually_updated": hud_ok,
        "feedback_occurred": fb_ok, "save_reloaded": rel_ok, "state_persisted": per_ok and not pre_pot}
    return resp(all(checks.values()) and not errors, errors, check="verify_health_potion_cycle", checks=checks,
        passed_count=sum(checks.values()), total_checks=6, hud_audit=a_hud, before_hud_audit=b_hud,
        reloaded_hud_audit=r_hud, defect_flags=flags, **({"extra_hud_audits": extra_auds} if extra_auds else {}))
def verify_health_potion_cycle(before: dict[str, Any], after: dict[str, Any], reloaded: dict[str, Any], frame_path: Any,
    *, roi: Any, fill_rgb: Any = (220, 40, 40), tolerance: float | None = None, before_frame_path: Any = None,
    reloaded_frame_path: Any = None, cycle_consumed_step: Any = None, extra_before_frames: Any = None,
    extra_after_frames: Any = None, extra_reloaded_frames: Any = None) -> Any:
    return _verify_health_potion_cycle(**locals())
def _apply_bind_errs(aud: dict[str, Any], c_berrs: list[str]) -> None:
    aud.update(valid=False, verdict="FAIL"); cs, df = aud["checks"], aud["defect_flags"]
    if s_errs := [e for e in c_berrs if not _is_p_err(e)]:
        add_flag(df, "potion_step_mismatch"); [cs.__setitem__(ck, cs[ck] and not any(k in e for e in s_errs for k in
            ks)) for ck, ks in (("inventory_decreased", ("unmatched_", "duplicate_", "no_progress", "potions")), (
            "authoritative_hp_increased", ("unmatched_", "duplicate_", "no_progress", "hp")))]
    any(_is_p_err(e) for e in c_berrs) and (add_flag(df, "save_reload_progression_lost"), cs.__setitem__(
        "state_persisted", False)); aud["errors"].extend(c_berrs); aud["passed_count"] = sum(cs.values())
def _extra_hud(lead: Any, top: Any, tag: str, ex: dict[str, Any], fl: list[str], er: list[str]) -> None:
    [d.setdefault("extra_hud_audits", {}).setdefault(tag, []).append(ex) for d in (top, *([lead] * (lead is not top)))]
    if ex.get("valid") is True: return
    lead.update(valid=False, verdict="FAIL"); lead["checks"]["hud_visually_updated"], ee = False, [f"{tag}:{e}" for e in
        ex.get("errors", [])]; lead["passed_count"] = sum(lead["checks"].values()); [(add_flag(d, "stale_hud_visual_"
        "mismatch"), e_.extend(ee)) for d, e_ in ((lead["defect_flags"], lead["errors"]), (fl, er))]
def audit_potion_cycles(cycles: list[dict[str, Any]], base: Path | None, flags: list[str], errors: list[str], *,
    bound_steps: list[int | None] | None = None, bind_errs: list[list[str]] | None = None, missing_err: Any = None,
    steps: list[dict[str, Any]] | None = None, frame_cache: Any = None, frame_errors: Any = None, frame_refs: Any = None
    ) -> tuple[Any, list]:
    st_k = lambda d: {k: (isinstance(v, bool), v) for k, v in d.items() if k != "frame_path"}
    sl = steps if isinstance(steps, list) else []; sid_map, p_steps, pre_e, post_e = _build_potion_eff(sl, cycles)
    u_ords, potion, first_fail, cycle_audits = [oi for oi, _, _, _ in p_steps], None, None, []
    for ci, cyc in ((i, c) for i, c in enumerate(cycles) if isinstance(c, dict)):
        eff_cs = cyc["consumed_step"] if "consumed_step" in cyc else (bound_steps[ci] if (bound_steps is not None and
            ci < len(bound_steps)) else None); u_ent = sid_map.get(int(eff_cs)) if is_int(eff_cs) else None
        b_fps = _collect_fps(cyc, "before_frame_path", cyc.get("before"), base, (), frame_refs); a_fps = _collect_fps(
            cyc, "frame_path", cyc.get("after"), base, [u_ent[1]["frame_path"]] if (u_ent and "frame_path" in u_ent[1])
            else [], frame_refs); w_saves, w_rels = (_win_sr(sl, u_ent[0], next((u for u in u_ords if u > u_ent[0]),
            len(sl)), post_e, pre_e) if u_ent else ([], []))
        raw_rl, top_rel = cyc.get("reloads"), cyc.get("reloaded"); has_rel = isinstance(raw_rl, list) and bool(raw_rl)
        top_r, h0 = _collect_fps(cyc, "reloaded_frame_path", top_rel, base, (), frame_refs), (raw_rl[0] if has_rel else
            None); h_r = (_res_fp(hp, base, frame_refs) if (isinstance(h0, dict) and ne(hp := h0.get("frame_path")))
            else None); s_cf = has_rel and isinstance(top_rel, dict) and (not isinstance(h0, dict) or st_k(top_rel) !=
            st_k(h0)); ex_t = s_cf or (has_rel and isinstance(top_rel, dict) and (len(top_r) > 1 or (bool(top_r) and h_r
            is not None and _norm_fp(top_r[0], frame_refs) != _norm_fp(h_r, frame_refs)))); r_its = [(x, _dedup_fps([x[
            "frame_path"]], base, frame_refs) if isinstance(x, dict) and x.get("frame_path") is not None else list(
            top_r[:1])) for x in (raw_rl if has_rel else ())]
        s_cf and (add_flag(flags, "conflicting_reload_history"), errors.append("conflicting_reloaded_and_reloads_head"))
        items = [(top_rel, list(top_r)), *r_its] if ex_t else (r_its if has_rel else [(top_rel, list(top_r))])
        pr = lambda p: _resolve_img(p, base, frame_cache, frame_errors, len(items) > 1, frame_refs); b_p, ex_b, a_p, (
            ex_a) = (pr(b_fps[0]) if b_fps else None), [pr(p) for p in b_fps[1:]], (pr(a_fps[0]) if a_fps else Path("")
            ), [pr(p) for p in a_fps[1:]]; c_berrs, rel_auds = (bind_errs[ci] if (bind_errs is not None and ci < len(
            bind_errs)) else []), []; win_s, a_d = {s[1]: s for s in w_saves}, (cyc["after"] if isinstance(cyc.get(
            "after"), dict) else {})
        for idx_r, (rel, r_fps) in enumerate(items):
            ri = 0 if (ex_t and idx_r == 0) else (idx_r - 1 if ex_t else idx_r); is_ex = isinstance(rel, dict) and (
                rel.get("save_reload_executed") is True); r_ent = w_rels[ri] if (w_rels and is_ex and ri < len(w_rels)
                ) else None; r_ent is not None and "frame_path" in r_ent[2] and (r_fps := _dedup_fps([*r_fps, r_ent[2]
                ["frame_path"]], base, frame_refs)); has_s, any_s = (is_ex and all(k in rel for k in _SAVED_KS)), (is_ex
                and any(k in rel for k in _SAVED_KS)); s_ent = ((win_s.get(int(ss)) if is_int(ss := rel["save_step"])
                else None) if "save_step" in rel else _lat_sv(w_saves, None if r_ent is None else r_ent[0])) if (is_ex
                and (has_s or not any_s)) else None; ev_c = ({k: rel[f"saved_{k}"] for k in _VITAL_KEYS} if has_s else (
                s_ent[3] if s_ent else {})); corrob = bool(u_ent and s_ent and r_ent and _rl_ok(r_ent) and (has_s or not
                any_s) and _corrob_save(u_ent[0], eff_cs, s_ent, r_ent, w_saves, ev_c, a_d, sl, pre_e, post_e))
            wit_s = {k: s_ent[3][k] for k in _VITAL_KEYS} if (corrob and not has_s) else None; rr = [pr(p) for p in
                r_fps]; aud = _verify_health_potion_cycle(cyc.get("before"), cyc.get("after"), rel, a_p, roi=cyc.get(
                "roi"), fill_rgb=cyc.get("fill_rgb", (220, 40, 40)), tolerance=cyc.get("tolerance"), before_frame_path=
                b_p, reloaded_frame_path=(rr[0] if rr else None), cycle_consumed_step=eff_cs, extra_before_frames=ex_b,
                extra_after_frames=ex_a, extra_reloaded_frames=rr[1:], _corrob=corrob, _saved=wit_s)
            merge_res(aud, flags, errors); c_berrs and _apply_bind_errs(aud, c_berrs); rel_auds.append(aud)
        lead, base_rn = next((a for a in rel_auds if not a.get("valid")), rel_auds[0]), (len(r_its) if has_rel else 1)
        roi_t, rgb_t = parse_roi_vals(cyc.get("roi")), parse_rgb_vals(cyc.get("fill_rgb", (220, 40, 40)))
        [_extra_hud(lead, rel_auds[0], tag, _safe_hud(pr(_res_fp(st_o["frame_path"], base, frame_refs)), _ratio(
            eff_o.get("hp", a_d.get("hp")), eff_o.get("max_hp", a_d.get("max_hp"))), roi_t, rgb_t, cyc.get("tolerance")
            ), flags, errors) for tag, seq in ((("reloaded", w_rels[base_rn:]), ("save", w_saves)) if (roi_t and rgb_t)
            else ()) for _, _, st_o, eff_o, _ in seq if "frame_path" in st_o]
        first_fail, potion = (ff := first_fail or (None if lead.get("valid") else lead)), (ff or lead)
        cycle_audits.append({"lead": lead, "top": rel_auds[0], "reloads": rel_auds[1:] if ex_t else rel_auds * has_rel})
    missing_err is not None and isinstance(potion, dict) and (potion.update(valid=False, verdict="FAIL", checks={k:
        False for k in potion["checks"]}, passed_count=0), add_flag(potion["defect_flags"],
        "missing_health_potion_cycle"), potion["errors"].append(missing_err)); return potion, cycle_audits
