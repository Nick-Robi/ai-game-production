# Model Efficiency, Provider Routing & Token Optimization Guide

> **Policy Invariant (`studio/model_catalog.json`, `schema_version: "2.0.0"`)**: Every studio agent uses adaptive Gemini-first capability-tier routing (`default_provider_policy: "gemini_first_adaptive"`, `autonomous_cross_family_routing: true`, `model: inherit`, `capability_tier`, `thinking_level`). Routine work defaults to available **Google/Gemini** models resolved dynamically at runtime. Head agents and orchestrators may **autonomously** select cross-family models (**Anthropic Claude**, **OpenAI GPT/Codex**, **xAI Grok**) and tune `thinking_level` at delegation boundaries whenever task effectiveness or independent cross-family grading warrants it — **no magic override phrase required** (honoring explicit `"gemini only"` prompts when requested). `studio/model_catalog.json` is an **advisory reference** that never breaks CI when new models ship or calendar days elapse.

## 1. Adaptive 5-Tier Capability Taxonomy & Advisory Benchmarks (Verified 2026-12-02)

### 1.1 Durable Capability Tiers (Zero-Maintenance Routing)

| `capability_tier` | Default `thinking_level` | Purpose | Advisory Gemini Examples | Advisory Cross-Family Examples |
|---|---:|---|---|---|
| `frontier_reasoning` | `high` (`xhigh` for M0/security/grading arbitration) | Multi-agent orchestration, stage-gate direction, threat modeling, legal/policy compliance, formal QA sign-off, telemetry, curation | `gemini-4-neon`, `gemini-4-carbon` | `claude-opus-5-5`, `claude-fable-5-2`, `gpt-6.2-astra`, `grok-4.7` |
| `frontier_coding` | `high` | Cross-engine simulation, deterministic netcode, AI/PCG solvers, ACID ledgers, shaders, rigs, systems/economy math, Vork Slang | `gemini-4-neon` | `claude-opus-5-5`, `gpt-6.2-sol`, `grok-4.7` |
| `frontier_multimodal` | `medium` (`high` for hero visual grading) | Art/UI/2D/3D/VFX/cinematics/audio/voice direction, narrative coherence | `gemini-4-argon` | `claude-sonnet-5-5`, `gpt-5.4`, `grok-4.7` |
| `balanced_workhorse` | `medium` | Level design, gameplay animation, AI pipeline batch ops, UX/publishing, autonomous QA bots, release ops, CLI harnesses, CI, structured playtesting | `gemini-4-hydrogen`, `gemini-3.8-flash` | `claude-sonnet-5-5`, `gpt-5.3-codex`, `grok-4.20-multi-agent` |
| `fast_throughput` | `low` | Bulk CC0/SPDX asset scraping, localization sweeps, blind-FTUE newcomer simulation | `gemini-3.5-flash-lite` | `claude-haiku-5-5`, `gpt-6-luna`, `grok-4.20` |

### 1.2 Advisory Google/Gemini Reference Lineup (`ai.google.dev`)

All Gemini 4 models use a **1M unified context window** (shared across input, thinking, and output tokens), up to 64K default / 1M long-decode output, native multimodal inputs (text, image, audio, video, PDF), context caching (~90% read discount), and configurable `thinking_level` (`low`, `medium`, `high`, `xhigh`). Thinking tokens are billed as output tokens—matching `thinking_level` to task complexity is a primary cost lever.

| Gemini Model ID | Tier | Context | Pricing (Input / Cached / Output per 1M) | Verified Efficiency & Benchmarks | Primary Studio Role Fit |
|---|---|---:|---|---|---|
| `gemini-4-neon` | Frontier Balanced Coding | 1M unified | `$3.00` / `$0.15` / `$15.00` | #1 Artificial Analysis Coding Agent Index (`58.6`); `65.2%` Terminal-Bench 4.1; **32% lower total task spend than Carbon** (`~$6.44–$6.86/task`) | `production_orchestrator`, `game_director`, `studio_curator`, `game_programmer`, `netcode_backend_engineer`, `gameplay_ai_pcg_engineer`, `account_engineer`, `technical_artist`, `technical_animator`, `systems_designer`, `economy_designer` |
| `gemini-4-carbon` | Frontier Deep Reasoning | 1M unified | `$2.00` intro (`$4.00` std) / `$0.20` / `$10.00` intro (`$20.00` std) | Deep long-horizon refactoring, security patching & verification (`75%` Ramp SWE-bench v2) | `security_engineer`, `policy_analyst`, `qa_lead`, `telemetry_analyst` |
| `gemini-4-argon` | Frontier Multimodal | 1M unified | `$2.00` intro (`$4.00` std) / `$0.20` / `$10.00` intro (`$20.00` std) | Leading multimodal/video comprehension (LVBench) & visual/audio aesthetic judgment | `art_director`, `ui_designer`, `character_artist`, `hunyuan3d_specialist`, `environment_artist`, `2d_art_animation_specialist`, `vfx_artist`, `cinematics_trailer_director`, `audio_director`, `voice_director`, `narrative_designer` |
| `gemini-4-hydrogen` | Agentic Workhorse | 1M unified | `$1.50` / `$0.15` / `$7.50` | `~2.5×` faster than older Flash; `76.1%` AutomationBench; `~$1.87/task` | `level_designer`, `gameplay_animator`, `ai_pipeline_artist`, `ux_researcher`, `publishing_strategist`, `autonomous_qa_engineer`, `release_engineer`, `playtester_genre_savant`, `playtester_chaos_breaker`, `playtester_story_explorer` |
| `gemini-3.8-flash` | Terminal/CLI Workhorse | 1M input / 64K out | `$0.75` intro (`$1.50` Jan 2027) / `$0.075` / `$3.75` intro (`$7.50` Jan 2027) | `90.8%` Terminal-Bench 2.1; `73.7%` DeepSWE v1.1 (`thinking_level`: `low`, `medium`, `high`) | `engine_harness_engineer`, `ci_expert`, `playtester_accessibility_ergonomist` |
| `gemini-3.5-flash-lite` | High-Throughput Lite | 1M input / 64K out | `$0.30` / `$0.03` / `$2.50` | Ultra-low latency & lowest cost multimodal model for bulk extraction & structured passes | `asset_scraper`, `localization_lead`, `playtester_casual_newcomer` |
| `gemini-3.1-pro-preview` | Legacy Fallback | 1M input / 64K out | `$2.00` (`≤200K`) / `$12.00` | Account-availability fallback when Gemini 4 endpoints are not yet enabled | Automatic fallback only |

#### Deprecation Guard
- `gemini-2.5-*`, `gemini-2.0-*`, `gemini-1.*` (and legacy `o3`, `o4-mini`, `grok-3`, `grok-code-fast-1`) are **hard-blocked** on agent profile pins and catalog defaults by `scripts/check_repository.py` (intentional hard gate so retired models never silently ship), and emit explicit **warnings** + `deprecated_pins` entries across all catalog fields (including `capability_tiers`, `gemini_fallback_order`, `task_profiles`, and `swarm_alternative_providers`) in `scripts/model_efficiency.py audit`.

### 1.3 Autonomous Cross-Family Routing Suggestions (Claude / OpenAI / xAI)

These models are **advisory reference examples** recorded in [`studio/model_catalog.json`](../studio/model_catalog.json) (`capability_tiers.*.cross_family_examples` and `swarm_alternative_providers`). Under `gemini_first_adaptive`, head agents and orchestrators may autonomously choose cross-family models at delegation boundaries for independent adversarial grading, complex architecture trade-offs, or superior domain accuracy without requiring a magic trigger phrase (unless the prompt explicitly requests `"gemini only"`).

| Provider | Model ID | Pricing (In / Cached / Out per 1M) | Suggested Swarm / Delegation Use Case |
|---|---|---|---|
| **Anthropic** | `claude-fable-5-2` | `$8.00` / `$0.20` / `$40.00` | Escalation for formal security reviews, policy/legal audits, and deep QA sign-off |
| **Anthropic** | `claude-opus-5-5` | `$4.00` / `$0.20` / `$20.00` | Second-opinion frontier architecture, multi-file gameplay/netcode coding, executive review |
| **Anthropic** | `claude-sonnet-5-5` | `$2.00` / `$0.10` / `$10.00` | High-craft UI/frontend polish, narrative dialogue voice, balanced swarm workers |
| **Anthropic** | `claude-haiku-5-5` | `$0.10–$0.50` / `$0.01–$0.05` / `$0.50` | Ultra-low-cost bulk classification, localization checks, novice FTUE checks |
| **OpenAI** | `gpt-6.2-astra` | Tiered API pricing | Deep mathematical/econometric proofs, security threat modeling, orchestration second opinions |
| **OpenAI** | `gpt-6.2-sol` | Tiered API pricing | High-scale agentic coding and cross-engine systems implementation |
| **OpenAI** | `gpt-5.4` | `$2.50` / `$0.25` / `$15.00` | `1.05M` context deep research, multimodal computer-use, visual/design critique |
| **OpenAI** | `gpt-5.3-codex` | `$1.75` / `$0.18` / `$14.00` | Terminal-intensive CI/CD, engine harnesses, automated bot/soak execution |
| **OpenAI** | `gpt-6-luna` / `gpt-5-mini` | `$0.25` / `$0.025` / `$2.00` (5-mini) | High-volume structured extraction, JSON schema verification, L10n checks |
| **xAI** | `grok-4.7` | `$2.00` / `$0.50` / `$6.00` (500K ctx) | Cost-efficient output tokens for coding, live-market publishing research, fast critiques |
| **xAI** | `grok-4.20` / `grok-4.20-multi-agent` | `$1.25` / `$0.20` / `$2.50` (1M–2M ctx) | Massive-context (up to 2M) parallel swarm sweeps, adversarial chaos fuzzing, soak-log triage |

*(Deprecated external models intentionally excluded: OpenAI `o3`, `o4-mini`; xAI `grok-3`, `grok-code-fast-1`.)*

## 2. Automated Adaptive Routing & Zero-Maintenance CI Workflow

All automation lives in [`scripts/model_efficiency.py`](../scripts/model_efficiency.py) backed by [`studio/model_catalog.json`](../studio/model_catalog.json) and tested by [`scripts/test_model_efficiency.py`](../scripts/test_model_efficiency.py).

### 2.1 Resolving a Role's Model at Runtime

```bash
python scripts/model_efficiency.py resolve --role game_programmer
python scripts/model_efficiency.py resolve --role game_programmer --available-models gemini-3.8-flash,gemini-3.5-flash-lite
python scripts/model_efficiency.py resolve --role game_programmer --provider claude --prompt "independent cross-family audit"
python scripts/model_efficiency.py resolve --role game_programmer --provider claude --prompt "gemini only audit"
```

- **Default (`gemini_first_adaptive`)**: returns `model: inherit` (or best available non-deprecated Gemini model when `--available-models` is supplied) alongside `capability_tier` and `advisory_gemini_model`.
- **Autonomous Cross-Family (`--provider claude|openai|xai`)**: selects the tier/role cross-family suggestion autonomously with `selection_reason: "autonomous_cross_family_selection"` — unless the prompt explicitly restricts to `"gemini only"`.

### 2.2 Syncing Against Live Google/Gemini Availability & Agent Profiles

```bash
python scripts/model_efficiency.py sync-gemini
python scripts/model_efficiency.py sync-agents --apply
python scripts/model_efficiency.py sync-agents --pin-models --apply
```

- Queries Google's official `GET https://generativelanguage.googleapis.com/v1beta/models` endpoint using `GEMINI_API_KEY` (or `GOOGLE_API_KEY`), writes `.gemini/available_models.json`, and reports newly discovered models informatively (`new_unregistered_models`) without failing CI.
- `sync-agents --apply` defaults to clean adaptive frontmatter (`model: inherit`, `capability_tier`, `thinking_level`); pass `--pin-models --apply` only when opting into pinned model IDs.

### 2.3 Continuous Governance & Advisory Schedule

- **Every Push & PR** ([`.github/workflows/studio-ci.yml`](../.github/workflows/studio-ci.yml)):
  ```bash
  python scripts/model_efficiency.py audit
  python scripts/model_efficiency.py sync-agents --check
  python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200
  ```
- **Weekly Scheduled & On-Demand Check** ([`.github/workflows/model-efficiency-check.yml`](../.github/workflows/model-efficiency-check.yml)):
  - Runs every Monday (`14:00 UTC`), via `workflow_dispatch`, and on PRs touching agents, catalog, scripts, or `wiki/`.
  - Catalog age beyond `advisory_refresh_days` (`90` days) emits a non-blocking advisory warning only (never fails CI, even if `--fail-on-stale` is passed). Future/unlisted model IDs (`gemini-5-*`, `claude-*-6`, etc.) never fail `audit` or `check_repository.py`.

## 3. Repository Token-Efficiency Architecture & Measured Results

Based on 2025–2026 multi-agent token-efficiency research (progressive disclosure, prefix caching, complexity-based model routing, and tool-schema pruning):

1. **Progressive Disclosure**:
   - Full `SKILL.md` library totals `247,869` est. tokens across `74` skills; agents load **only** their primary `SKILL.md` plus task-relevant YAML `skills:` on demand.
   - Reference documentation is split into 8 focused `wiki/*.md` pages so sessions inspect only the needed slice (`README.md`, `COMMANDS_AND_SKILL_CALLS.md`, `AGENT_CATALOG.md`, `SKILLS.md`, `SCRIPTS_AND_FUNCTIONS.md`, `TOOLS_AND_MCP.md`, `MODEL_EFFICIENCY.md`, or `GOVERNANCE_CI_AND_COMPLIANCE.md`).
2. **MCP Tool-Schema Pruning**:
   - [`.gemini/settings.json`](../.gemini/settings.json) is pruned to 2 lean always-on bridges (`rust_blender` = `rust-blender-mcp --exec guarded`, 21 compact tools + `playwright`), while closed-editor engine bridges (`godot-mcp`, `unity-mcp`, `unreal-mcp`, `blender-studio` `blender_cli`, `forma-mcp`) and ON-HOLD Option 3 paid APIs (`meshy-mcp`, `hi3d-mcp`) stay `"disabled": true` under `.agents/plugins/*`, eliminating ~15k–25k idle schema tokens per turn.
3. **Agent Profile Deduplication**:
   - Consolidated the 170-byte Default-FAIL handoff schema once in [`GEMINI.md`](../GEMINI.md) and removed duplicated `Additional vendored skills:` / verbose parenthetical skill blurbs across `.gemini/agents/*.md`.
   - **Measured Result**: The original 39 `.gemini/agents/*.md` profiles dropped from `82,084 B` LF (`20,516` est. tokens, avg `526`, max `873`) at pre-routing `HEAD` to `76,836 B` LF (`19,209` est. tokens, avg `492`, max `748`) — a net reduction of **`5,248 B` (`1,307` tokens, `-6.4%`)** even after adding `fallback_model`, `thinking_level`, 3-provider `swarm_alternatives`, pinned ecosystem routing, and mandatory legal-brief governance. At the current measured baseline (`python scripts/model_efficiency.py token-report`), all **43 `.gemini/agents/*.md` profiles** total **`20,937` est. tokens** (avg `486`, max `732` in `game_programmer.md`) and `GEMINI.md` totals **`1,188` est. tokens** (passing CI budgets `<= 800` max agent / `<= 1,200` `GEMINI.md`).
4. **Prefix-Cache Hygiene & Thinking Budgets**:
   - Keep static studio governance (`GEMINI.md`, role profile, primary skill) ahead of dynamic task state so Gemini implicit/explicit prefix caching yields up to **90% input token discounts**.
   - Match `thinking_level` (`low` for Flash-Lite extraction/scraping/L10n, `medium` for workhorse/multimodal passes, `high` for architecture/security/coding) to avoid runaway thinking-token output billing.
