# Repository Rehab Plan — `ai-game-production`

- **Branch:** `rehab/2026-12-05`
- **Immutable Rollback Tag:** `pre-rehab/2026-12-05` (base `main` commit `70a243b`)
- **Canonical Context File:** `GEMINI.md` (`studio_canonical_detected = true`; hard caps `<= 120` lines AND `<= 1,200` tokens per `scripts/model_efficiency.py`)
- **Enforcement Mode:** Brownfield Ratchet Mode (`game_prod: true`)
- **Approved Gate Decisions:** Human replied `APPROVE ALL` to Session 1 Phase 2 Table A (`A1`–`A80`) and Table B (`B1`–`B6`).
- **Portable Kit Variable:** Resolve in every PowerShell 5.1 call via `$kit = if ($env:REHAB_KIT_DIR) { $env:REHAB_KIT_DIR } else { [Environment]::GetEnvironmentVariable('REHAB_KIT_DIR','User') }; if (-not $kit) { throw 'REHAB_KIT_DIR unset' }` (or `$REHAB_KIT_DIR` in POSIX). **NEVER commit personal user home paths into any repo file.**

---

## 1. The Goal & Persisted Pre-Rehab Baseline

### User Story
As the maintainer of the reusable **AI Game Production Studio** template (`ai-game-production`), I want deterministic anti-slop, layer-boundary, shipping-quarantine, protected-path, and cross-harness workflow guardrails installed in Brownfield Ratchet Mode—harmonized with the repository's existing 14 CI governance gates and stricter `scripts/comment_rules.ts` linter—alongside the `planner` and `gc-sweeper` core skills, thin shims across all harnesses, and a bounded first-party deduplication wave that eliminates all 22 first-party `SLOP-003` duplications without breaking any studio contract, test suite, or upstream submodule.

### Binary Acceptance Criteria (ACs)
- **AC-1 (Isolation, Submodules & Cleanup):** All commits land strictly on `rehab/2026-12-05` with rollback tag `pre-rehab/2026-12-05` intact; `0` edits inside any of the 65 `.gitmodules` submodules; `.rehab-tmp/` excluded via `git rev-parse --git-path info/exclude` during work and deleted in Step 5.3; completed `rehab-plan.md` archived to `.archive/rehab-plans/2026-12-05-rehab-plan.md` so zero stale root debt remains.
- **AC-2 (Canonical Context, Shims & Core Workflow Skills):** `GEMINI.md` remains `canonical_context_file`, `<= 120` lines AND `<= 1,200` estimated tokens (`len(text) <= 4800` chars per `scripts/model_efficiency.py`), passes all regex assertions in `scripts/test_comment_rules.mjs:217-227`, contains compact passive high-frequency 3D/export deltas (`.vrm` `gltfpack` ban, Unity `glTFast 6.2` banned flags `-cz`/`-ce khr`/`-tw`, Blender 5.3 slotted actions/channelbag API, `never_ship_in_game`), portable logical skill IDs, and verified Golden Exemplar `file:line` references with zero personal home paths; `AGENTS.md`, `CLAUDE.md`, and `.cursorrules` are thin shims (`<= 10` lines) pointing to `GEMINI.md`; `.agents/skills/planner/SKILL.md` and `.agents/skills/gc-sweeper/SKILL.md` are installed with studio-required sections (`Raw Starting Material`, `Unprompted Expert Practices`, `External Ground-Truth Oracles`), referenced by `production_orchestrator.md` / `studio_curator.md`, and synchronized in `wiki/SKILLS.md`, `wiki/COMMANDS_AND_SKILL_CALLS.md`, and `wiki/AGENT_CATALOG.md`.
- **AC-3 (Mechanical Guardrails & Harmonized Dual Linter):** All 4 runtime scripts (`repo_rehab_scan.py`, `anti_slop_lint.py`, `_code_lexer.py`, `guard_protected_paths.py`) are copied into `tools/rehab/`; `"tools/rehab/",` is added to `IGNORED_SUBTREES` and `".rehab-tmp"`, `".archive"` are added to `IGNORED_DIRS` in `scripts/comment_rules.ts` (and `ignored_dirs` in `scripts/studio_benchmark.py` in CP4) so `comment_rules.ts --strict .` and `studio_benchmark.py --strict` stay green without weakening first-party checks; `.rehab-lint.json` (`canonical_context_file: "GEMINI.md"`, `game_prod: true`, `layers`, `internal_prefixes`, `protected_paths`, `exclude_paths` covering 65 submodules + 22 vendored upstream skill subtrees), `.rehab-baseline.json`, `.pre-commit-config.yaml`, and `.claude/settings.json` are committed and green.
- **AC-4 (Bounded Deduplication & Downward Ratchet):** `.agents/skills/telemetry-analyst/resources/godot_telemetry_client.gd` is trimmed from `401 -> <= 400` LOC (blank lines only) in CP3A (`63 -> 62`), and all **22 first-party `SLOP-003` duplications** across the bounded 8-file CP4 wave are eliminated (`62 -> 40` baseline fingerprints: `0 SLOP-001`, `0 SLOP-003`, `40 SLOP-002` monolith caps logged for future `/planner` passes, with zero monolith line-cap growth).
- **AC-5 (Zero Regressions, Mutation Proofs & Blind Evaluation):** All 14 existing studio CI/governance checks (including `studio_benchmark.py --strict` = `100.00/100.00`, `comment_rules.ts --strict .` = `0` violations, and `comment_rules.ts --diff pre-rehab/2026-12-05 --why-only`), all 271 Python `unittest` tests, all 28 Node tests (`27 pass, 1 skipped POSIX sh on Windows`), read-only `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`, the Step 5.1 mutation proof suite (`SLOP-001`, `ARCH-001`, `ARCH-002`, `GAME-001`, `GAME-002` Unity-override proof, `GAME-003`, `GAME-004`, `guard_protected_paths.py`), and the Step 5.2 clean-context Blind Evaluator scorecard all exit `0`.

### Active Engine Non-Destruction Contract (Multi-Engine Studio Template)
- **Godot 4:** Preserve `.gd`, `.tscn`, `.tres`, `.uid` sidecars, `@export` fields, `##` doc comments, and string-dispatch targets (`call`, `call_deferred`, `connect`, `rpc`, `call_group`).
- **Unity 6:** Preserve `.cs` class-to-filename parity, `.meta` GUID sidecars, `[SerializeField]` / `[FormerlySerializedAs]`, Inspector/Animation/UnityEvent callbacks, and `.asmdef` boundaries.
- **Unreal Engine 5:** Preserve UHT macros (`UCLASS`/`UPROPERTY`/`UFUNCTION`/`USTRUCT`/`UENUM`), UHT `ToolTip` comments directly above macros, Blueprint-exposed symbols, and `*.Build.cs` dependencies.
- **Web / Three.js / Node:** Preserve dynamic `import()`, bundler magic comments (`/* @vite-ignore */`), GPU `dispose()` cleanup, and public asset manifests.
- **Python / Blender `bpy` & Submodules:** Preserve headless CLI entrypoints (`scripts/*.py`), vendored skill integrity (22 vendored skills), and all **65 read-only `.gitmodules` submodules** (`tools/3d-pipeline/*` [12], `tools/gamedev-ecosystem/*` [53] — NEVER edit inside submodules or copy into `game/`).
- **Git LFS:** Installed, `0` LFS-tracked globs (`git lfs track` empty, no `.gitattributes`).
- **Universal Quarantine Rule:** NEVER blind-delete unreferenced files or assets — quarantine candidates to `.archive/gc-quarantine/2026-12-05/` outside engine asset roots with a `QUARANTINE-MANIFEST.md` for human sign-off.

### Persisted Pre-Rehab Baseline (Immutable Before-Snapshot for Step 5.2 Blind Evaluator)

#### A. Verbatim Pre-Scan Summary (`.rehab-tmp/rehab-scan-report.json`, 65 submodules excluded)
```json
{
  "file_count": 1140,
  "excluded_submodules_count": 65,
  "global_curated_skill_count": 358,
  "repo_skills_count": 74,
  "preflight": {
    "is_git_repo": true,
    "current_branch": "rehab/2026-12-05",
    "is_protected_branch": false,
    "branch_warning": null,
    "is_dirty_working_tree": false,
    "uncommitted_changes_count": 0,
    "has_git_lfs": true,
    "has_submodules": true,
    "studio_canonical_detected": true,
    "recommended_canonical_context_file": "GEMINI.md"
  },
  "stacks": {
    "engines": ["godot"],
    "languages": {
      ".glsl": 479,
      ".js": 75,
      ".py": 62,
      ".mjs": 16,
      ".h": 2,
      ".ts": 2,
      ".gd": 1,
      ".cs": 1
    },
    "linters_found": [],
    "hooks_found": []
  },
  "context_docs": [
    { "path": "AGENTS.md", "lines": 3, "bytes": 184, "est_tokens": 46, "flags": [] },
    { "path": "CLAUDE.md", "lines": 1, "bytes": 12, "est_tokens": 3, "flags": [] },
    { "path": "GEMINI.md", "lines": 36, "bytes": 4839, "est_tokens": 1209, "flags": [] }
  ],
  "code_quality": {
    "total_code_lines": 288558,
    "total_slop_comments": 3558,
    "total_commented_code_lines": 27,
    "monoliths_over_400_loc_total": 265,
    "cross_file_duplicate_clusters": 441,
    "game_prod_hazards_total": 0
  }
}
```
*(Note: In Step 5.2, `tools/rehab/repo_rehab_scan.py` automatically loads `exclude_paths` from `.rehab-lint.json`, which excludes both the 65 submodules and the 22 vendored upstream skill subtrees; therefore compare Step 5.2's first-party metrics directly against the apples-to-apples first-party baseline in Subsection B below.)*

#### B. Apples-to-Apples First-Party Baseline (`anti_slop_lint.py` Dry-Run Excluding 65 Submodules + 22 Vendored Skills)
- **Total first-party lint violations:** **`63`** (target after CP4 ratchet: **`40`**)
  - `SLOP-001` (narration/banner/commented-out): **`0`**
  - `SLOP-002` (`>400` LOC monoliths): **`41`** (`godot_telemetry_client.gd` at `401` LOC trimmed to `<= 400` in CP3A -> **`40`** remaining monoliths logged for future `/planner` splits)
  - `SLOP-003` (10+ line duplicated blocks): **`22`** across 8 files -> target **`0`** after CP4:
    - `scripts/studio_curator.py`: `9` (lines 603, 621, 634, 636, 652, 710, 1538, 1611, 2912)
    - `scripts/asset_pipeline.py`: `6` (lines 200, 232, 254, 277, 2169, 2222)
    - `scripts/grading_rubric.py`: `3` (lines 190, 1146, 1189)
    - `scripts/comment_rules.ts`: `1` (line 993 ↔ line 953)
    - `scripts/release_compliance_pipeline.py`: `1` (line 761 ↔ `scripts/check_repository.py:58`)
    - `scripts/studio_benchmark.py`: `1` (line 39 ↔ `scripts/rig_pipeline.py:45`)
    - `scripts/test_unslop_anything.mjs`: `1` (line 13 ↔ `scripts/test_design_taste_frontend.mjs:13`)
  - `SLOP-004` / `ARCH-001` / `ARCH-002` / `GAME-001..004`: **`0`**
- **Vendored upstream skill subtrees excluded (22, matching `scripts/comment_rules.ts` `IGNORED_SUBTREES`):** `4,637` raw findings (`3,683 SLOP-001`, `224 SLOP-002`, `730 SLOP-003`) kept untouched to preserve vendored license/test/shader integrity.

#### C. Existing Studio CI & Test Suite Baseline (All Green at `70a243b`)
- `python scripts/check_repository.py`: PASS (`0` errors)
- `python scripts/done_contract.py ci-check`: `valid: true` (`14` nodes, `0` errors)
- `python scripts/wiki_sync.py index --check`: `stale: false`
- `python scripts/model_efficiency.py audit`: `valid: true` (`43` profiles)
- `python scripts/model_efficiency.py sync-agents --check`: `valid: true` (`0` drifted)
- `python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200`: `valid: true` (`GEMINI.md` = `1,200` tokens / `4,800` LF chars, `AGENTS.md` = `46`, `CLAUDE.md` = `3`, max agent = `732`)
- `python scripts/studio_orchestrator.py audit-roster --format json`: PASS (`0` errors)
- `python scripts/studio_orchestrator.py audit-pipelines --format json`: PASS (`0` errors)
- `python scripts/grading_rubric.py anchors --format json`: PASS (`0` errors)
- `python scripts/studio_curator.py check`: `PASS` (`0` P0, `0` P1, `8` P2, `1` P3; `43` agents, `71` skills, `66` linked repos)
- `python scripts/shader_vfx_pipeline.py toolkit-audit`: PASS (`496` files, `479` GLSL)
- `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share`: `valid: true` (`0` errors, `0` warnings)
- `python scripts/studio_benchmark.py --strict`: **`100.00 / 100.00 (Grade A+)`** (`36/36` probes pass)
- `node scripts/comment_rules.ts --strict .`: `OK (56 file(s) checked, 0 violations)`
- `python -m unittest discover -s scripts -p "test_*.py"`: **`271` tests OK**
- `node --test scripts/test_telemetry_web_worker.mjs scripts/test_design_taste_frontend.mjs scripts/test_unslop_anything.mjs scripts/test_comment_rules.mjs`: **`28` tests (`27` pass, `1` skipped POSIX `sh` on Windows, `0` fail)**

---

## 2. Read First (Dependency, Manifest & Exemplar Mapping)

### Critical Files to Read Before Modifying
- `GEMINI.md:1-36` — Canonical studio context doc (`1,200` / `1,200` token ceiling; `len(text) <= 4800` LF chars).
- `scripts/test_comment_rules.mjs:217-227` — Exact regex assertions that `GEMINI.md` MUST continue matching after tightening.
- `scripts/check_repository.py:83-97, 615-685, 898-909, 1555-1575, 1768-1833` — `CLI_INVOCATION_RE` rules, companion-doc allowlist (`_EXTERNAL_MD_FILENAMES`), wiki sync checks (`wiki/SKILLS.md`, `wiki/SCRIPTS_AND_FUNCTIONS.md`), and required non-role skill declarations (`Raw Starting Material`, `Unprompted Expert Practices`, `External Ground-Truth Oracles`).
- `scripts/comment_rules.ts:124-166, 951-1022` — `IGNORED_DIRS` (add `".rehab-tmp"`, `".archive"` in CP2), `IGNORED_SUBTREES` (add `"tools/rehab/",` in CP2), and duplicated template-literal loop (CP4).
- `scripts/model_efficiency.py:65-69, 961-990` — Token formula `max(1, (len(text) + 3) // 4)` and hard ceilings (`GEMINI.md <= 1200`, `AGENTS.md <= 100`, `CLAUDE.md <= 40`, agent profiles `<= 800`).
- `.gemini/agents/production_orchestrator.md:1-35` and `.gemini/agents/studio_curator.md:1-55` — YAML `skills:` lists wiring `planner` and `gc-sweeper` so neither is flagged as an orphan skill.
- `wiki/SKILLS.md:1-110` and `scripts/wiki_sync.py:114-122, 213-250` — Manual catalog (`wiki/SKILLS.md`, including `## Category Overview` counts) and generated index (`wiki/COMMANDS_AND_SKILL_CALLS.md`, `wiki/AGENT_CATALOG.md`).
- `.agents/skills/telemetry-analyst/resources/godot_telemetry_client.gd:1-40, 350-401` — `401`-line Godot client (CP3A trims `>= 1` blank line only, preserving line 382 `# WHY(invariant):` and all signals/callbacks).
- CP4 duplication & hygiene targets:
  - `scripts/studio_curator.py:524-726, 1516-1625, 2840-2935`
  - `scripts/asset_pipeline.py:150-295, 2008-2232`
  - `scripts/grading_rubric.py:145-205, 1124-1205`
  - `scripts/release_compliance_pipeline.py:16-26, 756-779` (dedupes against `scripts/check_repository.py:55-76`)
  - `scripts/studio_benchmark.py:1-56, 1003-1040` (dedupes against `scripts/rig_pipeline.py:45-61` AND adds `".rehab-tmp"`, `".archive"` to `ignored_dirs`)
  - `scripts/test_unslop_anything.mjs:1-30` and `scripts/test_design_taste_frontend.mjs:1-30`

### Portable Curated Skill IDs (Zero Personal Paths)
- Repo-local workflow skills (installed in CP1): `.agents/skills/planner/SKILL.md`, `.agents/skills/gc-sweeper/SKILL.md`
- Repo-local router & rules: `.agents/skills/gamedev-toolkit-router/SKILL.md`, `.agents/rules/code-comments.md`
- Machine-global 3D/export logical IDs (resolved via harness registry or `gamedev-pipeline-router`): `blender-workflow-recipes`, `blender-asset-qa`, `blender-character-rigging`, `blender-animation`, `blender-export-pipelines`, `meshoptimizer`, `gamefactory-qa-3d-object`, `gamefactory-qa-motion`

### Golden Exemplars (Imitate These Patterns in All New & Refactored Code)
1. **Deterministic math/state CLI module:** `scripts/economy_systems_harness.py:16-105` — Pure typed helpers, explicit input validation, zero narration comments, zero `SLOP-001`/`SLOP-003`.
2. **Governance & doc-sync utility:** `scripts/wiki_sync.py:45-120` — Clean `scripts.check_repository` single-source-of-truth reuse, compact typed loaders, `0` comment slop.
3. **Isolated self-contained unit test suite:** `scripts/test_wiki_sync.py:25-96` — `TemporaryDirectory` + `addCleanup` isolation, zero repo-state mutation, concise helper `_write()`.

---

## 3. Tasks (File-Disjoint Ownership + Cognition Rule + Bounded Waves)

> **Comment Rule for ALL Python/TS/JS/GDScript Edits:** Follow `.agents/rules/code-comments.md` (`scripts/comment_rules.ts --strict`): **zero docstrings, zero block comments, zero narration comments, zero lint suppressions**; only single-line `WHY(<kind>): <fact>` (`<= 160` chars) when an external constraint applies.
> **UTF-8 File-Writing Rule (Windows PowerShell 5.1):** Write ALL JSON, YAML, and Markdown files via the harness file-write tool or Python `Path(...).write_text(..., encoding="utf-8")` (UTF-8 without BOM) — **NEVER** use PowerShell 5.1 `>`, `Out-File`, or `Set-Content -Encoding UTF8` (which emit UTF-16LE or UTF-8 BOM).

### Checkpoint 1 — Context & Skills Hygiene (Wave 1 Parallel + Wave 2 Serial)

- **T1.1 — Install `planner` Skill** *(CP1 Wave 1 — Parallel)*
  - **Owned file:** `.agents/skills/planner/SKILL.md` (new)
  - **Change:** Resolve kit dir via PowerShell 5.1 (`$kit = if ($env:REHAB_KIT_DIR) { $env:REHAB_KIT_DIR } else { [Environment]::GetEnvironmentVariable('REHAB_KIT_DIR','User') }; if (-not $kit) { throw 'REHAB_KIT_DIR unset' }`) or `$REHAB_KIT_DIR` (POSIX). Read `$kit/templates/skills/planner/SKILL.md` and write `.agents/skills/planner/SKILL.md` (UTF-8, no BOM), appending concise studio-required sections (`## Raw Starting Material`, `## Unprompted Expert Practices`, and `## Verify` declaring `External Ground-Truth Oracles` running `python scripts/check_repository.py`, `node scripts/comment_rules.ts --strict .`, and `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`) so `scripts/check_repository.py:1815-1822` passes. Keep zero personal user paths.
  - **Exemplar:** `.agents/skills/gamedev-toolkit-router/SKILL.md:1-46`
  - **Pitfalls:** Do NOT reference missing `.md` filenames outside `_EXTERNAL_MD_FILENAMES` (`plan.md`, `rehab-plan.md`, `AGENTS.md`, `GEMINI.md` are allowed after `T1.3`).
  - **Verify:** `python -c "from pathlib import Path; t = Path('.agents/skills/planner/SKILL.md').read_text(encoding='utf-8'); assert all(k in t for k in ('name: planner', 'Raw Starting Material', 'Unprompted Expert Practices', 'External Ground-Truth Oracles'))"`

- **T1.2 — Install `gc-sweeper` Skill** *(CP1 Wave 1 — Parallel)*
  - **Owned file:** `.agents/skills/gc-sweeper/SKILL.md` (new)
  - **Change:** Resolve `$kit` (using the exact PowerShell 5.1 fallback above or `$REHAB_KIT_DIR`), read `$kit/templates/skills/gc-sweeper/SKILL.md`, and write `.agents/skills/gc-sweeper/SKILL.md` (UTF-8, no BOM), appending concise studio-required sections (`## Raw Starting Material`, `## Unprompted Expert Practices`, and `## Verify` declaring `External Ground-Truth Oracles`). Keep zero personal user paths.
  - **Exemplar:** `.agents/skills/gamedev-toolkit-router/SKILL.md:1-46`
  - **Pitfalls:** Preserve exact quarantine directory policy (`.archive/gc-quarantine/<YYYY-MM-DD>/` + `QUARANTINE-MANIFEST.md`, never delete engine assets).
  - **Verify:** `python -c "from pathlib import Path; t = Path('.agents/skills/gc-sweeper/SKILL.md').read_text(encoding='utf-8'); assert all(k in t for k in ('name: gc-sweeper', 'Raw Starting Material', 'Unprompted Expert Practices', 'External Ground-Truth Oracles'))"`

- **T1.3 — Add `.cursorrules` Thin Shim & Update Companion-Doc Allowlist** *(CP1 Wave 1 — Parallel)*
  - **Owned files:** `.cursorrules` (new), `scripts/check_repository.py`
  - **Change:**
    1. Create 2-line UTF-8 `.cursorrules`:
       ```markdown
       # Studio Instructions
       Read and obey `GEMINI.md` in full before taking any action.
       ```
    2. In `scripts/check_repository.py:91-96`, add `"AGENTS.local.md"`, `"PLAN.md"`, `"QUARANTINE-MANIFEST.md"`, `"plan.md"`, `"rehab-plan.md"` to `_EXTERNAL_MD_FILENAMES` so `planner/SKILL.md` and `gc-sweeper/SKILL.md` pass companion-doc validation without false positives.
  - **Exemplar:** `AGENTS.md:1-3`, `scripts/check_repository.py:91-96`
  - **Pitfalls:** Do NOT weaken `_validate_skill_links_and_refs` or touch `CORE_SHARED_STUDIO_SKILLS` / `VENDORED_STUDIO_SKILLS`; obey `comment_rules.ts --strict` (no added comments). Do NOT run `test_check_repository.py` inside Wave 1 (it races with concurrent `T1.1`/`T1.2`/`T1.4` modifying `.agents/skills` and `.gemini/agents` — Lead runs it after Wave 1 joins!).
  - **Verify (Wave-1 safe):**
    - `python -m py_compile scripts/check_repository.py`
    - `node scripts/comment_rules.ts --strict scripts/check_repository.py`

- **T1.4 — Wire Agent Profiles & Tighten Canonical `GEMINI.md` (<= 1,155 Tokens for CP3B Headroom)** *(CP1 Wave 1 — Parallel)*
  - **Owned files:** `.gemini/agents/production_orchestrator.md`, `.gemini/agents/studio_curator.md`, `GEMINI.md`
  - **Change:**
    1. In `.gemini/agents/production_orchestrator.md`, add `- planner` under `skills:`.
    2. In `.gemini/agents/studio_curator.md`, add `- gc-sweeper` under `skills:`.
    3. Tighten prose in `GEMINI.md` to **`<= 120` lines AND `<= 4,620` LF characters (`<= 1,155` tokens)** — deliberately reserving `>= 180` chars of headroom so CP3B (`T3.2`) can insert 3 Golden Exemplar `file:line` pointers without unplanned rewriting — while adding:
       - Routing pointers to `.agents/skills/planner/SKILL.md` (for `>=3`-file refactors) and `.agents/skills/gc-sweeper/SKILL.md` (post-milestone cleanup)
       - Compact passive high-frequency 3D/export delta line: never run `gltfpack` on `.vrm`; Unity `glTFast 6.2` forbids `-cz`/`-ce khr`/`-tw` (use `-kn -km -ke` or `-cc`); Blender 5.3 uses slotted actions/channelbag API; never ship `tools/*` in `game/`; global 3D logical IDs (`blender-workflow-recipes`, `blender-asset-qa`, `meshoptimizer`, `gamedev-pipeline-router`)
       - `tools/rehab/anti_slop_lint.py` pointer in On-Demand table
       - **MUST preserve verbatim** all phrases checked by `scripts/test_comment_rules.mjs:217-227` (`Code says *what*`, `WHY(<kind>):`, `No block comments, no JSDoc, no docstrings`, `A comment that explains any ticket belongs in the commit, the issue, or the MR.`, `Lint suppression comments are not an exemption: fix the finding instead.`, `WHY-Removed:`, `scripts/comment_rules.ts`) AND all `studio_benchmark.py` corpus keywords (`ai_first_autonomous`, `hybrid_ai`, `human_only`, `status: "scratch"`, `FLUX.1 Kontext [dev]`, `Suno`, `Udio`, `.safetensors`, `Godot 4.7+`, `Unity 6`, `Unreal Engine 5`, `Web`, `Custom`, `studio/done_contract.json`, `what_done_means`, `scripts/done_contract.py evaluate`, `>= 9.0`).
  - **Exemplar:** `GEMINI.md:1-36`
  - **Pitfalls:** Zero personal home paths; verify exact char/token count (`<= 4,620` chars / `<= 1,155` tokens for `GEMINI.md`, `<= 800` tokens for every agent profile).
  - **Verify:**
    - `python -c "from pathlib import Path; n = len(Path('GEMINI.md').read_text(encoding='utf-8')); assert n <= 4620, f'GEMINI.md chars {n} > 4620'; print('GEMINI_CHARS=', n)"`
    - `python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200`
    - `node --test scripts/test_comment_rules.mjs`

- **T1.5 — Sync Wiki Skills Catalog & Generated Indexes** *(CP1 Wave 2 — Serial AFTER T1.1–T1.4 Join)*
  - **Owned files:** `wiki/SKILLS.md`, `wiki/COMMANDS_AND_SKILL_CALLS.md`, `wiki/AGENT_CATALOG.md`
  - **Change:**
    1. Update `wiki/SKILLS.md`: update header count (`71` -> `73`), update the `## Category Overview` table (`wiki/SKILLS.md:8-15`) and section heading count (adding a `Workflow & Maintenance Skills (2)` section/row OR updating `Core Shared Studio Workflows` `(8) -> (10)` so all category counts sum cleanly to **`73`**), and add table rows for `` `planner` `` (`../.agents/skills/planner/SKILL.md`, routed to `production_orchestrator`) and `` `gc-sweeper` `` (`../.agents/skills/gc-sweeper/SKILL.md`, routed to `studio_curator`).
    2. Run `python scripts/wiki_sync.py index` to regenerate `wiki/COMMANDS_AND_SKILL_CALLS.md` (which automatically groups `planner` and `gc-sweeper` under `#### Other Skills (3)` alongside `gamedev-toolkit-router`) and `wiki/AGENT_CATALOG.md`.
  - **Exemplar:** `wiki/SKILLS.md:6-15, 64-76`
  - **Pitfalls:** Do NOT hand-edit generated blocks in `wiki/COMMANDS_AND_SKILL_CALLS.md` or `wiki/AGENT_CATALOG.md` — let `wiki_sync.py index` generate them.
  - **Verify:**
    - `python scripts/wiki_sync.py index --check`
    - `python scripts/check_repository.py`
    - `python scripts/studio_benchmark.py --strict`

---

### Checkpoint 2 — Mechanical Guardrails in Brownfield Ratchet Mode (Strictly Serial — Zero Self-Lockout)

- **T2.1 — Install `tools/rehab/` Runtime Kit & Harmonize `comment_rules.ts`** *(CP2 Step 1 — Serial)*
  - **Owned files:** `tools/rehab/repo_rehab_scan.py`, `tools/rehab/anti_slop_lint.py`, `tools/rehab/_code_lexer.py`, `tools/rehab/guard_protected_paths.py`, `scripts/comment_rules.ts`
  - **Change:**
    1. Resolve `$kit` (PowerShell 5.1: `$kit = if ($env:REHAB_KIT_DIR) { $env:REHAB_KIT_DIR } else { [Environment]::GetEnvironmentVariable('REHAB_KIT_DIR','User') }; if (-not $kit) { throw 'REHAB_KIT_DIR unset' }`) and copy all 4 runtime files verbatim into `tools/rehab/`:
       - `$kit/scripts/repo_rehab_scan.py` -> `tools/rehab/repo_rehab_scan.py`
       - `$kit/linters/anti_slop_lint.py` -> `tools/rehab/anti_slop_lint.py`
       - `$kit/linters/_code_lexer.py` -> `tools/rehab/_code_lexer.py`
       - `$kit/linters/guard_protected_paths.py` -> `tools/rehab/guard_protected_paths.py`
    2. In `scripts/comment_rules.ts`:
       - Add `".rehab-tmp",` and `".archive",` to `IGNORED_DIRS` (`lines 124-138`) so local scratch outputs and quarantined/archived files never fail `--strict .`.
       - Add `"tools/rehab/",` to `IGNORED_SUBTREES` (`lines 140-144`, directly after `"tools/gamedev-ecosystem/",`) so vendored upstream rehab tooling passes CI while keeping 100% strict enforcement on all first-party code.
  - **Exemplar:** `scripts/comment_rules.ts:124-144`
  - **Pitfalls:** Never edit the 4 copied files in `tools/rehab/`; never weaken any `comment_rules.ts` rule on first-party code.
  - **Verify:**
    - `python -m py_compile tools/rehab/repo_rehab_scan.py tools/rehab/anti_slop_lint.py tools/rehab/_code_lexer.py tools/rehab/guard_protected_paths.py`
    - `node scripts/comment_rules.ts --strict .`
    - `node --test scripts/test_comment_rules.mjs`

- **T2.2 — Generate `.rehab-lint.json`, Write `.rehab-baseline.json`, Wire Hooks** *(CP2 Step 2 — Serial AFTER T2.1; write `.claude/settings.json` LAST)*
  - **Owned files:** `.rehab-lint.json`, `.rehab-baseline.json`, `.pre-commit-config.yaml`, `.claude/settings.json`
  - **Change:**
    1. Generate `.rehab-lint.json` deterministically via Python (UTF-8 without BOM — zero manual transcription of the 65 `.gitmodules` paths!):
       ```python
       import json, re
       from pathlib import Path
       root = Path(".").resolve()
       subs = sorted(
           m.group(1).strip().replace("\\", "/")
           for ln in (root / ".gitmodules").read_text(encoding="utf-8").splitlines()
           if (m := re.match(r"^\s*path\s*=\s*(.+?)\s*$", ln))
       )
       assert len(subs) == 65, f"Expected 65 submodules, got {len(subs)}"
       vendored_skills = [
           ".agents/skills/deep-research", ".agents/skills/design-taste-frontend",
           ".agents/skills/emil-design-eng", ".agents/skills/gemini-frontend-design",
           ".agents/skills/glsl-shader-toolkit", ".agents/skills/godot-export",
           ".agents/skills/godot-gdscript-headless-testing", ".agents/skills/godot-multiplayer",
           ".agents/skills/impeccable", ".agents/skills/make-interfaces-feel-better",
           ".agents/skills/mcp-builder", ".agents/skills/skill-creator",
           ".agents/skills/steam-publish", ".agents/skills/threejs-gltf-loading",
           ".agents/skills/unity-build-pipeline", ".agents/skills/unity-csharp-scripting",
           ".agents/skills/unreal-cpp-gameplay", ".agents/skills/unreal-niagara",
           ".agents/skills/unreal-packaging", ".agents/skills/unslop-anything",
           ".agents/skills/web-design-guidelines", ".agents/skills/webapp-testing",
       ]
       cfg = {
           "engine": "auto",
           "canonical_context_file": "GEMINI.md",
           "max_agents_md_lines": 120,
           "max_shim_lines": 10,
           "max_file_lines": 400,
           "duplicate_window_lines": 10,
           "strict_zero_inline_comments": False,
           "game_prod": True,
           "allow_paid_scenario_api": False,
           "layer_roots": ["game/src", "game/Assets/Scripts", "game/Source", "game/scripts", "scripts"],
           "layers": ["types", "data", "systems", "runtime", "ui"],
           "internal_prefixes": ["scripts.", "game.", "@/"],
           "shipping_dirs": ["game", "product", "Assets", "Source"],
           "forbidden_in_shipping": ["tools/rehab", "blender_scripts", "mcp_servers", "authoring_tools"],
           "protected_paths": [
               "GEMINI.md",
               ".rehab-lint.json",
               ".rehab-baseline.json",
               ".claude/settings.json",
               ".pre-commit-config.yaml",
               "tools/rehab",
               "studio/done_contract.json",
               "scripts/test_check_repository.py",
               "scripts/test_comment_rules.mjs",
               "scripts/test_telemetry_pipeline.py",
               "scripts/test_studio_curator.py",
               "scripts/test_asset_pipeline.py",
               "scripts/test_grading_rubric.py",
               "scripts/test_release_compliance_pipeline.py",
               "scripts/test_studio_benchmark.py",
           ],
           "disabled_rules": [],
           "warn_rules": [],
           "exclude_paths": [
               "tools/rehab/**", ".rehab-tmp/**", ".archive/**",
               "Assets/Plugins/**", "Assets/ThirdParty/**", "Assets/TextMesh Pro/**",
               "Assets/Samples/**", "Packages/**", "addons/**", "Plugins/**",
               "Content/**", ".mono/**", "ThirdParty/**",
               "**/*.generated.*", "**/*.g.cs", "**/*.d.ts", "**/*.min.*",
               *subs, *vendored_skills,
           ],
       }
       Path(".rehab-lint.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
       ```
       *(Note: `scripts/test_unslop_anything.mjs` and `scripts/test_design_taste_frontend.mjs` stay intentionally unlocked for `T4.7`.)*
    2. Run `python tools/rehab/anti_slop_lint.py --repo . --write-baseline .rehab-baseline.json` (confirm `63` fingerprints written: `41 SLOP-002` + `22 SLOP-003`, `0 SLOP-001`).
    3. Write `.pre-commit-config.yaml` (UTF-8, no BOM) with local hooks:
       - `anti-slop-lint`: `entry: python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`, `language: system`, `pass_filenames: true` (read-only; NEVER `--ratchet-baseline`)
       - `comment-rules`: `entry: node scripts/comment_rules.ts --strict --staged`, `language: system`, `pass_filenames: false`
    4. **LAST in T2.2:** Write `.claude/settings.json` (UTF-8, no BOM, resolving `$kit/templates/engine-linter-presets.md:476-502`):
       - `PreToolUse` (`matcher: "Edit|Write|MultiEdit|NotebookEdit|Bash"`): `python tools/rehab/guard_protected_paths.py`
       - `TaskCompleted`: `python tools/rehab/anti_slop_lint.py --repo . --changed-only --baseline .rehab-baseline.json --hook-exit-2` (read-only; NEVER `--ratchet-baseline`).
  - **Exemplar:** `$REHAB_KIT_DIR/templates/.rehab-lint.json.template` and `engine-linter-presets.md:476-519`
  - **Pitfalls:** Writing `.claude/settings.json` LAST avoids self-lockout while authoring `.rehab-lint.json` and `.rehab-baseline.json`. Write via harness file-write tool or Python `encoding="utf-8"` (never PowerShell `>` / `Out-File` / `Set-Content -Encoding UTF8`). Verify zero personal paths.
  - **Verify:**
    - `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`
    - `python scripts/check_repository.py`
    - `node scripts/comment_rules.ts --strict .`

---

### Checkpoint 3 — Bounded Comment-Slop Verification, Quick Monolith Trim & Golden Exemplars (Strictly Serial: 3A -> 3B)

- **T3.1 (Step 3A) — Verify Zero First-Party `SLOP-001` & Trim `godot_telemetry_client.gd` (`401 -> <= 400` LOC)** *(CP3A — Serial)*
  - **Owned file:** `.agents/skills/telemetry-analyst/resources/godot_telemetry_client.gd`
  - **Change:** Confirm first-party `SLOP-001` is `0`, then remove `1`–`2` redundant blank lines ONLY in `godot_telemetry_client.gd` (e.g., lines 4/6/15/20, bringing `401 -> <= 400` LOC so it clears `SLOP-002`). **DO NOT** alter any GDScript logic, `@export`, `##` docstrings, signal/method names (`_on_session_completed`, `_on_batch_completed`, etc.), or line 382 `# WHY(invariant):`.
  - **Exemplar:** `.agents/skills/telemetry-analyst/resources/godot_telemetry_client.gd:350-401`
  - **Pitfalls:** Godot 4 Non-Destruction Contract — zero symbol/signal/`@export` edits; zero `WHY` removal.
  - **Verify (before Lead commit-time ratchet):**
    - `python -c "from pathlib import Path; n = len(Path('.agents/skills/telemetry-analyst/resources/godot_telemetry_client.gd').read_text(encoding='utf-8').splitlines()); assert n <= 400, n; print('LOC=', n)"`
    - `node scripts/comment_rules.ts --strict .`
    - `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`
    - `python -m unittest scripts/test_telemetry_pipeline.py -v`
  - **Commit-Time Ratchet (Separate Lead/Human Terminal Outside Worker Hook):** Run `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json --ratchet-baseline` (expected shrink **`63 -> 62`**), then commit `.agents/skills/telemetry-analyst/resources/godot_telemetry_client.gd` and `.rehab-baseline.json` via path-scoped `git add --`.

- **T3.2 (Step 3B) — Verify Golden Exemplars & Index Exact `file:line` Pointers in `GEMINI.md`** *(CP3B — Strictly Serial AFTER CP3A Commits)*
  - **Owned file:** `GEMINI.md` *(protected path — edited ONLY via separate Lead/human terminal outside Claude Code worker hook!)*
  - **Change:**
    1. Verify exact stable line ranges of the 3 Golden Exemplars:
       - `scripts/economy_systems_harness.py:16-105` (deterministic math/state CLI)
       - `scripts/wiki_sync.py:45-120` (governance & single-source doc sync)
       - `scripts/test_wiki_sync.py:25-96` (isolated `TemporaryDirectory` unit test)
    2. From the separate Lead/human terminal, insert those 3 compact Golden Exemplar `file:line` pointers into `GEMINI.md` using the `<= 180` chars of headroom reserved in `T1.4` (keeping `GEMINI.md <= 120` lines AND **`<= 4,800` LF chars / `<= 1,200` tokens** and preserving every `test_comment_rules.mjs` assertion).
  - **Exemplar:** `GEMINI.md:26-36`
  - **Pitfalls:**
    - **CRITICAL `CLI_INVOCATION_RE` syntax rule:** Attach line ranges directly with a colon (e.g., `` `scripts/wiki_sync.py:45-120` ``), NEVER with a space before prose (like `` `scripts/wiki_sync.py (lines 45-120)` ``), or `scripts/check_repository.py:83-85, 615-685` will misparse prose after `.py ` as an invalid subcommand!
    - Never exceed `1,200` estimated tokens (`model_efficiency.py token-report`). Never launch a worker session with `REHAB_ROLE=lead`.
  - **Verify:**
    - `python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200`
    - `node --test scripts/test_comment_rules.mjs`
    - `python scripts/check_repository.py`
    - `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`
  - **Commit-Time Ratchet (Separate Lead/Human Terminal):** Run `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json --ratchet-baseline` (expected `62` unchanged), then commit `GEMINI.md` via path-scoped `git add -- GEMINI.md`.

---

### Checkpoint 4 — Bounded 8-File Deduplication & Structural Hardening (`22 -> 0` First-Party `SLOP-003`)

*Bounded wave = **8 owned files** (`<= 15` cap), split into **Wave 1 (5 parallel file-disjoint tasks)** and **Wave 2 (2 parallel tasks editing `comment_rules.ts` and `studio_benchmark.py` AFTER Wave 1 joins)** so zero sibling verification commands race against `comment_rules.ts` or `studio_benchmark.py`. `T4.7` keeps the coupled 2-file Node test refactor in a single task per the Cognition Rule.*
*`line_caps` invariant (ALL CP4 tasks `T4.1`–`T4.6`): every modified `>400` LOC file MUST finish at `LOC <= its CP2 baseline line_cap` in `.rehab-baseline.json` (deduplication naturally reduces LOC; never let helper boilerplate push any file above its cap). All 40 remaining `>400` LOC monoliths are preserved intact and logged in Section 4 as deferred `/planner` refactor candidates (never split ad-hoc).*

#### CP4 Wave 1 — Parallel (File-Disjoint, `comment_rules.ts` & `studio_benchmark.py` Untouched)

- **T4.1 — Deduplicate `scripts/studio_curator.py` (9 `SLOP-003` hits -> 0)** *(CP4 Wave 1 — Parallel)*
  - **Owned file:** `scripts/studio_curator.py`
  - **Change:**
    1. Extract `_ls_remote_error(error: str) -> dict[str, Any]` replacing all 6 identical error-dict literals at lines 527–539, 602–614, 620–632, 635–647, 651–663, and 709–721.
    2. Extract concise local helpers for repeated skill update/check-failed finding construction (lines 1516–1554 and 1579–1625) and shared npm/pypi MCP registry audit handling (lines 2840–2935), preserving 100% identical finding fields, severities, and messages.
  - **Exemplar:** `scripts/economy_systems_harness.py:16-105`
  - **Pitfalls:** Do NOT change any public function signature, JSON schema field, severity (`P0`–`P3`), or finding summary wording tested by locked `test_studio_curator.py`; zero docstrings/narration comments; final LOC `<= CP2 line_cap` (`3503`).
  - **Verify:**
    - `python -m unittest scripts/test_studio_curator.py -v`
    - `python scripts/studio_curator.py check`
    - `node scripts/comment_rules.ts --strict scripts/studio_curator.py`

- **T4.2 — Deduplicate `scripts/asset_pipeline.py` (6 `SLOP-003` hits -> 0)** *(CP4 Wave 1 — Parallel)*
  - **Owned file:** `scripts/asset_pipeline.py`
  - **Change:**
    1. Extract module constants `_LOWERCASE_FOLDERS` and `_TITLECASE_FOLDERS` and build `ENGINE_PROFILES` folders via `dict(_LOWERCASE_FOLDERS)` / `dict(_TITLECASE_FOLDERS)` (deduping lines 154–289 without mutating shared references).
    2. Extract `_build_rig_animation_payload(rig_meta: dict[str, Any]) -> dict[str, Any]` (deduping lines 2013–2026 & 2169–2182) and `_finalize_manifest_entry(project_root: Path, entry: dict[str, Any], rig_meta: dict[str, Any] | None, sidecar_notes: dict[str, Any]) -> dict[str, Any]` (deduping lines 2074–2081 & 2225–2232).
  - **Exemplar:** `scripts/economy_systems_harness.py:16-105`
  - **Pitfalls:** Use `dict(...)` copies for `ENGINE_PROFILES[*]["folders"]` so callers cannot mutate shared dicts; preserve all public function names listed in `wiki/SCRIPTS_AND_FUNCTIONS.md:42`; final LOC `<= CP2 line_cap` (`3588`).
  - **Verify:**
    - `python -m unittest scripts/test_asset_pipeline.py -v`
    - `node scripts/comment_rules.ts --strict scripts/asset_pipeline.py`

- **T4.3 — Deduplicate `scripts/grading_rubric.py` (3 `SLOP-003` hits -> 0)** *(CP4 Wave 1 — Parallel)*
  - **Owned file:** `scripts/grading_rubric.py`
  - **Change:**
    1. Extract `_COMMON_3D_CRITICAL_CAP_FLAGS` and `_COMMON_3D_OTHER_CAP_FLAGS` tuples and construct `DOMAIN_ANCHORS["realistic_3d_humanoid"]` and `DOMAIN_ANCHORS["stylized_3d_character"]` lists from them (preserving exact flag order including `"broken_face_uv_contract"` in stylized).
    2. Extract `_reject_qa_audit(domain: str, anchor: str, skipped_checks: list[str], errors: list[str], warnings: list[str], qa_passed_raw: bool) -> dict[str, Any]` replacing the 3 identical `REJECT` return dicts at lines 1125–1141, 1145–1164, and 1188–1204.
  - **Exemplar:** `scripts/economy_systems_harness.py:16-105`
  - **Pitfalls:** Keep exact list values/order in `DOMAIN_ANCHORS` and exact keys in `REJECT` payloads; final LOC `<= CP2 line_cap` (`1538`).
  - **Verify:**
    - `python -m unittest scripts/test_grading_rubric.py -v`
    - `python scripts/grading_rubric.py anchors --format json`
    - `node scripts/comment_rules.ts --strict scripts/grading_rubric.py`

- **T4.5 — Deduplicate `scripts/release_compliance_pipeline.py` (1 `SLOP-003` hit -> 0)** *(CP4 Wave 1 — Parallel)*
  - **Owned file:** `scripts/release_compliance_pipeline.py`
  - **Change:** Import `VENDORED_STUDIO_SKILLS` from `scripts.check_repository` (line ~26; `sys.path` guard already present at lines 16–17) and replace the hardcoded 22-item `VENDORED_LICENSE_SKILLS` tuple (lines 756–779) with:
    `VENDORED_LICENSE_SKILLS = tuple(sorted(("deep-research", "gemini-frontend-design", *VENDORED_STUDIO_SKILLS)))`
  - **Exemplar:** `scripts/wiki_sync.py:14-18`
  - **Pitfalls:** Confirm resulting tuple has identical 22 elements in exact sorted order (`test_release_compliance_pipeline.py`) and zero circular imports (`check_repository.py` does not import `release_compliance_pipeline.py`); final LOC `<= CP2 line_cap` (`1221`).
  - **Verify:**
    - `python -m unittest scripts/test_release_compliance_pipeline.py -v`
    - `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share`
    - `node scripts/comment_rules.ts --strict scripts/release_compliance_pipeline.py`

- **T4.7 — Deduplicate `walkFiles` in Node Skill Tests (1 `SLOP-003` hit -> 0)** *(CP4 Wave 1 — Coupled 2-File Task, Parallel with T4.1/T4.2/T4.3/T4.5)*
  - **Owned files:** `scripts/test_unslop_anything.mjs`, `scripts/test_design_taste_frontend.mjs`
  - **Change:** Replace the duplicated 15-line recursive `walkFiles` function (lines 13–28 in both files) with the concise 4-line Node 24 implementation:
    ```js
    const walkFiles = (dir) =>
      fs.readdirSync(dir, { withFileTypes: true, recursive: true })
        .filter((e) => e.isSymbolicLink() || e.isFile())
        .map((e) => ({ full: path.join(e.parentPath, e.name), isSymlink: e.isSymbolicLink() }));
    ```
  - **Exemplar:** `scripts/test_wiki_sync.py:15-22`
  - **Pitfalls:** Do NOT add a new `.mjs` file under `scripts/` (would require updating `wiki/SCRIPTS_AND_FUNCTIONS.md` per `check_repository.py:1570`); confirm Node 24 `readdirSync(..., { recursive: true })` detects symlinks without traversing into symlinked dirs.
  - **Verify:**
    - `node --test scripts/test_design_taste_frontend.mjs scripts/test_unslop_anything.mjs`
    - `node scripts/comment_rules.ts --strict scripts/test_design_taste_frontend.mjs scripts/test_unslop_anything.mjs`

#### CP4 Wave 2 — Parallel AFTER Wave 1 Joins (Eliminates Verify Races)

- **T4.4 — Deduplicate `scripts/comment_rules.ts` (1 `SLOP-003` hit -> 0)** *(CP4 Wave 2 — Parallel with T4.6)*
  - **Owned file:** `scripts/comment_rules.ts`
  - **Change:** Extract local closure `const scanTemplateSegment = (): void => { ... }` inside `scanCLike` to replace the identical loops at lines 953–974 and 993–1014.
  - **Exemplar:** `scripts/comment_rules.ts:684-753` (`scanCSharpInterpolatedSegment`)
  - **Pitfalls:** Preserve exact `regexAllowed`, `expectBlockBrace`, `lastWord`, and `templateBraceDepths` state transitions; obey `comment_rules.ts --strict` on itself; final LOC `<= CP2 line_cap` (`1963`).
  - **Verify:**
    - `node --test scripts/test_comment_rules.mjs`
    - `node scripts/comment_rules.ts --strict scripts/comment_rules.ts`

- **T4.6 — Deduplicate `scripts/studio_benchmark.py` (1 `SLOP-003` hit -> 0) & Exclude `.rehab-tmp`/`.archive`** *(CP4 Wave 2 — Parallel with T4.4)*
  - **Owned file:** `scripts/studio_benchmark.py`
  - **Change:**
    1. Add the 2-line standalone-script `sys.path` guard (`if __package__ in (None, ""): sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`) and import `ARKIT_52_BLENDSHAPES` and `IDENTITY_MATRIX` from `scripts.rig_pipeline`, replacing the duplicated tuples at lines 33–55.
    2. In `scripts/studio_benchmark.py:1009` (`ignored_dirs` inside `d1.zero_leaks_and_trailers`), add `".rehab-tmp"` and `".archive"` so Step 5.2 Blind Evaluator outputs in `.rehab-tmp/after/` and archived plans/quarantined artifacts in `.archive/` never cause false-positive leak findings on any workstation path.
  - **Exemplar:** `scripts/wiki_sync.py:14-18`
  - **Pitfalls:** Verify both direct execution (`python scripts/studio_benchmark.py --strict`) and package import (`python -m unittest scripts/test_studio_benchmark.py -v`) pass `100.00/100.00`; final LOC `<= CP2 line_cap` (`3553`).
  - **Verify:**
    - `python -m unittest scripts/test_studio_benchmark.py -v`
    - `python scripts/studio_benchmark.py --strict`

---

### Checkpoint 5 — Mutation Proofs, Blind Evaluator & Cleanup (Strictly Fixed Order: 5.1 -> 5.2 -> 5.3)

- **T5.1 (Step 5.1) — Worker Mutation Proof Suite (WITHOUT `REHAB_ROLE=lead`)** *(CP5 Step 1 — Serial)*
  - **Owned files:** Temporary mutation edits/probes ONLY (exact reverse edit / deletion of every probe; ZERO persistent diff).
  - **Change:** Dedicated verification worker (running WITHOUT `REHAB_ROLE=lead`) executes the full 8-probe mutation matrix in Part 6 (`SLOP-001`, `ARCH-001`, `ARCH-002`, `GAME-001`, `GAME-002` Unity-override proof, `GAME-003`, `GAME-004`, and file-backed `guard_protected_paths.py` via `.rehab-tmp/m8{a,b,c}.json` so Claude Code's outer `PreToolUse` hook never self-triggers!), records failing exit codes & exact `[RULE]`/`[RW-GUARD]` outputs, applies the exact reverse edit (NEVER `git reset`), removes all temp probes, and proves exit `0` + clean `git status --porcelain` (showing only `?? rehab-plan.md`).
  - **Verify:** `git status --porcelain` shows only `?? rehab-plan.md`; `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json` exits `0`.

- **T5.2 (Step 5.2) — Clean-Context Blind Evaluator (Strictly Read-Only)** *(CP5 Step 2 — Serial AFTER T5.1)*
  - **Owned files:** NONE (strictly read-only; writes scan report ONLY inside locally excluded `.rehab-tmp/after`).
  - **Change:** Spawn ONE clean-context read-only Evaluator sub-agent given ONLY `GEMINI.md`, `rehab-plan.md` §1 (baseline & ACs), and the repo (NO worker reasoning traces). Run `python tools/rehab/repo_rehab_scan.py . --out-dir .rehab-tmp/after`, all 14 studio CI/governance checks (including `audit-roster`, `audit-pipelines`, `anchors`, and `comment_rules.ts --diff pre-rehab/2026-12-05 --why-only`), 271 Python + 28 Node tests, and read-only `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json` (**NEVER** pass `--ratchet-baseline`, NEVER mutate repo files!). Emit an honest **Before vs. After Rehab Scorecard** checking all 5 ACs and every requirement in `MASTER-REHAB-PROMPT.md`.

- **T5.3 (Step 5.3) — Cleanup & Archive `rehab-plan.md`** *(CP5 Step 3 — Serial ONLY AFTER T5.2 Finishes)*
  - **Owned files:** `.archive/rehab-plans/2026-12-05-rehab-plan.md` (moved from `rehab-plan.md`), remove `.rehab-tmp/`.
  - **Change:** Lead appends Step 5.1 mutation proof logs and Step 5.2 Blind Evaluator scorecard to `rehab-plan.md`, deletes `.rehab-tmp/`, creates `.archive/rehab-plans/` and moves `rehab-plan.md`:
    - **PowerShell 5.1:**
      ```powershell
      Remove-Item -Recurse -Force .rehab-tmp
      New-Item -ItemType Directory -Force .archive\rehab-plans | Out-Null
      Move-Item rehab-plan.md .archive\rehab-plans\2026-12-05-rehab-plan.md
      git status --porcelain
      git add -- .archive/rehab-plans/2026-12-05-rehab-plan.md
      git commit -m "chore(rehab): archive completed 2026-12-05 rehab plan and blind scorecard"
      ```
    - **POSIX (bash/zsh):**
      ```bash
      rm -rf .rehab-tmp
      mkdir -p .archive/rehab-plans
      mv rehab-plan.md .archive/rehab-plans/2026-12-05-rehab-plan.md
      git status --porcelain
      git add -- .archive/rehab-plans/2026-12-05-rehab-plan.md
      git commit -m "chore(rehab): archive completed 2026-12-05 rehab plan and blind scorecard"
      ```

---

## 4. Checkpoints (Atomic, Runnable, Strictly Ordered)

Run EVERY verification command separately (NO bare `&&` chains — Windows PowerShell 5.1 & POSIX safe) and confirm exit code `0`.

### Checkpoint 1 — Context & Skills Hygiene
- **Tasks:** Wave 1 parallel (`T1.1`, `T1.2`, `T1.3`, `T1.4`) -> Wave 2 serial (`T1.5`)
- **Verification commands (run separately AFTER Wave 2 finishes):**
  1. `python scripts/check_repository.py`
  2. `python scripts/wiki_sync.py index --check`
  3. `python scripts/model_efficiency.py audit`
  4. `python scripts/model_efficiency.py sync-agents --check`
  5. `python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200`
  6. `python scripts/studio_curator.py check`
  7. `python scripts/studio_benchmark.py --strict`
  8. `node scripts/comment_rules.ts --strict .`
  9. `node --test scripts/test_comment_rules.mjs`
  10. `python -m unittest scripts/test_check_repository.py scripts/test_wiki_sync.py scripts/test_model_efficiency.py scripts/test_studio_curator.py -v`
- **Path-scoped commit:**
  `git add -- .agents/skills/planner/SKILL.md .agents/skills/gc-sweeper/SKILL.md .cursorrules scripts/check_repository.py .gemini/agents/production_orchestrator.md .gemini/agents/studio_curator.md GEMINI.md wiki/SKILLS.md wiki/COMMANDS_AND_SKILL_CALLS.md wiki/AGENT_CATALOG.md`

### Checkpoint 2 — Mechanical Guardrails in Brownfield Ratchet Mode
- **Tasks:** Serial (`T2.1` -> `T2.2`, with `.claude/settings.json` written LAST)
- **Verification commands (run separately):**
  1. `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`
  2. `node scripts/comment_rules.ts --strict .`
  3. `node --test scripts/test_comment_rules.mjs`
  4. `python scripts/check_repository.py`
  5. `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share`
- **Path-scoped commit:**
  `git add -- tools/rehab/repo_rehab_scan.py tools/rehab/anti_slop_lint.py tools/rehab/_code_lexer.py tools/rehab/guard_protected_paths.py scripts/comment_rules.ts .rehab-lint.json .rehab-baseline.json .pre-commit-config.yaml .claude/settings.json`

### Checkpoint 3 — Bounded Comment-Slop Verification & Golden Exemplars (3A -> 3B Serial)
- **Step 3A (`T3.1`):** Trim `.agents/skills/telemetry-analyst/resources/godot_telemetry_client.gd` (`401 -> <= 400` LOC).
  - **Verify:**
    1. `node scripts/comment_rules.ts --strict .`
    2. `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`
    3. `python scripts/check_repository.py`
    4. `python -m unittest scripts/test_telemetry_pipeline.py -v`
  - **Commit-time ratchet (separate Lead/human terminal):**
    `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json --ratchet-baseline` *(expected: `63 -> 62`)*
  - **Path-scoped commit:**
    `git add -- .agents/skills/telemetry-analyst/resources/godot_telemetry_client.gd .rehab-baseline.json`
- **Step 3B (`T3.2`, strictly AFTER 3A commits):** Update protected `GEMINI.md` from Lead/human terminal with verified Golden Exemplar `file:line` pointers (`scripts/economy_systems_harness.py:16-105`, `scripts/wiki_sync.py:45-120`, `scripts/test_wiki_sync.py:25-96` — always colon-attached, zero spaces before prose!).
  - **Verify:**
    1. `python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200`
    2. `node --test scripts/test_comment_rules.mjs`
    3. `python scripts/check_repository.py`
    4. `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`
  - **Commit-time ratchet (separate Lead/human terminal):**
    `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json --ratchet-baseline`
  - **Path-scoped commit:** `git add -- GEMINI.md` *(plus `.rehab-baseline.json` only if shrunk)*

### Checkpoint 4 — Bounded 8-File Deduplication & Structural Hardening
- **Tasks:** Wave 1 parallel (`T4.1`, `T4.2`, `T4.3`, `T4.5`, `T4.7`) -> Wave 2 parallel (`T4.4`, `T4.6`) + human-verified copyleft binary audit (`release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share`).
- **Verification commands (run separately):**
  1. `python scripts/check_repository.py`
  2. `python scripts/done_contract.py ci-check`
  3. `python scripts/wiki_sync.py index --check`
  4. `python scripts/model_efficiency.py audit`
  5. `python scripts/model_efficiency.py sync-agents --check`
  6. `python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200`
  7. `python scripts/studio_orchestrator.py audit-roster --format json`
  8. `python scripts/studio_orchestrator.py audit-pipelines --format json`
  9. `python scripts/grading_rubric.py anchors --format json`
  10. `python scripts/studio_curator.py check`
  11. `python scripts/shader_vfx_pipeline.py toolkit-audit`
  12. `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share`
  13. `python scripts/studio_benchmark.py --strict`
  14. `node scripts/comment_rules.ts --strict .`
  15. `node scripts/comment_rules.ts --diff pre-rehab/2026-12-05 --why-only`
  16. `node --check .agents/skills/telemetry-analyst/resources/cloudflare_worker.mjs`
  17. `node --test scripts/test_telemetry_web_worker.mjs scripts/test_design_taste_frontend.mjs scripts/test_unslop_anything.mjs scripts/test_comment_rules.mjs`
  18. `python -m unittest discover -s scripts -p "test_*.py"`
  19. `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json`
- **Commit-time ratchet (separate Lead/human terminal):**
  `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json --ratchet-baseline` *(expected shrink: **`62 -> 40`**, `0 SLOP-001`, `0 SLOP-003`, `40 SLOP-002` monolith caps)*
- **Path-scoped commit:**
  `git add -- scripts/studio_curator.py scripts/asset_pipeline.py scripts/grading_rubric.py scripts/comment_rules.ts scripts/release_compliance_pipeline.py scripts/studio_benchmark.py scripts/test_unslop_anything.mjs scripts/test_design_taste_frontend.mjs .rehab-baseline.json`
- **Deferred `/planner` Monolith Backlog (NOT split ad-hoc during rehab):** `scripts/asset_pipeline.py` (3,588), `scripts/studio_benchmark.py` (3,553), `scripts/studio_curator.py` (3,503), `scripts/studio_orchestrator.py` (2,798), `scripts/engine_qa_pipeline.py` (2,341), `scripts/comment_rules.ts` (1,963), `scripts/shader_vfx_pipeline.py` (1,930), `scripts/check_repository.py` (1,911), `scripts/telemetry_pipeline.py` (1,882), plus the remaining 31 `>400` LOC scripts/tests/telemetry clients capped in `.rehab-baseline.json` `line_caps`.

### Checkpoint 5 — Mutation Proofs, Blind Evaluator & Final Archive (5.1 -> 5.2 -> 5.3)
- **Step 5.1 (`T5.1`):** Dedicated verification worker executes Part 6 mutation proof matrix (WITHOUT `REHAB_ROLE=lead`, using file-backed `.rehab-tmp/m8{a,b,c}.json` for M8), reverses all mutations cleanly (never `git reset`), confirms `git status --porcelain` shows only `?? rehab-plan.md`.
- **Step 5.2 (`T5.2`):** Clean-context read-only Blind Evaluator runs `python tools/rehab/repo_rehab_scan.py . --out-dir .rehab-tmp/after`, all 14 CI checks + `--why-only`, 271 Python + 28 Node tests, and read-only `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json` (NEVER `--ratchet-baseline`), producing the Before vs. After Rehab Scorecard.
- **Step 5.3 (`T5.3`):** Lead removes `.rehab-tmp/`, appends scorecard & mutation proof logs to `rehab-plan.md`, creates `.archive/rehab-plans/` and moves `rehab-plan.md` to `.archive/rehab-plans/2026-12-05-rehab-plan.md`, and commits path-scoped (`git add -- .archive/rehab-plans/2026-12-05-rehab-plan.md`).

### Checkpoint Execution Log (Updated by Fresh Lead in Session 3)
| Checkpoint | Status | Commit SHA | Baseline Count | Notes / Verification Summary |
|---|---|---|---|---|
| CP1 | done | `d604e0b` | — | `GEMINI.md` 40 lines / 4,595 chars / 1,149 tok (205 chars headroom); `.cursorrules` (2 lines); `planner` + `gc-sweeper` + wiki sync (73 skills); all 10 CP1 checks green (`check_repository` PASS, `wiki_sync` stale=false, `model_efficiency` valid, `studio_curator` PASS, `studio_benchmark` 100.00/100.00, `comment_rules` 0 violations, `test_comment_rules.mjs` 15 pass/1 skip, 62/62 Python unittest OK) |
| CP2 | done | `3cf276c` | `63` | `tools/rehab/` 4 runtime scripts copied verbatim (SHA256 verified); `scripts/comment_rules.ts` ignores `.rehab-tmp`, `.archive`, `tools/rehab/` (`line_cap=1966`); `.rehab-lint.json` (65 submodules + 22 vendored skills excluded, 15 `protected_paths`); `.rehab-baseline.json` (`63`: `0 SLOP-001`, `41 SLOP-002`, `22 SLOP-003`); `.pre-commit-config.yaml` & `.claude/settings.json` (written last); all 5 CP2 checks green (`anti_slop_lint` PASS 0 errors, `comment_rules --strict .` 0 violations, `test_comment_rules.mjs` 15 pass/1 skip, `check_repository` PASS, `audit-third-party-compliance` valid=true) |
| CP3A | done | `4b246bd` | `62` | `godot_telemetry_client.gd` trimmed `401 -> 399` LOC (2 blank lines only, line 380 `# WHY(invariant):` and all exports/signals intact); all 4 CP3A checks green (`comment_rules --strict .` 0 violations, `anti_slop_lint` PASS, `check_repository` PASS, `test_telemetry_pipeline.py` 9/9 OK); baseline ratcheted `63 -> 62` |
| CP3B | done | `7e65d86` | `62` | Added verified colon-attached Golden Exemplar `file:line` pointers (`scripts/economy_systems_harness.py:16-105`, `scripts/wiki_sync.py:45-120`, `scripts/test_wiki_sync.py:25-96`) to `GEMINI.md` (41 lines / 4,750 LF chars / 1,188 est. tokens <= 1,200); all 4 CP3B checks green (`model_efficiency` valid, `test_comment_rules.mjs` 15 pass/1 skip, `check_repository` PASS, `anti_slop_lint` PASS; baseline unchanged at 62) |
| CP4 | done | `09fd367` | `40` | Wave 1 (`T4.1` `studio_curator.py` 3503->3459, `T4.2` `asset_pipeline.py` 3588->3543, `T4.3` `grading_rubric.py` 1538->1505, `T4.5` `release_compliance_pipeline.py` 1221->1199, `T4.7` `test_unslop_anything.mjs` 219->207 & `test_design_taste_frontend.mjs` 198->186) + Wave 2 (`T4.4` `comment_rules.ts` 1966->1947, `T4.6` `studio_benchmark.py` 3553->3535 + `.rehab-tmp`/`.archive` ignored); all 19 CP4 checks green (`studio_benchmark --strict` 100.00/100.00 [36/36], `comment_rules --strict .` 0 violations, `comment_rules --diff pre-rehab/2026-12-05 --why-only` 0 violations, `271/271` Python tests OK, `27 pass / 1 skip / 0 fail` Node tests, `audit-third-party-compliance` valid=true); baseline ratcheted `62 -> 40` (`0 SLOP-001`, `0 SLOP-003`, `40 SLOP-002` caps all strictly `<=` CP2) |
| CP5.1 | done | — *(zero persistent diff)* | `40` | Worker mutation proof suite (`REHAB_ROLE` unset): `10/10` probes verified (`M1` `SLOP-001`+`SLOP-002`, `M2` `ARCH-001`, `M3` `ARCH-002`, `M4` `GAME-001`, `M5` `GAME-002` Unity-override, `M6` `GAME-003`, `M7` `GAME-004` all exit `1` -> reversed cleanly to exit `0`; `M8a`/`M8b` `RW-GUARD` exit `2`, `M8c` exit `0`); Lead independently confirmed clean tree (`?? rehab-plan.md` only, `game/` absent) & `anti_slop_lint` PASS |
| CP5.2 | done | — *(strictly read-only)* | `40` | Clean-context read-only Blind Evaluator verdict: **`PASS WITH STEP 5.3 PENDING`** — `20/20` independent commands exit `0` (`studio_benchmark --strict` `100.00/100.00` Grade `A+`, `271/271` Python tests OK, `27 pass / 1 skip / 0 fail` Node tests, `comment_rules --strict .` & `--why-only` `0` violations, read-only `anti_slop_lint` PASS, `63 -> 40` first-party findings with `0 SLOP-001` / `0 SLOP-003`, `0` submodule edits, `0` personal path leaks); Lead confirmed zero evaluator mutations |
| CP5.3 | done | *(this commit)* | `40` | Appended Step 5.1 mutation proof logs & Step 5.2 Blind Evaluator scorecard, removed `.rehab-tmp/`, archived plan to `.archive/rehab-plans/2026-12-05-rehab-plan.md`, and verified clean post-archive gates + path-scoped final commit |

### Plan Amendments (Dynamic Plan Rule)
- **CP1 Amendment (2026-12-06):** `scripts/test_check_repository.py` copies `.agents/skills/` into an isolated temp directory without `.agents/rules/code-comments.md`, causing all 21 `RosterMembershipTests` to fail when `planner/SKILL.md` (L85) or `gc-sweeper/SKILL.md` (L56, L60) reference `.agents/rules/code-comments.md` as a companion doc path. Returned to owning workers `T1.1` and `T1.2` to reference the studio comment policy in `GEMINI.md` and `scripts/comment_rules.ts` instead (keeping `scripts/test_check_repository.py` locked and unmodified); all 62/62 Python tests subsequently passed.
- **CP2 `line_caps` Note (2026-12-06):** After CP1 (`+1` line in `scripts/check_repository.py`) and `T2.1` (`+3` lines in `scripts/comment_rules.ts`), the authoritative `.rehab-baseline.json` `line_caps` recorded in CP2 are `scripts/comment_rules.ts: 1966` (for `T4.4`), `scripts/check_repository.py: 1912`, and `.agents/skills/telemetry-analyst/resources/godot_telemetry_client.gd: 401` (for `T3.1`).

---

## 5. How It Runs (Fresh Lead Orchestration Contract)

1. **Preflight Before CP1 (Run Each Command Separately — Check Exit Code 0):**
   - **Step 0 (Kit Path & Scratch Hygiene):** Resolve `$kit` in PowerShell 5.1 (`$kit = if ($env:REHAB_KIT_DIR) { $env:REHAB_KIT_DIR } else { [Environment]::GetEnvironmentVariable('REHAB_KIT_DIR','User') }; if (-not $kit) { throw 'REHAB_KIT_DIR unset' }`) and confirm zero `.py`/`.ts`/`.js`/`.mjs` scratch files exist under `.rehab-tmp/` (`Get-ChildItem .rehab-tmp -File -ErrorAction SilentlyContinue | Where-Object { $_.Extension -in '.py','.ts','.js','.mjs' }` must be empty so `comment_rules.ts` and `studio_benchmark.py` pass before CP2/CP4 add `.rehab-tmp` to their ignore lists).
   - **Step 1:** `git branch --show-current` -> Confirm `rehab/2026-12-05` (STOP if empty/detached or protected).
   - **Step 2:** `git tag -l "pre-rehab/*"` -> Confirm `pre-rehab/2026-12-05` exists.
   - **Step 3:** `git status --porcelain` -> Confirm ONLY `?? rehab-plan.md` exists (zero unexpected dirty product files).
2. **Zero Product Edits by Lead & Harness-Accurate Protected-Path Unlock Rule:**
   - Lead writes **ZERO** product, test, linter, or skill code. Lead ONLY edits `rehab-plan.md` (checkpoint logs, evidence, amendments), runs inspection/verification/`git` commands, creates path-scoped commits, and coordinates Lead-only protected-path operations.
   - Because `GEMINI.md`, `.rehab-lint.json`, `.rehab-baseline.json`, `.claude/settings.json`, `.pre-commit-config.yaml`, `tools/rehab`, `studio/done_contract.json`, and the 8 locked `scripts/test_*.py|.mjs` suites are locked in `protected_paths` against workers—and Claude Code `PreToolUse` hooks inherit session startup env rather than in-session `export`—perform legitimate protected-path operations (CP3B `GEMINI.md` exemplar update, commit-time `--ratchet-baseline`, or reverting rogue worker diffs on protected files) via a **separate Lead/human terminal outside Claude Code's worker hook** (never launch a worker-spawning session with `REHAB_ROLE=lead`).
   - Workers MUST NEVER set `REHAB_ROLE=lead`.
3. **UTF-8 Without BOM Rule (Windows PowerShell 5.1):** Write all JSON, YAML, and Markdown config files via the harness file-write tool or Python `Path(...).write_text(..., encoding="utf-8")` — never PowerShell `>`, `Out-File`, or `Set-Content -Encoding UTF8`.
4. **Strict Sequential Checkpoints & Adaptive Concurrency:** Execute strictly `CP1 (Wave 1 -> Wave 2) -> CP2 (T2.1 -> T2.2) -> CP3A -> CP3B -> CP4 (Wave 1 -> Wave 2) -> CP5.1 -> CP5.2 -> CP5.3`. Dispatch file-disjoint parallel tasks within a wave simultaneously; wait for the wave to join before starting the next wave.
5. **Mandatory Worker Brief Contract:** Every worker brief MUST state:
   - Exact task ID, scope, and **exact owned file paths (and ONLY those files)**
   - Canonical Golden Exemplar `file:line` and portable skill ID / `SKILL.md` path to read first
   - Comment policy (`.agents/rules/code-comments.md`: `WHY(<kind>): <fact>` only; zero docstrings, block comments, narration comments, or lint suppressions)
   - Active Engine Non-Destruction Contract (preserve Godot/Unity/UE5/Web/Blender invariants & all 65 submodules; quarantine over delete) + UTF-8 no-BOM write rule
   - Exact sequential verification commands (no bare `&&`) and terse evidence report format
   - Explicit ban: **DO NOT set `REHAB_ROLE=lead`, DO NOT run `git`, DO NOT edit `rehab-plan.md`, DO NOT weaken existing tests, DO NOT touch files outside owned list or inside `protected_paths`.**
6. **Primary Cross-Harness Read-Write Guard & Zero-Trust Verification:**
   - After EVERY worker returns, Lead immediately runs `git status --porcelain` and `git diff --name-only`. Note: untracked `?? rehab-plan.md` is expected throughout CP1–CP5.2 until Step 5.3 archives it. Reject and revert (from Lead/human terminal if protected) ANY other modified or untracked file outside the worker's owned list or inside `protected_paths`.
   - Treat worker claims as unverified: inspect actual modified files and `git diff`, then run every checkpoint verification command independently confirming exit code `0`.
   - Run `--ratchet-baseline` ONLY at CP3A, CP3B, and CP4 commit time (after all tests and read-only lint checks pass) from the Lead/human terminal—NEVER inside worker hooks or read-only scans.
   - Commit ONLY via path-scoped `git add -- <owned-files>` (NEVER `git add -A` or `git add .`). Log commit SHA & outputs into `rehab-plan.md`.
7. **Dynamic Plan Rule:** Record any unplanned issue or dependency in `rehab-plan.md` BEFORE dispatching a worker to fix it.
8. **Concrete Handoff Cap:** After committing a checkpoint, **STOP and hand off cleanly** when harness context reaches **~50% OR after at most 2 checkpoints / 8 worker dispatches (whichever comes first)**. Record the exact next checkpoint and state in `rehab-plan.md`, then instruct the user to run `/clear` and start the next Fresh Lead session.

---

## 6. The Proof (Verification Commands & Worker Mutation Proof Matrix)

### Full Verification Suite (Run Separately — Zero Bare `&&`)
```powershell
python scripts/check_repository.py
python scripts/done_contract.py ci-check
python scripts/wiki_sync.py index --check
python scripts/model_efficiency.py audit
python scripts/model_efficiency.py sync-agents --check
python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200
python scripts/studio_orchestrator.py audit-roster --format json
python scripts/studio_orchestrator.py audit-pipelines --format json
python scripts/grading_rubric.py anchors --format json
python scripts/studio_curator.py check
python scripts/shader_vfx_pipeline.py toolkit-audit
python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share
python scripts/studio_benchmark.py --strict
node scripts/comment_rules.ts --strict .
node scripts/comment_rules.ts --diff pre-rehab/2026-12-05 --why-only
node --check .agents/skills/telemetry-analyst/resources/cloudflare_worker.mjs
node --test scripts/test_telemetry_web_worker.mjs scripts/test_design_taste_frontend.mjs scripts/test_unslop_anything.mjs scripts/test_comment_rules.mjs
python -m unittest discover -s scripts -p "test_*.py"
python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json
```

### Step 5.1 Worker Mutation Proof Matrix (Run WITHOUT `REHAB_ROLE=lead`, Exact Reverse Edit — NEVER `git reset`)

| Probe | Rule / Guard | Deliberate 1-Line Violation | Proof Command | Expected Failure | Exact Reversal & Green Proof |
|---|---|---|---|---|---|
| M1 | `SLOP-001` | Append `# Initialize temporary proof` to `scripts/economy_systems_harness.py` | `python tools/rehab/anti_slop_lint.py --repo . --changed-only --baseline .rehab-baseline.json` | Exit `1`, stdout contains `[SLOP-001]` | Remove exact appended line -> rerun exits `0` |
| M2 | `ARCH-001` | Create `game/src/types/_rehab_arch1_probe.py` containing `from game.ui import hud` | `python tools/rehab/anti_slop_lint.py --repo . --changed-only --baseline .rehab-baseline.json` | Exit `1`, stdout contains `[ARCH-001]` (`'types' imports higher layer 'ui'`) | Delete probe file (& empty temp `game/` dirs) -> rerun exits `0` |
| M3 | `ARCH-002` | Create `game/src/_rehab_arch2_probe.py` containing `import tools.rehab.anti_slop_lint` | `python tools/rehab/anti_slop_lint.py --repo . --changed-only --baseline .rehab-baseline.json` | Exit `1`, stdout contains `[ARCH-002]` | Delete probe file (& empty temp `game/` dirs) -> rerun exits `0` |
| M4 | `GAME-001` | Create `scripts/_rehab_game_probe.py` containing `CMD = "gltfpack -i avatar.vrm -o out.vrm"` | `python tools/rehab/anti_slop_lint.py --repo . --changed-only --baseline .rehab-baseline.json` | Exit `1`, stdout contains `[GAME-001]` | Delete probe file -> rerun exits `0` |
| M5 | `GAME-002` *(Unity-scoped)* | Write UTF-8 `.rehab-tmp/unity-lint.json` (copy of `.rehab-lint.json` with `"engine": "unity"`) + `scripts/_rehab_game_probe.py` containing `CMD = "gltfpack -i a.glb -o b.glb -cz"` | `python tools/rehab/anti_slop_lint.py --repo . --config .rehab-tmp/unity-lint.json --changed-only --baseline .rehab-baseline.json` | Exit `1`, stdout contains `[GAME-002]` | Delete probe file & `.rehab-tmp/unity-lint.json` -> rerun exits `0` |
| M6 | `GAME-003` | Create `scripts/_rehab_game_probe.py` containing `import pickle; pickle.load(open("x.pkl", "rb"))` | `python tools/rehab/anti_slop_lint.py --repo . --changed-only --baseline .rehab-baseline.json` | Exit `1`, stdout contains `[GAME-003]` | Delete probe file -> rerun exits `0` |
| M7 | `GAME-004` | Create `scripts/_rehab_game_probe.py` containing `URL = "https://api.cloud.scenario.com/v1"` | `python tools/rehab/anti_slop_lint.py --repo . --changed-only --baseline .rehab-baseline.json` | Exit `1`, stdout contains `[GAME-004]` | Delete probe file -> rerun exits `0` |
| M8 | `guard_protected_paths.py` | Write 3 UTF-8 JSON files inside `.rehab-tmp/` (unprotected, avoiding Claude Code outer `PreToolUse` self-trigger!): `.rehab-tmp/m8a.json` = `{"tool_name":"Edit","tool_input":{"file_path":"GEMINI.md"}}`; `.rehab-tmp/m8b.json` = `{"tool_name":"Bash","tool_input":{"command":"python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json --ratchet-baseline"}}`; `.rehab-tmp/m8c.json` = `{"tool_name":"Edit","tool_input":{"file_path":"scripts/economy_systems_harness.py"}}` | **PowerShell 5.1 (run separately, check `$LASTEXITCODE`):** `Get-Content -Raw .rehab-tmp\m8a.json \| python tools/rehab/guard_protected_paths.py`, then `m8b.json`, then `m8c.json` *(POSIX: `python3 tools/rehab/guard_protected_paths.py < .rehab-tmp/m8a.json`)* | (a) Exit `2` + `[RW-GUARD]` on stderr; (b) Exit `2` + `[RW-GUARD]` on stderr; (c) Exit `0` | Delete `.rehab-tmp/m8a.json`, `m8b.json`, `m8c.json`; confirm `git status --porcelain` shows only `?? rehab-plan.md` |

---

## 7. Cold Plan Audit & Handover

### Fresh Read-Only Sub-Agent Audit Summary (2026-12-05 — All 5 Checks Audited & Every Finding Fixed Directly in This Plan)

| Check | Initial Verdict | Findings Identified by Cold Auditor | Direct Fix Applied in `rehab-plan.md` (and Session-1 `.rehab-tmp/` Hygiene) |
|---|---|---|---|
| **1. Goal Fit** | PASS w/ 1 Medium | `GEMINI.md` at `4,800` chars (`1,200/1,200` tokens) left `0` chars of headroom between `T1.4` and `T3.2` (CP3B); risk of `CLI_INVOCATION_RE` misparsing `.py (lines ...)` | Required `T1.4` to tighten `GEMINI.md` to `<= 4,620` chars (`<= 1,155` tokens, reserving `>= 180` chars for CP3B) and mandated colon-attached `file:line` format in `T3.2`. |
| **2. Completeness** | FAIL -> **RESOLVED** | (a) **[CRITICAL]** Ad-hoc Session-1 `.py` files in `.rehab-tmp/` broke `comment_rules.ts --strict .` & `studio_benchmark.py --strict`, and neither ignored `.rehab-tmp`/`.archive`; (b) **[CRITICAL]** `T1.3` Verify (`test_check_repository.py`) raced against concurrent CP1 Wave 1 (`T1.1`/`T1.2`/`T1.4`); (c) **[HIGH]** `T4.4` (`comment_rules.ts`) and `T4.6` (`studio_benchmark.py`) raced against sibling CP4 workers; (d) **[HIGH]** Inline `M8(b)` stdin echo / `python -c` self-triggered Claude Code's outer `PreToolUse` hook; (e) **[MEDIUM]** 3 CI checks (`audit-roster`, `audit-pipelines`, `anchors`) + `--why-only` missing from §1C/CP4/§6; (f) **[MEDIUM]** `T1.5` missed `wiki/SKILLS.md` Category Overview sum (`71 -> 73`); (g) **[LOW]** `.pre-commit-config.yaml` omitted `--strict` on `comment-rules`. | (a) Deleted all ad-hoc Session-1 `.py` files from `.rehab-tmp/` and verified `comment_rules.ts --strict .` (`0` violations) & `studio_benchmark.py --strict` (`100.00/100.00`), added Preflight check in §5, added `".rehab-tmp"` & `".archive"` to `IGNORED_DIRS` in `T2.1` (`comment_rules.ts`) and `ignored_dirs` in `T4.6` (`studio_benchmark.py`); (b) Scoped `T1.3` Verify to `py_compile` + `comment_rules.ts` and deferred `test_check_repository.py` to CP1 gate; (c) Split CP4 into Wave 1 (`T4.1`,`T4.2`,`T4.3`,`T4.5`,`T4.7`) -> Wave 2 (`T4.4`,`T4.6`); (d) Switched M8 to file-backed `.rehab-tmp/m8{a,b,c}.json` piped via `Get-Content -Raw`; (e) Added all 4 commands to §1C, CP4, §5.2, and §6; (f) Added Category Overview count update to `T1.5`; (g) Added `--strict` to `.pre-commit-config.yaml` `comment-rules` hook. |
| **3. Isolation & Safety** | PASS w/ 2 Medium, 1 Low | (a) 6 CP3A/CP4 companion test suites were not locked in `protected_paths`; (b) Slight wording tension in §5 Rule 2 vs `T3.2` / `--ratchet-baseline`; (c) Missing `?? rehab-plan.md` note in §5 Rule 5 ownership gate. | (a) Added all 6 companion test suites (`test_telemetry_pipeline.py`, `test_studio_curator.py`, `test_asset_pipeline.py`, `test_grading_rubric.py`, `test_release_compliance_pipeline.py`, `test_studio_benchmark.py`) to `protected_paths` in `T2.2`; (b) Aligned §5 Rule 2 verbatim with `MASTER-REHAB-PROMPT.md:172`; (c) Clarified expected `?? rehab-plan.md` in §5 Rule 6. |
| **4. Engine Non-Destruction & Ratchet Safety** | PASS w/ 1 Low | Missing explicit `line_caps` non-growth reminder in CP4 pitfalls for `>400` LOC monoliths. | Added explicit `LOC <= CP2 baseline line_cap` invariant to CP4 header and `T4.1`–`T4.6` pitfalls. |
| **5. First-Time Buildability** | FAIL -> **RESOLVED** | (a) **[HIGH]** `$env:REHAB_KIT_DIR` empty in fresh PowerShell 5.1 shells without User-env fallback; (b) **[HIGH]** PowerShell 5.1 UTF-16LE / UTF-8-BOM file-writing hazard; (c) **[HIGH]** Missing runnable PowerShell 5.1 commands for M8 piping and CP5.3 `.archive/rehab-plans/` creation; (d) **[MEDIUM]** Manual transcription risk for 65 submodule paths in `T2.2`. | (a) Added PowerShell 5.1 User-env fallback snippet to header, Preflight Step 0, and `T1.1`/`T1.2`/`T2.1`/`T2.2`; (b) Added mandatory UTF-8 no-BOM write rule in §3 and §5; (c) Added runnable PowerShell 5.1 & POSIX commands for M8 and `T5.3`; (d) Embedded exact deterministic Python generator script in `T2.2` reading all 65 `.gitmodules` paths. |

### Handover to Session 4 (Fresh Lead — Resume at Checkpoint 5: 5.1 -> 5.2 -> 5.3)
- **Session 1 Status:** COMPLETE (read-only preflight, branch `rehab/2026-12-05`, tag `pre-rehab/2026-12-05`, `.rehab-tmp/` excluded & cleaned, human `APPROVE ALL`, cold-audited `rehab-plan.md`).
- **Session 2 Status:** COMPLETE (2 checkpoints committed / 7 worker dispatches):
  - **CP1 committed:** `d604e0b` (`GEMINI.md` 40 lines / 4,595 chars / 1,149 tok; `.cursorrules` 2 lines; `planner` & `gc-sweeper` skills + wiki sync to 73 skills; all 10 CP1 checks green).
  - **CP2 committed:** `3cf276c` (`tools/rehab/` 4 scripts verbatim; `comment_rules.ts` ignores; `.rehab-lint.json`, `.rehab-baseline.json` [`63`], `.pre-commit-config.yaml`, `.claude/settings.json`; all 5 CP2 checks green).
- **Session 3 Status:** COMPLETE (concrete handoff cap reached: **2 checkpoints committed [CP3A+CP3B, CP4] / 8 worker dispatches**):
  - **CP3A committed:** `4b246bd` (`.agents/skills/telemetry-analyst/resources/godot_telemetry_client.gd` trimmed `401 -> 399` LOC via 2 blank lines only; all 4 CP3A checks green; baseline ratcheted `63 -> 62`).
  - **CP3B committed:** `7e65d86` (`GEMINI.md` updated with colon-attached Golden Exemplars `scripts/economy_systems_harness.py:16-105`, `scripts/wiki_sync.py:45-120`, `scripts/test_wiki_sync.py:25-96` — 41 lines / 4,750 LF chars / 1,188 est. tokens `<= 1,200`; all 4 CP3B checks green; baseline unchanged at `62`).
  - **CP4 committed:** `09fd367` (Wave 1 `T4.1`/`T4.2`/`T4.3`/`T4.5`/`T4.7` + Wave 2 `T4.4`/`T4.6` across 8 owned files, net `-227` lines; `studio_benchmark.py` `ignored_dirs` now excludes `.rehab-tmp` and `.archive`; all 19 CP4 checks green including `studio_benchmark.py --strict` `100.00/100.00`, `271/271` Python tests, `27 pass / 1 skip / 0 fail` Node tests, `0` violations on `comment_rules.ts --strict .` and `--diff pre-rehab/2026-12-05 --why-only`; baseline ratcheted `62 -> 40` with `0 SLOP-001`, `0 SLOP-003`, `40 SLOP-002` and all 6 modified monolith `line_caps` strictly reduced).
  - **Working Tree State:** Clean except expected untracked `?? rehab-plan.md`; rollback tag `pre-rehab/2026-12-05` intact at `70a243b`; `HEAD` at `09fd367` on `rehab/2026-12-05`.
- **Session 4 Status:** COMPLETE (**Checkpoint 5: `5.1 -> 5.2 -> 5.3`** finished cleanly; all 5 ACs satisfied):
  - **CP5.1 (`T5.1`) PASS:** Dedicated verification worker (`REHAB_ROLE` unset) executed all 8 mutation probes (`10` checks: `M1`–`M7`, `M8a`/`M8b`/`M8c`), confirmed expected exit codes and verbatim `[RULE]`/`[RW-GUARD]` diagnostics, reversed every probe via exact edit/deletion (zero `git` mutations), and left a clean working tree independently verified by Lead.
  - **CP5.2 (`T5.2`) PASS:** Clean-context strictly read-only Blind Evaluator (inputs restricted to `GEMINI.md`, `rehab-plan.md` §1 lines 1–118, `$REHAB_KIT_DIR/MASTER-REHAB-PROMPT.md`, and direct repository inspection) executed `repo_rehab_scan.py . --out-dir .rehab-tmp/after` plus all 19 verification commands (`20/20` exit `0`) and emitted the honest Before vs. After Rehab Scorecard below (`PASS WITH STEP 5.3 PENDING`).
  - **CP5.3 (`T5.3`) COMPLETE:** Step 5.1 logs and Step 5.2 scorecard appended below, `.rehab-tmp/` deleted, `rehab-plan.md` archived to `.archive/rehab-plans/2026-12-05-rehab-plan.md`, and final path-scoped commit created on `rehab/2026-12-05`.
- **Rehab Complete:** Branch `rehab/2026-12-05` is ready for human review/PR against `main` (with rollback tag `pre-rehab/2026-12-05` preserved at `70a243b`).

---

## 8. Checkpoint 5 Execution Evidence (Step 5.1 Mutation Proofs & Step 5.2 Blind Evaluator Scorecard)

### 8.1 Step 5.1 — Worker Mutation Proof Suite Logs (`T5.1`, `REHAB_ROLE` Unset)

Preflight confirmed `$env:REHAB_ROLE` unset (`REHAB_ROLE=[]`) and `Test-Path game` = `False`. Zero mutating git commands were run; all temporary probes were reversed via exact `edit_file` / `Remove-Item`.

| Probe | Target / Payload | Trigger Exit | Verbatim Diagnostic Line | Reversal Action | Post-Reversal Exit |
|---|---|---:|---|---|---:|
| **M1** (`SLOP-001`) | Append `# Initialize temporary proof` to `scripts/economy_systems_harness.py` | `1` | `[SLOP-001] scripts/economy_systems_harness.py:572 -- AI comment slop (narration): # Initialize temporary proof` (also triggered `[SLOP-002]` baseline cap `571 -> 572`) | Exact reverse `edit_file` (restored `23123` bytes, `git diff` empty) | `0` |
| **M2** (`ARCH-001`) | `game/src/types/_rehab_arch1_probe.py`: `from game.ui import hud` | `1` | `[ARCH-001] game/src/types/_rehab_arch1_probe.py:1 -- Backward layer import: 'types' imports higher layer 'ui' (game.ui)` | `Remove-Item -Recurse -Force game` (`Test-Path game` = `False`) | `0` |
| **M3** (`ARCH-002`) | `game/src/_rehab_arch2_probe.py`: `import tools.rehab.anti_slop_lint` | `1` | `[ARCH-002] game/src/_rehab_arch2_probe.py:1 -- Shipping code imports quarantined authoring path 'tools/rehab' (tools.rehab.anti_slop_lint)` | `Remove-Item -Recurse -Force game` (`Test-Path game` = `False`) | `0` |
| **M4** (`GAME-001`) | `scripts/_rehab_game_probe.py`: `CMD = "gltfpack -i avatar.vrm -o out.vrm"` | `1` | `[GAME-001] scripts/_rehab_game_probe.py:1 -- gltfpack invoked on a .vrm avatar file` | `Remove-Item -Force scripts\_rehab_game_probe.py` | `0` |
| **M5** (`GAME-002`) | `.rehab-tmp/unity-lint.json` (UTF-8 no-BOM, `"engine": "unity"`) + `scripts/_rehab_game_probe.py`: `CMD = "gltfpack -i a.glb -o b.glb -cz"` | `1` | `[GAME-002] scripts/_rehab_game_probe.py:1 -- Unity glTFast 6.2 incompatible gltfpack flag detected (-cz, -ce khr, or -tw)` | `Remove-Item -Force scripts\_rehab_game_probe.py, .rehab-tmp\unity-lint.json` | `0` |
| **M6** (`GAME-003`) | `scripts/_rehab_game_probe.py`: `import pickle; pickle.load(open("x.pkl", "rb"))` | `1` | `[GAME-003] scripts/_rehab_game_probe.py:1 -- Unsafe deserialization call pickle.load()` | `Remove-Item -Force scripts\_rehab_game_probe.py` | `0` |
| **M7** (`GAME-004`) | `scripts/_rehab_game_probe.py`: `URL = "https://api.cloud.scenario.com/v1"` | `1` | `[GAME-004] scripts/_rehab_game_probe.py:1 -- Paid Scenario API endpoint/plugin referenced without allow_paid_scenario_api approval` | `Remove-Item -Force scripts\_rehab_game_probe.py` | `0` |
| **M8a** (`RW-GUARD`) | `.rehab-tmp/m8a.json`: Edit `GEMINI.md` | `2` | `[RW-GUARD] Blocked write to protected path 'gemini.md' -- matched 'gemini.md'.` | `Remove-Item -Force .rehab-tmp\m8a.json` | N/A (deleted) |
| **M8b** (`RW-GUARD`) | `.rehab-tmp/m8b.json`: Bash `--ratchet-baseline` | `2` | `[RW-GUARD] Blocked shell mutation targeting protected path '.rehab-baseline.json' -- matched '.rehab-baseline.json'.` | `Remove-Item -Force .rehab-tmp\m8b.json` | N/A (deleted) |
| **M8c** (`RW-GUARD`) | `.rehab-tmp/m8c.json`: Edit `scripts/economy_systems_harness.py` | `0` | *(allowed — no stderr block)* | `Remove-Item -Force .rehab-tmp\m8c.json` | N/A (deleted) |

#### Verbatim Step 5.1 Probe Diagnostics
```text
--- M1 ---
[SLOP-002] scripts/economy_systems_harness.py:401 -- File has 572 lines (limit: 400) (grew past baseline cap 571)
[SLOP-001] scripts/economy_systems_harness.py:572 -- AI comment slop (narration): # Initialize temporary proof
anti_slop_lint: FAIL (2 error(s), 0 warning(s)) | EXIT=1 -> post-reversal: anti_slop_lint: PASS (0 error(s)) | EXIT=0

--- M2 ---
[ARCH-001] game/src/types/_rehab_arch1_probe.py:1 -- Backward layer import: 'types' imports higher layer 'ui' (game.ui)
anti_slop_lint: FAIL (1 error(s), 0 warning(s)) | EXIT=1 -> post-reversal: anti_slop_lint: PASS (0 error(s)) | EXIT=0

--- M3 ---
[ARCH-002] game/src/_rehab_arch2_probe.py:1 -- Shipping code imports quarantined authoring path 'tools/rehab' (tools.rehab.anti_slop_lint)
anti_slop_lint: FAIL (1 error(s), 0 warning(s)) | EXIT=1 -> post-reversal: anti_slop_lint: PASS (0 error(s)) | EXIT=0

--- M4 ---
[GAME-001] scripts/_rehab_game_probe.py:1 -- gltfpack invoked on a .vrm avatar file
anti_slop_lint: FAIL (1 error(s), 0 warning(s)) | EXIT=1 -> post-reversal: anti_slop_lint: PASS (0 error(s)) | EXIT=0

--- M5 ---
[GAME-002] scripts/_rehab_game_probe.py:1 -- Unity glTFast 6.2 incompatible gltfpack flag detected (-cz, -ce khr, or -tw)
anti_slop_lint: FAIL (1 error(s), 0 warning(s)) | EXIT=1 -> post-reversal: anti_slop_lint: PASS (0 error(s)) | EXIT=0

--- M6 ---
[GAME-003] scripts/_rehab_game_probe.py:1 -- Unsafe deserialization call pickle.load()
anti_slop_lint: FAIL (1 error(s), 0 warning(s)) | EXIT=1 -> post-reversal: anti_slop_lint: PASS (0 error(s)) | EXIT=0

--- M7 ---
[GAME-004] scripts/_rehab_game_probe.py:1 -- Paid Scenario API endpoint/plugin referenced without allow_paid_scenario_api approval
anti_slop_lint: FAIL (1 error(s), 0 warning(s)) | EXIT=1 -> post-reversal: anti_slop_lint: PASS (0 error(s)) | EXIT=0

--- M8a / M8b / M8c ---
M8a: [RW-GUARD] Blocked write to protected path 'gemini.md' -- matched 'gemini.md'. | M8A_EXIT=2
M8b: [RW-GUARD] Blocked shell mutation targeting protected path '.rehab-baseline.json' -- matched '.rehab-baseline.json'. | M8B_EXIT=2
M8c: (allowed) | M8C_EXIT=0
```
- **Lead Independent Post-5.1 Verification:** `git status --porcelain` = `?? rehab-plan.md`, `git diff --name-only` = empty, `Test-Path game` = `False`, `.rehab-tmp/` = `rehab-scan-report.json` + `rehab-scan-report.md`, `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json` = `anti_slop_lint: PASS (0 error(s))` (`EXIT=0`).

---

### 8.2 Step 5.2 — Clean-Context Blind Evaluator Scorecard (`T5.2`, Strictly Read-Only)

- **Audit Scope:** Strictly read-only blind evaluation (inputs restricted to `GEMINI.md`, `rehab-plan.md` lines 1–118, `$REHAB_KIT_DIR/MASTER-REHAB-PROMPT.md`, and direct repository inspection/verification; zero worker logs or `rehab-plan.md` lines 119+ read).
- **Evaluated Branch / HEAD:** `rehab/2026-12-05` @ `09fd367` (`5` commits ahead of rollback tag `pre-rehab/2026-12-05` @ `70a243b`).
- **Runtime Environment:** Windows PowerShell 5.1, `Python 3.12.10`, `Node v24.22.3`.
- **Overall Verdict:** **`PASS WITH STEP 5.3 PENDING`** (all Step 5.3 actions now completed below).

#### Before vs. After Quantitative Comparison
*(Apples-to-apples scope note: Pre-rehab §1A scan ran before `.rehab-lint.json` existed and included 22 vendored upstream skills [`1,140` files / `288,558` code lines]; post-rehab `.rehab-tmp/after/rehab-scan-report.json` automatically loads `.rehab-lint.json` `exclude_paths` [65 submodules + 22 vendored skills + `tools/rehab/**` + `.rehab-tmp/**` + `.archive/**`], scanning `214` first-party files [`55,517` code lines]. Code-quality deltas compare apples-to-apples against §1B First-Party Baseline.)*

| Metric | Pre-Rehab (`70a243b` / §1A–§1B) | Post-Rehab (`09fd367` / `.rehab-tmp/after`) | Delta | Status |
|---|---:|---:|---|---|
| First-party `anti_slop_lint` raw violations (no baseline) | `63` | `40` | `-23` (`-36.5%`) | PASS |
| `.rehab-baseline.json` fingerprints (ratchet sequence) | `63` (CP2 init) | `40` (`63 -> 62 -> 40`) | `-23` | PASS |
| First-party `SLOP-001` (narration / banner / commented code) | `0` | `0` | `0` | PASS |
| First-party `SLOP-002` (`>400` LOC monoliths) | `41` | `40` | `-1` | PASS |
| `godot_telemetry_client.gd` LOC | `401` | `399` | `-2` (blank lines only) | PASS |
| First-party `SLOP-003` (`>=10`-line duplicate clusters) | `22` (across 8 files) | `0` | `-22` (`-100%`) | PASS |
| First-party `SLOP-004` / `ARCH-001` / `ARCH-002` / `GAME-001..004` | `0` | `0` | `0` | PASS |
| Post-scan first-party code lines / dup clusters / hazards | `—` | `55,517` LOC / `0` / `0` | clean | PASS |
| `GEMINI.md` lines (cap `<= 120`) | `36` | `41` | `+5` | PASS |
| `GEMINI.md` LF chars / raw bytes (cap `<= 4,800` LF) | `4,800` / `4,839` | `4,750` / `4,796` | `-50` / `-43` | PASS |
| `GEMINI.md` est. tokens (`model_efficiency` / `repo_rehab_scan`, cap `<= 1,200`) | `1,200` / `1,209` | `1,188` / `1,199` | `-12` / `-10` | PASS |
| `AGENTS.md` / `CLAUDE.md` / `.cursorrules` shim lines (cap `<= 10`) | `3` / `1` / absent | `3` / `1` / `2` | `.cursorrules` added | PASS |
| Scanner-detected linters / deterministic hooks | `0` / `0` | `1` / `2` | `+1` / `+2` | PASS |
| Repo skills (`repo_rehab_scan` / `studio_curator`) | `74` / `71` | `76` / `73` | `+2` (`planner`, `gc-sweeper`) | PASS |
| Submodules modified (out of `65`) | `0` | `0` | `0` | PASS |
| `studio_benchmark.py --strict` score (probes) | `100.00 / 100.00` (`36/36`) | `100.00 / 100.00` (`36/36`) | `0.00` | PASS |
| `comment_rules.ts --strict .` files / violations | `56` / `0` | `56` / `0` | `0` | PASS |
| Python `unittest` (`scripts/test_*.py`) | `271` OK | `271` OK | `0` | PASS |
| Node `--test` (4 suites) | `28` (`27` pass, `1` skip, `0` fail) | `28` (`27` pass, `1` skip, `0` fail) | `0` | PASS |
| `studio_curator.py check` verdict / findings | `PASS` (`0 P0, 0 P1, 8 P2, 1 P3`) | `PASS` (`0 P0, 0 P1, 8 P2, 1 P3`) | `0` | PASS |

#### Full 20-Command Blind Verification Ledger (All Exit `0`)
| # | Command | Exit | Verbatim / Observed Result |
|---:|---|---:|---|
| 1 | `python tools/rehab/repo_rehab_scan.py . --out-dir .rehab-tmp/after` | `0` | `214` files, `55,517` LOC, `0` slop, `0` commented code, `40` monoliths, `0` dup clusters, `0` game-prod hazards |
| 2 | `python scripts/check_repository.py` | `0` | `Repository checks passed` |
| 3 | `python scripts/done_contract.py ci-check` | `0` | `valid: true`, `node_count: 14`, `errors: []` |
| 4 | `python scripts/wiki_sync.py index --check` | `0` | `stale: false`, `updated: false`, `missing_blocks: []` |
| 5 | `python scripts/model_efficiency.py audit` | `0` | `valid: true`, `profiles_audited: 43`, `deprecated_pins: []`, `errors: []` |
| 6 | `python scripts/model_efficiency.py sync-agents --check` | `0` | `valid: true`, `profiles_checked: 43`, `drifted_count: 0` |
| 7 | `python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200` | `0` | `valid: true`, `GEMINI.md: 1188`, `AGENTS.md: 46`, `CLAUDE.md: 3`, `max_agent: 732` |
| 8 | `python scripts/studio_orchestrator.py audit-roster --format json` | `0` | `valid: true`, `total_agents: 43`, `unassigned_roles: []`, `missing_reviewers: []` |
| 9 | `python scripts/studio_orchestrator.py audit-pipelines --format json` | `0` | `valid: true`, `unmapped_skills: []`, `unreferenced_mcps: []`, `errors: []`, `warnings: []` |
| 10 | `python scripts/grading_rubric.py anchors --format json` | `0` | `schema_version: 1.0.0`, `5` domains, `default_pass_threshold: 10.0` |
| 11 | `python scripts/studio_curator.py check` | `0` | `verdict: PASS` (`0 P0, 0 P1, 8 P2, 1 P3`; `43` agents, `73` skills, `66` linked repos) |
| 12 | `python scripts/shader_vfx_pipeline.py toolkit-audit` | `0` | `valid: true`, `496` files audited, `479` GLSL files |
| 13 | `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share` | `0` | `valid: true`, `0` errors, `0` warnings (`22` vendored skills, `65` submodules) |
| 14 | `python scripts/studio_benchmark.py --strict` | `0` | `100.00 / 100.00 (Grade A+)`, `36/36` probes pass |
| 15 | `node scripts/comment_rules.ts --strict .` | `0` | `comment_rules: OK (56 file(s) checked, 0 violations)` |
| 16 | `node scripts/comment_rules.ts --diff pre-rehab/2026-12-05 --why-only` | `0` | `comment_rules: OK (0 file(s) checked, 0 violations)` |
| 17 | `node --check .agents/skills/telemetry-analyst/resources/cloudflare_worker.mjs` | `0` | Clean syntax check |
| 18 | `node --test scripts/test_telemetry_web_worker.mjs scripts/test_design_taste_frontend.mjs scripts/test_unslop_anything.mjs scripts/test_comment_rules.mjs` | `0` | `tests 28`, `pass 27`, `fail 0`, `skipped 1` (POSIX `sh` on Windows) |
| 19 | `python -m unittest discover -s scripts -p "test_*.py"` | `0` | `Ran 271 tests in 139.331s` — `OK` |
| 20 | `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json` | `0` | `anti_slop_lint: PASS (0 error(s))` *(read-only)* |

#### Acceptance Criteria & Honest Advisories
- **AC-1 (Isolation, Submodules & Cleanup):** `PASS` on branch `rehab/2026-12-05`, tag `pre-rehab/2026-12-05` @ `70a243b`, `0/65` submodule edits, `.git/info/exclude` containing `.rehab-tmp/`; `.rehab-tmp/` deletion and plan archival completed in Step 5.3.
- **AC-2 (Canonical Context, Shims & Workflow Skills):** `PASS` (`GEMINI.md` `41` lines / `4,750` LF chars / `1,188` tokens, passes `test_comment_rules.mjs`, passive 3D/export deltas + Golden Exemplars + `0` personal home paths; `AGENTS.md`/`CLAUDE.md`/`.cursorrules` shims `<= 10` lines; `planner` & `gc-sweeper` installed with required sections, agent refs, and wiki sync).
- **AC-3 (Mechanical Guardrails & Dual Linter):** `PASS` (4 `tools/rehab/` scripts byte-for-byte SHA-256 identical to `$REHAB_KIT_DIR`; `comment_rules.ts` & `studio_benchmark.py` harmonized; `.rehab-lint.json` covers `65/65` submodules + `22/22` vendored skills + `15` `protected_paths`; `.pre-commit-config.yaml` and `.claude/settings.json` strictly read-only).
- **AC-4 (Bounded Deduplication & Ratchet):** `PASS` (`godot_telemetry_client.gd` `401 -> 399` LOC via 2 blank lines only; all `22` first-party `SLOP-003` duplications eliminated; `.rehab-baseline.json` ratcheted `63 -> 62 -> 40` with `0` line-cap growth post-CP2; pre-baseline nuance: `scripts/check_repository.py` grew `+1` line `1911 -> 1912` in CP1 prior to CP2 baseline init for `_EXTERNAL_MD_FILENAMES`).
- **AC-5 (Zero Regressions, Mutation Proofs & Blind Eval):** `PASS` (all 20 blind checks exit `0`, combined with Step 5.1's `10/10` mutation proofs in §8.1).
- **Honest Non-Blocking Advisories Noted for Optional Follow-Up PRs:**
  1. `.github/workflows/studio-ci.yml` does not yet invoke `python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json` (currently enforced in `.pre-commit-config.yaml` and `.claude/settings.json`).
  2. `scripts/test_design_taste_frontend.mjs` and `scripts/test_unslop_anything.mjs` (intentionally unlocked for `T4.7`) can now be appended to `.rehab-lint.json` `protected_paths` in a follow-up PR if desired.
  3. `GEMINI.md` sits `50` LF chars / `4` CRLF bytes under `4,800` (`1,188`/`1,199` est. tokens vs `1,200` ceiling) — future edits should stay mindful of this headroom.
  4. Golden Exemplar ranges `scripts/economy_systems_harness.py:16-105` and `scripts/wiki_sync.py:45-120` point to clean code but stop mid-function / one line before a final `return` (`scripts/test_wiki_sync.py:25-96` ends cleanly on a method boundary).
  5. `0` skills were archived to `.archive/rehab-skills/` per human-approved Table A `APPROVE ALL` override (preserving `studio_benchmark.py` `100/100` and 43-agent contracts).
- **Blind Evaluator Read-Only Self-Check:** `git status --porcelain` = `?? rehab-plan.md`, `git diff --name-only` = empty, `git diff --cached --name-only` = empty (confirmed independently by Lead).
