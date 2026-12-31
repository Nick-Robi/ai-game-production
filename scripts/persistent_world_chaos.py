#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import persistent_world_sim as pws

SCHEMA_VERSION = "1.0.0"


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(p * len(ordered)) - 1))
    return round(ordered[idx], 3)


def run_drill(
    *,
    seed: int = 42,
    reconnect_burst: int = 25,
    players: int = 12,
    work_dir: Path | None = None,
) -> dict[str, Any]:
    rng = random.Random(seed)
    tmp_ctx = tempfile.TemporaryDirectory(prefix="pw-chaos-") if work_dir is None else None
    try:
        root = Path(tmp_ctx.name) if tmp_ctx is not None else Path(work_dir)
        cluster = pws.PersistentWorldCluster(root)
        latencies_ms: list[float] = []
        acknowledged: dict[str, dict[str, Any]] = {}
        expected_gold: dict[str, int] = {}
        expected_items: dict[str, list[str]] = {}

        hero_id = "player-000"
        for idx in range(max(2, players)):
            pid = f"player-{idx:03d}"
            start_x = 15.0 + (idx % 5) * 10.0
            lease = cluster.spawn_player(pid, x=start_x)
            expected_gold[pid] = 0
            expected_items[pid] = []
            reward = 50 + rng.randint(0, 25)
            ikey = f"spawn-grant-{pid}"
            t0 = time.perf_counter()
            cluster.mutate_entity(pid, lease.owner_zone, lease.fencing_token, ikey, gold_reward=reward, xp_delta=10, add_item="starter_compass")
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            expected_gold[pid] += reward
            expected_items[pid].append("starter_compass")
            acknowledged[ikey] = {"entity_id": pid, "gold": reward}

        cluster.snapshot()

        old_hero_lease = cluster.state.leases.current(hero_id)
        t0 = time.perf_counter()
        new_hero_lease = cluster.handoff_entity(hero_id, 115.0)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        border_key = "zone-b-quest-01"
        t0 = time.perf_counter()
        cluster.mutate_entity(
            hero_id, new_hero_lease.owner_zone, new_hero_lease.fencing_token, border_key,
            new_x=122.0, gold_reward=125, xp_delta=40, add_item="zone_b_relic",
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        expected_gold[hero_id] += 125
        expected_items[hero_id].append("zone_b_relic")
        acknowledged[border_key] = {"entity_id": hero_id, "gold": 125}

        zombie_rejected = 0
        zombie_accepted = 0
        try:
            cluster.mutate_entity(
                hero_id, old_hero_lease.owner_zone, old_hero_lease.fencing_token,
                "zombie-dupe-01", gold_reward=500, add_item="duped_sword",
            )
            zombie_accepted += 1
        except pws.StaleFencingTokenError:
            zombie_rejected += 1

        peer_id = "player-001"
        crash_triggered = False
        try:
            cluster.handoff_entity(peer_id, 130.0, crash_after_prepare=True)
        except RuntimeError:
            crash_triggered = True

        r0 = time.perf_counter()
        recovered = pws.PersistentWorldCluster(root)
        recovery_info = recovered.recover_from_crash()
        rto_ms = round((time.perf_counter() - r0) * 1000.0, 3)

        recovered_peer_lease = recovered.state.leases.current(peer_id)
        try:
            recovered.mutate_entity(peer_id, pws.ZONE_A, 1, "zombie-post-crash", gold_reward=300)
            zombie_accepted += 1
        except pws.StaleFencingTokenError:
            zombie_rejected += 1

        post_crash_key = "zone-b-post-recovery-peer"
        recovered.mutate_entity(
            peer_id, recovered_peer_lease.owner_zone, recovered_peer_lease.fencing_token,
            post_crash_key, gold_reward=75, xp_delta=20, add_item="recovered_token",
        )
        expected_gold[peer_id] += 75
        expected_items[peer_id].append("recovered_token")
        acknowledged[post_crash_key] = {"entity_id": peer_id, "gold": 75}

        deduplicated_retries = 0
        attempts = max(1, reconnect_burst)
        hypothetical_limit = max(10, attempts // 2)
        hero_cur = recovered.state.leases.current(hero_id)
        for _ in range(attempts):
            t0 = time.perf_counter()
            res = recovered.mutate_entity(
                hero_id, hero_cur.owner_zone, hero_cur.fencing_token, border_key,
                new_x=122.0, gold_reward=125, xp_delta=40, add_item="zone_b_relic",
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            if res.get("deduplicated"):
                deduplicated_retries += 1

        lost_writes = 0
        duplicated_rewards = 0
        for pid, exp_g in expected_gold.items():
            actual_g = int(recovered.state.balances.get(pid, 0))
            if actual_g < exp_g:
                lost_writes += 1
            elif actual_g > exp_g:
                duplicated_rewards += 1
            if recovered.state.entities[pid]["inventory"] != expected_items[pid]:
                lost_writes += 1
        for ikey in acknowledged:
            if ikey not in recovered.state.idempotency:
                lost_writes += 1

        ledger_check = pws.verify_ledger_conservation(
            recovered.state.ledger, recovered.state.balances, recovered.state.initial_supply,
        )
        pop_balance = pws.evaluate_population_balance(
            {pws.ZONE_A: {"ccu": 145, "tick_ms": 28.4}, pws.ZONE_B: {"ccu": 40, "tick_ms": 11.2}},
            max_ccu_per_zone=100, max_tick_ms=25.0,
        )

        errors: list[str] = []
        if not crash_triggered:
            errors.append("mid_handoff_crash_not_exercised")
        if zombie_rejected < 2 or zombie_accepted != 0:
            errors.append(f"zombie_write_guard_failed:rejected={zombie_rejected}:accepted={zombie_accepted}")
        if deduplicated_retries != attempts:
            errors.append("reconnect_storm_idempotency_mismatch")
        if lost_writes != 0:
            errors.append(f"lost_acknowledged_writes:{lost_writes}")
        if duplicated_rewards != 0:
            errors.append(f"duplicated_rewards:{duplicated_rewards}")
        if not ledger_check["valid"]:
            errors.extend(ledger_check["errors"])
        if recovered_peer_lease.owner_zone != pws.ZONE_B:
            errors.append("interrupted_handoff_not_completed")
        if not pop_balance["rebalance_triggered"]:
            errors.append("population_balancer_failed_to_trigger")

        passed = not errors
        server_hourly_usd = 0.24
        cost_per_ccu_hour_usd = round(server_hourly_usd / max(1, players), 6)
        return {
            "schema_version": SCHEMA_VERSION,
            "verdict": "PASS" if passed else "FAIL",
            "passed": passed,
            "seed": seed,
            "players": max(2, players),
            "reconnect_burst": attempts,
            "zombie_writes_rejected": zombie_rejected,
            "zombie_writes_accepted": zombie_accepted,
            "deduplicated_retries": deduplicated_retries,
            "throttled_reconnects": 0,
            "hypothetical_throttled_reconnects": max(0, attempts - hypothetical_limit),
            "lost_acknowledged_writes": lost_writes,
            "duplicated_rewards": duplicated_rewards,
            "rpo_events": lost_writes,
            "rto_ms": rto_ms,
            "recovery": recovery_info,
            "ledger_conservation": ledger_check,
            "population_balance": pop_balance,
            "telemetry": {
                "p50_ms": _pct(latencies_ms, 0.50),
                "p95_ms": _pct(latencies_ms, 0.95),
                "cost_per_ccu_hour_usd": cost_per_ccu_hour_usd,
            },
            "errors": errors,
        }
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()


def reconcile_world(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        payload = {}
    ledger = payload.get("ledger")
    balances = payload.get("balances")
    initial_supply = payload.get("initial_supply")
    if not isinstance(ledger, list) or not isinstance(balances, dict) or initial_supply is None:
        return {"schema_version": SCHEMA_VERSION, "verdict": "FAIL", "passed": False, "errors": ["invalid_reconciliation_payload"]}
    res = pws.verify_ledger_conservation(ledger, balances, initial_supply)
    return {"schema_version": SCHEMA_VERSION, "verdict": "PASS" if res["valid"] else "FAIL", "passed": bool(res["valid"]), **res}


def _format_markdown(command: str, payload: dict[str, Any]) -> str:
    lines = [f"# Persistent World Chaos `{command}`: {payload['verdict']}"]
    if command == "run-drill":
        lines.append(
            f"- Zombie Rejected: `{payload['zombie_writes_rejected']}` | Dupes: `{payload['duplicated_rewards']}` "
            f"| Lost Writes: `{payload['lost_acknowledged_writes']}` | RTO: `{payload['rto_ms']} ms`"
        )
    for err in payload.get("errors") or []:
        lines.append(f"- ERROR: `{err}`")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="persistent_world_chaos.py",
        description="Two-zone persistent-world chaos drill (handoff crash, fencing tokens, reconnect storm, WAL recovery, ledger reconciliation).",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p1 = sub.add_parser("run-drill", help="Execute two-zone handoff crash, zombie write, reconnect storm, WAL recovery, and conservation drill.")
    p1.add_argument("--seed", type=int, default=42)
    p1.add_argument("--reconnect-burst", type=int, default=25)
    p1.add_argument("--players", type=int, default=12)
    p1.add_argument("--format", choices=("json", "markdown"), default="json")

    p2 = sub.add_parser("reconcile", help="Audit a double-entry persistent-world ledger JSON for debit/credit conservation and idempotency.")
    p2.add_argument("--ledger", type=Path, required=True)
    p2.add_argument("--format", choices=("json", "markdown"), default="json")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "run-drill":
        res = run_drill(seed=args.seed, reconnect_burst=args.reconnect_burst, players=args.players)
    else:
        raw = json.loads(args.ledger.read_text(encoding="utf-8"))
        res = reconcile_world(raw)
    print(_format_markdown(args.command, res) if args.format == "markdown" else json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
