---
name: gc-sweeper
description: Bounded, non-destructive post-milestone garbage collection, anti-slop cleanup, deduplication, baseline ratcheting, and doc-gardening pass on a dedicated gc branch.
---

# Garbage Collection & Doc-Gardening Sweeper (OpenAI Harness Pattern)

Run after every 2–3 milestones (or on a recurring schedule) in a **fresh session** so codebase entropy never compounds into patterns future agents imitate.

## Hard Safety Rules
- **Dedicated Branch & Clean Tree Preflight (Mandatory):**
  1. Run `git status --porcelain`. If ANY dirty or untracked files exist, **STOP** and ask the user to commit or stash first.
  2. Run `git branch --show-current`. **Refuse to run directly on `main`, `master`, `develop`, or `release/*`.** If the output is empty (**detached `HEAD`**), do NOT edit detached — STOP and confirm the base commit with the user, or cleanly create the dedicated branch from `HEAD`: `git checkout -b gc/<YYYY-MM-DD>`.
  3. Ensure `.rehab-tmp/` is excluded in the path returned by `git rev-parse --git-path info/exclude` (worktree/submodule safe — never hardcode `.git/info/exclude` and never commit `.rehab-tmp/`), and remove `.rehab-tmp/` before the final commit.
- **Strict Non-Destruction Rule (Quarantine, Never Blind-Delete):**
  - **NEVER** autonomously delete "orphaned assets", Unity `.meta`/GUID sidecars or `[SerializeField]`/Inspector callbacks, UE5 UHT macros/`ToolTip` comments/Blueprint-exposed symbols, Godot `.tscn`/`.tres`/`.uid` sidecars or string-dispatch (`call`/`connect`) targets, reflection/DI targets, dynamic imports, or unreferenced files.
  - Move verified dead-code or unreferenced file candidates to `.archive/gc-quarantine/<YYYY-MM-DD>/` **outside engine asset roots** (never under `Assets/`, `Content/`, `res://`, `public/`, etc.) and write a concise `QUARANTINE-MANIFEST.md` inside that folder recording each file's original path and reason for human sign-off.
- **No Ad-Hoc Monolith Splitting:** **NEVER** split `>400 LOC` monolith files ad-hoc during a GC pass — log them as a scoped refactor candidate for `/planner` instead!
- **Behavior-Preserving & Bounded:** Cap each GC session to `<=15` touched files in small, reviewable, atomic commits. Never alter public API contracts or weaken tests.
- **Path-Scoped Commits Only:** Stage files explicitly with `git add -- <file-1> <file-2> ...` — **NEVER** use `git add -A` or `git add .`.
- **Green Before & Green After:** Confirm the full test suite and linters pass BEFORE editing anything and AFTER every single commit; revert immediately if any test regresses.

## Execution Sequence

### 1. Run Deterministic Scanners & Baseline Check First
Run each command separately and confirm exit code `0` (PowerShell 5.1 & POSIX safe — do not chain with bare `&&`; use `python` on Windows and `python3` on macOS/Linux):
1. `python tools/rehab/repo_rehab_scan.py . --out-dir .rehab-tmp`
2. `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json` *(read-only pre-check — do NOT pass `--ratchet-baseline` yet)*
3. Native repo linters, typecheckers, and full test suite (verify green BEFORE making any edits).

### 2. Prioritize High-Signal Entropy Targets (Bounded `<=15` Files Per Pass)
Work strictly in this priority order:
1. **Comment Slop Purge:** Remove AI narration comments (`// Initialize...`, `# Loop through...`), ASCII banners, and commented-out code blocks. Strictly preserve public docstrings (`///`, `/**`, `"""`, `##`), UE5 UHT tooltips directly above macros, and `WHY:` / `INVARIANT:` / `SAFETY:` tags.
2. **Copy-Paste Deduplication (GitClear Defense):** For flagged 10+ line duplicated logic clusters across files, extract ONE clean shared helper matching a Golden Exemplar and update callers (serialize tightly coupled edits per the Cognition Rule).
3. **Architectural Boundary & Type Leaks:** Fix backward layer imports (`ARCH-001`), shipping boundary leaks (`ARCH-002`), and untyped/`any` leaks. Log oversized monoliths (`>400 LOC`, `SLOP-002`) for a dedicated `/planner` session rather than splitting them inline.
4. **Dead Code & Unreferenced File Quarantine:** Quarantine verified unreferenced helpers/scripts/stale root plans (never engine assets or reflection-bound symbols!) into `.archive/gc-quarantine/<YYYY-MM-DD>/` (outside engine asset roots) with `QUARANTINE-MANIFEST.md` for human approval.
5. **Doc & Skill Gardening:**
   - Because canonical `AGENTS.md` (or `GEMINI.md` in studio repos) and `.rehab-baseline.json` are locked in `protected_paths` against worker hooks (and Claude Code `PreToolUse` hooks inherit session startup env rather than in-session `export`), perform doc-gardening edits to `AGENTS.md`/`GEMINI.md` and `--ratchet-baseline` from a **separate Lead/human terminal** (or a dedicated single-agent GC session started with `REHAB_ROLE=lead` that spawns zero workers).
   - Verify the repo's canonical context doc (`AGENTS.md`, or `GEMINI.md` in studio canonical repos) stays **`<=120` lines**, contains zero hardcoded personal paths, and every listed CLI command & Golden Exemplar `file:line` resolves accurately.
   - Verify non-canonical harness files (`CLAUDE.md`, `GEMINI.md`/`AGENTS.md`, `.cursorrules`) remain thin shims (`<=10` lines).
   - Audit any newly added unvetted repo skill (including its inbound manifest references in `.agents/skills.json`, workflows, or scripts) and flag it for user review rather than letting skills accumulate silently.

### 3. Ratchet Baseline Strictly Downward & Graduate Repeated Mistakes
- **ONLY AFTER** cleanup passes all tests and native linters, run the baseline ratchet (from a Lead/human terminal when Claude Code `PreToolUse` locks `.rehab-baseline.json`; `python` on Windows, `python3` on macOS/Linux):
  `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json --ratchet-baseline`
  Verify exit code `0` and that the total baseline entry count **strictly decreased** (never commit a baseline increase and never run `--ratchet-baseline` before tests are green!).
- If you cleaned up the **same class of mistake twice**, do NOT add prose bloat to `AGENTS.md` — graduate it into a deterministic check in `tools/rehab/anti_slop_lint.py`, the native linter, or a structural unit test with a remediation-embedded message.

### 4. Final Verification, Cleanup & Report
1. Remove `.rehab-tmp/`.
2. Run build, unit/integration tests, native linters, and read-only `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json` (`python3` on macOS/Linux) independently and verify exit code `0`.
3. Stage and commit ONLY explicitly owned files via `git add -- <files>`.
4. Output a terse summary: branch name, files touched, baseline ratchet delta (`before -> after`), quarantined candidates (if any), logged monoliths for `/planner`, graduated lint rules, and exact verification outputs.

## Raw Starting Material
- Start from a clean working tree on a dedicated `gc/<YYYY-MM-DD>` branch, the current `.rehab-baseline.json` anti-slop baseline, fresh scanner output from `tools/rehab/repo_rehab_scan.py`, and active repository invariants in `GEMINI.md` and `scripts/comment_rules.ts`.
- Confirm engine boundaries (`game/` for Godot 4.7+, Unity 6, UE5, Web, or Custom) and the 66 pinned authoring submodules under `tools/` (never edit inside submodules or copy them into `game/`) before selecting `<=15` bounded cleanup targets.

## Unprompted Expert Practices
- **Enforce Studio Comment Discipline**: Align comment cleanup with the studio comment policy in `GEMINI.md` and `scripts/comment_rules.ts` — remove narration comments, ASCII banners, commented-out code, block comments, JSDoc, Python docstrings, and lint suppressions while keeping single-line `WHY(<kind>): <fact>` rationales and engine-mandated Godot `##` docstrings or UE5 UHT tooltips intact.
- **Protect Engine Assets & Submodules**: Never delete unreferenced engine assets, `.meta`/`.uid` sidecars, serialized/reflection bindings, or files inside `tools/` submodules; quarantine verified dead-code candidates outside engine asset roots under `.archive/gc-quarantine/<YYYY-MM-DD>/` with `QUARANTINE-MANIFEST.md`.
- **Keep Edits UTF-8 & Windows-Safe**: Write modified files as UTF-8 without BOM (never PowerShell `>`, `Out-File`, or `Set-Content -Encoding UTF8`), write shared JSON ledgers with `ensure_ascii=False` so untouched Unicode never creates bogus merge conflicts, run verification commands separately rather than chaining with bare `&&`, and ratchet `.rehab-baseline.json` downward only from a Lead/human session after all checks pass.
- **Reversible Branch Archival & Submodule Hygiene**: Archive retired prototype branches as self-contained `git bundle` files with SHA-256 manifests before deleting refs; verify patch portability non-destructively via a temp `GIT_INDEX_FILE` (`git read-tree` -> `git apply --cached` -> `git apply --reverse`); hydrate targeted submodules with `GIT_LFS_SKIP_SMUDGE=1` and `git -c core.longpaths=true submodule update --init --checkout --depth 1 --jobs 8` (remember linked Git worktrees keep private `.git/worktrees/<wt>/modules/` copies).

## Verify
- **External Ground-Truth Oracles**: Run each command separately and confirm exit code `0`:
  - `python scripts/check_repository.py`
  - `node scripts/comment_rules.ts --strict .`
  - `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`
