# Studio Governance, CI/CD, Compliance & Operations Guide

Comprehensive reference for studio-wide governance contracts, `M0 -> M7` production milestones, asset/AI/voice/third-party legal compliance, Gemini CLI slash commands, `studio_curator` update lanes, dual GitHub Actions + GitLab CI/CD pipelines, the 100-point studio benchmark, and automated code-comment enforcement.

---

## 1. Studio Governance & Multi-Engine Architecture

### 1.1 Studio Autonomy & AI-Provenance Modes

Lock exactly one mode in [`PRODUCTION.md`](../PRODUCTION.md) during Discovery (`M0`). The mode is enforced programmatically across [`scripts/asset_pipeline.py`](../scripts/asset_pipeline.py), [`scripts/visual_pipeline.py`](../scripts/visual_pipeline.py), [`scripts/voice_audio_pipeline.py`](../scripts/voice_audio_pipeline.py), [`scripts/hunyuan3d_pipeline.py`](../scripts/hunyuan3d_pipeline.py), and [`scripts/release_compliance_pipeline.py`](../scripts/release_compliance_pipeline.py):

| Mode | Narrative & Dialogue | Visual / 3D / Audio AI Assets | Voice (`studio/VOICE.md`) | Mandatory Provenance & Legal Gates |
|---|---|---|---|---|
| `ai_first_autonomous` *(100% AI)* | Autonomous drafting within owner's `M0` **Creative Seed** in [`PRODUCTION.md`](../PRODUCTION.md). | Permitted via Mainlined Option 1 (`$0` local RTX 5080 `sm_120` MIT/Apache-2.0 `.safetensors`/GGUF weights including `pixal3d.cpp` `--webp off`, Google AI Ultra `Nano Banana` paid API credits, & `colab` CLI Linux GPU burst) or Option 3 ON-HOLD paid APIs (`Hi3D v3.0`, `Meshy 7.5 Pro`, TokenHub `hy-3d-3.6` after M0 approval). | `status: "approved_synthetic"` ships when commercially licensed, zero-unauthorized-likeness, ASWG `-24 LKFS`, viseme-synced (`status: "scratch"` hard-blocked). | `manifest.spdx.json`, `visual_provenance.json`, `human_authorship_ledger.json`, Steam Jan 2026 AI & EU AI Act Art. 50 (`C2PA`) disclosures, zero red-listed models. |
| `hybrid_ai` *(AI + human polish)* | Owner approves per-domain writing boundaries or supplies brief for hero narrative. | Permitted for approved classes with `art_director` curation & paintovers. | `approved_human` for leads; `approved_synthetic` allowed for approved systemic/NPC banks. | Same provenance, Steam AI, EU AI Act Art. 50, USCO Part 2 ledger, and SAG-AFTRA / CA AB 2602 / TN ELVIS performer riders. |
| `human_only` *(Zero shipping gen-AI)* | Strict owner writing brief required before drafting story, quests, or dialogue. | Shipping gen-AI blocked (`ai_generated=false`); Tier 1–4 open/original human assets only. | `approved_human` only; both `scratch` and `approved_synthetic` hard-blocked. | Full SPDX 3.0 SBOM, `asset_pipeline.py verify` (`--mode human_only`), performer buyout `rights_id`. |

### 1.2 Single-Writer Governance, Handoffs & Document Policy

- **Single Writer + Independent Reviewer**: `game_director` assigns one writer per shared schema/scene/binary and pairs an independent reviewer (full pairings in [`studio/ROSTER.md`](../studio/ROSTER.md) and [`wiki/AGENT_CATALOG.md`](AGENT_CATALOG.md)).
- **Default-FAIL Typed JSON Handoffs**: Every role transfer emits structured JSON (`handoff_id`, `from_role`, `to_role`, `commit_sha`, `artifacts`, `checks_run`, `verdict: PASS|FAIL|HOLD`) backed by raw CLI/test evidence. Playtesters emit reports validated against [`.agents/skills/qa-lead/resources/playtest_report.schema.json`](../.agents/skills/qa-lead/resources/playtest_report.schema.json); milestone gates follow [`.agents/skills/autonomous-qa-engineer/resources/milestone_gate.schema.json`](../.agents/skills/autonomous-qa-engineer/resources/milestone_gate.schema.json).
- **Document Policy** ([`GEMINI.md`](../GEMINI.md)):
  - `production_orchestrator`: Updates `studio/WORKBOARD.md` and `handoff.md` only for durable cross-session wave state and active transfers.
  - `game_director`: Updates persistent studio memory (`studio/WORKBOARD.md`, `PRODUCTION.md`, `handoff.md`, `studio/ROSTER.md`, `GEMINI.md`).
  - `studio_curator`: Updates registries, manifests, profiles, and `wiki/*.md`.
  - `policy_analyst`: Drafts legal/storefront docs only when owner-authorized.
  - `narrative_designer`: Writes structured dialogue (`game/narrative/*.json|*.ink|*.yarn`) once authorized by Autonomy Mode.
  - All other 38 roles: Forbidden from creating `.md` files; deliver code, schemas, configs, assets, manifests, tests, or concise chat diagnostics.
- **Strict `game/` Workspace Isolation**: All game code, engine projects, simulation logic, and runtime assets live strictly under `game/`, cleanly isolated from studio governance (`studio/`, `.agents/`, `.gemini/`, `scripts/`, `wiki/`) and authoring-only submodules (`tools/`). Supported engine targets: **Godot 4.7+**, **Unity 6.3 LTS**, **Unreal Engine 5.8**, **Web (`Three.js r187` / `TypeScript` / `Vite` / `WebGL2` / `WebGPU`)**, and **Custom (`C++` / `Rust` / `Zig` / `SDL3`)**.

### 1.3 Production Lifecycle (`M0 -> M7`) & Memory Surfaces

| Milestone | Stage Name | Primary Exit Evidence | Durable Tracker |
|---|---|---|---|
| `M0` | Discovery | Autonomy Mode, Owner Creative Seed / Writing Brief, MDA+DDE pillars, Design Razor, pinned visual reference frame, engine/tick lock, per-project manual license gates, compliance matrix. | [`PRODUCTION.md`](../PRODUCTION.md), [`studio/WORKBOARD.md`](../studio/WORKBOARD.md) |
| `M1/M2` | Technical Prototype & Metric Gym | Greybox Metric Gym, fixed-tick core loop, headless engine harness (`engine_qa_pipeline.py`), atomic `fsync` save/reload, PSO precache baseline, zero-PII telemetry schema, physical frame traces. | [`studio/WORKBOARD.md`](../studio/WORKBOARD.md), [`handoff.md`](../handoff.md) |
| `M3` | Vertical Slice ("Publishable First Playable") | Ship-quality end-to-end loop across targets, RITE + FTUE telemetry, `<= 3 Hz` PSE pass, ASWG audio/VO pass, `+40%` pseudo-l10n, trailer capture, measured unit production costs. | [`studio/WORKBOARD.md`](../studio/WORKBOARD.md) |
| `M4` | Production Greenlight | Unit-cost budget (`Unit Cost x Count + 20% Contingency`), owner-approved scope/markets/monetization, signed Cut Order. | [`PRODUCTION.md`](../PRODUCTION.md) |
| `M5` | Full Production, Alpha & ZBB | Concentric content batches, `UUIDv7` double-entry ledger, Markov/Monte Carlo economy parity, `8–24h` soak bots, `100%` NavMesh reachability, Alpha Zero-Bug Bounce (`0` `S0/S1`), `v1->vN` save migration. | [`studio/WORKBOARD.md`](../studio/WORKBOARD.md) |
| `M6` | Beta, Pre-Cert (`T-4w`) & RC | String Freeze, MQM LQA, XAG/WCAG 2.2/EAA, STRIDE/ASVS v5.0, SPDX 3.0 SBOM + AI compliance + `16 KB` ELF + SteamPipe `1 MB` alignment, TRC/XR/Lotcheck/Deck fault injection, signed hermetic RCs & rollback drills. | [`studio/DEVOPS.md`](../studio/DEVOPS.md), [`studio/SECURITY.md`](../studio/SECURITY.md) |
| `M7` | Launch & Guarded LiveOps | Staged canary rollout (`1% -> 5% -> 25% -> 50% -> 100%`), `>= 99.5%` crash-free / Android Vitals / `SRM` guardrails, `CUPED`/`mSPRT` tests, Kill Switches & `N -> N-1` save-compatible rollback. | [`studio/DEVOPS.md`](../studio/DEVOPS.md) |

---

## 2. Asset, AI, Voice, Security & Third-Party Legal Compliance

### 2.1 Asset Licensing Tiers & Mandatory Project Director Legal Disclosures

Full catalog and source rules live in [`studio/ASSETS.md`](../studio/ASSETS.md):

- **Tier 0** (`LicenseRef-Studio-Original`, `LicenseRef-Studio-AI-Generated`): First-party or commercial-safe AI assets. Hard-blocks non-commercial/geo-restricted (`FLUX.1 Kontext [dev]`, `FLUX.1 [dev]`, `FLUX.2 [klein] 9B`, `FLUX.2 [dev]`, `Qwen-Image 2.1`, `IC-Light v2`, `BRIA RMBG 2.0`, `nvdiffrast`, `PartField`/`PartUV`, `CHORD`, `HY-Motion 1.0`, `Kimodo SMPL-X`, `Hunyuan3D-2.x`, `F5-TTS`, `Fish Speech`, `MMAudio`), deprecated (`Hume Octave`, `OpenAI tts-1`), and litigated (`Suno`, `Udio`) generators, plus `.pkl`/`.ckpt`/`.pt`/`.bin` weights (`.safetensors`/GGUF/ONNX only). Note Meta `DINOv3 §1(b)(v)` bars firearms/military assets on `pixal3d.cpp`/`TRELLIS.2`.
- **Tier 1** (`CC0-1.0`, US Federal Public Domain): Zero-attribution; strip trademarks & institutional insignia (`CC0` §4 / `14 CFR Part 1221`).
- **Tier 2** (`MIT`, `ISC`, `BSD-*`, `Apache-2.0`, `OGA-BY-3.0`, `OFL-1.1-no-RFN`): Auto-append notices to `game/THIRD_PARTY_NOTICES.txt`.
- **Tier 3** (`Sonniss GDC`, `Epic Fab`, `VRoid-Studio-Preset`, `VRM-0.x/1.0-Commercial`, `VN3-Commercial`, `UCL-2.0/3.0`): Compiled-game EULA only; **no raw redistribution**, **no AI/ML training**, **no VRoid character-creator service**; fail-closed VRM `meta` & `--license-terms` JSON validation.
- **Tier 4** (`CC-BY-3.0`, `CC-BY-4.0`, `OFL-1.1-RFN`): Conditional cures — console DRM/TPM waiver (`CC-BY-4.0` §2(a)(5)(B)) and OpenType `name` ID rename (`1, 3, 4, 6, 16, 21`) on modified `OFL-1.1-RFN` fonts.
- **Tier 5 (Hard Block)**: `NC`, `ND`, `SA`, `GPL*`, `AGPL*`, `CC-Sampling-Plus-1.0`, `BBC RemArc`, `Ubuntu-font-1.0`, `Patch-License`, ripped/datamined assets, and HoYoverse/miHoYo Aplaybox non-commercial `.pmx`/`.pmd` packs (art *style* is not copyrightable; underlying meshes/textures are).

Whenever any specialist pulls, ingests, or stages external or AI assets, run and paste the disclosure output into chat replies and PR descriptions (template enforced in [`.github/PULL_REQUEST_TEMPLATE.md`](../.github/PULL_REQUEST_TEMPLATE.md)):

```bash
python scripts/asset_pipeline.py legal-brief --project-root . --format markdown
```

### 2.2 Option 1 Mainline vs Option 3 ON-HOLD (`Hi3D v3.0`, `Meshy 7.5`, `hy-3d-3.6`) Boundary

- **Mainlined Option 1 (`$0` Worldwide Commercial Default)**: Run Stage 0 (`gemini-nano-banana-2.1` via Google AI Ultra credits or local Apache-2.0 `FLUX.2-klein-4B`/`Qwen-Image-Edit-2511`/`IC-Light v1` + `BiRefNet`, gated by `visual_pipeline.py audit-reference`) -> MIT `raven38/pixal3d.cpp` (`TRELLIS.2-4B` & 4-view `Pixal3D`, `--webp off`, local RTX 5080 or `colab` CLI Linux GPU burst; note Meta `DINOv3 §1(b)(v)` firearms/military bar) -> Blender 5.2+/5.3 `rust_blender` cleanup, `QRemeshify`, mandatory Stage 6 Cycles Normal/AO/Curvature/ID + linear `ORM` bake, `SkinTokens`/`UniRig` (`colab` burst), and `Kimodo (SOMA)`.
- **Option 3 ON-HOLD Paid APIs (`Hi3D v3.0`, `Meshy 7.5 Pro`, `hy-3d-3.6` TokenHub)**: Remain `"disabled": true` / unconfigured until explicit M0 owner budget & browser ToS approval. TokenHub **`hy-3d-3.6`** (`scripts/hunyuan3d_pipeline.py` via `hunyuan3d_specialist`) grants global commercial rights without EU/UK/SK Community License exclusions. *(The legacy `tools/gamedev-ecosystem/Hunyuan3D-2` submodule was removed due to EU/UK/SK Community License exclusions and remains hard-blocked by default in `scripts/visual_pipeline.py`.)*

### 2.3 Third-Party Notices & Embedded Subcomponent Quarantine

[`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md) maintains the studio-level register for all **22 vendored skills** (including `deep-research` & `gemini-frontend-design` Apache-2.0 notices + 20 external vendored skills), **73 Git submodules** (64 permissive, 9 authoring/QA-only `GPL-3.0`, 0 `Hunyuan3D-2`), external pinned `rust-blender-mcp` (`v0.5.0`) + `pixal3d.cpp`, and **37 machine-enforced `embedded_subcomponent_guards`** quarantining stricter nested files inside permissive entries (`rust-blender-mcp` extension/`bmcp_bridge.dll`, `GarmentCode` Cairo LGPL/SMPL, `opencv` FFmpeg, `newton-blender`, `ppf-contact-solver`, `humanoit-cleanroom`, `partcrafter`, `text-to-cad`, `freecad`, `cadquery`, `mpfb2`, `colmap`, `Anime-Character-AI-Guide` CC-BY-4.0 assets, `NatuPy` `dance.zip`, `any-hair` GPL addon/samples/XPBD, `symplect3d` `.bin`/XPBD, `KTX-Software` `etcdec.cxx` Ericsson ETCSLA, `IRIS` FFmpeg, `JoltPhysics` `Assets/`, `limboai`, `postprocessing`, `godot-ci`, `godot-demo-projects`, `Pixelorama`, `GameFactory-3A`, `agones` MPL-2.0 vendor files, `godotsteam` Valve SDK, `unity-builder` Unity EULA).

Verify template or game compliance anytime:

```bash
python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share
python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --target console --strict-game-notices
```

### 2.4 Security, Privacy, Voice & 2026 Regulatory Baselines

- **Security & Supply Chain** ([`studio/SECURITY.md`](../studio/SECURITY.md)): Zero-trust game client, STRIDE + game abuse-case matrix, `RFC 9562 UUIDv7` append-only double-entry ledger, `NIST 800-63B-4` Passkeys / `RFC 9700` OAuth 2.1 PKCE, `OWASP ASVS v5.0`, `SLSA` Build Level 2/3, `.safetensors`-only weight pinning, and security-hardened vendored skills (zero auto-shell hooks, loopback-only local servers, offline stdlib static scanners).
- **Voice Production** ([`studio/VOICE.md`](../studio/VOICE.md)): ASWG-R001A (`-24 LKFS`, `-1.0/-2.0 dBTP`, `<= -60 dBFS` noise floor, `100–200 ms` room-tone handles), `Audio2Face-3D` / `Rhubarb` / `WhisperX` viseme sync (`ITU-R BT.1359-1` `+45/-125 ms`, `±10%` dubs), SAG-AFTRA `<= 2 hr` strain cap, CA AB 2602 / AB 1836 & TN ELVIS voice-likeness compliance.
- **Regulatory & Storefront Gates** (`scripts/release_compliance_pipeline.py` & `scripts/telemetry_pipeline.py`): Steam Jan 2026 Pre-Generated AI disclosure, EU AI Act Art. 50 (`C2PA`), USCO Part 2 (`human_authorship_ledger.json`), EU CPC 2025 virtual currency rules, GDPR/COPPA/ePrivacy zero-PII telemetry with deletion tombstones, Android `16 KB` ELF `.so` page alignment, and SteamPipe `1 MB` chunk alignment.

---

## 3. Gemini CLI Slash Commands & `studio_curator` Update Governance

### 3.1 Custom Slash Commands (`.gemini/commands/*.toml`)

| Command | Definition File | Owner Role | Purpose |
|---|---|---|---|
| `/orchestrate` | [`.gemini/commands/orchestrate.toml`](../.gemini/commands/orchestrate.toml) | `production_orchestrator` | Default first-call operational orchestrator: triages incoming prompts, delegates and manages all 42 sibling agents across five pods, checks write-glob conflicts, calibrates orchestration prompts via `deep-research`, and validates Default-FAIL JSON handoffs. |
| `/skill-scout` | [`.gemini/commands/skill-scout.toml`](../.gemini/commands/skill-scout.toml) | `studio_curator` | Capability-gap vetting: checks local skill coverage and linked repos (`skills.sh` and `surge.sh` disabled) and quarantine-inspects direct GitHub `owner/repo/skill` candidates via `scripts/skill_scout.py` (`discover`, `inspect`); never vendors without explicit approval. |
| `/studio-updates` | [`.gemini/commands/studio-updates.toml`](../.gemini/commands/studio-updates.toml) | `studio_curator` | Runs deterministic update & freshness audit across agents, skills, model catalog, MCP bridges, CI action pins, and linked repositories (defaults to `--online`, accepts scope `all`, `agents`, `skills`, `repos`, `mcp`, `ci`, or `offline`; never mutates files without explicit approval). |
| `/vork` | [`.gemini/commands/vork.toml`](../.gemini/commands/vork.toml) | `vork_specialist` | Authors, validates, renders, audits, and exports headless GPU 3D, VFX, Slang shader, and motion-graphics scenes via `scripts/vork_pipeline.py` (`doctor`, `scaffold`, `check`, `ask-bounds`, `iterate`, `audit-meta`, `plan-chunks`, `export-glb`, `license-check`). |

All `.gemini/commands/*.toml` files are validated by `scripts/check_repository.py` (`validate_commands_toml`) against invalid TOML, shell-injection patterns (interpolating command arguments inside `!{...}` blocks), leaked workstation paths, and invalid `scripts/*.py` CLI invocations.

### 3.2 `studio_curator` Blast-Radius Update Lanes

Updates identified by `python scripts/studio_curator.py check --online --format markdown` or `briefing --online` are executed in isolated blast-radius lanes enforcing a **`>= 7`-day upstream maturity cooldown** (`0`-day bypass for verified CVEs/security advisories), SPDX license-drift checks, security-hardening preservation, and `skill-creator` eval gates:

- **Lane A (Models & Agents)**: `studio/model_catalog.json`, `.gemini/agents/*.md`, `scripts/model_efficiency.py sync-gemini` / `sync-agents`.
- **Lane B (Vendored Skills & Hardening)**: `.agents/skills/*` upstream refreshes preserving `LICENSE`/`NOTICE.md` and stripping scrapers/hooks/demo media.
- **Lane C (Linked Submodules & Manifests)**: `tools/3d-pipeline/manifest.json`, `tools/gamedev-ecosystem/manifest.json`, `.gitmodules`, `THIRD_PARTY_NOTICES.md`.
- **Lane D (MCP Bridges & CI Pins)**: `.gemini/settings.json` package pins, `.github/workflows/*.yml` 40-char action SHAs, and optional `.gitlab-ci.yml`.

### 3.3 GitHub & GitLab Project Wiki Sync (`scripts/wiki_sync.py`)

The repository `wiki/` folder is the single source of truth; the GitHub or GitLab project wiki (`<project>.wiki.git`) is a rendered mirror.

- **Index**: `python scripts/wiki_sync.py index` rebuilds the generated tables in [`COMMANDS_AND_SKILL_CALLS.md`](COMMANDS_AND_SKILL_CALLS.md) and [`AGENT_CATALOG.md`](AGENT_CATALOG.md); `validate_repository` and `studio-ci.yml` fail on drift via `python scripts/wiki_sync.py index --check`.
- **Preview**: `python scripts/wiki_sync.py build-github --out <dir>` renders `Home.md` and `_Sidebar.md`, while `python scripts/wiki_sync.py build-gitlab --out <dir>` renders `home.md` and `_sidebar.md` with link-rewritten pages locally.
- **Publish manually**: `python scripts/wiki_sync.py publish-github` (or `publish-gitlab`) performs a dry run listing changed pages, and adding `--push` commits and pushes using your Git credentials (`--prune` deletes wiki pages that no longer exist in `wiki/`; without it they are reported as `unmanaged_pages`). For GitHub, initialize the repository's first empty Wiki page once in the web UI so `<project>.wiki.git` exists before pushing.
- **Publish from CI**: the `publish_gitlab_wiki` job (stage `publish`) runs on default-branch pushes that touch `wiki/**` or `scripts/wiki_sync.py`, and manually from web/API pipelines, only when a masked, protected CI/CD variable `WIKI_PUSH_TOKEN` (project access token with `write_repository`) is set. The token is injected through `git config url.<base>.insteadOf` and never passed to the script.
- Direct edits made in the GitHub or GitLab wiki UI are overwritten on the next sync; every published page carries a footer pointing back to its repository source.

---

## 4. Dual CI/CD Pipelines, Studio Benchmark & Code-Comment Policy

### 4.1 CI/CD Workflows Matrix

| Workflow | Platform & Triggers | Jobs & Gates Enforced |
|---|---|---|
| [`.github/workflows/studio-ci.yml`](../.github/workflows/studio-ci.yml) | GitHub Actions (`push` to `main`/`release/**`/`gemini/**`, `pull_request` to `main`/`release/**`) | **1. `validate-python-pipelines`** (`ubuntu-latest` + `windows-latest`, Python 3.12): `check_repository.py`, `model_efficiency.py` (`audit`, `sync-agents --check`, `token-report --max-agent-tokens 800 --max-gemini-md-tokens 1200`), `studio_curator.py check`, `shader_vfx_pipeline.py toolkit-audit`, `release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share`, `studio_benchmark.py --strict`, all Python unittest suites, plus Ubuntu `g++ -std=c++17 -Wall -Wextra -Werror` compile & validation of `custom_telemetry_client.h` via `telemetry_pipeline.py validate`. **2. `validate-edge-worker`** (`ubuntu-latest`, Node 24): `node --check cloudflare_worker.mjs`, `comment_rules.ts --strict .` (whole repo), and all **4 Node test suites**. **3. `validate-why-rationale`** (`pull_request` only, Node 24): `ci_fetch_target_branch.sh` + `comment_rules.ts --diff origin/<base> --why-only`. |
| [`.github/workflows/model-efficiency-check.yml`](../.github/workflows/model-efficiency-check.yml) | GitHub Actions (Weekly Mon `14:00 UTC`, `workflow_dispatch`, PR paths on agents/catalog/wiki) | `model_efficiency.py audit`, `sync-agents --check`, `token-report`, and live `sync-gemini` when `secrets.GEMINI_API_KEY` is configured (non-blocking advisory catalog refresh). |
| [`.github/workflows/studio-curator-check.yml`](../.github/workflows/studio-curator-check.yml) | GitHub Actions (Weekly Mon `14:30 UTC`, `workflow_dispatch` with `scope`, `online`, `fail_on_updates`, `fail_on_stale`) | Runs `studio_curator.py check --format markdown --output curator-report.md` and publishes full report to `GITHUB_STEP_SUMMARY`. |

### 4.2 Studio Benchmark Rubric (`scripts/studio_benchmark.py --strict`)

Measures studio harness integrity and end-to-end executability across **5 dimensions / 36 probes / 100.00 points** (CI requires strict `100/100`, Grade `A+`):

| Dim | Dimension Name | Weight | What It Verifies |
|---|---|---:|---|
| `D1` | Harness & Profile Integrity | `15.0` | Repository governance (`check_repository.py`), frontmatter/skill routing, model catalog & wiki parity. |
| `D2` | Full-Stack 100%-AI Coverage & Anti-Deadlock | `15.0` | Complete role coverage across art/3D/audio/voice/QA/playtesters and Autonomy Mode unblock guarantees. |
| `D3` | Executable Pipeline Functional Probes | `30.0` | Live synthetic fixture probes exercising `rig_pipeline`, `visual_pipeline`, `voice_audio_pipeline`, `shader_vfx_pipeline`, `narrative_l10n_pipeline`, `economy_systems_harness`, `telemetry_pipeline`, `engine_qa_pipeline`, `asset_pipeline`, `hunyuan3d_pipeline`, `release_compliance_pipeline`, `model_efficiency`, and `studio_curator`. |
| `D4` | End-to-End `M0 -> M6` Micro-Slice Chain | `25.0` | Multi-stage synthetic game slice proving handoff continuity from M0 asset/visual provenance through M6 SBOM/ELF/SteamPipe release gating. |
| `D5` | 2026 Compliance, License-Trap & Anti-MAST Rigor | `15.0` | Commercial AI red-list enforcement, `.pkl` weight blocking, HoYoverse/ripped-IP rejection, `CC-BY` console DRM flags, PSE `<= 3 Hz`, and Default-FAIL discipline. |

### 4.3 Anchored-Rationale Comment Policy (`scripts/comment_rules.ts`)

Enforced on code files (TypeScript, JavaScript, Python, C/C++, C#, Rust, GLSL, CSS, Shell; exempts Markdown, JSON, `.gitignore`). Code says *what*; the only prose comment allowed is a one-line `WHY(<kind>):` saying why the obvious alternative is wrong, anchored to something outside the change.

- **Blocked (every mode)**: `no-line-comment`, `no-block-comment`, `no-jsdoc`, `no-docstring`, `no-lint-suppression` (`eslint-disable`, `noqa`, `nolint`, etc.; fix the finding instead), and `no-ticket-comment` (numbered or prose ticket/issue/PR/MR references in code — allowed only in commit/issue/MR templates or `--context commit|issue|mr`).
- **WHY rules**: `no-untyped-why` (kind must be `spec`, `platform`, `perf`, `invariant`, or `compat`), `no-long-why` (`<= 160` chars), `no-excuse-comment` (workaround, for now, simplified, TODO, proper fix, too complex, avoids the full solution, etc.), `no-hedged-why` (seems, probably, might, etc.), `no-unanchored-why` (`spec` names a standard, `platform` an OS/API/engine/device, `perf` a measured number with unit and target, `invariant`/`compat` a backticked code/schema/file anchor), and `no-unresolved-why-anchor` (the anchor must exist outside the comment, via same-file text or `git grep` across the repository).
- **WHY review**: `--staged` and `--diff <ref>` list every added and removed WHY for reviewer falsification (`why_added`/`why_removed` in `--json`); `--diff` raises `no-unjustified-why-removal` unless the range carries one `WHY-Removed: <why the constraint no longer holds>` commit trailer per removed WHY (moved WHY lines do not count as removals).
- **MR/PR CI (`validate_why_rationale` / `validate-why-rationale`)**: Runs `sh scripts/ci_fetch_target_branch.sh <target>` (unshallows the runner's shallow clone with `--filter=blob:none`, so only commit/tree history is downloaded and old blobs are fetched lazily) and then `node scripts/comment_rules.ts --diff origin/<target> --why-only`, which checks only WHY lines the change adds or removes, so legacy comments in touched files do not fail the pipeline.
- **Allowed Exemptions**: Shebangs (`#!`, including after a UTF-8 BOM), type directives (`@ts-expect-error`, `# type: ...`, `# pyright: ...`), narrative signals (`NARRATIVE:`, `SIGNAL:`, `BEAT:`, `CUE:`), generated-file banners (`@generated`, `DO NOT EDIT`), and legal notices (`SPDX-License-Identifier`, `Copyright`).
- **Scope**: Skips vendored skills listed in `THIRD_PARTY_NOTICES.md` §1 (editing them breaks Apache-2.0 §4(b) parity), Unity/tool output folders (`Library`, `Temp`, `Logs`, `obj`, `UserSettings`, `node_modules`, `dist`, `build`), and any file whose first 15 lines carry a generated-code banner (regenerated files lose hand edits). The whole repository passes `node scripts/comment_rules.ts .`.
- **Limits**: The excuse and hedge lists are lexical, so a reworded excuse can still pass; `qa_lead` WHY falsification on `--diff` output is the backstop.
