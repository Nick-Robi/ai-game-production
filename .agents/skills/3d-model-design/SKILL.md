---
name: 3d-model-design
description: Optional MCP-driven 3D model design and engine-integration workflow (Blender MCP / parametric CAD → glTF 2.0 .glb → Godot 4 / Unity 6 / UE 5.8 / Web CLEAR), model-agnostic across all frontier studio providers.
---

# Optional 3D Model Design Workflow (Blender MCP / Open-Asset Base → `.glb`/`.fbx` → Godot 4 / Unity 6 / Unreal Engine 5 `CLEAR`)

Before selecting, installing or using any 3D tool, read the [authoring toolchain and license restrictions](references/authoring-toolchain.txt). Keep `tools/3d-pipeline/`, GPL-3.0 binaries and `bpy` authoring tools outside `game/` and `product/`.

An AI 3D asset is **not done** when a mesh renders in Blender or exports to disk—it is done only when the target game engine (**Godot 4, Unity 6, or Unreal Engine 5**) imports the asset, instances it in an active scene, attaches collision if gameplay needs it, and runs cleanly with zero import or runtime errors (**`CLEAR`**).

Use this **optional, model-agnostic workflow** with any high-reasoning studio model (**Gemini 4** by default per `studio/model_catalog.json`, or any cross-family frontier reasoning/coding provider including Anthropic, OpenAI GPT-6.3 Astra / Codex, and xAI Grok 4.7 via CLI, Antigravity, or studio subagents using `model: inherit`) whenever designing procedural/hard-surface props, parametric CAD mechanisms, modular environment pieces, or prototype 3D assets directly through **local Blender MCP** (never paid Cloud Blender) into **Godot 4**, **Unity 6**, **Unreal Engine 5**, or **Three.js/Web**.

> **Use open-licensed base models and modular kits.** Before modeling generic props, buildings, or anime/stylized bases from scratch, run `scripts/asset_pipeline.py search "<prop>" --provider <curated|all> --category <building|environment|character|prop> [--modular-kit] --license CC0-1.0` (or `catalog query` against `game/assets/asset_catalog.json`), pull/copy a quarantined base model with `scripts/asset_pipeline.py copy <asset_id> --engine <godot|unity|unreal> --as <VariantName>`, normalize modular grids/collisions/LODs via `normalize-kit` (`game/assets/kit_catalog.json`) and mixed-source textures via `normalize-style` (or inspect `.vrm` `meta` for VRoid/anime characters; hard-blocking HoYoverse/ripped/NC `.pmx` models), modify in local Blender to match `PRODUCTION.md`'s pinned reference frame, and run `scripts/asset_pipeline.py verify` so SPDX lineage stays intact.

### Target Engine Import Contracts (strictly inside `game/` per `studio/DEVOPS.md`)
- **Godot 4 (`4.7.2-stable`, `--engine godot`)**: `game/assets/models/<snake_name>/` (or `game/assets/original/` for first-party original meshes) · uncompressed `.glb` (`+Y` up, `1 unit = 1 m`), OpenGL `+Y` normals, `ORM` linear, node collision suffixes `-col`/`-colonly`/`-convcolonly`.
- **Unity 6 (`6000.3+`, `--engine unity`)**: `game/unity/Assets/ThirdParty/<Provider>/Models/<PascalName>/` · `.glb` via free Khronos **`com.unity.cloud.gltfast`** or `.fbx` via `scripts/asset_pipeline.py convert ... --engine unity` (`1 unit = 1 m`, OpenGL `+Y` normals, URP/HDRP Mask Map or glTFast `ORM`), prefab primitive/convex `MeshCollider`.
- **Unreal Engine 5 (parity, `--engine unreal`)**: `game/unreal/Content/ThirdParty/<Provider>/Models/SM_<PascalName>/` · `.glb` via UE5 built-in **Interchange glTF** (auto-scales `1 m -> 100 cm` and flips `+Y -> -Y` normals) or `.fbx` via `scripts/asset_pipeline.py convert ... --engine unreal` (`100x` cm scale, DirectX `-Y` normals), `SM_`/`SK_` prefixes and `UCX_<Mesh>_00` collision hulls.
- **2026 Canonical Stage 0–5 Non-Redundant Route Split** (load `../ai-pipeline-artist/references/option1-ai-3d-pipeline.md` for full Stage 0–11 CLI commands + `colab` CLI GPU burst; run `python scripts/studio_orchestrator.py route-pipeline --pipeline 3d-prop` or `3d-character` — **pick EXACTLY ONE Stage 1 route; never run overlapping generators**):
  - **Route A — Hard-Surface / Modular Props, Parametric CAD & Rigid Architecture (Code-First in Blender/CAD, exact metrics)**: Use headless `bpy` + `Geometry Script` (`tools/3d-pipeline/geometry-script`) + `blender-hardsurface-modeling` for ruler-measurable props, enterable buildings, weapons, furniture, and vehicles. For millimeter-accurate mechanisms, hinges, clasps, or mechanical weapons (not subject to Meta `DINOv3 §1(b)(v)`), use **`CadQuery`** (`v2.8.0`), model-agnostic **`text-to-cad`** (`cad==0.11.30`, `skills/cad` only), or headless **`FreeCAD`** (`26.3`, outside `game/`) -> Blender 5.2+/5.3 UV/bake (see `references/authoring-toolchain.txt`). Author flat `0°`-pitch orthos, lock numeric dimension tables, enforce `~38°` sharp creases + `WEIGHTED_NORMAL` (`keep_sharp=True`), and keep one part per `.py` script.
  - **Route B — Single-Image Watertight Sculpt**: Use global **`image-to-sculpt`** (`i2s.py`: measured against photo normals/depth/silhouette with Blender replay) for figurines, stylized statues, and hero organic bases, then pass character clay and sculpt reviews before Stage 2 for any deforming character.
  - **Route C — Organic & Anime Characters, Creatures & Multi-Part Props (Mainlined Option 1 + Mandatory Blender 5.2+/5.3 Cleanup)**: Run Stage 0 (`gemini-nano-banana-2.1` or local Apache-2.0 `FLUX.2-klein-4B`/`Qwen-Image-Edit-2511`/`IC-Light v1` + MIT `BiRefNet` -> `scripts/visual_pipeline.py audit-reference`), then generate via **Mainlined Option 1 `raven38/pixal3d.cpp` (MIT C++/GGML `TRELLIS.2-4B` & 4-view `Pixal3D`, always `--webp off`, zero NC `nvdiffrast`/`BRIA RMBG`)** — or MIT **`PartCrafter`** strictly via a clean `PartCrafterPipeline` wrapper (`allow_patterns=["*.json","*.safetensors"]`, explicit `--num_parts`; **BAN** stock `wgsxm/PartCrafter` `inference_partcrafter.py`, `--part_suggest`/`--style_transfer`, and 3D-FRONT `PartCrafter-Scene`) for non-enterable multi-part props. Texture via **Material Maker CLI (MIT)** / **ArmorPaint (Zlib)** / **MaterialX (Apache-2.0)** / **MatFuse (MIT)** + Blender SLIM/`TexTools`/`xatlas` (**never** NC `PartField`/`PartUV`, `CHORD`, `ml-sharp`, or pickle-only `sam-3d-body`); **`MPFB2`** (`GPL-3.0` addon outside `game/`, `CC0-1.0` outputs) complements `humanoit-cleanroom`. **Option 3 ON-HOLD (M0 Paid Opt-In):** `Hi3D v3.0`, `Meshy 7.5 Pro`, `hy-3d-3.6` (`hunyuan3d_specialist`), `Rodin Gen-2` (`tripo-free` non-shipped greybox only). Always run Blender 5.2+/5.3 cleanup (`QRemeshify` quad retopo, raw Cycles Stage 6 Normal/AO/Curvature/ID + linear `ORM` bake **without** `OIDN` — reserve `OIDN` strictly for beauty/turntable renders, `[30–240 sRGB]` delight, `record-provenance`, `ingest-local --ai-generated`, `legal-brief`). Meta `DINOv3 §1(b)(v)` bars firearms/military assets on `pixal3d.cpp`/`TRELLIS.2` (use Route A CAD/Blender or Option 3). See `references/authoring-toolchain.txt` for exact pins and guards.
    - **Route D — Hard-Surface / Parametric / Greybox (Zero-GPU Fast Authoring)**: Use **Sculta** (formerly Forma) (`.agents/plugins/forma-mcp`, `GPL-3.0-or-later` outside `game/`) or **Manifold (`manifold3d`, Apache-2.0)** -> `xatlas` UV2 -> `glTF-Transform`/`gltfpack`. **Blender 5.2+ remains mandatory** for organic sculpt, quad retopo, seam UVs, high-to-low baking, rigging, `ARKit 52` blendshapes, and animation.
    - **Route E — Photogrammetry & 3DGS Reference/Vista Capture (Offline Optional)**: **`COLMAP`** -> **`Brush`** -> **`SuperSplat`** (outside `game/`, property/privacy release required; raw `.ply` splats are not rigged/collidable game meshes; **`ml-sharp`** hard-blocked). See `references/authoring-toolchain.txt`.
  - **Stage 2 (Characters) — Hybrid Part Retopo, Cloth & Hair Physics**: Run `python scripts/character_retopo_pipeline.py retopo <sculpt.glb> <candidate.glb> --engine <godot|unity|unreal|web|custom>` (part segmentation + `QRemeshify`/`quadriflow_remesh`/QEM + tilted-ellipsoid face normals + optional post-approval `TEXCOORD_1` `remap-uv1`). See [Cloth & Hair Physics Pipeline](references/cloth-and-hair-physics-pipeline.md) for Newton VBD (`ac9_cloth_sim`), NeDO (`newton-blender`), ZOZO `ppf-contact-solver`, and Blender 5.2+ XPBD (`blender-simulation` / `blender-clothing` / `blender-hair-grooming`). Model, drape, and rig garments/hair **separately** from base bodies.
  - **Stage 2 (Static Architecture & Props) — Surface-to-Artist-Mesh Contract**: Reserve AI-3D for sculptural ornaments/reliefs/monuments (never rigid/enterable walls) and retopo guiding surfaces via `QRemeshify`/`QuadWild-BiMDF`/`quadriflow_remesh` (fallback `gltfpack -si`) behind `surface -> artist_mesh(vertex_budget <= 20K, topology, region_mask)`. Apply `~38°` sharp creases + `WEIGHTED_NORMAL` (`keep_sharp=True`) and suppress synthetic albedo micro-normals (`0.0–0.15`) on flat stylized surfaces. Enforce **Gate 0** (`0°`-pitch delighted orthos) -> **Gate 1** (untextured 5-view grey-clay check) -> **Gate 2** (engine look-dev + `blender-asset-qa`), and region-masked `(K, 15% R, U\R)` local repairs (`Kiln` `arXiv:2611.37349` static watchlist only; hard-block `.pt`/`.pth`/NC `nvdiffrast` `LATO.2`, `SQuadGen`, `MeshFlow`).
  - **Mandatory Pre-Export QA & Grading (Stages 4–5)**: Prefer `rust_blender` (`--exec guarded`) for live ops and `blender_cli` for headless ops. Run `blender-asset-qa` (`qa_check.py --profile game`), pipe into `scripts/grading_rubric.py audit-qa-json <qa.json> --domain <realistic_3d_humanoid|stylized_3d_character|3d_prop_environment>`, and gate sign-off with cross-family `scripts/grading_rubric.py evaluate <grade.json>` (`< 3.0` critical defect cap; `< 5.0` **`DISCARD` + `$deep-research`**).

> Studio MCP bridges live in [`.gemini/settings.json`](../../../.gemini/settings.json) (`rust_blender`, `playwright`) and opt-in `.agents/plugins/*` (`blender-studio`, `forma-mcp`, `godot-mcp`, `unity-mcp`, `unity-rql-local`, `unreal-mcp`, plus ON-HOLD Option 3 `meshy-mcp` & `hi3d-mcp`). Authoring-only 3D pipeline repositories and pinned commit/license entries live in `tools/3d-pipeline/manifest.json` (initialize submodules via `git -c core.longpaths=true submodule update --init --checkout --depth 1 -- tools/3d-pipeline/<name>`).

## Character sculpt and surface reviews

Before character work, follow every [mandatory review stop](references/character-review.md) in order.

## Raw Starting Material
- Start from `PRODUCTION.md`'s locked target engine + `1 unit = 1 m` scale contract, `level_designer`/`systems_designer`'s bare bounding-box/collision clearances (`W × D × H m`), `art_director`'s pinned `M0` reference frame and master `OKLCH`/sRGB palette, and either a clean quarantined CC0 base mesh (`assets_quarantine/`) or untextured primitive blockout—never starting from ungrounded high-poly AI meshes or arbitrary editor proportions.
- Refuse to export or stage any mesh with unapplied object transforms, missing collision specification, or unverified SPDX/AI provenance.

## Unprompted Expert Practices
- **Place a `1.8 m` Scale Mannequin & Check Flat-Black Silhouettes Before Detailing**: Drop a standard player-height reference box beside every prop/module and inspect pure silhouette readability at gameplay camera distance before adding bevels or surface detail.
- **Audit Backface Orientation, Non-Manifold Edges & Zero-Area Faces in Blender First**: Enable Face Orientation overlay / `bmesh` manifold checks so inverted normals, loose vertices, and internal z-fighting faces never sneak into `.glb` exports.
- **Verify Dielectric Albedo & Linear `ORM` Inside a Neutral `0.18` Greyball Rig**: Inspect every PBR material under calibrated neutral lighting (`[30–240 sRGB]` dielectric ceiling) so overdriven preview lamps never hide crushed blacks or blown whites.
- **Run a Clean-Cache Engine Import Check After Export**: Confirm the exported `.glb` imports silently on a fresh import cycle with exact meter bounds, zero stray lights/cameras, and clean collision envelopes before declaring `CLEAR`.

---

## 1. Cross Out the Three Pipeline Myths First

1. **Myth 1 — *"If it looks good in Blender, the engine will be fine."***
   - Engines import *something*, not automatically *playable metrics*. Playable means `1 unit = 1 meter`, `+Y` up export, deliberate pivot/origin placement, applied location/rotation/scale and modifiers, clean node names, zero stray lights/cameras in the export selection, and opening the running scene.
2. **Myth 2 — *"FBX is required."***
   - For Godot 4 and modern cross-platform runtimes, **glTF 2.0 binary (`.glb`)** is the default standard: a single self-contained binary with packed PBR materials and zero broken texture paths. Reserve `.fbx` strictly for legacy proprietary rig pipelines that explicitly require it.
3. **Myth 3 — *"The agent must build everything inside the engine editor GUI."***
   - Text-native scene and script files (`*.tscn`, `*.gd` in Godot) let a Gemini agent author scene instancing and gameplay wiring directly on disk, using **Blender MCP** for mesh/material authoring and **Godot MCP** (or headless CLI runs) to launch the scene and inspect `print()` + error logs alongside multi-angle viewport renders.

---

## 2. MCP Tooling & Cloned Local 3D Pipeline Stack (`tools/3d-pipeline/`)

Install `@el4cteo/rust-blender-mcp@0.6.0` (Apache-2.0) in an isolated authoring environment for Blender 5.2+/5.3. Put its executable first on `PATH`, then run `rust-blender-mcp install` and `rust-blender-mcp doctor`. Launch with `rust-blender-mcp --exec guarded`. Project `.gemini/settings.json` stays lean (`rust_blender` `--exec guarded` + `playwright`), while `blender_cli`, engine bridges (`godot-mcp`, `unity-mcp`, `unreal-mcp`), `forma-mcp`, and Option 3 ON-HOLD (`meshy-mcp`, `hi3d-mcp`) stay opt-in under `.agents/plugins/*`.

---

## 3. Five-Act Timed Execution Route (~90-Minute Budget)

### Act 0 — Boot (`0:00–0:10` · Goal: *Tools answer, not art*)
Verify the bridge in exact order before modeling a single polygon (if any step fails, **fix the socket first—never start modeling blind**):
1. **Blender check**: Query `scene_info` to confirm live object readback and verify viewport screenshot/look capture works.
2. **Engine check**: Confirm the Godot/engine project opens and a trivial run emits a recognizable `print()` line with clean logs.
3. **Folder & provenance contract**: Confirm `game/assets/models/` exists for `.glb` outputs and a non-markdown/manifest attribution ledger (e.g., `THIRD_PARTY_NOTICES` or JSON asset manifest per `GEMINI.md` `Docs: forbidden` rules) is ready if external CC/licensed textures or meshes are used.
4. **Baseline save**: Save both the working `.blend` source and the engine project.

### Act I — Brief Like a Split (`0:10–0:25` · 15 min)
Lock every numeric constraint up front, and require the **Gemini agent to echo the brief back before modeling**:
- **Gameplay role**: Decoration, Destructible, Interactive prop, Modular kit piece, or Character proxy.
- **Dimensions & scale**: Exact bounding box in meters (`W × D × H m`, `1 unit = 1 m`) matched to `PRODUCTION.md` and `level_designer` / `systems_designer` metrics.
- **Polygon, PBR & extension budget**: Max triangles (`<= N tris`), shading/palette anchored to `art_director`'s pinned reference frame, glTF 2.0 Metallic-Roughness energy bounds (dielectric baseColor `[30–240 sRGB]`, linear `ORM` channel packing `R=Occlusion, G=Roughness, B=Metallic`), and ratified Khronos extensions (`KHR_materials_emissive_strength`, `KHR_materials_ior`, `KHR_materials_specular`, `KHR_materials_unlit`) where applicable.
- **Pivot / origin**: Explicit anchor (e.g., bottom-center `z = 0` in Blender → `y = 0` on export for floor props; hinge axis for doors).
- **Export target**: `game/assets/models/<Asset_Name>.glb` (`+Y` up, selection only).
- **Collision & `CLEAR` gate**: Required collider (`none`, engine `BoxShape3D`/capsule/convex hull, or Godot 4 native DCC node suffixes `-col`, `-convcol`, `-colonly`, `-convcolonly`, `-noimp`) and exact runtime pass condition.

### Act II — Blender & CLI Validation Segment (`0:25–0:50` · 25 min)
Execute in strict sequence:
1. `Inspect scene -> Blockout primary proportions -> Score orthographic silhouette IoU -> Refine big-medium-small forms (Geometry Script / GarmentCode / QRemeshify / TexTools) -> Assign calibrated PBR/stylized materials`.
2. **Multi-angle look & silhouette-fit check**: Capture multi-angle **solid + wireframe** orthographic renders (via headless `bpy`, `rust_blender` wireframe/clay/UV/face-orientation diagnostics, `blender_cli` `get_local_render_as_image_for_cli`, or `BlenderProc`) and score front/side/back silhouette masks against the orthographic concept sheet with **`python scripts/visual_pipeline.py audit-silhouette <render_front.png> <concept_front.png> --min-iou 0.85 --align-bbox`** (add **`--fill-holes`** when scoring against closed black-ink line-art or white-garment concept sheets on white paper; track block-in `~0.50` up to final `>= 0.85–0.92` IoU before detailing); verify pinned-reference palette alignment, bevel/outline read, and clean quad/manifold topology.
3. **Export prep & Stage 6 Cycles Bake (MANDATORY for AI meshes)**: For `pixal3d.cpp` (`--webp off`, which exports `baseColor` + `metallicRoughness` only) or sculpted meshes, bake tangent Normal, AO, Curvature, Color ID, and linear `ORM` (`R=AO, G=Roughness, B=Metallic`) via Blender Cycles / `TexTools-Blender`; set pivot/origin `(0,0,0)`, apply Location/Rotation/Scale + active modifiers, verify outward face normals, name any DCC-authored collision/helper nodes (`-colonly`, `-convcolonly`, `-noimp`), and exclude all cameras/lights from the selection.
4. **Export & CLI validation gate**: Export **selection only** as `.glb` (`+Y` up, PNG textures — NEVER `EXT_texture_webp` on Godot/Unity/UE5) to `game/assets/models/<Asset_Name>.glb`. Validate schema and budget integrity via **`npx @gltf-transform/cli validate`** (`npx.cmd` on Windows PowerShell, wrapping Khronos `gltf-validator` with zero errors) and **`npx @gltf-transform/cli inspect`**. When optimizing `.glb` bundles via **`gltfpack` v1.3** (`-kn -km -ke`, `-tu normal,attrib -tc color`), decode Draco inputs first via `@gltf-transform/cli copy` and use engine-safe presets from [export presets and dispatch template](references/export-presets-and-prompt.md) (never run `gltfpack` on `.vrm` avatars, never emit `EXT_texture_webp` for Godot/Unity/UE5, and never pass `-cz`/`-ce khr` for Unity `glTFast`).
   Stop Blender iteration once the validated `.glb` is on disk, triangle count and meter bounds are reported, and solid+wireframe captures pass.

### Act III — Target Engine Segment (`0:50–1:20` · 30 min · Godot 4 / Unity 6 / UE 5.8 / Three.js / Custom)
1. Confirm `res://assets/models/<Asset_Name>.glb` (under `game/`) is imported cleanly in the project filesystem.
2. Instance the asset into the active gameplay or greybox test scene (`.tscn` / prefab).
3. Verify or attach the specified collision shape (`BoxShape3D`, capsule, simplified convex shape, or imported `-colonly`/`-convcolonly` hull—never raw high-poly trimesh on dynamic props).
4. Launch the scene via Godot MCP or headless/CLI runner, read `print()` + debugger/import logs, and resolve any scale, missing-material, or script errors.
5. Record asset path, triangle count, meter bounds, and provenance/license entries (`policy_analyst` audit trail) if external sources contributed.

### Act IV — `CLEAR` Gate (`1:20–1:30` · 10 min)
- **External Ground-Truth Oracles (Neither AI Nor Owner)**: Binary Khronos glTF 2.0 schema & geometry validators (**`npx @gltf-transform/cli validate <asset.glb>`** + **`inspect`**), pixel-level PBR/POT/silhouette/provenance audits (**`python scripts/visual_pipeline.py audit-image <tex.png> --check-pbr-albedo --check-pot`**, **`python scripts/visual_pipeline.py audit-silhouette <render.png> <concept.png> --min-iou 0.85 --align-bbox`**, **`python scripts/visual_pipeline.py verify --require-c2pa`**, and **`python scripts/asset_pipeline.py verify`**), real engine headless import & link checks (**`python scripts/engine_qa_pipeline.py verify-godot`** / **`verify-unity`** and **`diff-frames`** reference parity), and physical-GPU `RenderDoc`/`PIX` draw-call & overdraw captures (open until profiled on target hardware).

Mark the asset **`CLEAR`** only when all six conditions hold:
- [ ] **Meters & Schema OK**: Bounding-box dimensions match the brief in-engine (`1 unit = 1 m`) and `npx @gltf-transform/cli validate` reports zero errors.
- [ ] **GLB path & PBR OK**: Self-contained `.glb` sits at the canonical `game/assets/models/` path with valid linear `ORM` / sRGB flags passing `scripts/visual_pipeline.py audit-image --check-pbr-albedo --check-pot`.
- [ ] **Instanced OK**: Node is live inside a version-controlled scene.
- [ ] **Collision OK**: Collider matches gameplay clearances (verified by `level_designer` / `systems_designer` / `qa_lead` where interactive).
- [ ] **Run quiet OK**: Scene boots and runs with zero import warnings, shader compilation errors, or runtime stack traces (`scripts/engine_qa_pipeline.py verify-godot`/`verify-unity`).
- [ ] **Provenance & reference-frame parity OK**: External/AI provenance passes `scripts/asset_pipeline.py verify` / `scripts/visual_pipeline.py verify`, and `scripts/engine_qa_pipeline.py diff-frames` + `art_director` capture confirms in-engine look.

---

## 4. Reusable Model-Agnostic Dispatch Prompt Template

Use the copy-paste `SPEEDRUN CLEAR` brief in [export presets and dispatch template](references/export-presets-and-prompt.md).

- **Modular Character Pipeline & Pinned Extensions**: See `references/authoring-toolchain.txt`, [Clean-Room REA & Dressmaker Math](references/cleanroom-rea-and-dressmaker-math.md), [Anti-Clipping 28 Rules & 11 Cloth Tests](references/anti-clipping-28-rules-and-11-tests.md), and `tools/*/manifest.json` for modular character schemas/workers (`humanoit-cleanroom`, `skeleton_canonical_56.py`, `vrm1_rig_guards.py`, `character_studio/*`) and all 31 pinned authoring-time 3D tools (`rust-blender-mcp`, `pixal3d.cpp`, `partcrafter`, `cadquery`, `text-to-cad`, `freecad`, `mpfb2`, `material-maker`, `armorpaint`, `materialx`, `oidn`, `three-gpu-pathtracer`, `model-viewer`, `colmap`, `brush`, `supersplat`, `glTF-Transform`, `meshoptimizer`, `glTF-Validator`, `GameFactory-3A`, `scenario-labs-skills`, and Option 3 ON-HOLD).
