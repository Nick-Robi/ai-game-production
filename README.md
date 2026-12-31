<img src="assets/icon.svg" width="64" height="64" alt="">

# AI Game Production

[Launch a new game in T3 Code](#start-a-game) with a private GitHub repository and a studio team selected for your game. The studio supports **100% AI full-stack autonomous production** (`ai_first_autonomous`), **hybrid AI + human** (`hybrid_ai`), and **human-only** (`human_only`) modes from Discovery (`M0`) to Launch & Guarded Live Operations (`M7`). Created in [T3 Code](https://t3.codes).

## What Done Means

A finished game is the root node of [studio/done_contract.json](studio/done_contract.json) evaluating `DONE` (`>= 9.0`, graded only by `qa_lead`/`production_orchestrator` or their grading subagents, then delivered to the owner as a report of the files produced). The same deterministic formula grades every milestone, workboard card, and subtask, so any task's score rolls up into the product score (`python scripts/done_contract.py evaluate --format markdown`). See [PRODUCTION.md](PRODUCTION.md#what-done-means) for the definition and formula.

## Start a game

On the runner host, double-click [New-Game.cmd](New-Game.cmd) or run `python -B scripts/new_game.py start`. Have Python 3.12, Git with a commit identity, T3 Code, and authenticated GitHub CLI ready (plus optional host automation helpers `ci-runner-setup` and `REHAB_KIT_DIR` when using self-hosted runners). On Windows, each launch creates a sibling folder beside the studio checkout (such as `<studio-parent>\studio-<id>\game`). To choose a different location, run `python -B scripts/new_game.py start "D:\Games"`. Other platforms default to `~/Games`. Keep its parent folder, which holds the brief and recovery state outside Git.

Answer one question at a time in T3. Review the exact brief and GitHub owner/slug before confirming. You can cancel before confirmation. Confirmation authorizes a setup commit, a new private repository, pushes to main and staging, and runner registration including Windows for Windows targets. Discovery gates stay open.

For an offline rehearsal, run `python -B scripts/new_game.py start --local`. Save the requested fields in the printed JSON file, run the printed review command, then use its finish command after checking the brief. To resume, run `python -B scripts/new_game.py resume "<workspace>"` with the original absolute game directory. If a launch stops on an ambiguous response or conflicting files, inspect them before starting again. The launcher preserves existing work.

To review an upgrade, run `python -B scripts/new_game.py upgrade-plan "<workspace>"` from the newer studio checkout. It builds and validates a sibling candidate from the original brief, compares studio and rehab revisions, and flags local conflicts. Review changes on a game worktree before applying them. This command never replaces skills or edits the existing game.

### Mobile targets

Name iOS, Android, iPhone, iPad or mobile in the platform list. The interview covers the lowest supported device, frame rate, controls, orientation, purchases and accounts. Review those decisions in the brief before approving it.

Mobile projects get both store templates. Your approved platform list still determines which releases are in scope. The launcher lists the SDKs, signing tools, accounts and physical device checks you need for each project. Install them separately and keep signing credentials in CI secrets.

From a generated game, run `python scripts/mobile_release_pipeline.py doctor` and inspect `missing_tools`. Run `python scripts/studio_orchestrator.py route-pipeline --pipeline mobile-game` for the four production stages and reviewers. In a new clone set `STUDIO_SOURCE` to a studio checkout containing the pinned revision. Device testing, signing and store approval remain separate steps.

## Watch or guide Blender

For 3D characters, [open the live review guide](scripts/character_studio/workflow.txt). Use `watch` for staged geometry, `guide` to trace joints and preview poses, or `compare` and `rig` for unattended checks. The Blender tools run outside the shipping game. Keep original sculpts and texture coordinates until an independent review accepts a replacement.

## Studio Structure

| Path | Purpose |
|---|---|
| [GEMINI.md](GEMINI.md) · [AGENTS.md](AGENTS.md) · [CLAUDE.md](CLAUDE.md) | Canonical lean studio dispatch rules (`GEMINI.md <= 1200` tokens, plus thin cross-tool pointers in `AGENTS.md` / `CLAUDE.md` and glob-scoped `.agents/rules/code-comments.md`): `production_orchestrator` + `game_director` entry points, Autonomy Modes, single-writer governance, commercial AI red-lists, document policy, cross-platform invariants, and anchored-`WHY` code-comment rules (`scripts/comment_rules.ts`). |
| [PRODUCTION.md](PRODUCTION.md) | Game production plan template (Autonomy Mode, Owner Creative Seed, vision, MDA+DDE pillars, Design Razor, economy, target platform budgets, risk register/cut order, `M0 -> M7` gates). |
| [handoff.md](handoff.md) | Active cross-session role handoffs. |
| [studio/ROSTER.md](studio/ROSTER.md) | Complete **43-role** full-stack studio roster (`production_orchestrator` + `game_director` + `studio_curator` + 35 production specialists including `hunyuan3d_specialist` & `vork_specialist` + 5 generalizable playtesters), frameworks/tools, ownership boundaries, and independent review pairings. |
| [studio/WORKBOARD.md](studio/WORKBOARD.md) | Stage-gate milestone control board, Metric Gym/vertical-slice queue, and hardware inventory template (RTX 5080 16 GB `sm_120` + RDNA 2 UMA baseline). |
| [studio/ASSETS.md](studio/ASSETS.md) | Tier 0–5 SPDX license matrix, verified CC0/open-license APIs, licensed AI asset provenance, mandatory Project Director legal disclosures (`asset_pipeline.py legal-brief`), legal traps, and `game/` cross-engine staging contracts. |
| [studio/DEVOPS.md](studio/DEVOPS.md) | Trunk-based promotion tracks, dual GitHub Actions + GitLab CI DAGs, hermetic builds, delta-patch alignment, symbol servers, and guarded canary rollouts. |
| [studio/SECURITY.md](studio/SECURITY.md) | Zero-trust game client, STRIDE + game abuse-case matrix, `UUIDv7` double-entry ledger, Passkeys/OAuth 2.1 PKCE, `.safetensors`-only AI weight hygiene, and SLSA provenance. |
| [studio/VOICE.md](studio/VOICE.md) | Unified human + 100% AI voice production (`approved_synthetic` & `approved_human`, `scratch` hard-blocked), RTX 5080 + hybrid API stack, ASWG-R001A loudness, viseme sync, and ELVIS/AB 2602/EU AI Act Art. 50 compliance. |
| [wiki/README.md](wiki/README.md) | Comprehensive progressive-disclosure studio wiki indexing all 43 agents ([AGENT_CATALOG.md](wiki/AGENT_CATALOG.md)), 84 skills ([SKILLS.md](wiki/SKILLS.md)), 120 Python modules + `comment_rules.ts` ([SCRIPTS_AND_FUNCTIONS.md](wiki/SCRIPTS_AND_FUNCTIONS.md)), every command & skill call with its purpose ([COMMANDS_AND_SKILL_CALLS.md](wiki/COMMANDS_AND_SKILL_CALLS.md)), 2 always-on MCPs + 11 modular plugins (16 registry servers) & 92 manifest tool entries ([TOOLS_AND_MCP.md](wiki/TOOLS_AND_MCP.md)), adaptive Gemini-first model routing ([MODEL_EFFICIENCY.md](wiki/MODEL_EFFICIENCY.md)), and governance/CI/compliance ([GOVERNANCE_CI_AND_COMPLIANCE.md](wiki/GOVERNANCE_CI_AND_COMPLIANCE.md)). |
| [studio/model_catalog.json](studio/model_catalog.json) | Advisory capability-tier routing catalog (`schema_version: "2.0.0"`, `default_provider_policy: "gemini_first_adaptive"`, `autonomous_cross_family_routing: true`) with 5 abstract capability tiers, non-blocking 90-day advisory refresh cadence, deprecation warnings, and live Google/Gemini API discovery. |
| `.gemini/agents/*.md`, `.gemini/commands/*.toml` & `.gemini/settings.json` | 43 structured local agent profiles (adaptive `model: inherit`, `capability_tier`, `thinking_level`, `read_only`, `skills`, `tools`, `write_globs`, `mcp`, Default-FAIL typed handoffs), Gemini CLI `/orchestrate`, `/studio-updates`, `/skill-scout`, and `/vork` slash commands, lean `.gemini/settings.json` (`rust_blender`, `playwright`), plus 11 `.agents/plugins/*` MCP bundles (incl. `blender-studio`, `forma-mcp`, `desktop-computer-use`, `open-capture`, `godot`, `unity`, `unreal`, and ON-HOLD Option 3 `meshy-mcp`/`hi3d-mcp`). |
| `.agents/skills/*/SKILL.md` | 84 empirical discipline & craft playbooks (`43` roles including `production-orchestrator`, `hunyuan3d-specialist` & `vork-specialist` + `18` core shared studio workflows [`gemini-frontend-design`, `deep-research`, `3d-model-design`, `3d-rigging-animation`, `web-threejs-vite-game`, `game-data-architecture`, `gamedev-research-intelligence`, `ai-asset-benchmarking`, `mcp-reliability-engineer`, `agent-memory-engineer`, `game-postmortem-analyst`, `gameplay-perception`, `persistent-world-engineer`, `mobile-game-production`, `gamedev-toolkit-router`, `planner`, `gc-sweeper`, `skill-scout`] + `6` vendored UI/frontend craft skills [`design-taste-frontend`, `unslop-anything`, `impeccable`, `emil-design-eng`, `web-design-guidelines`, `make-interfaces-feel-better`] + `1` vendored procedural GLSL shader toolkit [`glsl-shader-toolkit`] + `1` vendored HD-2D world builder [`hd2d-world-builder`] + `1` vendored autonomous non-coder terminology translator [`mm-terminology`] + `13` vendored Apache-2.0 engine/QA/MCP/publishing skills + `1` on-demand Unity prototype [`nedo-unity-cloth`]) anchored to Mainlined Option 1 (`$0` RTX 5080 + Google AI Ultra `Nano Banana` credits + `colab` CLI GPU burst + `.agents/skills/ai-pipeline-artist/references/option1-ai-3d-pipeline.md`). |
| `scripts/*.py` & `scripts/comment_rules.ts` | 120 zero-dependency Python 3 modules (`58` executable CLIs + `62` shared libraries incl. `asset_kit_retarget.py`, `desktop_computer_use_guards.py`, `desktop_computer_use_win32.py`, `extended_3d_guards.py`, `option1_3d_guards.py`, `reference_image_audit.py`, `ue58_guards.py`, `ue_version_guards.py`, `pipeline_*.py`, and `vocab_*.py`) + Node 24 TypeScript `comment_rules.ts` linter & 166 Python + 13 Node unit test suites across Godot 4, Unity 6, UE5 (5.8/5.9), Web/Three.js/TypeScript/Vite, and Custom/Self-Made Engines. |
| `tools/3d-pipeline/` & `tools/gamedev-ecosystem/` | 20 Blender 3D-pipeline submodules + 17 pinned external/package authoring entries ([`manifest.json`](tools/3d-pipeline/manifest.json), 37 entries including `rust-blender-mcp`, `pixal3d.cpp`, `humanoit-cleanroom`, `partcrafter`, parametric CAD, character/hair/gait/cloth reference repos, and `opencv/opencv`) + 53 pinned game-dev ecosystem submodules + 2 selective vendored skill entries (`anthropics-skills` Apache-2.0 & `monkeymode` MIT, [`manifest.json`](tools/gamedev-ecosystem/manifest.json), 55 entries including `gokayfem/glsl-studies` & `windows-computer-use-mcp`) totaling **73 Git submodules / 92 manifest entries**, strictly outside `game/` (`git -c core.longpaths=true submodule update --init --checkout --depth 1`). |

## Keeping Agents, Skills & Linked Repos Updated (`studio_curator`)

Call `studio_curator` anytime via **`@studio_curator`**, Gemini CLI **`/studio-updates`**, GitHub Actions (`Studio Curator Update & Freshness Check` `workflow_dispatch`), or the deterministic CLI:

```bash
python scripts/studio_curator.py check --online --format markdown
python scripts/studio_curator.py briefing --online
python scripts/studio_curator.py check-skills --online --format markdown
python scripts/studio_curator.py check-repos --online --format markdown
```

## Quick Start for a New Game

1. Fill in [PRODUCTION.md](PRODUCTION.md) with your game's **Autonomy Mode** (`ai_first_autonomous` | `hybrid_ai` | `human_only`), Owner Creative Seed / Writing Brief, vision, Design Razor, experience pillars, target platforms, economy model, risk register, and the **Per-project manual tooling & license gates** checklist (no commercial licenses or proprietary SDKs are pre-acquired in this template repo — see [studio/DEVOPS.md](studio/DEVOPS.md) and [`tools/gamedev-ecosystem/manifest.json`](tools/gamedev-ecosystem/manifest.json)).
2. Place your game codebase, assets, and engine workspace strictly under `game/` (optionally scaffolding zero-hitch, consent-gated user telemetry via `python scripts/telemetry_pipeline.py init --engine <godot|unity|unreal|web|custom>`).
3. Open a session and start with **`production_orchestrator`** (`@production_orchestrator`, `/orchestrate`, or `python scripts/studio_orchestrator.py route`) to triage requests, serialize write locks, and dispatch specialist waves—or ask `game_director` to lock Discovery (`M0`) pillars on [studio/WORKBOARD.md](studio/WORKBOARD.md).
4. Run full repository governance, model-efficiency/token-budget gates, orchestrator & curator checks, toolkit integrity, Python pipeline suites, and Node verification tests anytime:
   ```bash
   python scripts/check_repository.py
   python scripts/wiki_sync.py index --check
   python scripts/model_efficiency.py audit
   python scripts/model_efficiency.py sync-agents --check
   python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200
   python scripts/studio_orchestrator.py audit-roster --format json
   python scripts/studio_curator.py check
   python scripts/shader_vfx_pipeline.py toolkit-audit
   python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share
   python scripts/studio_benchmark.py --strict
   python -m unittest discover -s scripts -p "test_*.py" -v
   node --check .agents/skills/telemetry-analyst/resources/cloudflare_worker.mjs
   node scripts/comment_rules.ts --strict .
   node --test scripts/test_telemetry_web_worker.mjs scripts/test_design_taste_frontend.mjs scripts/test_unslop_anything.mjs scripts/test_comment_rules.mjs scripts/test_hd2d_world_builder.mjs
   ```

## Wiki & Documentation

- Browse [wiki/README.md](wiki/README.md) for the full catalog of roles, skills, scripts, MCP servers, model tiers, and CI gates.
- Regenerate the command/skill/agent tables after changing prompts or CLI flags: `python scripts/wiki_sync.py index`
- Sync `wiki/` to a GitHub Wiki (`Home.md`, `_Sidebar.md`, rewritten repo links) once initialized in the repository UI: `python scripts/wiki_sync.py publish-github --push --prune`

## Contributing, Security & Third-Party Notices

- [CONTRIBUTING.md](CONTRIBUTING.md) — setup, code-comment policy, verification checklist, and PR asset/legal disclosures
- [SECURITY.md](SECURITY.md) — vulnerability reporting and repository security boundaries
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community expectations
- [CHANGELOG.md](CHANGELOG.md) — release history
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) — attributions, SPDX licenses, and shipping-boundary quarantines for vendored skills and companion submodules under `tools/`

## License

Released under the [Apache License 2.0](LICENSE) (see [NOTICE](NOTICE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
