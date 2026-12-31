from __future__ import annotations
import copy, io, json, os, shutil, subprocess, sys, unittest; from pathlib import Path; from unittest import mock
from contextlib import redirect_stderr as rerr, redirect_stdout as rout; from tempfile import TemporaryDirectory
if (d := str(REPO_DIR := Path(__file__).resolve().parents[1])) not in sys.path: sys.path.insert(0, d)
from scripts import (agent_memory as am, closed_loop_playtester as clp, gameplay_benchmark_ext as gbe,
    gameplay_perception as gp, playtest_sim as ps, postmortem_registry as pmr)
RUN, CHK, RF, DC = clp.run_closed_loop_cycle, clp.verify_health_potion_cycle, gbe.render_hud_frame, copy.deepcopy
BF, BC, DIS, SHA = gbe.build_fault_scenario, gbe.build_clean_baseline_scenario, ps.default_initial_state, ps.file_sha256
T, _f, _e, _er, _v, _ha = (lambda s: f"2026-12-27T12:{s}Z"), (lambda r: r["defect_flags"]), (lambda r: r[
    "evidence_sha256"]), (lambda r: r["errors"]), (lambda r: r["valid"]), (lambda r: r["health_potion_audit"])
_ded, _has, R, H, TS0, SV, HEM = (lambda r: r[MR].get("deduplicated")), (lambda r, t: any(t in e for e in _er(r))), (
    lambda r: {"room": r}), (lambda v: {"hp": v}), T("00:00"), {"saved": True}, "hp_exceeds_max_hp"
(PM, FH, DT, SHVM, SRPL, PC, SS, PSBC, SNP, HPCS, CS, IVP, GNR, HPC, TCF, RDC, MSS, MN, AH, USP, CSD, SHB, FSB, GV, GR,
 CO, UP, SG, RG, PSM, MHPC, RDD, MHP, EX, RA, OC, TD, RD, MR, TM, RS, MS, MA, FP, SIM, RR, MDS, SAP, TE, RCP, CF, CFS,
 ISS, PSSM, PRSM, RV, SR, SHP, SMH, SP, RFP, ACT, POS, GRM, SRM, RQG, POT, REL, IES) = (
    "progress_made frame_hash dt_seconds stale_hud_visual_mismatch save_reload_progression_lost passed_count save_step "
    "potion_saved_before_consumption softlock_no_progress health_potion_cycles consumed_step insufficient_verified_"
    "progress goal_not_reached health_potion_cycle trajectory_checkpoint_failed replay_dependency_changed max_stall_"
    "steps minimizable action_history_overrides_vision unsubstantiated_step_progress conflicting_step_state_and_delta "
    "stale_hud_health_bar four_stage_benchmark_failed goal_vault goal_reached chest_opened use_potion save_game reload_"
    "game potion_step_mismatch missing_health_potion_cycle reward_displacement_detected max_hp explore region_a open_"
    "chest take_damage reward_displacement memory_receipt tape_minimization replay_scenario minimized_steps minimized_"
    "actions frame_path simulation retest_reproduced minimized_duration_seconds saved_after_potion trajectory_events "
    "required_checkpoints conflicting_ conflicting_simulation_ invalid_step_state_field:0: potion_save_step_mismatch:0 "
    "potion_reload_step_mismatch:0 revisit_trace stage_results saved_hp saved_max_hp saved_potions reloaded_frame_path "
    "actions position goal_room start_room require_goal potions reloaded invalid_effective_step_state:").split()
def _in(cm, fn):
    with cm: return fn()
MV, RL, RM, _rcli, _sc, _ss, _rs, _rm, _hs, _cpb, _w, _j, _ec = (f"move:{GV}", {REL: True}, lambda s, m, t=TS0: RUN(s,
    memory_store=m, now_utc=t), lambda *a: _exec_cli(["run-scenario", "--scenario", *map(str, a)]), lambda i, **k: {
    "scenario_id": i, "objective": "o", **k}, lambda i, s, **k: _sc(i, steps=s, **k), lambda i, s, **k: RUN(_ss(i, s, **
    k)), lambda i, m, **k: RUN(_sc(i, simulation=m, **k)), lambda h, p, m=None, **e: {"hp": h, POT: p, **({MHP: m} if m
    is not None else {}), **e}, lambda d, s: d.write_bytes(s.read_bytes()), lambda p, s: p.write_text(s, "utf-8"),
    lambda p, d: p.write_text(json.dumps(d), "utf-8"), lambda a, b: {"core_loop_rpm": a, "secondary_system_rpm": b})
_sim, _po, _pv, _ev, _tc, JL, _evp = ((lambda a, fp="none", st=None, **kw: {"fault_profile": fp, "initial_state": st or
    DIS(), ACT: a, **kw}), (lambda o, n, f, cb: mock.patch.object(o, n, side_effect=lambda *a, **kw: (f(*a, **kw), cb())
    [0])), (lambda cb: _po(gbe, "validate_scenario", gbe.validate_scenario, cb)), (lambda c, s, f=None, sd=None, fh=None
    , **kw: {"checkpoint": c, "step": s, **({FP: str(f)} if f else {}), **{k: v for k, v in (("state_delta", sd), (FH,
    fh)) if v is not None}, **kw}), (lambda i, c, s, e=None, **k: _sc(i, required_checkpoints=c, steps=s, **({} if e is
    None else {TE: e}), **k)), json.loads, lambda r: Path(r[MR]["entry"]["evidence_path"]).read_text("utf-8"))
def _exec_cli(argv: list[str]) -> tuple[int, str, str]:
    with rout(out := io.StringIO()), rerr(err := io.StringIO()): return clp.main(argv), out.getvalue(), err.getvalue()
def _s(i, a, p=1, f=None, st=None, sd=None, pos=None, fh=None, dt=None, **kw) -> dict: return {"step": i, "action": a,
    PM: bool(p), **({FP: str(f)} if f is not None else {}), **{k: v for k, v in (("state", st), ("state_delta", sd), (
    POS, pos), (FH, fh), (DT, dt)) if v is not None}, **kw}
class ClosedLoopPlaytesterTests(unittest.TestCase):
    def setUp(self) -> None: h = TemporaryDirectory(prefix="ac"); self.addCleanup(h.cleanup); self.work = Path(h.name)
    def _rf(self, nm: str, ratio: float, **kw) -> Path: return RF(self.work / nm, ratio, **kw)
    def _potion_fixture(self): return (_hs(45, 3, 100), _hs(90, 2, 100, feedback_events=["potion_drink_animation",
        "heal_sfx"]), _hs(90, 2, 100, save_reload_executed=True, saved_after_potion=True), *(self._rf(f"hp_{n}.ppm", n /
        100) for n in (45, 90)))
    def _cli_min(self, nm: str, doc: dict, target: str | None = None, now: str | None = None): _j(p := self.work / nm,
        doc); c, o, e = _exec_cli(["minimize-tape", "--trace", str(p), *(["--target-defect", target] if target else []),
        *(["--now", now] if now is not None else [])]); return c, JL(o), e
    def test_detects_action_history_overrides_vision(self) -> None:
        r = RUN(BF(AH, self.work)); mi = r[TM]; self.assertEqual((_v(r), r["verdict"], AH in _f(r), r["stale_vision_"
    "audit"]["stale_vision_detected"], mi["skipped"], mi[RR], mi["minimized_len"] < mi["original_len"], mi[MDS] <= 10,
    all(Path(s[FP]).is_file() for s in mi[MS])), (0, "FAIL", 1, 1, 0, 1, 1, 1, 1))
    def test_p401_p411_p432_modes_progress_goal_order_and_exclusive_tapes(self) -> None:
        ok, w, mem, rf, mv2 = self.assertTrue, self.work, self.work / "p401.json", self._rf, ["move:region_b", MV]
        fp, f90, bsim, gsim = str(rf("o.ppm", .5)), str(rf("o90.ppm", .9)), BC(w / "mix")[SIM], _sim(mv2, **{RQG: True})
        h_, k, d2, vs = (lambda x, m: {"hp": x, MHP: m}), (lambda a=None, d=None, i=0: _s(i, EX, st=a, sd=d)), ((-56, 0)
    , (-20, 0), (0, -20), (0, 20), (20, 0), (0, 56)), (lambda st: (e := [], ps.validate_steps_list(st, e), not e)[2])
        ok(all(not _v(r := RM(_sc(f"m_{x}", simulation=DC(bsim), **{x: v}), mem)) and r.get(MR) is None and _has(r,
    f"{CFS}and_static") for x, v in (("steps", [_s(0, EX, 1, fp)]), (ACT, ["idle"]), (RV, {"visits": []}), ("trajectory"
    "_checkpoints", [_ev(GR, 0, fp)]), ("world_graph", {"a": ["b"]}), (HPC, {"before": {}, "after": {}, REL: {}}), (
    "economy", _ec(100, 50)))) and all((rg := _rm("gs", DC(gsim), **kw)) and ((_v(rg) and not _er(rg)) if err is None
    else (_f(rg) == ["invalid_scenario"] and err in _er(rg))) for kw, err in (({}, None), ({GRM: GV, SRM: RA}, None), ({
    GRM: RA}, f"{CFS}{GRM}"), ({SRM: GV}, f"{CFS}{SRM}"))) and all(_v(_rm("eo", _sim(mv2, **{x: v1}), **{x: v1})) and
    f"{CFS}{x}" in _er(_rm("co", _sim(mv2, **{x: v1}), **{x: v2})) for x, v1, v2 in ((MSS, 4, 5), (DT, 1., 2.), ("max_"
    "repro_seconds", 5., 10.), (RCP, [GR], [CO]), ("frame_change_threshold", .05, .1), ("min_repeat_streak", 3, 4), (
    "max_landmark_drift", .1, .2), ("min_similarity", .88, .95), (MSS, 999999, 1000000))) and all(not _v(rb := _rs("br",
    bs_r := [_s(0, EX, st=R(br)), _s(1, "move:b", st=R("b"))], start_room="b", goal_room="b", require_goal=True)) and
    f"{ISS}room" in _er(rb) and ps.observed_goal_reached(bs_r, "b", "b") == (False, "b") for br in (None, "", 0, False))
    and all(f"{ISS}{x}" in _er(_rs("bs", [k(st_b)])) for st_b, x in (({GR: 0}, GR), ({GR: "false"}, GR), ({"saved": 1},
    "saved"), ({REL: "no"}, REL), (H(-1), "hp"), ({MHP: 0}, MHP), ({POT: -1}, POT))) and f"{CF}step_field_aliases:0:hp"
    in _er(_rs("ei", [_s(0, EX, hp=999999, st=H(1000000))])) and all(f"{IES}1:{tk}" in _er(_rs("ef", [k(_hs(45, 3, 100))
    , k(d=d, i=1)])) for d, tk in (({POT: -4}, POT), ({POT: 10**6}, POT), (H(-50), "hp"), ({MHP: -100}, MHP), (H(80),
    HEM))) and all((_v(r_b) == ex if isinstance(ex, bool) else (not _v(r_b) and f"{IES}1:{ex}" in _er(r_b))) for b, m6
    in ((2**53, 10**6),) for sts, ex in (*[([k(d={POT: a}), k(d={POT: c}, i=1)], bool(e)) for a, c, e in ((-m6, -1, 0),
    (-1, -m6, 0), (m6, 1, 0), (1 - m6, -1, 1), (1, -2, 1), (1, -m6, 1))], ([k(d={POT: 0, "xp": 1}), k(d={POT: -1}, i=1)]
    , True), *[([k({POT: a}, {POT: c})], bool(e)) for a, c, e in ((100, 101, 0), (1, -m6, 0), (100, 99, 1))], ([k(h_(b +
    1, b))], False), *[([k(h_(b, b)), k(d={"hp": d, "xp": 1}, i=1)], True if d == 0 else HEM) for d in (0, 1, 1., .5)],
    *[([k(h_(90, 100), h_(a, c))], bool(e)) for a, c, e in ((-20, 0, 0), (10, 50, 0), (-10, 0, 1))], ([k(h_(.1, .3)), k(
    d=H(.2), i=1)], True), ([k(h_(.3, 1.)), k(d=H(-.1), i=1), k(d=H(-.2), i=2)], True), *[([k({MHP: 100}), k(d=H(v), i=1
    )], True if abs(v) <= 100 else (HEM if v > 0 else "hp")) for v in (100, 101, -100, -101, 100.5)], *[([k(d={q: v}), k
    ({q: 9}, {q: -1}, 1)], True if v < (10 if q == MHP else 11) else q) for q in ("hp", MHP, POT) for v in (9, 10, 11)],
    *[([k(d=H(v)), k(h_(46, 101), h_(1, 1), 1)], v == -55) for v in (-55, -55.1, -56)], *[([k(d={"hp": 30, POT: 2}), k(d
    ={"hp": -30, POT: -1}, i=1), k(d={MHP: 10}, i=2), k(h_(eh, 61), h_(1, 1), 3)], eh == 21) for eh in (21, 22)], ([k(d=
    H(-56)), k({"hp": 45, "xp": 1}, {"hp": 0, "xp": 1}, 1), k({MHP: 100, "xp": 2}, {MHP: 0, "xp": 1}, 2)], False)) for
    r_b in (_rs("b11", sts),)) and all(len({all(y > 0 and 0 <= x <= y for x, y in ((h - c[0], m - c[1]), (h - c[0] - a[0
    ], m - c[1] - a[1]))), *(vs([k(d=sd_(a, z)), k(d=sd_(c, z), i=1), k(h_(h + 1, m + 1), h_(1, 1), 2)]) for z in (0, 1)
    )}) == 1 for sd_ in (lambda d, ex: h_(*d) if ex else {x: y for x, y in (("hp", d[0]), (MHP, d[1])) if y},) for a in
    d2 for c in d2 for h, m in ((45, 100), (20, 50), (30, 80), (50, 100), (10, 30), (60, 100)))); isim, ifp, Q, ID = (
    _sc("io", **{MSS: 4, SIM: _sim(["idle"])}), w / "i.json", {RQG: True}, "idle"); _j(ifp, isim); r_is, (c_ic, o_ic, _
    ) = RM(isim, mem), _rcli(ifp); ig = DIS(); ig["room"] = ig[SRM] = GV; ig["room_graph"][GV] = [GV, "b"]
        rsg, rsl, r_rt, r_rc = (_rm("sg", _sim([ID], st=ig, **Q)), _rm("sl", _sim([MV], st=ig, **Q), **{RCP: [GR]}), *(
    _rm("rt", _sim([EX], **k_), **Q) for k_ in ({}, {RQG: False}))); ok((self._cli_min("ma", {SIM: bsim, ACT: [ID]})[0],
    _v(r_is), _f(r_is), r_is[MR]["entry"]["verified_outcome"], c_ic, JL(o_ic)["verdict"], _f(_rs("si", [_s(0, ID, 0, st=
    R(RA))]))) == (1, 0, [IVP], "fail", 1, "FAIL", [IVP]) and not _v(rsg) and GNR in _f(rsg) and SNP not in _f(rsg) and
    not _v(rsl) and GNR in _f(rsl) and f"missing_required_checkpoint:{GR}" in _er(rsl) and not _v(r_rt) and GNR in _f(
    r_rt) and f"{CFS}{RQG}" in _er(r_rc) and "invalid_step_field:0:saved" in _er(_rs("rs", [_s(0, SG, saved="no")])) and
    all("unverified_goal_reached_claim" in _er(_rs(sid, sts, **{GRM: "b", **kw})) for sid, sts, kw in (("gc", [_s(0,
    "move:c", st={"room": "c", GR: True})], {}), ("pg", [_s(0, "move:c", st={"room": "c", GR: True}), _s(1, "move:b", st
    =R("b"))], {SRM: "a"}))) and _v(_rs("ab", [_s(0, "move:b", st={"room": "b", GR: True})], **{SRM: "a", GRM: "b", RQG:
    True}))); s0, CSM, CG, rg_ok, wg_bad = (_s(0, ID, 0, st=H(50)), "checkpoint_state_mismatch_step", "checkpoint_goal_"
    , {"a": ["b"], "b": []}, {"a": [], "b": []}); st1, m0, rh = [k(H(60))], (lambda st=None, **k_: _s(0, MV, 1, f90, st,
    **k_)), lambda r, v: {"room": r, "hp": v}; gr, cp, e0, ex1, gsc, mv_st, s1, s1ab = ((lambda t, **kw: _tc("g", [GR],
    [_s(0, EX, 1, fp, t)], [_ev(GR, 0, fp)], **kw)), (lambda t, f=None, sd=None, fh=None: _tc("c", ["c"], [t], [_ev("c",
    0, f, sd, fh)])), (lambda a=EX, **kw: _ss("e", [_s(0, a, **kw)])), (lambda sd, t=None: _ss("d", [s0, k(t or H(50),
    sd, 1)])), (lambda s, n, **kw: _tc("g", [GR], s, [_ev(GR, n, f90)], **{GRM: GV, **kw})), (lambda **kw: [_s(0, EX, 1,
    fp, rh("a", 50)), _s(1, MV, 1, f90, H(60), rh(GV, 10), **kw)]), (lambda **kw: _ss("x", st1, **kw)), (lambda **kw:
    _ss("x", st1, **{SRM: "a", GRM: "b", **kw}))); r_sv, r_sa = (RUN(gsc([m0(room=GV)], 0, **{SRM: s})) for s in (GV,
    "a")); in_ok, in_sp = (RUN(_tc("i", [CO], [{"action": ID, PM: False, FP: fp}, {"action": OC, PM: True, "checkpoint":
    CO, FP: f90}])), RUN(_tc("i", [CO], [_s(5, ID, 0, fp), _s(9, OC, 1, f90, checkpoint=CO)]))); ok(_v(_rs("okH", [s0, k
    (H(60), H(10), 1)])) and _v(r_sa) and _v(in_ok) and _v(RUN(gsc([m0(R(GV))], 0))) and _v(RUN(gsc(mv_st(room=GV), 1)))
    and _e(r_sv) != _e(r_sa) and f"{CG}no_transition:{GR}" in _er(r_sv) and _v(in_sp) and in_sp["trajectory_check"][
    "matched_checkpoints"][0]["step"] == 9 and _v(RUN(s1(**{GR: True}))) and _v(RUN(s1ab(room_graph=rg_ok))) and _v(_rs(
    "ug", [k({GR: True})], **{GR: True})) and not _v(cp_cf := clp.evaluate_trajectory_checkpoints([_ev("g", 0, sd=R(GV))
    ], ["g"], steps=[k(R(RA), R(GV))])) and f"{CSM}:g:0" in _er(cp_cf) and all(not _v(r := RUN(sc)) and _has(r, tok) for
    sc, tok in (*[(ex1(v), t) for v, t in ((H(0), USP), (H(1e-7), USP), (H([0]), CSD), (H({"delta": 0}), CSD), (H(10),
    CSD), (None, USP), ({"extra": [1]}, USP))], (e0(st={}), "missing_step_obs"), (e0(sd=H(0)), USP), (e0(st=R(RA), sd=R(
    GV)), CSD), *[(e0(a, **kw), "unsubstantiated_idle") for a, kw in ((ID, {"st": H(50)}), ("wait", {"sd": H(0)}))], (gr
    (R(RA), **{GRM: GV}), "goal_room_mismatch"), (gr(H(80), **{GRM: GV}), "goal_unobserved_room"), (gr(H(80)), "goal_un"
    "verified"), (gsc(mv_st(room="a"), 1), f"{CF}step_field_aliases:1:room"), (gsc([k(rh(RA, 50)), _s(1, MV, 1, f90, H(
    60), rh(RA, 10))], 1), "goal_room_mismatch"), (gsc([m0({"room": GV, GR: False})], 0), f"{CG}explicitly_false:{GR}"),
    (gsc([m0(H(60))], 0), f"{CG}unobserved"), (gsc([_s(0, ID, 0, st=rh(GV, 50)), k(H(55), i=1), _s(2, MV, 1, f90, rh(GV,
    60))], 2), f"{CG}no_transition"), (_ss("clm", [k(R(RA))], **{GRM: GV, GR: True, RQG: True}), "unverified_goal_reach"
    "ed_claim"), (_ss("ub", [k({GR: False})], **{GR: True}), f"{CF}goal_reached_claim"), (_tc("inb", [CO], [{"action":
    EX, PM: True, FP: fp, "state": {"chest_01": "closed"}}, {"action": OC, PM: False, "checkpoint": CO, FP: fp, "state":
    {"chest_01": "closed"}}]), f"checkpoint_step_no_progress:{CO}:1"), (s1ab(world_graph=wg_bad), "pcg_unreachable"), (
    s1ab(room_graph=rg_ok, world_graph=wg_bad), f"{CF}graph_keys"), (s1(economy=_ec(5, 1), economy_rates=_ec(5, 9)),
    f"{CF}economy_keys"), (s1(trajectory_checkpoints=[], trajectory_events=[]), f"{CF}trajectory_keys"), (s1(room_graph=
    {"adjacency": rg_ok, "edges": [["a", "b"]]}), f"{CF}room_graph_keys"), (s1(start_room="a", room_graph={SRM: "z",
    "adjacency": rg_ok}), f"{CF}room_graph_start"), (cp(_s(0, ID, 0, fp), fp), "step_no_progress"), (cp(k(H(50)), fp),
    "unbacked_by_step"), (cp(_s(0, EX, 1, fp), fp, fh="b" * 64), "checkpoint_hash_mism"), (cp(_s(0, EX, 1, fp, H(50)),
    fp, H(99)), CSM), (cp(k(H(0)), sd=H(0)), CSM), (cp(_s(0, EX, 1, fp), fh="f"), "invalid_checkpoint_frame_hash"), (cp(
    _s(0, EX, fh="f"), fh="f"), "invalid_step_frame_hash"), (_sc("ig", **{SIM: _sim([EX], st={**DIS(), "world_graph":
    rg_ok})}), f"{CF}initial_graph_keys"))) and all(_v(RUN(_tc(f"o{i}", [CO, "b"] if o else ["b", CO], [_s(i[0], OC, 1,
    fp), _s(i[1], "loot_boss", st=H(7))], [_ev(CO, i[0], fp), _ev("b", i[1], sd=H(7))]))) == bool(o) for i, o in (((0, 1
    ), 0), ((1, 0), 0), ((0, 0), 0), ((-1, 1), 0), ((1, 3), 1))) and all((_v(rc := RM(_sc("cf", **p), nj := w / "n.json"
    )), rc.get(MR), (t := self._cli_min("c", p))[0], t[2], _v(t[1])) == (0, None, 1, "", 0) and all(_has(x, f"{CF}stati"
    "c_tape_keys") for x in (rc, t[1])) for btp, ks in (([_s(i, ID, 0, st=H(50)) for i in range(5)], ("steps", "action_"
    "tape", ACT)),) for p in ({ks[i]: st1, ks[j]: btp} for i, j in ((0, 1), (0, 2), (1, 2)))) and not nj.exists())
    def test_p402_and_p429_cap_dt_duration_search_and_clock(self) -> None:
        ok, w, m, f0, ds = self.assertTrue, self.work, self._cli_min, str(self._rf("dt0.ppm", .5)), (6., 6., 1., 1.)
        ss, mde, inu = BF("softlock", w / "sl"), "minimized_duration_exc", "invalid_now_utc"; ss[MSS] = 5; ss[SIM].\
    update(max_repro_seconds=30., actions=[{"action": a, DT: 3.} for a in ss[SIM][ACT]]); ci, pi, _ = m("d", {MSS: 2,
    "steps": [_s(i, "idle", 0, f0, dt=6.) for i in (0, 1)]}); _w(huge := w / "hd.json", '{"scenario_id":"h","objective"'
    ':"o","steps":[{"step":0,"action":"explore","progress_made":true,"dt_seconds":' + "9" * 401 + ',"state":{"hp":1}}]}'
    ); ok_sc, ok_f, tr = _ss("u", [_s(0, EX, st=H(80))]), w / "u.json", BF(RD, w / "ut"); _j(ok_f, ok_sc); ok(all(((t :=
    m(fn, doc))[0], _v(t[1]), t[1][RR], t[1][MDS]) == (1, 0, 0, 15.) and _has(t[1], mde) for fn, doc in (("s0", {MSS: 5,
    "max_repro_seconds": 30, "steps": [_s(i, "wait", 0, f0, dt=3.) for i in range(6)]}), ("s1", ss))) and all(((t := m(
    fn, doc))[0], t[2], _v(t[1]), t[1]["minimized_len"], t[1][MDS]) == (0, "", 1, 2, 2) for fn, doc in (("d0", {MSS: 2,
    "steps": [_s(i, "idle", 0, f0, dt=d) for i, d in enumerate(ds)]}), ("d1", {MSS: 2, SIM: _sim([{"action": "idle", DT:
    d} for d in ds])}))) and ci == 1 and not _v(pi) and _has(pi, mde) and all(not _v(_rs("b", [_s(0, EX, st=H(1))], **{
    DT: b})) for b in (-1., 0., True, 10**400)) and _rcli(huge)[0] == 1 and m("ok", tr, now=TS0)[:3:2] == (0, "") and
    all((t1 := _rcli(ok_f, "--now", bt)) and all((c, e, d["verdict"]) == (1, "", "FAIL") and inu in _er(d) for c, d, e
    in ((t1[0], JL(t1[1]), t1[2]), m("n", tr, now=bt), m("e", {**tr, "now_utc": bt}))) and inu in _er(RUN({**ok_sc,
    "now_utc": bt})) for bt in ("9999-12-31T23:59:59Z", "9999-12-31T23:00:00-05:00", "0001-01-01T00:00:00+05:00")))
    def test_p405_p406_p412_p423_toctou_binding_cycles_reloads_and_depth(self) -> None:
        ok, w, rf, mem = self.assertTrue, self.work, self._rf, self.work / "p406.json"; mk_s = lambda st: _ss("s", [_s(0
    , EX, st=st)]); rm = lambda sc, n=0: RM(sc, mem, T(f"00:{n:02d}")); r80, r90, fa, fb = rm(mk_s(H(80))), rm(mk_s(H(90
    )), 1), rf("s3.ppm", .3), rf("s8.ppm", .8); sh3, sh8, hf, f9b = (SHA(fa), SHA(fb), w / "h.ppm", rf("c9.ppm", .9).
    read_bytes()); sp_sc, sw_sc = _ss("sp", [_s(0, EX, 1, fa), _s(1, EX, 1, fb)]), {**mk_s(H(80)), RV: {"visits": [{
    "region_id": "r1", "visit_index": i, FP: str(hf)} for i in (1, 2)]}}; r_sp, (sw1, sw2) = _in(_pv(lambda: _cpb(fb, fa
    )), lambda: rm(sp_sc, 1)), _in(_po(gp, "audit_revisit", gp.audit_revisit, lambda: hf.write_bytes(f9b)), lambda: (RF(
    hf, .2), rm(sw_sc, 2), RF(hf, .7), rm(sw_sc, 3))[1::2]); b_, a_, r_, f4, f9 = self._potion_fixture(); f3, f6, f7, (
    f8), f1, f81 = (rf(f"{i}.ppm", v) for i, v in enumerate((.35, .65, .75, .85, .1, 85 / 110))); f4b, f9_b = (rf(n, r,
    marker_rgb=(10, 20, 30)) for n, r in (("4b.ppm", .45), ("9b.ppm", .9))); mk_c = (lambda bf, rl=r_, cs=None, **ex: {
    "before": {**b_, FP: str(bf)}, "after": {**a_, FP: str(f9)}, REL: {FP: str(f9), **rl}, "roi": [*ps.DEFAULT_ROI],
    "fill_rgb": [*ps.DEFAULT_FILL_RGB], **({} if cs is None else {CS: cs}), **ex}); pc, P = (lambda rl=r_, cs=None, bf=
    f4, **ex: {HPC: mk_c(bf, rl, cs, **ex)}), _hs(90, 2); p0, p1c, ex45, up90, pf = pc(cs=0), pc(cs=1), _s(0, EX, st=
    _hs(45, 3)), _s(1, UP, st=P), w / "sb.ppm"; u1, u2 = _ss("u1", [ex45, up90]), _ss("u2", [_s(0, UP, st=P), _s(1, TD,
    st=_hs(45, 3)), _s(2, UP, st=P)]); ru1, sh_f = (lambda c: RUN({**u1, HPC: c})), rf("sh.ppm", .45); sh45, spl_sc = (
    SHA(sh_f), _ss("spl", [_s(0, EX, 1, f4, _hs(45, 3)), _s(1, UP, 1, sh_f, P)], **pc(cs=1, frame_path=str(sh_f), after=
    {**a_, FP: str(sh_f)}))); (p1, p2), r_spl = _in(_po(gp, "audit_hud_parity", gp.audit_hud_parity, lambda: _cpb(pf, f4
    )), lambda: [(_cpb(pf, x), ru1(mk_c(pf, cs=1)))[1] for x in (f4, f4b)]), _in(_pv(lambda: _cpb(sh_f, f9)), lambda: rm
    (spl_sc, 11)); ok(_v(r80) and _v(r90) and _e(r80) != _e(r90) and _v(r_sp) and f"{USP}:1" in _er(RUN(sp_sc)) and r_sp
    ["stale_vision_audit"]["step_frame_sha256s"] == [sh3, sh8] and _v(sw1) and _v(sw2) and _e(sw1) != _e(sw2) and not
    _ded(sw2) and _v(p1) and _v(p2) and _e(p1) != _e(p2) and not _v(r_spl) and SHVM in _f(r_spl) and _v(rm(spl_sc, 12))
    and _ha(r_spl)[PC] == 5 and (ev_s := JL(_evp(r_spl)))["step_observations"][1]["frame_sha256"] == ev_s["health_"
    "potion_observations"]["after_frame_sha256"] == sh45); M = lambda *xs: [_s(i, *x, pos=[i + 1, 0]) for i, x in
    enumerate(xs)]; PS, PR, q = {**P, **SV}, {**P, **RL}, (lambda a, st, f=f9, p=1: (a, p, f, st)); U9, S9, R9 = q(UP, P
    ), q(SG, PS), q(RG, PR); sr_st, sr_ = (lambda h, p, f=f9: M(U9, S9, q(RG, {**_hs(h, p), **RL}, f))), (lambda h, m, p
    , f, s=1: {**r_, "hp": h, MHP: m, POT: p, FP: str(f), **({SHP: h, SMH: m, SP: p} if s else {})}); tw_st, bf_d, sv45\
    = [ex45, _s(1, UP, hp=30, potions=4, st=P)], [], sr_(45, 100, 2, f4); rev_st, sr9, p0s1, H6 = M(U9, R9, S9), sr_st(
    90, 2), pc({**r_, SS: 1}, 0), _hs(65, 2); D6, H6S, C = q(TD, H6, f6), {**H6, **SV}, (lambda *a, **kw: mk_c(f4, *a,
    **kw)); rl1, b5 = [C()[REL]], (lambda s, kw=0, t=PSSM, f=SRPL: (_ss("b", s, **(kw or p0)), f, t, 5)); clp.po.\
    bind_potion_cycles_to_steps(tw_st, [C(cs=1)], bf_d, []); ok(all(not _v(rb) and fl in _f(rb) and _has(rb, tok) and (
    ha is None if sc is u1 else (not _v(ha) and (ha[PC] == 0 and not any(ha["checks"].values()) if fl == MHPC else (ha[
    PC] == ep if ep else ha[PC] < 6)))) for sc, fl, tok, ep in ((u1, MHPC, MHPC, 0), ({**u2, **p0}, MHPC, "unverified_"
    "use_potion", 0), ({**u1, **pc(cs=99)}, PSM, "unmatched_potion", 0), (_ss("ub", [ex45, _s(1, UP, st=_hs(30, 4))],
    **p1c), PSM, "hp_mism", 0), (_ss("mw", [_s(0, EX, st=_hs(45, 3, 200)), up90], **p1c), PSM, "before_max_hp_mismatch"
    , 0), (_ss("ufb", [_s(0, UP, 1, f4, P)], **p0), SHVM, "hud_fill", 0), (_ss("rlb", sr_st(45, 3, f4), **p0), SRPL,
    PRSM, 0), (_ss("svl", sr_st(45, 2, f4), **pc(sv45, 0)), SRPL, PSSM, 0), ({**u1, **pc(sv45, 1)}, SRPL, "uncorroborat"
    "ed_saved_hp_change:1", 0), b5(sr9, pc({**r_,
    SS: 99}, 0)), b5(rev_st), b5(rev_st, pc({**r_, SS: 2}, 0)), b5(M(U9, q(SG, {**P, "saved": False}), R9)), b5(M(U9, S9
    , q(RG, {**P, REL: False})), 0, PRSM), b5(sr9 + [_s(3, RG, 1, f4, PR, pos=[4, 0])], 0, "reloaded:hud", SHVM), b5(sr9
    + [_s(3, RG, 0, f4, _hs(45, 3), pos=[4, 0])], 0, PRSM), b5(M(U9, q(SG, PS, f4), R9), 0, "save:hud", SHVM), b5(M(U9,
    q(EX, P)), p0s1), b5(M(U9, S9), p0s1, PRSM), b5(sr9, pc(cs=0, reloads=rl1 * 2), PRSM), b5(M(U9, q(SG, P), R9)), b5(M
    (U9, S9, q(RG, P)), 0, PRSM), b5(M(U9, S9, D6, q(SG, H6S, f6), R9), p0s1), b5(M(U9, D6, S9, R9)), b5([*M(U9, D6), _s
    (2, SG, 1, f9, SV, H(25), [3, 0]), _s(3, RG, 1, f9, RL, pos=[4, 0])]), b5(M(U9, S9, R9, q(SG, {**_hs(45, 3), **SV},
    f4), q(RG, {**_hs(45, 3), **RL}, f4)), pc(cs=0, reloads=rl1), PRSM)) for rb in (RUN(sc),) for ha in (_ha(rb),)))
        dms, sv65, asd_st, r85 = M(U9, D6, q(SG, H6S, f6), q(RG, {**H6, **RL}, f6)), sr_(65, 100, 2, f6), M(U9, S9, D6,
    R9), {**r_, "hp": 85, FP: str(f8)}; c85 = C(r85, 1, after={**a_, "hp": 85, FP: str(f8)}); dl_st = lambda dp: [_s(i,
    a, 1, f, st, sd, [i, 0]) for i, (a, f, st, sd) in enumerate(((EX, f4, _hs(45, 3, 100), None), (UP, f8, None, _hs(40,
    dp)), (SG, f8, SV, None), (RG, f8, RL, None)))]; asd, d1, df, d2 = _rs("a", asd_st, **p0), *(_rs(k, dl_st(d), **{HPC
    : c85}) for k, d in (("1", -1), ("f", -.5), ("2", -2))); (ev_f := w / "e.ppm").write_bytes(b"NOT_A_PPM"); c0, sw_cp\
    = RUN(_tc("c", ["c"], [_s(0, EX, fh=SHA(ev_f))], [_ev("c", 0, ev_f)])), _tc("c", ["c"], [_s(0, EX, fh=SHA(f8))], [
    _ev("c", 0, ev_f)]); u12, d12, a12, SR85 = (UP, f8, {POT: 2}), (UP, f8, None, _hs(40, -1)), (UP, f8, _hs(85, 2, 100)
    ), ((SG, f8, SV), (RG, f8, RL)); csw = _in(_pv(lambda: _cpb(ev_f, f8)), lambda: rm(sw_cp, 13)); p12 = (lambda xs, rh
    =85, rf_=f8, sv=None, sp=2, cs=0, rls=None: _rs("p", [_s(i, x[0], x[4] if len(x) > 4 else 1, x[1], *x[2:4], pos=[i +
    1, 0]) for i, x in enumerate(xs)], **{HPC: {**c85, CS: cs, REL: {**r_, "hp": rh, POT: sp, FP: str(rf_), **({SHP: sv,
    SMH: 100, SP: sp} if sv is not None else {})}, **({"reloads": rls} if rls is not None else {})}})); b12, pk13 = (
    lambda u, d, h, f, sv=None: p12((u, (TD, f, None, H(d)), (SG, f, {**SV, **H(h)} if h else SV), (RG, f, {**RL, **H(h)
    } if h else RL)), h or 85, f, sv)), (lambda u, pk, cl, ex=(): p12((u, *(((EX, f8, None, {POT: pk}),) if pk else ()),
    *ex, *SR85), 85, f8, 85, cl)); ot, of, d5, d9, oo, oa = b12(u12, -40, 85, f8), b12(u12, -40, 45, f4, 45), b12(d12,
    -50, 35, f3, 35), b12(d12, -90, 0, f3, 35), *(p12(((UP, f8, H(85)), *SR85, (EX, f8, None, {POT: d}))) for d in (-3,
    -2)); U3, v6 = (a12, d12, u12), (lambda r, k_: _v(r) == bool(k_) and _ha(r)[PC] == (6 if k_ else 5)); ok(f"{CF}step"
    "_field_aliases:1:hp" in _er(_rs("tw", tw_st, **p1c)) and PSM in bf_d and all(_v(RUN(s)) for s in (_ss("u", [_s(0,
    UP, 1, f9, P)], **p0), _ss("r", sr_st(90, 2), **p0), _sc("d", simulation=_sim([UP, TD, SG, RG])), _ss("m", dms, **pc
    ({**sv65, SS: 2}, 0)))) and all(v6(x, 1) for x in (asd, d1, of, oa, d5, pk13(d12, -1, 1), p12((a12, *SR85, *SR85))))
    and all(v6(pk13(u, pk, cl), cl == 2 + pk) for u in U3 for pk in (0, 1, 2) for cl in (2, 3, 4)) and all(v6(pk13(a12,
    0, 3, ex), 0) for fx in ((EX, f8, {POT: 3}, None, 0),) for ex in ((fx,), (fx, (EX, f8, {POT: 3, "xp": 1})))) and all
    (_v(r := p12(((EX, f4, None, {q: v}), u, *SR85), cs=1)) == (not ek) and (not ek or f"{IES}1:{ek}" in _er(r)) for q,
    v, ek in (("hp", 45, ""), ("hp", 46, "hp"), ("hp", -55, ""), ("hp", -56, HEM), (MHP, 55, ""), (MHP, 56, HEM), (MHP,
    100, MHP), (POT, 3, ""), (POT, 4, POT)) for u in U3) and all(all(v6(p12(xs, rls=rls), pm) for rls in ([r85], *([r85,
    sr_(nh, nm, np_, nf, s)] for s in (1, 0)))) and (not (pm and ch == H(-10)) or all(not _v(p12(xs, rls=[r85, {**sr_(75
    , 100, 2, f7, 0), **bx}])) for bx in ({SHP: 75}, {SS: 1}))) for ch, nh, nm, np_, nf in ((H(-10), 75, 100, 2, f7), (H
    (10), 95, 100, 2, rf("95.ppm", .95)), ({POT: -1}, 85, 100, 1, f8), ({POT: 2}, 85, 100, 4, f8), ({MHP: 10}, 85, 110,
    2, f81), ({MHP: -10}, 85, 90, 2, rf("89.ppm", 85 / 90)), ({"hp": -40, POT: 1}, 45, 100, 3, f4), (H(-9.3), 75.7, 100,
    2, rf("76.ppm", .757))) for u in U3 for pm in (1, 0) for xs in ((u, *SR85, (EX, nf, None, ch, pm), (SG, nf, SV), (RG
    , nf, RL)),)) and v6(p12((a12, (EX, f7, None, H(-10), 0), (EX, f8, None, H(10)), *SR85)), 0) and v6(ot, 0) and SRPL
    in _f(ot) and f"{IES}3:{POT}" in _er(oo) and f"{IES}1:hp" in _er(d9) and type(clp.po.advance_eff_state(_hs(45, 3,
    100), {"state_delta": _hs(40, -1)})[POT]) is int and not _v(df) and f"invalid_step_delta_field:1:{POT}" in _er(df)
    and not _v(d2) and {PSM, SRPL} <= set(_f(d2)) and all(not _v(x) and TCF in _f(x) and _has(x, "invalid_checkpoint_fr"
    "ame:") for x in (c0, csw)) and _v(cok := rm(sw_cp, 14)) and _e(csw) != _e(cok) and not _ded(cok)); rmc, mc_a = (
    lambda c2: RUN({**u2, HPCS: [C(), c2]})), [UP, SG, RG, TD, UP, SG, RG]; cb, m1, m2, m_obs = (rmc(C({**r_, "hp": 1}))
    , rmc(C()), rmc(mk_c(f4b)), ps.execute_actions(_sim(mc_a), mc_a, w / "mc")); mc_r = lambda d, j, n, t=0: (cs := DC(
    m_obs[HPCS]), rr := cs[0]["reloads"][0], (cs[0] if t else rr).__setitem__(RFP if t else FP, str(rf(f"r{j}.ppm", rr[
    "hp"] / rr[MHP] - d))), rm(_ss("m", m_obs["steps"], **{HPCS: cs}), n))[-1]; rv0, rv1, rv0b = [mc_r(*x) for x in ((0,
    0, 4), (.04, 1, 5), (0, 0, 6))]; cy1 = C(cs=1, **{RFP: str(f9)}); rn1, rn2 = (rm({**u1, HPC: cy1}, 9), rm({**u1, HPC
    : {**DC(cy1), REL: {**r_, FP: str(f9_b)}}}, 10)); bsim, bs_, nm = BC(w / "nb")[SIM], (lambda **k: _ss("s", [_s(0, EX
    , fh="a1" * 32)], **k)), w / "nm.json"; _w(deep := w / "d.json", '{"a":'*2000 + "1" + "}"*2000); ok(not _v(cb) and (
    SRPL in _f(cb)) and all(_v(a) & _v(b) and _e(a) != _e(b) for a, b in ((m1, m2), (rv0, rv1), (rn1, rn2))) and not (
    _ded(rv1) or _ded(rn2)) and _ded(rv0b) and _e(rv0b) == _e(rv0) and all((_v(rx), _f(rx)) == (0, [SHVM]) for rx in (
    mc_r(.3, 2, 7), mc_r(.3, 3, 8, 1))) and all(SHVM in _f(ru1({**C(**{tk: str(tv)}), ks: {**C()[ks], FP: str(f1)}}))
    for ks, tk, tv in (("before", "before_frame_path", f4), ("after", FP, f9), (REL, RFP, f9))) and all(not _v(rbr :=
    ru1(C(br, 1))) and fls <= set(_f(rbr)) for br, fls in (({**r_, SHP: 1, SP: 2}, {SRPL}), (sr_(45, 100, 3, f9), {SRPL,
    PSBC}), ({**r_, SAP: 0}, {PSBC}), ({**r_, SS: 1}, {PSBC}))) and all(not _v(rcf := ru1(C(br, reloads=rl1))) and {
    f"{CF}reload_history", efl} <= set(_f(rcf)) for br, efl in (({**r_, SAP: False}, PSBC), ({**r_, "hp": 1}, SRPL)))
    and f"{CF}health_potion_keys" in _er(RUN({**u1, **pc(), HPCS: [C()]})) and f"invalid_{HPCS}" in _er(RUN({**u1, HPCS:
    []})) and f"{FH}_mismatch" in _f(_rs("fh", [_s(0, EX, 1, f4, fh="a" * 64)])) and all(not _v(r := RM(sc, nm)) and not
    r.get(MR) for sc in ({}, _sc("s", steps="bad"), bs_(**{HPC: {"before": "x", "after": {}, REL: {}}}), bs_(**{SR: {
    "playtesting": []}}), bs_(roi=None), bs_(world_graph={"adjacency": 123}), *(_sc("m", **{SIM: {**DC(bsim), "initial_"
    "state": {**DIS(), k: v}}}) for k, v in (("chests", {"a": []}), ("landmarks", {"a": []}), (POT, 10**400))), bs_(**{
    MSS: 10**400}))) and not nm.exists() and (c := _rcli(deep))[0] == 1 and "json_max_depth_exceeded" in _er(JL(c[1])))
    def test_p418_p425_rerun_receipt_ids_and_atomic_evidence_bytes(self) -> None:
        ok, w, sha = self.assertTrue, self.work, "abcdef1"; m1, m2, s0 = w / "p418.json", w / "t.json", BC(w / "r_ok")
        rr, q_, t0, pe, ed, orec = (lambda s, m, t: RUN(s, memory_store=m, commit_sha=sha, now_utc=t)), (lambda m, t,
    **kw: (r := am.query_entries(m, commit_sha=sha, now_utc=t, **kw), (r["matched_count"], r["entries"][0]))[1]), ("202"
    "7-01-05T12:00:0"), [], [], am.record_entry; f_sc = {**DC(s0), SIM: {**DC(s0[SIM]), "fault_profile": SHB}}; (p1, f1,
    p2, t3) = rr(s0, m1, TS0), rr(f_sc, m1, T("01:00")), rr(s0, m1, T("02:00")), T("03:00"); q1, t1, t2 = (q_(m1, t3,
    scope="playtest/clean_baseline"), rr(s0, m2, TS0), rr(s0, m2, f"{t0}0Z")); q2, spy = q_(m2, f"{t0}1Z"), (lambda sp,
    e, **kw: (ok(isinstance(eb := kw.get("evidence_bytes"), bytes)), ed.append(JL(eb)), pe.append(Path(kw["evidence_"
    "path"]).exists()), orec(sp, e, **kw))[-1]); r_at, eid = _in(mock.patch.object(am, "record_entry", side_effect=spy),
    lambda: rr(s0, w / "p425.json", TS0)), (lambda r: r[MR]["entry"]["id"]); ok(_v(p1) and not _v(f1) and _v(p2) and (
    eid(p2).endswith("-r2")) and _v(t1) and (q1[0], q1[1]["verified_outcome"]) == (1, "pass") and _v(t2) and _v(am.\
    audit_store(m1, current_commit_sha=sha, now_utc=t3, strict=True)) and (t2_id := eid(t2)).endswith("-r2") and (q2[0],
    q2[1]["id"], _v(r_at), pe, "stale_vision_observations" in ed[0]) == (1, t2_id, 1, [0], 1))
    def test_p420_p422_p423_p427_minimization_stall_and_replay(self) -> None:
        ok, eq, w, m, mem, rf = self.assertTrue, self.assertEqual, self.work, self._cli_min, self.work / "p420.json", (
    self._rf); I, RB, LB, BA = ["idle"], "move:region_b", "loot_boss", "buy_auction"; s1, s2, s3 = (BC(w / n) for n in (
    "s1", "s2", "s3")); s1[SR]["playtesting"], s2["scenario_id"], s2[RCP], s3["scenario_id"], s3["stall_steps"] = (.6999
    + 9e-5, "cp_f", ["bad"], "st_o", 10); ms, f_ch, ch_s = BF(RD, w / "md"), str(rf("ch.ppm", .5)), {"chest_01": "opene"
    "d"}; ms[SR] = dict(zip(gbe.GAMEBENCH_STAGES, (.9, .9, .9, .5))); (c0, p0, _), (c1, p1, _) = m("ms", ms), m("ms", ms
    , RDD); st_cp = _tc("sc", [CO], [{"action": a, PM: a == OC, FP: f_ch, **({} if a == "idle" else {"state": ch_s})}
    for a in ("idle", OC, *["wait"] * 4)], [_ev(CO, 1, f_ch)], **{MSS: 4}); exp_st, mi_r, (ce, pe, _), (ct, pt, _), (
    mk_g), gsa = [OC, *["wait"] * 4], RUN(st_cp)[TM], m("se", st_cp), m("st", st_cp, SNP), (lambda a: _sc("p7", **{MSS:
    4, SIM: _sim(a, **{RQG: True})})), [EX, RB, MV, *I * 4]; gg = mk_g(gsa); rgs, (cgs, pgs, _), g1 = RUN(gg), m("g", gg
    , SNP), gsa[1:]; eq((c0, p0[MN], c1, p1["subset_retest"], p1["omitted_defects"], p1["omitted_global_defects"], ce,
    ct, [(_f(RUN(g)), m(f"{n}", g, SNP)[0]) for n in (1, 3) for g in (mk_g(I * n),)], set(_f(RUN(mk_g(I * 4)))), _f(rgs)
    , rgs[TM][MA], cgs, pgs[MA]), (1, 0, 0, 1, [FSB], [FSB], 0, 0, [([IVP, GNR], 1)] * 2, {SNP, GNR}, [SNP], g1, 0, g1))
        ok(all((_v(r := RM(sc, mem, T(ts))), r[TM][MN], efl in _f(r), (t := m(f"c_{sc['scenario_id']}", sc))[0], t[1][MN
    ], efl in t[1]["global_defects"]) == (0, 0, 1, 1, 0, 1) for sc, efl, ts in ((s1, FSB, "00:00"), (s2, TCF, "01:00"),
    (s3, SNP, "02:00"))) and all(((t := m(f"r{cn}", _sc(f"r{cn}", **{SIM: _sim(acts, RD), RCP: [cn]}), RDD))[0], t[1][MA
    ], _f(RUN(t[1][RS]))) == (0, acts[1:], [RDD]) for cn, acts in ((CO, [EX, OC, LB, BA]), (GR, [EX, RB, MV, LB, BA])))
    and all(([(s["action"], s["step"]) for s in x[MS]], _f(RUN({**st_cp, "steps": x[MS]})), _f(RUN(x[RS]))) == ([*zip(
    exp_st, range(1, 6))], [SNP], [SNP]) for x in (mi_r, pe, pt))); bdir, f10, f90 = w / "sd", rf("e1.ppm", .1), rf("e9"
    ".ppm", .9); g1 = BF(SHB, bdir); g1["base_dir"] = str(bdir); g2 = DC(g1); g2[SIM]["initial_state"]["hp"] = 55.; (
    ms1, ms2, pa, pb) = RUN(g1)[TM][MS], RUN(g2)[TM][MS], w / "ea.ppm", w / "eb.ppm"; mk_ex = lambda: {"frame_change_t"
    "hreshold": .001, MSS: 10, "steps": [_s(i, "attack", not i, pb if i else pa) for i in range(4)]}; _cpb(pa, f10)
        _cpb(pb, f10); cu, pu, _ = m("eu", mk_ex(), AH); _cpb(pb, f90); cc, pc, _ = m("ec", mk_ex(), AH); pcr, sub, olf\
    = RUN(pc[RS]), w / "sub", clp.pio.load_frame; sub.mkdir(); h_sub, h_cwd, sd_, un = (sub / "heal.ppm", w / "heal.pp"
    "m", str(sub), lambda p: p.unlink(missing_ok=True)); plf, R_ = (lambda fn: mock.patch.object(clp.pio, "load_frame",
    side_effect=fn)), (lambda p: Path(p).resolve()); cs, ps_, _ = _in(_pv(lambda: _cpb(pb, f10)), lambda: m("es", mk_ex(
    ), AH)); b85, b10, b90 = (p.read_bytes() for p in (rf("p85.ppm", .85), f10, f90)); mk20 = lambda f, **ex: {"base_di"
    "r": sd_, MSS: 3, "steps": [_s(i, "wait" if i else EX, not i, f) for i in range(4)], **ex}; p20_d, p20_rv = mk20(
    "heal.ppm"), mk20(f10, **{RV: {"visits": [{"region_id": "r1", "visit_index": i, FP: "heal.ppm"} for i in (1, 2)]}})
        wb = lambda p, b: p.write_bytes(b); [wb(p, b85) for p in (h_sub, h_cwd)]; self.addCleanup(os.chdir, os.getcwd()
    ); os.chdir(w); bp, ap, rp, f4, f9 = self._potion_fixture(); b45, sh85, (c2, p2, _) = (f4.read_bytes(), SHA(w /
    "p85.ppm"), m("ok", p20_d, SNP)); (gd := w / "jg").mkdir(); wb(gf := gd / "s.ppm", b90); _sw = (lambda fn, b0, b1,
    c: (un(sub / fn), wb(w / fn, b0), _in(_pv(lambda: wb(sub / fn, b1)), c))[-1]); p20s = _in(_pv(lambda: un(h_sub)),
    lambda: [(wb(h_sub, b85), m(n, d, SNP))[1] for n, d in (("sh", p20_d), ("rv", p20_rv))]); wb(h_sub, b85); wb(h_cwd,
    b90); P9, sh45 = _hs(90, 2), SHA(f4); cd, pd, _ = _in(plf(lambda p: (olf(p), R_(p) == R_(h_sub) and un(h_sub))[0]),
    lambda: m("dl", p20_rv, SNP)); cy9 = {"before": {**bp, FP: str(f4)}, "after": {**ap, FP: str(f9)}, REL: {FP: str(f9
    ), **rp}, "roi": ps.DEFAULT_ROI, "fill_rgb": ps.DEFAULT_FILL_RGB, CS: 0}; m9 = (lambda u=f9, s=f9, r=f9, e=0: [_s(i
    , a, 1, f, st, pos=[i + 1, 0]) for i, (a, f, st) in enumerate(((UP, u, P9), (SG, s, {**P9, **SV}), (RG, r, {**P9,
    **RL}), *((RG, e, {**P9, **RL}),) * bool(e)))]); jr = (lambda md, mid=0: ((bd := w / f"b{md}{mid}").mkdir(), wb(bf
    := bd / "s.ppm", b45), g := str(gf), sf := str(bf), j_ := f"j{md}{mid}", rb := f"b{md}{mid}/s.ppm" if mid else sf,
    dn := [0], q := (lambda k: rb if md == k else g), op := (lambda: (shutil.rmtree(bd), subprocess.run(["cmd", "/c",
    "mklink", "/J", str(bd), str(gd)], check=1, capture_output=1) if os.name == "nt" else os.symlink(gd, bd))), cm := (
    plf(lambda p: (olf(p), not dn[0] and R_(p) == R_(bf) and (dn.__setitem__(0, 1), op()))[0]) if mid else _pv(op)), rj
    := _in(cm, lambda: RM(_ss(j_, m9(q("u"), q("s"), gf, bf if md == "e" else None), base_dir=str(w), **{HPC: {**DC(cy9
    ), FP: g, "after": {**ap, FP: sf if (mid and md in "us") else q("n")}, REL: {**rp, FP: sf if (mid and md == "p")
    else q("p")}, **({RFP: rb} if (mid and md == "p") else {}), "reloads": [{**rp, FP: g}]}}), w / j_)), _evp(rj))[-2:])
        ok(all(not _v(rj) and SHVM in _f(rj) and _ha(rj)[PC] == 5 and sh45 in ev for md, mid in (*((c, 0) for c in
    "upnse"), *((c, 1) for c in "ups")) for rj, ev in (jr(md, mid),)) and all((c, _v(p), p[RR]) == (1, 0, 0) and RDC in
    _er(p) for c, p, _ in (*p20s, (cd, pd, ""))) and all(not _v(rc9 := _sw("e9.ppm", rb, b85, lambda: RUN(_tc("c9", [
    "cp"], [_s(0, EX, fh=sh85)], [_ev("cp", 0, "e9.ppm")], base_dir=sd_)))) and TCF in _f(rc9) and _has(rc9, tok) for rb
    , tok in ((b"NOT_A_PPM", "invalid_checkpoint_frame:"), (b10, "checkpoint_frame_mismatch"))) and all(not _v(rp9 :=
    _sw("p.ppm", b45, b90, lambda t=t: _rs(f"p9_{t}", m9(**{t: "p.ppm"}), base_dir=sd_, **{HPC: cy9}))) and SHVM in _f(
    rp9) and _ha(rp9)[PC] == 5 for t in "usre") and all(SHA(s[FP]) == s["frame_sha256"] for s in ms1) and ms1[0][FP] !=
    ms2[0][FP] and (cu, pu[RR], cc, _v(pc), pc[RR], cs, _v(ps_), ps_[RR], ps_[MN], c2, _v(p2), p2[RR]) == (1, 0, 0, 1, 1
    , 1, 0, 0, 0, 0, 1, 1) and AH in _f(pcr) and "replay_frame_digests" in pc and RDC in _er(ps_) and all(PSBC in _f(_rm
    ("p", _sim(ba))) for ba in ([SG, UP, RG], [UP, SG, UP, RG, SG, RG])) and all(set(_f(RUN(RUN(BF(f, w / f"r_{f}"))[TM]
    [RS]))) == set(v) for f, v in gbe.EXPECTED_FAULT_FLAGS.items()))
    def test_verify_health_potion_cycle_six_points_and_bypasses(self) -> None:
        b, a, r, f45, f90 = self._potion_fixture(); kw, ic = {"roi": gbe.DEFAULT_ROI, "fill_rgb": gbe.DEFAULT_FILL_RGB,
    "before_frame_path": f45}, "inventory_not_consumed"; ck = lambda b_=b, a_=a, r_=r, f_=f90, **x: CHK(b_, a_, r_, f_,
    **{**kw, **x}); rk, ok = (lambda _f=None, **x: ck(r_={**r, **x}, **({RFP: _f} if _f else {}))), ck(**{RFP: f90})
        self.assertTrue(_v(ok) and ok[PC] == 6 and all(fl in _f(res) for fl, res in ((ic, ck({**b, POT: 10**400}, {**a,
    POT: 10**400 - 1})), (ic, ck(a_={**a, POT: 3}, r_={**r, POT: 3})), ("hp_math_invalid", ck(a_={**a, "hp": 45}, r_={**
    r, "hp": 45}, f_=f45)), (SHVM, ck(f_=f45)), (SHVM, CHK(b, a, r, f90, roi=kw["roi"])), (SHVM, ck(**{RFP: f45})), ("m"
    "issing_feedback_event", ck(a_={**a, "feedback_events": ["bad_anim", "bad_sfx"]})), ("save_reload_not_executed", rk(
    save_reload_executed="false")), (SRPL, rk(**{MHP: 1})), (PSBC, ck(r_={k: v for k, v in r.items() if k != SAP})), *[(
    PSBC, rk(**{POT: p, SHP: 90, SMH: 100, SP: p})) for p in (3, 4)], (PSBC, rk(f45, hp=45, **{POT: 3, SHP: 45, SMH: 100
    , SP: 3})), *[(PSBC, rk(**{SAP: v})) for v in (0, False, 1, "true", None)]))); [self.assertRaises(TypeError, ck, **{
    k: v}) for k, v in (("corroborated_save", 1), ("corroborated_save", "false"), ("_corrob", 1), ("_saved", b))]
    def test_idle_replacement_stall_stage_trajectory_and_ddmin(self) -> None:
        w, f0, f1, ev = self.work, self._rf("s.ppm", .5), self._rf("c.ppm", .9), clp.evaluate_trajectory_checkpoints
        near, nsy = clp.score_four_stage_benchmark(dict(zip(gbe.GAMEBENCH_STAGES, (.9, .85, .69999, .88)))), [{"step": i
    , "action": a} for i, a in enumerate("idle walk arm equip crash jump".split())]; self.assertTrue(all(_f(RUN({**(s :=
    BF(f, w / f"i_{f}")), SIM: {**s[SIM], ACT: ["idle"]}})) == [IVP] for f in gbe.INJECTED_FAULTS) and SNP in _f(_rs("d"
    , [_s(i, "wait", 0, f0, pos=[0, 0]) for i in range(10)], stall_steps=0)) and (_v(near), near["bottleneck_stage"]) ==
    (0, "integration") and _v(ev([_ev("a", 0, f0.name), _ev("b", 2, f1.name)], ["a", "b"], base_dir=w)) and not _v(ev([
    _ev("a", 2, f0), _ev("b", 1, f1)], ["a", "b"])) and [s["action"] for s in clp.minimize_failing_tape(nsy, lambda b:
    [s["action"] for s in b if s["action"] in ("arm", "crash")] == ["arm", "crash"])] == ["arm", "crash"])
    def test_fault_suite_single_read_relative_workdir_and_cli(self) -> None:
        w, rfi, st_, fd = self.work, gbe.run_fault_injection_suite, "self-test", "faults_detected"; wr = (lambda n: mock
    .patch.object(pmr, n, wraps=getattr(pmr, n))); self.addCleanup(os.chdir, os.getcwd()); os.chdir(w)
        with wr("emit_regressions") as me, wr("audit_catalog") as ma: su = rfi(work_dir=Path("rel_p421"))
        _w(bc := w / "b.json", '{"schema_version":"1.0.0","cases":[]}'); (cs, os_, _), (cm, om, _), pr = (*(_exec_cli([
    st_, "--format", f]) for f in ("json", "markdown")), subprocess.run([sys.executable, "-B", REPO_DIR / ("scripts/clo"
    "sed_loop_playtester.py"), st_], cwd=REPO_DIR, capture_output=1, text=1)); self.assertEqual((me.call_count, ma.\
    call_count, su[fd], _v(su), su["memory_receipts_verified"], su["postmortem_verified"], _v(rfi(work_dir=w / "bp",
    catalog_path=bc)), cs, JL(os_)[fd], cm, f"# Closed-Loop Playtester `{st_}`: PASS" in om, pr.returncode, pr.stderr,
    _v(JL(pr.stdout))), (1, 0, "6/6", 1, 1, 1, 0, 0, "6/6", 0, 1, 0, "", 1))
if __name__ == "__main__": unittest.main()
