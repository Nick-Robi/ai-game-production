# AI Game Production Studio Wiki

Comprehensive, repo-grounded reference for every **agent**, **skill**, **script/function**, **MCP server**, **pinned tool**, and **model-efficiency routing rule** in this repository.

> **Token-Efficiency Rule (Progressive Disclosure)**: Do not load all wiki pages into context at once. Open only the specific guide below that matches your current task.

## Navigation

| Wiki Page | Contents | Scope |
|---|---|---|
| [**Commands & Skill Calls Index**](COMMANDS_AND_SKILL_CALLS.md) | **Start here.** Intent-first lookup ("I want to… → call"), then every slash command, `@agent` call, skill load path, script CLI subcommand, Node tool, and CI entry point with its intended purpose. Generated tables are rebuilt by `python scripts/wiki_sync.py index` and drift-checked in CI. | `.gemini/commands/`, `.gemini/agents/`, `.agents/skills/`, [`scripts/`](../scripts/), CI files |
| [**Agents Catalog**](AGENT_CATALOG.md) | Generated compact table of all **43 local studio agents** grouped by pod (`wiki_sync.py index`): mode, `capability_tier`, `thinking_level`, advisory Gemini model, skills, MCPs, and purpose. | [`.gemini/agents/*.md`](../.gemini/agents/) & [`studio/ROSTER.md`](../studio/ROSTER.md) |
| [**Skills Catalog**](SKILLS.md) | Look up role playbooks, shared workflows and vendored skills by category. Check licenses, token estimates, bundled resources and the agents that use each skill. | [`.agents/skills/*/SKILL.md`](../.agents/skills/) |
| [**Scripts & Functions**](SCRIPTS_AND_FUNCTIONS.md) | Find Python commands, flags, public functions and classes, skill helpers, templates, the Node 24 TypeScript linter `comment_rules.ts` and [automated tests](SCRIPTS_AND_FUNCTIONS.md#automated-test-suites). | [`scripts/`](../scripts/) & `.agents/skills/*/scripts/` |
| [**Tools & MCP Bridges**](TOOLS_AND_MCP.md) | Lean always-on MCPs (`rust_blender`, `playwright`), **11 modular `.agents/plugins/*` bundles** (incl. opt-in `blender-studio`/`forma-mcp`/`desktop-computer-use`/`open-capture` & ON-HOLD Option 3 `meshy-mcp`/`hi3d-mcp`; **16 MCP registry servers**), **2 engine built-in MCP plugins** (UE 5.8/5.9 Official MCP & UE 5.9 ACP), **37 3D-pipeline tools** (20 submodules + 17 external/package tools), **55 game-dev ecosystem tools** (53 submodules + 2 selective skill entries), **37 embedded subcomponent guards**, Google AI Ultra + `colab` CLI burst gates, and removed/rejected tools. | [`.gemini/settings.json`](../.gemini/settings.json) & `tools/*/manifest.json` |
| [**Model Efficiency & Token Optimization**](MODEL_EFFICIENCY.md) | Adaptive Gemini-first 5-tier capability routing (`gemini_first_adaptive`), autonomous cross-family routing without magic phrases, zero-maintenance CI advisory catalog, token-efficiency budgets, and live-sync automation. | [`studio/model_catalog.json`](../studio/model_catalog.json) & [`scripts/model_efficiency.py`](../scripts/model_efficiency.py) |
| [**Governance, CI/CD & Compliance**](GOVERNANCE_CI_AND_COMPLIANCE.md) | Studio Autonomy Modes, `M0 -> M7` milestone gates, asset/AI/voice/Hunyuan3D/third-party licensing & PR/MR legal disclosures, Gemini CLI slash commands, `studio_curator` upgrade lanes, GitHub & GitLab project wiki sync (`scripts/wiki_sync.py`), GitHub Actions CI matrix, 100-point `studio_benchmark.py` rubric, and anchored-`WHY` code-comment rules. | [`GEMINI.md`](../GEMINI.md), [`PRODUCTION.md`](../PRODUCTION.md), [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md), `.gemini/commands/`, `.github/` |

## Repository Architecture at a Glance

| Layer | Path | Count / Role |
|---|---|---|
| **Studio Governance & Notices** | [`GEMINI.md`](../GEMINI.md), [`PRODUCTION.md`](../PRODUCTION.md), [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md), [`handoff.md`](../handoff.md), [`studio/`](../studio/) | Autonomy Modes (`ai_first_autonomous`, `hybrid_ai`, `human_only`), single-writer + independent-reviewer governance, Default-FAIL JSON handoffs, third-party license register (**37** embedded subcomponent guards), anchored-`WHY` code-comment policy. |
| **Agents & Commands** | [`.gemini/agents/*.md`](../.gemini/agents/), [`.gemini/commands/*.toml`](../.gemini/commands/) | **43 roles** (`production_orchestrator` + `game_director` + `studio_curator` + 35 production specialists including `hunyuan3d_specialist` & `vork_specialist` + 5 generalizable read-only playtesters), using adaptive `model: inherit` + `capability_tier` + `thinking_level`, plus Gemini CLI `/orchestrate`, `/studio-updates`, `/skill-scout`, and `/vork` custom commands. |
| **Skills** | [`.agents/skills/*/SKILL.md`](../.agents/skills/) | Find the owning agent in [Skill Calls](COMMANDS_AND_SKILL_CALLS.md#skill-calls-generated). The [skills catalog](SKILLS.md) covers engine workflows, UI, HD-2D maps, shaders, agent memory (`agent-memory-engineer`), postmortems (`game-postmortem-analyst`), perception (`gameplay-perception`), and opt-in persistent worlds (`persistent-world-engineer`). Use `mm-terminology` for gameplay terms, `gamedev-research-intelligence` for research and `skill-scout` to vet GitHub skills (`skills.sh` disabled). Start 3D work with Option 1 (`pixal3d.cpp`, Google AI Ultra, `colab` and `rust_blender`). Paid Option 3 tools remain on hold. |
| **Executable Pipelines** | [`scripts/`](../scripts/) | Find a command by task in the [generated command index](COMMANDS_AND_SKILL_CALLS.md#script-cli-commands-generated). Check [Scripts & Functions](SCRIPTS_AND_FUNCTIONS.md) for Python 3.12+ library APIs, accepted flags, the headless Rust renderer (`scripts/studio_render/`), the Node 24 comment linter and [test commands](SCRIPTS_AND_FUNCTIONS.md#automated-test-suites). |
| **MCP & External Tools** | [`.gemini/settings.json`](../.gemini/settings.json), [`tools/`](../tools/) | **2 always-on local MCP servers** (`rust_blender`, `playwright`), **11 modular `.agents/plugins/*` bundles** (incl. opt-in `desktop-computer-use`/`open-capture` & ON-HOLD Option 3 `meshy-mcp`/`hi3d-mcp`; **16 MCP registry servers**), **2 built-in engine MCP plugins** (UE 5.8/5.9 Official MCP & UE 5.9 ACP), **37 3D-pipeline entries** (20 submodules + 17 external/package entries), **55 game-dev ecosystem entries** (53 submodules + 2 selective skill entries), strictly isolated outside `game/`. |
| **CI, PR Templates & Automation** | [`.github/workflows/studio-ci.yml`](../.github/workflows/studio-ci.yml), [`.github/workflows/model-efficiency-check.yml`](../.github/workflows/model-efficiency-check.yml), [`.github/workflows/studio-curator-check.yml`](../.github/workflows/studio-curator-check.yml), [`.github/workflows/verify-changes.yml`](../.github/workflows/verify-changes.yml), [`.github/PULL_REQUEST_TEMPLATE.md`](../.github/PULL_REQUEST_TEMPLATE.md) | Cross-OS (Ubuntu + Windows) repo integrity, shader audit, third-party compliance gate, strict benchmark (`100/100`), [Python and Node tests](SCRIPTS_AND_FUNCTIONS.md#automated-test-suites) and C++17 telemetry suites, comment linter, mandatory asset legal-disclosure PR checklists, weekly model-efficiency checks, and on-demand/weekly `studio_curator` freshness checks. |

## Core Verification & Maintenance Commands

```bash
python scripts/check_repository.py
python scripts/sync_terminology.py --check
python scripts/wiki_sync.py index --check
python scripts/model_efficiency.py audit
python scripts/model_efficiency.py sync-agents --check
python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200
python scripts/studio_orchestrator.py audit-roster --format json
python scripts/studio_curator.py check --online --format markdown
python scripts/shader_vfx_pipeline.py toolkit-audit
python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share
python scripts/studio_benchmark.py --strict
python -m unittest discover -s scripts -p "test_*.py" -v
node --check .agents/skills/telemetry-analyst/resources/cloudflare_worker.mjs
node scripts/comment_rules.ts --strict .
node --test scripts/test_*.mjs
python tools/rehab/anti_slop_lint.py --repo . --baseline .rehab-baseline.json
```

## Ongoing Maintenance Cadence

- **Trivial 1–2 file localized fixes:** Edit directly in one session and run the verification commands above (and the relevant checks in [`GEMINI.md`](../GEMINI.md)) — no planning overhead needed.
- **Non-trivial work (`>=3` files, schema/boundary changes, or risky refactors):** Run Session 1 alignment + [`.agents/skills/planner/SKILL.md`](../.agents/skills/planner/SKILL.md) (`/planner`) -> Fresh Cold Review -> `/clear` -> Session 2 Fresh Lead.
- **After every 2–3 milestones (or weekly):** Launch a fresh session on branch `gc/<YYYY-MM-DD>` running [`.agents/skills/gc-sweeper/SKILL.md`](../.agents/skills/gc-sweeper/SKILL.md) to purge new duplication/slop, quarantine dead candidates safely outside engine asset roots, ratchet `.rehab-baseline.json` downward, and keep docs synchronized.
- **Scale only when you hit a real limit:** Stay on `plan.md` + local Lead until concurrent writes require Beads/SQLite/PostgreSQL, or >10 parallel writers require isolated Git worktrees + recursive sub-planners.
