# Tools, Submodules & MCP Bridges Reference

Complete inventory of the **2 always-on local MCP servers** in [`.gemini/settings.json`](../.gemini/settings.json) (`rust_blender`, `playwright`), **9 modular `.agents/plugins/*` bundles** (1 enabled + 6 opt-in local + 2 ON-HOLD Option 3 paid APIs), all **16 tools** in [`tools/3d-pipeline/manifest.json`](../tools/3d-pipeline/manifest.json) (14 Git submodules + pinned `rust-blender-mcp` & `pixal3d.cpp`, with `opencv/opencv` paired with `scripts/visual_pipeline.py audit-silhouette`), and all **53 tools** in [`tools/gamedev-ecosystem/manifest.json`](../tools/gamedev-ecosystem/manifest.json) (52 Git submodules + 1 selective Apache-2.0 vendored skill source).

> **3D AI Pipeline Posture:** **Option 1 (`$0` Sovereign Local RTX 5080 + Google AI Ultra `Nano Banana` paid API credits + `colab` CLI Linux GPU burst)** is **mainlined** (`pixal3d.cpp` MIT + `rust-blender-mcp` Apache-2.0 + `FLUX.2-klein-4B`/`Qwen-Image-Edit-2511`/`IC-Light v1`/`MV-Adapter` + MIT `BiRefNet`/`xatlas`/`Material Maker CLI`/`SkinTokens`/`UniRig` + `Kimodo (SOMA)`). **Option 3 (`Hi3D v3.0`, `Meshy 7.5 Pro`, `hy-3d-3.6` TokenHub)** is wired strictly as **ON-HOLD** (disabled `.agents/plugins/{meshy-mcp,hi3d-mcp}` requiring owner M0 budget & browser ToS approval). Legacy misaligned toolkits (`mcp-for-blender`, `blender-mcp-server`, and regionally restricted `Hunyuan3D-2` local submodule) have been removed.

> **Boundary Policy (`never_ship_in_game: true`)**: Every repository under `tools/` is strictly an authoring, testing, or reference tool and must **never** be bundled inside `game/` without separate SPDX ingestion via `scripts/asset_pipeline.py`.

## Always-On Local MCP Servers (`.gemini/settings.json`)

| Server Key | Command & Args | Connected Agents | Description |
|---|---|---|---|
| `rust_blender` | `rust-blender-mcp --exec guarded` | `ai_pipeline_artist`, `art_director`, `asset_scraper`, `character_artist`, `cinematics_trailer_director`, `engine_harness_engineer`, `environment_artist`, `gameplay_animator`, `hunyuan3d_specialist`, `level_designer`, `technical_animator`, `technical_artist`, `vfx_artist`, `vork_specialist` | Mainlined Option 1 `EL4CTEO/rust-blender-mcp` bridge (`Apache-2.0`, `v0.5.0`; 21 typed tools + 200-op atomic undo `batch`, 30x faster than Python bridges, verified on Blender 5.2.3 LTS / 5.3). Replaces removed `mcp-for-blender` and `blender-mcp-server`. |
| `playwright` | `npx -y @playwright/mcp@0.0.86 --headless` | `autonomous_qa_engineer`, `engine_harness_engineer`, `playtester_accessibility_ergonomist`, `playtester_casual_newcomer`, `playtester_chaos_breaker`, `playtester_genre_savant`, `playtester_story_explorer`, `qa_lead`, `ui_designer` | Local Microsoft Playwright MCP bridge (`Apache-2.0`; pinned at `tools/gamedev-ecosystem/playwright-mcp`) for driving Three.js/WebGL2/WebGPU builds, web portals, and browser QA/playtest checks. |

### MCP Token-Efficiency Note
- Pruning `.gemini/settings.json` from 8 always-on servers down to `rust_blender` (21 compact tools) + `playwright` eliminates ~15k–25k idle schema tokens per turn and stops closed-editor startup crashes. Headless `blender_cli`, all engine MCPs (`godot`, `godot_ai`, `unity`, `unity_rql`, `unreal`, `unreal_official`, `forma`), and ON-HOLD Option 3 paid APIs (`meshy`, `hi3d`) stay opt-in under `.agents/plugins/*`.

### Modular Antigravity Workspace Plugins (`.agents/plugins/*`)

Nine workspace-scoped MCP plugin bundles live under `.agents/plugins/` so only active engines/tiers spawn MCP servers and inject tool schemas (validated strictly with `agy plugin validate --strict .agents/plugins/<name>`):

| Plugin Directory | Default State | MCP Server Keys | Command / Transport & Notes |
|---|---|---|---|
| `.agents/plugins/web-playwright` | **Enabled** | `playwright` | `cmd /c npx -y @playwright/mcp@0.0.86 --headless` — headless Chromium QA for Three.js/WebGL2/WebGPU and web portals. |
| `.agents/plugins/blender-studio` | Opt-in (`"disabled": true`) | `rust_blender`, `blender_cli` | Primary `rust-blender-mcp --exec guarded` + headless saved-file `_for_cli` `uvx --from tools/3d-pipeline/blender-mcp/mcp blender-mcp` fallback. |
| `.agents/plugins/unity-mcp` | Opt-in (`"disabled": true`) | `unity` | `uvx --from mcpforunityserver mcp-for-unity --transport stdio` (`UNITY_PROJECT_PATH=game`). |
| `.agents/plugins/unity-rql-local` | Opt-in (`"disabled": true`) | `unity_rql` | Local loopback `game/Library/mcp-server/win-x64/gamedev-mcp-server.exe --port=8080 --client-transport=stdio` (`MCP_BIND=loopback`, `MCP_AUTH=token`, `UNITY_MCP_CONNECTION_MODE=Custom`, `UNITY_MCP_CLOUD_URL=http://127.0.0.1:8080`, `UNITY_MCP_AUTH_OPTION=token`); install plugin via OpenUPM or `npx -y unity-mcp-cli install-plugin ./game`. |
| `.agents/plugins/godot-mcp` | Opt-in (`"disabled": true`) | `godot`, `godot_ai` | `cmd /c npx -y @coding-solo/godot-mcp` (inherits `GODOT_PATH` from shell environment) + `uvx --from tools/gamedev-ecosystem/godot-ai godot-ai attach --disable-telemetry` (`GODOT_AI_DISABLE_TELEMETRY=true`). |
| `.agents/plugins/unreal-mcp` | Opt-in (`"disabled": true`) | `unreal_official`, `unreal` | Primary Epic UE 5.8 native HTTP MCP (`http://127.0.0.1:8000/mcp`, 3-plugin scoped `ModelContextProtocol` + `Editor Toolset` + domain toolsets via `ModelContextProtocol.GenerateClientConfig Gemini`) + `cmd /c npx -y unreal-engine-mcp-server` EngineWire (`:3000`) fallback for UE 5.5-5.7 (`UE_PROJECT_PATH`). |
| `.agents/plugins/forma-mcp` | Opt-in (`"disabled": true`) | `forma` | `forma-mcp` — `GPL-3.0-or-later` authoring-only hard-surface MCP bridge for `wrong-nebula/forma` (zero-GPU semantic modeling & 4-view PNGs, disabled by default, strictly outside `game/`, pairs with `xatlas` / `gltfpack`). |
| `.agents/plugins/meshy-mcp` | **ON-HOLD** (`"disabled": true`, M0 Paid) | `meshy` | `cmd /c npx -y @meshy-ai/meshy-mcp-server` (`MESHY_API_KEY`) — Option 3 ON-HOLD paid Pro/API tier (`Meshy 7.5`); requires owner M0 budget sign-off & browser ToS check (free tier CC-BY-4.0 blocked). |
| `.agents/plugins/hi3d-mcp` | **ON-HOLD** (`"disabled": true`, M0 Paid) | `hi3d` | `https://mcp.hitem3d.ai/mcp` — Option 3 ON-HOLD paid commercial tier (`Hi3D v3.0`, Rapidata #1 Elo 1378); requires owner M0 budget sign-off & browser verification of ToS §4.3. |

- **Windows MCP Spawn Safety**: All npm/`npx` MCP entries inside `.agents/plugins/*/mcp_config.json` intentionally invoke `"command": "cmd"` with `"args": ["/c", "npx", "-y", ...]`. Direct `"npx"` fails on Windows with `ENOENT` or PowerShell `npx.ps1` ExecutionPolicy blocks, while direct `"npx.cmd"` fails with Node `EINVAL` under CVE-2024-27980 shell-spawn hardening. Native Python `uvx` binaries spawn directly via `"command": "uvx"`.
- **Environment Inheritance vs. Variables**: Antigravity plugin `mcp_config.json` omits undeclared `${GODOT_PATH}`/`${UE_PROJECT_PATH}` placeholders from `env` so spawned servers inherit the user's shell environment cleanly instead of receiving literal `${...}` strings (whereas Gemini CLI's `.gemini/settings.json` expands `${VAR}` natively).
- **Opt-In Activation**: Enable any disabled engine plugin only when its host editor is installed/running via the Antigravity Settings UI or `agy plugin enable .agents/plugins/<name>` (and disable again when switching engines).

### `meshoptimizer` / `gltfpack` v1.3 CLI Presets (`PATH`)

`gltfpack` v1.3 (from `zeux/meshoptimizer`, MIT) statically compiles Basis Universal KTX2 (`-tc` ETC1S, `-tu` UASTC) and `libwebp` (`-tw`) directly into the binary — no external `basisu` or `toktx` executable is required. Indexed alongside all 283 upstream submodule skills in [`.agents/skills/gamedev-toolkit-router/references/toolkit_catalog.json`](../.agents/skills/gamedev-toolkit-router/references/toolkit_catalog.json):

- **Mandatory game-asset flags**: Always pass `-kn -km -ke` on rigged, scripted, or metadata-bearing assets (otherwise `gltfpack` merges static meshes, drops node names, and strips `extras`).
- **Texture quality, LODs & QA gates**: Split textures via `-tu normal,attrib -tc color` to prevent normal/ORM banding; generate LOD chains with `-si R -se 0.02 -slb` (or `-sp`); emit JSON draw-call/triangle/buffer diagnostics via `-r report.json`.
- **Draco input caveat**: `gltfpack` rejects Draco-compressed inputs (`KHR_draco_mesh_compression`) — decode first via `npx @gltf-transform/cli copy in.glb decoded.glb`.
- **Three.js r187 / Web**: `gltfpack -i in.glb -o out.glb -cc -kn -km -ke -tc color -tu normal,attrib -tl 2048` (or `-tw` WebP; `-cz` is also supported in r187; requires `GLTFLoader.setMeshoptDecoder(MeshoptDecoder)` + `KTX2Loader`).
- **Unity 6 + `com.unity.cloud.gltfast` (6.2.0)**: Supports `EXT_meshopt_compression` ONLY (**NEVER** `-cz` / `-ce khr`, **NO** `-tw` WebP); requires `com.unity.meshopt.decompress` (`MESHOPT`) for `-c`/`-cc` and `com.unity.cloud.ktx` (`KTX_UNITY`) for `-tc`/`-tu`. Without those companion packages, use `-kn -km -ke` (quantization only) or `-noq -kn -km -ke`. **NEVER run `gltfpack` on `.vrm` / UniVRM avatars** (strips `VRM`/`VRMC_vrm` extensions).
- **Godot 4**: `gltfpack -i in.glb -o out.glb -noq -kn -km -ke` (core `GLTFDocument` lacks native meshopt and required quantization).
- **Unreal Engine 5 (5.3+)**: `gltfpack -i in.glb -o out.glb -noq -kn -km -ke` (max compatibility) or omit `-c`/`-cc` for quantization only (native Interchange lacks meshopt unless third-party glTFRuntime is installed).

### Engine Built-In MCP Plugins (`tools/gamedev-ecosystem/manifest.json`)
- **`unreal-5.8-official-mcp`** (`Unreal Engine 5.8+`, `LicenseRef-Unreal-Engine-EULA`, editor-only): Epic Games first-party experimental MCP server at `http://127.0.0.1:8000/mcp` exposing actors, Blueprints, UMG, Materials, Niagara, PCG, MetaSounds, Sequencer, automation/PIE hooks, viewport screenshots, Output Log inspection, and profiling. Use the highest-quality **3-plugin scoped configuration**: enable `Unreal MCP` (`ModelContextProtocol`) + `Editor Toolset` + task-domain toolsets (or `All Toolsets` strictly with lazy Tool Search `list_toolsets` -> single-domain `describe_toolset` so Niagara ~250k / Materials 2k-26k schemas never bloat non-VFX/Material prompts), enable `Auto Start Server` (`127.0.0.1` loopback-only; zero auth, never set `DefaultBindAddress=0.0.0.0`), run `ModelContextProtocol.GenerateClientConfig Gemini` (or `StartServer [port]`, `RefreshTools` after custom `create-toolset` macros). Allow parallel read-only queries, strictly serialize asset/level/Blueprint writes per asset, **stop PIE before writes**, and verify 3Cs game feel via hands-on human PIE (MCP PIE hooks automate checks/captures, not gameplay feel). Windows headless CLI equivalents: `UnrealEditor-Cmd.exe` (`-run=pythonscript`, `Automation RunTest`) and `RunUAT.bat`. Routed to `engine_harness_engineer`, `game_programmer`, `vfx_artist`, `level_designer`, and `autonomous_qa_engineer`.

## 3D Pipeline Tools (`tools/3d-pipeline/manifest.json` — 16 Entries)

| ID | Category | SPDX License | Clone Mode | Local Path / Install | Purpose |
|---|---|---|---|---|---|
| `rust-blender-mcp` | `mcp_and_dev` | `Apache-2.0` *(extension loads in GPL `bpy`)* | `npm_package` | `npm i -g @el4cteo/rust-blender-mcp` (`v0.5.0`) | Mainlined Option 1 primary Blender MCP server (21 typed tools + 200-op atomic undo `batch`, wireframe/clay/UV/face-orientation `look`, API `inspect`, `--exec guarded`, 30x faster than Python bridges). Replaces removed `mcp-for-blender` and `blender-mcp-server`. |
| `pixal3d.cpp` | `ai_3d_generation` | `MIT` *(Meta `DINOv3` §1(b)(v) AUP)* | `external_binary` | External C++/GGML binary (local RTX 5080 or `colab` CLI Linux GPU) | Mainlined Option 1 `$0` worldwide-clean C++/GGML 3D generator running 1-view `TRELLIS.2-4B` & 4-view `Pixal3D` (`--webp off`, MIT `BiRefNet` + MIT `xatlas`, zero NC `nvdiffrast`/`BRIA RMBG 2.0`). Always follow with Blender Stage 6 Cycles baking. |
| `blender-mcp` | `mcp_and_dev` | `GPL-3.0-or-later` | `git_submodule` | `tools/3d-pipeline/blender-mcp` | Enhanced Blender Lab MCP distribution with saved-file headless _for_cli tools (execute_blender_code_for_cli, get_local_render_as_image_for_cli, get_blendfile_summary_*_for_cli) and runtime Blender Python API signature/enum introspection. |
| `fake-bpy-module` | `mcp_and_dev` | `MIT` | `git_submodule` | `tools/3d-pipeline/fake-bpy-module` | Complete typed bpy/bmesh/mathutils Python API stub generator for pyright/mypy static checking and IDE autocomplete before executing headless Blender scripts. |
| `blender_vscode` | `mcp_and_dev` | `MIT` | `git_submodule` | `tools/3d-pipeline/blender_vscode` | VS Code extension (JacquesLucke.blender-development) for launching Blender, hot-reloading addons, and attaching debugpy breakpoints to modeling/rigging Python scripts. |
| `geometry-script` | `nodes_as_python` | `GPL-3.0-or-later` | `git_submodule` | `tools/3d-pipeline/geometry-script` | Typed Python DSL for Blender 5.2+ Geometry Nodes (@tree), Shaders (@shader/@material/@world), and Compositor (@compositor) with compact agent.run() error reporting and bundled skills/geometry-script/SKILL.md. |
| `NodeToPython` | `nodes_as_python` | `GPL-3.0-or-later` | `git_submodule` | `tools/3d-pipeline/NodeToPython` | Converts artist-authored Blender Geometry Node, Shader, and Compositor node groups into clean reproducible Python scripts/add-ons. |
| `GarmentCode` | `cloth_and_topology` | `MIT` | `git_submodule` | `tools/3d-pipeline/GarmentCode` | Parametric sewing-pattern Python framework (pygarment) with cloth draping simulation for robes, capes, sleeves, and layered outfits prior to quad retopology and bone/spring-bone rigging. |
| `QRemeshify` | `cloth_and_topology` | `GPL-3.0-or-later` | `git_submodule` | `tools/3d-pipeline/QRemeshify` | Blender extension wrapping QuadWild Bi-MDF to produce clean deformation-ready quad topology guided by seams, sharp edges, material boundaries, and face sets. |
| `TexTools-Blender` | `cloth_and_topology` | `GPL-3.0-or-later` | `git_submodule` | `tools/3d-pipeline/TexTools-Blender` | Blender UV layout (Rectify, Align, Sort, Texel Density) and multi-map texture baking (Normal, AO, Curvature, Color ID, Cavity) add-on. |
| `BlenderProc` | `render_and_check` | `GPL-3.0-only` | `git_submodule` | `tools/3d-pipeline/BlenderProc` | Procedural Blender Python rendering pipeline outputting multi-view color, depth, surface normals, and instance/category segmentation masks for silhouette & look-dev verification. |
| `opencv` | `render_and_check` | `Apache-2.0` | `git_submodule` | `tools/3d-pipeline/opencv` | Official OpenCV C++ computer vision repository for orthographic render silhouette mask vs concept drawing alignment, contour/morphological analysis, and IoU fit scoring (paired with zero-dependency `scripts/visual_pipeline.py audit-silhouette` and optional `opencv-python-headless`). |
| `Blender-Launcher-V2` | `render_and_check` | `GPL-3.0-only` | `git_submodule` | `tools/3d-pipeline/Blender-Launcher-V2` | Standalone PySide6 desktop build manager to pin exact Blender releases so modeling, geometry-script, BlenderProc, and rigging scripts stay reproducible across workstation updates. |
| `ac9_cloth_sim` | `cloth_and_topology` | `GPL-3.0-or-later` | `git_submodule` | `tools/3d-pipeline/ac9_cloth_sim` | OpenFashion AC9 Blender 5.2+ Win64 NVIDIA RTX extension draping 2D sewing patterns (`BOM.xml`, `DXF`, UV-seamed meshes) onto avatars via NVIDIA Newton (VBD) + NVIDIA Warp (`newton-1.6.0`, `warp_lang-1.17.0`). |
| `newton-blender` | `cloth_and_topology` | `Apache-2.0` *(addon GPL-3.0-or-later)* | `git_submodule` | `tools/3d-pipeline/newton-blender` | External worker bridging NVIDIA NeDO (`zhojyu/nedo`, CUDA/`triton-windows` or WSL2) and Newton VBD into Blender via `.pc2` Mesh Cache modifiers for intersection-free stacked multi-layer cloth draping. |
| `ppf-contact-solver` | `cloth_and_topology` | `Apache-2.0` *(addon GPL-3.0-or-later)* | `git_submodule` | `tools/3d-pipeline/ppf-contact-solver` | ZOZO SIGGRAPH Asia 2024 GPU FEM penetration-free, strictly strain-limited contact solver (CUDA 12.8) with official Blender 5.0+ add-on client & MCP server for cloth shells and hair/braid rods. |

### Cloth & Hair Physics Authoring Stack
See [Cloth & Hair Physics Pipeline](../.agents/skills/3d-model-design/references/cloth-and-hair-physics-pipeline.md) for the cross-engine decision matrix (`ac9_cloth_sim` Newton VBD, `newton-blender` NeDO, `ppf-contact-solver`, Blender 5.2+ native `Cloth Dynamics (Experimental)` & `Hair Dynamics` Cosserat rods), separate body vs. garment/hair skeletoning rules, and Unity 6 / UE 5.8 / Godot 4.7+ / Three.js runtime handoff. Optional commercial add-ons (`Flo-Dynamics`, `Newtons Lab`, `HairFlow`, `BGEN Hair`) remain documented options requiring explicit M0 owner budget/license sign-off.

## Game-Dev Ecosystem Tools (`tools/gamedev-ecosystem/manifest.json` — 53 Entries)

| ID | Category | SPDX License | Clone Mode | Commercial Use | Local Path |
|---|---|---|---|---|---|
| `awesome-gamedev-agent-skills` | `agent_skills` | `Apache-2.0` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/awesome-gamedev-agent-skills` |
| `anthropics-skills` | `agent_skills` | `Apache-2.0` | `selective_apache2_vendored_skills` | `permitted_for_apache2_folders_only` | — |
| `playwright-mcp` | `mcp_bridges` | `Apache-2.0` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/playwright-mcp` |
| `godot-ci` | `ci_and_testing` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/godot-ci` |
| `unity-builder` | `ci_and_testing` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/unity-builder` |
| `gdUnit4` | `ci_and_testing` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/gdUnit4` |
| `ml-agents` | `rl_and_bot_qa` | `Apache-2.0` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/ml-agents` |
| `godot_rl_agents` | `rl_and_bot_qa` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/godot_rl_agents` |
| `MarkovJunior` | `gameplay_ai_and_pcg` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/MarkovJunior` |
| `recast-navigation-js` | `web_threejs` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/recast-navigation-js` |
| `three-mesh-bvh` | `web_threejs` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/three-mesh-bvh` |
| `postprocessing` | `web_threejs` | `Zlib` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/postprocessing` |
| `pixelmatch` | `ci_and_testing` | `ISC` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/pixelmatch` |
| `godot_dialogue_manager` | `narrative_and_l10n` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/godot_dialogue_manager` |
| `messageformat` | `narrative_and_l10n` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/messageformat` |
| `phantom-camera` | `art_and_level_design` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/phantom-camera` |
| `Pixelorama` | `art_and_level_design` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/Pixelorama` |
| `godot-demo-projects` | `engine_samples` | `MIT` | `git_submodule` | `permitted_for_code_check_per_demo_asset_licenses` | `tools/gamedev-ecosystem/godot-demo-projects` |
| `glTF-Transform` | `assets_and_shaders` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/glTF-Transform` |
| `meshoptimizer` | `assets_and_shaders` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/meshoptimizer` |
| `glTF-Validator` | `assets_and_shaders` | `Apache-2.0` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/glTF-Validator` |
| `KTX-Software` | `assets_and_shaders` | `Apache-2.0` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/KTX-Software` |
| `glslang` | `assets_and_shaders` | `BSD-3-Clause AND Apache-2.0` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/glslang` |
| `slang` | `assets_and_shaders` | `Apache-2.0 WITH LLVM-exception` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/slang` |
| `OpenColorIO` | `assets_and_shaders` | `BSD-3-Clause` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/OpenColorIO` |
| `tracy` | `profiling_and_accessibility` | `BSD-3-Clause` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/tracy` |
| `PresentMon` | `profiling_and_accessibility` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/PresentMon` |
| `IRIS` | `profiling_and_accessibility` | `BSD-3-Clause` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/IRIS` |
| `limboai` | `gameplay_ai_and_pcg` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/limboai` |
| `recastnavigation` | `gameplay_ai_and_pcg` | `Zlib` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/recastnavigation` |
| `acl` | `animation_and_audio` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/acl` |
| `rhubarb-lip-sync` | `animation_and_audio` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/rhubarb-lip-sync` |
| `ink` | `narrative_and_l10n` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/ink` |
| `YarnSpinner` | `narrative_and_l10n` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/YarnSpinner` |
| `GameNetworkingSockets` | `networking_and_platform` | `BSD-3-Clause` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/GameNetworkingSockets` |
| `nakama` | `networking_and_platform` | `Apache-2.0` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/nakama` |
| `agones` | `networking_and_platform` | `Apache-2.0` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/agones` |
| `ldtk` | `art_and_level_design` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/ldtk` |
| `WaveFunctionCollapse` | `gameplay_ai_and_pcg` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/WaveFunctionCollapse` |
| `Gut` | `ci_and_testing` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/Gut` |
| `Unreal_mcp` | `mcp_bridges` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/Unreal_mcp` |
| `mcp-unreal` | `mcp_bridges` | `Apache-2.0` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/mcp-unreal` |
| `godotsteam` | `networking_and_platform` | `MIT` | `git_submodule` | `permitted_with_separate_valve_steamworks_sdk_license` | `tools/gamedev-ecosystem/godotsteam` |
| `godot-steering-ai-framework` | `gameplay_ai_and_pcg` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/godot-steering-ai-framework` |
| `AltTester-Unity-SDK` | `ci_and_testing` | `GPL-3.0-only` | `git_submodule` | `conditional_gpl3_internal_qa_only_or_paid_pro_license` | `tools/gamedev-ecosystem/AltTester-Unity-SDK` |
| `GameFactory-3A` | `agent_skills` | `Apache-2.0` | `git_submodule` | `permitted_for_framework_audit_per_model_weights` | `tools/gamedev-ecosystem/GameFactory-3A` |
| `Unity-MCP` | `mcp_bridges` | `Apache-2.0` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/Unity-MCP` |
| `scenario-labs-skills` | `agent_skills` | `MIT` | `git_submodule` | `permitted_for_skills_paid_saas_required_for_scenario_mcp` | `tools/gamedev-ecosystem/scenario-labs-skills` |
| `godot-ai` | `mcp_bridges` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/godot-ai` |
| `Terrain3D` | `art_and_level_design` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/Terrain3D` |
| `JoltPhysics` | `physics_and_simulation` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/JoltPhysics` |
| `ozz-animation` | `animation_and_audio` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/ozz-animation` |
| `glsl-studies` | `assets_and_shaders` | `MIT` | `git_submodule` | `permitted` | `tools/gamedev-ecosystem/glsl-studies` |

## Submodule & Git Worktree Hydration Caveats

All **66 Git submodules** (`14` in `tools/3d-pipeline/` + `52` in `tools/gamedev-ecosystem/`) carry `update = none` in [`.gitmodules`](../.gitmodules) while keeping exact `path`, `url`, and `160000` gitlink SHAs intact. Observe these verified hydration and isolation rules across fresh clones and linked worktrees:

- **Windows `core.longpaths=true` Requirement**: Always pass `-c core.longpaths=true` when checking out submodules on Windows. `tools/3d-pipeline/fake-bpy-module` reaches **212-char relative paths** (up to **275+ chars** inside linked worktrees, exceeding Win32 `MAX_PATH` 260); `Unity-MCP`, `gdUnit4`, and `ldtk` also contain deep nested paths that fail checkout without `core.longpaths=true`.
- **`GIT_LFS_SKIP_SMUDGE=1` Requirement**: Four submodules declare `filter=lfs` attributes (`AltTester-Unity-SDK`, `KTX-Software`, `rhubarb-lip-sync`, and `unity-builder`). Always set `GIT_LFS_SKIP_SMUDGE=1` (PowerShell: `$env:GIT_LFS_SKIP_SMUDGE='1'`) before hydrating submodules to avoid Git LFS bandwidth/quota failures and multi-hundred-MB binary blob pulls whenever global `filter.lfs.required=true` is enabled.
- **`update = none` + Explicit `--checkout` Override**: Setting `update = none` across all **66 `.gitmodules` entries** prevents IDE and worktree tools that automatically run `git submodule update --init --recursive` from hanging **60+ minutes** on single-job full-history recursive clones (notably `ml-agents` **3.03 GB** full history and `slang` **22 nested submodules**). To hydrate explicitly in a main checkout or dedicated worktree, pass `--checkout --depth 1 --jobs 8`:
  ```powershell
  $env:GIT_LFS_SKIP_SMUDGE = '1'
  git -c core.longpaths=true submodule update --init --checkout --depth 1 --jobs 8
  ```
- **Disk Footprint & Linked Worktree Isolation**: A full **66-submodule** shallow checkout occupies **~5.0 GB**. Git linked worktrees store private submodule gitdirs inside `.git/worktrees/<wt>/modules/` rather than sharing the main checkout's `.git/modules/`, which blocks `git worktree move` and requires `git worktree remove --force` during cleanup. Inside short-lived linked worktrees, prefer targeted single-submodule hydration (`git -c core.longpaths=true submodule update --init --checkout --depth 1 -- <path>`), `update = none` + `--checkout`, or `--depth 1 --jobs 8` only when full local tooling is required.
- **`never_ship_in_game: true` & Embedded Subcomponent Quarantine**: Every submodule under `tools/` is strictly offline authoring, testing, or reference tooling outside `game/`, enforced by **19 `embedded_subcomponent_guards`** in the manifests and `scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root .`.

## Embedded Subcomponent Quarantines & Third-Party Audit

Permissive submodules can contain nested files, DLLs, sample assets, or optional wrappers under stricter licenses (`LGPL`, `GPL`, `CC-BY-4.0`, `CC-BY-NC`, `MPL-2.0`, `LicenseRef-ETCSLA`, or proprietary SDK boundaries). Both tool manifests declare **19 machine-enforced `embedded_subcomponent_guards`** (6 in `tools/3d-pipeline/manifest.json` across `rust-blender-mcp`, `GarmentCode`, `opencv`, `newton-blender`, & `ppf-contact-solver`; 13 in `tools/gamedev-ecosystem/manifest.json` across `godot-ci`, `unity-builder`, `postprocessing`, `Pixelorama`, `godot-demo-projects`, `KTX-Software`, `IRIS`, `limboai`, `agones`, `godotsteam`, `GameFactory-3A`, and `JoltPhysics`).

- Full per-subcomponent quarantine table and shipping rules: [`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)
- Automated CI enforcement gate: `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --public-share`

## Per-Project Manual Setup & License Acquisition Gates

No commercial licenses, proprietary SDKs, or gated model weights are pre-acquired in this template repository. Because `.gitmodules` sets `update = none` across all **66 entries**, hydrate submodules explicitly with `GIT_LFS_SKIP_SMUDGE=1` and `git -c core.longpaths=true submodule update --init --checkout --depth 1 --jobs 8`, and complete only the manual project gates relevant to your chosen stack at `M0` (full checklist in [`PRODUCTION.md`](../PRODUCTION.md) and [`studio/DEVOPS.md`](../studio/DEVOPS.md)):

- **Google AI Ultra (`Nano Banana` API + `colab` CLI Linux GPU Burst)**: Claim monthly GenAI & Cloud credits in Google AI Studio linked to your billing account (`Always use this billing account`) and point your `GEMINI_API_KEY` project to that billing account for `$0` incremental Stage 0/1 `gemini-nano-banana-2.1` calls; use your active `colab` CLI (`colab-operator` skill) to burst Linux CUDA `pixal3d.cpp`, MIT `SkinTokens`, and native GPU `Kimodo (SOMA)`.
- **Option 3 ON-HOLD Paid 3D APIs (`Hi3D v3.0`, `Meshy 7.5 Pro`, `hy-3d-3.6` TokenHub)**: Remain `"disabled": true` until owner M0 budget sign-off and browser ToS verification (`hi3d.ai/terms` §4.3, `meshy.ai/terms-of-use`, Tencent Cloud TokenHub `TENCENT_TOKENHUB_API_KEY`). Legacy regionally restricted `Hunyuan3D-2` local submodule was removed.
- **Unreal Engine 5.8 Official MCP & EngineWire (`Unreal_mcp`)**: Install UE 5.8 under Epic EULA, enable `Unreal MCP` (`ModelContextProtocol`) + `Editor Toolset` + scoped toolsets (or `All Toolsets` with lazy Tool Search) + `Auto Start Server` (strictly `127.0.0.1`, run `ModelContextProtocol.GenerateClientConfig Gemini`), or EngineWire Fab plugin + `UE_PROJECT_PATH`.
- **GodotSteam & Unity CI (`unity-builder`) / AltTester (`GPL-3.0`)**: Download Valve Steamworks SDK per-project from Steamworks Partner Portal; store `UNITY_LICENSE` in encrypted CI secrets; guard free AltTester Lite strictly behind `#if ALT_TESTER && DEVELOPMENT_BUILD` (strip from release builds) or acquire AltTester Pro.
- **Local Privacy & Runtime Boundaries**: Run `npx playwright install chromium` for web QA; install QuadWild native libs for `QRemeshify`; keep `godot_ai` telemetry disabled (`--disable-telemetry` / `GODOT_AI_DISABLE_TELEMETRY=true`) and exclude `addons/godot_ai` from exports; run `Unity-MCP` in local loopback (`127.0.0.1`) mode and strip `UNITY_MCP_RUNTIME`; keep `GameFactory-3A` on commercial-safe `.safetensors` weights only (block `WooshDFlowModel` / `RMBGModel` / `WorldPlayModel`).

## Evaluated & Rejected Tools (`rejected_and_evaluated`)

Tracked in [`tools/gamedev-ecosystem/manifest.json`](../tools/gamedev-ecosystem/manifest.json) and `scripts/visual_pipeline.py` so contributors do not re-introduce unlicensed, research-only, or superseded tools:

| Tool | Disposition | Reason / Replacement |
|---|---|---|
| `chongdashu/unreal-mcp` | `KEPT_REJECTED_SUPERSEDED` | No `LICENSE` file (All Rights Reserved by default), stale since 2025-04; superseded by UE 5.8 Official MCP, MIT `Unreal_mcp`, and Apache-2.0 `mcp-unreal`. |
| `flopperam/unreal-engine-mcp` | `KEPT_REJECTED_SUPERSEDED` | No free OSS license (transitioned to commercial Aura); superseded by UE 5.8 Official MCP + MIT `Unreal_mcp`. |
| `EPI-LENS` | `KEPT_REJECTED_SUPERSEDED` | Unverified/unmaintained; superseded by BSD-3 `IRIS`, `scripts/shader_vfx_pipeline.py audit-pse`, and UMD PEAT. |
| `grndctrl/godot-skills` | `EVALUATED_SUPERSEDED` | Low adoption / unedited placeholder copyright; superseded by Apache-2.0 `awesome-gamedev-agent-skills`. |
| `CHORD` (`ubisoft/ubisoft-laforge-chord`) | `BLOCKED_RESEARCH_ONLY_NC` | Ubisoft Machine Learning License (`Research-Only NC / Copyleft`) blocks commercial game use; replaced by MIT `Material Maker CLI` (plus MIT `MatFuse`). |
| `mcp-for-blender` & `djeada/blender-mcp-server` (`blender_typed`) | `REMOVED_SUPERSEDED` | Slow Python Blender MCP bridges removed from `.gemini/settings.json` & `.gitmodules`; replaced by Apache-2.0 `EL4CTEO/rust-blender-mcp` (`rust_blender`, 30x faster, 21 typed tools + 200-op atomic undo) + headless `blender_cli`. |
| `Tencent-Hunyuan/Hunyuan3D-2` (local submodule) | `REMOVED_GEO_RESTRICTED` | Community License excludes EU, UK, and South Korea + 1M MAU cap; replaced by mainlined Option 1 MIT `pixal3d.cpp` (`TRELLIS.2-4B` + `Pixal3D`) for `$0` worldwide generation and Option 3 ON-HOLD TokenHub `hy-3d-3.6`. |
| `PartField` / `PartUV`, `nvdiffrast`, `HY-Motion 1.0`, `Kimodo SMPL-X`, `FLUX.2 [klein] 9B`/`[dev]`, `Qwen-Image 2.1`, `IC-Light v2` | `BLOCKED_NC_OR_GEO` | Hard-blocked in `scripts/visual_pipeline.py` & `scripts/asset_pipeline.py`; replaced by Blender SLIM/`xatlas`, `pixal3d.cpp` (`--webp off`), `kimodo-soma`, `flux.2-klein-4b`, `qwen-image-edit-2511`, and `ic-light-v1`. |
| `GodotSteam` (Codeberg), `godot-steering-ai-framework`, `AltTester-Unity-SDK` | `RESCUED_AND_INTEGRATED` *(with boundaries)* | Integrated from active MIT Codeberg upstream / MIT steering lib / strictly internal-QA-guarded `GPL-3.0` AltTester boundary. |
