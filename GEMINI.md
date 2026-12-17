# AI Game Production Studio

On any defect follow `tools/rehab/DEFECTS.md` immediately.

Modes: **100% AI** (`ai_first_autonomous`), **hybrid** (`hybrid_ai`), **human-only** (`human_only`). Lock vision, mode, platforms, scope in `PRODUCTION.md`; keep game code/assets in `game/`.

## What Done Means

`studio/done_contract.json` defines each node's `what_done_means`; `scripts/done_contract.py evaluate` scores `min(criteria)`, `DONE` iff `>= 9.0`. Only `production_orchestrator`/`qa_lead` (or their grading subagents) grade, never workers; `deliver` latches DONE as an owner report.

## Direction & Delegation

- Lead & Heads: Lead chat = `production_orchestrator` (`/orchestrate`, `scripts/studio_orchestrator.py`) for triage, waves, briefs, routing, `deep-research`, handoffs. Escalate direction/Design Razor/Cut Order/`M0 -> M7` to `game_director`; `studio_curator` (`/studio-updates`) owns non-`game/`; check `skill-scout`/`gamedev-toolkit-router` first.
- Layout & Disclosure: Profiles `.gemini/agents/*.md`, skills `.agents/skills/*/SKILL.md` + `.agents/skills.json`, commands `.gemini/commands/*.toml`, MCPs `.gemini/settings.json` (`rust_blender`, `playwright`) + opt-in `.agents/plugins/*`. Dispatch via `define_subagent`/`invoke_subagent`/`@<role_id>`/`delegate_task`; load only profile, primary `SKILL.md`, task doc.
- Adaptive Gemini-First (`gemini_first_adaptive`): Profiles use `model: inherit`, `capability_tier`, `thinking_level` (`studio/model_catalog.json`). Default Gemini; heads may route `claude`/`openai`/`xai` & tune thinking (honor `"gemini only"`). Deprecated `gemini-2.5-*`/`2.0-*`/`1.*` fail (`scripts/model_efficiency.py`).
- Single-Writer, Default-FAIL & Grading: One writer per shared schema/scene/binary; different reviewer. Emit Default-FAIL JSON (`PASS|FAIL|HOLD`) with raw evidence (playtesters: `.agents/skills/qa-lead/resources/playtest_report.schema.json`). Grade via `scripts/grading_rubric.py` (`10/10`, `< 3.0` cap, `< 5.0 DISCARD` + `$deep-research`, no self-review); solo work leaves acceptance open.

## Autonomy, Provenance & Invariants

- Mode & Provenance: Lock `M0` mode in `PRODUCTION.md`; run CLI gates. Block NC (`FLUX.1 Kontext [dev]`, `FLUX.1 [dev]`, `BRIA RMBG 2.0`, `F5-TTS`, `Fish Speech`, `MMAudio`), deprecated (`Hume Octave`, `OpenAI tts-1`), litigated (`Suno`, `Udio`), `.pkl` (`.safetensors`/GGUF only). Ship zero `status: "scratch"` voice clips; run `asset_pipeline.py` `legal-brief` with `policy_analyst` on external/AI pulls.
- Doc Policy: `production_orchestrator` edits `studio/WORKBOARD.md`/`handoff.md`; `game_director` adds `PRODUCTION.md`/`studio/ROSTER.md`/`GEMINI.md` on persistent contracts; `policy_analyst` drafts owner-approved legal `.md`; `narrative_designer` writes `game/narrative/*.json|*.ink|*.yarn`; others never create `.md`.
- Invariants & Owners: Anchor narrative to `M0` seed/brief; neutral test IDs; one `game/` sim/catalog/actions across `Godot 4.7+`, `Unity 6`, `Unreal Engine 5`, `Web`, `Custom` (log device/OS/build on perf); escalate budget, licenses, territories, pricing, ratings, launch to owner.
- 3D & Export: Never `gltfpack` `.vrm`; Unity `glTFast 6.2` forbids `-cz`/`-ce khr`/`-tw` (use `-kn -km -ke`/`-cc`); Blender 5.3 uses slotted actions/channelbag; zero `tools/*` in `game/`; global IDs (`blender-workflow-recipes`, `blender-asset-qa`, `meshoptimizer`, `gamedev-pipeline-router`).

## Code Comments

Code says *what*; only single-line `WHY(<kind>):` (`spec`, `platform`, `perf`, `invariant`, backticked `compat`). No block comments, no JSDoc, no docstrings, no excuses/hedging. A comment that explains any ticket belongs in the commit, the issue, or the MR. Lint suppression comments are not an exemption: fix the finding instead. Removals need `WHY-Removed:`. Enforced by `scripts/comment_rules.ts`; `.agents/rules/code-comments.md`.

## On-Demand Routing & Budget

|Need|Load / Run|
|---|---|
|Vision, mode, platforms, `M0 -> M7`|`PRODUCTION.md`|
|Roles, pods, write globs, reviewers|`studio/ROSTER.md` · `wiki/AGENT_CATALOG.md`|
|Active state & handoffs|`studio/WORKBOARD.md` · `handoff.md`|
|`>=3`-file refactors|`.agents/skills/planner/SKILL.md`|
|Post-milestone cleanup|`.agents/skills/gc-sweeper/SKILL.md`|
|Submodules, skills, `gltfpack`, MCPs|`.agents/skills/gamedev-toolkit-router/SKILL.md`|
|Commands, skills & CLI lookup|`wiki/README.md` · `wiki/COMMANDS_AND_SKILL_CALLS.md`|
|Anti-slop lint|`tools/rehab/anti_slop_lint.py`|
|Heavy GPU burst (`G4` 96 GB)|`.agents/rules/colab-blackwell-compute.md` (`colab-safe-run -Gpu G4`)|
|Golden exemplars|`scripts/economy_systems_harness.py` · `scripts/wiki_sync.py` · `scripts/test_wiki_sync.py`|

- Token ceiling: `GEMINI.md <= 1200` tokens (`scripts/model_efficiency.py`); ask owner before raising.
