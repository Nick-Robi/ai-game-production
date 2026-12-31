# Game Production Plan

> **Template instructions:** Fill in the project-specific sections below during Discovery (`M0`) before opening prototype or production work.

**The first playable should answer one question.** After experiencing the core 30-second loop, does the player want to come back and play again tomorrow?

## What Done Means

Done is defined once, in [studio/done_contract.json](studio/done_contract.json), and graded by `python scripts/done_contract.py evaluate`. Every node (product → milestone → card → task) uses the same formula: each criterion scores `0–10` from evidence (a `grading_rubric.py` final score, a graded Default-FAIL handoff `PASS`, or a pass/fail artifact/oracle gate); `done_score = min(every criterion)`. **A node is `DONE` if and only if `done_score >= 9.0`**, with no per-node thresholds or optional criteria, and every leaf needs at least one grade, so pass/fail gates alone never make a node done. Grades are agent-specific: `author_role` is the node's owner, and only `production_orchestrator`, `qa_lead`, or a grading subagent one of them spawned (`grader_spawned_by`) may grade it, never the owner itself; only `production_orchestrator` may write `studio/done_contract.json`, `game/evidence/**/*.grade.json`, and deliverables. When a node is DONE, `deliver --by <grader>` writes `game/evidence/deliverables/<id>.deliverable.json` listing every file produced for the goal (evidence files, their artifact lists, and commits with a `Done-Node: <id>` trailer) and latches DONE so it never goes stale; the owner then runs `review --accept` (ready for CI) or `review --reject --note` (reopens it). Editing a node's definition also reopens it, and the product only reaches DONE after the owner runs `approve --confirm-owner`. `progress_score` (weighted mean) shows how far along a node is but never decides done. The table below is generated (`python scripts/done_contract.py sync-docs`); edit the JSON, not this block.

<!-- done-contract:begin view=product -->
**Finished product:** The M0-locked game is live on every locked target platform from signed, reproducible release candidates; the 30-second core loop makes players want to return tomorrow (RITE/playtest evidence); 0 open S0/S1 bugs; canary rollout reached 100% with >= 99.5% crash-free sessions; every compliance, provenance and owner sign-off is recorded; and every milestone below is DONE.

| Node | What done means | Owner → reviewer |
|---|---|---|
| `M0` | Autonomy Mode, Creative Seed, engine/tick, Design Razor, 3Cs/loop contract, pinned visual reference frame and compliance baseline are locked in PRODUCTION.md, with one writer and one reviewer per contract and the owner's confirmation recorded. | `game_director` → `owner` |
| `M1-M2` | A greybox Metric Gym with the fixed-tick core loop builds from a pinned SHA on every target, passes headless harness and bot tests, saves and reloads atomically, and meets the frame budgets on physical devices. | `game_director` → `qa_lead` |
| `M3` | One ship-quality end-to-end session plays and resumes cleanly on all targets, with PSE, loudness, +40% pseudo-l10n, RITE/FTUE evidence and measured unit production costs attached. | `game_director` → `qa_lead` |
| `M4` | The owner has signed release scope, device floor, budget, markets, pricing boundaries, a dependency-ordered calendar and the cut order sized from measured M3 unit costs. | `game_director` → `owner` |
| `M5` | The build is feature-complete with 100% content and NavMesh reachability, 0 active S0/S1 bugs at Zero-Bug Bounce, and a v1->vN save migration verified by independent QA. | `game_director` → `qa_lead` |
| `M6` | Signed hermetic release candidates from a pinned SHA pass pre-cert, release_compliance_pipeline.py, accessibility and security audits, with backup-restore, Kill Switch and rollback drills rehearsed and counsel/IARC/owner sign-offs recorded. | `game_director` → `owner` |
| `M7` | Staged canary rollout reached 100% with >= 99.5% crash-free sessions, guardrails can halt it automatically, an N->N-1 save-compatible rollback was executed, and a verified first patch shipped. | `game_director` → `owner` |
<!-- done-contract:end -->

## Project vision

- **Title / working codename:** `<TBD>`
- **Studio Autonomy & AI-Provenance Mode:** `<TBD — select one: ai_first_autonomous | hybrid_ai | human_only (see GEMINI.md)>`
- **Owner Creative Seed / Writing Brief:** `<TBD — under ai_first_autonomous, a concise 3–5 sentence world/tone/premise seed authorizes autonomous narrative_designer & voice_director production; under human_only/hybrid_ai, attach explicit writing brief>`
- **Genre, 30-second loop & experience model (`MDA + DDE`):** `<TBD — target player Experience/Aesthetics, emergent Dynamics, and atomic 3Cs Mechanics>`
- **Design Razor:** `<TBD — single binary question that cuts off-pillar scope creep immediately>`
- **Market positioning & comparable cohort:** `<TBD — analyzed with publishing_strategist; owner approves target markets, pricing, and public rollout>`
- **Visual direction & pinned reference frame:** `<TBD — authored by art_director at M0; specify OKLCH/sRGB [30–240] palette, 3-tier grayscale value matrix, shading/outline rules, texel density, and OCIO v2 grading LUT>`
- **Engine, fixed-tick rate & primary language:** `<TBD — decided during Discovery with game_programmer, engine_harness_engineer, technical_artist, and release_engineer (Godot 4.7+, Unity 6, Unreal Engine 5, Web [Three.js / TypeScript / Vite / WebGL2 / WebGPU], or Custom/Self-Made Engine [C++/Rust/Zig/SDL3]; Blender 5.2+ 3D/rigging DCC; 60/120 Hz fixed simulation)>`
- **AI Compute & Vendor Profile:** `<TBD — e.g., Mainlined Option 1: Local RTX 5080 (16 GB sm_120, CUDA 12.8+) FP8/GGUF stack + approved Google AI Studio calls (gemini-nano-banana-2.1 Stage 0/1) + optional colab CLI Linux GPU jobs + MIT pixal3d.cpp (--webp off) + MIT SkinTokens / NVIDIA Kimodo SOMA + Apache-2.0 rust-blender-mcp; [ ] Option 3 ON-HOLD paid opt-in (M0 budget + ToS required: Hi3D v3.0, Meshy 7.5 Pro, hy-3d-3.6 TokenHub); ElevenLabs v3/v4, Recraft V3/V4 SVG, PixelLab, Blockade Labs; free-tier tripo-free for greybox/prototype stand-ins only; zero red-listed NC/geo-restricted models>`
- **Target audience, rating & accessibility baseline:** `<TBD — target IARC/ESRB/PEGI tier, Microsoft XAGs, WCAG 2.2 AA, EU EAA, and ITU-R BT.1702 <= 3 Hz PSE safety>`

## Player experience

Under `ai_first_autonomous`, `narrative_designer` and `voice_director` execute full interactive scripts, barks, and commercially licensed synthetic VO (`status: "approved_synthetic"`) within the Owner Creative Seed above; under `hybrid_ai` or `human_only`, narrative, store lore, and human VO await an explicit owner writing brief ([Voice production workflow](studio/VOICE.md)).

| Design pillar | What the player controls | Evidence to bring to review |
|---|---|---|
| `<Pillar 1: Core verb & 3Cs feel>` | `<Character, Camera, Controls, ms wind-up/hitstop/recovery/cancel envelopes, coyote/buffer windows>` | `<Metric Gym replay & deterministic fixed-tick test proving the 30-second loop reads and feels right>` |
| `<Pillar 2: Spatial world & persistence>` | `<Spatial navigation, sightlines, encounter choices, and what persists across saves or sessions>` | `<Playable greybox traversal + atomic fsync save/reload or 3-choice cloud-conflict trace>` |
| `<Pillar 3: Progression & mastery>` | `<How players earn, unlock, customize, or master orthogonal systemic interactions>` | `<Analytical Markov/Monte Carlo economy walkthrough (scripts/economy_systems_harness.py) showing balanced earnable paths>` |
| `<Pillar 4: Accessibility & global reach>` | `<10-ft/2-ft/1-ft input parity, XAG Assist Modes, HDR/SDR contrast, audio/PSE safety, i18n>` | `<Multi-input parity pass, +40% pseudo-locale/RTL/CJK check (scripts/narrative_l10n_pipeline.py), PSE scan (scripts/shader_vfx_pipeline.py), and RITE notes>` |

## Economy and progression

Define currencies, faucets/sinks, earn curves, and any store or randomized reward rules here before implementation. Keep prototype economies on earned/synthetic currencies backed by deterministic simulations (`Net Faucet/Sink 0.95–1.05`, progressive sinks against mudflation, strict soft/hard currency isolation, verified via `scripts/economy_systems_harness.py`). Treat paid monetization, offers, launch territories, and target age as owner product decisions reconciled with **EU CPC (2025) Virtual Currency Principles** (unambiguous real-money price equivalents, zero forced leftover currency), pre-purchase consolidated/base odds disclosures, and storefront rules ([Apple App Review Guidelines](https://developer.apple.com/app-store/review/guidelines/) · [Google Play Payments policy](https://support.google.com/googleplay/android-developer/answer/9858738)).

| Resource / currency | Faucets (earned through) | Sinks (spent on) | Review question |
|---|---|---|---|
| `<Primary earned currency>` | `<Core gameplay loop>` | `<Core progression / proportional sinks>` | `<Does T(n) = C(n)/I(n) scale smoothly without pinch-point walls or mudflation?>` |
| `<Secondary / prestige resource>` | `<Mastery milestones / challenges>` | `<Cosmetics / horizontal unlocks>` | `<Are earn paths transparent, isolated, and verified by analytical Markov + seeded Monte Carlo parity?>` |

## Target platforms & technical budgets

Develop a single headless simulation, content catalogue, and versioned save format under `game/`. Platform adapters handle input (`SDL 3.2` / `Steam Input` / `CommonUI`), rendering quality tiers, PSO precaching, suspend/Quick Resume, safe storage, build signing, and store services. Ship the same content fixture through all active target build paths from the first technical prototype.

| Target | Interaction and hardware to exercise | Frame / memory / thermal budget | Required slice evidence |
|---|---|---|---|
| `<Target 1 — e.g., Windows / Steam Deck>` | `<Mouse, keyboard, gamepad + 1280×800 handheld legibility>` | `<60/120 fps · P95 <= 16.67/8.33 ms · 0 PSO hitches > 33.3 ms>` | `<Clean install, live glyph switch, save/reload, PresentMon 1%/0.1% low trace>` |
| `<Target 2 — e.g., Console / macOS>` | `<Controller disconnect auto-pause, suspend/Quick Resume, HDR/SDR>` | `<60 fps · P95 <= 16.67 ms (or 40 fps @ 120 Hz VRR <= 25.0 ms)>` | `<Suspend/resume, profile switch, save/reload, PIX/RGP/Metal frame trace>` |
| `<Target 3 — e.g., iOS / Mobile>` | `<1-ft thumb-zone touch with safe areas, call/OS interruption>` | `<30–60 fps · P95 <= 33.33 ms · sustained skin-temp ceiling>` | `<Interruption recovery, PrivacyInfo.xcprivacy, 15-min thermal & frame trace>` |
| `<Target 4 — e.g., Android / Web>` | `<Low-tier TBDR GPU (ASTC 6x6), Android 16 KB ELF page alignment>` | `<30–60 fps · P95 <= 33.33 ms · Vitals < 1.09% crash / < 0.47% ANR>` | `<Low-tier shader fallback, lifecycle recovery, 16 KB ELF check, Perfetto frame trace>` |

## Risk register & cut order

Record top technical, gameplay, AI-pipeline, compliance, and throughput risks during Discovery (`M0`) and lock a pre-approved **cut order** at Greenlight (`M4`) from measured `M3` unit costs so schedule pressure trims secondary scope rather than core feel or ship quality.

| Risk / assumption | Owner | Mitigation / spike | Cut-order priority (cut first → protect last) |
|---|---|---|---|
| `<Risk 1 — e.g., min-spec GPU frame & PSO hitch budget>` | `technical_artist` | `<PSO precache + HLOD benchmark on physical min-spec hardware at M1/M2>` | `1. Extra biomes/modes/cosmetics → 2. Roster breadth → 3. Core 3Cs, 30s loop, frame pacing & accessibility (never cut)` |
| `<Risk 2 — AI asset style drift & copyrightability/disclosure compliance>` | `ai_pipeline_artist` / `policy_analyst` | `<Lock M0 style LoRA/IP-Adapter + visual_pipeline.py + human_authorship_ledger.json + Steam Jan 2026 / EU AI Act Art. 50 gate>` | `1. Secondary prop variety → 2. Optional alternate skins → 3. Hero silhouette consistency & clean-license provenance (never cut)` |

## Per-project manual tooling & license gates (check at `M0`)

> **Do not overlook when starting a game from this template:** No commercial licenses, proprietary SDKs, or gated model weights are pre-acquired in this repository — acquire them **per project** only for the tools this project actually enables. Full instructions live in [studio/DEVOPS.md](studio/DEVOPS.md) and `tools/gamedev-ecosystem/manifest.json` (`manual_setup_and_license_actions`).

- [ ] **Submodules (`tools/*`):** Initialize shallow authoring/ecosystem submodules (`$env:GIT_LFS_SKIP_SMUDGE='1'; git -c core.longpaths=true submodule update --init --checkout --depth 1`).
- [ ] **Option 1 AI authoring.** Install `@el4cteo/rust-blender-mcp@0.6.0` in an isolated authoring environment. Put its executable first on `PATH`, run `rust-blender-mcp install` and `rust-blender-mcp doctor`, then launch `rust-blender-mcp --exec guarded`. Keep `pixal3d.cpp` SV (`TRELLIS.2-4B`) and MV (`Pixal3D`) weights in separate GGUF folders. Use `--webp off` and respect the Meta `DINOv3 §1(b)(v)` firearms/military bar. For approved AI Studio calls use only the dedicated project's restricted `GEMINI_API_KEY`. Stop if unavailable. Never switch credentials, use Vertex AI or change billing. Verify `colab` CLI (`colab-operator`) separately for Linux CUDA jobs.
- [ ] **Option 3 ON-HOLD Paid 3D APIs (Only if M0 Owner Budget + Browser ToS Approved):**
  - **Hi3D v3.0** (`hi3d-v3.0`, `.agents/plugins/hi3d-mcp`) & **Meshy 7.5 Pro** (`meshy-7.5`, `.agents/plugins/meshy-mcp`): Remain `"disabled": true` until owner verifies `hi3d.ai/terms` §4.3 / `meshy.ai/terms-of-use` paid commercial ownership and sets local API env vars.
  - **Hunyuan3D 3.6 (`hy-3d-3.6` TokenHub API via `hunyuan3d_specialist`):** Accept Tencent Cloud International ToS + HY 3D Global commercial ToS & DPSA, verify the approved project budget, export `TENCENT_TOKENHUB_API_KEY`, and run `python scripts/hunyuan3d_pipeline.py preflight --model hy-3d-3.6`. *(Legacy regionally restricted `Hunyuan3D-2` local submodule was removed.)*
- [ ] **Unreal MCP.** For UE 5.8 or 5.9 under Epic's EULA, opt into `.agents/plugins/unreal-mcp`. Enable `ModelContextProtocol`, `Editor Toolset` and the required domain toolsets. Restart the editor and run `ModelContextProtocol.StartServer` on loopback only. For the UE 5.5–5.7 fallback install the MIT EngineWire plugin and set `UE_PROJECT_PATH`.
- [ ] **GodotSteam (only if targeting Godot + Steam):** Download Valve's proprietary Steamworks SDK manually from the Steamworks Partner Portal for this project (never commit SDK redistributables to a public repo).
- [ ] **Unity CI & AltTester (only if targeting Unity):** Configure per-project `UNITY_LICENSE` CI secrets for `unity-builder` v6.0.1. Pin the action commit and `containerRegistryImageVersion` or `customImage`. If using `GPL-3.0` AltTester Lite, guard strictly behind `#if ALT_TESTER && DEVELOPMENT_BUILD` and strip from Release builds (or purchase AltTester Pro per project).
- [ ] **Web / Playwright & Blender QuadWild (if used):** Run `npx playwright@1.67.0-alpha-2026-12-17 install chromium` for `@playwright/mcp@0.0.88`. Install platform `QRemeshify` QuadWild release binaries if using local Blender quad remeshing.
- [ ] **Mobile Targets (`iOS` / `Android` — only if targeting mobile via `python scripts/game_bootstrap.py init-game --mobile`):** Install local/CI Android SDK (`JDK 17`, API `36+`, NDK `r28+`, `adb`, `apksigner`, `bundletool`, `apkanalyzer`, `llvm-readelf`, `gradle`; release keystores in CI secrets only), macOS Xcode `26+` (`xcodebuild`, `xcrun`, Fastlane `match`/`gym`/`pilot`/`supply`, Apple Developer account/provisioning), and optional `cap` / `maestro` as needed, then verify with `python scripts/mobile_release_pipeline.py doctor`. Before shipping, provision App Store Connect & Google Play Console accounts (sandbox IAP/restore), run `15–30 min` physical min-spec thermal/frame soaks (`python scripts/mobile_release_pipeline.py audit-mobile-soak`), and confirm engine mobile hotfix deltas (`Godot 4.7`, `UE 5.8`, `Capacitor 8` plugins) and regional store fee tiers (EU DMA / Japan MSCA) at `M0`/`M6`.

## From prototype to release (`M0 -> M7`)

| Milestone | Parallel work | Evidence that closes the milestone |
|---|---|---|
| `M0` Discovery | Define pitch, Autonomy Mode & Creative Seed, MDA+DDE pillars, Design Razor, market comps (`publishing_strategist`), pinned visual reference frame (`art_director`), core contracts, device inventory, compliance matrix (`policy_analyst`), and GUR questions. | `game_director` assigns one writer and one reviewer per contract. `qa_lead` can run paper acceptance scenarios. Missing devices, skills, or licences have an explicit plan. |
| `M1/M2` Technical prototype & Metric Gym | Build greybox **Metric Gym** (`level_designer`, `systems_designer`, `technical_animator`, `gameplay_animator`), fixed-tick core loop, headless engine harness (`engine_harness_engineer`), AI/PCG baseline (`gameplay_ai_pcg_engineer`), input/lifecycle adapters, atomic `fsync` save/reload, PSO/shader baseline, `i18n` MF2 hooks, and PII-free telemetry schema (`telemetry_analyst`). | `qa_lead` & `autonomous_qa_engineer` verify 3Cs, Metric Gym traversal, input parity, and save/reload across targets. `release_engineer` attaches physical device frame-time traces. Engine and hardware floor are locked. |
| `M3` Vertical slice ("Publishable First Playable") | Complete one ship-quality end-to-end session (AI/artist environment, character/2D, rig/anim, VFX, UI "boring 10%", ASWG audio/VO, progression, `+40%` pseudo-l10n, RITE + FTUE funnel telemetry). | A player finishes a full loop and resumes cleanly across all targets. RITE notes, `shader_vfx_pipeline.py` PSE (`<= 3 Hz`) pass, `voice_audio_pipeline.py` loudness trace, `engine_qa_pipeline.py` frame-diff, and **measured unit production costs** accompany the build. |
| `M4` Production greenlight | Size art, 2D/3D AI pipeline, animation, level, VFX, audio/VO, narrative, l10n, QA, netcode/backend, and publishing budgets from `M3` unit-cost throughput (`Unit Cost × Count + 20% Contingency`). Lock cut order. | Owner approves release scope, device floor, budget, markets, pricing/monetization boundaries, calendar with DAG dependencies, and signed cut order. |
| `M5` Full production, concentric alpha & ZBB | Scale content in concentric batches. Build `UUIDv7` double-entry ledger, Markov/Monte Carlo economy audit, spatial heatmaps, `8–24h` autonomous soak bots, and hit Alpha **Zero-Bug Bounce (ZBB)**. | Feature-complete build; `100%` content & NavMesh reachability pass automated checks; `0` active `S0/S1` bugs at ZBB; `v1->vN` save migration passes independent QA. |
| `M6` Beta, pre-cert (`T-4w`) & release candidate | Content lock, String Freeze, MQM LQA, XAG/WCAG 2.2/EAA pass, STRIDE/ASVS v5.0 audit, `release_compliance_pipeline.py` (SPDX 3.0 SBOM + Steam Jan 2026 AI + EU AI Act Art. 50 + USCO ledger + `16 KB` ELF), `2x` capsules/trailer (`cinematics_trailer_director`), `T-4w` TRC/XR/Lotcheck/Deck fault injection, and rollback drills. | Signed hermetic RCs (`SteamPipe 1 MB` / `16 KB` ELF aligned) from pinned SHA, `S0/S1` closed, backup restore + tombstone & Kill Switch drills rehearsed, counsel/IARC and owner sign-offs recorded. |
| `M7` Launch & guarded LiveOps | Execute staged canary rollout (`1% → 5% → 25% → 50% → 100%`). Monitor circuit-breaker guardrails (`>= 99.5%` crash-free, Vitals, `SRM`, sink/faucet `0.95–1.05`, cohorts), run `CUPED`/`mSPRT` tests, and ship first patch. | `release_engineer` can halt rollout automatically, flip server Kill Switches without data loss, execute an `N -> N-1` save-compatible rollback, and ship a verified update. |
