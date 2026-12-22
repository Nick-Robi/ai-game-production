---
name: mm-terminology
description: Autonomous plain-English game-development terminology translator covering all 12 core craft groups (481 verbatim entries + 143 preserved studio-unique core terms) and 16 Astra production-engineering domains (224 concepts) for cannot-read-code creators. Silently translates everyday gameplay, visual, physics, AI, audio, networking, UI, and production symptoms into exact technical terms, specialist routing, visual decision boards, dev live-tuning panels, and 4-part plain-English owner reports.
license: MIT
metadata:
  author: MonkeyMode contributors (studio-upgraded)
  upstream: https://github.com/AidenKim923/MonkeyMode
  commit: baeef399c3458b7f649ca6ca3064479f9925c598
---

> **Studio Adaptation & Provenance Note:** Vendored and upgraded from `AidenKim923/MonkeyMode` (`baeef399c3458b7f649ca6ca3064479f9925c598`, MIT License; see `LICENSE` and `NOTICE.md`). Removed `disable-model-invocation: true` so non-coders never have to type `/mm-terminology`; stripped `.monkeymode/` stubs, `NO_COMMENT` hook, `setup_project.py`, `mm-agents/*`, and `mm-concept-art`.

# Autonomous Game-Dev Terminology Translator (`mm-terminology`)

## Raw Starting Material
- Start from the user's everyday sensory, gameplay, visual, audio, feel, or production complaint (default `coding_level: cannot-read-code`), immutable core `studio/game_knowledge.tsv` (309 SHA-256-locked labels), `studio/vocabulary/core_gamedev_ext.tsv` (479 deduplicated entries covering all 481 verbatim user terms), `studio/vocabulary/production_engineering.tsv` (224 Astra concepts across 16 domains), `studio/vocabulary/symptom_patterns.json` (symptom triggers and context disambiguation guards), and precompiled `references/vocab_index.json`.
- Never guess vague intent silently or mutate `studio/game_knowledge.tsv`.

## Unprompted Expert Practices
- **Autonomous Pre-Routing Translation**: Decode colloquial symptoms automatically through `python scripts/studio_orchestrator.py translate --prompt "<prompt>" --audience non_coder --format markdown` or `python .agents/skills/mm-terminology/scripts/lookup_term.py --symptom "<phrase>"`.
- **High-Precision Pre-Hint Contract**: Deterministic pre-hooks resolve exact terms, aliases, definitional queries, and high-precision structured symptom/context rules without open-ended word-bag guessing; when a novel metaphor returns no pre-hook hits, read the prompt directly and open only the 1–2 relevant `references/group-*.md` packs on demand.
- **Progressive Disclosure Only**: Open ONLY the 1–2 matched `references/group-*.md` files required for the prompt—never bulk-load all 13 packs into default context.
- **Disambiguation First**: Separate ambiguous words by domain context before routing (`bloom` post-processing vs flower garden, `bvh` physics vs GPU ray tracing, `instancing` MMO sharding vs GPU mesh instancing, `vision` computer vision vs creative game vision, `panning` stereo audio vs camera/shadow panning, `rubber-banding` racing difficulty vs network snap-back).
- **Show, Don't Dump Code**: For `cannot-read-code` owners, explain every term strictly by what the player sees, hears, or feels. Offer localhost visual decision boards (`127.0.0.1:5090` with strict `Host`/`Origin` and path containment) for look-dev/mood/UI comparisons and dev-only (`!SHIPPING`) in-game tuning panels (`Coyote Time`, `Hitstop`, `Camera Damping`, `Bloom`) for feel adjustments.
- **4-Part Plain-English Owner Report**:
  1. **What Changed (In the Game)**: 2–4 player-facing sensory bullets.
  2. **Terms Used (Mini-Glossary)**: 2–5 exact terms with 1-sentence plain meanings.
  3. **How We Verified It**: Concrete test, screenshot, build, or replay proof (explicitly mark anything unchecked as **Not yet verified**).
  4. **What's Next / Your Choice**: 2–3 clear player-facing options (1 marked **Recommended**), pausing before destructive edits, commits, pushes, or spend.

## Progressive-Disclosure Reference Index (13 Synced Packs)

| Group | Reference File | Coverage | Primary Roles |
|---|---|---|---|
| **G01** | `references/group-01-lighting-gi.md` | Lighting & Global Illumination | `environment_artist`, `technical_artist`, `art_director` |
| **G02** | `references/group-02-rendering-pipeline.md` | Rendering Pipeline & Graphics Architecture | `technical_artist`, `game_programmer`, `environment_artist` |
| **G03** | `references/group-03-shaders-materials.md` | Shaders, Materials & Textures | `technical_artist`, `environment_artist`, `character_artist` |
| **G04** | `references/group-04-postprocessing-optics.md` | Post-Processing, Color & Camera Optics | `technical_artist`, `art_director`, `cinematics_trailer_director` |
| **G05** | `references/group-05-3d-art-animation.md` | 3D Modeling, Art Styles & Animation | `character_artist`, `technical_animator`, `gameplay_animator`, `2d_art_animation_specialist` |
| **G06** | `references/group-06-game-feel-camera.md` | Game Feel ("Juice"), Controls & Camera | `systems_designer`, `game_programmer`, `vfx_artist` |
| **G07** | `references/group-07-physics-collision.md` | Physics, Collision & Simulation | `game_programmer`, `engine_harness_engineer`, `technical_animator` |
| **G08** | `references/group-08-ai-navigation.md` | Game AI & Navigation | `gameplay_ai_pcg_engineer`, `systems_designer`, `level_designer` |
| **G09** | `references/group-09-engine-architecture.md` | Engine Architecture, Patterns & Performance | `game_programmer`, `engine_harness_engineer`, `release_engineer` |
| **G10** | `references/group-10-multiplayer-backend.md` | Multiplayer, Netcode & Backend | `netcode_backend_engineer`, `account_engineer`, `security_engineer`, `telemetry_analyst` |
| **G11** | `references/group-11-audio-sound.md` | Audio & Sound Design | `audio_director`, `voice_director` |
| **G12** | `references/group-12-ui-design-production.md` | UI/UX, Game Design & Production | `ui_designer`, `ux_researcher`, `systems_designer`, `level_designer`, `economy_designer`, `game_director`, `localization_lead` |
| **G13** | `references/group-13-production-engineering.md` | Production Engineering (Astra 16 Domains) | `production_orchestrator`, `studio_curator`, `engine_harness_engineer`, `ai_pipeline_artist`, `autonomous_qa_engineer`, `policy_analyst`, `qa_lead` |

## Fast Query CLI

```bash
python .agents/skills/mm-terminology/scripts/lookup_term.py --symptom "My fast bullets pass through thin walls"
python .agents/skills/mm-terminology/scripts/lookup_term.py --group 7
python .agents/skills/mm-terminology/scripts/lookup_term.py --role gameplay_ai_pcg_engineer
python scripts/studio_orchestrator.py translate --prompt "enemies all attack at once" --audience non_coder --format markdown
```

## Verify
- **External Ground-Truth Oracles**: `python scripts/sync_terminology.py --check` (zero drift between TSV packs, 13 reference files, and `vocab_index.json`), `python -m unittest scripts/test_game_knowledge.py scripts/test_player_language.py scripts/test_vocab_translator.py -v`, `python scripts/check_repository.py`, and `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share`.
- Independent review by `qa_lead` and `policy_analyst` (preserving MIT `LICENSE`, `NOTICE.md`, and `THIRD_PARTY_NOTICES.md`).
