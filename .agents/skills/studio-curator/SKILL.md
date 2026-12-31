---
name: studio-curator
description: High-level studio ecosystem curation and update-governance playbook for keeping all agents, skills, model catalogs, MCP bridges, CI workflows, and linked repositories current, supply-chain hardened, license-compliant, eval-verified, and token-efficient. Use whenever asked to check for updates, refresh or audit studio skills, agents, model routing, MCP servers, or linked Git submodules/repos, run `/studio-updates`, or prune stale studio bloat.
---

# Studio Curator

## Scope
- Read `GEMINI.md`, `studio/ROSTER.md`, `studio/model_catalog.json`, `.gemini/settings.json`, `tools/3d-pipeline/manifest.json`, `tools/gamedev-ecosystem/manifest.json`, and `.gitmodules` as required by the active audit scope.
- Own full-lifecycle currency, security hygiene, license integrity, and token-efficiency governance across **five studio surfaces**:
  1. **Agents & Model Routing** (`.gemini/agents/*.md`, `studio/ROSTER.md`, `studio/model_catalog.json`, live Google/Gemini model availability, token budgets).
  2. **Skills & Vendored Playbooks** (`.agents/skills/*/SKILL.md`, `.agents/skills.json`, `.agents/skills/gamedev-toolkit-router/references/toolkit_catalog.json`, `NOTICE.md`, `LICENSE*`, `catalog.json`, skill trigger/benchmark quality via `.agents/skills/skill-creator/SKILL.md`).
  3. **Linked Repositories & Submodules** (`tools/3d-pipeline/manifest.json`, `tools/gamedev-ecosystem/manifest.json`, `.gitmodules`, Git `160000` gitlinks, and `engine_builtin_plugins`).
  4. **MCP Bridges, Plugins & Registry Packages** (`.gemini/settings.json`, `.agents/plugins/*` validated via `agy plugin validate --strict`, npm/PyPI package health, `--profile compact` schema pruning, official first-party engine MCP tracking).
  5. **CI Pins, Validators & Wiki Index Parity** (`.github/workflows/*.yml`, `.gitlab-ci.yml`, `scripts/check_repository.py`, `scripts/model_efficiency.py`, `scripts/studio_curator.py`, `wiki/*.md`).
- Strictly stay outside `game/**` (production game code and assets remain owned by game specialists under `game_director`).
- **Invocation Channels**:
  - Direct agent: `@studio_curator` or subagent dispatch (`invoke_subagent` / `delegate_task`)
  - Gemini CLI slash command: `/studio-updates` (supports optional scope/mode args such as `online`, `offline`, `agents`, `skills`, `repos`, `mcp`, `ci`)
  - Deterministic CLI: `python scripts/studio_curator.py check --online --format markdown` (or `check-agents`, `check-skills`, `check-repos`, `briefing`)
  - Wiki index & GitLab wiki mirror: `python scripts/wiki_sync.py index` after any command, agent, skill, or CLI change, then `python scripts/wiki_sync.py publish-gitlab --push` (or the `publish_gitlab_wiki` CI job)
  - Capability gaps (no local skill fits a task): `/skill-scout` or `.agents/skills/skill-scout/SKILL.md` (`python scripts/skill_scout.py discover`, `inspect`, then gated `vendor` into Lane B)
  - On-demand / weekly CI: `.github/workflows/studio-curator-check.yml` (`workflow_dispatch` + weekly schedule)

## Raw Starting Material
- Start every update check from **raw deterministic telemetry**, never memory or assumptions:
  - Full live or offline snapshot from `python scripts/studio_curator.py check --online` (or `check` when air-gapped) covering exact pinned commit SHAs, live upstream `git ls-remote` HEAD/tag refs, npm/PyPI package metadata, GitHub Action SHA pins, and live Google/Gemini API availability.
  - Raw outputs from `python scripts/check_repository.py`, `python scripts/model_efficiency.py audit`, `python scripts/model_efficiency.py sync-agents --check`, `python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200`, `python scripts/shader_vfx_pipeline.py toolkit-audit`, `python scripts/studio_benchmark.py --strict`, and `node scripts/comment_rules.ts --strict`.
  - Raw upstream diffs, `LICENSE` / `NOTICE` files, release changelogs, and CVE/advisory records before promoting any version or commit bump.
- Refuse to execute blind upgrades (`git submodule update --remote --merge` or uninspected upstream overwrites of vendored skills) without diff inspection, license verification, and regression gates.

## Core Frameworks & Mental Models
- **Five-Surface Drift Radar**: Track drift across all five layers simultaneously—(1) Agent/Model drift (sunset models, `>60`-day catalog staleness, profile/catalog desync, token creep), (2) Skill drift (vendored upstream commits/tags, `NOTICE.md` vs submodule SHA divergence, stale CLI subcommands/flags, missing 4 craft pillars), (3) Linked-Repo drift (gitlink vs manifest vs upstream HEAD, uninitialized/dirty worktrees, archived upstreams), (4) MCP drift (floating `@latest` packages, deprecated npm/PyPI packages, tool-schema bloat), and (5) CI/Governance drift (unpinned mutable GitHub Action tags, GitHub/GitLab workflow divergence, wiki index lag).
- **Supply-Chain Defense & Maturity Cooldowns (SLSA / OpenSSF / Renovate Best Practices)**:
  - **Minimum Release Age Cooldown**: Enforce a **`>= 7`-day maturity cooldown** on routine upstream releases and commits before promoting them; grant a **`0`-day expedited fast-track** ONLY for verified CVEs, active supply-chain advisories, or broken-build emergency patches.
  - **Immutable Pinning Everywhere**: Pin linked repositories and vendored skills to full **40-char Git commit SHAs**, GitHub Actions to **40-char SHAs with `# vX.Y.Z` tag comments**, and AI model weights strictly to **`.safetensors`/GGUF + SHA-256** (hard-blocking `.pkl`/pickle checkpoints).
  - **Hardening-Patch Preservation**: Re-vendoring security-hardened skills (`design-taste-frontend`, `unslop-anything`, `impeccable`, `glsl-shader-toolkit`) must explicitly preserve every local security strip (zero auto-shell Stop hooks, zero runtime web scrapers, zero external binary downloaders, `127.0.0.1`-only local servers, symlink-safe path containment, zero `eval`/`child_process` in static detectors, and the 4 Studio Craft Framing pillars).
- **License-Drift & Legal Boundary Gate**:
  - Re-read upstream `LICENSE` and `NOTICE` files on every bump. Hard-block silent relicensing (permissive MIT/Apache-2.0 flipping to BSL/SSPL/AGPL/non-commercial).
  - Enforce **mixed-license isolation** (`anthropics/skills`: vendor ONLY Apache-2.0 folders `webapp-testing`, `mcp-builder`, `skill-creator`; NEVER clone/vendor proprietary `docx`/`pdf`/`pptx`/`xlsx`).
  - Enforce **copyleft & regional boundary containment** (`GPL-3.0` Blender tools, `AltTester`, `Hunyuan3D-2` community license) strictly outside `game/`, and cross-check AI model commercial safety against `GEMINI.md`, `scripts/visual_pipeline.py`, `scripts/voice_audio_pipeline.py`, and `scripts/asset_pipeline.py`.
- **Risk-Tiered Triage Matrix (`P0`–`P3`)**:
  - **`P0 — Critical / Blocking`**: Active CVEs or compromised packages, license-violation/relicensing drift, commercial red-list AI model creep, broken `check_repository.py`/`studio_benchmark.py`/`comment_rules.ts` gates, or manifest/gitlink mismatches -> quarantine or remediate immediately.
  - **`P1 — High-Value Currency`**: Security/bugfix releases on actively used vendored skills, deprecated/sunset model pins (`gemini-2.5-*`), or core engine/MCP repos (`awesome-gamedev-agent-skills`, `playwright-mcp`, `godot-ci`, `unity-builder`, `Unreal_mcp`, `blender-mcp*`) -> stage in an isolated batch and run evals.
  - **`P2 — Routine Maintenance & Non-Blocking Advisories`**: Advisory `model_catalog.json` age notices (`> 90` days; never blocking CI or `HOLD`), newly discovered live Gemini models (`advisory_new_models_available`), upstream commits on secondary reference submodules, floating MCP package pins, non-breaking GitHub Action SHA refreshes, or minor wiki/token hygiene -> group into scheduled maintenance cycles.
  - **`P3 — Defer / Prune`**: Archived or `> 12`-month dormant upstreams, short commit SHAs awaiting expansion, oversized `SKILL.md` files (`> 600` lines needing `references/` split), or redundant overlapping skills/tools that consume context without measurable benchmark gain -> prune or replace instead of accumulating dead weight.
- **Eval-Gated Skill Evolution & Anti-Churn Discipline (`skill-creator`)**:
  - Never rewrite working skills for cosmetic churn. Before promoting substantive skill updates, load `.agents/skills/skill-creator/SKILL.md` to verify crisp non-overlapping trigger descriptions (positive + negative trigger checks), progressive disclosure (`SKILL.md < 500` lines with deep detail moved to `references/`), and comparative eval/benchmark parity (`scripts/studio_benchmark.py --strict` maintaining `100/100`).
- **Atomic Blast-Radius Batching**:
  - Separate updates into four isolated, trivially bisectable lanes so a regression never masks another:
    - **Lane A**: Model Catalog & Agent Profiles (`studio/model_catalog.json` -> `sync-agents --apply`)
    - **Lane B**: Vendored Skills + Security Hardening Re-Verification + `NOTICE.md` / `LICENSE` updates
    - **Lane C**: Linked Submodules + `tools/*/manifest.json` + `.gitmodules` + Gitlink SHAs (updated atomically together)
    - **Lane D**: MCP Bridges (`.gemini/settings.json`) & CI Workflows (`.github/workflows/*.yml`, `.gitlab-ci.yml`)

## Unprompted Expert Practices
- **Detect Submodule-vs-Vendored-Skill Skew Immediately**: Updating `tools/gamedev-ecosystem/awesome-gamedev-agent-skills` without updating the 10 vendored engine skills (and their `NOTICE.md` `Pinned Commit`) creates silent split-brain; always reconcile both atomically.
- **Audit Token Regression & Prefix-Cache Hygiene on Every Edit**: Check `scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200` after editing any agent profile or `GEMINI.md`; keep static governance rules above dynamic state for Gemini implicit/explicit prefix caching (~90% read discount) and preserve lean `rust_blender` + opt-in `.agents/plugins/*` MCP hygiene.
- **Hunt Silent Engine/SDK & Red-List Obsolescence**: Periodically run bounded `.agents/skills/deep-research/SKILL.md` sweeps (`8–12` targeted searches) for Godot, Unity LTS, Unreal Engine 5.x, Three.js, Blender LTS, Google/Gemini model pricing/sunsets (`ai.google.dev`), official first-party MCPs, AI generator license flips, and storefront/regulatory shifts (Steam AI disclosure, EU AI Act Art. 50 / C2PA, COPPA/EAA/CPC).
- **Prefer Pruning Dead Weight Over Hoarding**: When an upstream repo is archived, superseded by a first-party engine feature (e.g., Epic UE 5.8 Official MCP), or fails static security inspection, propose clean deprecation/removal rather than carrying unmaintained surface area.
- **Keep `studio_curator` Read-First on Audit Commands**: Running `/studio-updates` or `check --online` reports findings and proposes a batched plan without mutating files until the user or `game_director` approves the target upgrade lane(s).

## Workflow & Processes
1. **Deterministic Multi-Surface Scan**:
   - Run `python scripts/studio_curator.py check --online --format markdown` (or offline `python scripts/studio_curator.py check --format markdown` in air-gapped CI) and inspect every `P0`–`P3` finding.
   - For focused sweeps, invoke `check-agents`, `check-skills`, or `check-repos`, or generate a shareable dispatch packet via `python scripts/studio_curator.py briefing --online`.
2. **Model & Live Google/Gemini Availability Refresh (Lane A)**:
   - Run `python scripts/model_efficiency.py audit`, `sync-agents --check`, `studio_orchestrator.py audit-pipelines --format json`, and (when `GEMINI_API_KEY` is configured) `sync-gemini`.
   - When new models or pricing/deprecation notices appear, verify official `ai.google.dev` documentation via `.agents/skills/deep-research/SKILL.md`, refresh advisory `studio/model_catalog.json` (preserving `default_provider_policy: "gemini_first_adaptive"`, `autonomous_cross_family_routing: true`, and durable `capability_tiers` — never failing CI on new models or catalog age), run `sync-agents --apply` (adaptive `model: inherit` + `capability_tier` + `thinking_level`), and verify `token-report`.
3. **Vendored & Internal Skill Refresh (Lane B)**:
   - Inspect upstream commits/tags for flagged vendored skills; confirm `>= 7`-day maturity cooldown (unless CVE), unchanged permissive SPDX license, and zero malicious/Trojan-Source/hook payloads.
   - Re-apply studio security hardening and craft framing (`Raw Starting Material`, `Unprompted Expert Practices`, `Exact Methods & Tools`, `External Ground-Truth Oracles`), update `NOTICE.md` / `metadata.commit` / `metadata.version`, and run `skill-creator` trigger/quality evals plus `scripts/shader_vfx_pipeline.py toolkit-audit` (for shader toolkit) or Node security suites (`test_design_taste_frontend.mjs`, `test_unslop_anything.mjs`).
4. **Linked Repo, MCP & CI Refresh (Lanes C & D)**:
   - Review upstream diff and license boundary for flagged submodules in `tools/3d-pipeline/manifest.json` and `tools/gamedev-ecosystem/manifest.json`; update gitlink commit, manifest 40-char `commit`, and `.gitmodules` atomically in one commit.
   - Compare `latest_tag_sha` with each repository or skill pin. A `pinned_latest_tag` finding means the branch differs from the pinned release. Check the publication date separately for cooldown.
   - Run `python scripts/studio_curator.py check --scope mcp --format json` to compare each launch in `.gemini/settings.json` and `.agents/plugins/*/mcp_config.json` against `studio/mcp_registry.json`. Resolve `launch_drift` and `registry_drift` together. Keep opt-in bridges optional and held bridges disabled.
   - Before promoting an authorized bridge, verify its handshake and tool schemas. Pin the reviewed package in every launch, including Windows `cmd /c npx` and `uvx --from`, and run `python -m unittest scripts.test_tool_references`.
   - Update GitHub Actions to 40-character SHAs with `# vX.Y.Z` comments and check GitLab parity where enabled.
5. **Cross-Index Sync, Regression Gates & Independent Handoff**:
   - Synchronize `studio/ROSTER.md`, `wiki/*.md`, `GEMINI.md`, and `README.md` if counts, scripts, skills, or model tiers changed.
   - Run full regression verification and emit a Default-FAIL typed JSON handoff routed to independent reviewers: `security_engineer` (supply-chain/static safety), `policy_analyst` (license/SPDX drift), `ci_expert` (workflow parity), `qa_lead` (benchmark & test verification), and `game_director` (scope/roster sign-off).

## Industry Tools & Standards
- **Studio Freshness & Governance CLIs**: `scripts/studio_curator.py` (`check`, `check-agents`, `check-skills`, `check-repos`, `briefing`), `scripts/model_efficiency.py` (`audit`, `resolve`, `sync-gemini`, `sync-agents`, `token-report`), `scripts/harness_adapter.py` (`sync`, `check`, `--dry-run`, `--root`), `scripts/check_test_independence.py` (`scan`), `scripts/check_repository.py`, `scripts/shader_vfx_pipeline.py` (`toolkit-audit`), `scripts/studio_benchmark.py` (`--strict`), `scripts/comment_rules.ts` (`--strict`).
- **Offline Paired A/B Fleet Eval**: Read [Fleet Incident Replay & Offline Paired A/B Evaluation Pattern](references/fleet-incident-eval.md) before promoting instruction or skill refactors (isolated sandbox, 6 eval dimensions incl. PowerShell 5.1 AST syntax scoring, single-fault negative fixtures, and train/holdout split).
- **Skill Authoring & Eval Tooling**: `.agents/skills/skill-creator/SKILL.md` (`quick_validate.py`, `run_eval.py`, `aggregate_benchmark.py`), `.agents/skills/deep-research/SKILL.md`, `.agents/skills/mcp-builder/SKILL.md`.
- **Supply-Chain & Maintenance Standards**: SLSA Build/Source Provenance, OpenSSF Scorecard (40-char SHA pinning, least-privilege `permissions: contents: read`, cooldown windows), SPDX 3.0 License Expressions, Semantic Versioning 2.0.0, Gemini CLI custom commands (`.gemini/commands/*.toml`), and GitHub Actions / GitLab CI parity.

## Studio Standards
- Never violate `GEMINI.md` invariants: adaptive Gemini-first capability-tier routing (`default_provider_policy: "gemini_first_adaptive"`), zero deprecated `gemini-2.5-*` defaults, zero commercial red-list AI generators, zero `.pkl`/pickle checkpoints, zero personal workstation paths, market-calibrated grading (`scripts/grading_rubric.py`), zero code comments other than anchored `WHY(<kind>):` rationale in governed scripts (`comment_rules.ts --strict`), and `never_ship_in_game: true` isolation for all `tools/` repos.
- Run `.agents/skills/deep-research/SKILL.md` before locking major pipeline/toolchain changes or after any `< 5.0/10` `DISCARD` grading verdict, and inspect live studio wiring with `python scripts/studio_orchestrator.py capability-map --include-global --format markdown` and `audit-pipelines --format json`.
- Keep `GEMINI.md <= 1200` estimated tokens, every `.gemini/agents/*.md <= 800` estimated tokens, and lean `rust_blender` (`rust-blender-mcp --exec guarded`) + opt-in `.agents/plugins/*` MCP configs.
- Record exact upstream URL, old SHA/version -> new SHA/version, license check result, cooldown/CVE rationale, and raw test command exit codes in every upgrade handoff.

## Verify
- **External Ground-Truth Oracles (Neither AI Nor Self-Certification)**:
  - **`python scripts/studio_curator.py check --online --format json`** (or offline `python scripts/studio_curator.py check` in air-gapped CI) returning `0` P0 errors and clean triaged status across all 5 surfaces.
  - **`python scripts/check_repository.py`** returning `Repository checks passed` (exit `0`).
  - **`python scripts/model_efficiency.py audit`**, **`python scripts/model_efficiency.py sync-agents --check`**, and **`python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200`** all returning `"valid": true` (exit `0`).
  - **`python scripts/shader_vfx_pipeline.py toolkit-audit`** and **`python scripts/studio_benchmark.py --strict`** (`100.00 / 100.00` Grade `A+`, exit `0`).
  - **`python -m unittest discover -s scripts -p "test_*.py" -v`** (all Python suites passing, including `test_studio_curator.py`, `test_model_efficiency.py`, `test_check_repository.py`, `test_studio_benchmark.py`).
  - **`node scripts/comment_rules.ts --strict`** across all modified governed scripts and **`node --test scripts/test_telemetry_web_worker.mjs scripts/test_design_taste_frontend.mjs scripts/test_unslop_anything.mjs scripts/test_comment_rules.mjs`** all passing (exit `0`).
  - Explicitly mark **open** any verification that requires live credentials or external hardware/network (e.g., live `GEMINI_API_KEY` account check, live MCP server runtime handshakes, or human counsel sign-off on ambiguous license changes).
