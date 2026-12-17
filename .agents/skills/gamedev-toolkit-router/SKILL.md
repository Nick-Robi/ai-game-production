---
name: gamedev-toolkit-router
description: Progressive-disclosure router indexing all 283 upstream submodule skills, 69 pinned tools, 26 selective .agents/skills.json skills, 32 machine-global 3D/gltfpack/router skills, and 9 .agents/plugins MCP bundles without bloating default context.
---

# GameDev Toolkit Router

Use this router before authoring bespoke pipelines, scripts, shaders, or engine glue. It maps every studio role to verified local skills, submodules, `gltfpack` presets, and opt-in MCP plugins while preserving progressive disclosure and the `never_ship_in_game: true` boundary.

## Raw Starting Material
- Start from the exact task objective, target engine (`godot`, `unity`, `unreal`, `web`, `blender`, `roblox`, `custom`), owning role ID, and machine-readable index [references/toolkit_catalog.json](references/toolkit_catalog.json) (393 total entries across 283 upstream skills, 69 pinned tools, 32 machine-global skills/CLIs, and 9 `.agents/plugins/*` bundles).
- Check active `PRODUCTION.md` Autonomy Mode, target engine, and M0 paid-API approvals before opening any cloud-gated skill (`api_gate: "paid_scenario_api_m0_required"`).

## Three-Tier Progressive-Disclosure Lookup
1. **Tier 1 — Already Mounted (Zero Extra Lookup)**:
   - **Machine-global skills/CLIs (32)**: `28 blender-*` Blender 5.3 playbooks, `image-to-sculpt`, `geometry-script`, `meshoptimizer` (`gltfpack` v1.3 on `PATH`), and `gamedev-pipeline-router` (cross-project gateway to 7 modular opt-in global `gamedev-*` plugins).
   - **Workspace studio skills (`.agents/skills/*`)**: All role discipline playbooks, core shared workflows, and security-hardened vendored skills.
   - **Selective `.agents/skills.json` (26 cross-cutting skills, zero collisions)**: `geometry-script`, 15 `awesome-gamedev-agent-skills/skills/disciplines/*` playbooks, `threejs-scene-setup`, `threejs-materials-lighting`, 3 `GameFactory-3A` skills (`create-vfx-effects`, `game-cg-director`, `game-design`), and 5 offline `scenario-labs-skills` entrypoints (`scenario-unity-expert`, `scenario-godot-expert`, `scenario-unreal-expert`, `scenario-roblox-expert`, `scenario-blender-expert`).
2. **Tier 2 — On-Demand Catalog Lookup ([references/toolkit_catalog.json](references/toolkit_catalog.json))**:
   - **`awesome-gamedev-agent-skills` (80 `SKILL.md`s)**: Decision router (`tools/gamedev-ecosystem/awesome-gamedev-agent-skills/router/`), Godot/Unity/Unreal/Web/Roblox/Other-engine playbooks, 9 genre guides, and 5 shipping workflows (10 already vendored in `.agents/skills/`, 17 mounted via `.agents/skills.json`, remaining read on demand).
   - **`scenario-labs-skills` (192 `SKILL.md`s)**: 5 core offline engine/DCC experts mounted via `.agents/skills.json`, 101 remaining offline skills (`skills/game-engines/*`, `skills/dcc/*`, `.agents/skills/*`) with `api_gate: "none"`, plus **86 Scenario.com SaaS wrappers** tagged `api_gate: "paid_scenario_api_m0_required"` (require M0 owner approval and commercial-safe model provenance checks).
   - **`GameFactory-3A` (10 `SKILL.md`s)**: 3 mounted via `.agents/skills.json` (`create-vfx-effects`, `game-cg-director`, `game-design`), 1 `game-feel` variant (`on_demand_name_collision` — excluded from `.agents/skills.json` to prevent colliding with the disciplines `game-feel`), and **6 frontmatter-less `asset_qa/*` checklists** (`3d_object`, `3d_scene`, `audio`, `cg_video`, `image`, `motion`) that MUST be read directly as plain Markdown references (or loaded via the YAML-normalized global `gamedev-gamefactory-3a` plugin).
   - **`geometry-script` (1 `SKILL.md`)** + **69 pinned tools** (`tools/3d-pipeline/manifest.json` 16 + `tools/gamedev-ecosystem/manifest.json` 53), all strictly `never_ship_in_game: true`.
   - **9 Antigravity `.agents/plugins/*` MCP bundles**: `web-playwright` (enabled by default), 6 opt-in `"disabled": true` local engine/tool plugins (`blender-studio` [`rust_blender`/`blender_cli`], `forma-mcp`, `unity-mcp`, `unity-rql-local`, `godot-mcp`, `unreal-mcp`), and **2 ON-HOLD Option 3 paid API plugins** (`meshy-mcp`, `hi3d-mcp`, `"disabled": true` until M0 owner budget & browser ToS approval).
3. **Tier 3 — External Gap Discovery (`skill-scout`)**:
   - Only when Tiers 1 and 2 genuinely lack coverage, invoke `/skill-scout` (`python scripts/skill_scout.py discover "<task>"`) before improvising.

## Unprompted Expert Practices
- **Query by Role & Engine First**: Run `python scripts/studio_orchestrator.py route --prompt "<task>" --engine <engine>` or `python scripts/studio_orchestrator.py build-brief --role <role> --engine <engine> --objective "<goal>"` to surface matching `toolkit_on_demand` entries instead of reading all 283 skills.
- **Respect Frontmatter-Less & Collision Caveats**: Never mount `GameFactory-3A/agent_skills/asset_qa/*` (6 checklists lack YAML frontmatter) or `GameFactory-3A/agent_skills/game-feel` into `.agents/skills.json`; open them directly via `read_file` when running asset QA or camera-feel checks.
- **Enforce `never_ship_in_game` & Paid-API Gates**: Treat every `tools/` submodule as offline authoring/QA/reference tooling only; never copy submodule code, LGPL/GPL binaries, or CC-BY-SA demo assets into `game/`. Require M0 owner approval before invoking any `paid_scenario_api_m0_required` skill.
- **Keep Disabled Engine & On-Hold Paid Plugins Off Until Needed**: Leave `blender-studio`, `forma-mcp`, `unity-mcp`, `unity-rql-local`, `godot-mcp`, `unreal-mcp`, and ON-HOLD Option 3 paid plugins (`meshy-mcp`, `hi3d-mcp`) disabled when unused to avoid startup crashes, unapproved API spend, and MCP schema token overhead.

## `meshoptimizer` / `gltfpack` v1.3 Quick Reference (`PATH`)
`gltfpack` v1.3 (MIT `zeux/meshoptimizer`) statically compiles Basis Universal KTX2 (`-tc` ETC1S, `-tu` UASTC) and `libwebp` (`-tw`) with no external `basisu`/`toktx` binary needed.
- **Mandatory game-asset flags**: Always pass `-kn -km -ke` on rigged, scripted, or metadata-bearing assets so node names, materials, and `extras` survive optimization.
- **Texture quality, LODs & QA telemetry**: Split texture compression with `-tu normal,attrib -tc color` to prevent normal/ORM banding; build LOD chains via `-si R -se 0.02 -slb` (or `-sp`); emit machine-readable draw-call/tri/buffer metrics with `-r report.json`.
- **Draco input caveat**: `gltfpack` rejects Draco-compressed inputs (`KHR_draco_mesh_compression`) — decode first via `npx @gltf-transform/cli copy in.glb decoded.glb`.
- **Per-Engine Presets**:
  - **Three.js r187 / Web**: `gltfpack -i in.glb -o out.glb -cc -kn -km -ke -tc color -tu normal,attrib -tl 2048` (or `-tw` WebP; `-cz` also supported in r187; requires `GLTFLoader.setMeshoptDecoder(MeshoptDecoder)` + `KTX2Loader`).
  - **Unity 6 + `com.unity.cloud.gltfast` (6.2.0)**: `EXT_meshopt_compression` ONLY (**NEVER** `-cz` / `-ce khr`, **NO** `-tw` WebP); requires `com.unity.meshopt.decompress` (`MESHOPT`) for `-c`/`-cc` and `com.unity.cloud.ktx` (`KTX_UNITY`) for `-tc`/`-tu`; without companion packages use `-kn -km -ke` (quantization only) or `-noq -kn -km -ke`. **NEVER run `gltfpack` on `.vrm` / UniVRM avatars** (strips `VRM`/`VRMC_vrm` extensions).
  - **Godot 4**: `gltfpack -i in.glb -o out.glb -noq -kn -km -ke` (core `GLTFDocument` lacks native meshopt and required quantization).
  - **Unreal Engine 5 (5.3+)**: `gltfpack -i in.glb -o out.glb -noq -kn -km -ke` (max compatibility; omit `-c`/`-cc` if keeping quantization only; native Interchange lacks meshopt unless third-party glTFRuntime is installed).

## Verify
- **External Ground-Truth Oracles**: Run `python scripts/check_repository.py`, `python scripts/studio_orchestrator.py audit-roster`, `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root .`, `gltfpack -r report.json` + `npx @gltf-transform/cli validate` on optimized `.glb` artifacts, and `agy plugin validate --strict` on `.agents/plugins/*` directories (all exit `0`).
