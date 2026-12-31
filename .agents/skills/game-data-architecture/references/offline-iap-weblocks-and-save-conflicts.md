# Crash-Safe Offline IAP Billing, Web Locks Single-Writer Persistence, Trusted-MAC Save Conflicts & Core-Loop Invariants

> Progressive-disclosure production reference for `game_data_architecture`, `account_engineer`, `economy_designer`, `systems_designer`, and `game_programmer`. Covers `$0`-backend client-first IAP safety, zero-trust save parsing, browser/WebView single-writer locks, cloud conflict lineage, and core-loop numerical integrity.

---

## 1. Eleven-Point Crash-Safe Offline / Client-First IAP Protocol (`$0` v1 Backend)

When a v1 game ships without a backend purchase ledger, enforce all 11 invariants to eliminate double-charges, lost grants, corrupt overwrites, and retroactive credit exploits:

1. **Shared Rehearsal / Practice Eligibility Guard**: Drive shop UI disablement AND checkout refusal from one shared guard whenever rehearsal or sandbox/practice mode is active.
2. **Absent vs Corrupt Save Distinction**: Distinguish absent storage (`null`) from unreadable/corrupt non-null bytes — never overwrite a corrupt save with defaults during pre-billing checks.
3. **Two-Write Grant-Neutral Persistence Readiness Probe**: Before calling the payment provider:
   - Validate grant payload schema and size cap in memory.
   - **Write #1**: Rewrite the exact prior stored bytes untouched to prove storage writability.
   - **Write #2**: Stage a **pending item ID marker** (zero entitlement grant!) to the metadata key. If Write #2 fails, prior bytes stay intact; if the provider explicitly rejects, restore the prior bytes.
4. **Strict Synchronous Receipt Validation**: Accept *only* synchronous `true` or `{ok: true}` (with no pending flag and not a thenable `typeof r.then === 'function'`); reject exceptions, partial objects, and unresolved promises.
5. **Idempotent Pending-Marker Crash & Finalization Lock**: On post-crash reload with an unconfirmed pending marker, block both repeated charge and repeated grant until resolved. If a balance/slot debit succeeded and the final metadata write failed, retain the pending marker, preserve the earned benefit, and block new commands until ownership persists.
6. **Non-Retroactive Entitlement Timestamping**: Record the completed watch/cycle index at receipt time so newly purchased passive bonuses never pay retroactively for cycles elapsed before purchase.
7. **Bounded Reserve Vault Overflow**: Route regeneration ticks into the ordinary bar first, then overflow into a bounded reserve vault, preserving fractional remainders until both bars reach capacity.
8. **Read-Only Shallow-Copy Previews**: Compute purchase/vault previews on a shallow copy of live metadata — suppressing disk writes alone still mutates live in-memory timers.
9. **Verified Storage Debit Before Paid Entry**: Confirm the debit write survives storage before opening paid content; on thrown or silently dropped writes, preserve the reserve and present Retry.
10. **Detach-Validate-Commit Cache Edits**: Mutate and validate metadata on a detached candidate before publishing to the live cache.
11. **Deterministic RNG Rollback on Command Refusal**: Restore prior PRNG state whenever command acquisition fails so refused retries cannot advance randomness.

---

## 2. Strict Save Envelopes, Trusted-MAC 3-Choice Cloud Conflicts & Web Locks

### Zero-Trust Save Envelope & Atomic Disk Swap
- **Canonical Encoding & Hard Bounds**: Canonical JSON (`sort_keys=True`, `allow_nan=False`), `MAX_JSON_DEPTH = 16`, strict `MAX_ENVELOPE_BYTES`, and explicit array caps validated on **both write and read** (a validly signed primary save with an illegal array length must recover `.bak` without overwriting `.bak`).
- **Strict Parsing Defenses**: Reject duplicate keys (`object_pairs_hook`), non-finite numbers (`NaN`/`Infinity`), CPython 4301-digit oversized-integer `ValueError`, and banned PII keys (`email`, `ip_address`, `idfa`, `gaid`, `gps_coords`, `auth_token`). Validate strict `^[0-9a-f]{64}$` ASCII hex before calling `hmac.compare_digest`.
- **Forward Compatibility & Authority Marker**: Require `entitlement_cache.non_authoritative_local_mirror === true` and preserve `unknown_forward_fields` across saves for safe `N -> N-1` rollbacks.
- **OS Atomic Replace & Sidecar Guard**: Write `Primary.tmp` -> `fsync` (`Flush(true)`) -> `File.Replace(tmp, primary, bak)` with Windows sharing-violation retry (`5 x 124 ms`) and a single `MayWriteSave` guard across all save sidecars.

### Trusted-MAC 3-Choice Cloud Conflict Resolution
- Treat two saves as converged iff `(revision, sha256)` match.
- Allow automatic fast-forward **only** when a verified child->parent MAC lineage matches `(base_revision, account_id, world_id, save_slot_id)` — **never** fast-forward on revision number alone and **never** union-merge inventories (which duplicates spent items).
- Otherwise surface an explicit **3-choice conflict UI** (`keep_local`, `keep_cloud`, `fork_conflict_copy`) showing distinct human-readable progress summaries.

### Browser / WebView Single-Writer Logbook (`navigator.locks`)
- Acquire an exclusive Web Lock (`navigator.locks.request(key, {ifAvailable: true}, ...)`) held until `pagehide`; if another tab holds the lock or Web Locks is unavailable, degrade cleanly to isolated rehearsal/practice mode.
- Reload state on bfcache `pageshow` (`event.persisted === true`) so stale memory cannot overwrite newer storage; suppress storage-event ping-pong echo unless a real arrival occurred.
- Flush immediately when candidate timestamp `< last_durable_timestamp`; retain `max` regeneration anchor on backward device-clock jumps to prevent double-crediting.
- Validate numeric arrays strictly as exact own enumerable data properties (blocking `-0`, sparse holes, prototype keys, and string-key coercion).

---

## 3. Core-Loop, Economy & Pacing Integrity Rules

- **Single Model Function for Quotes & Deltas**: Never recompute discounted costs, capacity caps, or clamped deltas inside UI views; display the exact clamped delta returned by the simulation model.
- **Distinct `won` vs `settled/advanced` Flags**: A zero-net push is not a win even though it advances stage progress; sum individual split-hand deltas instead of subtracting clamped balances; detect completion from explicit authoritative outcome objects.
- **Draft-then-Commit Puzzle Settlement & Solvable Scrambles**: Execute moves on a draft board, settle once, and commit board + reward + receipt atomically. Verify procedural scrambles are neither already solved nor unsolvable, rolling back failed scramble attempts cleanly.
- **Departure Snapshot Freeze & Pre-Mutation Personal Best**: Freeze eligibility, origin, and manifest snapshots at departure launch so mid-run upgrades cannot mutate active runs; capture `priorBest` *before* mutating stats.
- **Mid-Job Upgrade ETA, Namesakes & Multi-Year Precision**:
  - Compute remaining ETA from `max(1, CycleRemaining)` when upgrades shorten `CycleTime` below elapsed ticks.
  - Disambiguate namesake NPCs/hires with middle initials past `N > 4` collisions.
  - Use fixed-point integer accumulators (e.g., `100000` units) across multi-year saves to prevent float drift.
  - Enforce zero-P2W conveyance invariants, automatic `1x` slowdown when surfacing unresponded crises, and full snapshot-restore isolation when exiting practice/sandbox sessions.
