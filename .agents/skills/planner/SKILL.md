---
name: planner
description: Create a self-contained, file-disjoint, mutation-verified plan.md after intent alignment, reviewed cold by a fresh sub-agent before a fresh lead takes over.
---

# Planner Skill (7-Part Kem + Cognition + OpenAI Harness Protocol)

## When to Invoke vs. Skip — Simplicity-First Gate (Anthropic / Kem)
*(Note: ETH Zurich `arXiv:2602.11988` motivates keeping `AGENTS.md <= 120` lines without repo tours; the 1–2 vs. `>=3` file planning threshold below is the Simplicity-First Gate from Anthropic / Kem.)*
- **Skip `planner` (Fast Path):** Trivial, localized **1–2 file** bugfixes or tweaks with no schema, layer-boundary, or multi-step risk. Still commit/checkpoint before live-editor binary edits, log **repro steps + expected vs actual**, prove root cause via read-only log/source inspection **before** editing, run the repo's deterministic verification commands, and revert to the last clean commit after 2 consecutive failures rather than stacking a 3rd blind fix.
- **Invoke `planner` (2-Session Path):** Any task touching **`>=3` files**, crossing architectural layers, altering public contracts/schemas/build configs, or executing multi-checkpoint refactors.

Invoke **in the same session immediately after intent alignment**, once the user confirms your playback of their goal. Write **zero** product code during planning.

## Part 1 — The Goal
Write the goal as a user story and list binary, machine-checkable acceptance criteria (ACs). For refactors or rehabs, record baseline metrics (test counts, linter baseline count, scan totals) verbatim in Section 1 so the final Blind Evaluator has an immutable before-snapshot. If any requirement, constraint, or edge case is unclear, stop and ask the user before planning.

## Part 2 — Read First (Dependency & Exemplar Mapping)
Read all code, docs, manifests, linters, and patterns this work touches before writing the plan. For each symbol or file you plan to change, determine what depends on it (including inbound JSON manifests, engine sidecars, and dynamic/reflection references).
List in `plan.md`:
- Exact files the builder must read first (`file:line` + why)
- Exact repo skill paths or **portable logical skill IDs** (e.g., `blender-asset-qa`, `meshoptimizer`, or `gamedev-pipeline-router` query results — never hardcode personal home directory paths into committed files)
- **Golden Exemplars to copy (`file:line`)** so fresh workers imitate clean repo idioms instead of inventing patterns or copying legacy slop

*Rule: A cold agent that has never seen this repository must be able to execute from `plan.md` alone.*

## Part 3 — Tasks (Adaptive Concurrency, File-Disjoint Ownership & Bounded Waves)
Split work into tasks by file ownership and coupling:
- **Parallelizable tasks:** Every task owns its files exclusively — **no two parallel tasks in the same checkpoint share a file**.
- **Tightly coupled cross-file logic (Cognition Rule):** When implicit design decisions span multiple files (e.g., shared physics + animation state machine + input bindings, or cross-file interface refactors), keep them in **one serialized task** rather than splitting across parallel writers.
- **Bounded brownfield waves:** Cap cleanup or migration checkpoints to `<=15–20` files per checkpoint so diffs remain reviewable and baseline ratchets stay verifiable.
- **Read-only discovery:** Fan out read-only sub-agents freely for broad search/analysis.

For every task, write:
1. Exact owned file(s) and exact change
2. Canonical Golden Exemplar to copy (`file:line`)
3. Known pitfalls, active Engine Non-Destruction rules, and relevant portable skill ID (if any)
4. Exact deterministic verification command + single-fault mutation proof command and baseline test count
5. Parallel wave group (`Parallel Wave XA` / `Serial after XA+XB`) or explicit serial dependency reason

- **Shared-Checkout Max-3 & M0 Cut Order**: For child-game waves, prefer sharing one local checkout (`max 3` active writers on strictly disjoint globs, with only the lead committing and opening one tested PR to `staging` per batch) rather than spawning redundant per-thread worktrees/CI runs; record a numbered Contingency Cut Order (`1->5`) in M0 `brief.json` before locking scope.

## Part 4 — Checkpoints
Group tasks into atomic, runnable checkpoints. Each checkpoint delivers a self-contained working increment and names the full verification commands (run separately, never chained with bare `&&` so commands work identically in PowerShell 5.1 and POSIX shells).
- Execute **one checkpoint at a time**: workers finish -> Lead audits ownership & diffs -> verify -> path-scoped commit -> log SHA & evidence into `plan.md` -> next checkpoint.
- Serialize steps whose output changes line numbers or baselines before downstream steps that record `file:line` references.

## Part 5 — How It Runs (Fresh Lead Orchestration Contract)
Copy these exact rules into `plan.md` for the fresh Lead session:
- Read `plan.md` in full before acting; confirm dedicated working branch (never `main`/`master`/`develop`/`release/*`) and clean pre-session recovery commit/shelve (mandatory before any live MCP or binary `.uasset`/`.umap` edit).
- **Zero Product Edits by Lead & Protected-Path Unlock Rule:** Lead writes **NO** product, test, linter, or skill code. Lead ONLY updates `plan.md`, runs verification/git inspection commands, and creates commits. Because `.rehab-lint.json`, `.rehab-baseline.json`, `.claude/settings.json`, `.pre-commit-config.yaml`, `tools/rehab`, locked tests/specs, and canonical `AGENTS.md`/`GEMINI.md` are locked in `protected_paths` against workers — and Claude Code `PreToolUse` hooks inherit session startup env rather than in-session `export` — perform Lead-only protected-path actions (`AGENTS.md`/`GEMINI.md` exemplar updates, commit-time `--ratchet-baseline`, or reverting rogue protected-file diffs) in a **separate Lead/human terminal outside Claude Code's worker hook** (never launch a worker-spawning session with `REHAB_ROLE=lead`). Workers MUST NEVER set `REHAB_ROLE=lead`.
- At each checkpoint, dispatch parallel tasks simultaneously with strict briefs naming: scope, **owned files and ONLY those**, exemplar `file:line`, zero-slop comment rule, active Engine Non-Destruction rules, proof command, report format, and **explicit ban on setting `REHAB_ROLE=lead`, writing to Git (read-only inspection is allowed), editing `plan.md`, touching `protected_paths`, or weakening existing tests**.
- **Primary Cross-Harness Read-Write Guard:** After EVERY worker returns, Lead runs `git status --porcelain` and `git diff --name-only`. Immediately reject/revert (with `REHAB_ROLE=lead` when reverting a protected path) any edit outside the worker's owned files or inside protected paths (`.rehab-lint.json`, `.rehab-baseline.json`, `.claude/settings.json`, `.pre-commit-config.yaml`, `tools/rehab`, locked tests, specs, canonical `AGENTS.md`/`GEMINI.md`).
- **Sole Committer (Path-Scoped Only) & Explicit Baseline Ratchet:** After all checkpoint tests and read-only full-repo lint checks pass, run `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json --ratchet-baseline` (`python3` on macOS/Linux; in a separate Lead/human terminal when Claude Code `PreToolUse` locks `.rehab-baseline.json`) **ONLY at checkpoint commit time** (NEVER inside worker hooks!) to shrink `.rehab-baseline.json` strictly downward, then commit ONLY via `git add -- <explicit-owned-files>` — NEVER `git add -A` or `git add .`.
- **Dynamic Amendment:** If anything unplanned surfaces, record it in `plan.md` BEFORE dispatching a worker.
- **Concrete Handoff Cap:** Stop and hand off to a fresh Lead session when harness context reaches **~50% OR after at most 2 checkpoints / 8 worker dispatches (whichever comes first)**. Write exact next checkpoint and state into `plan.md` before stopping.

## Part 6 — The Proof (Zero-Trust + Worker Mutation Testing + Blind E2E)
- Map every AC to an automated test **plus an exact 1-line deliberate mutation** that must make that test or linter fail.
- Include full build, typecheck, native linter, and read-only `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json` commands (`python3` on macOS/Linux; pass `--ratchet-baseline` ONLY at checkpoint commits with `REHAB_ROLE=lead`, never in worker hooks or blind evaluation; plus `blender-asset-qa` / `gltfpack` checks for 3D/animation deliverables).
- **Mutation Testing Without Breaking Lead Zero-Edit:** Dedicated verification workers (or a self-contained automated mutation test script) execute each 1-line break, capture the failing exit code and rule/test error, apply the **exact reverse edit** (never `git reset`), and confirm green pass. Lead verifies the actual diffs, mutation logs, and clean `git status` independently.
- Before every commit: Lead inspects the **actual modified files** and `git diff` (sub-agent reports are unverified claims). Any mismatch, unauthorized file touch, narrative comment slop, or lint/baseline regression returns to the owning worker.
- Before final completion: run ONE **clean-context Blind Evaluator** (no worker reasoning traces) through real user entry points and verification commands to verify ACs and regression paths before archiving `plan.md`.

## Part 7 — Cold Review & Hand Over
Pass the completed `plan.md` to a **fresh read-only sub-agent**. It reads `plan.md` cold and returns findings on five checks only:
1. **Goal Fit:** Does the plan serve every approved user requirement and AC?
2. **Completeness:** Are all files, verification commands, inbound manifest updates, and mutation proofs explicit?
3. **Isolation & Safety:** Are file ownership boundaries strictly disjoint, existing tests locked, commits path-scoped (`git add --`), and Lead zero-edit respected?
4. **Engine Non-Destruction & Ratchet Safety:**
   - **Unity:** Are `.meta` sidecars, asset GUIDs, `[SerializeField]` / `[FormerlySerializedAs]`, Inspector callbacks, and `.asmdef` boundaries preserved?
   - **Unreal Engine 5:** Are UHT macros (`UCLASS`/`UPROPERTY`/`UFUNCTION`), UHT `ToolTip` comments, Blueprint-exposed symbols, and `*.Build.cs` dependencies (including `"EnhancedInput"` for C++ input safety) preserved?
   - **Godot 4:** Are `.tscn`/`.tres`/`.uid` sidecars, `@export` fields, `##` doc comments, and string-dispatch targets (`call`/`call_deferred`/`connect`) preserved?
   - **Web / Dynamic Runtimes:** Are dynamic `import()`, glob loaders, and public asset manifests preserved?
   - **Ratchet & Quarantine:** Does the plan respect `.rehab-baseline.json` downward ratchet compliance and quarantine unreferenced candidates outside engine roots instead of blind-deleting them?
5. **First-Time Buildability:** Can a fresh Lead build and verify it first time without guesswork?

Write every finding and fix **directly into `plan.md`** (never chat only). Hand the saved plan to a fresh isolated lead automatically where supported. Otherwise provide a self-contained handoff.

## Raw Starting Material
- Start from the user-confirmed goal playback, active project constraints in `PRODUCTION.md` and `GEMINI.md`, current studio state in `studio/WORKBOARD.md` and `handoff.md`, and immutable before-snapshot metrics (test totals, `.rehab-baseline.json` counts, and repository audit output).
- Map every touched file, inbound manifest or schema dependency, active engine non-destruction invariant (Godot, Unity, Unreal Engine 5, Web, Blender, and pinned `tools/` submodules), and Golden Exemplar (`file:line`) before decomposing tasks.

## Unprompted Expert Practices
- **Enforce the 2-Session Simplicity Gate**: Skip `plan.md` for localized 1–2 file tweaks with zero schema or contract risk; invoke `planner` immediately after intent alignment for `>=3` files, cross-layer edits, or multi-checkpoint refactors, writing zero product code during planning.
- **Protect Engine Assets & Submodules**: Keep `.meta`/GUIDs, `.tscn`/`.tres`/`.uid` sidecars, UHT macros/tooltips, dynamic imports, and `tools/` submodules untouched; quarantine unreferenced asset candidates outside engine roots rather than blind-deleting them.
- **Apply Zero-Slop Comments & Portable Skill IDs**: Follow `GEMINI.md` (`## Code Comments`) and `scripts/comment_rules.ts` (single-line `WHY(<kind>):` comments only; zero narration comments, block comments, docstrings, or lint suppressions) and reference skills by portable logical IDs instead of personal workstation paths.
- **Keep Verification Cross-Shell & Ratchet-Safe**: List verification commands separately without bare `&&` chaining (compatible with Windows PowerShell 5.1 and POSIX shells), keep worker runs read-only against `.rehab-baseline.json`, and run `--ratchet-baseline` only at checkpoint commits in a separate Lead terminal.

## Verify
- **External Ground-Truth Oracles**: Run each verification command separately and confirm exit code `0`:
  - `python scripts/check_repository.py`
  - `node scripts/comment_rules.ts --strict .`
  - `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`
