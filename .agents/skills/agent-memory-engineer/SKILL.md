---
name: agent-memory-engineer
description: Evidence-backed episodic agent memory and action receipts for autonomous gameplay and studio agents using RSIGames-Play (`arXiv:2612.17004`) receipts and Lumine 2 (`arXiv:2612.02332`) episodic records with SHA-256 receipt-digest checks, commit-SHA eviction, TTL expiry, and receipt-conflict audits (`scripts/agent_memory.py`). Use when storing verified build/test outcomes, querying commit-scoped agent memory, expiring stale receipts after code changes, or auditing memory stores. Not for player save schemas (`game-data-architecture`), MCP scorecards (`mcp-reliability-engineer`), or telemetry lakehouses (`telemetry-analyst`).
---

# Agent Memory Engineering

## Scope
- Shared studio workflow owned by `engine_harness_engineer`, co-owned by `autonomous_qa_engineer` and `studio_curator`, with independent review by `qa_lead`, `security_engineer`, and `policy_analyst`.
- Governs evidence-backed cross-session memory stores through `scripts/agent_memory.py` so agents retain verified `action_receipt`, `episodic_outcome`, `fix_pattern`, and `failure_signature` entries without leaking unverified self-notes or stale assumptions across commits.
- Adopts clean-room RSIGames-Play (`arXiv:2612.17004`) authoritative action-outcome receipts and Lumine 2 (`arXiv:2612.02332`) structured episodic memory boundaries tracked in `studio/research_ledger.json`, without bundling unaudited upstream dependencies or media.

## Raw Starting Material
- Start from reproducible build, test, or replay artifacts with raw SHA-256 digests (`evidence_path` / `evidence_sha256`), exact Git `commit_sha` (`7-40` lowercase hex chars), `build_id`, structured `scope`/`subject_key` identifiers (for example `combat/potion` or `ui/hud`), and explicit UTC ISO-8601 `expires_at` TTL bounds.
- Keep episodic memory stores strictly separate from shipping `game/` assets and player save files; write only via atomic temp-file swaps (`os.replace`) and never commit volatile session memory caches into production builds.
- Never seed memory from prose summaries, speculative debugging hunches, or unverified self-notes lacking a real SHA-256 evidence digest and verified outcome (`pass`, `fail`, `fixed`, `reproduced`).

## Unprompted Expert Practices
- **Zero Self-Note Poisoning (Fail Closed)**: Reject any write missing a 64-hex non-placeholder `evidence_sha256` (rejecting degenerate digests such as `0`×64, `a`×64, or `f`×64), valid `commit_sha`, UTC `expires_at`, allowed `verified_outcome`, or explicit `authoritative_receipt: true` (never auto-granted when omitted; CLI `record` requires `--authoritative-receipt` or `"authoritative_receipt": true` inside `--entry` JSON, and rejects `self_note` unless strictly `false` or omitted). Whenever CLI `--evidence-path` or embedded `entry.evidence_path` is present, verify it resolves to an existing regular file whose live SHA-256 equals `evidence_sha256`, reject conflicting CLI vs embedded paths, persist the canonical resolved path, and re-verify live file digests on both `query` (excluding missing/tampered entries via `excluded_counts.tampered_evidence`) and `audit` (always failing with `evidence_file_missing` or `evidence_file_tampered`).
- **Commit-SHA Stale-Memory Exclusion**: Never inject memories produced on older code into an active session by default. Query with `--commit-sha` so entries from mismatched commits are filtered into `excluded_counts.stale_sha` unless explicitly inspecting history with `--include-invalidated`.
- **Contradiction-Triggered Revalidation**: Whenever a new verified receipt on the same `(scope, subject_key)` contradicts an active entry (`pass` vs `fail`, or `fixed` vs `reproduced`), atomically invalidate the prior entry with `contradicted_by:<new_id>` and record `supersedes` on the new receipt so agents never act on conflicting beliefs.
- **Mandatory UTC TTL Expiry**: Require every entry to carry a future timezone-aware ISO-8601 UTC `expires_at` timestamp; reject already-expired writes at record time, exclude expired entries during queries, and flag active expired entries under `audit --strict`.
- **Idempotent Duplicate Guard & Serialized Atomic Swaps**: Compare only immutable receipt fields (`kind`, `scope`, `subject_key`, `commit_sha`, `build_id`, `verified_outcome`, `evidence_sha256`, `summary`, `evidence_path`) on duplicate `id` writes so idempotent retries with refreshed timestamps succeed cleanly while mutated payloads fail closed with `duplicate_id_different_payload`, and serialize read-modify-write mutations under an atomic cross-platform lockfile (`<store>.lock`) around `fsync` + same-directory `os.replace` with null-byte and symlink guards.
- **Scoped Bulk Invalidation on Refactors**: After landing a new commit or subsystem rewrite, invalidate outdated entries via `--keep-commit-sha`, `--old-commit-sha`, `--scope`, or `--entry-id` with an explicit audit reason rather than deleting history.

## CLI Workflow

Use `scripts/agent_memory.py` to record authoritative receipts, query commit-pinned memories, invalidate stale entries, and audit store health:

```bash
python scripts/agent_memory.py record --store memory.json --entry receipt.json --evidence-path artifact.json
python scripts/agent_memory.py query --store memory.json --commit-sha <commit_sha>
python scripts/agent_memory.py invalidate --store memory.json --keep-commit-sha <commit_sha> --reason release_bump
python scripts/agent_memory.py audit --store memory.json --strict
```

- `record`: Validates and atomically appends a verified `action_receipt`, `episodic_outcome`, `fix_pattern`, or `failure_signature` (`--store`, `--entry`, `--authoritative-receipt`, `--evidence-path`, `--evidence-sha256`, `--commit-sha`, `--verified-outcome`, `--expires-at`), requiring explicit `authoritative_receipt: true` (never omitted), rejecting unverified self-notes, placeholder digests, conflicting or missing/mismatching `evidence_path` files, immutable-payload duplicate-ID rewrites, and already-expired entries while auto-invalidating contradicting active entries.
- `query`: Returns active, unexpired entries matching `--commit-sha`, prefix/exact `--scope`, and `--kind`, re-verifying live `evidence_path` digests on disk and reporting `excluded_counts` (`invalidated`, `expired`, `stale_sha`, `tampered_evidence`) unless `--include-invalidated` is requested.
- `invalidate`: Marks matching active entries `invalidated` with timestamp and `--reason` under the store lock using at least one selector (`--keep-commit-sha`, `--old-commit-sha`, `--scope`, or `--entry-id`), failing closed if no selector is supplied.
- `audit`: Verifies schema, non-string JSON type guards, live `evidence_path` integrity (`evidence_file_missing` / `evidence_file_tampered`), duplicate IDs, and active contradictions in both default and `--strict` modes, and fails closed under `--strict` when expired or `--current-commit-sha`-stale active entries remain.

## Verify
- **External Ground-Truth Oracles**: `scripts/agent_memory.py` (`record`, `query`, `invalidate`, and `audit --strict` exiting non-zero on unverified self-notes, evidence digest mismatches, stale-SHA or expired strict-audit violations, missing invalidation selectors, duplicate IDs, or active contradictions) and `scripts/check_repository.py` (validating skill frontmatter, required headings, CLI references, and absence of templates or personal paths).
- Independent acceptance review by `qa_lead` (contradiction revalidation, commit-SHA exclusion, and TTL expiry behavior), `security_engineer` (anti-poisoning fail-closed checks, digest verification, and atomic path-safety hygiene), and `policy_analyst` (clean-room paper methodology separation in `studio/research_ledger.json`).
