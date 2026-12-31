---
name: agent-memory-engineer
description: Evidence-backed episodic and semantic agent memory anchored to commit SHA, build ID, evidence SHA-256 digests, TTL expiry, contradiction invalidation, and RSIGames-Play / Lumine 2 action receipts (`scripts/agent_memory.py`). Use when recording verified run history, querying build-scoped memories, invalidating stale lessons on SHA drift, or auditing memory integrity. Not for player save files (`game-data-architecture`) or RAM profiling (`performance-optimization`).
---

# Evidence-Backed Agent Memory Engineering

## Scope
- Shared studio workflow owned by `production_orchestrator`, co-owned by `autonomous_qa_engineer`, `studio_curator`, and `engine_harness_engineer`, with independent review by `qa_lead` and `security_engineer`.
- Governs structured episodic memory (`action_receipt`, `episodic_outcome`) and corroborated `semantic_fact` stores via `scripts/agent_memory.py`, preventing hallucinated self-notes, stale cross-commit lessons, blind-playtester spoiler leaks, and cross-project contamination.
- Strictly separate from player gameplay saves (`game-data-architecture`) and runtime RAM/VRAM profiling (`performance-optimization`).

## Raw Starting Material
- Start from raw authoritative execution evidence: exact Git `commit_sha`, `build_id`, canonical scope key (`project.engine.subsystem`), exact `source_command`, CRLF->LF normalized 64-hex `evidence_sha256` digest of captured stdout/artifact/screenshot bytes, authoritative `verified_outcome` (`PASS`, `FAIL`, or `HOLD`), and explicit ISO-8601 UTC `expires_at` TTL timestamps.
- Refuse to ingest raw unverified prose notes, agent self-assessments lacking evidence digests, or records missing build provenance.
- Keep worker trial-and-error logs quarantined on disk and distill only bounded verified summaries (`<= 1,500` tokens) into coordinator memory.

## Unprompted Expert Practices
- **RSIGames-Play Authoritative Outcome Logging (`arXiv:2612.17004`)**: Log what the engine and external verifier confirmed actually happened after an action rather than what the agent intended to do.
- **Lumine 2 Long-Horizon Episodic Indexing (`arXiv:2612.02332`)**: Pair a bounded short-term working window with indexed milestone outcomes so long multi-quest playtests retain verified state without unbounded prompt bloat.
- **Blind-Playtester Spoiler Isolation (`blind_isolated_roles`)**: Enforce `blind_isolated_roles: ["playtester_casual_newcomer"]` on every `query --role <role>` call so blind FTUE playtesters receive `isolated: true` with empty entries and never leak prior studio spoiler memory.
- **Cross-OS LF Evidence Hashing & Unicode-Safe Ledgers**: Normalize `\r\n -> \n` before computing `evidence_sha256` and serialize JSON with `ensure_ascii=False` so Windows and Linux worktrees produce identical digests and clean diffs.
- **Automatic Build-Revision & Contradiction Invalidation**: Exclude any episodic record whose `commit_sha` or `build_id` no longer matches the active build under test, and immediately flip older active `PASS` records on the same `(scope, topic)` to `invalidated` whenever a newer verified `FAIL` receipt lands.
- **Corroborated Semantic Promotion Only**: Allow `semantic_fact` entries only when linked to explicit `governing_files` and at least two independent `corroborating_receipts`.

## CLI Workflow (`scripts/agent_memory.py`)

```bash
python scripts/agent_memory.py record --store memory.json --entry receipt.json
python scripts/agent_memory.py query --store memory.json --scope studio.godot.hud --commit-sha abc1234 --role autonomous_qa_engineer
python scripts/agent_memory.py invalidate --store memory.json --scope studio.godot.hud --reason refactor
python scripts/agent_memory.py audit --store memory.json --commit-sha abc1234
```

- `record`: Validates mandatory provenance and SHA-256 fields, rejects unverified notes, applies contradiction-triggered invalidation on `FAIL`, and writes atomically (`ensure_ascii=False`).
- `query`: Returns active, non-expired, scope-isolated entries matching the active `commit_sha`/`build_id` ordered by recency, returning `isolated: true` and `entries: []` for any role in `blind_isolated_roles`.
- `invalidate`: Marks matching entries invalidated or prunes expired TTL records cleanly.
- `audit`: Scans the entire memory store for poisoned entries, invalid digests, expired rows, stale commits, and uncorroborated semantic promotions.

## Verify
- **External Ground-Truth Oracles**: `scripts/agent_memory.py` (`record` rejecting unverified/unhashed self-notes, `query` isolating `playtester_casual_newcomer` and auto-excluding expired/stale-SHA/cross-project entries, `invalidate` retiring stale entries atomically, and `audit` failing closed on poisoned or uncorroborated stores), `scripts/test_agent_memory.py`, and `scripts/check_repository.py`.
- Independent acceptance review by `qa_lead` (invalidation accuracy, blind-role isolation, and contradiction precedence) and `security_engineer` (scope isolation, digest validation, and memory-poisoning rejection).
