#!/usr/bin/env python3

from __future__ import annotations

import argparse
import heapq
import json
import math
from pathlib import Path
import random
import sys
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.jump_physics import _simulate_jump_apex

SCHEMA_VERSION = "1.0.0"


def _finite_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        num = float(val)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _strict_bool(val: Any) -> bool | None:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low == "true":
            return True
        if low == "false":
            return False
    return None


def _solve_linear_system(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    mat = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(mat[r][col]))
        if abs(mat[pivot][col]) < 1e-15:
            raise ValueError("Singular matrix in absorbing Markov chain")
        mat[col], mat[pivot] = mat[pivot], mat[col]
        div = mat[col][col]
        for j in range(col, n + 1):
            mat[col][j] /= div
        for r in range(n):
            if r != col and abs(mat[r][col]) > 1e-18:
                factor = mat[r][col]
                for j in range(col, n + 1):
                    mat[r][j] -= factor * mat[col][j]
    return [mat[i][n] for i in range(n)]


def pity_prob_at_pull(
    pull_num: int,
    *,
    base_rate: float,
    soft_pity_start: int,
    hard_pity: int,
    soft_pity_step: float | None = None,
) -> float:
    if pull_num >= hard_pity:
        return 1.0
    if pull_num < soft_pity_start:
        return base_rate
    if soft_pity_step is not None:
        return min(1.0, base_rate + soft_pity_step * (pull_num - soft_pity_start + 1))
    span = max(1, hard_pity - soft_pity_start + 1)
    step = (1.0 - base_rate) / span
    return min(1.0, base_rate + step * (pull_num - soft_pity_start + 1))


def solve_markov_pity(
    *,
    base_rate: float,
    soft_pity_start: int,
    hard_pity: int,
    soft_pity_step: float | None = None,
    monte_carlo_trials: int = 50000,
    seed: int = 42,
) -> dict[str, Any]:
    if type(monte_carlo_trials) is not int or monte_carlo_trials <= 0:
        raise ValueError("monte_carlo_trials must be a positive integer")
    if not (0.0 < base_rate <= 1.0):
        raise ValueError("base_rate must be in (0, 1]")
    if hard_pity < 1 or soft_pity_start < 1 or soft_pity_start > hard_pity:
        raise ValueError("Require 1 <= soft_pity_start <= hard_pity")
    if soft_pity_step is not None and (not math.isfinite(soft_pity_step) or soft_pity_step < 0.0):
        raise ValueError("soft_pity_step must be finite and >= 0")

    n = hard_pity
    expected_vec = [0.0] * n
    for s in range(n - 1, -1, -1):
        p_hit = pity_prob_at_pull(
            s + 1,
            base_rate=base_rate,
            soft_pity_start=soft_pity_start,
            hard_pity=hard_pity,
            soft_pity_step=soft_pity_step,
        )
        next_t = expected_vec[s + 1] if s + 1 < n else 0.0
        expected_vec[s] = 1.0 + (1.0 - p_hit) * next_t
    expected_pulls = expected_vec[0]
    consolidated_rate = 1.0 / expected_pulls

    surv = 1.0
    cdf = 0.0
    q50 = q90 = q99 = hard_pity
    found50 = found90 = found99 = False
    for k in range(1, hard_pity + 1):
        p_hit = pity_prob_at_pull(
            k,
            base_rate=base_rate,
            soft_pity_start=soft_pity_start,
            hard_pity=hard_pity,
            soft_pity_step=soft_pity_step,
        )
        pmf_k = surv * p_hit
        cdf += pmf_k
        surv *= 1.0 - p_hit
        if not found50 and cdf >= 0.50:
            q50, found50 = k, True
        if not found90 and cdf >= 0.90:
            q90, found90 = k, True
        if not found99 and cdf >= 0.99:
            q99, found99 = k, True

    rng = random.Random(seed)
    total_mc_pulls = 0
    max_observed = 0
    for _ in range(monte_carlo_trials):
        pulls = 0
        while True:
            pulls += 1
            p_hit = pity_prob_at_pull(
                pulls,
                base_rate=base_rate,
                soft_pity_start=soft_pity_start,
                hard_pity=hard_pity,
                soft_pity_step=soft_pity_step,
            )
            if rng.random() < p_hit:
                break
        total_mc_pulls += pulls
        if pulls > max_observed:
            max_observed = pulls

    mc_mean = total_mc_pulls / monte_carlo_trials
    rel_err = abs(mc_mean - expected_pulls) / max(1e-9, expected_pulls)
    mc_rel_tol = 0.015
    valid = (max_observed <= hard_pity) and (rel_err < mc_rel_tol)

    return {
        "schema_version": SCHEMA_VERSION,
        "valid": valid,
        "base_rate": base_rate,
        "soft_pity_start": soft_pity_start,
        "soft_pity_step": soft_pity_step,
        "hard_pity": hard_pity,
        "expected_pulls": round(expected_pulls, 6),
        "analytical_expected_pulls": round(expected_pulls, 6),
        "mc_mean": round(mc_mean, 6),
        "consolidated_rate": round(consolidated_rate, 6),
        "quantiles": {"p50": q50, "p90": q90, "p99": q99},
        "monte_carlo": {
            "trials": monte_carlo_trials,
            "mean_pulls": round(mc_mean, 6),
            "max_observed_pull": max_observed,
            "relative_error_pct": round(rel_err * 100.0, 4),
        },
    }


def compute_prd_constant(target_p: float, *, tol: float = 1e-9) -> dict[str, Any]:
    if not (0.0 < target_p <= 1.0):
        raise ValueError("target_p must be in (0, 1]")

    def expected_p(c: float) -> float:
        max_n = int(math.ceil(1.0 / c))
        surv = 1.0
        exp_n = 0.0
        for n in range(1, max_n + 1):
            pn = min(1.0, c * n)
            exp_n += n * surv * pn
            surv *= 1.0 - pn
        return 1.0 / exp_n

    lo, hi = (1.0, 1.0) if target_p == 1.0 else (1e-12, target_p)
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if expected_p(mid) < target_p:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    c_val = 0.5 * (lo + hi)
    return {
        "target_probability": target_p,
        "prd_constant_c": round(c_val, 9),
        "max_dry_streak_n": int(math.ceil(1.0 / c_val)),
        "achieved_probability": round(expected_p(c_val), 9),
    }


def _can_spend(target: int, prices: list[int]) -> bool | None:
    smallest = prices[0]
    if any(target % price == 0 for price in prices):
        return True
    best = {0: 0}
    pending = [0]
    while pending:
        spent = heapq.heappop(pending)
        if spent != best[spent % smallest]:
            continue
        for price in prices[1:]:
            total = spent + price
            if total > target:
                break
            if (target - total) % smallest == 0:
                return True
            residue = total % smallest
            if total < best.get(residue, target + 1):
                if len(best) >= 100_000 and residue not in best:
                    return None
                best[residue] = total
                heapq.heappush(pending, total)
    return False


def audit_economy_ruleset(doc: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    extra: dict[str, Any] = {}

    for tbl in doc.get("drop_tables", []):
        tid = str(tbl.get("id", "table"))
        raw_weights = [item.get("probability", 0.0) for item in tbl.get("entries", [])]
        weights = [_finite_float(w) for w in raw_weights]
        if any(w is None or w < 0.0 for w in weights):
            errors.append(f"drop_table '{tid}': negative or non-finite probability detected")
        else:
            mass = sum(w for w in weights if w is not None)
            if not math.isfinite(mass) or abs(mass - 1.0) > 1e-6:
                errors.append(f"drop_table '{tid}': probability mass {mass:.8f} != 1.0")

    if "drop_weights" in doc and doc["drop_weights"] is not None:
        dw = doc["drop_weights"]
        if not isinstance(dw, dict) or not dw:
            errors.append("drop_weights must be a non-empty object mapping item -> probability")
        else:
            vals = [_finite_float(v) for v in dw.values()]
            if any(w is None or w < 0.0 for w in vals):
                errors.append("drop_weights: negative or non-finite weight detected")
            else:
                dw_mass = sum(w for w in vals if w is not None)
                extra["drop_weights_sum"] = round(dw_mass, 8)
                if not math.isfinite(dw_mass) or abs(dw_mass - 1.0) > 1e-6:
                    errors.append(f"drop_weights: probability mass {dw_mass:.8f} != 1.0")

    edges = doc.get("conversions", [])
    nodes = sorted({e["from"] for e in edges} | {e["to"] for e in edges})
    if nodes and edges:
        dist = {n: 0.0 for n in nodes}
        for _ in range(len(nodes) - 1):
            for e in edges:
                r = float(e["rate"])
                if r <= 0:
                    continue
                w = -math.log(r)
                if dist[e["from"]] + w < dist[e["to"]] - 1e-12:
                    dist[e["to"]] = dist[e["from"]] + w
        for e in edges:
            r = float(e["rate"])
            if r > 0 and dist[e["from"]] - math.log(r) < dist[e["to"]] - 1e-9:
                errors.append(
                    f"Positive-sum arbitrage loop detected involving conversion {e['from']} -> {e['to']} (rate={r})"
                )
                break

    for idx, item in enumerate(doc.get("items", [])):
        if not isinstance(item, dict):
            continue
        if "buy_cost" in item and "salvage_value" in item:
            iname = str(item.get("name", item.get("id", f"item_{idx}")))
            buy_c = _finite_float(item["buy_cost"])
            salv_v = _finite_float(item["salvage_value"])
            if buy_c is None or buy_c <= 0:
                errors.append(f"item '{iname}': buy_cost={item['buy_cost']!r} must be finite > 0")
            elif salv_v is None or salv_v < 0:
                errors.append(f"item '{iname}': salvage_value={item['salvage_value']!r} must be finite >= 0")
            elif salv_v >= buy_c:
                errors.append(
                    f"Positive/free-loop salvage arbitrage on item '{iname}': salvage_value ({salv_v}) >= buy_cost ({buy_c})"
                )

    pity_src: dict[str, Any] | None = None
    if "base_rate" in doc and "hard_pity" in doc:
        pity_src = doc
    elif isinstance(doc.get("pity"), dict) and "base_rate" in doc["pity"] and "hard_pity" in doc["pity"]:
        pity_src = doc["pity"]
    elif isinstance(doc.get("gacha"), dict) and "base_rate" in doc["gacha"] and "hard_pity" in doc["gacha"]:
        pity_src = doc["gacha"]

    if pity_src is not None:
        try:
            hp = int(pity_src["hard_pity"])
            sp = int(pity_src.get("soft_pity_start", pity_src.get("soft_pity", hp)))
            sp_step_raw = pity_src.get("soft_pity_step")
            sp_step = float(sp_step_raw) if sp_step_raw is not None else None
            trials = pity_src.get("monte_carlo_trials", 20000)
            pity_res = solve_markov_pity(
                base_rate=float(pity_src["base_rate"]),
                soft_pity_start=sp,
                hard_pity=hp,
                soft_pity_step=sp_step,
                monte_carlo_trials=int(trials) if isinstance(trials, str) else trials,
                seed=int(pity_src.get("seed", 42)),
            )
            extra["expected_pulls"] = pity_res["expected_pulls"]
            extra["analytical_expected_pulls"] = pity_res["analytical_expected_pulls"]
            extra["mc_mean"] = pity_res["mc_mean"]
            extra["consolidated_rate"] = pity_res["consolidated_rate"]
            extra["markov_pity"] = pity_res
            if not pity_res["valid"]:
                errors.append(
                    f"Markov pity Monte Carlo parity failed (analytical={pity_res['analytical_expected_pulls']}, mc={pity_res['mc_mean']})"
                )
        except (TypeError, ValueError) as exc:
            errors.append(f"Invalid Markov pity specification: {exc}")

    tiers = doc.get("progression_tiers", [])
    prev_t: float | None = None
    for tier in tiers:
        lvl = tier.get("level")
        cost = float(tier.get("cost", 0.0))
        income = float(tier.get("income_per_session", 0.0))
        if income <= 0:
            errors.append(f"progression tier {lvl}: income_per_session must be > 0")
            continue
        t_val = cost / income
        if prev_t is not None and prev_t > 0 and (t_val / prev_t) > 3.0:
            errors.append(
                f"progression tier {lvl}: vertical progression wall spike T(n)={t_val:.2f} (> 3x prior tier {prev_t:.2f})"
            )
        prev_t = t_val

    if "projected_faucets" in doc and "projected_sinks" in doc:
        faucets = float(doc["projected_faucets"])
        sinks = float(doc["projected_sinks"])
        if faucets > 0:
            ratio = sinks / faucets
            if not (0.95 <= ratio <= 1.05):
                errors.append(f"Projected Sink/Faucet ratio {ratio:.4f} outside healthy [0.95, 1.05] band")

    bundles = [int(b) for b in doc.get("currency_bundles", [])]
    prices = sorted({int(p) for p in doc.get("store_item_prices", []) if int(p) > 0})
    if bundles and prices:
        g = math.gcd(*prices)
        norm_prices = [p // g for p in prices]
        for b in bundles:
            if b <= 0:
                continue
            if b % g != 0:
                errors.append(
                    f"EU CPC 2025 leftover-currency trap: bundle {b} leaves unspendable remainder against store item prices {prices}"
                )
                continue
            target = b // g
            spendable = _can_spend(target, norm_prices)
            if spendable is None:
                errors.append(f"Bundle {b} spendability unverified: search limit exceeded")
            elif not spendable:
                errors.append(
                    f"EU CPC 2025 leftover-currency trap: bundle {b} cannot be spent to zero using store item prices {prices}"
                )

    result: dict[str, Any] = {"schema_version": SCHEMA_VERSION, "valid": len(errors) == 0, "errors": errors}
    result.update(extra)
    return result


def audit_3cs_spec(doc: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    has_velocity = doc.get("jump_velocity") is not None
    has_gravity = doc.get("gravity") is not None
    if has_velocity != has_gravity:
        errors.append("jump_velocity and gravity must be supplied together")
    has_jump_physics = has_velocity and has_gravity

    if "coyote_ms" in doc or not has_jump_physics:
        coyote = _finite_float(doc.get("coyote_ms", 0.0))
        if coyote is None or not (80.0 <= coyote <= 120.0):
            errors.append(f"coyote_ms={doc.get('coyote_ms')!r} outside studio [80, 120] ms forgiveness window")
    if "jump_buffer_ms" in doc or not has_jump_physics:
        jbuf = _finite_float(doc.get("jump_buffer_ms", 0.0))
        if jbuf is None or not (100.0 <= jbuf <= 150.0):
            errors.append(f"jump_buffer_ms={doc.get('jump_buffer_ms')!r} outside studio [100, 150] ms buffer window")

    if "hitstop_ms" in doc and doc["hitstop_ms"] is not None:
        top_hs = _finite_float(doc["hitstop_ms"])
        if top_hs is None or not (0.0 <= top_hs <= 200.0):
            errors.append(f"hitstop_ms={doc['hitstop_ms']!r} outside studio [0, 200] ms hitstop range")

    tick_hz = int(doc.get("fixed_tick_hz", doc.get("fixed_hz", 60)))
    if tick_hz not in (30, 60, 120):
        errors.append(f"fixed_tick_hz={tick_hz} must be 30, 60, or 120 Hz")
    dt_ms = 1000.0 / float(max(1, tick_hz))

    for act in doc.get("actions", []):
        name = str(act.get("name", "action"))
        phases: dict[str, float] = {}
        for phase in ("windup_ms", "active_ms", "recovery_ms"):
            val = _finite_float(act.get(phase))
            if val is None or val < 0:
                errors.append(f"action '{name}': missing, non-finite or negative {phase}")
            else:
                phases[phase] = val
        if "hitstop_ms" in act and act["hitstop_ms"] is not None:
            hs = _finite_float(act["hitstop_ms"])
            if hs is None or not (0.0 <= hs <= 200.0):
                errors.append(f"action '{name}': hitstop_ms={act['hitstop_ms']!r} outside studio [0, 200] ms range")
        cancel = _finite_float(act.get("cancel_open_ms", 0.0))
        total = sum(phases.values())
        if cancel is None or cancel < 0.0:
            errors.append(f"action '{name}': cancel_open_ms must be finite and nonnegative")
        elif len(phases) == 3 and cancel > total:
            errors.append(f"action '{name}': cancel_open_ms ({cancel}) exceeds total duration ({total})")
        if "active_ms" in phases and phases["active_ms"] < dt_ms - 0.01:
            errors.append(f"action '{name}': active_ms ({act.get('active_ms')}) < 1 fixed tick ({dt_ms:.2f} ms @ {tick_hz} Hz)")

    token_cfg = doc.get("aggression_tokens", {})
    if token_cfg:
        cap = int(token_cfg.get("pool_cap", 0))
        requested = [int(x) for x in token_cfg.get("enemy_token_costs", [])]
        if cap <= 0:
            errors.append("aggression_tokens.pool_cap must be > 0")
        else:
            for idx, cost in enumerate(requested):
                if cost <= 0:
                    errors.append(f"aggression_tokens.enemy_token_costs[{idx}]={cost} must be > 0")
                elif cost > cap:
                    errors.append(
                        f"aggression_tokens.enemy_token_costs[{idx}]={cost} exceeds pool_cap={cap} (enemy permanently starved)"
                    )
            concurrent = token_cfg.get("concurrent_grants")
            if isinstance(concurrent, list):
                total_granted = sum(int(x) for x in concurrent)
                if total_granted > cap:
                    errors.append(
                        f"aggression_tokens invariant breached: sum(concurrent_grants)={total_granted} > pool_cap={cap}"
                    )

    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "valid": False,
        "errors": errors,
        "fixed_tick_dt_ms": round(dt_ms, 3),
    }

    if has_jump_physics:
        jv = _finite_float(doc["jump_velocity"])
        grav = _finite_float(doc["gravity"])
        raw_fixed_ts = doc.get("fixed_timestep", True)
        fixed_ts = _strict_bool(raw_fixed_ts)
        if fixed_ts is None:
            errors.append(f"fixed_timestep={raw_fixed_ts!r} must be a boolean")
            fixed_ts = False
        raw_rates = doc.get("render_rates_hz", [30, 60, 120])
        render_rates = [int(r) for r in raw_rates if not isinstance(r, bool) and int(r) > 0]
        if jv is None or not (jv > 0.0):
            errors.append(f"jump_velocity={doc['jump_velocity']!r} must be finite > 0")
        if grav is None or not (grav < 0.0):
            errors.append(f"gravity={doc['gravity']!r} must be finite < 0 (downward acceleration)")
        if not render_rates:
            errors.append("render_rates_hz must contain at least one positive refresh rate")
        if jv is not None and grav is not None and jv > 0.0 and grav < 0.0 and render_rates and tick_hz > 0:
            apex_by_hz: dict[str, float] = {}
            for hz in render_rates:
                apex_by_hz[str(hz)] = round(
                    _simulate_jump_apex(jv, grav, render_hz=hz, fixed_tick_hz=tick_hz, fixed_timestep=fixed_ts),
                    4,
                )
            apex_vals = list(apex_by_hz.values())
            min_a, max_a = min(apex_vals), max(apex_vals)
            drift_pct = ((max_a - min_a) / max(1e-9, max_a)) * 100.0
            ref_apex = apex_by_hz.get("60", apex_vals[0])
            result["fixed_timestep"] = fixed_ts
            result["jump_apex_m"] = ref_apex
            result["apex_by_hz"] = apex_by_hz
            result["max_apex_drift_pct"] = round(drift_pct, 4)
            if fixed_ts is False:
                errors.append(
                    f"Frame-rate-dependent physics detected: fixed_timestep=False produces variable jump apex across {render_rates} Hz (drift={drift_pct:.2f}%)"
                )
            if not math.isfinite(drift_pct) or drift_pct > 2.0:
                errors.append(
                    f"Jump apex frame-rate drift {drift_pct:.2f}% exceeds <= 2.0% invariance ceiling ({apex_by_hz})"
                )

    result["valid"] = len(errors) == 0
    return result


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="economy_systems_harness.py", description="Markov pity, arbitrage, PRD & 3Cs fixed-tick verifier CLI.")
    sub = p.add_subparsers(dest="command", required=True)

    mp = sub.add_parser("markov-pity", help="Solve exact Markov pity fundamental matrix & verify via Monte Carlo.")
    mp.add_argument("--base-rate", type=float, required=True)
    mp.add_argument("--soft-pity", type=int, required=True)
    mp.add_argument("--hard-pity", type=int, required=True)
    mp.add_argument("--soft-pity-step", type=float, default=None)
    mp.add_argument("--trials", type=int, default=50000)
    mp.add_argument("--seed", type=int, default=42)

    ae = sub.add_parser("audit-economy", help="Audit drop tables, arbitrage loops, Markov pity, T(n) curve & EU CPC bundles.")
    ae.add_argument("ruleset_json", type=Path)

    pr = sub.add_parser("prd-constant", help="Compute exact Pseudo-Random Distribution C constant for probability p.")
    pr.add_argument("--prob", type=float, required=True)

    a3 = sub.add_parser("audit-3cs", help="Audit 3Cs timing, jump-apex invariance & combat action-envelope JSON.")
    a3.add_argument("spec_json", type=Path)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "markov-pity":
        if args.trials <= 0:
            print(json.dumps({"valid": False, "errors": ["--trials must be positive"]}, indent=2))
            return 1
        res = solve_markov_pity(
            base_rate=args.base_rate,
            soft_pity_start=args.soft_pity,
            hard_pity=args.hard_pity,
            soft_pity_step=args.soft_pity_step,
            monte_carlo_trials=args.trials,
            seed=args.seed,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-economy":
        doc = json.loads(args.ruleset_json.read_text(encoding="utf-8"))
        res = audit_economy_ruleset(doc)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "prd-constant":
        res = compute_prd_constant(args.prob)
        print(json.dumps(res, indent=2))
        return 0
    if args.command == "audit-3cs":
        doc = json.loads(args.spec_json.read_text(encoding="utf-8"))
        res = audit_3cs_spec(doc)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
