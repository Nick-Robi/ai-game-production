---
trigger: glob
globs: "**/*.ts, **/*.tsx, **/*.mts, **/*.cts, **/*.js, **/*.jsx, **/*.mjs, **/*.cjs, **/*.py, **/*.pyi, **/*.cs, **/*.c, **/*.h, **/*.cpp, **/*.hpp, **/*.glsl, **/*.hlsl, **/*.wgsl, **/*.css, **/*.scss, **/*.less, **/*.swift, **/*.kt, **/*.kts, **/*.dart, **/*.sh, **/*.ps1"
---

# Code Comment Rules (`scripts/comment_rules.ts`)

Code says *what*; a comment may only say why the obvious alternative is wrong here.

- **Format**: One-line `WHY(<kind>): <fact>` (`<= 160` chars) where `<kind>` is `spec`, `platform`, `perf`, `invariant`, or `compat`:
  - `spec`: names the standard (e.g., `std140`, `glTF`, `RFC 9562`, `ASWG`, `WCAG`).
  - `platform`: names the OS, API, engine, runtime, or device (e.g., `Unity`, `Godot`, `Windows`, `RTX 5080`).
  - `perf`: gives a measured number with unit and the target it was measured on.
  - `invariant` / `compat`: names in backticks the code, schema, or file outside this comment that depends on it.
- **Forbidden**: Block comments, JSDoc, docstrings, ordinary narration comments, ticket/PR/issue references (belong in commits/PRs/issues), and lint suppression comments (`eslint-disable`, `# noqa`, `@ts-ignore`, etc. — fix the finding instead).
- **No excuses or hedging**: Never justify a workaround, deferral, `TODO`, `for now`, `simplified`, `seems`, or `probably`. If the honest reason is an excuse, fix the code or report the gap.
- **Respect existing reasons**: Before changing or deleting code under a `WHY`, prove the constraint no longer holds and record one `WHY-Removed: <why it no longer holds>` commit trailer per removed rationale.
- **Allowed exemptions**: Type directives (`@ts-check`, `@ts-expect-error`, `/// <reference`, `pyright:`, `type: ignore`), narrative signals (`NARRATIVE:`, `SIGNAL:`, `BEAT:`, `CUE:`), shebangs, generated-file banners (`@generated`, `DO NOT EDIT`), `.gitignore` rules, and legal notices (`SPDX-License-Identifier`, `Copyright`).
- **Enforcement**: Run `node scripts/comment_rules.ts <paths...>`, `--staged`, `--diff <ref>`, `--strict`, or `--diff <target> --why-only` (CI checks PR diffs with `--why-only`). Applies across TypeScript, JavaScript, Python, C#/C++, GLSL/HLSL/WGSL, CSS/SCSS/Less, Swift, Kotlin, Dart, and Shell (excludes Markdown, JSON, vendored skills, and `tools/`).
