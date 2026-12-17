# Director's workboard

**Current milestone:** `M0` Template ready — awaiting project brief & Autonomy Mode selection in [PRODUCTION.md](../PRODUCTION.md). [Roster](ROSTER.md) · [Production plan](../PRODUCTION.md)

## What Done Means

A card is done only when its node in [done_contract.json](done_contract.json) evaluates `DONE` at `>= 9.0` (`python scripts/done_contract.py evaluate --node <ID>`), graded by `qa_lead`/`production_orchestrator` (or their grading subagent), and is then delivered to the owner (`deliver --node <ID> --by <grader>`); its grade rolls up into its milestone and then the product with the same formula. Split work with `python scripts/done_contract.py add-task --parent <ID>` so every subtask carries its own What Done Means, and pass `--done-node <ID>` to `studio_orchestrator.py build-brief`. Generated card contracts:

<!-- done-contract:begin view=cards -->
| Card | Parent | What done means | Evidence |
|---|---|---|---|
| `D1` | `M0` | The 30-second core loop, 3Cs and Metric Gym specs, HUD/input flow contracts, and Stage 0 reference-polished M0 visual frame passing visual_pipeline.py audit-palette and audit-reference are written, replayable by QA, and graded independently. | `game/evidence/cards/D1.handoff.json`, `game/evidence/cards/D1.grade.json` |
| `D2` | `M0` | Engine and tick rate are chosen with headless harness parity, CI DAGs, a PII-free telemetry schema and frame budgets measured against the target hardware inventory. | `game/evidence/cards/D2.handoff.json`, `game/evidence/cards/D2.grade.json` |
| `D3` | `M0` | Faucet/sink math passes economy_systems_harness.py, the ledger and save schema reload deterministically, and the compliance matrix and market comps are approved. | `game/evidence/cards/D3.handoff.json`, `game/evidence/cards/D3.grade.json` |
| `P1` | `M1-M2` | The shared Metric Gym and fixed-tick loop export to every target with a headless harness, green CI, i18n hooks and autonomous smoke bots. | `game/evidence/cards/P1.handoff.json`, `game/evidence/cards/P1.grade.json` |
| `P2` | `M1-M2` | Visual, rig, VFX, UI and audio/VO pipelines produce assets that pass visual_pipeline.py (audit-reference/audit-image/verify), blender-asset-qa + grading_rubric.py audit-qa-json, rig_pipeline.py, asset_pipeline.py legal-brief, shader_vfx_pipeline.py and voice_audio_pipeline.py on the greybox. | `game/evidence/cards/P2.handoff.json`, `game/evidence/cards/P2.grade.json` |
| `V1` | `M3` | A complete end-to-end play session with save/reload, RITE and FTUE telemetry, +40% pseudo-l10n and trailer capture runs on all targets with measured unit costs. | `game/evidence/cards/V1.handoff.json`, `game/evidence/cards/V1.grade.json` |
<!-- done-contract:end -->

## Discovery wave (`M0`)

Under `ai_first_autonomous`, narrative & voice production unlock immediately from the owner's `M0` Creative Seed; under `hybrid_ai`/`human_only`, game writing awaits an explicit owner brief. Technical prep always uses neutral IDs. Specialists deliver code, data, assets, tests, or concise chat findings; `game_director` updates this board only for durable cross-session state.

| ID / state | Owner and partners | Inputs and deliverable | Independent acceptance |
|---|---|---|---|
| `<D1 · Core loop, 3Cs, UI & reference frame>` | `<systems_designer / level_designer / art_director / ai_pipeline_artist / ui_designer / ux_researcher / technical_artist>` | `<Define 30s core loop, 3Cs & Metric Gym specs, HUD/W3C 2025.10 token & input flow contracts, and pinned M0 visual reference frame + AI style LoRA/palette lock>` | `<qa_lead & autonomous_qa_engineer replay core loop, Metric Gym & input parity fixture>` |
| `<D2 · Engine, harness, CI, telemetry & target hardware>` | `<game_programmer / engine_harness_engineer / release_engineer / ci_expert / technical_artist / telemetry_analyst>` | `<Evaluate engine/tick rate (Godot 4.7.2 / Unity 6 / UE5 / Web [Three.js/TypeScript/Vite/WebGL2/WebGPU] / Custom [C++/Rust/Zig/SDL3] parity), headless harness (verify-godot/verify-unity/verify-unreal/verify-web/verify-custom), game-data-architecture schemas, GitHub Actions & GitLab CI DAGs, PII-free telemetry schema, and PSO/frame budgets against target hardware inventory>` | `<Owner confirms engine, Autonomy Mode, and target hardware floor>` |
| `<D3 · Economy, netcode/persistence, policy & market comps>` | `<economy_designer / account_engineer / netcode_backend_engineer / security_engineer / policy_analyst / publishing_strategist>` | `<Define faucet/sink math (economy_systems_harness.py), UUIDv7 ledger & save/netcode schema, GDPR/COPPA/CPC/Steam-Jan-2026-AI/EU-AI-Act compliance matrix, and comparable market sizing>` | `<qa_lead verifies deterministic math & save/reload; owner approves commercial/legal scope>` |

### Hardware inventory

| Device | Planned role | Observed / open details |
|---|---|---|
| `Windows 11 Home 10.0.26300 (64-bit) · AMD Ryzen 9 7900X3D (12C/24T) · 64 GB RAM · NVIDIA GeForce RTX 5080 (16 GB Blackwell sm_120, CUDA 12.8+, Driver 621.14)` | Primary checkout, local RTX 5080 AI generation (FP8/GGUF ComfyUI, TRELLIS.2, BiRefNet, Material Maker CLI (MIT)/MatFuse, UniRig, IndexTTS2/Qwen3-TTS/CosyVoice/Chatterbox/Dia/Kokoro, ACE-Step 1.5), DCC/rigging/asset pipeline, high-tier desktop profiling & hermetic builds | Verified toolchains: `Python 3.12`, `Node v24.22.3`, `Blender 5.2.3 LTS (e13b728c6880)`, `Godot 4.7.2-stable (ed1daf0bf)`, `Unity 6000.3.29f1` *(UE5 Editor not installed on primary workstation; UE5 parity configs and CI validation maintained cleanly)*. D3D12 compute skinning (`300k` crowd verts): `4-bone LBS 7.26 µs`, `8-bone LBS 10.75 µs`, `DQS 6.08 µs`; `ML Deformer` (`30k` hero verts): `NMM 6.08 µs` GPU + `36.4 µs` CPU MLP, `NNM (234 MB) 9.95 µs` GPU. |
| `AMD Radeon(TM) Graphics (0x1002:0x164E · RDNA 2 UMA, 485.8 MB dedicated / 48.2 GB shared, Driver 32.0.21043.5001)` | On-box low-tier UMA / RDNA 2 handheld-proxy GPU compute & bandwidth floor | Verified D3D12 compute skinning (`300k` crowd verts): `4-bone LBS 337.7 µs`, `8-bone LBS 511.4 µs (+51.4%)`, `DQS 274.0 µs`; `ML Deformer` (`30k` hero verts): `NMM 309.9 µs` (`LOD0` hero-only), `NNM (234 MB) 737.6 µs median / 886.5 µs P95` (**blocked** on UMA/handheld tiers). Physical mobile TBDR / console devkits remain open until project `M0` target lock. |

## Prototype and slice queue (`M1 -> M3`)

| ID / state | Owner & dependency | Deliverable & reopening condition |
|---|---|---|
| `<P1 · Engine bootstrap, Metric Gym, Harness, CI & smoke>` | `game_programmer`, `engine_harness_engineer`, `level_designer`, `gameplay_ai_pcg_engineer`, `release_engineer` & `ci_expert` | `<Shared Metric Gym & fixed-tick loop exported across all target platforms with headless harness, GitHub Actions/GitLab CI, i18n hooks & autonomous smoke bots>` |
| `<P2 · Art, 2D/3D AI, rig, anim, VFX, UI token & audio/VO pipeline>` | `art_director`, `ai_pipeline_artist`, `2d_art_animation_specialist`, `technical_artist`, `character_artist`, `technical_animator`, `gameplay_animator`, `environment_artist`, `vfx_artist`, `ui_designer`, `audio_director` & `voice_director` | `<Shaders/PSO precache, AI/artist visual & 2D/3D assets, rigged/animated 3Cs, greybox-locked art pass, PSE-safe VFX, SDR/HDR HUD & ASWG audio/VO verified via visual_pipeline.py, rig_pipeline.py, shader_vfx_pipeline.py & voice_audio_pipeline.py>` |
| `<V1 · Vertical slice ("Publishable First Playable")>` | `game_director` | `<Complete end-to-end play session with RITE + FTUE telemetry, save/reload, +40% pseudo-l10n, "boring 10%", trailer capture (cinematics_trailer_director) & measured unit costs on all targets>` |

### Milestone gates (`M0 -> M7`)

| Gate | Required evidence | Consequence |
|---|---|---|
| `M0 -> M1` | Autonomy Mode, Engine/tick choice, repo checks, Design Razor, 3Cs/loop contract, compliance baseline, and `art_director` pinned reference frame | Hold `P1` engine bootstrap until owner confirms engine, Autonomy Mode, scope, and hardware floor. |
| `M1/M2` | Target Metric Gym builds from pinned SHA, physical frame traces (`P95 <= 8.33/16.67 ms` desktop/console, `<= 33.33 ms` mobile, `0` PSO hitches `> 33.3 ms`), headless harness & bot tests pass (`engine_qa_pipeline.py`) | Fix 3Cs, framing, shading, simulation, or save parity before `V1` content scaling. |
| `M3 (V1 -> M4 greenlight)` | Ship-quality slice on all targets, multi-input & `shader_vfx_pipeline.py` (`<= 3 Hz`) PSE pass, `voice_audio_pipeline.py` ASWG pass, `narrative_l10n_pipeline.py` `+40%` pass, RITE + FTUE funnel review, measured unit production costs | Locks `M4` release scope (`Unit Cost × Count + 20%`), budget, markets, and signed Cut Order. |
| `M5–M7 (Alpha -> RC -> Launch)` | Alpha ZBB (`0` `S0/S1`), `100%` content/NavMesh coverage, `v1->vN` save migration, `T-4w` TRC/XR/Lotcheck/Deck pre-cert, `release_compliance_pipeline.py` (SPDX 3.0 SBOM + Steam Jan 2026 AI + EU AI Act Art. 50 + `16 KB` ELF), signed RCs, Kill Switch & `N->N-1` rollback drills | Hold live rollout (`1% -> 5% -> 25% -> 100%`) until canary guardrails (`>= 99.5%` crash-free) and rollback drills pass cleanly. |

## Card lifecycle

Transitions (`ready -> active -> review -> accepted`, `returned` with failed case, `held` with missing input) are recorded here by `production_orchestrator` or `game_director` only when durable cross-session state changes. Include: ID/state, owner, write area, input revision, reviewer, typed JSON handoff verdict (Default-FAIL), and replay check.
