---
name: web-design-guidelines
description: Review UI code for Vercel Web Interface Guidelines compliance covering accessibility, focus states, forms, animation, typography, content handling, touch, safe areas, dark mode, i18n, and anti-patterns.
license: MIT
metadata:
  author: Vercel Labs
  upstream: https://github.com/vercel-labs/agent-skills
  guidelines_upstream: https://github.com/vercel-labs/web-interface-guidelines
---

# Web Design Guidelines

Offline-pinned snapshot of Vercel Labs' Web Interface Guidelines (MIT; upstream `vercel-labs/agent-skills` and `vercel-labs/web-interface-guidelines`).

## Studio Alignment & Craft Framing

- **Raw Starting Material:** Start from the actual target UI source files (HTML, CSS, JSX/TSX, Vue/Svelte, or game web-UI templates), live computed DOM/accessibility tree, real form/navigation/i18n/empty-state payloads, and incumbent design tokens — never auditing wireframes or imagined markup.
- **Unprompted Expert Practices:** Audit all 17 categories in [references/command.md](references/command.md) without skipping edge cases: never block paste, add `min-w-0` to flex text children, prevent sticky headers from covering focused elements, honor `env(safe-area-inset-*)`, pair `autocomplete`/`inputmode`, stop decorative motion under `prefers-reduced-motion`, declare explicit image `width`/`height`, guard destructive actions with confirmation/undo, and use `Intl.*` locale formatting.
- **Exact Methods & Tools:** Full 17-category audit in [references/command.md](references/command.md), keyboard-only `Tab`/`Shift+Tab`/`Escape` traversal, browser DevTools Accessibility & Rendering inspectors, and studio verification scripts (`.agents/skills/design-taste-frontend/scripts/{consistency,perf,copy-lint}.mjs`, `python scripts/visual_pipeline.py audit-palette`).
- **External Ground-Truth Oracles:** Automated `axe-core` / WCAG 2.2 AA accessibility and `:focus-visible` scans, real-browser `consistency.mjs` + `perf.mjs` (`CLS < 0.1`, `INP <= 200 ms`, `>= 44 px` tap targets, zero horizontal overflow at `320px`/`390px`), `python scripts/visual_pipeline.py audit-palette` contrast checks, and physical screen-reader / Safari / touch-device verification (explicitly logged as open until run on target browsers/devices).

## How to Use

1. Read [references/command.md](references/command.md) in full.
2. Read the target UI files (HTML, CSS, JSX/TSX, Vue/Svelte, or game web-UI templates).
3. Audit every file against all 17 rule categories (Accessibility, Focus States, Forms, Animation, Typography, Content Handling, Images, Performance, Navigation & State, Touch & Interaction, Safe Areas & Layout, Dark Mode & Theming, Locale & i18n, Hydration Safety, Hover & Interactive States, Content & Copy, and Anti-patterns).
4. Output concise, high-signal file-and-line findings in chat (per `GEMINI.md` `Docs: forbidden`) using the format in [references/command.md](references/command.md).

> **Note:** On in-game HUDs/menus, reconcile with `.agents/skills/ui-designer/SKILL.md` (Game UI Precedence Clause).
