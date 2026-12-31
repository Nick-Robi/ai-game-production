#!/usr/bin/env python3
from __future__ import annotations
import copy, math, sys; from fractions import Fraction; from pathlib import Path; from typing import Any
if __package__ in (None, ""): sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.perception_io import (CHEST_CLOSED_RGB, CHEST_OPEN_RGB, DEFAULT_FILL_RGB, DEFAULT_ROI, MAX_JSON_DEPTH,
    canon_bytes, frame_mae_images, load_json, no_nan, parse_utc, preload_step_frames, render_hud_frame,
    render_hud_frame_cached as _render_cached, sha256_json, utc_window)
from scripts.playtest_oracles import (DEFAULT_DT_SECONDS, DEFAULT_MAX_REPRO_SECONDS, DELTA_EPS,
    HARD_MAX_REPRO_SECONDS, MAX_INT_QUANTITY, MAX_STEP_DT_SECONDS, SCHEMA_VERSION, SHA256_HEX_RE, STEP_ALIAS_KEYS,
    _RES_ABS, _RES_DEL, _VITAL_KEYS, _VITAL_SPECS, _close, _frac, _gt_eps, _map_potion_cycles, _seed_potion_step,
    _sub_num, add_flag, adj_ok, advance_eff_state, audit_potion_cycles, bind_potion_cycles_to_steps, chests_ok,
    effective_repro_limit, file_sha256, file_sha_opt, is_fin, is_int, is_pos_dt, is_sha256, landmarks_ok, max_stall,
    merge_res, ne, parse_rgb_vals, parse_roi_vals, potion_frame_paths, potion_obs, res_path, resp, revisit_obs, step_dt,
    val_changed, validate_oracle_opts, validate_potion_cycle, verify_health_potion_cycle)
STATIC_CONFLICT_KEYS = ("steps", "action_tape", "actions", "trajectory_checkpoints", "trajectory_events",
    "health_potion_cycle", "health_potion_cycles", "economy", "economy_rates", "revisit_trace", "world_graph",
    "room_graph", "goal_reached")
VALID_FAULT_PROFILES = frozenset({"none", "softlock", "stale_hud_health_bar", "lost_save_reload_progression",
    "reward_displacement", "pcg_disconnect_and_revisit_mismatch", "action_history_overrides_vision"})
FIXED_ACTIONS = frozenset({"idle", "wait", "explore", "push_door", "open_door", "open_chest", "take_damage",
    "use_potion", "save_game", "reload_game", "loot_boss", "buy_auction", "attack"})
ROOM_BACKDROPS = {"region_a": (60, 140, 220), "region_b": (80, 190, 120), "goal_vault": (120, 150, 215)}
ALERT_RGB, _dc, _F0 = (235, 175, 35), copy.deepcopy, Fraction(0)
POTION_FEEDBACK = [{"source_action": "use_potion", "category": c, "event_type": e} for c, e in (("animation",
    "potion_drink_animation"), ("sfx", "potion_drink_sfx"))]
_DOM = {"hp": (_F0, None, False, False), "max_hp": (_F0, None, True, False), "potions": (_F0, Fraction(MAX_INT_QUANTITY)
    , False, False), "slack": (_F0, None, False, False)}; _iv_pt = lambda v: (f := _frac(v), f, False, False)
_iv_ok = lambda a: a[0] is None or a[1] is None or (a[0] < a[1] if (a[2] or a[3]) else a[0] <= a[1])
_iv_shift = lambda a, f: (None if a[0] is None else a[0] + f, None if a[1] is None else a[1] + f, a[2], a[3])
_iv_int = lambda a, b: (lambda l, h: (l[0], h[0], l[1], h[1]))((b[0], b[2]) if a[0] is None else ((a[0], a[2]) if b[0]
    is None or a[0] > b[0] else ((b[0], b[2]) if b[0] > a[0] else (a[0], a[2] or b[2]))), (b[1], b[3]) if a[1] is None
    else ((a[1], a[3]) if b[1] is None or a[1] < b[1] else ((b[1], b[3]) if b[1] < a[1] else (a[1], a[3] or b[3]))))
_iv_add = lambda a, b: (None if (a[0] is None or b[0] is None) else a[0] + b[0], None if (a[1] is None or b[1] is None)
    else a[1] + b[1], a[2] or b[2], a[3] or b[3])
_iv_sub = lambda a, b: _iv_add(a, (None if b[1] is None else -b[1], None if b[0] is None else -b[0], b[3], b[2]))
def _iv_close(iv: dict[str, Any]) -> bool:
    for _ in (0, 1):
        nh, nm, ns = (_iv_int(iv["hp"], _iv_sub(iv["max_hp"], iv["slack"])), _iv_int(iv["max_hp"], _iv_add(iv["hp"],
            iv["slack"])), _iv_int(iv["slack"], _iv_sub(iv["max_hp"], iv["hp"])))
        if not (_iv_ok(nh) and _iv_ok(nm) and _iv_ok(ns)): return False
        iv.update(hp=nh, max_hp=nm, slack=ns)
    return True
def is_valid_action(a: Any) -> bool:
    return ne(a) and (a.strip() in FIXED_ACTIONS or (a.strip().startswith("move:") and bool(a.strip()[5:].strip())))
def normalize_actions(raw_actions: Any) -> list[str]:
    if not isinstance(raw_actions, list) or not raw_actions: raise ValueError("invalid_or_empty_sim_actions")
    out: list[str] = []
    for i, it in enumerate(raw_actions):
        if isinstance(it, dict) and "dt_seconds" in it and not is_pos_dt(it["dt_seconds"]): raise ValueError(
            f"invalid_sim_action_dt:{i}:{it['dt_seconds']!r}")
        if not is_valid_action(a := it.get("action") if isinstance(it, dict) else it): raise ValueError(
            f"invalid_sim_action:{i}:{a!r}")
        out.append(a.strip())
    return out
def validate_sim_spec(spec: Any) -> list[str]:
    if not isinstance(spec, dict): return ["simulation_not_object"]
    fp, dt, mr = (spec.get("fault_profile", "none"), spec.get("dt_seconds", DEFAULT_DT_SECONDS), effective_repro_limit(
        spec.get("max_repro_seconds", DEFAULT_MAX_REPRO_SECONDS))[1])
    errs = [m for b, m in ((not isinstance(fp, str) or fp not in VALID_FAULT_PROFILES, f"invalid_fault_profile:{fp!r}"),
        (not is_pos_dt(dt), f"invalid_dt_seconds:{dt!r}"), (mr is not None, mr or ""), ("require_goal" in spec and
        type(spec["require_goal"]) is not bool, "invalid_require_goal")) if b] + validate_oracle_opts(spec)
    if not isinstance(init := spec.get("initial_state"), dict): errs.append("missing_or_invalid_initial_state")
    else:
        hp, mhp, pot = init.get("hp"), init.get("max_hp"), init.get("potions"); errs.extend(m for b, m in (*[(not ne(
            init.get(k)), f"invalid_initial_{k}") for k in ("room", "start_room", "goal_room")], (not is_fin(mhp) or mhp
            <= 0, "invalid_initial_max_hp"), (not is_fin(hp) or hp < 0 or (is_fin(mhp) and hp > mhp),
            "invalid_initial_hp"), (not is_int(pot) or not (0 <= int(pot) <= MAX_INT_QUANTITY),
            "invalid_initial_potions"), (not adj_ok(init.get("room_graph")), "invalid_sim_room_graph"), ("room_graph" in
            init and "world_graph" in init, "conflicting_initial_graph_keys:room_graph,world_graph"), *[(k in init and
            not fn(init[k]), f"invalid_initial_{k}") for k, fn in (("world_graph", adj_ok), ("landmarks", landmarks_ok),
            ("chests", chests_ok))]) if b)
    try: normalize_actions(spec.get("actions"))
    except ValueError as exc: errs.append(str(exc))
    return errs
def delta_meaningful(sd: Any, prev_eff: Any, cur_st: Any = None) -> bool:
    if not isinstance(sd, dict) or not sd: return False
    pe, cs = (prev_eff if isinstance(prev_eff, dict) else {}), (cur_st if isinstance(cur_st, dict) else {})
    return any(dv is not None and (val_changed(pe[k], cs[k]) if (k in cs and k in pe) else (not _close(dv, 0) if
        is_fin(dv) else ((bool(dv.strip()) and (k not in pe or pe[k] != dv)) if isinstance(dv, str) else ((k not in pe
        or type(pe[k]) is not bool or pe[k] != dv) if isinstance(dv, bool) else (isinstance(dv, (list, dict)) and k in
        pe and type(pe[k]) is type(dv) and pe[k] != dv))))) for k, dv in sd.items())
_delta_eq = lambda sv, pv, dv: _close(_sub_num(sv, pv), dv)
def _state_delta_conflicts(i: int, st: dict[str, Any], sd: dict[str, Any], pe: dict[str, Any]) -> list[str]:
    bad_n = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and not is_fin(v)
    return [f"conflicting_step_state_and_delta:{i}:{k}" for k, dv in sd.items() if (dv is None or bad_n(dv)) or ((
        (sv := st[k]) is None or bad_n(sv) or ((type(sv) is not type(dv) or sv != dv) if (isinstance(sv, (str, bool)) or
        isinstance(dv, (str, bool)) or not is_fin(sv)) else (not is_fin(dv) or (k in pe and is_fin(pe[k]) and not
        _delta_eq(sv, pe[k], dv))))) if k in st else (k in pe and ((not is_fin(dv)) if is_fin(pe[k]) else (type(pe[k])
        is not type(dv)))))]
def step_delta_item_ok(k: str, v: Any, st_s: dict[str, Any], st_d: dict[str, Any], prev_s: Any) -> bool:
    eq = lambda a, b: (isinstance(a, bool) == isinstance(b, bool)) and a == b
    return False if (k not in st_s and k not in st_d) or (k in st_d and not eq(st_d[k], v)) else (True if (k not in st_s
        or eq(st_s[k], v)) else (k in st_d and is_fin(v) and is_fin(st_s[k]) and isinstance(prev_s, dict) and k in
        prev_s and is_fin(prev_s[k]) and _delta_eq(st_s[k], prev_s[k], v)))
_alias_eq = lambda a, b: ((type(a) is type(b) and a == b) if isinstance(a, bool) or isinstance(b, bool) else (a.strip()
    == b.strip() if isinstance(a, str) and isinstance(b, str) else (_close(a, b) if is_fin(a) and is_fin(b) else (type(a
    ) is type(b) and a == b))))
def _step_alias_conflicts(i: int, s: dict[str, Any], st: dict[str, Any], sd: dict[str, Any], pe: dict[str, Any]) -> Any:
    return list(dict.fromkeys(m for k, ok in _RES_ABS.items() if k in s for rv, tag in ((s[k],
        f"conflicting_step_field_aliases:{i}:{k}"),) for m in (*([f"invalid_step_field:{i}:{k}"] * (not ok(rv))), *(
        [tag] * (k in st and not _alias_eq(rv, st[k]))), *([tag] * (k in sd and ((not _alias_eq(rv, sd[k])) if k in (
        "room", "goal_reached", "saved", "reloaded") else (not is_fin(rv) or not is_fin(sd[k]) or (k in pe and (not
        is_fin(pe[k]) or not _delta_eq(rv, pe[k], sd[k]))))))))))
def step_obs_room(st: dict[str, Any]) -> str | None:
    vals = [src["room"].strip() if ne(src["room"]) else None for src in (st, *(st.get(k) if isinstance(st.get(k), dict)
        else {} for k in ("state", "state_delta"))) if "room" in src]
    return vals[0] if (vals and all(v is not None for v in vals) and len(set(vals)) == 1) else None
def observed_goal_reached(steps: list[dict[str, Any]], goal_room: str | None, start_room: str | None = None) -> Any:
    eff, reached, gr = ({"room": start_room.strip()} if ne(start_room) else {}), False, (goal_room.strip() if ne(
        goal_room) else None)
    for s in (x for x in steps if isinstance(x, dict)):
        prev_r = eff.get("room") if ne(eff.get("room")) else None
        gv = [src["goal_reached"] for src in (s, *(s.get(k) if isinstance(s.get(k), dict) else {} for k in ("state",
            "state_delta"))) if "goal_reached" in src]
        if s.get("progress_made") is True and not any(v is False for v in gv): reached |= (step_obs_room(s) == gr and
            prev_r != gr) if gr is not None else (eff.get("goal_reached") is not True and any(v is True for v in gv))
        eff = advance_eff_state(eff, s)
    return reached, (eff.get("room") if ne(eff.get("room")) else None)
def check_goal_checkpoint(ev: dict[str, Any], st: dict[str, Any], goal_room: Any, prev_room: Any, prev_s: Any) -> Any:
    st_s, st_d = (st.get(k) if isinstance(st.get(k), dict) else {} for k in ("state", "state_delta")); ev_d = (ev[
        "state_delta"] if isinstance(ev.get("state_delta"), dict) else {}); gv = [src["goal_reached"] for src in (st,
        st_s, st_d) if "goal_reached" in src]; mm = "checkpoint_goal_room_mismatch:goal_reached"
    if any(v is False for v in (*gv, ev_d.get("goal_reached"))): return "checkpoint_goal_explicitly_false:goal_reached"
    rooms = [src["room"].strip() if ne(src["room"]) else "" for src in (st, st_s, st_d) if "room" in src]
    if len(set(rooms)) > 1 or "" in rooms: return f"{mm}:{rooms}"
    obs_r, ed_r = (rooms[0] if rooms else None), (ev_d["room"].strip() if ne(ev_d.get("room")) else None)
    if obs_r is not None and ed_r is not None and obs_r != ed_r: return f"{mm}:{obs_r}!={ed_r}"
    if ne(goal_room): return ("checkpoint_goal_unobserved_room:goal_reached" if obs_r is None else (
        f"{mm}:{obs_r}!={goal_room.strip()}" if obs_r != goal_room.strip() else (
        "checkpoint_goal_no_transition:goal_reached" if prev_room == goal_room.strip() else None)))
    g_flag = not (isinstance(prev_s, dict) and prev_s.get("goal_reached") is True) and any(v is True for v in gv)
    a = st.get("action"); tgt = a.strip()[5:].strip() if isinstance(a, str) and a.strip().startswith("move:") else ""
    return None if g_flag or (tgt and obs_r == tgt and prev_room != tgt) else "checkpoint_goal_unverified:goal_reached"
def _iv_pin(iv: dict[str, Any], k: str, v: Any, eb: set[str]) -> bool:
    if _RES_ABS[k](v) and _iv_ok(nk := _iv_int(iv[k], _iv_pt(v))): iv[k] = nk; return True
    eb.add(k); iv[k] = _iv_pt(v) if _RES_ABS[k](v) else _DOM[k]; k != "potions" and iv.__setitem__("slack", _DOM["slack"
        ]); return False
def _step_iv_pre(iv: Any, eff: Any, m_st: Any, sd_d: Any, cyc: Any, s: Any, eb: set[str]) -> bool:
    bf = False
    if cyc is not None:
        b_d, a_d = (cyc[k] if isinstance(cyc.get(k), dict) else {} for k in ("before", "after")); be = {**b_d, "max_hp":
            b_d.get("max_hp", a_d.get("max_hp"))}
        if not (is_fin(be.get("hp")) and is_fin(be.get("max_hp")) and _gt_eps(be["hp"], be["max_hp"])) and not any(
            k in eff and not fn(eff[k], be.get(k)) for k, fn, _ in _VITAL_SPECS):
            [_iv_pin(iv, k, be[k], eb) for k in _VITAL_KEYS if k not in eff and k in be and _RES_ABS[k](be[k])]
            if not _iv_close(iv): eb.add("hp_exceeds_max_hp"); iv["slack"], bf = _DOM["slack"], True
        _seed_potion_step(eff, s, cyc, "before")
    if any([_iv_pin(iv, k, _sub_num(m_st[k], sd_d[k]), eb) for k in _VITAL_KEYS if k not in eff and k in m_st and k in
        sd_d and _RES_ABS[k](m_st[k]) and _RES_DEL[k](sd_d[k])]) and not _iv_close(iv):
        eb.add("hp_exceeds_max_hp"); iv["slack"], bf = _DOM["slack"], True
    return bf
def _step_iv_post(iv: Any, eff: Any, m_st: Any, sd_d: Any, bf: bool, eb: set[str]) -> None:
    av, dv, hb, ho = ({k: m_st[k] for k in _VITAL_KEYS if k in m_st and _RES_ABS[k](m_st[k])}, {k: sd_d[k] for k in
        _VITAL_KEYS if k in sd_d and _RES_DEL[k](sd_d[k])}, False, False)
    for k in _VITAL_KEYS:
        if k in dv:
            if not _iv_ok(nk := _iv_int(_iv_shift(iv[k], _frac(dv[k])), _DOM[k])):
                eb.add(k); iv[k] = _iv_pt(av[k]) if k in av else _DOM[k]; hb |= k != "potions"
            elif k not in av: iv[k] = nk
            elif k in eff and _delta_eq(av[k], eff[k], dv[k]): iv[k] = _iv_pt(av[k])
            elif _iv_ok(nk2 := _iv_int(nk, pt := _iv_pt(av[k]))): iv[k] = nk2
            else: eb.add(k); iv[k] = pt; hb |= k != "potions"
        elif k in av: iv[k], ho = _iv_pt(av[k]), ho or k != "potions"
    if hb or ho or bf: iv["slack"] = _DOM["slack"]
    elif "hp" in dv or "max_hp" in dv:
        ds = (_frac(dv["max_hp"]) if "max_hp" in dv else _F0) - (_frac(dv["hp"]) if "hp" in dv else _F0)
        if _iv_ok(ns := _iv_int(_iv_shift(iv["slack"], ds), _DOM["slack"])): iv["slack"] = ns
        else: eb.add("hp_exceeds_max_hp"); iv["slack"] = _DOM["slack"]
    if not _iv_close(iv):
        eb.add("hp_exceeds_max_hp"); iv.update({k: _DOM[k] for k in ("hp", "max_hp") if k not in av}, slack=_DOM["slack"
            ]); _iv_close(iv) or iv.update(hp=_DOM["hp"], max_hp=_DOM["max_hp"], slack=_DOM["slack"])
def validate_steps_list(steps: Any, errors: list[str], *, base: Path | None = None, frame_shas: list[str | None] | None
    = None, preloaded_frames: list[Any] | None = None, potion_cycles: list[dict[str, Any]] | None = None) -> None:
    if not isinstance(steps, list) or not steps: errors.append("invalid_or_empty_steps"); return
    if preloaded_frames is None and frame_shas is None and any(isinstance(s, dict) and "frame_path" in s for s in
        steps): preloaded_frames, _ = preload_step_frames(steps, base)
    prev = prev_fsha = prev_img = prev_sid = None; eff: dict[str, Any] = {}; iv: dict[str, Any] = dict(_DOM)
    c_oi, ne_v = _map_potion_cycles(steps, potion_cycles), (lambda v: (not _close(v, 0)) if is_fin(v) else (
        (isinstance(v, str) and bool(v.strip())) or isinstance(v, bool) or (isinstance(v, (list, dict)) and bool(v))))
    for i, s in enumerate(steps):
        if not isinstance(s, dict) or not ne(s.get("action")):
            errors.append(f"invalid_step:{i}"); prev = prev_fsha = prev_img = None; continue
        sid = (int(s["step"]) if (is_int(s["step"]) and int(s["step"]) >= 0) else None) if "step" in s else i
        if sid is None: errors.append(f"invalid_step_id:{i}")
        elif prev_sid is not None and sid <= prev_sid: errors.append(f"non_monotonic_step_id:{i}:{sid}<={prev_sid}")
        else: prev_sid = sid
        dt_v, fsha, cur_img, has_h = s.get("dt_seconds"), None, None, is_sha256(s.get("frame_hash"))
        errors.extend(m for b, m in ((type(s.get("progress_made")) is not bool, f"invalid_step_progress_made:{i}"),
            ("dt_seconds" in s and not is_pos_dt(dt_v), f"invalid_step_dt_seconds:{i}:{dt_v!r}"), *[(k in s and not
            isinstance(s[k], dict), f"invalid_step_{k}:{i}") for k in ("state", "state_delta")], ("frame_hash" in s and
            not has_h, f"invalid_step_frame_hash:{i}")) if b)
        if "frame_path" in s:
            if not ne(s["frame_path"]): errors.append(f"invalid_step_frame_path:{i}")
            elif preloaded_frames is not None:
                cur_img = preloaded_frames[i] if i < len(preloaded_frames) else None; (fsha := cur_img.get(
                    "frame_sha256") if isinstance(cur_img, dict) else None) or errors.append(
                    f"unreadable_step_frame_path:{i}:{s['frame_path']}")
            elif frame_shas is not None and i < len(frame_shas):
                (fsha := frame_shas[i]) is None and errors.append(f"unreadable_step_frame_path:{i}:{s['frame_path']}")
            elif (fsha := file_sha_opt(fp := res_path(s["frame_path"], base), require_nonempty=True)) is None:
                errors.append(f"unreadable_step_frame_path:{i}:{fp}")
        st_d, sd_d = (s[k] if isinstance(s.get(k), dict) else {} for k in ("state", "state_delta")); raw_st = {k: s[k]
            for k in STEP_ALIAS_KEYS if k in s}; m_st = {**raw_st, **st_d}; (fsha or has_h or m_st or sd_d) or errors.\
            append(f"missing_step_observation:{i}"); [errors.extend(f"invalid_step_{p}_field:{i}:{k}" for k, ok in
            fnm.items() if k in mp and not ok(mp[k])) for p, mp, fnm in (("state", st_d, _RES_ABS), ("delta", sd_d,
            _RES_DEL))]; cyc, eb = c_oi.get(i), set(); b_fail = _step_iv_pre(iv, eff, m_st, sd_d, cyc, s, eb)
        sd_d and errors.extend(_state_delta_conflicts(i, st_d, sd_d, eff)); raw_st and errors.extend(
            _step_alias_conflicts(i, s, st_d, sd_d, eff))
        if s.get("progress_made") is True:
            is_idle, sd_m = s["action"].strip().lower() in ("idle", "wait"), delta_meaningful(sd_d, eff, m_st or None)
            if prev is not None:
                cur_f, prv_f = (fsha or (s["frame_hash"].strip().lower() if has_h else None)), (prev_fsha or (prev[
                    "frame_hash"].strip().lower() if is_sha256(prev.get("frame_hash")) else None))
                fr_c = bool(cur_f and prv_f and cur_f != prv_f and (not (isinstance(prev_img, dict) and isinstance(
                    cur_img, dict)) or prev_img["width"] != cur_img["width"] or prev_img["height"] != cur_img["height"]
                    or frame_mae_images(prev_img, cur_img) > 0.0))
                st_c = bool(m_st) and (bool(eff) or not is_idle) and any((val_changed(eff[k], v) if k in eff else
                    ne_v(v)) for k, v in m_st.items()); (sd_m or st_c or fr_c or ("position" in prev and "position" in s
                    and prev["position"] != s["position"])) or errors.extend([f"unsubstantiated_step_progress:{i}", *([
                    f"unsubstantiated_idle_progress:{i}"] * is_idle)])
            elif (sd_d or is_idle) and not sd_m: errors.extend([*([f"unsubstantiated_step_progress:{i}"] * bool(sd_d)),
                *([f"unsubstantiated_idle_progress:{i}"] * is_idle)])
        _step_iv_post(iv, eff, m_st, sd_d, b_fail, eb); ne_e = advance_eff_state(eff, s); eb |= {k for k, ok in _RES_ABS
            .items() if k in ne_e and (k in m_st or k in sd_d) and not ok(ne_e[k])}; ("hp" in ne_e and "max_hp" in ne_e
            and is_fin(ne_e["hp"]) and is_fin(ne_e["max_hp"]) and _gt_eps(ne_e["hp"], ne_e["max_hp"])) and eb.add(
            "hp_exceeds_max_hp"); errors.extend(f"invalid_effective_step_state:{i}:{k}" for k in sorted(eb)); (cyc and
            (_seed_potion_step(ne_e, s, cyc, "after", eff), (not eb) and ([iv.__setitem__(k, _iv_pt(ne_e[k])) for k in
            _VITAL_KEYS if k in ne_e and _RES_ABS[k](ne_e[k])], "hp" in ne_e and "max_hp" in ne_e and iv.__setitem__(
            "slack", _DOM["slack"]), _iv_close(iv)))); eff, prev, prev_fsha, prev_img = ne_e, s, fsha, cur_img
def collect_step_evidence(steps: list[dict[str, Any]], eval_base: Path | None, def_dt: float, flags: list[str],
    errors: list[str], *, verified_step_shas: list[str | None] | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    obs_list, digests = [], []
    for i, s in enumerate(steps):
        sid, fh_raw = s.get("step", i), s.get("frame_hash"); fp_sha = (verified_step_shas[i] if (verified_step_shas is
            not None and i < len(verified_step_shas)) else (file_sha_opt(res_path(s["frame_path"], eval_base)) if ne(
            s.get("frame_path")) else None))
        fp_sha and is_sha256(fh_raw) and fh_raw.strip().lower() != fp_sha and (add_flag(flags, "frame_hash_mismatch"),
            errors.append(f"frame_hash_mismatch:step={sid}"))
        (fp_sha or ne(fh_raw)) and digests.append(fp_sha or fh_raw.strip()); obs_list.append({**{k: s.get(k) for k in (
            "action", "position", "visual_delta", "frame_hash", "state", "state_delta")}, **{k: s[k] for k in
            STEP_ALIAS_KEYS if k in s}, "step": sid, "dt_seconds": step_dt(s, def_dt), "progress_made": bool(s.get(
            "progress_made")), "frame_sha256": fp_sha})
    return obs_list, digests
def default_initial_state(*, hp: float = 45.0, max_hp: float = 100.0, potions: int = 3) -> dict[str, Any]:
    return {"room": "region_a", "start_room": "region_a", "goal_room": "goal_vault", "hp": hp, "max_hp": max_hp,
        "potions": potions, "chests": {"region_a": {"chest_01": "closed"}}, "room_graph": {"region_a": ["region_b"],
        "region_b": ["region_a", "goal_vault"], "goal_vault": ["region_b"]}, "landmarks": {"region_a": {"obelisk": [
        10.0, 20.0]}, "region_b": {"arch": [5.0, 8.0]}, "goal_vault": {"pedestal": [20.0, 30.0]}}}
def _ddmin(actions: list[Any], pred: Any, cost_fn: Any = None, max_cost: float | None = None) -> list[Any]:
    has_b, cur, gran = cost_fn is not None and max_cost is not None, list(actions), 2
    def _pick(cands: list[list[Any]], fit: bool) -> list[Any] | None:
        if not has_b: return next((c for c in cands if c and pred(list(c))), None)
        bi = bo = None
        for c in (x for x in cands if x):
            k = (len(c), ct := float(cost_fn(c)))
            if (fit and ct > max_cost) or (bi and (ct > max_cost or k >= bi[0])) or not pred(list(c)): continue
            if ct <= max_cost: bi = (k, list(c)) if (bi is None or k < bi[0]) else bi
            elif bo is None or k < bo[0]: bo = (k, list(c))
        return bi[1] if bi else (bo[1] if bo else None)
    while len(cur) > 1:
        n, in_b = len(cur), has_b and float(cost_fn(cur)) <= max_cost
        chks = [cur[i : i + max(1, math.ceil(n / gran))] for i in range(0, n, max(1, math.ceil(n / gran)))]
        if (hit := _pick([c for c in chks if len(c) < n], in_b)) is not None: cur, gran = hit, 2; continue
        comps = [[x for j, ch in enumerate(chks) if j != i for x in ch] for i in range(len(chks))]
        if (comp := _pick([c for c in comps if len(c) < n], in_b)) is not None: cur, gran = comp, max(gran - 1, 2)
        elif gran >= n: break
        else: gran = min(n, gran * 2)
    while len(cur) > 1 and (hit := _pick([cur[:i] + cur[i + 1 :] for i in range(len(cur))], has_b and float(cost_fn(cur)
        ) <= max_cost)) is not None: cur = hit
    return cur
def minimize_failing_tape(actions: list[Any], reproduces_fn: Any, *, cost_fn: Any = None, max_cost: Any = None) -> Any:
    if not (isinstance(actions, list) and actions and callable(fn := reproduces_fn)): raise ValueError(
        "invalid_minimize_args")
    if not fn(list(actions)): raise ValueError("input_tape_does_not_reproduce")
    cur = _ddmin(actions, fn, cost_fn, max_cost)
    if cost_fn is None or max_cost is None or float(cost_fn(cur)) <= max_cost: return cur
    fit, slices = (lambda c: float(cost_fn(c)) <= max_cost and fn(list(c))), sorted(((len(s), float(cost_fn(s)), s) for
        i in range(len(actions)) for j in range(i + 1, len(actions) + 1) for s in (actions[i:j],) if float(cost_fn(s))
        <= max_cost), key=lambda t: (t[0], t[1]))
    if (sub := next((s for _, _, s in slices if fn(list(s))), None)): return _ddmin(sub, fit, cost_fn, max_cost)
    work = list(actions)
    while len(work) > 1 and float(cost_fn(work)) > max_cost and (nxt := next((c for i in sorted(range(len(work)), key=
        lambda i: float(cost_fn([work[i]])), reverse=True) if (c := work[:i] + work[i + 1 :]) and fn(list(c))), None)):
        work = nxt
    return _ddmin(work, fit, cost_fn, max_cost) if (float(cost_fn(work)) <= max_cost and fn(list(work))) else cur
class PlaytestSim:
    def __init__(self, sim_spec: dict[str, Any], frame_dir: Path | str) -> None:
        if errs := validate_sim_spec(sim_spec): raise ValueError(f"invalid_sim_spec:{','.join(errs)}")
        sp = self.spec = _dc(sim_spec); g, init = sp.get, sp["initial_state"]; fp = self.fault_profile = str(g(
            "fault_profile", "none")); lim = effective_repro_limit(g("max_repro_seconds", DEFAULT_MAX_REPRO_SECONDS))[0]
        self.dt_seconds, self.require_goal, self.max_repro_seconds = (float(g("dt_seconds", DEFAULT_DT_SECONDS)), bool(
            g("require_goal")), HARD_MAX_REPRO_SECONDS if lim is None else lim); self.frame_dir = Path(frame_dir).\
            resolve(); self.frame_dir.mkdir(parents=True, exist_ok=True); self.room, self.start_room, self.goal_room = (
            str(init["room"]), str(init["start_room"]), str(init["goal_room"])); self.hp, self.max_hp, self.potions = (
            float(init["hp"]), float(init["max_hp"]), int(init["potions"])); self.initial_hp, self.initial_potions, (
            self.hud_ratio) = self.hp, self.potions, self.hp / self.max_hp; rg = {str(k): [str(n) for n in v] for k, v
            in init["room_graph"].items()}; fp == "pcg_disconnect_and_revisit_mismatch" and (rg := {k: [n for n in v if
            n != self.goal_room] for k, v in rg.items()}, rg.__setitem__(self.goal_room, [])); self.room_graph, (
            self.landmarks), self.chests = rg, _dc(init.get("landmarks") or {}), _dc(init.get("chests") or {})
        self.door_jammed, self.hazard_active = (fp == "softlock"), False; self.corrupted_rooms, self.opened_ever, (
            self.left_after_open) = set(), set(), set(); self.save_slot = self.save_receipt = self.potion_cycle = (
            self.last_potion_step) = None; self.reload_mismatch = self.goal_navigation_failed = self.goal_reached = (
            False); self.core_gold = self.core_minutes = self.ah_gold = self.ah_minutes = 0.0; self.step_idx = 0
        self.potion_cycles, self.visits, self.visit_counts, self.position, self.steps, self.checkpoints = ([], [], {}, [
            0, 0], [], []); self.last_frame_path, self.last_frame_sha = self._render("frame_init.ppm")
        self._append_visit(self.room, self.last_frame_path)
    def _vitals(self) -> dict[str, Any]: return {"hp": self.hp, "max_hp": self.max_hp, "potions": self.potions}
    def _sync_hud(self) -> None:
        if self.fault_profile != "stale_hud_health_bar": self.hud_ratio = self.hp / self.max_hp
    def _cp(self, n: str, i: int, p: Any): self.checkpoints.append({"checkpoint": n, "step": i, "frame_path": str(p)})
    def _render(self, name: str) -> tuple[Path, str]:
        r, rc = self.room, self.chests.get(self.room); m = ALERT_RGB if (self.hazard_active or r in
            self.corrupted_rooms) else ROOM_BACKDROPS.get(r, (95, 130, 185)); co = (rc.get("chest_01") == "opened") if (
            isinstance(rc, dict)) else None; return _render_cached(self.frame_dir / name, self.hud_ratio, marker_rgb=m,
            chest_open=co)
    def _append_visit(self, rid: str, fp: Path) -> None:
        c = self.visit_counts[rid] = self.visit_counts.get(rid, 0) + 1; self.visits.append({"region_id": rid,
            "visit_index": c, "frame_path": str(fp), "landmarks": _dc(self.landmarks.get(rid, {})), "persistent_objects"
            : _dc(self.chests.get(rid, {}))})
    def observe(self) -> dict[str, Any]:
        return {"step_idx": self.step_idx, "room": self.room, **self._vitals(), "hud_ratio": round(self.hud_ratio, 4),
            "hazard_active": self.hazard_active, "door_jammed": self.door_jammed, "position": [*self.position],
            "frame_path": str(self.last_frame_path), "frame_sha256": self.last_frame_sha}
    def step(self, action: str | dict[str, Any]) -> dict[str, Any]:
        dt_v, raw_a = (action.get("dt_seconds"), action.get("action")) if isinstance(action, dict) else (None, action)
        if dt_v is not None and not is_pos_dt(dt_v): raise ValueError(f"invalid_sim_action_dt:{dt_v!r}")
        if not is_valid_action(raw_a): raise ValueError(f"unknown_sim_action:{raw_a!r}")
        act, s_dt, prev_f, idx, fp_n = (raw_a.strip(), self.dt_seconds if dt_v is None else float(dt_v),
            self.last_frame_path, self.step_idx, self.fault_profile); rd, pot_bef, moved = (fp_n ==
            "reward_displacement"), None, None; prog = spawn_hz = rel_now = chest_now = False
        if act in ("explore", "open_door"): self.hazard_active = False; self.door_jammed &= act != "open_door"; prog = 1
        elif act == "push_door" and not self.door_jammed: prog = True
        elif act == "open_chest":
            if (rc := self.chests.setdefault(self.room, {"chest_01": "closed"})).get("chest_01") != "opened":
                rc["chest_01"] = "opened"; self.opened_ever.add(self.room); self.position[1] += 1; prog = chest_now = 1
        elif act == "take_damage": self.hp = max(1.0, self.hp - 20.0); self._sync_hud(); prog = True
        elif act == "use_potion" and self.potions > 0 and self.hp < self.max_hp:
            pot_bef, self.potions, self.hp, self.last_potion_step, prog = (self._vitals(), self.potions - 1, min(
                self.max_hp, self.hp + 40.0), idx, True); self._sync_hud()
        elif act == "save_game":
            lost = fp_n == "lost_save_reload_progression"; self.save_receipt, prog = {**self._vitals(), "step": idx}, 1
            self.save_slot = {"hp": self.initial_hp if lost else self.hp, "max_hp": self.max_hp, "room": self.room,
                "potions": self.initial_potions if lost else self.potions, "chests": _dc(self.chests)}
        elif act == "reload_game" and self.save_slot and self.save_receipt:
            s, sr = self.save_slot, self.save_receipt; self.room, self.chests, self.hp, self.max_hp, self.potions = (
                str(s["room"]), _dc(s["chests"]), float(s["hp"]), float(s["max_hp"]), int(s["potions"]))
            self._sync_hud(); prog = rel_now = True; self.reload_mismatch |= any(v != sr[k] for k, v in
                self._vitals().items())
        elif act == "loot_boss": self.core_gold += 120.0 if rd else 185.0; self.core_minutes += 1.0; prog = True
        elif act == "buy_auction": self.ah_gold += 275.0 if rd else 95.0; self.ah_minutes += 1.0; prog = True
        elif act == "attack" and not self.hazard_active: prog, spawn_hz = 1, fp_n == "action_history_overrides_vision"
        elif act.startswith("move:"):
            tgt, r = act[5:].strip(), self.room
            if tgt != r and tgt in self.room_graph.get(r, []) and not (self.door_jammed and tgt == "region_b"):
                r in self.opened_ever and self.left_after_open.add(r); self.room, self.hazard_active, prog, moved = (
                    tgt, False, True, tgt); self.goal_reached |= tgt == self.goal_room
                if fp_n == "pcg_disconnect_and_revisit_mismatch" and tgt == "region_a" and tgt in self.left_after_open:
                    self.chests.setdefault(tgt, {})["chest_01"] = "closed"; self.corrupted_rooms.add(tgt)
                    self.landmarks.setdefault(tgt, {})["obelisk"] = [14.5, 23.0]
            elif tgt == self.goal_room: self.goal_navigation_failed = True
        if prog: self.position[0] += 1
        fp, fsha = self._render(f"step_{idx:03d}.ppm"); self.last_frame_path, self.last_frame_sha = fp, fsha
        if pot_bef is not None:
            self.potion_cycles.append({"before": pot_bef, "before_frame_path": str(prev_f), "frame_path": str(fp),
                "consumed_step": idx, "after": {**self._vitals(), "feedback_events": _dc(POTION_FEEDBACK)}, "reloaded":
                {"save_reload_executed": False}, "reloads": [], "roi": [*DEFAULT_ROI], "fill_rgb": [*DEFAULT_FILL_RGB]})
            self.potion_cycle = self.potion_cycles[-1]; self._cp("potion_used", idx, fp); fp_n != (
                "stale_hud_health_bar") and self._cp("potion_verified", idx, fp)
        if rel_now and (sr := self.save_receipt) is not None:
            pers, after_cur = all(getattr(self, k) == sr[k] for k in _VITAL_KEYS), (self.last_potion_step is not None
                and sr["step"] > self.last_potion_step)
            if self.potion_cycles:
                cc, rr = self.potion_cycles[-1], {**self._vitals(), "save_reload_executed": True, "frame_path": str(fp),
                    "save_step": sr["step"], **{f"saved_{k}": sr[k] for k in _VITAL_KEYS}, "consumed_step":
                    self.last_potion_step, "saved_after_potion": after_cur}; cc["reloads"].append(rr); cc["reloaded"].\
                    get("save_reload_executed") is not True and cc.update(reloaded_frame_path=str(fp), reloaded=_dc(rr))
            self._cp("save_reloaded", idx, fp); after_cur and pers and self._cp("potion_persisted", idx, fp)
        chest_now and (self.visits and self.visits[-1]["region_id"] == self.room and self.visits[-1].update(frame_path=
            str(fp), landmarks=_dc(self.landmarks.get(self.room, {})), persistent_objects=_dc(self.chests.get(self.room,
            {}))), self._cp("chest_opened", idx, fp))
        moved and self._append_visit(moved, fp); moved == self.goal_room and self._cp("goal_reached", idx, fp)
        self.hazard_active |= spawn_hz; self.step_idx += 1; st_m = {"room": self.room, **self._vitals(), **({"saved":
            True} if (act == "save_game" and prog) else {}), **({"reloaded": True} if (act == "reload_game" and rel_now)
            else {})}; rec = {"step": idx, "action": act, "dt_seconds": s_dt, "frame_path": str(fp), "frame_hash": fsha,
            "room": self.room, "position": [*self.position], "hp": self.hp, "potions": self.potions, "progress_made":
            bool(prog), "state": st_m}; self.steps.append(rec); return rec
    def export_observations(self) -> dict[str, Any]:
        return {"steps": [*self.steps], "duration_seconds": sum(float(s["dt_seconds"]) for s in self.steps), "goal_"
            "reached": self.goal_reached, "max_repro_seconds": self.max_repro_seconds, "require_goal": self.require_goal
            , "room_graph": ({"start_room": self.start_room, "goal_room": self.goal_room, "adjacency": _dc(
            self.room_graph)} if (self.goal_navigation_failed or self.goal_reached) else None), "health_potion_cycle":
            _dc(self.potion_cycle), "health_potion_cycles": _dc(self.potion_cycles), "reload_mismatch":
            self.reload_mismatch, "save_receipt": _dc(self.save_receipt), "revisit_trace": ({"visits": _dc(self.visits)}
            if any(c >= 2 for c in self.visit_counts.values()) else None), "economy_rates": ({"core_loop_rpm": round(
            self.core_gold / self.core_minutes, 4), "secondary_system_rpm": round(self.ah_gold / self.ah_minutes, 4)} if
            self.core_minutes > 0.0 and self.ah_minutes > 0.0 else None), "trajectory_events": [*self.checkpoints]}
def execute_actions(sim_spec: dict[str, Any], actions: list[Any], frame_dir: Path | str) -> dict[str, Any]:
    normalize_actions(actions); sim = PlaytestSim(sim_spec, frame_dir); [sim.observe() and sim.step(a) for a in actions]
    return sim.export_observations()
