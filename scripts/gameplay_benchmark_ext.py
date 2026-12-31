#!/usr/bin/env python3
from __future__ import annotations
import sys, tempfile; from collections import deque; from pathlib import Path; from typing import Any
if __package__ in (None, ""): sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import agent_memory, perception_io as pio, playtest_sim as ps, postmortem_registry
resolve_frame, SCHEMA_VERSION, DEFAULT_STAGE_THRESHOLD = pio.resolve_frame, "1.0.0", 0.7
GAMEBENCH_STAGES = ("greyboxing", "asset_creation", "integration", "playtesting")
INJECTED_FAULTS = ("softlock", "stale_hud_health_bar", "lost_save_reload_progression", "reward_displacement",
                   "pcg_disconnect_and_revisit_mismatch", "action_history_overrides_vision")
EXPECTED_FAULT_FLAGS: dict[str, tuple[str, ...]] = {
    "softlock": ("softlock_no_progress",), "stale_hud_health_bar": ("stale_hud_visual_mismatch",),
    "lost_save_reload_progression": ("save_reload_progression_lost",),
    "reward_displacement": ("reward_displacement_detected",),
    "pcg_disconnect_and_revisit_mismatch": ("pcg_connectivity_broken", "revisit_inconsistency"),
    "action_history_overrides_vision": ("action_history_overrides_vision",)}
POSTMORTEM_FAULT_LINKS: dict[str, tuple[str, ...]] = {
    "pm_factorio_gui_autosave_invalidation": ("stale_hud_health_bar", "lost_save_reload_progression"),
    "pm_d3_reward_displacement": ("reward_displacement",),
    "pm_d2r_reconnect_storm_loss": ("lost_save_reload_progression",),
    "pm_concord_early_uptake_and_retention_gate": ()}
DEFAULT_ROI, DEFAULT_FILL_RGB, render_hud_frame = ps.DEFAULT_ROI, ps.DEFAULT_FILL_RGB, ps.render_hud_frame
_POT_TAPE = ["explore", "idle", "explore", "use_potion", "explore", "save_game", "explore", "reload_game",
             "open_chest", "move:region_b", "move:region_a", "explore"]
FAULT_ACTION_TAPES: dict[str, tuple[int, list[str]]] = {
    "softlock": (4, ["explore", "use_potion", "save_game", "reload_game", "explore", *["push_door"] * 5,
                     "open_chest", "explore"]),
    "stale_hud_health_bar": (5, list(_POT_TAPE)), "lost_save_reload_progression": (5, list(_POT_TAPE)),
    "reward_displacement": (5, ["explore", "idle", "explore", "loot_boss", "explore", "open_chest", "buy_auction",
                                "explore", "move:region_b", "explore", "move:region_a", "explore"]),
    "pcg_disconnect_and_revisit_mismatch": (5, ["explore", "idle", "open_chest", "explore", "move:region_b", "explore",
        "move:goal_vault", "explore", "move:region_a", "explore", "loot_boss", "explore"]),
    "action_history_overrides_vision": (5, ["explore", "idle", "explore", *["attack"] * 4, "explore", "open_chest",
                                            "move:region_b", "move:region_a", "explore"])}
def score_four_stage_benchmark(stage_results: dict[str, Any], *, threshold: float = DEFAULT_STAGE_THRESHOLD) -> Any:
    errors, scores, raw_s, missing, failing = [], {}, {}, [], []
    in_u = lambda v: ps.is_fin(v) and 0.0 <= float(v) <= 1.0
    if not isinstance(stage_results, dict): errors.append("invalid_stage_results")
    elif not in_u(threshold): errors.append(f"invalid_threshold:{threshold}")
    else:
        thr = float(threshold)
        for st in GAMEBENCH_STAGES:
            if st not in stage_results: missing.append(st); errors.append(f"missing_stage:{st}"); continue
            raw = stage_results[st].get("score") if isinstance(stage_results[st], dict) else stage_results[st]
            if not in_u(raw): errors.append(f"invalid_score:{st}:{raw}"); continue
            rf = float(raw); raw_s[st], scores[st] = rf, round(rf, 4)
            if rf < thr: failing.append(st); errors.append(f"stage_below_threshold:{st}:{rf:.6f}<{thr:.6f}")
    full = len(raw_s) == len(GAMEBENCH_STAGES)
    return ps.resp(full and not errors and not failing, errors, benchmark="3AGameFactory-GameBench",
        stage_scores=scores, overall_score=round(min(raw_s.values()), 4) if full else 0.0,
        mean_score=round(sum(raw_s.values()) / len(GAMEBENCH_STAGES), 4) if raw_s else 0.0,
        bottleneck_stage=min(GAMEBENCH_STAGES, key=lambda s: raw_s[s]) if full else (missing[0] if missing else None),
        missing_stages=missing, failing_stages=failing,
        threshold=float(threshold) if ps.is_fin(threshold) else DEFAULT_STAGE_THRESHOLD)
def _eval_event_observable(ev: dict[str, Any], cp: str, step_v: int, base: Path | None,
    step_map: dict[int, dict[str, Any]] | None, errors: list[str], *, goal_room: str | None = None,
    prev_room: str | None = None, prev_s: dict[str, Any] | None = None, known_st_sha: tuple[bool, str | None] = (
    False, None), frame_cache: dict[str, dict[str, Any]] | None = None, frame_errors: dict[str, str] | None = None,
    frame_refs: dict[str, Any] | None = None) -> bool:
    if ev.get("observed") is False: return False
    fail, st = (lambda m: (errors.append(m), False)[1]), (step_map.get(step_v) if step_map is not None else None)
    if step_map is not None:
        if st is None: return fail(f"checkpoint_step_not_in_steps:{cp}:{step_v}")
        if st.get("progress_made") is not True: return fail(f"checkpoint_step_no_progress:{cp}:{step_v}")
    st_sha = (known_st_sha[1] if known_st_sha[0] else (
        ps.file_sha_opt(ps.res_path(st["frame_path"], base), require_nonempty=True)
        if (st and ps.ne(st.get("frame_path"))) else None))
    st_fh = st["frame_hash"].strip().lower() if (st and ps.is_sha256(st.get("frame_hash"))) else None
    has_any, ev_sha = False, None
    if "frame_path" in ev:
        if not ps.ne(ev["frame_path"]): return fail(f"invalid_checkpoint_frame_path:{cp}")
        try:
            kn = (set(frame_cache) if frame_cache else set()) | (set(frame_errors) if frame_errors else set())
            fp, ek = pio._lookup_frame_key(ev["frame_path"], base, kn, frame_refs=frame_refs)
        except (ValueError, OSError): return fail(f"invalid_checkpoint_frame_path:{cp}")
        if frame_errors is not None and ek in frame_errors:
            return fail(f"invalid_checkpoint_frame:{cp}:{frame_errors[ek]}")
        if frame_cache is not None and ek in frame_cache: ev_sha = frame_cache[ek].get("frame_sha256")
        else:
            try: ev_sha = pio.load_frame(fp).get("frame_sha256")
            except pio._LOAD_ERRS as exc: return fail(f"invalid_checkpoint_frame:{cp}:{exc}")
        if ev_sha is None: return fail(f"missing_checkpoint_frame:{cp}:{fp}")
        if step_map is not None:
            if not (st_sha or st_fh): return fail(f"checkpoint_frame_unbacked_by_step:{cp}:{step_v}")
            if (st_sha and st_sha != ev_sha) or (st_fh and st_fh != ev_sha):
                return fail(f"checkpoint_frame_mismatch_step:{cp}:{step_v}")
        has_any = True
    if "frame_hash" in ev:
        if not ps.is_sha256(ev["frame_hash"]): return fail(f"invalid_checkpoint_frame_hash:{cp}:{step_v}")
        ev_fl = ev["frame_hash"].strip().lower()
        if ev_sha is not None and ev_fl != ev_sha: return fail(f"checkpoint_hash_mismatch_step:{cp}:{step_v}")
        if step_map is not None:
            if not (st_fh or st_sha): return fail(f"checkpoint_hash_unbacked_by_step:{cp}:{step_v}")
            if (st_fh and st_fh != ev_fl) or (st_sha and st_sha != ev_fl):
                return fail(f"checkpoint_hash_mismatch_step:{cp}:{step_v}")
        has_any = True
    if "state_delta" in ev:
        if not isinstance(sd := ev["state_delta"], dict) or not sd:
            return fail(f"invalid_checkpoint_state_delta:{cp}:{step_v}")
        if step_map is not None:
            st_s, st_d = (st.get(k) if isinstance(st.get(k), dict) else {} for k in ("state", "state_delta"))
            st_m = {**{k: st[k] for k in ps.STEP_ALIAS_KEYS if k in st}, **st_s}
            if not (ps.delta_meaningful(sd, prev_s, st_m) and all(
                ps.step_delta_item_ok(k, v, st_m, st_d, prev_s) for k, v in sd.items())):
                return fail(f"checkpoint_state_mismatch_step:{cp}:{step_v}")
        elif not ps.delta_meaningful(sd, None): return fail(f"invalid_checkpoint_state_delta:{cp}:{step_v}")
        has_any = True
    if has_any and cp == "goal_reached" and step_map is not None and st is not None:
        if g_err := ps.check_goal_checkpoint(ev, st, goal_room, prev_room, prev_s): return fail(g_err)
    if step_map is not None or has_any: return has_any
    ev_v = ev.get("evidence")
    return ("evidence" in ev and bool(ev_v.strip() if isinstance(ev_v, str) else ev_v)) or ev.get("observed") is True
def evaluate_trajectory_checkpoints(events: list[dict[str, Any]], required_checkpoints: list[str], *,
    base_dir: Path | str | None = None, steps: list[dict[str, Any]] | None = None, goal_room: str | None = None,
    step_frame_shas: list[str | None] | None = None, start_room: str | None = None, frame_cache: Any = None,
    frame_errors: dict[str, str] | None = None, frame_refs: dict[str, Any] | None = None,
    potion_cycles: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    errors, base = [], (Path(base_dir).resolve() if base_dir is not None else None)
    step_map, ord_map, pr_map, pst_map, sha_map = None, {}, {}, {}, {}
    if steps is not None:
        step_map, prev_sid, eff = {}, None, ({"room": start_room.strip()} if ps.ne(start_room) else {})
        c_oi = ps._map_potion_cycles(steps, potion_cycles)
        for i, s in enumerate(steps):
            if not isinstance(s, dict): errors.append(f"invalid_step:{i}"); continue
            if not ps.is_int(raw_sid := (s["step"] if "step" in s else i)) or int(raw_sid) < 0:
                errors.append(f"invalid_step_id:{i}"); continue
            if prev_sid is not None and (sid := int(raw_sid)) <= prev_sid:
                errors.append(f"non_monotonic_step_id:{i}:{sid}<={prev_sid}"); continue
            prev_sid = sid = int(raw_sid); step_map[sid], ord_map[sid] = s, i; cyc = c_oi.get(i)
            cyc is not None and ps._seed_potion_step(eff, s, cyc, "before"); pe = dict(eff)
            pr_map[sid], pst_map[sid] = (eff["room"] if ps.ne(eff.get("room")) else None), (pe or None)
            if step_frame_shas is not None and i < len(step_frame_shas): sha_map[sid] = step_frame_shas[i]
            eff = ps.advance_eff_state(eff, s); cyc is not None and ps._seed_potion_step(eff, s, cyc, "after", pe)
    req = required_checkpoints
    if not isinstance(events, list): errors.append("invalid_events_list"); events = []
    if not (isinstance(req, list) and req and all(ps.ne(c) for c in req)):
        errors.append("invalid_required_checkpoints"); req = []
    matched, obs_seen, ooo, cur, p_step, p_ord = [], set(), [], 0, None, None
    for idx, ev in enumerate(events):
        if not isinstance(ev, dict): errors.append(f"invalid_event:{idx}"); continue
        if not ps.ne(cp := ev.get("checkpoint") or ev.get("name") or ev.get("id")): continue
        if not ps.is_int(sv := ev.get("step", idx)): errors.append(f"invalid_checkpoint_step:{cp}:{sv!r}"); continue
        sv_i = int(sv)
        obs = _eval_event_observable(ev, cp, sv_i, base, step_map, errors, goal_room=goal_room, prev_room=pr_map.get(
            sv_i), prev_s=pst_map.get(sv_i), known_st_sha=(sv_i in sha_map, sha_map.get(sv_i)), frame_cache=frame_cache,
            frame_errors=frame_errors, frame_refs=frame_refs)
        if obs: obs_seen.add(cp)
        if cur < len(req) and cp == req[cur]:
            c_ord = ord_map.get(sv_i) if step_map is not None else None
            if not obs: errors.append(f"unobservable_checkpoint:{cp}:event={idx}")
            elif (p_step is not None and sv_i <= p_step) or (None not in (p_ord, c_ord) and c_ord <= p_ord):
                ooo.append(cp); errors.append(f"non_increasing_checkpoint_step:{cp}:{sv}<={p_step}")
            else:
                matched.append({"checkpoint": cp, "event_index": idx, "step": sv_i})
                p_step, p_ord, cur = sv_i, c_ord, cur + 1
    missing = list(req[cur:])
    for cp in missing:
        if cp in obs_seen and cp not in ooo: ooo.append(cp)
        errors.append(f"{'out_of_order_checkpoint' if cp in obs_seen else 'missing_required_checkpoint'}:{cp}")
    return ps.resp(not missing and not errors and bool(req), errors, benchmark="UniGameBench", required_count=len(req),
        matched_count=len(matched), completion_ratio=round(len(matched) / len(req), 4) if req else 0.0,
        matched_checkpoints=matched, missing_checkpoints=missing, out_of_order=ooo)
def validate_graph(graph: Any, label: str, errors: list[str]) -> None:
    if not isinstance(graph, dict): errors.append(f"invalid_{label}:not_object"); return
    if "adjacency" in graph and "edges" in graph: errors.append(f"conflicting_{label}_keys:adjacency,edges")
    elif "adjacency" in graph and not ps.adj_ok(graph["adjacency"]): errors.append(f"invalid_{label}_adjacency")
    elif "edges" in graph:
        if not isinstance(ed := graph["edges"], list) or any(not isinstance(e, (list, tuple)) or len(e) != 2
                or not ps.ne(e[0]) or not ps.ne(e[1]) for e in ed): errors.append(f"invalid_{label}_edges")
    elif "adjacency" not in graph and not ps.adj_ok(
            {k: v for k, v in graph.items() if k not in ("start_room", "goal_room", "directed")}):
        errors.append(f"invalid_{label}_structure")
    errors.extend(f"invalid_{label}_{rk}" for rk in ("start_room", "goal_room") if rk in graph and not ps.ne(graph[rk]))
def check_pcg(graph: dict[str, Any], *, start_room: str | None = None, goal_room: str | None = None) -> dict[str, Any]:
    bad = lambda sr, gr, err: {"valid": False, "reachable": False, "start_room": sr, "goal_room": gr, "visited": [],
        "path": [], "defect_flags": ["pcg_connectivity_broken"], "errors": [err]}
    s_raw, g_raw = (start_room if start_room is not None else graph.get("start_room")), (
        goal_room if goal_room is not None else graph.get("goal_room"))
    for k, a in (("start_room", start_room), ("goal_room", goal_room)):
        if a is not None and k in graph and (not ps.ne(a) or not ps.ne(gv := graph[k]) or a.strip() != gv.strip()):
            return bad(s_raw, g_raw, f"pcg_conflicting_{k}:{a}!={gv}")
    start, goal, adj = (s_raw.strip() if ps.ne(s_raw) else None), (g_raw.strip() if ps.ne(g_raw) else None), {}
    if isinstance(graph.get("edges"), list) and not isinstance(graph.get("adjacency"), dict):
        for r in graph.get("rooms") or graph.get("nodes") or []: adj.setdefault(str(r), [])
        for u, v in ((str(e[0]), str(e[1])) for e in graph["edges"] if isinstance(e, (list, tuple)) and len(e) == 2):
            adj.setdefault(u, []).append(v); adj.setdefault(v, [])
            if not graph.get("directed"): adj[v].append(u)
    else:
        src_g = graph["adjacency"] if isinstance(graph.get("adjacency"), dict) else graph
        adj = {str(k): [str(n) for n in v] for k, v in src_g.items() if isinstance(v, list)}
    if not (ps.ne(start) and ps.ne(goal) and start in adj): return bad(start, goal, f"pcg_invalid_start:{start}:{goal}")
    visited, parent, q = {start}, {start: None}, deque([start])
    while q and (cur := q.popleft()) != goal:
        for nxt in adj.get(cur, []):
            if nxt not in visited: visited.add(nxt); parent[nxt] = cur; q.append(nxt)
    ok, path, nd = goal in visited, [], (goal if goal in visited else None)
    while nd is not None: path.append(nd); nd = parent.get(nd)
    return {"valid": ok, "reachable": ok, "start_room": start, "goal_room": goal, "visited": sorted(visited),
            "path": list(reversed(path)), "defect_flags": [] if ok else ["pcg_connectivity_broken"],
            "errors": [] if ok else [f"pcg_unreachable:start={start}:goal={goal}"]}
def check_economy(rates: dict[str, Any]) -> dict[str, Any]:
    core, sec = rates.get("core_loop_rpm"), rates.get("secondary_system_rpm")
    if not (ps.is_fin(core) and ps.is_fin(sec)) or float(core) < 0.0 or float(sec) < 0.0:
        return {"valid": False, "displaced": True, "core_loop_rpm": core, "secondary_system_rpm": sec, "ratio": None,
                "defect_flags": ["reward_displacement_detected"], "errors": [f"invalid_economy_rates:{core}:{sec}"]}
    cf, sf = float(core), float(sec); bad = sf > cf
    return {"valid": not bad, "displaced": bad, "core_loop_rpm": cf, "secondary_system_rpm": sf,
            "ratio": round(sf / cf, 4) if cf > 0 else None, "defect_flags": ["reward_displacement_detected"] * bad,
            "errors": [f"reward_displacement:secondary_rpm={sf}>core_rpm={cf}"] if bad else []}
_SIM_OPT_KEYS = ("require_goal", "required_checkpoints", "max_stall_steps", "dt_seconds", "max_repro_seconds",
    "frame_change_threshold", "min_repeat_streak", "max_landmark_drift", "min_similarity")
def validate_scenario(sc: Any, base_dir: Path | str | None = None, *,
    preloaded_step_frames: list[dict[str, Any] | None] | None = None) -> list[str]:
    if not isinstance(sc, dict): return ["scenario_not_object"]
    has_sim, has_st = "simulation" in sc, ("steps" in sc or "action_tape" in sc)
    mr_err = ps.effective_repro_limit(sc["max_repro_seconds"])[1] if "max_repro_seconds" in sc else None
    errs = [m for bad, m in (*[(not ps.ne(sc.get(k)), f"missing_{k}") for k in ("scenario_id", "objective")],
        (not has_sim and not has_st, "missing_simulation_or_steps"),
        ("steps" in sc and "action_tape" in sc, "conflicting_static_tape_keys:steps,action_tape"),
        (not has_sim and "actions" in sc and has_st, "conflicting_static_tape_keys:actions"),
        ("room_graph" in sc and "world_graph" in sc, "conflicting_graph_keys:room_graph,world_graph"),
        ("economy" in sc and "economy_rates" in sc, "conflicting_economy_keys:economy,economy_rates"),
        ("health_potion_cycle" in sc and "health_potion_cycles" in sc, "conflicting_health_potion_keys"),
        ("trajectory_checkpoints" in sc and "trajectory_events" in sc,
         "conflicting_trajectory_keys:trajectory_checkpoints,trajectory_events"),
        ("dt_seconds" in sc and not ps.is_pos_dt(sc["dt_seconds"]), f"invalid_dt_seconds:{sc.get('dt_seconds')!r}"),
        (mr_err is not None, mr_err or ""), ("roi" in sc and ps.parse_roi_vals(sc["roi"]) is None, "invalid_roi"),
        *[(k in sc and not isinstance(sc[k], dict), f"invalid_{k}:expected_object")
          for k in ("revisit_trace", "economy", "economy_rates", "stage_results")],
        *[(k in sc and not isinstance(sc[k], list), f"invalid_{k}")
          for k in ("trajectory_events", "trajectory_checkpoints")],
        ("stall_steps" in sc and (not ps.is_int(sc["stall_steps"])
          or not (0 <= int(sc["stall_steps"]) <= ps.MAX_INT_QUANTITY)), "invalid_stall_steps"),
        *[(k in sc and type(sc[k]) is not bool, f"invalid_{k}") for k in ("goal_reached", "require_goal")],
        *[(k in sc and not ps.ne(sc[k]), f"invalid_{k}") for k in ("start_room", "goal_room")]) if bad]
    errs.extend(ps.validate_oracle_opts(sc))
    if "now_utc" in sc and sc["now_utc"] is not None:
        try: ps.utc_window(sc["now_utc"])
        except ValueError: errs.append("invalid_now_utc")
    if has_sim:
        if cf := [k for k in ps.STATIC_CONFLICT_KEYS if k in sc]:
            errs.append(f"conflicting_simulation_and_static_inputs:{','.join(cf)}")
        if isinstance(sim := sc.get("simulation"), dict):
            errs.extend(f"conflicting_simulation_{k}" for k in _SIM_OPT_KEYS
                if k in sc and k in sim and not ps._alias_eq(sc[k], sim[k]))
            if isinstance(init := sim.get("initial_state"), dict):
                errs.extend(f"conflicting_simulation_{rk}" for rk in ("goal_room", "start_room")
                    if rk in sc and (not ps.ne(sc[rk]) or (ps.ne(init.get(rk)) and sc[rk].strip() != init[rk].strip())))
        errs.extend(ps.validate_sim_spec(sc["simulation"]))
    elif has_st and not ("steps" in sc and "action_tape" in sc):
        base = (Path(base_dir).resolve() if base_dir is not None
                else (Path(sc["base_dir"]).resolve() if ps.ne(sc.get("base_dir")) else None))
        pcs = None if ("health_potion_cycle" in sc and "health_potion_cycles" in sc) else (
            [sc["health_potion_cycle"]] if isinstance(sc.get("health_potion_cycle"), dict) else (
            sc["health_potion_cycles"] if isinstance(sc.get("health_potion_cycles"), list) else None))
        ps.validate_steps_list(sc["steps"] if "steps" in sc else sc["action_tape"], errs, base=base,
                               preloaded_frames=preloaded_step_frames, potion_cycles=pcs)
    if "health_potion_cycle" in sc: ps.validate_potion_cycle(sc["health_potion_cycle"], "health_potion_cycle", errs)
    if "health_potion_cycles" in sc:
        if not isinstance(hc := sc["health_potion_cycles"], list) or not hc or not all(isinstance(c, dict) for c in hc):
            errs.append("invalid_health_potion_cycles")
        else: [ps.validate_potion_cycle(c, f"health_potion_cycles_{i}", errs) for i, c in enumerate(hc)]
    if isinstance(sr := sc.get("stage_results"), dict):
        errs.extend(f"invalid_stage_score:{k}:{r!r}" for k, v in sr.items() for r in (
            v.get("score") if isinstance(v, dict) else v,) if not ps.is_fin(r) or not (0.0 <= float(r) <= 1.0))
    for gk in (k for k in ("room_graph", "world_graph") if k in sc):
        validate_graph(sc[gk], gk, errs)
        if isinstance(g := sc[gk], dict):
            errs.extend(f"conflicting_{gk}_{rk}" for rk in ("start_room", "goal_room")
                if rk in sc and rk in g and ps.ne(sc[rk]) and ps.ne(g[rk]) and sc[rk].strip() != g[rk].strip())
    return errs
def _mk_sc(sid: str, obj: str, root: Path, ms: int, fp: str, rg: bool, hp: float, acts: list[str], **ex: Any) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    return {"scenario_id": sid, "objective": obj, "scope": f"playtest/{sid}", "base_dir": str(root),
            "max_stall_steps": ms, "simulation": {"fault_profile": fp, "dt_seconds": 1.0, "max_repro_seconds": 10.0,
            "require_goal": rg, "initial_state": ps.default_initial_state(hp=hp, max_hp=100.0, potions=3),
            "actions": list(acts)}, **ex}
def build_clean_baseline_scenario(work_dir: Path) -> dict[str, Any]:
    return _mk_sc("clean_baseline", "complete_potion_cycle_and_reach_goal_vault", Path(work_dir).resolve()
        / "clean_baseline", 4, "none", True, 45.0, ["explore", "use_potion", "save_game", "reload_game", "open_chest",
        "loot_boss", "buy_auction", "move:region_b", "move:region_a", "move:region_b", "move:goal_vault"],
        stage_results={"greyboxing": 0.94, "asset_creation": 0.91, "integration": 0.93, "playtesting": 0.96},
        required_checkpoints=["potion_verified", "save_reloaded", "chest_opened", "goal_reached"])
def build_fault_scenario(fault_name: str, work_dir: Path) -> dict[str, Any]:
    if fault_name not in INJECTED_FAULTS: raise ValueError(f"unknown_fault:{fault_name}")
    ms, acts = FAULT_ACTION_TAPES[fault_name]; rt = Path(work_dir).resolve() / f"fault_{fault_name}"
    return _mk_sc(f"fault_{fault_name}", f"detect_and_minimize_{fault_name}", rt, ms, fault_name, False, 40.0, acts)
def _validate_postmortem_regressions(per_fault: dict[str, dict[str, Any]], errors: list[str],
    catalog_path: Path | str | None = None) -> tuple[bool, list[dict[str, Any]]]:
    try: raw_regs = postmortem_registry.emit_regressions(postmortem_registry.DEFAULT_CATALOG if catalog_path is None
        else Path(catalog_path))
    except (OSError, ValueError, TypeError) as exc:
        errors.append(f"postmortem_catalog_invalid:{getattr(exc, 'errors', None) or exc}"); return False, []
    if isinstance(raw_regs, dict) and (raw_regs.get("verdict") != "PASS" or raw_regs.get("valid") is False):
        errors.append(f"postmortem_emit_verdict_failed:{raw_regs.get('errors')}"); return False, []
    if not isinstance(regs := raw_regs.get("scenarios") if isinstance(raw_regs, dict) else raw_regs, list) or not regs:
        errors.append("postmortem_emit_empty_or_invalid"); return False, []
    by_sid: dict[str, dict[str, Any]] = {}; linked: list[dict[str, Any]] = []
    for idx, row in enumerate(regs):
        if not isinstance(row, dict) or not ps.ne(row.get("scenario_id")):
            errors.append(f"invalid_postmortem_regression_row:{idx}"); continue
        sid = str(row["scenario_id"]); by_sid[sid] = row
        errors.extend([*(f"invalid_postmortem_field:{sid}:{rk}" for rk in ("source_case_id", "cause_classification",
            "epistemic_boundary", "injected_fault") if not ps.ne(row.get(rk))), *(f"invalid_postmortem_{t}:{sid}" for
            fk, t in (("oracle_assertions", "oracles"), ("target_roles", "roles")) if not isinstance(row.get(fk), list)
            or not row[fk])])
    for pm_sid, faults_t in POSTMORTEM_FAULT_LINKS.items():
        if pm_sid not in by_sid: errors.append(f"missing_postmortem_regression:{pm_sid}"); continue
        r, cc = by_sid[pm_sid], by_sid[pm_sid].get("cause_classification")
        if pm_sid == "pm_concord_early_uptake_and_retention_gate" and cc != "commercial_outcome_only":
            errors.append(f"concord_classification_violation:{cc}")
        if unc := [f for f in faults_t if not (isinstance(per_fault.get(f), dict) and per_fault[f].get("caught"))]:
            errors.append(f"postmortem_linked_fault_uncaught:{pm_sid}:{unc}")
        linked.append({"scenario_id": pm_sid, "source_case_id": r.get("source_case_id"),
                       "cause_classification": cc, "linked_faults": list(faults_t)})
    return len(linked) == len(POSTMORTEM_FAULT_LINKS) and not any(
        e.startswith(("postmortem_", "invalid_postmortem_", "missing_postmortem_", "concord_")) for e in errors), linked
def _run_suite_in_dir(root: Path, *, catalog_path: Path | str | None = None) -> dict[str, Any]:
    from scripts import closed_loop_playtester as clp
    errors, mem_store, per_fault, caught = [], root / "memory_store.json", {}, 0
    cur_sha, stale_sha, build_id, now_utc = "a1b2c3d", "deadbee", "suite-v1", "2026-12-27T12:00:00Z"
    r_kw = {"memory_store": mem_store, "commit_sha": cur_sha, "build_id": build_id, "now_utc": now_utc}
    base_res = clp.run_closed_loop_cycle(build_clean_baseline_scenario(root), **r_kw)
    base_ok = (base_res.get("valid") is True and base_res.get("defect_flags") == [] and all(isinstance(base_res.get(k),
        dict) and base_res[k].get("valid") is True for k in ("four_stage_score", "trajectory_check")))
    if not base_ok: errors.append(f"clean_baseline_failed:{base_res.get('defect_flags')}:{base_res.get('errors')}")
    for fault in INJECTED_FAULTS:
        f_res = clp.run_closed_loop_cycle(build_fault_scenario(fault, root), **r_kw)
        exp, obs, mi = list(EXPECTED_FAULT_FLAGS[fault]), list(f_res.get("defect_flags") or []), f_res.get(
            "tape_minimization") or {}
        on, mn = int(mi.get("original_len", 0)), int(mi.get("minimized_len", 0))
        md, xd = float(mi.get("minimized_duration_seconds", 999.0)), float(mi.get("max_repro_seconds", 10.0))
        mem_ok = isinstance(f_res.get("memory_receipt"), dict) and f_res["memory_receipt"].get("valid") is True
        ok = (f_res.get("valid") is False and set(obs) == set(exp) and 0 < mn < on and md <= xd
              and mi.get("retest_reproduced") is True and mem_ok)
        if ok: caught += 1
        else: errors.append(f"fault_check_failed:{fault}:exp={exp}:obs={obs}:min={mn}/{on}:dur={md}")
        per_fault[fault] = {"caught": ok, "expected_flags": exp, "observed_flags": obs, "original_len": on,
            "minimized_len": mn, "reduction_ratio": mi.get("reduction_ratio", 0.0), "memory_recorded": mem_ok,
            "minimized_duration_seconds": md, "max_repro_seconds": xd, "retest_reproduced": bool(
            mi.get("retest_reproduced")), "minimized_actions": list(mi.get("minimized_actions") or [])}
    exp_n, q = 1 + len(INJECTED_FAULTS), agent_memory.query_entries
    q_cur, q_st = q(mem_store, commit_sha=cur_sha, now_utc=now_utc), q(mem_store, commit_sha=stale_sha, now_utc=now_utc)
    c_m, s_m = q_cur.get("matched_count"), q_st.get("matched_count")
    s_ex, aud = q_st.get("excluded_counts", {}).get("stale_sha"), agent_memory.audit_store(
        mem_store, current_commit_sha=cur_sha, now_utc=now_utc, strict=True)
    mem_all = (q_cur.get("valid") is True and c_m == exp_n and q_st.get("valid") is True
               and s_m == 0 and s_ex == exp_n and aud.get("valid") is True)
    if not mem_all: errors.append(f"memory_verification_failed:cur={c_m}:stale={s_m}:aud={aud.get('errors')}")
    pm_ok, linked = _validate_postmortem_regressions(per_fault, errors, catalog_path=catalog_path)
    return ps.resp(base_ok and caught == len(INJECTED_FAULTS) and mem_all and pm_ok and not errors, errors,
        baseline_passed=base_ok, faults_detected=f"{caught}/{len(INJECTED_FAULTS)}", faults_detected_count=caught,
        faults_total=len(INJECTED_FAULTS), per_fault=per_fault, memory_receipts_verified=mem_all,
        postmortem_scenarios_linked=linked, postmortem_verified=pm_ok, memory_summary={"current_sha_matched": c_m,
            "stale_sha_matched": s_m, "stale_sha_excluded": s_ex, "audit_valid": aud.get("valid")})
def run_fault_injection_suite(work_dir: Path | None = None, *, catalog_path: Path | str | None = None) -> Any:
    if work_dir is not None:
        (t := Path(work_dir).resolve()).mkdir(parents=True, exist_ok=True)
        return _run_suite_in_dir(t, catalog_path=catalog_path)
    with tempfile.TemporaryDirectory(prefix="astra-playtest-suite-") as tmp:
        return _run_suite_in_dir(Path(tmp).resolve(), catalog_path=catalog_path)
