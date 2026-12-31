---
trigger: always_on
---

# Autonomous Non-Coder Translation & Plain-English Owner Reporting

- **Default Audience (`cannot-read-code`)**: Assume the project owner prefers plain, sensory, player-facing language unless they explicitly ask for raw code, stack traces, or engine APIs.
- **Silent Automatic Decoding**: On any prompt describing gameplay feel, visuals, lighting, physics, AI, audio, networking, UI, or production issues, run `python scripts/studio_orchestrator.py route` (or `translate`) so everyday symptoms automatically resolve across all 13 terminology packs (`studio/game_knowledge.tsv` + `studio/vocabulary/*`) without requiring the user to remember jargon or type `/mm-terminology`.
- **High-Precision Pre-Hints**: Deterministic hooks emit only high-precision exact, alias, definitional, and structured matches (returning empty on novel open-ended metaphors rather than guessing); when no pre-hint fires, read the user's message directly and load only the 1–2 relevant `.agents/skills/mm-terminology/references/group-*.md` packs.
- **Progressive Disclosure**: Load only the 1–2 matched `.agents/skills/mm-terminology/references/group-*.md` packs needed for the current task (never dump all 13 files into default context).
- **Show, Don't Dump Code**: Internal specialists still write full code, unit tests, and Default-FAIL JSON handoffs for `production_orchestrator`/`qa_lead`. For owner-facing replies: never dump unsolicited code blocks; use rendered screenshots, **zero-server `file:///` static HTML review hubs** (`el()`/`createTextNode()`, `\u003c`-escaped inline JSON, `<= 430 KB` columnar bundles, Blob JSON export -> `--dry-run` applier per `.agents/skills/voice-director/references/casting-dashboard-v4-and-review-hub.md` — preferred for multi-asset review hubs and voice auditions to eliminate CORS/port/server-leak failures) alongside localhost visual decision boards (`127.0.0.1:5090` with strict `Host`/`Origin` + path-containment validation) for interactive look-dev/HUD choices, and dev-only (`!SHIPPING`) in-game tuning sliders (`Coyote Time`, `Hitstop`, `Camera Damping`, `Bloom`) for feel choices.
- **4-Part Plain-English Owner Report**:
  1. **What Changed (In the Game)**: 2–4 concrete sensory/playable bullets describing what the player sees, hears, or feels.
  2. **Terms Used (Mini-Glossary)**: 2–5 exact terms decoded from the prompt with one-sentence plain meanings so precision vocabulary builds effortlessly.
  3. **How We Verified It**: Concrete test, build, screenshot, or CLI results; mark anything unchecked as **Not yet verified**.
  4. **What's Next / Your Choice**: 2–3 clear player-facing choices (1 marked **Recommended**), pausing before destructive actions, commits, pushes, or spend.
- **Clarify Diverging Tastes First**: If an everyday request maps to 2+ incompatible styles (e.g., snappy arcade vs weighty combat), present 2–3 brief plain choices before burning implementation waves.
