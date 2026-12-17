---
name: 3d-model-design
description: Optional MCP-driven 3D model design and engine-integration workflow (Blender MCP -> glTF 2.0 .glb -> Godot 4 / engine scene CLEAR) using Gemini models.
---

# Optional 3D Model Design Workflow (Blender MCP / Open-Asset Base → `.glb`/`.fbx` → Godot 4 / Unity 6 / Unreal Engine 5 `CLEAR`)

Before selecting, installing or using any 3D tool, read the [authoring toolchain and license restrictions](references/authoring-toolchain.txt). Keep `tools/3d-pipeline/`, GPL-3.0 binaries and `bpy` authoring tools outside `game/`.

An AI 3D asset is **not done** when a mesh renders in Blender or exports to disk—it is done only when the target game engine (**Godot 4, Unity 6, or Unreal Engine 5**) imports the asset, instances it in an active scene, attaches collision if gameplay needs it, and runs cleanly with zero import or runtime errors (**`CLEAR`**).

Use this **optional workflow** with high-reasoning **Gemini** models (e.g., Gemini Pro / Gemini 4 via Gemini CLI, Antigravity, or studio subagents using `model: inherit`) whenever designing procedural/hard-surface props, modular environment pieces, or prototype 3D assets directly through **local Blender MCP (`$0`—never paid Cloud Blender)** into **Godot 4**, **Unity 6**, or **Unreal Engine 5**.

> **Bootstrapping from open-licensed base models & modular kits (`$0`):** Before modeling generic props, buildings, or anime/stylized bases from scratch, run `scripts/asset_pipeline.py search "<prop>" --provider <curated|all> --category <building|environment|character|prop> [--modular-kit] --license CC0-1.0` (or `catalog query` against `game/assets/asset_catalog.json`), pull/copy a quarantined base model with `scripts/asset_pipeline.py copy <asset_id> --engine <godot|unity|unreal> --as <VariantName>`, normalize modular grids/collisions/LODs via `normalize-kit` (`game/assets/kit_catalog.json`) and mixed-source textures via `normalize-style` (or inspect `.vrm` `meta` for VRoid/anime characters; hard-blocking HoYoverse/ripped/NC `.pmx` models), modify in local Blender to match `PRODUCTION.md`'s pinned reference frame, and run `scripts/asset_pipeline.py verify` so SPDX lineage stays intact.

### Target Engine Import Contracts (strictly inside `game/` per `studio/DEVOPS.md`)
- **Godot 4 (`4.7.2-stable`, `--engine godot`)**: `game/assets/models/<snake_name>/` (or `game/assets/original/` for first-party original meshes) · uncompressed `.glb` (`+Y` up, `1 unit = 1 m`), OpenGL `+Y` normals, `ORM` linear, node collision suffixes `-col`/`-colonly`/`-convcolonly`.
- **Unity 6 (`6000.3+`, `--engine unity`)**: `game/unity/Assets/ThirdParty/<Provider>/Models/<PascalName>/` · `.glb` via free Khronos **`com.unity.cloud.gltfast`** or `.fbx` via `scripts/asset_pipeline.py convert ... --engine unity` (`1 unit = 1 m`, OpenGL `+Y` normals, URP/HDRP Mask Map or glTFast `ORM`), prefab primitive/convex `MeshCollider`.
- **Unreal Engine 5 (parity, `--engine unreal`)**: `game/unreal/Content/ThirdParty/<Provider>/Models/SM_<PascalName>/` · `.glb` via UE5 built-in **Interchange glTF** (auto-scales `1 m -> 100 cm` and flips `+Y -> -Y` normals) or `.fbx` via `scripts/asset_pipeline.py convert ... --engine unreal` (`100x` cm scale, DirectX `-Y` normals), `SM_`/`SK_` prefixes and `UCX_<Mesh>_00` collision hulls.
- **2026 Canonical Stage 0–5 Non-Redundant Route Split** (load `../ai-pipeline-artist/references/option1-ai-3d-pipeline.md` for full Stage 0–11 CLI commands + `colab` CLI GPU burst; run `python scripts/studio_orchestrator.py route-pipeline --pipeline 3d-prop` or `3d-character` — **pick EXACTLY ONE Stage 1 route; never run overlapping generators**):
  - **Route A — Hard-Surface / Modular Props (Code-First in Blender, `$0`, exact metrics)**: Use modular headless `bpy` + `Geometry Script` (`tools/3d-pipeline/geometry-script`) + global `blender-hardsurface-modeling` for anything measurable with a ruler—props, weapons, furniture, vehicles, modular buildings, and parametric trims/logos. Author flat orthographic 3-view references, lock numeric dimension tables before writing geometry, and keep one part per `.py` script for deterministic full rebuilds.
  - **Route B — Single-Image Watertight Sculpt**: Use global **`image-to-sculpt`** (`i2s.py`: measured against photo normals/depth/silhouette with Blender replay) for figurines, stylized statues, and hero organic bases, then pass character clay and sculpt reviews before Stage 2 for any deforming character.
  - **Route C — Organic & Anime Characters/Creatures (Mainlined Option 1 + Mandatory Blender 5.2+/5.3 Cleanup)**: Run Stage 0 (`gemini-nano-banana-2.1` via Google AI Ultra credits or local Apache-2.0 `FLUX.2-klein-4B`/`Qwen-Image-Edit-2511`/`IC-Light v1` + MIT `BiRefNet` -> `scripts/visual_pipeline.py audit-reference`), then generate via **Mainlined Option 1 `raven38/pixal3d.cpp` (MIT C++/GGML running `TRELLIS.2-4B` & 4-view `Pixal3D`, always `--webp off`, zero NC `nvdiffrast`/`BRIA RMBG 2.0`, local RTX 5080 or `colab` CLI Linux GPU burst)** + **Material Maker CLI (MIT)**/**MatFuse** + Blender SLIM/`TexTools`/`xatlas` (MIT) (**never** NC `PartField`/`PartUV` or `CHORD`). **Option 3 ON-HOLD (M0 Paid Opt-In):** `Hi3D v3.0`, `Meshy 7.5 Pro`, `hy-3d-3.6` TokenHub (`hunyuan3d_specialist`), or `Rodin Gen-2` (reserve **`tripo-free` `$0` Free tier** strictly for non-shipped greybox stand-ins). Always run Blender 5.2+/5.3 cleanup (weld loose shells, `QRemeshify` quad retopo, mandatory Cycles Stage 6 Normal/AO/Curvature/ID + linear `ORM` bake, `[30–240 sRGB]` delight, `record-provenance`, `ingest-local --ai-generated`, and `legal-brief --format markdown`). *License alerts*: Meta `DINOv3 §1(b)(v)` bars firearms/military assets on `pixal3d.cpp`/`TRELLIS.2` (use Route A Blender `Geometry Script` or Option 3); legacy local `Hunyuan3D-2` submodule was removed due to EU/UK/SK exclusions.
    - **Route D — Hard-Surface / Parametric / Greybox (Zero-GPU Fast Authoring)**: Use **Forma** (opt-in `.agents/plugins/forma-mcp`, `GPL-3.0-or-later` authoring-only binary outside `game/` providing zero-GPU 4-view PNGs + Forma-Pipe semantic modeling) or **Manifold (`manifold3d`, Apache-2.0)** -> `xatlas` UV2 -> `glTF-Transform`/`gltfpack` for fast parametric props, hard-surface kits, and greybox shells. **Blender 5.2+ remains mandatory** for organic sculpt, quad retopo, seam UVs, high-to-low baking, rigging, `ARKit 52` blendshapes, and animation.
  - **Stage 2 — Hybrid Part Retopo, Model-First Face Polish, Cloth & Hair Physics (Separate from Base Body)**: For AI-generated characters, run `python scripts/character_retopo_pipeline.py retopo <sculpt.glb> <candidate.glb> --engine <godot|unity|unreal|web|custom>` (sanitization + part segmentation + `QRemeshify` / `quadriflow_remesh` / QEM routing + model-first tilted-ellipsoid face normals without destructive cage Shrinkwrap + only after retopo approval, separate optional `TEXCOORD_1` `remap-uv1`). See [Cloth & Hair Physics Pipeline](references/cloth-and-hair-physics-pipeline.md) for NVIDIA Newton VBD (`ac9_cloth_sim`), NVIDIA NeDO (`newton-blender`), ZOZO `ppf-contact-solver` (cloth + hair rods), and Blender 5.2+ XPBD `Cloth Dynamics (Experimental)` / `Hair Dynamics` (`blender-simulation` / `blender-clothing` / `blender-hair-grooming`). Always model, drape, and skeleton garments/hair **separately** from base character bodies.
  - **Mandatory Pre-Export QA & Market-Calibrated Grading (Stages 4–5)**: Prefer **`rust_blender`** (`rust-blender-mcp --exec guarded`, Apache-2.0, 21 typed tools + 200-op atomic batch) for interactive/scene ops and `blender_cli` for headless saved-file ops. Run global **`blender-asset-qa`** (`qa_check.py --profile game` + multi-angle solid/wire renders), pipe into **`python scripts/grading_rubric.py audit-qa-json <qa.json> --domain <realistic_3d_humanoid|stylized_3d_character|3d_prop_environment>`**, and gate final sign-off with independent cross-family **`python scripts/grading_rubric.py evaluate <grade.json>`** (*GTA VI* / *Infinity Nikki* / *Cyberpunk 2077* `10/10` anchor; `< 3.0` critical defect cap; `< 5.0` mandatory **`DISCARD` + `$deep-research` redesign**).

> Studio MCP bridges live in [`.gemini/settings.json`](../../../.gemini/settings.json) (`rust_blender`, `playwright`) and opt-in `.agents/plugins/*` (`blender-studio`, `forma-mcp`, `godot-mcp`, `unity-mcp`, `unity-rql-local`, `unreal-mcp`, plus ON-HOLD Option 3 `meshy-mcp` & `hi3d-mcp`). Authoring-only 3D pipeline repositories and pinned commit/license entries live in `tools/3d-pipeline/manifest.json` (initialize submodules via `git submodule update --init --depth 1`).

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

Install **`rust-blender-mcp`** (`v0.5.0+`, Apache-2.0) and verify against Blender 5.2+/5.3:

```bash
npm i -g @el4cteo/rust-blender-mcp
rust-blender-mcp install
rust-blender-mcp doctor
```

Project `.gemini/settings.json` stays lean (`rust_blender` + `playwright`), while headless saved-file `blender_cli`, engine bridges (`godot-mcp`, `unity-mcp`, `unreal-mcp`), and ON-HOLD Option 3 paid APIs (`meshy-mcp`, `hi3d-mcp`) stay opt-in under `.agents/plugins/*`:

```json
{
  "mcpServers": {
    "rust_blender": {
      "command": "rust-blender-mcp",
      "args": ["--exec", "guarded"]
    },
    "playwright": {
      "command": "npx",
      "args": ["-y", "@playwright/mcp@0.0.86", "--headless"]
    }
  }
}
```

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
4. **Export & CLI validation gate**: Export **selection only** as `.glb` (`+Y` up, PNG textures — NEVER `EXT_texture_webp` on Godot/Unity/UE5) to `game/assets/models/<Asset_Name>.glb`. Validate schema and budget integrity via **`npx @gltf-transform/cli validate`** (`npx.cmd` on Windows PowerShell, wrapping Khronos `gltf-validator` with zero errors) and **`npx @gltf-transform/cli inspect`**. When optimizing `.glb` bundles via **`gltfpack` v1.3** (`zeux/meshoptimizer` MIT on `PATH`, statically compiling Basis Universal KTX2 `-tc`/`-tu` and `libwebp` `-tw` with no external `basisu`/`toktx`), always pass **`-kn -km -ke`** on rigged/scripted/metadata assets (prevents node merging, name stripping, and `extras` loss), split texture compression with **`-tu normal,attrib -tc color`** to prevent normal/ORM banding, build LOD chains with **`-si R -se 0.02 -slb`** (or `-sp`), emit QA telemetry with **`-r report.json`**, and decode Draco inputs first via **`npx @gltf-transform/cli copy`** (since `gltfpack` rejects `KHR_draco_mesh_compression`):
   - **Three.js r187 / Web**: `gltfpack -i in.glb -o out.glb -cc -kn -km -ke -tc color -tu normal,attrib -tl 2048` (`-cz` works in r187; prefer KTX2 over `-tw` WebP for WebGPU/WebGL2 VRAM; requires `GLTFLoader.setMeshoptDecoder(MeshoptDecoder)` + `KTX2Loader`).
   - **Unity 6 + `com.unity.cloud.gltfast` (6.2.0)**: `EXT_meshopt_compression` ONLY (**NEVER** `-cz` / `-ce khr`, **NO** `-tw` WebP); requires `com.unity.meshopt.decompress` (`MESHOPT`) for `-c`/`-cc` and `com.unity.cloud.ktx` (`KTX_UNITY`) for `-tc`/`-tu` (otherwise `-kn -km -ke` quantization-only or `-noq -kn -km -ke`). **NEVER run `gltfpack` on `.vrm` / UniVRM avatars** (strips `VRM`/`VRMC_vrm` extensions).
   - **Godot 4**: `gltfpack -i in.glb -o out.glb -noq -kn -km -ke` (core `GLTFDocument` lacks native meshopt and required quantization, and rejects `EXT_texture_webp`).
   - **Unreal Engine 5 (5.3+)**: `gltfpack -i in.glb -o out.glb -noq -kn -km -ke` (max compatibility; omit `-c`/`-cc` for quantization only since native Interchange lacks meshopt unless third-party glTFRuntime is installed, and rejects `EXT_texture_webp`).
   - **Custom (`C++/Rust/wgpu/SDL3`)**: `gltfpack -i in.glb -o out.glb -cc -kn -km -ke -tc color -tu normal,attrib` when linking `meshoptimizer`/`libktx`, or `-noq -kn -km -ke` with `ozz-animation` / `ACL` + `JoltPhysics` convex hulls.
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

## 4. Reusable Gemini Dispatch Prompt Template

```text
SPEEDRUN CLEAR — Blender -> Godot. Echo this brief before modeling.

Prop: <Asset_ID, e.g., Crate_SciFi_01> for <Godot 4 / target engine> (<gameplay role + collision need>).
Size <W x D x H> m; <= <N> tris; <PBR [30-240 sRGB] / ORM & subject-derived palette anchored to reference frame>.
Origin <bottom center / hinge>; apply loc/rot/scale; no lights/cameras in export set.
Export SELECTION as GLB (+Y up) to game/assets/models/<Asset_ID>.glb and pass npx @gltf-transform/cli validate with 0 errors.

Capture multi-angle solid+wireframe in Blender; report exact tris and meter bounds.
In Godot: confirm import, instance into the active gameplay scene,
attach <Box/primitive/convex or -convcolonly> collision as appropriate, run the project, read debug output,
and fix any import/runtime errors. Record provenance in THIRD_PARTY_NOTICES if external assets were used.

Do not stop at Blender. CLEAR = validated GLB + instanced node + collision + quiet run.
```

- **Pinned Studio & Ecosystem Extensions (`tools/3d-pipeline/manifest.json`, `tools/gamedev-ecosystem/manifest.json`)**: `rust-blender-mcp` (Apache-2.0 `rust_blender`), `pixal3d.cpp` (MIT `$0` Option 1 mainline; Meta `DINOv3 §1(b)(v)` bars firearms/military assets), `tools/gamedev-ecosystem/glTF-Transform` (MIT), `tools/gamedev-ecosystem/meshoptimizer` (MIT), `tools/gamedev-ecosystem/glTF-Validator` (Apache-2.0), `tools/gamedev-ecosystem/GameFactory-3A` (Apache-2.0; commercial-safe weights only), `tools/gamedev-ecosystem/scenario-labs-skills` (MIT; offline DCC/engine workflows + optional per-project paid Scenario MCP), and **Option 3 ON-HOLD** (`Hi3D v3.0`, `Meshy 7.5 Pro`, TokenHub **`hy-3d-3.6`** via `hunyuan3d_specialist` — M0 owner budget & ToS gate; legacy local `Hunyuan3D-2` submodule removed due to EU/UK/SK Community License exclusions).
