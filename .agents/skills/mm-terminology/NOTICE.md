# Upstream Attribution & License Notice

- **Skill:** `mm-terminology`
- **Upstream Repository:** https://github.com/AidenKim923/MonkeyMode
- **Upstream Subpath:** `plugins/mm-core/skills/mm-terminology`
- **Pinned Commit:** `baeef399c3458b7f649ca6ca3064479f9925c598`
- **License:** MIT (see `LICENSE`)
- **Studio Adaptation:** Vendored from `AidenKim923/MonkeyMode` (`baeef399c3458b7f649ca6ca3064479f9925c598`, MIT). Removed `disable-model-invocation: true` for autonomous non-coder symptom decoding; replaced dead `.monkeymode/` config stubs with studio `PRODUCTION.md`, `studio/ROSTER.md`, `studio/game_knowledge.tsv`, and `studio/vocabulary/*` packs; added 13 deterministically synced progressive-disclosure reference packs (`references/group-01-lighting-gi.md` through `references/group-13-production-engineering.md`), precompiled `references/vocab_index.json`, and stdlib lookup helper `scripts/lookup_term.py`. Explicitly excluded MonkeyMode's `NO_COMMENT` guardrail hook, `setup_project.py`, `mm-agents/*`, and `mm-concept-art`.
