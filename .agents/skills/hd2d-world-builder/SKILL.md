---
name: hd2d-world-builder
description: "Design, block out, model, texture, light, and verify original HD-2D game maps (Octopath-style 2.5D/3D worlds with pixel sprites, bridges, overpasses, and tilt-shift DoF). Generates validated world.json/routes.json layouts, offline Three.js HTML walkable blockouts, flat-shaded blockout.glb, Godot 4 Forward+ previews with 7 lighting presets and party-aware DoF, Blender bpy clearance/headroom raycast checks, and static GLB art/UV audits (vendored from Return7-T/hd2d-world-builder v0.3.0). Not for generic 3D character rigging (3d-rigging-animation) or procedural GLSL shader studies (glsl-shader-toolkit)."
license: MIT
metadata:
  author: Return7-T
  upstream: https://github.com/Return7-T/hd2d-world-builder
  commit: 861b79c2649e12362abb7e3a0fda384776d53ff2
  version: "0.3.0"
---

> **Studio Adaptation & Security Note:** Vendored from `Return7-T/hd2d-world-builder` `v0.3.0` (commit `861b79c2649e12362abb7e3a0fda384776d53ff2`, MIT License) with bundled MIT Three.js r180 (`templates/web/vendor/THREE-LICENSE.txt`). Static and registry security checks via `scripts/skill_scout.py` reported `0` static findings, Gen Agent Trust Hub `pass/SAFE`, Socket `pass/NONE`, and Snyk `pass/LOW`. The unused Codex manifest (`agents/openai.yaml`) and upstream preview rasters were omitted, and trailing whitespace on 5 embedded GLSL lines in `three.min.js` was trimmed for `git diff --check` compliance. Integrated under an owner-requested 0-day maturity cooldown exception; independent `security_engineer` and `policy_analyst` sign-off remains open.
>
> - **Shipping boundary (`never_ship_in_game`):** `scripts/` and `templates/web/vendor/three.min.js` are offline authoring and preview tools only. Never copy `scripts/` or vendored preview bundles into `game/`. When adapting MIT `templates/godot/hd2d_light.gd` or `templates/godot/occluded_silhouette.gdshader` into `game/`, preserve the MIT copyright and permission notice in the game's shipping `THIRD_PARTY_NOTICES.txt`.
> - **`gltfpack` ordering:** Run `check-modeling.mjs`, `check-stage.mjs`, and `audit-art.mjs` on uncompressed static single-buffer GLBs **before** running `gltfpack` meshopt or Draco compression.
> - **AI image & document gates:** Any image generation prompts adapted from [concepts.md](references/en/concepts.md) or [pixel-art.md](references/en/pixel-art.md) must comply with `GEMINI.md` commercial-safe model rules (`python scripts/visual_pipeline.py check-model`, `.safetensors`/GGUF only, zero NC or litigated generators) and pass `python scripts/visual_pipeline.py audit-image --check-pot --check-alpha-coverage`. Under `GEMINI.md` Document Policy, non-`game_director` roles report stage results in chat or Default-FAIL JSON handoffs (`production_orchestrator` updates `handoff.md`), never creating ad-hoc `.md` files.

# HD-2D World Builder

Design and build original HD-2D maps from a one-line brief, an oblique concept image, a blockout, or an existing scene. Official English guides live in [references/en/](references/en/guide.md) (12 guides copied from upstream `docs/en/`); upstream Simplified Chinese detailed guides remain intact under `references/`.

## Studio Craft Framing

- **Raw Starting Material:** Start from the project brief (`PRODUCTION.md`), `handoff.md`, approved `world.json` and `routes.json` metre-scale coordinates (`[x,z,y]` with Y up), existing authorized spritesheets/textures, native `.blend` sources, and the live gameplay camera transform rather than flat concept art or improvised proportions.
- **Unprompted Expert Practices:** Lock routes and multi-level crossings (over/under bridges, stairs, ramps, blocked barriers) in a walkable 3D blockout before modeling; derive geometry and collision from one shared `world.json`; inspect neutral clay silhouettes with textures/fog/DoF disabled before painting; keep repeating surfaces, whole doors/windows, and transparent cutouts separated with metre-scaled UVs; separate gameplay route tests from visible-mesh clearance raycasts; keep lighting presets and depth of field independently toggleable and widen DoF immediately around the full party's heads and feet.
- **Exact Methods & Tools:** Pure-stdlib Node.js 18+ tools in `scripts/` (`check-world.mjs`, `blockout.mjs`, `check-modeling.mjs`, `check-stage.mjs`, `audit-art.mjs`), Blender headless raycast script (`scripts/check-clearance.py`), offline Three.js r180 viewer template (`templates/web/`), Godot 4.7+/4.8 Forward+ lighting/DoF rig (`templates/godot/hd2d_light.gd`), preview harness (`templates/godot/preview.gd`), and Reverse-Z occluded silhouette shader (`templates/godot/occluded_silhouette.gdshader`).
- **External Ground-Truth Oracles:** Non-zero CLI exits from `check-world.mjs` (walkability, spot elevation, negative blocked segments), `blockout.mjs` (refuses overwriting non-empty dirs), `check-modeling.mjs` and `check-stage.mjs` (accepted layout/route immutability, GLB buffer/UV/embedded base-color checks, optional `rules.json`), `audit-art.mjs` (baseline triangle hashes, repeated meshes, collapsed zero-area UVs), `blender -b --python-exit-code 1 -P scripts/check-clearance.py` (visible-mesh support and headroom), `scripts/visual_pipeline.py` (`check-model`, `audit-image`), plus live engine walkthroughs and same-camera clay/base-color/lit/DoF comparisons. Label untested Unity/Unreal end-to-end steps and human aesthetic sign-off as open.

## Six-Stage Workflow

Read only the reference guide needed for the active stage; run CLI commands from `.agents/skills/hd2d-world-builder/` while writing generated outputs strictly outside the skill folder (into the active game workspace or a scratch directory).

### 1. Compare Layouts & Routes
- Ask once whether the player should take a direct path or explore side streets if route complexity is unspecified.
- Propose 2–3 structurally distinct original layouts with unified camera, framing, and style; compare routes stripped of art dressing to avoid mirror clones.
- See [prompts.md](references/en/prompts.md), [concepts.md](references/en/concepts.md), and [layout.md](references/en/layout.md).

### 2. Author Plan Data (`world.json` & `routes.json`)
- Convert approved plans into metre-scale `world.json` and `routes.json` matching [world.schema.json](schemas/world.schema.json) and [routes.schema.json](schemas/routes.schema.json) (see [examples/terraces/](examples/terraces/world.json) and [examples/grove/](examples/grove/world.json)).
- Point arrays use `[x,z,y]` (mapped to Godot `Vector3(x,y,z)` and Blender `(x,-z,y)`). Append `false` only to the final point of a route polyline that must be blocked by a wall or boundary.
- See [blockout.md](references/en/blockout.md).

### 3. Build & Walk the Blockout
```sh
node scripts/check-world.mjs <project>/world.json
node scripts/blockout.mjs <project>/world.json <project>/new-blockout-dir
```
- Output directories must be new or empty so earlier approved baselines remain immutable.
- Outputs offline `index.html` (embedded Three.js r180, WASD/arrows, Shift run, Space overview), flat-shaded `blockout.glb`, `walk-data.json`, and a Godot 4 Forward+ preview (`project.godot`, `preview.tscn`, `preview.gd`, `hd2d_light.gd`).
- Pause for layout approval before detailed modeling.

### 4. Detailed Modeling & Clearance Verification
- Align editable Blender geometry to locked `world.json` footprints and elevations; keep `.blend` sources and separate hero landmarks from reused trim/beam modules.
- Compare clay vs blockout from the exact gameplay camera with textures, fog, and DoF off.
- Run uncompressed single-buffer static GLB checks (optional `rules.json` checks `minPrimitives`, `minVertices`, `prefixes`):
```sh
node scripts/check-modeling.mjs accepted/world.json current/world.json current/model.glb [rules.json]
blender -b scene.blend --python-exit-code 1 -P scripts/check-clearance.py -- world.json routes.json --height 1.8 --radius 0.32 --spacing 0.1 --step 0.217
```
- Note Godot auto-renaming caveats (e.g., `_Wheel` suffixes) and soften straight exposed edges/snow caps without altering collision; see [modeling.md](references/en/modeling.md) and [clearance.md](references/en/clearance.md).

### 5. Pixel Art, Materials & GLB Art Audit
- Separate seamless tiling surfaces, full-panel doors/windows/signs, and alpha-cutout billboards calibrated to character pixel density.
- Verify textured static GLBs (pre-`gltfpack`) and inspect reused geometry/UV anomalies:
```sh
node scripts/check-stage.mjs accepted/world.json current/world.json current/town.glb [rules.json]
node scripts/audit-art.mjs current.glb accepted/blockout.glb
```
- See [pixel-art.md](references/en/pixel-art.md), [materials.md](references/en/materials.md), and [review.md](references/en/review.md).

### 6. Lighting, Party DoF, Occlusion & In-Game Review
- Attach `templates/godot/hd2d_light.gd` once to the existing `Camera3D`, `DirectionalLight3D`, and local `OmniLight3D` array; call `focus(party_feet, height, overview, delta)` after camera follow (`delta=0` on warp). Seven built-in presets (keys `1`–`7`): `neutral`, `snow`, `forest`, `coast`, `overcast`, `lantern`, `cavern`; `F` toggles DoF independently and `B` disables DoF in overview.
- For hidden party outlines behind intact roofs/arches, attach `templates/godot/occluded_silhouette.gdshader` per actor (Reverse-Z Forward+, centered 64x64 `AtlasTexture` frames by default; adjust UV divisor/quad size for other frame dimensions).
- Test outbound/return routes, bridge over/under heights, follower trail elevation, footsteps, audio transitions, and camera occlusion; see [lighting.md](references/en/lighting.md) and [exploration.md](references/en/exploration.md).

## Reference Index

| Topic | English Guide | Upstream Chinese Guide |
|---|---|---|
| End-to-end workflow | [references/en/guide.md](references/en/guide.md) | `SKILL.md` (upstream) |
| Six stage prompts | [references/en/prompts.md](references/en/prompts.md) | [references/prompts.md](references/prompts.md) |
| Site design & concepts | [references/en/concepts.md](references/en/concepts.md) | [references/concepts.md](references/concepts.md) |
| Angled view to coordinates | [references/en/layout.md](references/en/layout.md) | [references/layout.md](references/layout.md) |
| Blockout & format v1 | [references/en/blockout.md](references/en/blockout.md) | [references/blockout.md](references/blockout.md) |
| Detailed modeling | [references/en/modeling.md](references/en/modeling.md) | [references/modeling.md](references/modeling.md) |
| Clearance & exposed edges | [references/en/clearance.md](references/en/clearance.md) | [references/clearance.md](references/clearance.md) |
| Pixel art & atlases | [references/en/pixel-art.md](references/en/pixel-art.md) | [references/pixel-art.md](references/pixel-art.md) |
| Materials & UV checks | [references/en/materials.md](references/en/materials.md) | [references/materials.md](references/materials.md) |
| Lighting & DoF presets | [references/en/lighting.md](references/en/lighting.md) | [references/lighting.md](references/lighting.md) |
| Gameplay camera, seasons & party | [references/en/exploration.md](references/en/exploration.md) | [references/exploration.md](references/exploration.md) |
| Visual review & GLB audit | [references/en/review.md](references/en/review.md) | [references/review.md](references/review.md) |

## Scope & Open Verification

- Tested in offline browser WebGL2 (Three.js r180) and desktop Godot 4.8 Forward+ upstream; end-to-end Unity and Unreal Engine workflows remain open until verified on a target project.
- Automated checks cover layout JSON, route sampling, static GLB geometry/UVs, and script safety; physical playtesting, real-device performance profiling, and human art sign-off remain separate gates recorded in `handoff.md`.
