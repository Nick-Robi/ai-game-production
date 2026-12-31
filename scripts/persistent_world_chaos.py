#!/usr/bin/env python3
from __future__ import annotations

import argparse, json, math, stat, sys, tempfile, time
from contextlib import ExitStack
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.persistent_world_sim import (
    DEFAULT_BORDER_X, MAX_JSON_DEPTH, SCHEMA_VERSION, PersistentWorldSim, reconcile_snapshot_payload,
)

MAX_LEDGER_BYTES, DEFAULT_HALO_WIDTH = 10 * 1024 * 1024, 10.0
HOURS_PER_MONTH, SHARD_USD_PER_HOUR, STORAGE_USD_PER_1K, EGRESS_USD_PER_1K = 730.0, 0.06, 65.0, 80.0
_SAFE_EXC = (OSError, ValueError, TypeError, KeyError, AttributeError, json.JSONDecodeError, RecursionError)

def _is_int(val: Any) -> bool: return isinstance(val, int) and not isinstance(val, bool)
def _reject_non_finite(token: str) -> Any: raise ValueError(f"non_finite_json_constant:{token}")
def _player_balance(state: dict[str, Any], pid: str) -> int | None:
    val = state.get("ledger_balances", {}).get(f"player:{pid}")
    return int(val) if _is_int(val) else None

def _fail(cmd: str, errors: list[str], **extra: Any) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "command": cmd, "verdict": "FAIL", "ok": False, "valid": False,
            "errors": list(dict.fromkeys(errors)), **extra}

def _check_json_depth(root: Any, limit: int = MAX_JSON_DEPTH) -> None:
    stack: list[tuple[Any, int]] = [(root, 1)]
    while stack:
        node, depth = stack.pop()
        if depth > limit: raise ValueError(f"json_max_depth_exceeded:limit={limit}")
        kids = node.values() if isinstance(node, dict) else (node if isinstance(node, list) else ())
        stack.extend((item, depth + 1) for item in kids if isinstance(item, (dict, list)))

def _validate_path(raw: Any, label: str) -> Path:
    if not isinstance(raw, (Path, str)) or not str(raw).strip() or "\x00" in str(raw):
        raise ValueError(f"invalid_path:{label}")
    return Path(str(raw))

def _read_regular_bytes(path: Path, label: str, max_bytes: int = MAX_LEDGER_BYTES) -> bytes:
    if path.is_symlink(): raise ValueError(f"symlink_forbidden:{label}:{path}")
    try: st = path.lstat()
    except FileNotFoundError as exc: raise ValueError(f"missing_file:{label}:{path}") from exc
    except OSError as exc: raise ValueError(f"path_access_error:{label}:{exc}") from exc
    if stat.S_ISLNK(st.st_mode): raise ValueError(f"symlink_forbidden:{label}:{path}")
    if stat.S_ISDIR(st.st_mode) or not stat.S_ISREG(st.st_mode): raise ValueError(f"not_regular_file:{label}:{path}")
    if st.st_size > max_bytes: raise ValueError(f"file_too_large:{label}:size={st.st_size}:limit={max_bytes}")
    try:
        with path.open("rb") as fh: raw = fh.read(max_bytes + 1)
    except OSError as exc: raise ValueError(f"read_error:{label}:{exc}") from exc
    if len(raw) > max_bytes: raise ValueError(f"file_too_large:{label}:limit={max_bytes}")
    return raw

def _parse_json_obj(text: str, label: str) -> dict[str, Any]:
    try: data = json.loads(text, parse_constant=_reject_non_finite)
    except RecursionError as exc: raise ValueError(f"json_max_depth_exceeded:{label}") from exc
    except json.JSONDecodeError as exc: raise ValueError(f"invalid_json:{label}:{exc.msg}") from exc
    if not isinstance(data, dict): raise ValueError(f"json_root_not_object:{label}")
    _check_json_depth(data, MAX_JSON_DEPTH)
    return data

def _load_json_obj(raw_path: Path | str, label: str) -> tuple[Path, dict[str, Any]]:
    path = _validate_path(raw_path, label)
    try: text = _read_regular_bytes(path, label).decode("utf-8")
    except UnicodeDecodeError as exc: raise ValueError(f"invalid_utf8:{label}:{exc.reason}") from exc
    return path, _parse_json_obj(text, label)

def _validate_state_dir(raw_dir: Path | str, *, must_exist: bool) -> Path:
    path = _validate_path(raw_dir, "state_dir")
    if path.is_symlink(): raise ValueError(f"state_dir_symlink_forbidden:{path}")
    if path.exists():
        st = path.lstat()
        if stat.S_ISLNK(st.st_mode): raise ValueError(f"state_dir_symlink_forbidden:{path}")
        if not stat.S_ISDIR(st.st_mode): raise ValueError(f"state_dir_not_directory:{path}")
    elif must_exist: raise ValueError(f"state_dir_missing:{path}")
    for fname in ("snapshot.json", "wal.jsonl"):
        if (path / fname).is_symlink(): raise ValueError(f"state_file_symlink_forbidden:{fname}")
    return path

def _prevalidate_durable_dir(state_dir: Path) -> None:
    snap, wal = state_dir / "snapshot.json", state_dir / "wal.jsonl"
    if not snap.exists() and not wal.exists(): raise ValueError(f"state_dir_no_durable_files:{state_dir}")
    if snap.exists(): _load_json_obj(snap, "snapshot.json")
    if wal.exists():
        try: text = _read_regular_bytes(wal, "wal.jsonl").decode("utf-8")
        except UnicodeDecodeError as exc: raise ValueError(f"invalid_utf8:wal.jsonl:{exc.reason}") from exc
        nonempty = 0
        for idx, line in enumerate(text.splitlines(), 1):
            if line.strip():
                nonempty += 1
                _parse_json_obj(line, f"wal.jsonl:line={idx}")
        if not snap.exists() and nonempty == 0: raise ValueError(f"state_dir_empty_wal:{state_dir}")

def _audit_reconcile(rec: Any, state_export: dict[str, Any] | None = None) -> list[str]:
    if not isinstance(rec, dict): return ["reconcile_result_not_object"]
    errs: list[str] = []
    if rec.get("ok") is not True: errs.append("reconcile_not_ok")
    if rec.get("balanced") is not True: errs.append("ledger_not_balanced")
    td, tc = rec.get("total_debit"), rec.get("total_credit")
    if not _is_int(td) or not _is_int(tc) or td < 0 or tc < 0 or td != tc:
        errs.append(f"debit_credit_mismatch:debit={td}:credit={tc}")
    if isinstance(rec.get("errors"), list): errs.extend(f"ledger_error:{item}" for item in rec["errors"])
    elif rec.get("errors") is not None: errs.append("invalid_reconcile_errors_field")
    bals = state_export.get("ledger_balances") if isinstance(state_export, dict) else None
    if isinstance(bals, dict):
        for acct, val in bals.items():
            if isinstance(acct, str) and acct.startswith("player:") and (not _is_int(val) or val < 0):
                errs.append(f"negative_player_balance:{acct}:{val}")
    return list(dict.fromkeys(errs))

def _estimate_cost(max_ccu: int) -> dict[str, Any]:
    shards = math.ceil(1000 / max_ccu)
    compute = round(shards * HOURS_PER_MONTH * SHARD_USD_PER_HOUR, 2)
    total = round(compute + STORAGE_USD_PER_1K + EGRESS_USD_PER_1K, 2)
    return {
        "shards_per_1k_ccu": shards, "hours_per_month": HOURS_PER_MONTH, "usd_per_shard_hour": SHARD_USD_PER_HOUR,
        "compute_usd": compute, "durable_storage_usd": STORAGE_USD_PER_1K, "egress_usd": EGRESS_USD_PER_1K,
        "estimated_monthly_usd_per_1k_ccu": total, "formula": "ceil(1000/max_ccu_per_zone)*730*0.06 + 65.0 + 80.0",
    }

def run_chaos_drill(
    *, state_dir: Path | str | None = None, reconnect_burst: int = 20, max_ccu_per_zone: int = 100,
) -> dict[str, Any]:
    rb, mcc = reconnect_burst, max_ccu_per_zone
    val_errs: list[str] = []
    if not _is_int(rb) or rb < 2: val_errs.append(f"invalid_reconnect_burst:{rb!r}")
    if not _is_int(mcc) or mcc < 10: val_errs.append(f"invalid_max_ccu_per_zone:{mcc!r}")
    target_dir: Path | None = None
    if state_dir is not None:
        try: target_dir = _validate_state_dir(state_dir, must_exist=False)
        except ValueError as exc: val_errs.append(str(exc))
    if val_errs: return _fail("run-drill", val_errs, assertions={}, telemetry={}, state_export={})
    assertions, errors = {}, []
    def check(name: str, passed: bool, reason: str) -> None:
        assertions[name] = bool(passed)
        if not passed: errors.append(f"{name}:{reason}")
    try:
        with ExitStack() as stack:
            run_dir = (Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="astra-pw-drill-")))
                       if target_dir is None else target_dir)
            run_dir.mkdir(parents=True, exist_ok=True)
            sim = PersistentWorldSim(
                state_dir=run_dir, border_x=DEFAULT_BORDER_X, halo_width=DEFAULT_HALO_WIDTH,
                max_ccu_per_zone=max_ccu_per_zone, login_bucket_capacity=reconnect_burst,
            )
            spawn = sim.spawn_player("player-1", x=95.0, initial_balance=100, currency="gold")
            ghosts, lease0 = sim.border_ghost_zones(95.0), sim.get_lease("player-1")
            check("spawn_and_ghost_halo", spawn.get("ok") is True and sim.resolve_zone(95.0) == "zone-a"
                  and ghosts == ["zone-b"] and lease0.get("owner_zone") == "zone-a"
                  and lease0.get("fencing_token") == 1, f"ghosts={ghosts!r}:lease={lease0!r}")
            m1 = sim.mutate_entity("player-1", writer_zone="zone-a", fencing_token=1, op_id="op-quest-1",
                                   reward_amount=50, currency="gold",
                                   world_object_updates={"gate:harbor": "open", "npc:blacksmith": "allied"})
            st1 = sim.export_state()
            objs1 = st1.get("persistent_objects", {})
            check("initial_mutation_and_world_objects", m1.get("ok") is True and m1.get("balance") == 150
                  and _player_balance(st1, "player-1") == 150 and objs1.get("gate:harbor") == "open"
                  and objs1.get("npc:blacksmith") == "allied", f"bal={m1.get('balance')}:objs={objs1!r}")
            snap = sim.take_snapshot()
            m2 = sim.mutate_entity("player-1", writer_zone="zone-a", fencing_token=1, op_id="op-loot-2",
                                   reward_amount=25, currency="gold", world_object_updates={"chest:dock": "looted"})
            bal2 = _player_balance(sim.export_state(), "player-1")
            check("snapshot_and_trailing_wal_mutation", isinstance(snap.get("snapshot_sha256"), str)
                  and (run_dir / "snapshot.json").is_file() and m2.get("ok") is True and m2.get("balance") == 175
                  and bal2 == 175 and (run_dir / "wal.jsonl").is_file(), f"bal={bal2}")
            ho = sim.begin_handoff("player-1", from_zone="zone-a", to_zone="zone-b", fencing_token=1, target_x=105.0)
            old_tok, pend_tok = ho.get("old_token"), ho.get("pending_token")
            eff_old, eff_new = (old_tok if _is_int(old_tok) else 1), (pend_tok if _is_int(pend_tok) else 2)
            inflight = sim.mutate_entity("player-1", writer_zone="zone-a", fencing_token=eff_old,
                                         op_id="op-inflight-blocked", reward_amount=10, currency="gold")
            crash = sim.simulate_crash("zone-a")
            check("handoff_lock_and_mid_handoff_crash", ho.get("ok") is True and old_tok == 1 and pend_tok == 2
                  and inflight.get("ok") is False and inflight.get("error") == "handoff_in_progress"
                  and crash.get("ok") is True, f"ho={ho!r}:inflight={inflight!r}:crash={crash!r}")
            t0 = time.perf_counter()
            rec = sim.recover_from_durable_store()
            rto_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            lease_rec, st_rec = sim.get_lease("player-1"), sim.export_state()
            x_rec = st_rec.get("entities", {}).get("player-1", {}).get("x")
            bal_rec, objs_rec = _player_balance(st_rec, "player-1"), st_rec.get("persistent_objects", {})
            ac_list = rec.get("auto_committed_handoffs") if isinstance(rec.get("auto_committed_handoffs"), list) else []
            replayed = rec.get("replayed_entries", 0)
            rpo_loss = (int(bal_rec != 175) + int(objs_rec.get("gate:harbor") != "open")
                        + int(objs_rec.get("npc:blacksmith") != "allied") + int(objs_rec.get("chest:dock") != "looted"))
            check("cold_wal_snapshot_recovery", rec.get("ok") is True and _is_int(replayed) and replayed >= 1
                  and "player-1" in ac_list and lease_rec.get("owner_zone") == "zone-b"
                  and lease_rec.get("fencing_token") == 2 and lease_rec.get("state") == "ACTIVE"
                  and isinstance(x_rec, (int, float)) and not isinstance(x_rec, bool)
                  and math.isclose(float(x_rec), 105.0, abs_tol=1e-6) and bal_rec == 175 and rpo_loss == 0,
                  f"rec={rec!r}:lease={lease_rec!r}:x={x_rec}:bal={bal_rec}:loss={rpo_loss}")
            zombie = sim.mutate_entity("player-1", writer_zone="zone-a", fencing_token=eff_old, op_id="op-zombie-1",
                                       reward_amount=999, currency="gold")
            bal_z = _player_balance(sim.export_state(), "player-1")
            z_ok = zombie.get("ok") is False and zombie.get("error") == "stale_fencing_token" and bal_z == 175
            check("stale_zombie_write_rejected", z_ok, f"zombie={zombie!r}:bal={bal_z}")
            first_fresh, replays, storm_ok = False, 0, True
            for idx in range(reconnect_burst):
                rs = sim.mutate_entity("player-1", writer_zone="zone-b", fencing_token=eff_new,
                                       op_id="op-reward-storm", reward_amount=40, currency="gold")
                if rs.get("ok") is not True: storm_ok = False
                elif idx == 0: first_fresh = rs.get("deduplicated") is False
                elif rs.get("deduplicated") is True: replays += 1
            bal_s = _player_balance(sim.export_state(), "player-1")
            dup_rewards = 0 if bal_s == 215 else (max(1, (bal_s - 215) // 40) if bal_s and bal_s > 215 else 1)
            check("reconnect_storm_idempotency", storm_ok and first_fresh and replays == reconnect_burst - 1
                  and bal_s == 215 and dup_rewards == 0, f"ok={storm_ok}:first={first_fresh}:rep={replays}:bal={bal_s}")
            conf = sim.mutate_entity("player-1", writer_zone="zone-b", fencing_token=eff_new,
                                     op_id="op-reward-storm", reward_amount=999, currency="gold")
            bal_c = _player_balance(sim.export_state(), "player-1")
            c_ok = (conf.get("ok") is False and conf.get("error") == "idempotency_payload_conflict"
                    and conf.get("status_code") == 409 and bal_c == 215)
            check("idempotency_payload_conflict_409", c_ok, f"conflict={conf!r}:bal={bal_c}")
            attempts = reconnect_burst * 5
            thr = sim.throttle_reconnect_storm(attempts, burst_capacity=reconnect_burst)
            thr_ok = (thr.get("ok") is True and thr.get("db_overload_prevented") is True
                      and thr.get("admitted_immediately") == reconnect_burst
                      and thr.get("queued_with_backoff") == attempts - reconnect_burst
                      and _is_int(thr.get("max_backoff_ms")) and thr["max_backoff_ms"] > 0)
            check("login_storm_backpressure", thr_ok, f"throttle={thr!r}")
            pop = sim.evaluate_population_balance(
                {"zone-a": max_ccu_per_zone + 45, "zone-b": 30},
                party_groups=[{"party_id": "p1", "zone": "zone-a", "size": 5},
                              {"party_id": "p2", "zone": "zone-a", "size": 4}],
            )
            pop_ok = (pop.get("ok") is True and isinstance(pop.get("overflow_shards"), list)
                      and len(pop["overflow_shards"]) >= 1 and pop.get("split_parties") == 0
                      and all(load <= max_ccu_per_zone for load in pop.get("balanced_loads", {}).values()))
            check("dynamic_population_balance", pop_ok, f"pop={pop!r}")
            ledger_rec, state_export = sim.reconcile_ledger(), sim.export_state()
            snap_rec = reconcile_snapshot_payload(state_export)
            rec_errs = [*_audit_reconcile(ledger_rec, state_export), *_audit_reconcile(snap_rec, state_export)]
            check("post_outage_ledger_reconciliation", not rec_errs and dup_rewards == 0 and rpo_loss == 0
                  and ledger_rec.get("wal_count", 0) >= 1,
                  ";".join(rec_errs) if rec_errs else f"dup={dup_rewards}:loss={rpo_loss}")
            cost, final_lease = _estimate_cost(max_ccu_per_zone), sim.get_lease("player-1")
            final_objs = state_export.get("persistent_objects", {})
            metrics = {
                "rto_ms": rto_ms, "rpo_acked_loss": rpo_loss, "duplicated_rewards": dup_rewards,
                "zombie_writes_rejected": int(z_ok), "idempotent_replays": replays, "conflict_409_rejected": int(c_ok),
                "estimated_monthly_usd_per_1k_ccu": cost["estimated_monthly_usd_per_1k_ccu"],
            }
            telemetry = {**metrics, "cost_model": cost, "replayed_wal_entries": replayed,
                         "auto_committed_handoffs": ac_list, "throttle": thr, "population_balance": pop,
                         "reconciliation": ledger_rec}
            summary = {
                "player_1_zone": final_lease.get("owner_zone"),
                "player_1_fencing_token": final_lease.get("fencing_token"),
                "player_1_x": state_export.get("entities", {}).get("player-1", {}).get("x"),
                "player_1_balance": _player_balance(state_export, "player-1"),
                "world_object_count": len(final_objs), "world_objects": final_objs,
            }
            passed = bool(assertions) and all(assertions.values()) and not errors
            return {
                "schema_version": SCHEMA_VERSION, "command": "run-drill", "verdict": "PASS" if passed else "FAIL",
                "ok": passed, "valid": passed, **metrics, "assertions": assertions, "telemetry": telemetry,
                "state_export_summary": summary, "state_export": state_export, "errors": list(dict.fromkeys(errors)),
            }
    except _SAFE_EXC as exc:
        errors.append(f"drill_runtime_error:{type(exc).__name__}:{exc}")
        return _fail("run-drill", errors, assertions=assertions, telemetry={}, state_export={})

def reconcile_from_path(
    *, ledger_json: Path | str | None = None, state_dir: Path | str | None = None, self_test: bool = False,
) -> dict[str, Any]:
    if not isinstance(self_test, bool): return _fail("reconcile", ["invalid_self_test_flag"])
    selected = int(ledger_json is not None) + int(state_dir is not None) + int(self_test)
    if selected != 1:
        msg = ("missing_reconcile_source:set_ledger_json_state_dir_or_self_test"
               if selected == 0 else "mutually_exclusive_reconcile_sources")
        return _fail("reconcile", [msg])
    if self_test:
        try:
            with tempfile.TemporaryDirectory(prefix="astra-pw-selftest-") as tmp:
                td = Path(tmp)
                drill = run_chaos_drill(state_dir=td)
                disk_rec = reconcile_from_path(state_dir=td)
                exp_p = td / "exported_state.json"
                exp_p.write_text(json.dumps(drill.get("state_export", {}), indent=2, allow_nan=False) + "\n", "utf-8")
                json_rec = reconcile_from_path(ledger_json=exp_p)
            raw_errs = [*drill.get("errors", []), *disk_rec.get("errors", []), *json_rec.get("errors", [])]
            errs = list(dict.fromkeys(raw_errs))
            ok = drill.get("ok") is True and disk_rec.get("ok") is True and json_rec.get("ok") is True and not errs
            return {"schema_version": SCHEMA_VERSION, "command": "reconcile", "mode": "self-test",
                    "verdict": "PASS" if ok else "FAIL", "ok": ok, "valid": ok, "errors": errs, "drill": drill,
                    "state_dir_reconcile": disk_rec, "ledger_json_reconcile": json_rec,
                    "reconciliation": disk_rec.get("reconciliation", {})}
        except _SAFE_EXC as exc:
            return _fail("reconcile", [f"self_test_error:{type(exc).__name__}:{exc}"], mode="self-test")
    if ledger_json is not None:
        try:
            path, data = _load_json_obj(ledger_json, "ledger_json")
            payload = (data["state_export"] if data.get("command") == "run-drill"
                       and isinstance(data.get("state_export"), dict) and "ledger_balances" not in data else data)
            rec = reconcile_snapshot_payload(payload)
            errs = _audit_reconcile(rec, payload)
            ok = not errs
            return {"schema_version": SCHEMA_VERSION, "command": "reconcile", "mode": "ledger-json",
                    "source": str(path), "verdict": "PASS" if ok else "FAIL", "ok": ok, "valid": ok,
                    "errors": errs, "reconciliation": rec if isinstance(rec, dict) else {}}
        except _SAFE_EXC as exc: return _fail("reconcile", [str(exc) or type(exc).__name__], mode="ledger-json")
    try:
        sd = _validate_state_dir(state_dir, must_exist=True)
        _prevalidate_durable_dir(sd)
        sim = PersistentWorldSim(state_dir=sd)
        recovery, errs, rec = sim.recover_from_durable_store(), [], {}
        if not isinstance(recovery, dict) or recovery.get("ok") is not True:
            errs.append(f"recovery_failed:{recovery!r}")
        else:
            rec = sim.reconcile_ledger()
            errs.extend(_audit_reconcile(rec, sim.export_state()))
        ok = not errs
        return {"schema_version": SCHEMA_VERSION, "command": "reconcile", "mode": "state-dir", "source": str(sd),
                "verdict": "PASS" if ok else "FAIL", "ok": ok, "valid": ok, "errors": list(dict.fromkeys(errs)),
                "recovery": recovery if isinstance(recovery, dict) else {},
                "reconciliation": rec if isinstance(rec, dict) else {}}
    except _SAFE_EXC as exc: return _fail("reconcile", [str(exc) or type(exc).__name__], mode="state-dir")

def _write_out_json(raw_out: Path | str, payload: dict[str, Any]) -> list[str]:
    try:
        out_p = _validate_path(raw_out, "out")
        if out_p.is_symlink(): return [f"out_symlink_forbidden:{out_p}"]
        if out_p.exists() and out_p.is_dir(): return [f"out_path_is_directory:{out_p}"]
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        return []
    except _SAFE_EXC as exc: return [f"out_write_error:{exc}"]

def _format_markdown(cmd: str, res: dict[str, Any]) -> str:
    lines = [f"# Persistent World Chaos `{cmd}`: {res.get('verdict', 'FAIL')}"]
    if cmd == "run-drill":
        t = res.get("telemetry", {})
        if t:
            lines.append(f"- RTO: `{t.get('rto_ms')} ms` | RPO loss: `{t.get('rpo_acked_loss')}`"
                         f" | Dup rewards: `{t.get('duplicated_rewards')}`")
            lines.append(f"- Zombies: `{t.get('zombie_writes_rejected')}` | Replays: `{t.get('idempotent_replays')}`"
                         f" | 409s: `{t.get('conflict_409_rejected')}`"
                         f" | Est $/1k CCU/mo: `${t.get('estimated_monthly_usd_per_1k_ccu')}`")
        lines.extend(f"- Assertion `{k}`: {'PASS' if v else 'FAIL'}" for k, v in res.get("assertions", {}).items())
    else:
        bal = res.get("reconciliation", {}).get("balanced")
        lines.append(f"- Mode: `{res.get('mode', 'unknown')}` | Balanced: `{bal}`")
    lines.extend(f"- ERROR: {err}" for err in res.get("errors", []))
    return "\n".join(lines)

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="persistent_world_chaos", description="Persistent world chaos CLI.")
    sub = parser.add_subparsers(dest="command", required=True)
    p_drill = sub.add_parser("run-drill", help="Run crash, handoff, storm, and reconciliation chaos drill.")
    p_drill.add_argument("--format", choices=["json", "markdown"], default="json")
    p_drill.add_argument("--state-dir", type=Path, default=None)
    p_drill.add_argument("--reconnect-burst", type=int, default=20)
    p_drill.add_argument("--max-ccu-per-zone", type=int, default=100)
    p_drill.add_argument("--out", type=Path, default=None)
    p_rec = sub.add_parser("reconcile", help="Fail-closed ledger JSON or state-dir reconciliation audit.")
    p_rec.add_argument("--ledger-json", type=Path, default=None)
    p_rec.add_argument("--state-dir", type=Path, default=None)
    p_rec.add_argument("--self-test", action="store_true")
    p_rec.add_argument("--format", choices=["json", "markdown"], default="json")
    return parser

def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "run-drill":
        res = run_chaos_drill(
            state_dir=args.state_dir, reconnect_burst=args.reconnect_burst, max_ccu_per_zone=args.max_ccu_per_zone,
        )
        if args.out is not None and (out_errs := _write_out_json(args.out, res)):
            res["errors"] = list(dict.fromkeys([*res.get("errors", []), *out_errs]))
            res["ok"], res["valid"], res["verdict"] = False, False, "FAIL"
    else:
        res = reconcile_from_path(ledger_json=args.ledger_json, state_dir=args.state_dir, self_test=args.self_test)
    print(_format_markdown(args.command, res) if args.format == "markdown"
          else json.dumps(res, indent=2, allow_nan=False))
    return 0 if res.get("verdict") == "PASS" and res.get("ok") is True else 1

if __name__ == "__main__": raise SystemExit(main())
