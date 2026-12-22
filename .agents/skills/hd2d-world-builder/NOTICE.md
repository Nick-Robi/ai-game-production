# Upstream Attribution & License Notice

- **Skill:** `hd2d-world-builder`
- **Upstream Repository:** https://github.com/Return7-T/hd2d-world-builder
- **Upstream Subpath:** `skills/hd2d-world-builder`
- **Pinned Commit:** `861b79c2649e12362abb7e3a0fda384776d53ff2`
- **Upstream Version:** `v0.3.0`
- **License:** MIT (see `LICENSE` and bundled Three.js r180 MIT notice `templates/web/vendor/THREE-LICENSE.txt`)
- **Discovered Via:** Owner-provided URL (`https://github.com/Return7-T/hd2d-world-builder`), inspected via `scripts/skill_scout.py` (`verdict: HOLD` solely due to `0`-day commit age vs `7`-day maturity cooldown; `0` static findings; Gen Agent Trust Hub `pass/SAFE`, Socket `pass/NONE`, Snyk `pass/LOW`).
- **Maturity Cooldown Exception:** Vendored with `--accept-hold` at owner request on 2026-12-21; independent `security_engineer` and `policy_analyst` sign-off remains tracked open.
- **Studio Adaptations:**
  - Replaced Chinese `SKILL.md` with an English studio-hardened `SKILL.md` including `Studio Craft Framing` (`Raw Starting Material`, `Unprompted Expert Practices`, `Exact Methods & Tools`, `External Ground-Truth Oracles`), `never_ship_in_game` boundaries, `gltfpack` ordering rules, `GEMINI.md` image/document gates, and lowercase `handoff.md`.
  - Imported all 12 official MIT English guides from upstream `docs/en/*.md` at commit `861b79c2649e12362abb7e3a0fda384776d53ff2` into `references/en/*.md`, rewriting cross-repo relative links so all links resolve standalone inside `.agents/skills/hd2d-world-builder/` and normalizing `` `HANDOFF.md` `` to `` `handoff.md` `` in `references/en/guide.md`. Upstream Simplified Chinese guides remain preserved verbatim under `references/*.md`.
  - Omitted unused Codex UI manifest `agents/openai.yaml` and upstream preview rasters (`docs/images/`).
  - Stripped trailing whitespace on 5 embedded GLSL lines (lines 94, 97, 582, 599, 1857) of `templates/web/vendor/three.min.js` for `git diff --check` compliance (`node --check` and blockout smoke tests pass).
  - Verified offline via `scripts/test_hd2d_world_builder.mjs`.
