# Commands & Skill Calls Index

One-page lookup for **every way to invoke the studio**: Gemini CLI slash commands, `@agent` calls, skill loads, deterministic `scripts/` CLI subcommands, Node tooling, and CI entry points, each with its intended purpose.

<!-- BEGIN GENERATED:counts -->
**4** slash commands · **43** agent calls · **240** CLI commands · **84** skills
<!-- END GENERATED:counts -->

> **Keep it current:** the tables marked *generated* are rebuilt from `.gemini/commands/*.toml`, `.gemini/agents/*.md` frontmatter, `.agents/skills/*/SKILL.md` frontmatter, every script's argparse `help=` text, and the CI files by `python scripts/wiki_sync.py index`. CI fails on drift (`python scripts/wiki_sync.py index --check`), so edit the sources, not the generated rows. The hand-written sections (*Quick Intent Lookup*, *How Calls Work*, *Node Tooling*) are edited here directly.

## Quick Intent Lookup

| I want to… | Call | Why this one |
|---|---|---|
| Start any request or find out who owns it | `/orchestrate` · `python scripts/studio_orchestrator.py route --prompt "<task>" --format markdown` | First-call triage: effort tier, skill-matched owning specialists, waves, and tripwires. |
| Resolve specific skill(s) or task query to owning agent(s) | `python scripts/studio_orchestrator.py route-skill --skill <name(s)>` · `--query "<task>"` | Maps skills across Gemini/Claude/OpenAI, `/swarm`, `/boost`, and workflows to their bound owner(s) and `check-wave`. |
| Do something no existing skill covers | `/skill-scout` · `python scripts/skill_scout.py discover "<keywords>"` | Checks local coverage and linked ecosystem repos (`skills.sh` and `surge.sh` disabled). |
| Vet an external skill before reading or importing it | `python scripts/skill_scout.py inspect <owner/repo/skill>` | Quarantined GitHub fetch with license, static-safety, IOC, and 7-day cooldown gates. |
| Import a vetted external skill permanently | `python scripts/skill_scout.py vendor <owner/repo/skill> --commit <sha>` then `--apply` | Pinned copy with `NOTICE.md`; dry run by default, owner approval required. |
| Lock vision, pillars, scope cuts, or a milestone Go/Hold/Kill | `@game_director` | Creative and stage-gate authority. |
| Check agents, skills, models, MCPs, CI pins, and submodules for updates | `/studio-updates` · `python scripts/studio_curator.py check --online --format markdown` | Read-first freshness audit with P0–P3 triage and upgrade lanes. |
| Run several agents in parallel without write collisions | `python scripts/studio_orchestrator.py check-wave --roles <r1,r2,...>` | Detects overlapping `write_globs` and computes conflict-free waves. |
| Write a delegation prompt for a specialist | `python scripts/studio_orchestrator.py build-brief --role <role_id> --objective "<goal>" --skills <s1,s2>` | 7-part empirical brief with model, activated skills, cross-harness tools, constraints, and reviewer. |
| Accept or reject a specialist's handoff | `python scripts/studio_orchestrator.py validate-handoff <handoff.json> --require-pass` | Default-FAIL JSON handoff validation. |
| See which model a role will run on | `python scripts/model_efficiency.py resolve --role <role_id>` | Resolves adaptive Gemini-first capability-tier routing and autonomous cross-family options. |
| Grade an asset, UI, code, or spec critically | `python scripts/grading_rubric.py evaluate <grade.json>` | Market-calibrated 0–10 grading with `<3.0` critical caps and `<5.0` mandatory `DISCARD`. |
| Inspect live studio capabilities & non-redundant pipelines | `python scripts/studio_orchestrator.py capability-map --include-global --format markdown` · `route-pipeline --pipeline <name>` | Dynamic live scan of roles, skills, MCPs, scripts, global toolkits, and canonical stage DAGs. |
| Keep prompts lean | `python scripts/model_efficiency.py token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200` | Token budgets for `GEMINI.md` (`<= 1200`), profiles (`<= 800`), thin pointers, rules, and wiki. |
| Validate the repository before committing | `python scripts/check_repository.py` · `python scripts/studio_benchmark.py --strict` | Structural governance gate plus the 100-point benchmark. |
| Find a legally reusable open asset | `@asset_scraper` · `python scripts/asset_pipeline.py search` | Sanctioned CC0/open-license providers with SPDX logging. |
| Disclose external or AI asset use in a PR/MR or reply | `python scripts/asset_pipeline.py legal-brief --format markdown` | Mandatory Project Director legal brief. |
| Generate or clean up a Hunyuan3D model | `@hunyuan3d_specialist` · `python scripts/hunyuan3d_pipeline.py preflight` | License, territory, MAU-cap, and credential preflight first. |
| Find or assemble a procedural shader | `python scripts/shader_vfx_pipeline.py toolkit-search` · `toolkit-assemble` | 454 vendored GLSL studies with dependency assembly. |
| Add consent-gated player telemetry | `@telemetry_analyst` · `python scripts/telemetry_pipeline.py init --engine <godot\|unity\|unreal\|web\|custom>` | Zero-PII schemas, client emitter, and collector scaffold. |
| Playtest a build as a specific player type | `@playtester_casual_newcomer`, `@playtester_genre_savant`, `@playtester_chaos_breaker`, `@playtester_story_explorer`, `@playtester_accessibility_ergonomist` | Read-only personas; validate reports with `python scripts/engine_qa_pipeline.py audit-playtest`. |
| Prepare a release for storefront and legal review | `@release_engineer` · `@policy_analyst` · `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share` | Attribution, SBOM, AI-disclosure, and storefront gates. |
| Enforce the anchored-`WHY` code-comment rule | `node scripts/comment_rules.ts --staged` | Checks staged files and lists added/removed `WHY(<kind>):` lines for reviewer falsification. |
| Refresh this index | `python scripts/wiki_sync.py index` | Regenerates every *generated* table below. |
| Publish the wiki to the GitHub project wiki | `python scripts/wiki_sync.py publish-github --push` | Renders `wiki/` (`Home.md`, `_Sidebar.md`, repo links) and pushes; omit `--push` for a dry run. |
| Publish the wiki to the GitLab project wiki | `python scripts/wiki_sync.py publish-gitlab --push` | Renders `wiki/` (`home.md`, `_sidebar.md`, repo links) and pushes; omit `--push` for a dry run. |

## How Calls Work

| Call style | Syntax | What happens |
|---|---|---|
| **Slash command** | `/<command> [args]` in Gemini CLI | Loads the prompt in `.gemini/commands/<command>.toml`, which names the acting agent and the skills it loads. |
| **Agent call** | `@<role_id>`, `invoke_subagent`, `delegate_task`, `/swarm`, `/boost`, or `run_workflow` | Resolves needed skills to owning specialist(s) first via `route`/`route-skill`, then loads `.gemini/agents/<role_id>.md` (`model: inherit`) and activated skills across Gemini, Claude, or OpenAI. |
| **Skill load** | Declared in an agent's YAML `skills:` list (and resolved via `route-skill`) | Skills belong to bound agents so orchestrators/swarms/boosts delegate skill-matched jobs to owning agents and load `.agents/skills/<skill>/SKILL.md` on demand. |
| **Deterministic CLI** | `python scripts/<script>.py <subcommand> [flags]` | Zero-dependency Python 3.12+ tools that produce raw evidence for handoffs. Run any with `--help` for flags. |
| **Adaptive routing** | `gemini_first_adaptive` (default) | Defaults to available Google/Gemini models; head agents/orchestrators may autonomously select cross-family models (`claude`, `openai`, `xai`) at delegation boundaries unless `"gemini only"` is requested. |

## Slash Commands *(generated)*

<!-- BEGIN GENERATED:slash-commands -->
| Command | Acts as | Loads | Purpose |
|---|---|---|---|
| [`/orchestrate`](../.gemini/commands/orchestrate.toml) | `@production_orchestrator` | `deep-research`, `production-orchestrator` | Invoke production_orchestrator as the first-call studio orchestrator to triage a prompt, route tasks across all studio agents, check write-glob locks, calibrate delegation prompts via deep-research, and manage independent review. |
| [`/skill-scout`](../.gemini/commands/skill-scout.toml) | `@studio_curator` | `skill-scout` | Check local skill coverage and quarantine-inspect a direct GitHub agent skill (`skills.sh` and `surge.sh` are disabled). |
| [`/studio-updates`](../.gemini/commands/studio-updates.toml) | `@studio_curator` | `studio-curator` | Invoke studio_curator to check all studio agents, skills, model catalogs, MCP bridges, CI pins, and linked repositories for updates. |
| [`/vork`](../.gemini/commands/vork.toml) | `@vork_specialist` | `vork-specialist` | Invoke vork_specialist to author, validate, render, audit, and export headless GPU 3D, VFX, Slang shader, and motion-graphics scenes with Vork. |
<!-- END GENERATED:slash-commands -->

## Agent Calls *(generated)*

<!-- BEGIN GENERATED:agent-calls -->
| Call | Default model | Mode | Primary skill | Also loads | Purpose |
|---|---|---|---|---|---|
| [`@2d_art_animation_specialist`](../.gemini/agents/2d_art_animation_specialist.md) | `inherit` | writer | `2d-art-animation-specialist` | `hd2d-world-builder`, `deep-research` | 2D art and animation specialist for pixel/vector/illustrated sprites, 4/8-direction sheets, Wang/Blob-47 autotiles, Spine/Rive/Skeleton2D rigs, and bleed-free atlases. |
| [`@account_engineer`](../.gemini/agents/account_engineer.md) | `inherit` | writer | `account-engineer` | `persistent-world-engineer`, `mobile-game-production`, `game-data-architecture`, `deep-research` | Account, cloud save, and entitlement ledger engineer for synced player state and retry-safe transactions. |
| [`@ai_pipeline_artist`](../.gemini/agents/ai_pipeline_artist.md) | `inherit` | writer | `ai-pipeline-artist` | `gamedev-toolkit-router`, `3d-model-design`, `3d-rigging-animation`, `ai-asset-benchmarking`, `deep-research` | AI pipeline artist orchestrating 100% AI 2D/3D/PBR/HDRI production on local RTX 5080 (16 GB sm_120) and hybrid commercial APIs with strict provenance. |
| [`@art_director`](../.gemini/agents/art_director.md) | `inherit` | writer | `art-director` | `mm-terminology`, `glsl-shader-toolkit`, `hd2d-world-builder`, `design-taste-frontend`, `unslop-anything`, `impeccable`, `deep-research` | Art director for pinned visual reference frames, color scripts, value hierarchy, OCIO/LUT grading, and storefront capsule/key art. |
| [`@asset_scraper`](../.gemini/agents/asset_scraper.md) | `inherit` | writer | `asset-scraper` | `deep-research` | Open-license asset ingestion agent for API/Git/bulk harvesting, SPDX filtering, provenance logging, and modification prep. |
| [`@audio_director`](../.gemini/agents/audio_director.md) | `inherit` | writer | `audio-director` | `deep-research` | Interactive audio director for adaptive music, spatial 3D SFX, audio-haptics, ASWG-R001A loudness mixes, and accessible audio. |
| [`@autonomous_qa_engineer`](../.gemini/agents/autonomous_qa_engineer.md) | `inherit` | writer | `autonomous-qa-engineer` | `agent-memory-engineer`, `game-postmortem-analyst`, `gameplay-perception`, `deep-research`, `webapp-testing`, `godot-gdscript-headless-testing` | Autonomous QA engineer for headless autopilot playtest bots, 8-24h soak/fuzz harnesses, SSIM/PSNR visual-regression diffs, and deterministic repro bundles. |
| [`@character_artist`](../.gemini/agents/character_artist.md) | `inherit` | writer | `character-artist` | `gamedev-toolkit-router`, `3d-model-design`, `3d-rigging-animation`, `ai-asset-benchmarking`, `glsl-shader-toolkit`, `deep-research` | Character artist for original 2D/3D characters, modular equipment, FACS/ARKit 52 facial blendshapes, and groom LODs readable across all target cameras. |
| [`@ci_expert`](../.gemini/agents/ci_expert.md) | `inherit` | writer | `ci-expert` | `mobile-game-production`, `deep-research`, `godot-gdscript-headless-testing`, `godot-export`, `unity-build-pipeline`, `unreal-packaging`, `mcp-reliability-engineer` | Dual GitHub Actions and GitLab CI/CD expert agent for creating, linting, debugging, maintaining, and optimizing multi-engine game production pipelines. |
| [`@cinematics_trailer_director`](../.gemini/agents/cinematics_trailer_director.md) | `inherit` | writer | `cinematics-trailer-director` | `glsl-shader-toolkit`, `deep-research` | Cinematics and trailer director for real-time in-engine cutscenes, camera rails, 0-5s raw-gameplay trailers, headless lossless capture, and PSE-safe reels. |
| [`@economy_designer`](../.gemini/agents/economy_designer.md) | `inherit` | writer | `economy-designer` | `game-postmortem-analyst`, `game-data-architecture`, `deep-research` | Progression economy designer for currencies, faucet/sink econometrics, Markov pity/drop odds, and balance tuning. |
| [`@engine_harness_engineer`](../.gemini/agents/engine_harness_engineer.md) | `inherit` | writer | `engine-harness-engineer` | `agent-memory-engineer`, `gameplay-perception`, `mobile-game-production`, `gamedev-toolkit-router`, `web-threejs-vite-game`, `3d-model-design`, `3d-rigging-animation`, `deep-research`, `webapp-testing`, `mcp-builder`, `mcp-reliability-engineer`, `godot-gdscript-headless-testing`, `unity-build-pipeline`, `unreal-packaging` | Engine harness engineer for headless Godot 4.7/Unity 6/UE5/Web-Vite-Three.js/Custom engine automation, MCP bridges, deterministic replay runners, and visual-diff CI gates. |
| [`@environment_artist`](../.gemini/agents/environment_artist.md) | `inherit` | writer | `environment-artist` | `gamedev-toolkit-router`, `3d-model-design`, `hd2d-world-builder`, `glsl-shader-toolkit`, `deep-research` | Environment artist for modular world kits, trim/DBuffer decal materials, baked/dynamic GI lighting rigs, tight-cutout foliage, and streaming/HLOD vistas. |
| [`@game_director`](../.gemini/agents/game_director.md) | `inherit` | writer | `game-director` | `game-postmortem-analyst`, `gamedev-toolkit-router`, `gamedev-research-intelligence`, `mm-terminology`, `deep-research`, `skill-creator` | Studio game director for stage-gate milestones, contract-first specialist dispatch, unit-cost scope governance, and evidence-based acceptance. |
| [`@game_programmer`](../.gemini/agents/game_programmer.md) | `inherit` | writer | `game-programmer` | `mobile-game-production`, `gamedev-toolkit-router`, `web-threejs-vite-game`, `glsl-shader-toolkit`, `game-data-architecture`, `deep-research`, `mcp-builder`, `godot-gdscript-headless-testing`, `godot-multiplayer`, `unity-csharp-scripting`, `nedo-unity-cloth`, `unreal-cpp-gameplay`, `threejs-gltf-loading` | Cross-platform gameplay engineer for shared simulation, input adapters, deterministic multiplayer/saves, and automated self-tests. |
| [`@gameplay_ai_pcg_engineer`](../.gemini/agents/gameplay_ai_pcg_engineer.md) | `inherit` | writer | `gameplay-ai-pcg-engineer` | `deep-research`, `unity-csharp-scripting` | Gameplay AI and PCG engineer for Utility/BT/StateTree/GOAP/HTN agents, aggression-token schedulers, NavMesh/EQS, and deterministic solvable PCG. |
| [`@gameplay_animator`](../.gemini/agents/gameplay_animator.md) | `inherit` | writer | `gameplay-animator` | `3d-rigging-animation`, `ai-asset-benchmarking`, `deep-research` | Gameplay animator for 3D/2D combat and locomotion clips, AnimGraphs, Motion Matching, Inertialization, runtime IK, and viseme sync. |
| [`@hunyuan3d_specialist`](../.gemini/agents/hunyuan3d_specialist.md) | `inherit` | writer | `hunyuan3d-specialist` | `gamedev-toolkit-router`, `3d-model-design`, `3d-rigging-animation`, `deep-research` | Dedicated Option 3 ON-HOLD Tencent Hunyuan3D 3.6 (TokenHub commercial API) specialist for layered anime & stylized 3D assets across Godot, Unity, Unreal, Web, and Custom engines. |
| [`@level_designer`](../.gemini/agents/level_designer.md) | `inherit` | writer | `level-designer` | `gamedev-toolkit-router`, `3d-model-design`, `hd2d-world-builder`, `deep-research` | Level designer for 3D/2D metric gyms, greybox blockouts, spatial pacing, sightlines, encounter scripting, and NavMesh topology. |
| [`@localization_lead`](../.gemini/agents/localization_lead.md) | `inherit` | writer | `localization-lead` | `deep-research` | Localization lead for i18n architecture, Unicode MF2/ICU inflection catalogs, CJK/RTL/Thai typography, culturalization, and MQM LQA. |
| [`@narrative_designer`](../.gemini/agents/narrative_designer.md) | `inherit` | writer | `narrative-designer` | `game-data-architecture`, `deep-research` | Narrative designer for interactive narrative architectures, storylets, contextual barks, character voices, and dialogue after owner direction. |
| [`@netcode_backend_engineer`](../.gemini/agents/netcode_backend_engineer.md) | `inherit` | writer | `netcode-backend-engineer` | `persistent-world-engineer`, `game-data-architecture`, `deep-research`, `godot-multiplayer` | Netcode and multiplayer backend engineer for GGPO rollback or authoritative prediction, relay transport, dedicated servers, and impairment testing. |
| [`@playtester_accessibility_ergonomist`](../.gemini/agents/playtester_accessibility_ergonomist.md) | `inherit` | read-only | `playtester-accessibility-ergonomist` | `unslop-anything`, `deep-research`, `webapp-testing` | Methodical accessibility and multi-input ergonomics playtester who tests under sensory, motor, cognitive, and multi-distance constraints across 10-ft, 2-ft, and 1-ft play. |
| [`@playtester_casual_newcomer`](../.gemini/agents/playtester_casual_newcomer.md) | `inherit` | read-only | `playtester-casual-newcomer` | `webapp-testing` | First-time casual FTUE playtester with novice genre literacy, strict blind onboarding isolation, short-session habits, and low tolerance for jargon or opaque friction. |
| [`@playtester_chaos_breaker`](../.gemini/agents/playtester_chaos_breaker.md) | `inherit` | read-only | `playtester-chaos-breaker` | `webapp-testing` | Adversarial exploit hunter and boundary-breaking playtester who rejects the golden path to trigger sequence breaks, OOB clips, economy dupes, state desyncs, and soft-locks. |
| [`@playtester_genre_savant`](../.gemini/agents/playtester_genre_savant.md) | `inherit` | read-only | `playtester-genre-savant` | `deep-research`, `webapp-testing` | Genre-obsessed mastery playtester who knows the target genre's benchmarks and every mechanic, state machine, frame window, and tuning rule in the game inside-out. |
| [`@playtester_story_explorer`](../.gemini/agents/playtester_story_explorer.md) | `inherit` | read-only | `playtester-story-explorer` | `webapp-testing` | Patient narrative immersionist and completionist playtester who audits world logic, dialogue/storylet state integrity, backtracking, atmosphere, and pacing across any genre. |
| [`@policy_analyst`](../.gemini/agents/policy_analyst.md) | `inherit` | read-only | `policy-analyst` | `mobile-game-production`, `deep-research` | Policy analyst for global privacy/youth safety, EU DSA/CPC monetization rules, EAA/CVAA accessibility, storefront/rating disclosures, SPDX 3.0 SBOMs, and counsel-ready legal packets. |
| [`@production_orchestrator`](../.gemini/agents/production_orchestrator.md) | `inherit` | writer | `production-orchestrator` | `agent-memory-engineer`, `gamedev-toolkit-router`, `gamedev-research-intelligence`, `mm-terminology`, `deep-research`, `skill-creator`, `skill-scout`, `planner` | First-call studio production orchestrator who triages incoming prompts, delegates and manages all sibling studio agents across engineering, design, art/audio, QA/playtest, and curation pods, enforces write-glob locks and Default-FAIL JSON… |
| [`@publishing_strategist`](../.gemini/agents/publishing_strategist.md) | `inherit` | writer | `publishing-strategist` | `game-postmortem-analyst`, `mobile-game-production`, `deep-research`, `steam-publish` | Publishing and GTM strategist for market sizing, Steam/console/mobile storefront conversion, capsule CTR, Next Fest, and patch comms. |
| [`@qa_lead`](../.gemini/agents/qa_lead.md) | `inherit` | read-only | `qa-lead` | `game-postmortem-analyst`, `gameplay-perception`, `mobile-game-production`, `unslop-anything`, `deep-research`, `webapp-testing`, `skill-creator` | Independent QA lead for gameplay fidelity, save reliability, economy accuracy, and cross-platform replay. |
| [`@release_engineer`](../.gemini/agents/release_engineer.md) | `inherit` | writer | `release-engineer` | `mobile-game-production`, `web-threejs-vite-game`, `deep-research`, `godot-export`, `unity-build-pipeline`, `unreal-packaging`, `steam-publish` | Release engineer for multi-platform builds, packaging, device performance profiling, staged rollout, and recovery. |
| [`@security_engineer`](../.gemini/agents/security_engineer.md) | `inherit` | read-only | `security-engineer` | `game-data-architecture`, `deep-research` | Defensive security engineer for auth boundaries, entitlements, sensitive data hygiene, and recovery. |
| [`@studio_curator`](../.gemini/agents/studio_curator.md) | `inherit` | writer | `studio-curator` | `agent-memory-engineer`, `gamedev-toolkit-router`, `gamedev-research-intelligence`, `mm-terminology`, `skill-scout`, `skill-creator`, `deep-research`, `mcp-builder`, `mcp-reliability-engineer`, `gc-sweeper` | High-level studio curator responsible for keeping all studio agents, skills, model catalogs, MCP bridges, CI pins, and linked repositories updated, supply-chain safe, eval-verified, and token-efficient. |
| [`@systems_designer`](../.gemini/agents/systems_designer.md) | `inherit` | writer | `systems-designer` | `game-postmortem-analyst`, `mm-terminology`, `game-data-architecture`, `deep-research` | Systems designer for core gameplay loops, 3Cs game-feel timings, combat AI scheduling, state machines, and progression tuning. |
| [`@technical_animator`](../.gemini/agents/technical_animator.md) | `inherit` | writer | `technical-animator` | `3d-rigging-animation`, `ai-asset-benchmarking`, `deep-research` | Technical animator and rigging specialist for modular Control Rigs, LBS/DQS/RBF/ML deformers, FACS/DNA facial rigs, cross-skeleton retargeting, runtime IK, cloth/ragdoll physics, and ACL pipelines. |
| [`@technical_artist`](../.gemini/agents/technical_artist.md) | `inherit` | writer | `technical-artist` | `mobile-game-production`, `gamedev-toolkit-router`, `glsl-shader-toolkit`, `3d-model-design`, `ai-asset-benchmarking`, `hd2d-world-builder`, `web-threejs-vite-game`, `deep-research`, `unreal-niagara`, `threejs-gltf-loading` | Technical artist for master shaders, OCIO/PBR material pipelines, GPUSkinCache/Deformer/PSO/HLOD rendering infrastructure, DCC validation gates, and GPU/thermal frame budgets. |
| [`@telemetry_analyst`](../.gemini/agents/telemetry_analyst.md) | `inherit` | writer | `telemetry-analyst` | `game-data-architecture`, `deep-research` | Telemetry and LiveOps data engineer/analyst for consent-gated cross-engine emitters, zero-PII ingestion, DuckDB/Parquet lakehouses, spatial heatmaps, survival cohorts, and CUPED/mSPRT A/B testing. |
| [`@ui_designer`](../.gemini/agents/ui_designer.md) | `inherit` | writer | `ui-designer` | `mobile-game-production`, `gemini-frontend-design`, `design-taste-frontend`, `unslop-anything`, `impeccable`, `emil-design-eng`, `web-design-guidelines`, `make-interfaces-feel-better`, `web-threejs-vite-game`, `deep-research`, `webapp-testing` | UI designer for game HUDs, CommonUI/Rive menus, W3C design-token systems, perceptual OKLCH/APCA/HDR Paper-White scales, and web/engine interfaces. |
| [`@ux_researcher`](../.gemini/agents/ux_researcher.md) | `inherit` | read-only | `ux-researcher` | `mm-terminology`, `web-design-guidelines`, `unslop-anything`, `deep-research` | UX researcher for Games User Research (GUR), inclusive multi-input flows, assist architectures, and accessibility parity. |
| [`@vfx_artist`](../.gemini/agents/vfx_artist.md) | `inherit` | writer | `vfx-artist` | `glsl-shader-toolkit`, `web-threejs-vite-game`, `deep-research`, `unreal-niagara` | Real-time VFX artist for combat/world particle emitters, fluid/pyro flipbooks, VAT destruction caches, and PSE-safe readability. |
| [`@voice_director`](../.gemini/agents/voice_director.md) | `inherit` | writer | `voice-director` | `deep-research` | Voice director for context-first casting, vocal-safe VO/ADR/efforts direction, SAG-AFTRA/AI rights ledgers, and localized viseme sync. |
| [`@vork_specialist`](../.gemini/agents/vork_specialist.md) | `inherit` | writer | `vork-specialist` | `gamedev-toolkit-router`, `3d-model-design`, `glsl-shader-toolkit`, `deep-research` | Dedicated Vork headless GPU 3D, VFX, Slang shader, and motion-graphics specialist owning code-driven scene authoring (JSON/Python/TypeScript SDK), Session look-dev loops, simulation compute, parallel MP4 rendering, glTF 2.0 export, and… |
<!-- END GENERATED:agent-calls -->

## Skill Calls *(generated)*

*Call via* is the fastest way to bring the skill into context: the owning `@agent` for role playbooks, a slash command when one loads it, or the first agent that declares it in `skills:`. *Loaded by* lists every agent that can load it.

<!-- BEGIN GENERATED:skill-calls -->
#### Role Discipline Playbooks (43)

| Skill | Call via | Loaded by | Purpose |
|---|---|---|---|
| [`2d-art-animation-specialist`](../.agents/skills/2d-art-animation-specialist/SKILL.md) | `@2d_art_animation_specialist` | `2d_art_animation_specialist` | Author 2D pixel/vector/illustrated sprites, 4/8-direction sheets, Wang/Blob-47 autotiles, Spine/Rive/Skeleton2D rigs, 2D normal maps, and bleed-free atlases. |
| [`account-engineer`](../.agents/skills/account-engineer/SKILL.md) | `@account_engineer` | `account_engineer` | Design and implement identity linking, cloud saves, offline edit sync, and atomic entitlement ledgers. |
| [`ai-pipeline-artist`](../.agents/skills/ai-pipeline-artist/SKILL.md) | `@ai_pipeline_artist` | `ai_pipeline_artist` | Orchestrate 100% AI 2D/3D/PBR/HDRI asset pipelines on local RTX 5080 (16 GB sm_120) and hybrid commercial APIs with strict style lock and provenance. |
| [`art-director`](../.agents/skills/art-director/SKILL.md) | `@art_director` | `art_director` | Author pinned visual reference frames, biome color scripts, grayscale value hierarchies, OCIO/LUT grading, and 2x storefront capsule/key art. |
| [`asset-scraper`](../.agents/skills/asset-scraper/SKILL.md) | `@asset_scraper` | `asset_scraper` | Programmatically harvest, filter, license-verify, and normalize CC0 and open-licensed 2D, 3D, UI, font, shader, and audio assets for legal modification. |
| [`audio-director`](../.agents/skills/audio-director/SKILL.md) | `@audio_director` | `audio_director` | Design original music, tactile SFX, spatial 3D soundscapes, audio-haptic coupling, and ASWG-R001A accessible mixes across desktop, mobile, and console. |
| [`autonomous-qa-engineer`](../.agents/skills/autonomous-qa-engineer/SKILL.md) | `@autonomous_qa_engineer` | `autonomous_qa_engineer` | Build autonomous playtest bots, 8-24h soak/fuzz harnesses, perceptual SSIM/PSNR visual-regression suites, and automated crash-triage pipelines. |
| [`character-artist`](../.agents/skills/character-artist/SKILL.md) | `@character_artist` | `character_artist` | Design original 2D/3D characters, modular equipment, FACS/ARKit blendshapes, and groom LODs that stay expressive, distinct, and readable across all target cameras. |
| [`ci-expert`](../.agents/skills/ci-expert/SKILL.md) | `@ci_expert` | `ci_expert` | Create, lint, debug, maintain, and optimize GitHub Actions, GitLab CI/CD, and local replay pipelines for full-stack game production. |
| [`cinematics-trailer-director`](../.agents/skills/cinematics-trailer-director/SKILL.md) | `@cinematics_trailer_director` | `cinematics_trailer_director` | Direct real-time in-engine cutscenes, camera rails, 0-5s raw-gameplay trailers, headless lossless video capture, and PSE-safe store reels. |
| [`economy-designer`](../.agents/skills/economy-designer/SKILL.md) | `@economy_designer` | `economy_designer` | Model progression economies, currencies, faucet/sink econometrics, Markov pity/drop odds, and balance tuning. |
| [`engine-harness-engineer`](../.agents/skills/engine-harness-engineer/SKILL.md) | `@engine_harness_engineer` | `engine_harness_engineer` | Build headless Godot 4.7/Unity 6/UE5 automation harnesses, MCP bridges, deterministic input-tape runners, and render-diff CI gates. |
| [`environment-artist`](../.agents/skills/environment-artist/SKILL.md) | `@environment_artist` | `environment_artist` | Build readable 2D/3D world environments, modular kits, trim/decal materials, baked/dynamic GI lighting rigs, foliage LODs, and streaming vistas. |
| [`game-director`](../.agents/skills/game-director/SKILL.md) | `@game_director` | `game_director` | Direct game production milestones, dispatch specialists, govern scope and unit-cost gates, and cross-examine deliverables. |
| [`game-programmer`](../.agents/skills/game-programmer/SKILL.md) | `@game_programmer` | `game_programmer` | Build shared gameplay simulation, cross-platform input adapters, deterministic multiplayer/saves, and automated self-tests. |
| [`gameplay-ai-pcg-engineer`](../.agents/skills/gameplay-ai-pcg-engineer/SKILL.md) | `@gameplay_ai_pcg_engineer` | `gameplay_ai_pcg_engineer` | Implement runtime combat/crowd AI (Utility, BT, StateTree, GOAP, HTN), aggression-token schedulers, NavMesh/EQS queries, and deterministic solvable PCG. |
| [`gameplay-animator`](../.agents/skills/gameplay-animator/SKILL.md) | `@gameplay_animator` | `gameplay_animator` | Author responsive 3D/2D combat and locomotion animations, Motion Matching/Blend Trees, Inertialization, runtime IK, and viseme sync. |
| [`hunyuan3d-specialist`](../.agents/skills/hunyuan3d-specialist/SKILL.md) | `@hunyuan3d_specialist` | `hunyuan3d_specialist` | Dedicated Option 3 ON-HOLD Tencent Hunyuan3D 3.6 (Tencent Cloud TokenHub commercial API) specialist for anime/stylized 3D assets, licensing/cost governance, Blender 5.2+/5.3 cleanup, and cross-engine integration. |
| [`level-designer`](../.agents/skills/level-designer/SKILL.md) | `@level_designer` | `level_designer` | Build 3D/2D metric gyms, playable greybox blockouts, Kishotenketsu pacing arcs, sightlines, encounter tables, and NavMesh topology. |
| [`localization-lead`](../.agents/skills/localization-lead/SKILL.md) | `@localization_lead` | `localization_lead` | Architect i18n systems, Unicode MF2/ICU inflection catalogs, CLDR formatting, CJK/RTL/Thai typography, culturalization, and MQM LQA. |
| [`narrative-designer`](../.agents/skills/narrative-designer/SKILL.md) | `@narrative_designer` | `narrative_designer` | Design interactive narrative architectures, storylets, contextual bark databases, worldbuilding, and dialogue after owner direction. |
| [`netcode-backend-engineer`](../.agents/skills/netcode-backend-engineer/SKILL.md) | `@netcode_backend_engineer` | `netcode_backend_engineer` | Architect scope-matched multiplayer netcode (GGPO rollback or authoritative prediction), relay transport, dedicated server orchestration, and packet-impairment tests. |
| [`playtester-accessibility-ergonomist`](../.agents/skills/playtester-accessibility-ergonomist/SKILL.md) | `@playtester_accessibility_ergonomist` | `playtester_accessibility_ergonomist` | Methodical accessibility and multi-input ergonomics playtester who tests under sensory, motor, cognitive, and multi-distance constraints across 10-ft, 2-ft, and 1-ft play. |
| [`playtester-casual-newcomer`](../.agents/skills/playtester-casual-newcomer/SKILL.md) | `@playtester_casual_newcomer` | `playtester_casual_newcomer` | First-time casual FTUE playtester with novice genre literacy, strict blind onboarding isolation, short-session habits, and low tolerance for jargon or opaque friction. |
| [`playtester-chaos-breaker`](../.agents/skills/playtester-chaos-breaker/SKILL.md) | `@playtester_chaos_breaker` | `playtester_chaos_breaker` | Adversarial exploit hunter and boundary-breaking playtester who rejects the golden path to trigger sequence breaks, OOB clips, economy dupes, state desyncs, and soft-locks. |
| [`playtester-genre-savant`](../.agents/skills/playtester-genre-savant/SKILL.md) | `@playtester_genre_savant` | `playtester_genre_savant` | Genre-obsessed mastery playtester who studies canonical genre benchmarks and knows every mechanic, frame window, state machine, and tuning table in the game inside-out. |
| [`playtester-story-explorer`](../.agents/skills/playtester-story-explorer/SKILL.md) | `@playtester_story_explorer` | `playtester_story_explorer` | Patient narrative immersionist and completionist playtester who audits world logic, dialogue/storylet state integrity, backtracking, atmosphere, and pacing across any genre. |
| [`policy-analyst`](../.agents/skills/policy-analyst/SKILL.md) | `@policy_analyst` | `policy_analyst` | Track global privacy/youth safety, EU DSA/CPC monetization rules, EAA/CVAA accessibility, storefront/rating disclosures, SPDX 3.0 SBOMs, and counsel-ready legal packets. |
| [`production-orchestrator`](../.agents/skills/production-orchestrator/SKILL.md) | `@production_orchestrator` · `/orchestrate` | `production_orchestrator` | First-call multi-agent production orchestrator that triages prompts, delegates and manages all studio agents across five pods, enforces write-glob serialization and Default-FAIL JSON handoffs, and uses deep-research to establish and refine… |
| [`publishing-strategist`](../.agents/skills/publishing-strategist/SKILL.md) | `@publishing_strategist` | `publishing_strategist` | Model comparable-title market sizing, Steam/console/mobile storefront conversion, capsule CTR, Next Fest beats, creator outreach, and patch comms. |
| [`qa-lead`](../.agents/skills/qa-lead/SKILL.md) | `@qa_lead` | `qa_lead` | Execute independent player-journey, data-integrity, visual, and cross-platform compatibility checks. |
| [`release-engineer`](../.agents/skills/release-engineer/SKILL.md) | `@release_engineer` | `release_engineer` | Own multi-platform builds, hardware performance profiling, packaging, staged rollout, and recovery. |
| [`security-engineer`](../.agents/skills/security-engineer/SKILL.md) | `@security_engineer` | `security_engineer` | Review account, save, entitlement, and operational boundaries defensively using synthetic fixtures. |
| [`studio-curator`](../.agents/skills/studio-curator/SKILL.md) | `@studio_curator` · `/studio-updates` | `studio_curator` | High-level studio ecosystem curation and update-governance playbook for keeping all agents, skills, model catalogs, MCP bridges, CI workflows, and linked repositories current, supply-chain hardened, license-compliant, eval-verified, and… |
| [`systems-designer`](../.agents/skills/systems-designer/SKILL.md) | `@systems_designer` | `systems_designer` | Design and tune core gameplay loops, 3Cs game-feel timings, combat AI scheduling, state machines, and progression systems. |
| [`technical-animator`](../.agents/skills/technical-animator/SKILL.md) | `@technical_animator` | `technical_animator` | Build modular character/creature Control Rigs, LBS/DQS/RBF/ML deformers, FACS/DNA facial solvers, cross-skeleton retargeters, runtime IK, cloth/ragdoll physics, and ACL skeletal validation gates. |
| [`technical-artist`](../.agents/skills/technical-artist/SKILL.md) | `@technical_artist` | `technical_artist` | Own shaders, material pipelines, GPUSkinCache/Deformer rendering ceilings, VFX shader/budget infrastructure, LODs/HLODs, DCC validation gates, and device rendering budgets. |
| [`telemetry-analyst`](../.agents/skills/telemetry-analyst/SKILL.md) | `@telemetry_analyst` | `telemetry_analyst` | Own consent-gated cross-engine user telemetry collection, zero-PII ingestion, DuckDB/Parquet lakehouses, FTUE funnels, 3D spatial heatmaps, survival cohorts, and CUPED/mSPRT A/B testing. |
| [`ui-designer`](../.agents/skills/ui-designer/SKILL.md) | `@ui_designer` | `ui_designer` | Design and build high-craft game HUDs, menus, design-token systems, and web/engine interfaces grounded in empirical HCI and perceptual research. |
| [`ux-researcher`](../.agents/skills/ux-researcher/SKILL.md) | `@ux_researcher` | `ux_researcher` | Design accessible multi-input interactions, assist architectures, and empirical Games User Research (GUR) studies centered on the target audience. |
| [`vfx-artist`](../.agents/skills/vfx-artist/SKILL.md) | `@vfx_artist` | `vfx_artist` | Author readable real-time combat and world VFX emitters, fluid/pyro flipbooks, VAT destruction caches, and PSE-safe effects. |
| [`voice-director`](../.agents/skills/voice-director/SKILL.md) | `@voice_director` | `voice_director` | Direct context-first casting, vocal-safe VO/ADR/efforts sessions, SAG-AFTRA/AI-compliant provenance, viseme timing, and localized dub integration. |
| [`vork-specialist`](../.agents/skills/vork-specialist/SKILL.md) | `@vork_specialist` · `/vork` | `vork_specialist` | Dedicated Vork headless GPU 3D, VFX, Slang shader, and motion-graphics workflow specialist owning code-driven scene authoring, Python/TypeScript Session look-dev loops, GPU compute simulations, parallel MP4 rendering, glTF 2.0 export, and… |

#### Core Shared Studio Workflows (15)

| Skill | Call via | Loaded by | Purpose |
|---|---|---|---|
| [`3d-model-design`](../.agents/skills/3d-model-design/SKILL.md) | `@ai_pipeline_artist` | `ai_pipeline_artist`, `character_artist`, `engine_harness_engineer`, `environment_artist`, `hunyuan3d_specialist`, `level_designer` (+2) | Optional MCP-driven 3D model design and engine-integration workflow (Blender MCP / parametric CAD -> glTF 2.0 .glb -> Godot 4 / Unity 6 / UE 5.8 / Web CLEAR), model-agnostic across all frontier studio providers. |
| [`3d-rigging-animation`](../.agents/skills/3d-rigging-animation/SKILL.md) | `@ai_pipeline_artist` | `ai_pipeline_artist`, `character_artist`, `engine_harness_engineer`, `gameplay_animator`, `hunyuan3d_specialist`, `technical_animator` | Optional MCP and headless bpy skeletal rigging, weight-hygiene, action-baking, retargeting, and glTF 2.0 / FBX engine integration workflow (Blender -> scripts/rig_pipeline.py -> Godot 4 / Unity 6 / UE5 CLEAR). |
| [`agent-memory-engineer`](../.agents/skills/agent-memory-engineer/SKILL.md) | `@autonomous_qa_engineer` | `autonomous_qa_engineer`, `engine_harness_engineer`, `production_orchestrator`, `studio_curator` | Evidence-backed episodic and semantic agent memory anchored to commit SHA, build ID, evidence SHA-256 digests, TTL expiry, contradiction invalidation, and RSIGames-Play / Lumine 2 action receipts (`scripts/agent_memory.py`). |
| [`ai-asset-benchmarking`](../.agents/skills/ai-asset-benchmarking/SKILL.md) | `@ai_pipeline_artist` | `ai_pipeline_artist`, `character_artist`, `gameplay_animator`, `technical_animator`, `technical_artist` | Comparative AI 3D, retopology, rigging, and motion benchmarking, 8-stage transitive commercial license audits (`nvdiffrast`/`nvdiffrec`), AtlasField/QuadLoom/ManyBody quality metrics, and retry-amplified cost-per-accepted-asset receipts… |
| [`deep-research`](../.agents/skills/deep-research/SKILL.md) | `/orchestrate` · `@2d_art_animation_specialist` | `2d_art_animation_specialist`, `account_engineer`, `ai_pipeline_artist`, `art_director`, `asset_scraper`, `audio_director` (+34) | Conduct deep, multi-agent research on complex topics by spawning parallel subagents that independently search, analyze, and synthesize information. Use for broad surveys, multi-angle investigations, or exhaustive comparisons. |
| [`game-data-architecture`](../.agents/skills/game-data-architecture/SKILL.md) | `@account_engineer` | `account_engineer`, `economy_designer`, `game_programmer`, `narrative_designer`, `netcode_backend_engineer`, `security_engineer` (+2) | End-to-end game data management covering single-source content schemas, versioned atomic saves, forward/backward migrations, ACID relational ledgers, and zero-trust deserialization across all engines. |
| [`game-postmortem-analyst`](../.agents/skills/game-postmortem-analyst/SKILL.md) | `@autonomous_qa_engineer` | `autonomous_qa_engineer`, `economy_designer`, `game_director`, `publishing_strategist`, `qa_lead`, `systems_designer` | Evidence-disciplined game failure postmortem catalog and preventative regression generator (`studio/postmortems/catalog.json`, `scripts/postmortem_registry.py`). |
| [`gamedev-research-intelligence`](../.agents/skills/gamedev-research-intelligence/SKILL.md) | `@game_director` | `game_director`, `production_orchestrator`, `studio_curator` | Rolling AI game-development research radar, adoption ledger, and license-boundary triage across recent papers, engine releases, MCP bridges, and open-source game-dev agents (`studio/research_ledger.json`, `scripts/research_tracker.py`). |
| [`gameplay-perception`](../.agents/skills/gameplay-perception/SKILL.md) | `@autonomous_qa_engineer` | `autonomous_qa_engineer`, `engine_harness_engineer`, `qa_lead` | Autonomous gameplay computer vision, semantic HUD-vs-authoritative-state parity, UI rest-state settlement verification, Action-History-Overrides-Vision detection, Nostos world-revisit consistency, and 6-point Health Potion save-reload… |
| [`gemini-frontend-design`](../.agents/skills/gemini-frontend-design/SKILL.md) | `@ui_designer` | `ui_designer` | Design and build polished websites and web apps tailored to the brief. Use when creating or redesigning web interfaces, covering layout, color, typography, custom imagery, and motion. |
| [`mcp-reliability-engineer`](../.agents/skills/mcp-reliability-engineer/SKILL.md) | `@ci_expert` | `ci_expert`, `engine_harness_engineer`, `studio_curator` | Registry governance, 8-stage conformance scorecards, claim verification, and history tracking for studio MCP engine bridges (`studio/mcp_registry.json`, `scripts/mcp_reliability.py`). |
| [`mobile-game-production`](../.agents/skills/mobile-game-production/SKILL.md) | `@account_engineer` | `account_engineer`, `ci_expert`, `engine_harness_engineer`, `game_programmer`, `policy_analyst`, `publishing_strategist` (+4) | Full-stack iOS and Android mobile game production across Godot 4.7+, Unity 6.3 LTS, Unreal Engine 5.8, Web/Three.js + Capacitor, and Custom engines: TBDR 65% sustained budgets, safe-area touch HUDs, 16 KB ELF / API 36 / Xcode 26, StoreKit… |
| [`persistent-world-engineer`](../.agents/skills/persistent-world-engineer/SKILL.md) | `@account_engineer` | `account_engineer`, `netcode_backend_engineer` | Opt-in multi-zone persistent-world and MMO backend engineering covering spatial zone ownership, 2-phase authority handoff, monotonic fencing tokens, append-only WAL and durable snapshots, reconnect-storm idempotency, and double-entry world… |
| [`skill-scout`](../.agents/skills/skill-scout/SKILL.md) | `/skill-scout` · `@production_orchestrator` | `production_orchestrator`, `studio_curator` | Capability-gap workflow for when a task is not covered by any existing studio skill. |
| [`web-threejs-vite-game`](../.agents/skills/web-threejs-vite-game/SKILL.md) | `@engine_harness_engineer` | `engine_harness_engineer`, `game_programmer`, `release_engineer`, `technical_artist`, `ui_designer`, `vfx_artist` | Production architecture for Three.js, TypeScript, Vite, WebGL2/WebGPU, and WASM browser or Electron/Tauri games with zero-GC hot loops, asset streaming, and headless CI verification. |

#### Vendored Third-Party Skills (22)

| Skill | Call via | Loaded by | Purpose |
|---|---|---|---|
| [`design-taste-frontend`](../.agents/skills/design-taste-frontend/SKILL.md) | `@art_director` | `art_director`, `ui_designer` | Anti-slop art direction, palette/type dealing, copy-slop linting, and real-browser visual consistency verification for websites, game portals, launchers, and companion web apps (vendored & security-hardened from Leonxlnx/taste-skill… |
| [`emil-design-eng`](../.agents/skills/emil-design-eng/SKILL.md) | `@ui_designer` | `ui_designer` | Emil Kowalski's design-engineering craft for tactile UI polish, interruptible motion physics, animation auditing, worst-case UI stress testing (break-ui), and taste distillation into DESIGN.md rules. |
| [`glsl-shader-toolkit`](../.agents/skills/glsl-shader-toolkit/SKILL.md) | `@art_director` | `art_director`, `character_artist`, `cinematics_trailer_director`, `environment_artist`, `game_programmer`, `technical_artist` (+2) | Procedural GLSL ES 3.00 / WebGL2 shader toolkit (454 studies across 34 collections + shared wind deformation, modular SDF/volume/dielectric-caustic libraries, GPU numerical self-checks, and measured optimization learnings; |
| [`godot-export`](../.agents/skills/godot-export/SKILL.md) | `@ci_expert` | `ci_expert`, `release_engineer` | Exports Godot 4.7 projects: templates, export_presets.cfg for desktop, Web and Android, command-line exports and web COOP/COEP headers. |
| [`godot-gdscript-headless-testing`](../.agents/skills/godot-gdscript-headless-testing/SKILL.md) | `@autonomous_qa_engineer` | `autonomous_qa_engineer`, `ci_expert`, `engine_harness_engineer`, `game_programmer` | Runs Godot 4.7 GDScript tests with godot --headless and a SceneTree runner that exits non-zero on failure, so CI can gate merges. Owns Godot tests in CI. |
| [`godot-multiplayer`](../.agents/skills/godot-multiplayer/SKILL.md) | `@game_programmer` | `game_programmer`, `netcode_backend_engineer` | Godot 4.7 high-level multiplayer: ENet host and join, @rpc with rpc_id(), MultiplayerSpawner and MultiplayerSynchronizer, with a two-instance headless test. |
| [`hd2d-world-builder`](../.agents/skills/hd2d-world-builder/SKILL.md) | `@2d_art_animation_specialist` | `2d_art_animation_specialist`, `art_director`, `environment_artist`, `level_designer`, `technical_artist` | Design, block out, model, texture, light, and verify original HD-2D game maps (Octopath-style 2.5D/3D worlds with pixel sprites, bridges, overpasses, and tilt-shift DoF). |
| [`impeccable`](../.agents/skills/impeccable/SKILL.md) | `@art_director` | `art_director`, `ui_designer` | Out-of-distribution UI design vocabulary and critique playbooks (critique, audit, polish, bolder, quieter, distill, harden, onboard, animate, colorize, typeset, layout, delight, overdrive, clarify, adapt, optimize) in pure markdown without… |
| [`make-interfaces-feel-better`](../.agents/skills/make-interfaces-feel-better/SKILL.md) | `@ui_designer` | `ui_designer` | Practical micro-craft checklist for making interfaces feel tactile and cohesive — concentric border radii, optical alignment, layered transparent shadows vs structural borders, interruptible transitions, contextual icon animations, and… |
| [`mcp-builder`](../.agents/skills/mcp-builder/SKILL.md) | `@engine_harness_engineer` | `engine_harness_engineer`, `game_programmer`, `studio_curator` | Guide for creating high-quality MCP (Model Context Protocol) servers that enable LLMs to interact with external services through well-designed tools. |
| [`mm-terminology`](../.agents/skills/mm-terminology/SKILL.md) | `@art_director` | `art_director`, `game_director`, `production_orchestrator`, `studio_curator`, `systems_designer`, `ux_researcher` | Autonomous plain-English game-development terminology translator covering all 12 core craft groups (499 verbatim entries + 143 preserved studio-unique core terms) and 16 Astra production-engineering domains (228 concepts) for… |
| [`skill-creator`](../.agents/skills/skill-creator/SKILL.md) | `@game_director` | `game_director`, `production_orchestrator`, `qa_lead`, `studio_curator` | Create new skills, modify and improve existing skills, and measure skill performance. |
| [`steam-publish`](../.agents/skills/steam-publish/SKILL.md) | `@publishing_strategist` | `publishing_strategist`, `release_engineer` | Publishes or updates a game on Steam with Steamworks and SteamPipe: depots, app_build .vdf scripts, steamcmd uploads, beta branches, SetLive, store review and Coming Soon. |
| [`threejs-gltf-loading`](../.agents/skills/threejs-gltf-loading/SKILL.md) | `@game_programmer` | `game_programmer`, `technical_artist` | Loads glTF/GLB models into three.js r187 and plays their animations: GLTFLoader, DRACO, Meshopt and KTX2 decoders, AnimationMixer cross-fades and SkeletonUtils clones. |
| [`unity-build-pipeline`](../.agents/skills/unity-build-pipeline/SKILL.md) | `@ci_expert` | `ci_expert`, `engine_harness_engineer`, `release_engineer` | Builds and ships Unity 6.3 LTS players: Build Profiles, IL2CPP vs Mono, managed stripping with link.xml, scripted BuildPlayer, Addressables and CI or headless builds. |
| [`unity-csharp-scripting`](../.agents/skills/unity-csharp-scripting/SKILL.md) | `@game_programmer` | `game_programmer`, `gameplay_ai_pcg_engineer` | Writes and fixes Unity 6.3 LTS C# gameplay scripts: MonoBehaviour lifecycle, serialization, .meta/GUID discipline and command-line tests. Use for new or renamed .cs files, "Missing script" or a field missing from the Inspector. |
| [`unreal-cpp-gameplay`](../.agents/skills/unreal-cpp-gameplay/SKILL.md) | `@game_programmer` | `game_programmer` | Unreal Engine 5 (UE 5.8) C++ gameplay code: UCLASS and UPROPERTY reflection, the Gameplay Framework, GC-safe pointers, Build.cs and command-line builds. Use for GENERATED_BODY, Live Coding, "unresolved external symbol" or UHT errors. |
| [`unreal-niagara`](../.agents/skills/unreal-niagara/SKILL.md) | `@technical_artist` | `technical_artist`, `vfx_artist` | Unreal Engine 5 (UE 5.8) Niagara VFX: systems, emitters, User parameters, spawning from C++ or Blueprints, bounds and GPU vs CPU sim. |
| [`unreal-packaging`](../.agents/skills/unreal-packaging/SKILL.md) | `@ci_expert` | `ci_expert`, `engine_harness_engineer`, `release_engineer` | Packages and ships Unreal Engine 5 (UE 5.8) projects: Shipping builds, cooking, pak/IoStore and RunUAT BuildCookRun with UAT and cook log reading. |
| [`unslop-anything`](../.agents/skills/unslop-anything/SKILL.md) | `@art_director` | `art_director`, `playtester_accessibility_ergonomist`, `qa_lead`, `ui_designer`, `ux_researcher` | Find and fix AI-generated, vibe-coded, or template-looking UI and UX across mobile apps (SwiftUI, UIKit, Jetpack Compose, Android XML, React Native, Expo, Flutter, Ionic, Capacitor, NativeScript) and web apps/sites (React, Next.js, Vue… |
| [`web-design-guidelines`](../.agents/skills/web-design-guidelines/SKILL.md) | `@ui_designer` | `ui_designer`, `ux_researcher` | Review UI code for Vercel Web Interface Guidelines compliance covering accessibility, focus states, forms, animation, typography, content handling, touch, safe areas, dark mode, i18n, and anti-patterns. |
| [`webapp-testing`](../.agents/skills/webapp-testing/SKILL.md) | `@autonomous_qa_engineer` | `autonomous_qa_engineer`, `engine_harness_engineer`, `playtester_accessibility_ergonomist`, `playtester_casual_newcomer`, `playtester_chaos_breaker`, `playtester_genre_savant` (+3) | Toolkit for interacting with and testing local web applications using Playwright. Supports verifying frontend functionality, debugging UI behavior, capturing browser screenshots, and viewing browser logs. |

#### Other Skills (4)

| Skill | Call via | Loaded by | Purpose |
|---|---|---|---|
| [`gamedev-toolkit-router`](../.agents/skills/gamedev-toolkit-router/SKILL.md) | `@ai_pipeline_artist` | `ai_pipeline_artist`, `character_artist`, `engine_harness_engineer`, `environment_artist`, `game_director`, `game_programmer` (+6) | Progressive-disclosure router indexing all 283 upstream submodule skills, 69 pinned tools, 26 selective .agents/skills.json skills, 32 machine-global 3D/gltfpack/router skills, and 9 .agents/plugins MCP bundles without bloating default… |
| [`gc-sweeper`](../.agents/skills/gc-sweeper/SKILL.md) | `@studio_curator` | `studio_curator` | Bounded, non-destructive post-milestone garbage collection, anti-slop cleanup, deduplication, baseline ratcheting, and doc-gardening pass on a dedicated gc branch. |
| [`nedo-unity-cloth`](../.agents/skills/nedo-unity-cloth/SKILL.md) | `@game_programmer` | `game_programmer` | Use for NeDO Unity 6 cloth simulation, Dressmaker garment solver prototypes, NedoWeightsV1 validation, GPU compute shader tests, or FastSpringBone fallback evaluation. |
| [`planner`](../.agents/skills/planner/SKILL.md) | `@production_orchestrator` | `production_orchestrator` | Create a self-contained, file-disjoint, mutation-verified plan.md after intent alignment, reviewed cold by a fresh sub-agent before a fresh lead takes over. |
<!-- END GENERATED:skill-calls -->

## Script CLI Commands *(generated)*

Flags for each subcommand are listed in [Scripts & Functions](SCRIPTS_AND_FUNCTIONS.md).

<!-- BEGIN GENERATED:cli-commands -->
| Command | Purpose |
|---|---|
| `python scripts/agent_memory.py record` | Record an evidence-backed action receipt, episodic outcome, or corroborated semantic fact. |
| `python scripts/agent_memory.py query` | Query active, non-expired, commit-scoped agent memory entries. |
| `python scripts/agent_memory.py invalidate` | Invalidate matching active memory entries or prune expired TTL rows. |
| `python scripts/agent_memory.py audit` | Audit an agent memory store for poisoned records, invalid digests, and stale entries. |
| `python scripts/ai_asset_benchmark.py evaluate-run` | Validate one benchmark run, hardware profile, receipt digest, and 10 metric families. |
| `python scripts/ai_asset_benchmark.py compare` | Compare baseline and candidate benchmark runs across all 10 metric families and cost. |
| `python scripts/ai_asset_benchmark.py verify-receipt` | Verify a character_art 12-stage receipt and canonical SHA-256 digest. |
| `python scripts/asset_pipeline.py search` | Capability-aware search across sanctioned open-licensed providers. |
| `python scripts/asset_pipeline.py fetch` | Download into quarantine, verify hash/SPDX/rig, and stage for target engine. |
| `python scripts/asset_pipeline.py ingest-local` | Ingest a local file/folder/.vrm/zip with SPDX, VRM, VN3/UCL/VRoid, rig & AI provenance logging. |
| `python scripts/asset_pipeline.py inspect` | Inspect a .glb/.gltf/.vrm for skeleton, bone map, clips, ARKit 52, VRM meta, kit bounds & rig QC. |
| `python scripts/asset_pipeline.py retarget-anim` | Map & retarget a CC0 humanoid animation library onto a target NPC skeleton via headless Blender 5.2. |
| `python scripts/asset_pipeline.py normalize-kit` | Audit & normalize modular building/environment kit (grid, pivot, collision, LODs) -> kit_catalog.json. |
| `python scripts/asset_pipeline.py normalize-style` | Normalize texture albedo to M0 pinned reference palette, [30-240 sRGB] PBR bounds & texel density. |
| `python scripts/asset_pipeline.py catalog` | Build or query the local searchable game/assets/asset_catalog.json registry. |
| `python scripts/asset_pipeline.py copy` | Copy a quarantined asset into another engine layout or editable variant with lineage. |
| `python scripts/asset_pipeline.py convert` | Convert 3D models locally via free Blender CLI (GLB <-> FBX, scale, pivot). |
| `python scripts/asset_pipeline.py verify` | Audit manifest.spdx.json, SHA-256 hashes, licenses, ripped-IP red-list & THIRD_PARTY_NOTICES.txt. |
| `python scripts/asset_pipeline.py legal-brief` | Generate Project Director legal disclosure & repercussions report for PRs and LLM responses. |
| `python scripts/asset_pipeline.py profiles` | Print Godot 4, Unity 6, and Unreal Engine 5 staging & import contracts. |
| `python scripts/asset_staging.py screen-staging` | Block scratch dirs, unsafe extensions, oversized JSON, and bulk 4K PNGs. |
| `python scripts/asset_staging.py audit-gitignore-dvc` | Detect DVC 3.67 folder/* vs folder/?* .gitignore traps. |
| `python scripts/asset_staging.py stage-atomic` | Atomically stage files or ZIPs with traversal/symlink/casefold guards and rollback. |
| `python scripts/blender_cv_hillclimb.py run-step` | Execute stateful CV hill-climb loop with pre-flight circuit breaker, atomic promotion, and taboo damping. |
| `python scripts/blender_cv_hillclimb.py verify-gate` | Cross-check multi-angle CV & gap reports for anti-tamper KEEP/HOLD/REVERT gating. |
| `python scripts/character_art.py` |  |
| `python scripts/character_retopo_pipeline.py plan` | Emit deterministic part segmentation, retopo routing, and toolchain plan JSON. |
| `python scripts/character_retopo_pipeline.py segment` | Run headless sanitization and semantic anatomical part tagging on a character mesh. |
| `python scripts/character_retopo_pipeline.py retopo` | Run full part-class hybrid retopology and custom normal transfer into an engine-safe GLB. |
| `python scripts/character_retopo_pipeline.py face-polish` | Polish facial custom normals and export layered eye/brow/mouth socket anchors. |
| `python scripts/character_retopo_pipeline.py run-all` | Execute full segmentation, hybrid retopology, face polish, UV1 remap, and glTF engine audit. |
| `python scripts/character_retopo_pipeline.py remap-uv1` | Non-destructively write TEXCOORD_1 via Thin-Plate Spline while keeping POSITION and TEXCOORD_0 byte-identical. |
| `python scripts/character_retopo_pipeline.py audit` | Audit an existing GLB and optional model/weight list for commercial license and engine compatibility. |
| `python scripts/check_repository.py` | Validate repository structure, agent/skill/roster parity, wiki indexes, CLI references, and studio governance invariants. |
| `python scripts/check_test_independence.py scan` | Scan Python and C# test suites for tautological assertions. |
| `python scripts/ci_local.py` |  |
| `python scripts/closed_loop_3d_driver.py` |  |
| `python scripts/closed_loop_playtester.py self-test` | Run deterministic golden baseline and 6 deliberate fault injections via gameplay_benchmark_ext. |
| `python scripts/closed_loop_playtester.py run-potion-oracle` | Execute 6-point Health Potion Oracle from a JSON run specification. |
| `python scripts/closed_loop_playtester.py minimize-tape` | Delta-minimize a failing input tape JSON to <= 10s deterministic repro. |
| `python scripts/closed_loop_playtester.py score-stages` | Score decoupled 3AGameFactory-GameBench 4-stage production report JSON. |
| `python scripts/cv_depth_oracle.py compare-depth` | Compute float32 .npy depth residual (RMSE, p95 <= 0.35 mm). |
| `python scripts/cv_depth_oracle.py compare-normals` | Compute angular normal residual (p95 <= 4.5 deg). |
| `python scripts/cv_depth_oracle.py emit-directives` | Fuse depth, normal, silhouette, and symmetry residuals into ranked edit directives. |
| `python scripts/desktop_computer_use_mcp.py` | Window-jailed Win32 desktop computer-use MCP server enforcing guardrails G1-G6. |
| `python scripts/done_contract.py validate` | Validate the done tree schema, ownership, tree shape, docs sync, and headings. |
| `python scripts/done_contract.py evaluate` | Grade a node (default: product root) with the recursive done formula. |
| `python scripts/done_contract.py show` | Print one node's What Done Means, criteria, and ancestry. |
| `python scripts/done_contract.py add-task` | Add a child node that mirrors the done formula and link it into its parent. |
| `python scripts/done_contract.py approve` | Owner-only: sign the current product/milestone definition so the root can reach DONE. |
| `python scripts/done_contract.py deliver` | Grader-only: latch a DONE node and write its deliverable report for owner review. |
| `python scripts/done_contract.py review` | Owner-only: accept (ready for CI) or reject (reopen) a delivered node. |
| `python scripts/done_contract.py report` | Print deliverable reports (default: every one awaiting owner review). |
| `python scripts/done_contract.py sync-docs` | Regenerate done-contract blocks in PRODUCTION.md and studio/WORKBOARD.md. |
| `python scripts/done_contract.py ci-check` | CI gate: validate contract, docs sync, headings, grade-setup isolation, committed grades, and deliverables. |
| `python scripts/economy_systems_harness.py markov-pity` | Solve exact Markov pity fundamental matrix & verify via Monte Carlo. |
| `python scripts/economy_systems_harness.py audit-economy` | Audit drop tables, arbitrage loops, Markov pity, T(n) curve & EU CPC bundles. |
| `python scripts/economy_systems_harness.py prd-constant` | Compute exact Pseudo-Random Distribution C constant for probability p. |
| `python scripts/economy_systems_harness.py audit-3cs` | Audit 3Cs timing, jump-apex invariance & combat action-envelope JSON. |
| `python scripts/engine_ci_helpers.py route-unity` | Selectively route Unity EditMode/PlayMode/both test plans from changed paths. |
| `python scripts/engine_ci_helpers.py find-blender` | Locate newest installed Blender 5.2+/5.3 executable across OSes. |
| `python scripts/engine_ci_helpers.py build-roslyn-cmd` | Build deterministic Unity-bundled Roslyn csc.dll compile argv. |
| `python scripts/engine_ci_helpers.py audit-unity-args` | Audit headless Unity CLI arguments for -nographics, -quit, and log-handle traps. |
| `python scripts/engine_qa_pipeline.py verify-godot` | Audit Godot 4.7+ project scenes, res:// links & colliders. |
| `python scripts/engine_qa_pipeline.py verify-unity` | Audit Unity 6 ProjectSettings, pinned packages & .meta sidecars. |
| `python scripts/engine_qa_pipeline.py verify-unreal` | Audit Unreal Engine 5 .uproject, Config/*.ini & C++ modules. |
| `python scripts/engine_qa_pipeline.py verify-web` | Audit Three.js / TypeScript / Vite / WebGL2 / WebGPU project structure & strict config. |
| `python scripts/engine_qa_pipeline.py verify-custom` | Audit self-made / custom engine build files & engine_manifest.json contract. |
| `python scripts/engine_qa_pipeline.py diff-frames` | Compare candidate PNG/P6 PPM render against M0 reference PNG/P6 PPM. |
| `python scripts/engine_qa_pipeline.py audit-sequence` | Audit sorted PNG/PPM frames dir for black/frozen renders and corruption/magenta spikes. |
| `python scripts/engine_qa_pipeline.py audit-frametimes` | Audit PresentMon CSV or JSON frametime trace. |
| `python scripts/engine_qa_pipeline.py verify-replay` | Verify tick-by-tick replay determinism across two JSONL traces. |
| `python scripts/engine_qa_pipeline.py audit-gate` | Validate Default-FAIL milestone gate JSON with on-disk SHA-256 verification. |
| `python scripts/engine_qa_pipeline.py audit-focus-graph` | Verify UI focus graph via forward/reverse BFS (orphans, dangling edges, traps). |
| `python scripts/engine_qa_pipeline.py audit-pcg` | Verify PCG grid 4-neighbor BFS spawn->goal, corridor clearance & aggression token cap. |
| `python scripts/engine_qa_pipeline.py audit-netcode` | Verify Flash & Beep <=50ms ack, sv_maxunlag <=200ms, replay consensus & 3Cs trace. |
| `python scripts/engine_qa_pipeline.py audit-playtest` | Validate Default-FAIL playtester session or 5-persona panel JSON report. |
| `python scripts/engine_smoke_runner.py doctor` | Probe local engine/3D toolchain binary availability and versions. |
| `python scripts/engine_smoke_runner.py run-smoke` | Run or dry-run a headless engine smoke harness. |
| `python scripts/engine_smoke_runner.py normalize-glb` | Fail-closed gltfpack wrapper enforcing GAME-001 and GAME-002. |
| `python scripts/extract_humanoit_cleanroom.py extract` |  |
| `python scripts/extract_humanoit_cleanroom.py verify` |  |
| `python scripts/extract_humanoit_cleanroom.py sbom` |  |
| `python scripts/ffmpeg_capture.py build-cmd` | Validate arguments and emit the hardened FFmpeg argv spec. |
| `python scripts/ffmpeg_capture.py capture` | Validate and execute (or dry-run) an FFmpeg capture command. |
| `python scripts/game_bootstrap.py init-game` | Initialize game/ layout, feature_ledger.json, PRODUCTION.md vision, and Metric Gym. |
| `python scripts/game_bootstrap.py scaffold-evidence` | Write Default-FAIL handoff.json and grade.json skeletons for a done_contract.json node. |
| `python scripts/game_bootstrap.py merge-provenance` | Validate and deterministically merge provenance shards. |
| `python scripts/game_catalog.py` |  |
| `python scripts/game_guard.py` |  |
| `python scripts/game_inheritance.py` |  |
| `python scripts/game_knowledge.py` |  |
| `python scripts/gameplay_perception.py audit-hud-parity` | Cross-check rendered HUD bar pixel fill ratios against authoritative state JSON. |
| `python scripts/gameplay_perception.py detect-stale-vision` | Detect Action-History-Overrides-Vision repetition loops and stale observation hashes. |
| `python scripts/gameplay_perception.py audit-revisit` | Verify Nostos spatial revisit visual and persistent-object consistency. |
| `python scripts/grading_rubric.py evaluate` | Evaluate and clamp a JSON grading report. |
| `python scripts/grading_rubric.py anchors` | Print market-calibrated domain anchors and hard caps. |
| `python scripts/grading_rubric.py scaffold` | Generate a strict grading report JSON template. |
| `python scripts/grading_rubric.py audit-qa-json` | Audit a Blender qa_check.py JSON output for hard caps. |
| `python scripts/harness_adapter.py sync` | Generate or refresh cross-harness adapters. |
| `python scripts/harness_adapter.py check` | Check generated adapters for missing, drifted, stale, or unmanaged files. |
| `python scripts/hunyuan3d_pipeline.py local-guide` | Print $0 free local setup, Gradio, FastAPI, Blender add-on, and legal boundary guide for Hunyuan3D-2/2mv/2mini/2.1. |
| `python scripts/hunyuan3d_pipeline.py preflight` | Audit Hunyuan3D version license, EU/UK/KR territorial eligibility, MAU cap, and API credentials. |
| `python scripts/hunyuan3d_pipeline.py estimate-cost` | Estimate Tencent Cloud TokenHub credit & USD cost for hy-3d-3.6 workflows. |
| `python scripts/hunyuan3d_pipeline.py build-request` | Build (and optionally execute) a validated TokenHub or classic AI3D request for hy-3d-3.6/3.1/3.0. |
| `python scripts/hunyuan3d_pipeline.py emit-blender-cleanup` | Emit a headless Blender 5.2 LTS bpy cleanup/retopo/export script for Hunyuan3D outputs. |
| `python scripts/hunyuan3d_pipeline.py engine-guide` | Print Hunyuan3D 3.6 & legacy 2.x import/anime-shader guide for target engine(s). |
| `python scripts/hunyuan3d_pipeline.py register-asset` | Stage a cleaned Hunyuan3D asset into game/ with visual_provenance, USCO ledger, and Director legal flag. |
| `python scripts/hunyuan3d_pipeline.py versions` | Print the complete Hunyuan3D version comparison matrix (3.6, 3.1, 3.0, 2.1, 2.0). |
| `python scripts/locomotion_oracle.py audit-clip` | Audit a JSON locomotion trace for slide, sink/float, and Fukuchi knee ceilings. |
| `python scripts/locomotion_oracle.py audit-transition` | Audit integer and half-frame seam continuity between two clips. |
| `python scripts/mcp_reliability.py audit-registry` | Validate MCP registry invariants, @latest ban, and live config parity. |
| `python scripts/mcp_reliability.py run-scorecard` | Run the 8-stage mock scorecard for harness diagnostics. |
| `python scripts/mcp_reliability.py verify-claim` | Require live evidence for this capability and the pinned server version. |
| `python scripts/mcp_reliability.py evaluate-scorecard` | Fail-closed evaluation of an 8-stage scorecard JSON. |
| `python scripts/mcp_reliability.py probe-stdio` | Probe a stdio MCP command over binary pipes with Content-Length or NDJSON framing. |
| `python scripts/mcp_reliability.py history` | List archived MCP scorecards. |
| `python scripts/migrate_garments_to_base.py` |  |
| `python scripts/mobile_release_pipeline.py doctor` | Probe local Android/iOS/Fastlane/Capacitor mobile toolchain availability. |
| `python scripts/mobile_release_pipeline.py audit-android-bundle` | Audit .aab/.apk or extracted Android build for 16 KB ELF/ZIP alignment, ABIs, manifest, and PAD caps. |
| `python scripts/mobile_release_pipeline.py audit-ios-privacy` | Audit Apple PrivacyInfo.xcprivacy Required Reason APIs and companion Info.plist ATT/version keys. |
| `python scripts/mobile_release_pipeline.py audit-mobile-project` | Preflight Godot, Unity, Unreal, Web/Capacitor, or Custom engine mobile configuration. |
| `python scripts/mobile_release_pipeline.py audit-mobile-storefront` | Audit 2026 App Store + Google Play storefront metadata, SDKs, billing, privacy, and Vitals JSON. |
| `python scripts/mobile_release_pipeline.py audit-mobile-soak` | Audit 15+ min mobile thermal soak CSV/JSON against 65% sustained frame budget and RAM limits. |
| `python scripts/mobile_release_pipeline.py audit-device-soak` | Audit physical-device NDJSON+CSV soak traces for P95/P99, 1% low, frame/work drift, scene load, and thin-shell caps. |
| `python scripts/mobile_release_pipeline.py check-gpu-renderer` | Classify renderer/vendor for software-GL ANR risk and check >=2s GPU stalls. |
| `python scripts/model_efficiency.py audit` | Validate model_catalog.json structure, capability tiers, and deprecation advisories |
| `python scripts/model_efficiency.py resolve` | Resolve the effective model for a role under adaptive Gemini-first routing |
| `python scripts/model_efficiency.py sync-gemini` | Check live Google/Gemini API model availability against the advisory catalog |
| `python scripts/model_efficiency.py sync-agents` | Check or apply adaptive capability-tier routing (or opt-in model pins) onto .gemini/agents profiles |
| `python scripts/model_efficiency.py token-report` | Report estimated token budgets for GEMINI.md, agent profiles, skills, and wiki |
| `python scripts/narrative_l10n_pipeline.py audit-dialogue` | Audit dialogue/storylet JSON graph and XAG 104 subtitle budgets. |
| `python scripts/narrative_l10n_pipeline.py audit-l10n` | Audit localized JSON catalogs against base en-US catalog. |
| `python scripts/narrative_l10n_pipeline.py audit-font-rfn` | Parse SFNT 'name' table (IDs 1,3,4,6,16,21) to ensure OFL-1.1-RFN removal. |
| `python scripts/narrative_l10n_pipeline.py audit-kinsoku` | Audit standalone text or subtitle JSON for UAX #14 CJK Kinsoku Shori & <= 10 CPS. |
| `python scripts/narrative_l10n_pipeline.py pseudo-l10n` | Generate en-XA (+40%) or ar-XB (RTL BiDi) pseudo-locale JSON. |
| `python scripts/narrative_l10n_pipeline.py audit-yarn-isolation` | Audit .yarnproject source disjointness, UTF-8, tags, escapes, and act-* .meta traps. |
| `python scripts/narrative_l10n_pipeline.py diff-manuscript` | Compute Git-version-invariant reverse-LIS minimum_removals with LF SHA-256 digests. |
| `python scripts/narrative_l10n_pipeline.py verify-ysc-output` | Strict ysc JSON validation, exact Decimal equality, lineID checks, and double-compile determinism. |
| `python scripts/new_game.py` |  |
| `python scripts/partcrafter_clean_wrapper.py preflight` | Validate PNG alpha, explicit --num-parts, safetensors-only weights dir, and outside-game staging paths. |
| `python scripts/partcrafter_clean_wrapper.py download-weights` | Download safetensors-only wgsxm/PartCrafter weights without pulling non-commercial briaai/RMBG-1.4 or pickle files. |
| `python scripts/partcrafter_clean_wrapper.py generate` | Run PartCrafterPipeline directly on a pre-matted PNG and export multi-part GLB + provenance receipt outside game/. |
| `python scripts/persistent_world_chaos.py run-drill` | Execute two-zone handoff crash, zombie write, reconnect storm, WAL recovery, and conservation drill. |
| `python scripts/persistent_world_chaos.py reconcile` | Audit a double-entry persistent-world ledger JSON for debit/credit conservation and idempotency. |
| `python scripts/pipeline_dag_cache.py` |  |
| `python scripts/postmortem_registry.py audit` | Validate postmortem catalog schema, primary sources, roles, and epistemic boundaries. |
| `python scripts/postmortem_registry.py search` | Search postmortems by keyword, failure class, studio role, category, or classification. |
| `python scripts/postmortem_registry.py emit-regressions` | Emit executable preventative regression templates from matching postmortems. |
| `python scripts/release_compliance_pipeline.py audit-sbom` | Audit SPDX/CycloneDX SBOM for copyleft & console static-linking. |
| `python scripts/release_compliance_pipeline.py audit-ai-compliance` | Audit project-root Steam Jan 2026 AI, EU AI Act Art. 50 & USCO ledger. |
| `python scripts/release_compliance_pipeline.py audit-compliance` | Audit standalone 2026 compliance bundle JSON (Steam, EU AI Act Art. 50, USCO, ELVIS/AB2602, Mobile, itch.io). |
| `python scripts/release_compliance_pipeline.py audit-steampipe` | Audit SteamPipe delta-patch config JSON (1 MB alignment, no outer compression/encryption). |
| `python scripts/release_compliance_pipeline.py audit-elf-alignment` | Verify Android 15+ 16 KB PT_LOAD ELF alignment on .so binary. |
| `python scripts/release_compliance_pipeline.py audit-storefront` | Audit Steam/console/mobile/itch.io storefront manifest JSON. |
| `python scripts/release_compliance_pipeline.py audit-third-party-compliance` | Audit vendored Apache-2.0/MIT attributions, embedded non-permissive subcomponent guards, and game/ quarantine. |
| `python scripts/research_tracker.py audit` | Validate studio/research_ledger.json schema, provenance, and NC/paper-only adoption blocks |
| `python scripts/research_tracker.py list` | List tracked AI game-development research entries |
| `python scripts/research_tracker.py check-adoption` | Check whether a research item is cleared for production adoption |
| `python scripts/rig_pipeline.py validate` | Validate glTF 2.0 skeletal, weight, morph & animation contracts (exits non-zero on error). |
| `python scripts/rig_pipeline.py inspect` | Print JSON summary of skeleton, skinning, morph targets & animation clip ms/tick timings. |
| `python scripts/shader_vfx_pipeline.py audit-shader` | Lint .gdshader / .glsl / .hlsl / .wgsl files or directories for TBDR, HLSL/DXC, license, strobe & pow hazards. |
| `python scripts/shader_vfx_pipeline.py audit-pse` | Audit PNG directory or JSON trace against ITU-R BT.1702-3 <= 3 Hz PSE. |
| `python scripts/shader_vfx_pipeline.py audit-vfx-budget` | Audit VFX emitter budget & XAG 115 config JSON. |
| `python scripts/shader_vfx_pipeline.py toolkit-search` | Search the vendored glsl-shader-toolkit catalog (454 procedural GLSL studies). |
| `python scripts/shader_vfx_pipeline.py toolkit-assemble` | Assemble a modular or standalone GLSL study with dependencies, renderer, or GPU check. |
| `python scripts/shader_vfx_pipeline.py toolkit-audit` | Run full security, symlink/Trojan-Source, license, markdown link/anchor, and catalog-parity audit on glsl-shader-toolkit. |
| `python scripts/skill_scout.py discover` | Check local skill coverage and linked ecosystem repositories (registry search disabled) |
| `python scripts/skill_scout.py inspect` | Shallow-fetch a GitHub skill into an out-of-repo quarantine and run license, static-safety, and cooldown gates |
| `python scripts/skill_scout.py vendor` | Re-inspect a pinned commit and copy a passing skill into .agents/skills/ with NOTICE.md (dry run unless --apply) |
| `python scripts/studio_benchmark.py` | Deterministic, stdlib-only 0-100 benchmark for the AI Game Production Studio. |
| `python scripts/studio_curator.py check` | Run full or scoped update & freshness audit across studio ecosystem |
| `python scripts/studio_curator.py check-agents` | Audit agent profiles, ROSTER.md, model_catalog.json, token budgets, and live Gemini models |
| `python scripts/studio_curator.py check-skills` | Audit all skills and vendored upstream provenance/updates |
| `python scripts/studio_curator.py check-repos` | Audit all linked repos in tools/*/manifest.json and .gitmodules |
| `python scripts/studio_curator.py briefing` | Generate a ready-to-invoke @studio_curator dispatch packet with raw audit evidence |
| `python scripts/studio_orchestrator.py route` | Route a user prompt to owning studio specialists, effort tier, waves, and tripwires. |
| `python scripts/studio_orchestrator.py translate` | Translate plain-English non-coder gameplay/production symptoms into canonical studio concepts and reference packs. |
| `python scripts/studio_orchestrator.py route-skill` | Resolve specific skill(s) or a task query to owning studio agent(s), waves, and multi-provider dispatch hints. |
| `python scripts/studio_orchestrator.py check-wave` | Check write_globs overlaps and compute conflict-free execution waves. |
| `python scripts/studio_orchestrator.py build-brief` | Generate a 7-part empirical delegation brief for a target studio role. |
| `python scripts/studio_orchestrator.py validate-handoff` | Validate a Default-FAIL typed JSON handoff payload. |
| `python scripts/studio_orchestrator.py audit-roster` | Audit all studio roles for pod coverage, model resolution, reviewer pairing, and shared write_globs. |
| `python scripts/studio_orchestrator.py capability-map` | Dynamically scan live studio agents, skills, MCP servers, scripts, and optional global toolkits. |
| `python scripts/studio_orchestrator.py audit-pipelines` | Audit skill/MCP mapping, resolved overlap clusters, reviewer pairing, and head-agent deep-research access. |
| `python scripts/studio_orchestrator.py route-pipeline` | Emit a canonical non-redundant stage DAG for a studio production pipeline. |
| `python scripts/sync_terminology.py` | Deterministically sync studio vocabulary packs into mm-terminology references and precompiled vocab_index.json. |
| `python scripts/telemetry_pipeline.py init` | Scaffold schemas, privacy manifest, client emitter, and collector |
| `python scripts/telemetry_pipeline.py serve` | Run local/playtest zero-PII HTTP telemetry collector |
| `python scripts/telemetry_pipeline.py validate` | Validate JSONL event file or directory against schema & zero-PII rules |
| `python scripts/telemetry_pipeline.py tombstone` | Record GDPR/COPPA erasure tombstone and compact partitions |
| `python scripts/telemetry_pipeline.py simulate` | Generate deterministic synthetic PII-free telemetry JSONL |
| `python scripts/telemetry_pipeline.py analyze` | Run funnels, 3D heatmaps, survival, MV=PQ, CUPED/mSPRT, and guardrails |
| `python scripts/telemetry_pipeline.py verify-privacy` | Verify privacy_manifest.json compliance gates |
| `python scripts/telemetry_pipeline.py purge-spool` | Purge spooled telemetry JSONL on consent downgrade or UID switch |
| `python scripts/transitive_license_audit.py audit-chain` | Audit an 8-stage JSON dependency chain for commercial shipping compliance. |
| `python scripts/transitive_license_audit.py check-dependency` | Check a single pipeline dependency, weight artifact, and license. |
| `python scripts/ui_unslop_audit.py audit` | Audit UI source files, styles, tokens, and optional PNG captures. |
| `python scripts/visual_pipeline.py check-model` | Verify commercial license safety & VRAM preflight of a visual AI model. |
| `python scripts/visual_pipeline.py audit-image` | Audit PNG or SVG for capsules, PBR albedo, POT, contrast, or overdraw. |
| `python scripts/visual_pipeline.py audit-sprite` | Audit 2D PNG sprite/tileset for alpha fringe, palette cap, mixels, and Wang edges. |
| `python scripts/visual_pipeline.py audit-silhouette` | Compare a 3D orthographic render mask PNG against a reference concept view PNG via silhouette IoU. |
| `python scripts/visual_pipeline.py audit-reference` | Audit a Stage 0 3D reference PNG (foreground-masked [30-240 sRGB], uniform BG/alpha, margins, framing, holes). |
| `python scripts/visual_pipeline.py audit-lut` | Audit Adobe/Iridas .cube 3D LUT file (LUT_3D_SIZE 2..65, domain, exact N^3 triplets). |
| `python scripts/visual_pipeline.py audit-palette` | Audit palette/token JSON for WCAG 2.2 AA, APCA Lc, and PBR bounds. |
| `python scripts/visual_pipeline.py emit-comfy-workflow` | Emit RTX 5080 FP8 safetensors ComfyUI API workflow JSON. |
| `python scripts/visual_pipeline.py record-provenance` | Record AI visual asset provenance and USCO authorship ledger. |
| `python scripts/visual_pipeline.py verify` | Verify visual_provenance.json and provenance shards against red-list, Autonomy Mode, and SHA-256 hashes. |
| `python scripts/visual_pipeline.py audit-color-parity` | Audit pale-vs-deep complexion contrast parity via exact CIEDE2000. |
| `python scripts/visual_pipeline.py audit-integral-ssim` | Audit localized blur via 7x7 integral-image windowed SSIM. |
| `python scripts/visual_pipeline.py audit-multimodal-diff` | Shading-invariant 5-term geometric diff oracle. |
| `python scripts/visual_pipeline.py calibrate-views` | Validate 8-view orthographic calibration JSON. |
| `python scripts/voice_audio_pipeline.py check-model` | Verify commercial license safety of a voice/audio AI model. |
| `python scripts/voice_audio_pipeline.py analyze-wav` | Audit PCM WAV loudness, true peak, stereo phase, YIN F0, spectral warmth/air, loop seam & LFS pointers. |
| `python scripts/voice_audio_pipeline.py normalize-wav` | Normalize PCM WAV to ASWG-R001A target LKFS & dBTP with optional room-tone handles. |
| `python scripts/voice_audio_pipeline.py validate-manifest` | Validate voice_manifest.json against studio/VOICE.md & Autonomy Mode. |
| `python scripts/voice_audio_pipeline.py generate-godot-tres` | Generate Godot 4.7 AudioStreamRandomizer .tres file. |
| `python scripts/voice_audio_pipeline.py generate-wwise-waapi` | Generate Wwise WAAPI JSON batch from cue manifest JSON. |
| `python scripts/voice_audio_pipeline.py audit-viseme` | Audit JSON sidecar, Audio2Face-3D ARKit 52 JSONL, or Rhubarb mouthCues. |
| `python scripts/voice_audio_pipeline.py audit-loop` | Audit music WAV loop for integer-bar BPM quantization and zero-crossing seam continuity. |
| `python scripts/voice_audio_pipeline.py audit-cast-separation` | Audit 6D z-score Euclidean cast acoustic separation (>= 0.78) across non-alias pairs. |
| `python scripts/voice_audio_pipeline.py eval-picture-cut` | Evaluate word-anchored picture-cut cue modes (carry_across_cut/hold_reaction_tail/land_on_cut). |
| `python scripts/voice_audio_pipeline.py clock-check` | Validate vocal-safety booth schedule (Blocks A-E, Block D 120 min cap, 600s/3000s hydration). |
| `python scripts/vork_pipeline.py doctor` | Verify local vork binary, GPU/Slang/OIDN/FFmpeg tools, SDKs, and license status. |
| `python scripts/vork_pipeline.py scaffold` | Scaffold a governed Vork shot/asset workspace with scene.json, SDK script, CREDITS.json, and shot plan. |
| `python scripts/vork_pipeline.py check` | Run static scene hygiene checks plus CPU-only vork check validation. |
| `python scripts/vork_pipeline.py ask-bounds` | Query world bounds and projected screen framing via vork ask without GPU rendering. |
| `python scripts/vork_pipeline.py iterate` | Render one profile-ladder pass via vork render and fail-close audit its v3 .meta.json sidecar. |
| `python scripts/vork_pipeline.py audit-meta` | Fail-closed oracle auditing a Vork v3 .meta.json sidecar for warnings, NaN/Inf pixels, dropped samples, and exposure. |
| `python scripts/vork_pipeline.py plan-chunks` | Generate a deterministic parallel-MP4 render + chunk-export.py stitch plan. |
| `python scripts/vork_pipeline.py export-glb` | Export evaluated glTF 2.0 .glb asset/subtree via vork export and inspect its export report. |
| `python scripts/vork_pipeline.py license-check` | Evaluate intended Vork usage against LicenseRef-vork-Preview and GPL Blender bridge boundaries. |
| `python scripts/wiki_sync.py index` | Regenerate the generated blocks of wiki/COMMANDS_AND_SKILL_CALLS.md and wiki/AGENT_CATALOG.md (or --check for drift) |
| `python scripts/wiki_sync.py build-gitlab` | Render wiki/ into GitLab wiki pages (home.md, _sidebar.md, rewritten links) in an output directory |
| `python scripts/wiki_sync.py build-github` | Render wiki/ into GitHub wiki pages (Home.md, _Sidebar.md, rewritten links) in an output directory |
| `python scripts/wiki_sync.py publish-gitlab` | Clone the GitLab project wiki, sync rendered pages, and push only with --push |
| `python scripts/wiki_sync.py publish-github` | Clone the GitHub project wiki, sync rendered pages, and push only with --push |
| `python scripts/yarn_manuscript_gate.py audit-yarn-isolation` | Audit .yarnproject source disjointness, UTF-8, tags, escapes, and act-* .meta traps. |
| `python scripts/yarn_manuscript_gate.py diff-manuscript` | Compute Git-version-invariant reverse-LIS minimum_removals with LF SHA-256 digests. |
| `python scripts/yarn_manuscript_gate.py verify-ysc-output` | Strict ysc JSON validation, exact Decimal equality, lineID checks, and double-compile determinism. |
<!-- END GENERATED:cli-commands -->

## Node Tooling

| Command | Purpose |
|---|---|
| `node scripts/comment_rules.ts <paths...>` | Lint files against the anchored-`WHY(<kind>):` comment rule (same rules in every mode). |
| `node scripts/comment_rules.ts --strict <paths...>` | CI mode (enforces the same anchored `WHY(<kind>):` rules and bans all other comments). |
| `node scripts/comment_rules.ts --staged` | Lint staged files and print added/removed `WHY(<kind>):` lines before committing. |
| `node scripts/comment_rules.ts --diff origin/main --json` | Lint files changed against a base ref and require `WHY-Removed:` trailers for removed rationales. |
| `node scripts/comment_rules.ts --diff origin/main --why-only` | PR/MR CI mode: check only added/removed `WHY` lines without failing on legacy comments in touched files. |
| `node --test scripts/test_*.mjs` | Run all Node 24 test suites (comment rules, frontend taste/unslop, HD-2D, Humanoit bridges, shared-cache MCP launcher, telemetry worker). |
| `node --check .agents/skills/telemetry-analyst/resources/cloudflare_worker.mjs` | Syntax-check the edge telemetry worker. |

## CI Entry Points *(generated)*

GitLab pipelines can be started from **Build → Pipelines → Run pipeline** with `PIPELINE_MODE=all` (default) or `model-efficiency`. GitHub workflows with `workflow_dispatch` run from the **Actions** tab.

<!-- BEGIN GENERATED:ci-entry-points -->
| System | Entry point | Trigger | File |
|---|---|---|---|
| GitHub Actions | `Model Efficiency & Gemini Availability Check` | schedule, workflow_dispatch | [`.github/workflows/model-efficiency-check.yml`](../.github/workflows/model-efficiency-check.yml) |
| GitHub Actions | `Studio Governance & Pipelines CI` | push, pull_request, merge_group, workflow_dispatch | [`.github/workflows/studio-ci.yml`](../.github/workflows/studio-ci.yml) |
| GitHub Actions | `Studio Curator Update & Freshness Check` | schedule, workflow_dispatch | [`.github/workflows/studio-curator-check.yml`](../.github/workflows/studio-curator-check.yml) |
| GitHub Actions | `Verify changes` | push, pull_request, merge_group | [`.github/workflows/verify-changes.yml`](../.github/workflows/verify-changes.yml) |
<!-- END GENERATED:ci-entry-points -->
