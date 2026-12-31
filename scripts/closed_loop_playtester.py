#!/usr/bin/env python3
from __future__ import annotations
import argparse, copy, hashlib, json, re, sys, tempfile, uuid
from contextlib import nullcontext
from pathlib import Path
from typing import Any
if __package__ in (None, ""): sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import (agent_memory, gameplay_benchmark_ext as gbe, gameplay_perception as gp,
                     perception_io as pio, playtest_oracles as po, playtest_sim as ps)
SCHEMA_VERSION, CHECK_STALE_VISION, DEFAULT_MAX_STALL_STEPS = "1.0.0", True, 5
_GLOBAL_NOTE, SAFE_ID_RE = "non_action_or_global_defect", re.compile(r"[^A-Za-z0-9._-]+")
GAMEBENCH_STAGES, DEFAULT_STAGE_THRESHOLD = gbe.GAMEBENCH_STAGES, gbe.DEFAULT_STAGE_THRESHOLD
HARD_MAX_REPRO_SECONDS = DEFAULT_MAX_REPRO_SECONDS = ps.HARD_MAX_REPRO_SECONDS
POTION_ANIM_TOKENS, POTION_SFX_TOKENS = po.POTION_ANIM_TOKENS, po.POTION_SFX_TOKENS
STATIC_MINIMIZABLE_DEFECTS = frozenset({"softlock_no_progress", "action_history_overrides_vision"})
GLOBAL_ONLY_FLAGS = frozenset({"four_stage_benchmark_failed", "trajectory_checkpoint_failed", "frame_hash_mismatch",
    "insufficient_verified_progress", "goal_not_reached"})
ORACLE_OPT_KEYS = ("frame_change_threshold", "min_repeat_streak", "max_landmark_drift", "min_similarity",
                   "required_checkpoints")
_is_int, _is_fin, _ne, _add_flag, _merge, _resp = ps.is_int, ps.is_fin, ps.ne, ps.add_flag, ps.merge_res, ps.resp
score_four_stage_benchmark, minimize_failing_tape = gbe.score_four_stage_benchmark, ps.minimize_failing_tape
evaluate_trajectory_checkpoints = gbe.evaluate_trajectory_checkpoints
verify_health_potion_cycle = po.verify_health_potion_cycle
def _preload_static(sc: Any, base: Path | None) -> tuple[Any, Any, Any, Any]:
    if not isinstance(sc, dict) or "simulation" in sc: return None, None, None, None
    fc, fe, fr = pio._preload_manifest(sc, base); raw = sc["steps"] if "steps" in sc else sc.get("action_tape")
    ok_r = sum(k in sc for k in ("steps", "action_tape", "actions")) == 1 and isinstance(raw, list)
    sf = pio.preload_step_frames(raw, base, frame_cache=fc, frame_errors=fe, frame_refs=fr)[0] if ok_r else None
    return sf, fc, fe, fr
def _min_box(n: int, dur: float, lim: float, *, note: str | None = None) -> dict[str, Any]:
    return {"skipped": True, "minimizable": False, "minimization_note": note, "original_len": n, "minimized_len": n,
        "reduction_ratio": 0.0, "original_duration_seconds": dur, "minimized_duration_seconds": dur,
        "max_repro_seconds": lim, "retest_reproduced": False, "minimized_steps": []}
def _fill_min(n: int, od: float, lim: float, mn: int, md: float, ok: bool, **kw: Any) -> Any:
    errs = [*([f"minimized_duration_exceeds_limit:{md:.4f}>{lim:.4f}"] * (md > lim)), *(["minimization_retest_failed"]
        * (not ok))]
    return {**_min_box(n, od, lim), "skipped": False, "minimizable": bool(ok), "minimized_len": mn, "reduction_ratio":
        round(1 - mn / n, 4), "minimized_duration_seconds": md, "retest_reproduced": bool(ok and md <= lim), **kw}, errs
def _cand_matches(cev_flags: set[str], target: set[str], source_flags: set[str], exact_match: bool) -> bool:
    return (cev_flags == target) if exact_match else (target.issubset(cev_flags) and cev_flags.issubset(source_flags))
def _evaluate_oracles(steps: list[dict[str, Any]], *, pot: Any, rev: Any, eco: Any, grp: Any, stg: Any, req_cps: Any,
    traj_ev: Any, max_stall: int, sup_st: int, goal_failed: bool, stale_thr: Any, stale_min: Any, rev_drift: Any,
    rev_sim: Any, start_room: Any, goal_room: Any, base: Path | None, rel_mm: bool = False, pot_cycles: Any = None,
    preloaded_frames: Any = None, is_sim: bool = False, goal_err: str | None = None, frame_cache: Any = None,
    frame_errors: Any = None, frame_refs: Any = None) -> dict[str, Any]:
    flags: list[str] = []; errors: list[str] = []; potion_audits: list[dict[str, Any]] = []
    potion = stale = revisit = econ = pcg = four_st = traj = None
    cycles = pot_cycles if (isinstance(pot_cycles, list) and pot_cycles) else ([pot] if isinstance(pot, dict) else [])
    b_s, b_e, m_e = po.bind_potion_cycles_to_steps(steps, cycles, flags, errors, is_sim=is_sim)
    if cycles:
        potion, potion_audits = po.audit_potion_cycles(cycles, base, flags, errors, bound_steps=b_s, bind_errs=b_e,
            missing_err=m_e, steps=steps, frame_cache=frame_cache, frame_errors=frame_errors, frame_refs=frame_refs)
    elif rel_mm:
        _add_flag(flags, "save_reload_progression_lost"); errors.append("save_reload_progression_lost:receipt_mismatch")
    if CHECK_STALE_VISION and steps:
        stale = gp.detect_stale_vision({"steps": steps}, frame_change_threshold=stale_thr, min_repeat_streak=stale_min,
                                       base_dir=base, preloaded_frames=preloaded_frames); _merge(stale, flags, errors)
    if isinstance(rev, dict):
        revisit = gp.audit_revisit(rev, max_landmark_drift=rev_drift, min_similarity=rev_sim, base_dir=base,
            frame_cache=frame_cache, frame_errors=frame_errors, frame_refs=frame_refs); _merge(revisit, flags, errors)
    if steps and (eff_st := max(ps.max_stall(steps), sup_st)) >= max_stall:
        _add_flag(flags, "softlock_no_progress"); errors.append(f"softlock_no_progress:stall={eff_st}>={max_stall}")
    elif steps and not any(s.get("progress_made") is True for s in steps):
        _add_flag(flags, "insufficient_verified_progress"); errors.append("no_verified_progress_executed")
    if goal_failed: _add_flag(flags, "goal_not_reached"); errors.append(goal_err or "goal_not_reached")
    if isinstance(eco, dict): econ = gbe.check_economy(eco); _merge(econ, flags, errors)
    if isinstance(grp, dict):
        pcg = gbe.check_pcg(grp, start_room=start_room, goal_room=goal_room); _merge(pcg, flags, errors)
    if isinstance(stg, dict) and not (four_st := score_four_stage_benchmark(stg))["valid"]:
        _add_flag(flags, "four_stage_benchmark_failed"); errors.extend(four_st["errors"])
    if isinstance(req_cps, list):
        traj = evaluate_trajectory_checkpoints(traj_ev or [], req_cps, base_dir=base, steps=steps, goal_room=goal_room,
            step_frame_shas=stale.get("step_frame_sha256s") if isinstance(stale, dict) else None, start_room=start_room,
            frame_cache=frame_cache, frame_errors=frame_errors, frame_refs=frame_refs, potion_cycles=cycles or None)
        if not traj["valid"]: _add_flag(flags, "trajectory_checkpoint_failed"); errors.extend(traj["errors"])
    return {"flags": flags, "errors": errors, "potion": potion, "potion_audits": potion_audits, "stale": stale,
            "revisit": revisit, "econ": econ, "pcg": pcg, "four_st": four_st, "traj": traj}
def _eval_source(sc: dict[str, Any], sim_dir: Path | None, static_base: Path | None, *, preloaded_frames: Any = None,
                 frame_cache: Any = None, frame_errors: Any = None, frame_refs: Any = None) -> dict[str, Any]:
    sim_spec, sim_d = sc.get("simulation"), (sc["simulation"] if isinstance(sc.get("simulation"), dict) else {})
    opt = lambda k, df=None: sc[k] if (k in sc and sc[k] is not None) else sim_d.get(k, df)
    max_st, sup_st = int(opt("max_stall_steps", DEFAULT_MAX_STALL_STEPS)), int(sc.get("stall_steps", 0))
    req_cps, sc_lim = opt("required_checkpoints"), float(sc.get("max_repro_seconds", HARD_MAX_REPRO_SECONDS))
    rkw = {"max_stall": max_st, "stale_thr": opt("frame_change_threshold"), "stale_min": opt("min_repeat_streak"),
           "rev_drift": opt("max_landmark_drift"), "rev_sim": opt("min_similarity")}
    explicit_traj: Any = None; goal_err: str | None = None; eff_req_goal = False
    if is_sim := isinstance(sim_spec, dict):
        obs, init = ps.execute_actions(sim_spec, sim_spec["actions"], sim_dir or Path(".")), sim_spec["initial_state"]
        steps, def_dt = obs["steps"], float(sim_spec.get("dt_seconds", ps.DEFAULT_DT_SECONDS))
        orig_dur = float(obs["duration_seconds"])
        eff_lim = min(float(obs["max_repro_seconds"]), sc_lim, HARD_MAX_REPRO_SECONDS)
        pot_c, pot_cs, rev_c, eco_c, grp_c, traj_ev, eval_base = (obs["health_potion_cycle"],
            obs.get("health_potion_cycles"), obs["revisit_trace"], obs["economy_rates"], obs["room_graph"],
            obs["trajectory_events"], sim_dir)
        eff_req_goal = bool(sim_spec.get("require_goal") is True or sc.get("require_goal") is True)
        goal_failed, rel_mm = bool(eff_req_goal and not obs["goal_reached"]), bool(obs["reload_mismatch"])
        eff_start, eff_goal = init["start_room"].strip(), init["goal_room"].strip()
    else:
        steps = list(sc["steps"] if "steps" in sc else sc["action_tape"])
        def_dt, eff_lim = float(sc.get("dt_seconds", ps.DEFAULT_DT_SECONDS)), min(sc_lim, HARD_MAX_REPRO_SECONDS)
        orig_dur = sum(ps.step_dt(s, def_dt) for s in steps)
        pot_c, pot_cs, rev_c = sc.get("health_potion_cycle"), sc.get("health_potion_cycles"), sc.get("revisit_trace")
        eco_c, grp_c = sc.get("economy", sc.get("economy_rates")), sc.get("room_graph", sc.get("world_graph"))
        explicit_traj = sc.get("trajectory_checkpoints", sc.get("trajectory_events"))
        traj_ev = explicit_traj if explicit_traj is not None else (
            [{**s, "step": int(s["step"]) if ("step" in s and _is_int(s["step"])) else i}
             for i, s in enumerate(steps) if isinstance(s, dict) and _ne(s.get("checkpoint"))]
            if isinstance(req_cps, list) else None)
        rm = lambda k: (sc[k].strip() if _ne(sc.get(k)) else (
            grp_c[k].strip() if isinstance(grp_c, dict) and _ne(grp_c.get(k)) else None))
        eff_start, eff_goal = rm("start_room"), rm("goal_room")
        obs_goal, final_room = ps.observed_goal_reached(steps, eff_goal, eff_start)
        eff_s: dict[str, Any] = {"room": eff_start} if _ne(eff_start) else {}; r_so_far = prem_g = False
        for s in (x for x in steps if isinstance(x, dict)):
            prev_r = eff_s.get("room") if _ne(eff_s.get("room")) else None
            gv = [x["goal_reached"] for x in (s, s.get("state"), s.get("state_delta"))
                  if isinstance(x, dict) and "goal_reached" in x]
            if _ne(eff_goal):
                r_so_far |= (s.get("progress_made") is True and not any(v is False for v in gv)
                             and ps.step_obs_room(s) == eff_goal and prev_r != eff_goal)
                prem_g |= any(v is True for v in gv) and not r_so_far
            eff_s = po.advance_eff_state(eff_s, s)
        gr_c, g_v, eval_base, rel_mm = sc.get("goal_reached"), eff_s.get("goal_reached"), static_base, False
        eff_gf, goal_failed = (g_v if isinstance(g_v, bool) else None), (gr_c is False)
        unv_g = _ne(eff_goal) and (prem_g or (gr_c is True and (not obs_goal or final_room != eff_goal)))
        if not goal_failed and gr_c is True and eff_gf is False:
            goal_failed, goal_err = True, "conflicting_goal_reached_claim"
        elif not goal_failed and (unv_g or (sc.get("require_goal") is True and (not obs_goal or eff_gf is False))):
            goal_failed, goal_err = True, ("unverified_goal_reached_claim" if unv_g else "goal_not_reached")
    pf_s, fc_s, fe_s, fr_s = (None,) * 4 if is_sim else (preloaded_frames, frame_cache, frame_errors, frame_refs)
    ev = _evaluate_oracles(steps, pot=pot_c, pot_cycles=pot_cs, rev=rev_c, eco=eco_c, grp=grp_c,
        stg=sc.get("stage_results"), req_cps=req_cps, traj_ev=traj_ev, sup_st=sup_st, goal_failed=goal_failed,
        start_room=eff_start, goal_room=eff_goal, base=eval_base, rel_mm=rel_mm, preloaded_frames=pf_s,
        is_sim=is_sim, goal_err=goal_err, frame_cache=fc_s, frame_errors=fe_s, frame_refs=fr_s, **rkw)
    flags, errors = list(ev["flags"]), list(ev["errors"])
    v_shas = ev["stale"].get("step_frame_sha256s") if isinstance(ev["stale"], dict) else (
        [f.get("frame_sha256") if isinstance(f, dict) else None for f in pf_s] if pf_s is not None else None)
    step_obs, fh = ps.collect_step_evidence(steps, eval_base, def_dt, flags, errors, verified_step_shas=v_shas)
    gfls = (set(flags) & GLOBAL_ONLY_FLAGS) | (set() if is_sim else set(flags) - STATIC_MINIMIZABLE_DEFECTS)
    if "softlock_no_progress" in flags and ps.max_stall(steps) < max_st and sup_st >= max_st:
        gfls.add("softlock_no_progress")
    return {"ev": ev, "flags": flags, "errors": errors, "step_obs": step_obs, "fh": fh, "steps": steps, "rev_c": rev_c,
        "def_dt": def_dt, "orig_dur": orig_dur, "eff_lim": eff_lim, "rkw": rkw, "req_cps": req_cps, "pot_c": pot_c,
        "explicit_traj": explicit_traj, "start_room": eff_start, "goal_room": eff_goal, "eff_req_goal": eff_req_goal,
        "step_shas": v_shas, "pot_cycles": pot_cs, "eval_base": eval_base, "global_fls": gfls, "frame_refs": fr_s,
        "action_defects": set(flags) - gfls, "preloaded_frames": pf_s, "frame_cache": fc_s, "frame_errors": fe_s}
def _run_sim_replay(spec: dict[str, Any], acts: list[str], fdir: Path, *, req_cps: Any = None, **kw: Any) -> Any:
    obs, init = ps.execute_actions(spec, acts, fdir), spec["initial_state"]; g = obs.get
    return obs, _evaluate_oracles(obs["steps"], pot=obs["health_potion_cycle"], pot_cycles=g("health_potion_cycles"),
        rev=obs["revisit_trace"], eco=obs["economy_rates"], grp=obs["room_graph"], stg=None, req_cps=req_cps,
        traj_ev=obs["trajectory_events"], sup_st=0, goal_failed=bool(obs["require_goal"] and not obs["goal_reached"]),
        start_room=init.get("start_room"), goal_room=init.get("goal_room"), base=fdir,
        rel_mm=bool(g("reload_mismatch")), is_sim=True, **kw)
def _minimize_sim_tape(spec: dict[str, Any], orig_acts: list[Any], target: set[str], source_flags: set[str],
    orig_dur: float, *, exact_match: bool, eff_lim: float, verify_dir: Path | None = None, req_cps: Any = None,
    sid: str = "trace", objective: str = "reproduce_defect", **kw: Any) -> tuple[dict[str, Any], list[str]]:
    cm: dict[tuple[Any, ...], bool] = {}; seq = [0]; sim_dt = float(spec.get("dt_seconds", ps.DEFAULT_DT_SECONDS))
    matches = lambda cev: _cand_matches(set(cev["flags"]), target, source_flags, exact_match)
    with tempfile.TemporaryDirectory(prefix="astra-ddmin-") as d:
        def _repro(c: list[Any]) -> bool:
            k = tuple((a["action"].strip(), a.get("dt_seconds")) if isinstance(a, dict) else a for a in c)
            if k not in cm:
                seq[0] += 1; cm[k] = matches(_run_sim_replay(spec, c, Path(d) / f"c{seq[0]}", req_cps=req_cps, **kw)[1])
            return cm[k]
        if not _repro(orig_acts): return _min_box(len(orig_acts), orig_dur, eff_lim, note=_GLOBAL_NOTE), []
        min_acts = minimize_failing_tape(orig_acts, _repro, cost_fn=lambda c: sum(ps.step_dt(a, sim_dt) for a in c),
                                         max_cost=eff_lim)
    opt_v = {k: copy.deepcopy(v) for k, v in zip(ORACLE_OPT_KEYS, (kw.get("stale_thr"), kw.get("stale_min"),
             kw.get("rev_drift"), kw.get("rev_sim"), req_cps)) if v is not None}
    recipe = {"initial_state": copy.deepcopy(spec["initial_state"]), "fault_profile": spec.get("fault_profile", "none"),
              "dt_seconds": sim_dt, "max_repro_seconds": eff_lim, "require_goal": bool(spec.get("require_goal", False)),
              "max_stall_steps": kw["max_stall"], **opt_v, "actions": list(min_acts)}
    r_sc = {"scenario_id": f"{sid}_replay", "objective": objective, "max_stall_steps": kw["max_stall"],
            "max_repro_seconds": eff_lim, "simulation": copy.deepcopy(recipe), **copy.deepcopy(opt_v)}
    ctx = nullcontext(verify_dir.resolve()) if verify_dir else tempfile.TemporaryDirectory(prefix="astra-verify-")
    with ctx as v_root: v_obs, v_ev = _run_sim_replay(spec, min_acts, Path(v_root), req_cps=req_cps, **kw)
    m_steps = [{**({k: v for k, v in s.items() if k != "frame_path"} if verify_dir is None else s),
                "frame_sha256": s["frame_hash"]} for s in v_obs["steps"]]
    return _fill_min(len(orig_acts), orig_dur, eff_lim, len(min_acts),
        sum(float(s["dt_seconds"]) for s in v_obs["steps"]), matches(v_ev), replay_recipe=recipe,
        replay_scenario=r_sc, minimized_actions=ps.normalize_actions(min_acts), minimized_steps=m_steps)
def _minimize_static_steps(sc: dict[str, Any], steps: list[dict[str, Any]], target: set[str], source_flags: set[str],
    def_dt: float, eff_lim: float, *, exact_match: bool, req_cps: Any, explicit_traj: Any, preloaded_frames: Any,
    base: Path | None, frame_cache: Any = None, frame_errors: Any = None, frame_refs: Any = None) -> Any:
    if not target or not target.issubset(STATIC_MINIMIZABLE_DEFECTS): return None, []
    indexed = [(i, int(s["step"]) if ("step" in s and _is_int(s["step"])) else i, s, preloaded_frames[i]
                if (preloaded_frames is not None and i < len(preloaded_frames)) else None) for i, s in enumerate(steps)]
    has_refs = bool(req_cps or explicit_traj or sc.get("health_potion_cycle") or sc.get("health_potion_cycles"))
    base_sc = {k: copy.deepcopy(v) for k, v in sc.items() if k not in ("action_tape", "actions", "steps")}
    tkey = "trajectory_checkpoints" if "trajectory_checkpoints" in sc else "trajectory_events"
    def _build_sub(sub: list[tuple[int, int, dict[str, Any], Any]]) -> tuple[dict[str, Any], list[Any], Any]:
        keep = len(sub) < len(steps) and (has_refs or any("step" in s for _, _, s, _ in sub))
        ex = [{**s, "step": sid} if keep else dict(s) for _, sid, s, _ in sub]
        sub_sc = {**copy.deepcopy(base_sc), "steps": copy.deepcopy(ex)}
        if explicit_traj is not None:
            surv = {sid for _, sid, _, _ in sub}
            sub_sc[tkey] = [{**copy.deepcopy(ev), "step": int(ev.get("step", idx))}
                if (keep and isinstance(ev, dict) and _is_int(ev.get("step", idx))) else copy.deepcopy(ev)
                for idx, ev in enumerate(explicit_traj)
                if not isinstance(ev, dict) or not _is_int(ev.get("step", idx)) or int(ev.get("step", idx)) in surv]
        return sub_sc, ex, ([pf for _, _, _, pf in sub] if preloaded_frames is not None else None)
    cache: dict[tuple[int, ...], bool] = {}
    def _eval_cand(sub: list[tuple[int, int, dict[str, Any], Any]]) -> bool:
        if not sub: return False
        if (ck := tuple(oi for oi, *_ in sub)) in cache: return cache[ck]
        ssc, _, spr = _build_sub(sub)
        cache[ck] = (not gbe.validate_scenario(ssc, base, preloaded_step_frames=spr) and _cand_matches(set(_eval_source(
            ssc, None, base, preloaded_frames=spr, frame_cache=frame_cache, frame_errors=frame_errors,
            frame_refs=frame_refs)["flags"]), target, source_flags, exact_match))
        return cache[ck]
    if not _eval_cand(indexed): return None, []
    min_sub = minimize_failing_tape(indexed, _eval_cand, cost_fn=lambda sub: sum(ps.step_dt(s, def_dt)
        for _, _, s, _ in sub), max_cost=eff_lim)
    rep_sc_raw, ms, _ = _build_sub(min_sub); rep_sc = json.loads(json.dumps(rep_sc_raw, allow_nan=False))
    f_sf, f_fc, f_fe, f_fr = _preload_static(rep_sc, base); f_fc, f_fe = f_fc or {}, f_fe or {}
    dep_chg = (pio._replay_deps_changed(rep_sc, base, frame_refs, f_fc, f_fe, f_fr) if frame_refs is not None else (
        bool(f_fe) or any(isinstance(pf, dict) and pf.get("frame_sha256") and (f_sf is None or i >= len(f_sf) or not
        isinstance(f_sf[i], dict) or f_sf[i].get("frame_sha256") != pf["frame_sha256"])
        for i, (_, _, s, pf) in enumerate(min_sub) if "frame_path" in s)))
    rep_errs: list[str] = ["replay_dependency_changed"] if dep_chg else []
    if rv_errs := gbe.validate_scenario(rep_sc, base, preloaded_step_frames=f_sf):
        rep_ok = False; rep_errs.append(f"replay_validation_failed:{','.join(rv_errs)}")
    else:
        rep_fls = set(_eval_source(rep_sc, None, base, preloaded_frames=f_sf, frame_cache=f_fc, frame_errors=f_fe,
                                   frame_refs=f_fr)["flags"])
        if not (rep_ok := (not dep_chg) and _cand_matches(rep_fls, target, source_flags, exact_match)):
            rep_errs.extend([*([f"replay_introduced_defects:{sorted(rep_fls - source_flags)}"]
                * bool(rep_fls - source_flags)), *([f"replay_missing_target_defects:{sorted(target - rep_fls)}"]
                * bool(target - rep_fls))])
    et = {"minimized_trajectory_events": rep_sc[tkey]} if explicit_traj is not None else {}
    mi, m_errs = _fill_min(len(steps), sum(ps.step_dt(s, def_dt) for s in steps), eff_lim, len(ms),
        sum(ps.step_dt(s, def_dt) for s in ms), rep_ok, minimized_steps=ms, replay_scenario=rep_sc,
        replay_frame_digests={k: v["frame_sha256"] for k, v in sorted(f_fc.items()) if v.get("frame_sha256")}, **et)
    return mi, [*m_errs, *rep_errs]
def _dispatch_min(sc: dict[str, Any], src: dict[str, Any], target: set[str], source_flags: set[str], *, exact: bool,
                  verify_dir: Path | None, sid: str, objective: str) -> tuple[dict[str, Any] | None, list[str]]:
    if isinstance(spec := sc.get("simulation"), dict):
        return _minimize_sim_tape({**spec, "require_goal": src["eff_req_goal"]}, list(spec["actions"]), target,
            source_flags, src["orig_dur"], exact_match=exact, eff_lim=src["eff_lim"], verify_dir=verify_dir,
            req_cps=src["req_cps"], sid=sid, objective=objective, **src["rkw"])
    return _minimize_static_steps(sc, src["steps"], target, source_flags, src["def_dt"], src["eff_lim"],
        exact_match=exact, req_cps=src["req_cps"], explicit_traj=src["explicit_traj"], preloaded_frames=src[
        "preloaded_frames"], base=src["eval_base"], frame_cache=src["frame_cache"], frame_errors=src["frame_errors"],
        frame_refs=src["frame_refs"])
def _check_clock(raw: Any, errs: list[str]) -> list[str]:
    try: raw is not None and ps.utc_window(raw)
    except ValueError as exc: errs.append(str(exc))
    return errs
def _record_mem(store: Path | str, ev_bytes: bytes, ev_sha: str, sid: str, scope: str, valid: bool, flags: list[str],
                commit_sha: str, build_id: str, now_utc: str | None) -> dict[str, Any]:
    rec_iso, exp_iso = ps.utc_window(now_utc); rec_dt, sp = ps.parse_utc(rec_iso), Path(store).resolve()
    base_id, ed = f"playtest-{sid}-{commit_sha[:8]}-{build_id}-{ev_sha[:12]}", sp.parent / f"{sp.stem}_evidence"
    for attempt in range(1, 101):
        rid = base_id if attempt == 1 else f"{base_id}-r{attempt}"
        entry = {"id": rid, "kind": "action_receipt", "scope": scope, "subject_key": sid, "commit_sha": commit_sha,
            "summary": f"{sid}: {'PASS' if valid else 'FAIL'} flags={','.join(flags) or 'none'}", "build_id": build_id,
            "evidence_sha256": ev_sha, "verified_outcome": "pass" if valid else "fail", "authoritative_receipt": True,
            "expires_at": exp_iso, "source_role": "autonomous_qa_engineer", "tags": ["closed_loop_playtest", *flags]}
        res = agent_memory.record_entry(sp, entry, evidence_path=ed / f"{SAFE_ID_RE.sub('_', rid)}.json",
                                        evidence_bytes=ev_bytes, now_utc=rec_iso)
        reuse = any(str(e).startswith("cannot_reuse_inactive_or_expired_id:") for e in (res.get("errors") or []))
        ex = res.get("entry") if (res.get("valid") is True and res.get("deduplicated") is True) else None
        if not (reuse or (isinstance(ex, dict) and (ex.get("status") != "active"
                or (isinstance(ex.get("expires_at"), str) and ps.parse_utc(ex["expires_at"]) <= rec_dt)))): return res
    return _resp(False, [f"memory_receipt_retry_exhausted:{base_id}"])
def run_closed_loop_cycle(scenario: dict[str, Any], *, memory_store: Path | str | None = None,
    commit_sha: str = "abcdef1", build_id: str = "local-dev", now_utc: str | None = None) -> dict[str, Any]:
    is_d = isinstance(scenario, dict); g = scenario.get if is_d else (lambda _: None)
    eff_now, base = (now_utc if now_utc is not None else g("now_utc")), (
        Path(g("base_dir")).resolve() if _ne(g("base_dir")) else None)
    pf, fc, fe, fr = _preload_static(scenario, base)
    if errs_in := list(dict.fromkeys([*_check_clock(eff_now, []), *gbe.validate_scenario(scenario, base,
            preloaded_step_frames=pf)])):
        return _resp(False, errs_in, scenario_id=str(g("scenario_id") or ""), objective=str(g("objective") or ""),
                     defect_flags=["invalid_scenario"])
    sc, sid, objective = scenario, scenario["scenario_id"].strip(), scenario["objective"].strip()
    scope, run_tag, sim_spec = str(sc.get("scope") or f"playtest/{sid}"), uuid.uuid4().hex[:12], sc.get("simulation")
    ctx = tempfile.TemporaryDirectory(prefix="astra-clp-sim-") if (sim_spec and base is None) else nullcontext(None)
    with ctx as tmp_d:
        sim_dir = (None if not isinstance(sim_spec, dict)
                   else (base / f"sim_frames_{run_tag}") if base is not None else Path(tmp_d).resolve())
        src = _eval_source(sc, sim_dir, base, preloaded_frames=pf, frame_cache=fc, frame_errors=fe, frame_refs=fr)
        ev, flags, errors, steps = src["ev"], src["flags"], src["errors"], src["steps"]
        step_obs, fh, global_fls, eb = src["step_obs"], src["fh"], src["global_fls"], src["eval_base"]
        min_info = _min_box(len(steps), src["orig_dur"], src["eff_lim"])
        if flags and (global_fls or not src["action_defects"]):
            min_info["minimization_note"] = _GLOBAL_NOTE
            if global_fls: min_info["global_defects"] = sorted(global_fls)
        elif flags:
            vdir = (base / f"{SAFE_ID_RE.sub('_', sid)}_minimized_repro_{run_tag}") if base is not None else None
            mi, m_errs = _dispatch_min(sc, src, src["action_defects"], set(flags), exact=True, verify_dir=vdir,
                                       sid=sid, objective=objective)
            if mi is None: min_info["minimization_note"] = _GLOBAL_NOTE
            else: min_info = mi; errors.extend(m_errs)
        rcpts = [{"step": s.get("step", i), "action": s.get("action"), "progress_made": bool(s.get("progress_made"))}
                 for i, s in enumerate(steps)]; valid, rsha = (not flags and not errors), ps.sha256_json(rcpts)
        stages = [{"stage": k, **v} for k, v in (("objective", {"objective": objective, "scenario_id": sid, "scope":
            scope}), ("observe", {"frames_observed": len(fh), "steps_observed": len(steps)}), ("select_input",
            {"actions_selected": len(rcpts)}), ("execute_and_record_receipt", {"receipt_count": len(rcpts),
            "receipt_sha256": rsha}), ("independent_visual_verify", {"hud_checked": ev["potion"] is not None,
            "stale_vision_checked": ev["stale"] is not None, "revisit_checked": ev["revisit"] is not None}),
            ("defect_detection", {"defect_flags": [*flags], "error_count": len(errors)}), ("delta_minimize",
            {"original_len": len(steps), "minimized_len": min_info["minimized_len"]}), ("retest_and_record_memory",
            {"memory_store_configured": memory_store is not None}))]
        ev_bytes = ps.canon_bytes({"schema_version": SCHEMA_VERSION, "scenario_id": sid, "scope": scope, "objective":
            objective, "commit_sha": commit_sha, "build_id": build_id, "valid": valid, "verdict": "PASS" if valid else
            "FAIL", "defect_flags": [*flags], "errors": [*errors], "start_room": src["start_room"], "goal_room":
            src["goal_room"], "step_count": len(steps), "executed_actions": [s.get("action") for s in steps],
            "step_observations": step_obs, "frame_sha256s": fh, "economy_observations": ev["econ"], "pcg_observations":
            ev["pcg"], "stale_vision_observations": ({"visual_changes_detected": ev["stale"].get(
            "visual_changes_detected"), "stale_repeat_streak": ev["stale"].get("streak_length")} if isinstance(
            ev["stale"], dict) else None), "revisit_observations": po.revisit_obs(src["rev_c"], ev["revisit"], eb),
            "health_potion_observations": po.potion_obs(src["pot_cycles"] or src["pot_c"], ev["potion"], eb,
            cycle_audits=ev["potion_audits"]), "stage_scores": ev["four_st"]["stage_scores"] if isinstance(
            ev["four_st"], dict) else None, "trajectory_matched": ev["traj"]["matched_checkpoints"] if isinstance(
            ev["traj"], dict) else None, "closed_loop_stages": stages, "tape_minimization": {k: v for k, v in
            min_info.items() if k != "minimized_steps"}}); ev_sha = hashlib.sha256(ev_bytes).hexdigest()
        mem_rec = (_record_mem(memory_store, ev_bytes, ev_sha, sid, scope, valid, flags, commit_sha, build_id, eff_now)
                   if memory_store is not None else None)
        if isinstance(mem_rec, dict) and mem_rec.get("valid") is not True:
            valid = False; errors.extend(map(str, mem_rec.get("errors", [])))
        return _resp(valid, errors, scenario_id=sid, objective=objective, closed_loop_stages=stages,
            health_potion_audit=ev["potion"], stale_vision_audit=ev["stale"], revisit_audit=ev["revisit"],
            economy_audit=ev["econ"], pcg_audit=ev["pcg"], four_stage_score=ev["four_st"], trajectory_check=ev["traj"],
            tape_minimization=min_info, evidence_sha256=ev_sha, memory_receipt=mem_rec, defect_flags=flags)
def _minimize_trace_cli(trace_path: Path, target_defect: str | None, now_utc: str | None = None) -> dict[str, Any]:
    fail = lambda errs, **kw: _resp(False, errs, retest_reproduced=False, **kw)
    if c_errs := _check_clock(now_utc, []): return fail(c_errs)
    doc, t_base = ps.load_json(trace_path, "trace"), trace_path.resolve().parent
    if c_errs := _check_clock(now_utc if now_utc is not None else doc.get("now_utc"), []): return fail(c_errs)
    norm = {"scenario_id": "_trace", "objective": "_trace", **doc}; norm.setdefault("base_dir", str(t_base))
    if "simulation" not in norm:
        if len(tk := [k for k in ("steps", "action_tape", "actions") if k in norm]) > 1:
            return fail([f"conflicting_static_tape_keys:{','.join(tk)}"])
        if tk == ["actions"]: norm["steps"] = norm.pop("actions")
    static_base = Path(norm["base_dir"]).resolve() if _ne(norm.get("base_dir")) else t_base
    pf, fc, fe, fr = _preload_static(norm, static_base)
    if val_errs := gbe.validate_scenario(norm, static_base, preloaded_step_frames=pf): return fail(val_errs)
    is_sim = isinstance(norm.get("simulation"), dict)
    with tempfile.TemporaryDirectory(prefix="astra-cli-eval-") as td:
        src = _eval_source(norm, Path(td).resolve() if is_sim else None, static_base, preloaded_frames=pf,
                           frame_cache=fc, frame_errors=fe, frame_refs=fr)
    fls, errs, gfls, adefs = src["flags"], src["errors"], src["global_fls"], src["action_defects"]
    sf, non_min = set(fls), (lambda **kw: _resp(False, errs, **_min_box(len(src["steps"]), src["orig_dur"],
        src["eff_lim"], note=_GLOBAL_NOTE), defect_flags=fls, global_defects=sorted(gfls), **kw))
    if not _ne(target_defect):
        if gfls: return non_min()
        if not adefs: return fail(["trace_does_not_reproduce:[]"], defect_flags=fls)
        target, exact = adefs, True
    else:
        if (td_s := target_defect.strip()) in gfls: return non_min(target_defects=[td_s])
        if not is_sim and td_s not in STATIC_MINIMIZABLE_DEFECTS:
            return fail([f"unsupported_static_target_defect:{td_s}"])
        if td_s not in adefs: return fail([f"trace_does_not_reproduce:{[td_s]}"], defect_flags=fls)
        target, exact = {td_s}, False
    mi, m_errs = _dispatch_min(norm, src, target, sf, exact=exact, verify_dir=None, sid=norm["scenario_id"].strip(),
                               objective=norm["objective"].strip())
    if mi is None: return fail(["trace_does_not_reproduce_target_defect"])
    ex = {"subset_retest": True, "omitted_defects": sorted(sf - target),
          **({"omitted_global_defects": sorted(gfls)} if gfls else {})} if (not exact and target < sf) else {}
    return _resp(bool(mi["retest_reproduced"]) and not m_errs, m_errs, target_defects=sorted(target), **ex, **mi)
def _format_markdown(cmd: str, p: dict[str, Any]) -> str:
    head = f"# Closed-Loop Playtester `{cmd}`: {'PASS' if p.get('valid') else 'FAIL'}"
    sub = (f"- Scenario: `{p.get('scenario_id')}` | Defects: `{p.get('defect_flags')}`" if cmd == "run-scenario" else
           f"- Reduced: {p['original_len']} -> {p['minimized_len']} ({p['reduction_ratio']})" if cmd == "minimize-tape"
           and p.get("valid") else f"- Baseline: `{p.get('baseline_passed')}` | Faults: `{p.get('faults_detected')}`"
           if cmd == "self-test" else "")
    return "\n".join([head, *([sub] if sub else []), *(f"- ERROR: {err}" for err in p.get("errors", []))])
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="closed_loop_playtester", description="Astra closed-loop playtester CLI.")
    sub = p.add_subparsers(dest="command", required=True); fc = ("json", "markdown")
    p1 = sub.add_parser("run-scenario", help="Run 8-step closed-loop cycle on a scenario JSON.")
    p1.add_argument("--scenario", required=True, type=Path); p1.add_argument("--memory-store", type=Path, default=None)
    p1.add_argument("--commit-sha", default="abcdef1"); p1.add_argument("--build-id", default="local-dev")
    p1.add_argument("--now", default=None); p1.add_argument("--format", choices=fc, default="json")
    p2 = sub.add_parser("minimize-tape", help="Delta-minimize a failing action tape JSON.")
    p2.add_argument("--trace", required=True, type=Path); p2.add_argument("--target-defect", default=None)
    p2.add_argument("--now", default=None); p2.add_argument("--format", choices=fc, default="json")
    p3 = sub.add_parser("self-test", help="Run 6-fault-injection closed-loop gameplay benchmark suite.")
    p3.add_argument("--format", choices=fc, default="json")
    return p
def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    try:
        if a.command == "run-scenario":
            sc = ps.load_json(a.scenario, "scenario"); sc.setdefault("base_dir", str(a.scenario.resolve().parent))
            res = run_closed_loop_cycle(sc, memory_store=a.memory_store, commit_sha=a.commit_sha,
                                        build_id=a.build_id, now_utc=a.now)
        else: res = (_minimize_trace_cli(a.trace, a.target_defect, now_utc=a.now) if a.command == "minimize-tape"
                     else gbe.run_fault_injection_suite())
    except (ValueError, TypeError, OverflowError, RecursionError, AttributeError, OSError, json.JSONDecodeError) as e:
        res = _resp(False, [str(e)])
    out = _format_markdown(a.command, res) if a.format == "markdown" else json.dumps(res, indent=2, allow_nan=False)
    print(out); return 0 if res.get("valid") is True else 1
if __name__ == "__main__": raise SystemExit(main())
