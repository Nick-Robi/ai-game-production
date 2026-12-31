---
name: persistent-world-engineer
description: Opt-in multi-zone persistent-world and MMO backend engineering covering spatial zone ownership, 2-phase authority handoff, monotonic fencing tokens, append-only WAL and durable snapshots, reconnect-storm idempotency, and double-entry world ledger conservation (`scripts/persistent_world_sim.py`, `scripts/persistent_world_chaos.py`). Strictly gated behind `features: ["persistent_world"]` so offline single-player games inherit zero persistent-world overhead. Not for offline single-player saves (`game-data-architecture`) or 2-4P match rollback (`netcode-backend-engineer`).
---

# Persistent-World & Multi-Zone Authority Engineering

## Scope
- Opt-in shared studio workflow owned by `netcode_backend_engineer`, co-owned by `account_engineer`, with independent review by `security_engineer`, `qa_lead`, and `release_engineer`.
- Strictly gated behind `features: ["persistent_world"]` in `PRODUCTION.md` and `scripts/game_guard.py`; offline single-player games and 2-4P match-based games inherit zero persistent-world skills, scripts, or runtime overhead.
- Governs multi-zone spatial partitioning (`zone-a`/`zone-b`), Area of Interest (AoI) filtering, ghost border proxies, 2-phase zone authority handoff, monotonic fencing tokens, append-only WAL + periodic durable world snapshots, reconnect-storm throttling/idempotency, dynamic population balancing, and post-outage double-entry economic reconciliation.

## Raw Starting Material
- Start from `PRODUCTION.md` declaring `features: ["persistent_world"]`, explicit spatial zone boundary maps, target CCU per zone, RPO/RTO ceilings (`rpo_events == 0`), per-client downlink kbps budgets, monotonic lease tables, and raw append-only WAL / double-entry ledger transaction streams.
- Keep `Nakama` scoped to accounts, lobbies, social state, and single-node rooms while isolating seamless multi-zone authoritative world simulation into dedicated zone shards orchestrated via `Agones` fleets.
- Refuse to ship any cross-zone transfer or persistent world store lacking fencing-token enforcement, idempotency keys, and crash-after-commit WAL replay drills.

## Unprompted Expert Practices
- **Monotonic Fencing Tokens Against Split-Brain Zombies**: Assign every entity lease a strictly increasing integer `fencing_token` on acquisition and handoff. Storage, WAL append, and double-entry ledger writers MUST reject any write carrying `token < current_fencing_token` so deposed or partitioned old-zone servers can never duplicate items or corrupt world state.
- **2-Phase Zone Authority Handoff (`PREPARE -> COMMIT`)**: Flush dirty entity state to durable WAL and freeze source-zone writes in `PREPARE`, then atomically advance the lease `fencing_token` to the destination zone and append `HANDOFF_COMMIT` before releasing ownership. Crash recovery replays or completes interrupted handoffs cleanly without dual ownership.
- **WAL + Periodic Durable Snapshots (`RPO == 0`)**: Flush and `fsync` checksummed WAL records before acknowledging client mutations, pair them with atomic periodic world snapshots to bound recovery RTO, and test cold crash recovery after mid-handoff kills.
- **Reconnect-Storm Idempotency & Backpressure (Diablo II:R Lesson)**: Key every client mutation and reward grant by `(entity_id, idempotency_key)` plus payload SHA-256 fingerprint, returning cached results on duplicate retries, rejecting payload mismatches, and pacing reconnect bursts with token-bucket queues.
- **Double-Entry World Economic Conservation**: Record every reward, trade, and sink as balanced `(debit_account, credit_account, currency, amount)` journal rows so post-outage reconciliation proves `SUM(debit) == SUM(credit)`, `0` negative balances, and `0` duplicated rewards.
- **Dynamic Population Balancing & Border Ghosts**: Replicate read-only ghost proxies across spatial border halo strips while keeping writes single-owner, and trigger overflow shard splits before zone tick-time or CCU budgets saturate.

## CLI Workflow (`scripts/persistent_world_chaos.py`)

```bash
python scripts/persistent_world_chaos.py run-drill --seed 42 --reconnect-burst 25 --players 12 --format json
python scripts/persistent_world_chaos.py reconcile --ledger ledger.json --format json
```

- `run-drill`: Runs the end-to-end two-zone (`zone-a -> zone-b`) handoff, mid-handoff server crash, stale zombie-zone write rejection, reconnect-storm deduplication, WAL + snapshot recovery, dynamic population balance check, and latency/cost-per-CCU telemetry.
- `reconcile`: Independently audits a double-entry world ledger JSON for debit/credit conservation, duplicate idempotency keys, and negative-balance anomalies.

## Verify
- **External Ground-Truth Oracles**: `scripts/persistent_world_chaos.py` (`run-drill` proving `zombie_writes_accepted == 0`, `duplicated_rewards == 0`, `lost_acknowledged_writes == 0`, `rpo_events == 0`, and `SUM(debit) == SUM(credit)`; `reconcile` exiting non-zero on ledger imbalance, negative balance, or duplicate idempotency key), `scripts/test_persistent_world.py` (including proof that `scripts/game_guard.py` excludes `persistent-world-engineer` from offline single-player games), and `scripts/check_repository.py`.
- Independent acceptance review by `security_engineer` (fencing-token split-brain rejection and idempotency payload checks), `qa_lead` (crash recovery and zero-dupe replay), and `release_engineer` (RTO/RPO bounds, Agones graceful drain, and cost-per-CCU-hour envelopes).
