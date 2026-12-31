#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import agent_memory as am
from scripts import gameplay_perception as gp

SCHEMA_VERSION = "1.0.0"
GAMEFACTORY_STAGES: tuple[str, ...] = ("greybox", "asset_creation", "integration", "playtesting")
EIGHT_STEP_CYCLE: tuple[str, ...] = (
    "objective", "observe", "act", "record_receipt", "visual_verify", "detect_faults", "delta_minimize", "retest",
)


def verify_health_potion_oracle(
    *,
    before_state: dict[str, Any],
    after_state: dict[str, Any],
    reloaded_state: dict[str, Any],
    before_frame: Path,
    after_frame: Path,
    reloaded_frame: Path,
    hud_spec: dict[str, Any],
    feedback_events: list[dict[str, Any]],
    save_reload_ok: bool = True,
    max_feedback_latency_frames: int = 2,
    tolerance: float | None = None,
) -> dict[str, Any]:
    b_inv, a_inv, r_inv = int(before_state.get("potions", 0)), int(after_state.get("potions", 0)), int(reloaded_state.get("potions", 0))
    b_hp, a_hp, r_hp = float(before_state.get("hp", 0.0)), float(after_state.get("hp", 0.0)), float(reloaded_state.get("hp", 0.0))
    max_hp = float(after_state.get("max_hp", before_state.get("max_hp", 100.0)))
    before_parity = gp.audit_hud_parity(before_frame, before_state, hud_spec, tolerance=tolerance)
    after_parity = gp.audit_hud_parity(after_frame, after_state, hud_spec, tolerance=tolerance)
    reloaded_parity = gp.audit_hud_parity(reloaded_frame, reloaded_state, hud_spec, tolerance=tolerance)
    before_obs = before_parity["checks"][0]["observed_ratio"] if before_parity["checks"] else 0.0
    after_obs = after_parity["checks"][0]["observed_ratio"] if after_parity["checks"] else 0.0
    feedback_ok = any(
        isinstance(ev, dict) and str(ev.get("kind") or "") in ("animation", "vfx", "sfx", "potion_feedback")
        and int(ev.get("latency_frames", 999)) <= max_feedback_latency_frames
        for ev in (feedback_events or [])
    )
    reload_ok = bool(save_reload_ok)
    points = {
        "1_inventory_decreased": a_inv == b_inv - 1 and a_inv >= 0,
        "2_authoritative_hp_increased": a_hp > b_hp and a_hp <= max_hp,
        "3_hud_bar_visibly_updated": bool(before_parity["passed"] and after_parity["passed"] and after_obs > before_obs),
        "4_feedback_occurred": feedback_ok,
        "5_save_and_reload_executed": reload_ok,
        "6_state_persisted_after_reload": bool(reload_ok and r_inv == a_inv and abs(r_hp - a_hp) <= 1e-6 and reloaded_parity["passed"]),
    }
    failed_points = [k for k, v in points.items() if not v]
    passed = not failed_points
    return {
        "schema_version": SCHEMA_VERSION, "verdict": "PASS" if passed else "FAIL", "passed": passed,
        "points": points, "failed_points": failed_points,
        "hud_audits": {"before": before_parity, "after": after_parity, "reloaded": reloaded_parity},
    }


def evaluate_unigamebench_trajectory(expected_checkpoints: list[str], observed_checkpoints: list[str]) -> dict[str, Any]:
    if not expected_checkpoints:
        return {"schema_version": SCHEMA_VERSION, "verdict": "FAIL", "passed": False, "reached": [], "missing": [], "errors": ["empty_expected_checkpoints"]}
    pos, reached = 0, []
    for obs in observed_checkpoints:
        if pos < len(expected_checkpoints) and obs == expected_checkpoints[pos]:
            reached.append(obs)
            pos += 1
    missing = expected_checkpoints[pos:]
    passed = not missing
    return {
        "schema_version": SCHEMA_VERSION, "verdict": "PASS" if passed else "FAIL", "passed": passed,
        "completion_ratio": round(len(reached) / len(expected_checkpoints), 4), "reached": reached, "missing": missing,
    }


def score_gamefactory_4_stage(stage_scores: dict[str, float], *, pass_floor: float = 0.75) -> dict[str, Any]:
    errors: list[str] = []
    normalized: dict[str, float] = {}
    if not math.isfinite(pass_floor) or not 0 <= pass_floor <= 1:
        errors.append("invalid_pass_floor")
        pass_floor = 0.75
    for stage in GAMEFACTORY_STAGES:
        if stage not in stage_scores:
            errors.append(f"missing_stage:{stage}")
            normalized[stage] = 0.0
            continue
        try:
            val = float(stage_scores[stage])
        except (ValueError, TypeError, OverflowError):
            val = math.nan
        if not math.isfinite(val):
            errors.append(f"invalid_stage:{stage}")
            normalized[stage] = 0.0
            continue
        if val < 0.0 or val > 1.0:
            errors.append(f"out_of_range_stage:{stage}:{val}")
        normalized[stage] = max(0.0, min(1.0, val))
    failing_stages = [s for s in GAMEFACTORY_STAGES if normalized[s] < pass_floor]
    min_score = min(normalized.values()) if normalized else 0.0
    passed = not errors and not failing_stages
    return {
        "schema_version": SCHEMA_VERSION, "verdict": "PASS" if passed else "FAIL", "passed": passed,
        "pass_floor": pass_floor, "stages": {k: round(v, 4) for k, v in normalized.items()}, "failing_stages": failing_stages,
        "decisive_min_score": round(min_score, 4), "mean_score": round(sum(normalized.values()) / len(GAMEFACTORY_STAGES), 4), "errors": errors,
    }


def detect_reward_displacement(upgrade_events: list[dict[str, Any]], *, min_core_share: float = 0.65) -> dict[str, Any]:
    if not upgrade_events:
        return {"schema_version": SCHEMA_VERSION, "verdict": "FAIL", "passed": False, "core_share": 0.0, "market_share": 0.0, "errors": ["no_upgrade_events"]}
    core = sum(1 for e in upgrade_events if str(e.get("source") or "") in ("core_loop", "loot_drop", "boss_drop", "quest_reward", "crafting"))
    market = sum(1 for e in upgrade_events if str(e.get("source") or "") in ("auction_house", "secondary_market", "player_trade", "rMT_market"))
    total = len(upgrade_events)
    core_share = core / total
    displaced = core_share < min_core_share
    return {
        "schema_version": SCHEMA_VERSION, "verdict": "FAIL" if displaced else "PASS", "passed": not displaced,
        "reward_displaced": displaced, "core_upgrades": core, "market_upgrades": market, "total_upgrades": total,
        "core_share": round(core_share, 4), "market_share": round(market / total, 4), "min_core_share": min_core_share,
    }


def check_pcg_connectivity(adjacency: dict[str, list[str]], start_node: str, required_nodes: list[str]) -> dict[str, Any]:
    visited: set[str] = set()
    queue: list[str] = [start_node] if start_node in adjacency else []
    while queue:
        cur = queue.pop(0)
        if cur in visited:
            continue
        visited.add(cur)
        queue.extend(nxt for nxt in adjacency.get(cur, []) if nxt not in visited)
    unreachable = sorted(n for n in required_nodes if n not in visited)
    passed = start_node in adjacency and not unreachable
    return {"schema_version": SCHEMA_VERSION, "verdict": "PASS" if passed else "FAIL", "passed": passed, "visited_count": len(visited), "unreachable_nodes": unreachable}


def delta_minimize_tape(
    tape: list[dict[str, Any]],
    reproduces_fault: Callable[[list[dict[str, Any]]], bool],
    *,
    max_duration_s: float = 10.0,
    tick_hz: float = 10.0,
) -> dict[str, Any]:
    if not tape or not reproduces_fault(tape):
        return {
            "schema_version": SCHEMA_VERSION, "reproduced": False, "original_steps": len(tape),
            "minimized_steps": len(tape), "minimized_duration_s": round(len(tape) / max(1e-6, tick_hz), 3),
            "within_budget": False, "tape": list(tape),
        }
    current, n_chunks = list(tape), 2
    while len(current) >= 2:
        chunk_size = max(1, len(current) // n_chunks)
        reduced = False
        for idx in range(0, len(current), chunk_size):
            part = current[idx : idx + chunk_size]
            if part and len(part) < len(current) and reproduces_fault(part):
                current, n_chunks, reduced = part, 2, True
                break
        if reduced:
            continue
        for idx in range(0, len(current), chunk_size):
            comp = current[:idx] + current[idx + chunk_size :]
            if comp and len(comp) < len(current) and reproduces_fault(comp):
                current, n_chunks, reduced = comp, max(2, n_chunks - 1), True
                break
        if not reduced:
            if n_chunks >= len(current):
                break
            n_chunks = min(len(current), n_chunks * 2)
    duration_s = len(current) / max(1e-6, tick_hz)
    retest = bool(reproduces_fault(current) and reproduces_fault(current))
    return {
        "schema_version": SCHEMA_VERSION, "reproduced": retest, "deterministic_retest": retest,
        "original_steps": len(tape), "minimized_steps": len(current), "minimized_duration_s": round(duration_s, 3),
        "max_duration_s": max_duration_s, "within_budget": duration_s <= max_duration_s, "tape": current,
    }


def run_closed_loop_episode(
    *,
    objective: str,
    steps: list[dict[str, Any]],
    hud_spec: dict[str, Any] | None = None,
    stall_threshold: int = 8,
    tick_hz: float = 10.0,
    max_repro_seconds: float = 10.0,
    memory_store: Path | None = None,
    commit_sha: str = "a92a8c8",
    build_id: str = "build-local",
    scope: str = "studio.qa.closed_loop",
    now: str | None = None,
) -> dict[str, Any]:
    base_dt = (datetime.fromisoformat(now.replace("Z", "+00:00")).astimezone(timezone.utc)
               if now is not None else datetime.now(timezone.utc))
    rec_iso = base_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    exp_iso = (base_dt + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    faults: list[str] = []
    receipts: list[dict[str, Any]] = []
    run_id = uuid.uuid4().hex
    persistence_errors: list[str] = []
    persisted = 0
    hud_failures: list[dict[str, Any]] = []
    no_progress_streak, softlock_detected = 0, False

    for idx, step in enumerate(steps):
        state = step.get("state") if isinstance(step.get("state"), dict) else {}
        progressed = bool(step.get("progressed", False))
        no_progress_streak = 0 if progressed else no_progress_streak + 1
        if no_progress_streak >= stall_threshold:
            softlock_detected = True
        hud_ok = True
        if hud_spec is not None and step.get("frame_path"):
            parity = gp.audit_hud_parity(Path(str(step["frame_path"])), state, hud_spec)
            hud_ok = bool(parity["passed"])
            if not hud_ok:
                hud_failures.append({"step": idx, "errors": parity["errors"]})
        outcome = "PASS" if (hud_ok and not softlock_detected) else "FAIL"
        receipt = {
            "entry_id": f"receipt-{objective}-{run_id}-{idx}", "memory_kind": "action_receipt",
            "commit_sha": commit_sha, "build_id": build_id, "scope": scope, "topic": objective,
            "source_command": f"closed_loop_playtester:{step.get('action', 'noop')}",
            "evidence_sha256": am.compute_evidence_sha256(json.dumps({"step": idx, "state": state, "outcome": outcome}, sort_keys=True)),
            "verified_outcome": outcome,
            "summary": f"Step {idx} action={step.get('action', 'noop')} progressed={progressed} hud_ok={hud_ok}",
            "recorded_at": rec_iso, "expires_at": exp_iso,
        }
        receipts.append(receipt)
        if memory_store is not None:
            result = am.record_entry(memory_store, receipt, now=rec_iso)
            if result.get("recorded") is True:
                persisted += 1
            else:
                persistence_errors.extend(result.get("errors") or [f"unrecorded_step:{idx}"])

    vision_audit = gp.detect_stale_vision(steps)
    if softlock_detected:
        faults.append("softlock_progression_stall")
    if hud_failures:
        faults.append("hud_parity_mismatch")
    if not vision_audit["passed"]:
        faults.extend(vision_audit["errors"])

    minimized: dict[str, Any] | None = None
    if faults:
        def _repro(candidate: list[dict[str, Any]]) -> bool:
            if softlock_detected:
                streak = 0
                for s in candidate:
                    streak = 0 if s.get("progressed", False) else streak + 1
                    if streak >= stall_threshold:
                        return True
                return False
            if vision_audit["action_history_overrides_vision"]:
                return bool(gp.detect_stale_vision(candidate)["action_history_overrides_vision"])
            if hud_failures and hud_spec is not None:
                return any(
                    not gp.audit_hud_parity(
                        Path(str(s["frame_path"])), s["state"] if isinstance(s.get("state"), dict) else {}, hud_spec
                    )["passed"]
                    for s in candidate if s.get("frame_path")
                )
            return bool(vision_audit.get("stale_observation_events")
                        and gp.detect_stale_vision(candidate).get("stale_observation_events"))
        minimized = delta_minimize_tape(steps, _repro, max_duration_s=max_repro_seconds, tick_hz=tick_hz)

    if persistence_errors:
        faults.append("receipt_persistence_failed")
    passed = not faults
    return {
        "schema_version": SCHEMA_VERSION, "cycle_stages": list(EIGHT_STEP_CYCLE), "objective": objective,
        "verdict": "PASS" if passed else "FAIL", "passed": passed, "steps_executed": len(steps),
        "receipts_recorded": persisted if memory_store is not None else len(receipts),
        "receipts_persisted": persisted, "persistence_errors": persistence_errors,
        "softlock_detected": softlock_detected, "hud_failures": hud_failures,
        "vision_audit": vision_audit, "faults": faults, "minimized_repro": minimized,
    }


def _format_markdown(command: str, payload: dict[str, Any]) -> str:
    passed = payload.get("passed") or (payload.get("reproduced") and payload.get("within_budget"))
    verdict = payload.get("verdict") or ("PASS" if passed else "FAIL")
    lines = [f"# Closed-Loop Playtester `{command}`: {verdict}"]
    if payload.get("reproduced") and payload.get("within_budget") is False:
        lines.append("- Reproduction exceeded the duration budget")
    for key in ("faults", "failed_points", "errors", "failing_stages"):
        lines.extend(f"- `{key}`: {item}" for item in (payload.get(key) or []))
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="closed_loop_playtester.py",
        description="8-step closed-loop gameplay verifier with 6-point Health Potion Oracle, UniGameBench, 4-stage GameBench, and 10s tape delta minimization.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p1 = sub.add_parser("self-test", help="Run deterministic golden baseline and 6 deliberate fault injections via gameplay_benchmark_ext.")
    p1.add_argument("--format", choices=("json", "markdown"), default="json")

    p2 = sub.add_parser("run-potion-oracle", help="Execute 6-point Health Potion Oracle from a JSON run specification.")
    p2.add_argument("--spec", type=Path, required=True)
    p2.add_argument("--tolerance", type=float, default=None)
    p2.add_argument("--format", choices=("json", "markdown"), default="json")

    p3 = sub.add_parser("minimize-tape", help="Delta-minimize a failing input tape JSON to <= 10s deterministic repro.")
    p3.add_argument("--tape", type=Path, required=True)
    p3.add_argument("--target-fault", required=True)
    p3.add_argument("--max-seconds", type=float, default=10.0)
    p3.add_argument("--tick-hz", type=float, default=10.0)
    p3.add_argument("--format", choices=("json", "markdown"), default="json")

    p4 = sub.add_parser("score-stages", help="Score decoupled 3AGameFactory-GameBench 4-stage production report JSON.")
    p4.add_argument("--report", type=Path, required=True)
    p4.add_argument("--pass-floor", type=float, default=0.75)
    p4.add_argument("--format", choices=("json", "markdown"), default="json")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "self-test":
        from scripts.gameplay_benchmark_ext import run_fault_injection_suite
        res = run_fault_injection_suite()
        ok = bool(res["passed"])
    elif args.command == "run-potion-oracle":
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        res = verify_health_potion_oracle(
            before_state=spec["before_state"], after_state=spec["after_state"], reloaded_state=spec["reloaded_state"],
            before_frame=Path(spec["before_frame"]), after_frame=Path(spec["after_frame"]), reloaded_frame=Path(spec["reloaded_frame"]),
            hud_spec=spec["hud_spec"], feedback_events=spec.get("feedback_events") or [],
            save_reload_ok=bool(spec.get("save_reload_ok", True)), tolerance=args.tolerance,
        )
        ok = bool(res["passed"])
    elif args.command == "minimize-tape":
        raw = json.loads(args.tape.read_text(encoding="utf-8"))
        tape = raw["tape"] if isinstance(raw, dict) and isinstance(raw.get("tape"), list) else raw
        fault_key = str(args.target_fault)
        res = delta_minimize_tape(
            tape, lambda cand: any(fault_key in (s.get("faults") or []) or s.get("fault") == fault_key for s in cand),
            max_duration_s=args.max_seconds, tick_hz=args.tick_hz,
        )
        ok = bool(res["reproduced"] and res["within_budget"])
    else:
        raw = json.loads(args.report.read_text(encoding="utf-8"))
        scores = raw["stages"] if isinstance(raw, dict) and isinstance(raw.get("stages"), dict) else raw
        res = score_gamefactory_4_stage(scores, pass_floor=args.pass_floor)
        ok = bool(res["passed"])
    print(_format_markdown(args.command, res) if args.format == "markdown" else json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
