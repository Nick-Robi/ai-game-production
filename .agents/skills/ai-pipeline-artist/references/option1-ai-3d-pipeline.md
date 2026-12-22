# Option 1 End-to-End 100% AI 3D Game Asset Playbook (`$0` Sovereign RTX 5080 + Google AI Ultra Credits + `colab` CLI GPU Burst)

Authoritative execution manual for designing, generating, cleaning, rigging, animating, look-deving, and shipping commercial-safe 3D game assets across **Godot 4.7+**, **Unity 6 (`glTFast 6.2`)**, **Unreal Engine 5.8**, **Web (`Three.js r187` / WebGL2 / WebGPU)**, and **Custom (`C++` / `Rust` / `wgpu` / `SDL3`)** engines.

> **Default Architecture:** **Mainlined Option 1 (`$0` marginal cost)** combines local RTX 5080 (`16 GB sm_120`, CUDA 12.8+) FP8/GGUF execution, your **Google AI Ultra** monthly GenAI & Cloud credits (`gemini-nano-banana-2.1` / `nano-banana-pro` via paid Cloud Billing `GEMINI_API_KEY`), and your active **`colab` CLI** (`colab-operator`) for Linux CUDA bursts — orchestrated through Apache-2.0 **`rust_blender`** (`EL4CTEO/rust-blender-mcp` `v0.5.0+`, 21 typed tools + 200-op atomic undo) + headless `blender_cli`.
>
> **Option 3 Status (`ON-HOLD`):** **Hi3D v3.0** (`.agents/plugins/hi3d-mcp`), **Meshy 7.5 Pro** (`.agents/plugins/meshy-mcp`), and **Tencent Hunyuan3D 3.6** (`hy-3d-3.6` TokenHub via `hunyuan3d_specialist`) remain **`"disabled": true`** until M0 owner budget sign-off and browser ToS review. Legacy `mcp-for-blender`, `blender-mcp-server`, and regionally restricted `Hunyuan3D-2` have been removed.

---

## Stage 0 — Mandatory Reference-Image Polishing & Canonicalization (Before Any 3D Gen)

Raw concept sheets, painted illustrations, screenshots, or real-world photos frequently fail Image-to-3D reconstruction. Fix every raw reference into a canonical **`>=1024×1024`** neutral studio plate *before* invoking a 3D generator, and gate it with:

```bash
python scripts/visual_pipeline.py audit-reference <ref.png> --generator <pixal3d-sv|pixal3d-mv|trellis2|hi3d|meshy|hy3d36> --emit-grading-flags
```

### 1. Seven Messy-Input Defect Classes & Exact Fixes

| Raw Input Defect | Impact on 3D Mesh / Albedo | Mandatory Stage 0 Remediation |
|---|---|---|
| **1. Cluttered / patterned / stylized backdrop** | Background geometry fuses onto silhouette; fringe halos leak into textures | Segment with **`SAM 2`** (Apache-2.0) -> extract crisp alpha via **`BiRefNet`** (MIT, `pixal3d-cli --bg-only` or ComfyUI `BiRefNetMatting`), flatten onto **uniform `#E6E6E6`** (or pre-matted transparent **RGBA** for `pixal3d.cpp`). Enclose eye/specular interior holes (`interior_hole_pct <= 0.5%`). |
| **2. Harsh directional shadows / specular blowout** | Highlights and shadow creases bake permanently into albedo (`<30` or `>240 sRGB`) | **Path 0B (`gemini-nano-banana-2.1`)** or **Path 0A (`IC-Light v1` Apache-2.0)** diffuse softbox relighting (`--max-fg-crushed-pct 2.0`, `--max-fg-clipped-pct 2.0`). Never use NC `IC-Light v2`. |
| **3. Oblique / 3/4 / downward-tilt camera distortion** | Tilted limbs, warped proportions, melted architectural rooflines & sheared footprints | Orthographic `0°`-pitch straight-on elevation re-projection via **`gemini-nano-banana-2.1`** or **`Qwen-Image-Edit-2511`** (Apache-2.0 GGUF; never NC `Qwen-Image 2.1` and never downward 3/4 tilt on buildings/kits). |
| **4. Dynamic action pose / crossed limbs / cloaked silhouette** | Armpit webbing, fused torso-to-forearm bridges, unriggable resting joints | Re-pose characters to a **symmetric `30°–45°` A-pose** with straight uncrossed legs and **empty, relaxed palms-down open hands**; rotate props to an upright eye-level orthographic view. |
| **5. Tight framing / cropped feet, horns, or cloak tips** | Generator hallucinating truncated stumps or sliced geometry | Outpaint to maintain **`>= 6–12%` border margin** on all 4 sides and `15%–78%` foreground framing coverage (`--min-margin-pct 6.0`). |
| **6. Held weapons / overlapping accessories in hand** | Sword/staff fuses permanently into fingers and pelvis mesh | Remove held objects at Stage 0 (`gemini-nano-banana-2.1` or `Qwen-Image-Edit-2511`) so the character body generates cleanly; author modular props separately via Route A Blender `Geometry Script`. |
| **7. Low-res `<1024px`, JPEG blocking, or flat 2D cel fills** | Muddy surface normals (`TRELLIS.2` color/depth drift on unshaded cel art) | Upscale / repaint softly shaded matte 3D-maquette studio lighting at **`>= 1024×1024`** (`--min-res 1024`; resolve `flat_cel_risk` warnings before `trellis2`). |

### 2. Two Canonicalization Paths (`Path 0B` Primary Ultra API vs `Path 0A` 100% Offline)

- **Path 0B — Primary Google AI Ultra Paid API (`$0` Incremental via Monthly Credits):**
  1. Ensure your `GEMINI_API_KEY` belongs to the Google Cloud project linked to your **Google AI Ultra** monthly GenAI & Cloud credits (`My Billing Account` with **`Always use this billing account`** enabled — paid tier waives consumer prompt-training retention and provides higher RPM/quota).
  2. Call **`gemini-nano-banana-2.1`** / **`nano-banana-pro`** using positive-naming canonicalization prompts (above `1024px`), then run MIT **`BiRefNet`** matting for transparent RGBA where needed (`pixal3d-sv`, `pixal3d-mv`).
- **Path 0A — 100% Sovereign Local Offline Fallback (RTX 5080 `16 GB`):**
  1. Emit reproducible ComfyUI API graph (`FLUX.2-klein-4B` Apache-2.0 + `Qwen3-4B` + `BiRefNetMatting` MIT):
     `python scripts/visual_pipeline.py emit-comfy-workflow --preset stage0_canonical --prompt "<canonical prompt>" --seed 42`
  2. Chain **`SAM 2`** (Apache-2.0) -> **`BiRefNet`** (MIT) -> **`Qwen-Image-Edit-2511`** (Apache-2.0 GGUF) / **`IC-Light v1`** (Apache-2.0) -> **`MV-Adapter`** (Apache-2.0) for 4-view orthogonal turnarounds (`front`, `right`, `back`, `left`).

### 3. Positive-Naming Stage 0 Prompt Templates (Never Use Negative-Word Poisoning)

- **Character (`45°` A-Pose Front View):**
  `Studio orthographic front view of [subject], symmetric 45-degree A-pose, empty relaxed palms-down open hands, clean uncrossed stance, soft wrap-around neutral studio softbox illumination, matte clay-safe albedo without cast shadows, centered full body with generous breathing room on uniform solid #E6E6E6 neutral grey background.`
- **Hero Prop / Hard-Surface / Architectural Asset (`0°`-Pitch Elevation):**
  `Flat 0-degree pitch orthographic eye-level front elevation of isolated single [prop/building/ornament], upright rest orientation, crisp parallel verticals and buildable 3D silhouette without Escher intersections, even diffuse studio booth illumination, true local surface colors without harsh specular glare or drop shadows, full object centered inside uniform solid #E6E6E6 frame.`
- **4-View Canonical Turnaround (`MV-Adapter` / `pixal3d-mv`):**
  `Four aligned orthographic views (front, right side, back, left side) of the exact same [subject] matching proportions, costume details, and symmetric 45-degree A-pose across all panels on uniform solid #E6E6E6 background.`

### 4. Exact Per-Generator Input Matrix

| `--generator` Flag | Required Input Format | Critical Rules |
|---|---|---|
| `pixal3d-sv` | Single `>=1024²` **pre-matted RGBA PNG** | Transparent alpha background (`trans >= 10%`); use `pixal3d-cli --bg-only` if alpha absent. |
| `pixal3d-mv` | **4 separate `>=1024²` RGBA PNGs** (`front`, `right`, `back`, `left`) | Keep **SV (`TRELLIS.2`)** and **MV (`Pixal3D`)** GGUF weight folders strictly separate. |
| `trellis2` | Single `>=1024²` RGBA PNG or uniform `#E6E6E6` RGB PNG | Avoid flat unshaded 2D cel fills (`flat_cel_risk`); softly shade 3D maquette lighting first. |
| `hi3d` / `meshy` / `hy3d36` *(Option 3 ON-HOLD)* | `>=1024²` PNG on uniform clean `#E6E6E6`/alpha (or multi-view for `hy3d36`) | Locked behind M0 owner budget + browser ToS approval. |

---

## Steps 1–11 End-to-End Option 1 Pipeline Execution

| Step | Stage | Primary Option 1 Tools (`$0` / Ultra / `colab`) | Mandatory Gates & Exact Practices |
|---|---|---|---|
| **1** | **Concept & Reference** | `art_director` pinned `M0` reference frame, **`gemini-nano-banana-2.1`** (Ultra) or **`FLUX.2-klein-4B`** (Apache-2.0) | Stage 0 **`audit-reference` (`--emit-grading-flags`)**, dielectric swatches `[30–240 sRGB]`, zero NC weights (`FLUX.1 Kontext [dev]`, `FLUX.2 [klein] 9B`, `Qwen-Image 2.1`, `IC-Light v2`, `BRIA RMBG 2.0`). |
| **2** | **Blockout / Greybox** | **`rust_blender`** (`rust-blender-mcp` `v0.5.0`, Apache-2.0) + **`1.8 m` scale proxy** + **`Geometry Script`** / opt-in **`Forma`** / **`manifold3d`** | `1 unit = 1 m`, `+Y` up export convention, bottom-center pivot `(0,0,0)`; verify silhouette early via **`audit-silhouette <render.png> <concept.png> --min-iou 0.50 --align-bbox`**. |
| **3** | **High-Poly Sculpt / AI 3D Gen (Gate 1 Grey-Clay Stop)** | **Route Selector (Pick ONE):** (A) `Geometry Script` / parametric CAD (`CadQuery` `v2.8.0`, MIT `text-to-cad` `cad==0.11.30` `skills/cad`, headless `FreeCAD` `26.3` — mandatory for rigid/enterable architecture, hinges, clasps & weapons), (B) `image-to-sculpt`, (C) **MIT `raven38/pixal3d.cpp`** (sculptural ornaments/monuments/organic only; local RTX 5080 Vulkan/CUDA GGUF or **`colab` CLI** Linux CUDA `f16` `1024³`) or **MIT `PartCrafter`** (`.safetensors` via clean `PartCrafterPipeline` wrapper with MIT `BiRefNet` pre-matting & explicit `--num_parts` — stock `wgsxm/PartCrafter` `inference_partcrafter.py`, `--part_suggest`/`--style_transfer`, and 3D-FRONT `PartCrafter-Scene` banned), (E) offline **`COLMAP`+`Brush`+`SuperSplat`** reference/vista capture (hard-block `ml-sharp` & `sam-3d-body`) | **Always pass `--webp off`** (`EXT_texture_webp` breaks Godot/Unity/UE5 stock importers). Keep **SV & MV** model dirs separate. For `PartCrafter`, **BAN** stock `wgsxm/PartCrafter` `inference_partcrafter.py` (unconditionally downloads NC `briaai/RMBG-1.4` `.pth`/`.bin` even without `--rmbg`). **Gate 1 Stop:** inspect untextured 5-view grey-clay renders (silhouette, back view, floor-plate removal, crisp non-melted structural planes) *before* UV/texturing/baking. **Meta `DINOv3 §1(b)(v)` bar:** never generate firearms/military assets with `pixal3d.cpp`/`TRELLIS.2` (use Route A `Geometry Script`/`CadQuery` or Option 3). Log **`visual_pipeline.py record-provenance`**. |
| **4** | **Retopo & Optimization (Low-Poly)** | Headless **Blender 5.2.3 LTS / 5.3** (`character_retopo_pipeline.py run-all` for characters; **`QRemeshify`** `GPL-3.0-or-later` outside `game/` or **`quadriflow_remesh`** + **`WEIGHTED_NORMAL`** for static arch/props) | **Characters (Model-First Hybrid):** preserve AI head/face geometry intact with tilted-ellipsoid custom normals & layered eye/mouth anchors (`face-polish` — never blind full-head cage Shrinkwrap); route garments/collar/boots to `QRemeshify`/`quadriflow_remesh` and hair tips/accessories to curvature QEM `decimate`; keep painted `eyes` inside `face_zone` masks. **Static Architecture & Non-Character Props (Surface-to-Artist-Mesh Contract):** treat Stage 1 AI mesh strictly as a dense guiding surface -> feature-preserving quad retopo (`QRemeshify`/`quadriflow_remesh`, `gltfpack -si` QEM fallback) behind a swappable `vertex_budget <= 20K` + local `(K, 15% R, U\R)` repair-mask interface + `~38°` sharp creases & `WEIGHTED_NORMAL` (`keep_sharp=True`) — **never** blind all-smooth decimation. Block NC/pickle `PartField`/`PartUV`/`PartPacker`/`EdgeRunner`/`SAMesh`/`P3-SAM`/`BPT`/`LATO.2`/`SQuadGen`/`MeshFlow` & paper-only `Kiln` (static-only watchlist); generate `LOD0–LOD3`. |
| **5** | **UV Unwrapping & Packing** | Blender **SLIM** unwrap + **`TexTools-Blender`** + **`xatlas`** (`MIT`) | Hard edge = UV seam (`4–8 px` island bleed padding), target texel density (**Hero `10.24–20.48 px/cm`**, **3P `5.12–10.24 px/cm`**, **Env `5.12–10.24 px/cm`**), non-overlapping **`UV1`** lightmap (`>=2–4` texel pad). Hard-block NC `PartField`/`PartUV`. |
| **6** | **Texture Baking *(MANDATORY for `pixal3d.cpp`)*** | **Blender Cycles** raw bake / **`TexTools-Blender`** -> tangent **Normal**, **AO**, **Curvature**, **Color ID**, linear **ORM** (`R=AO, G=Roughness, B=Metallic`) *(NEVER apply `OIDN` to texture bakes)* | `pixal3d.cpp` outputs ONLY `baseColorTexture` + `metallicRoughnessTexture` + vertex normals (NO tangent-space normal, AO, curvature, or ID map). High-to-low Cycles baking in Blender is **non-negotiable** before engine export. |
| **7** | **Texturing & PBR Shading** | **MIT `Material Maker CLI`** (`.ptex -> ORM/PBR`) / **Zlib `ArmorPaint`** (interactive 3D PBR patina/seams) / **Apache-2.0 `MaterialX` (`.mtlx`, Blender USD/OpenUSD/UE 5.8/Three.js)** / **MIT `MatFuse`** + Blender/shader delight pass (hard-block NC `CHORD`) | Strip baked lighting/shadows cleanly into **`[30–240 sRGB]`** dielectric baseColor (`F0 = 0.04`), binary metalness, packed linear `ORM` (`POT` dimensions), suppress synthetic albedo micro-normals (`0.0–0.15`) on flat stylized/anime plaster and timber to prevent cel-shader shadow acne, anime MIT `MToon`/`lilToon`/`godot-vrm`. Gate: **`audit-image <albedo.png> --check-pbr-albedo --check-pot --emit-grading-flags`**. |
| **8** | **Rigging & Weight Painting** | **MIT `SkinTokens`** (`>=14 GB` — run on **`colab` CLI Linux GPU** to skip Windows `flash-attn`) or **MIT `UniRig`** (`8–14 GB` local) + Blender 5.2+/5.3 **`PoseBone.select`** (`Rigify` / `CloudRig`) | **`@0xKense1` Orthographic Joint Dots & Part Isolation:** verify front/side orthographic joint positions (`3 cm` shoulder error ruins sleeves), bind voxel-remeshed proxy to transfer weights across holes, and **never smooth weights across tagged body/garment part boundaries** (smooth only at hinge loops). **`@Dstudio_ai` Eye Look-At:** add dual `DEF-eye_L`/`R` bones driven by `TrackTo`/`LookAt` aim targets. Enforce `<= 4` normalized influences (`root` unscaled `(1,1,1)`, sibling twist bones, zero `CTRL-*`/`Pole-*`), validate via **`scripts/rig_pipeline.py validate`**. |
| **9** | **Animation** | **`NVIDIA Kimodo (SOMA)`** (native `~17 GB` on **`colab` CLI L4/A100**, or local `TEXT_ENCODER_DEVICE=cpu` `~3 GB` + HF Meta-Llama-3 token; block NC `kimodo-smplx` & EU/UK/SK `HY-Motion 1.0`), **`Audio2Face-3D`** (`ARKit 52`), **CC0 Quaternius / Mixamo** | **`@0xKense1` Target-Rest-Pose Authoring:** author/retarget all clips directly on the target armature's rest pose, push Armature + ShapeKey **Slotted Actions** onto identical **`NLA_TRACKS`** (`strip.action_slot`), suffix `-loop`/`-cycle`, cap **contact foot-slip `<= 1 cm`**, calibrate **`ACL <= 0.01 cm`**, verify visemes `+45/-125 ms` via **`voice_audio_pipeline.py audit-viseme`**. |
| **10** | **Look-Dev & Lighting QA (Gate 2 Target Shader Stop)** | `rust_blender` clay/wireframe/UV/face-orientation diagnostics + Cycles **`OIDN` (`OPENIMAGEDENOISE` `RGB_ALBEDO_NORMAL`)** + offline **`three-gpu-pathtracer`** / self-hosted **`@google/model-viewer`** + `0.18` greyball & Macbeth calibration (`Khronos PBR Neutral` / `AgX` / `OCIO v2`) + target-engine shader preview + global **`blender-asset-qa`** | Inspect under the **actual target-engine shader** (toon/cel or calibrated PBR, never default Blender PBR viewport alone); verify or disable `OIDN` on fine macro detail close-ups; capture solid+wireframe multi-angle sheets -> **`audit-silhouette --min-iou 0.85 --align-bbox`** -> **`qa_check.py --json`** -> **`scripts/grading_rubric.py audit-qa-json <qa.json> --domain <realistic_3d_humanoid\|stylized_3d_character\|3d_prop_environment>`** -> cross-family **`evaluate --require-cross-family`** (`< 5.0` triggers **`DISCARD` + `$deep-research`**). |
| **11** | **Universal 5-Engine Export & `CLEAR` Gate** | **`npx @gltf-transform/cli validate`**, **`gltfpack` v1.3 (`-kn -km -ke`)**, **`scripts/rig_pipeline.py validate --engine <...>`**, **`scripts/engine_smoke_runner.py run-smoke`** | Follow the exact 5-engine contract table below; never run `gltfpack` on `.vrm`; run `asset_pipeline.py legal-brief --format markdown` + `release_compliance_pipeline.py audit-ai-compliance`. |

---

## Exact `pixal3d.cpp` CLI Invocations (`--webp off` Always)

Keep **SV** (`trellis2-4b`) and **MV** (`pixal3d`) GGUFs in separate folders (`models/trellis2-4b/` vs `models/pixal3d/`):

```bash
# 1. Stage 0 background removal (MIT BiRefNet -> RGBA PNG)
pixal3d-cli -m models/birefnet --bg-only -i raw_concept.png -o ref_rgba.png

# 2. Single-view generation (TRELLIS.2-4B, ~12–16 GB VRAM, PNG textures — NEVER WebP)
pixal3d-cli -m models/trellis2-4b --sv-image ref_rgba.png --fov 0.349066 --res 1024 --webp off -o raw_sv.glb

# 3. Multi-view generation (4-view canonical Pixal3D, exact 4 RGBA PNGs: front right back left)
pixal3d-cli -m models/pixal3d --views front.png right.png back.png left.png --mesh-scale 1.0 --res 1024 --webp off -o raw_mv.glb

# 4. Multi-view TRELLIS.2 variant (optional when 2–4 clean canonical views exist)
pixal3d-cli -m models/trellis2-4b --trellis2-mv --views front.png right.png back.png left.png --webp off -o raw_t2_mv.glb
```

> **Note:** On Windows, Vulkan GGML works out-of-box across CI/drivers while Windows CUDA 13.1 is experimental; whenever heavy `f16` `1024³` `pixal3d.cpp` inference hits Windows driver issues or tight VRAM, burst to Linux CUDA via `colab` CLI below!

---

## Google AI Ultra `colab` CLI Blackwell (`G4` 96 GB `sm_120`) GPU Burst Runbook (`colab-operator`)

Per `.agents/rules/colab-blackwell-compute.md`, keep single-asset drafts `<= 16 GB` on local Windows RTX 5080 (`0 CU`) and burst `>16 GB`, `bf16`/`NVFP4`/`FP8`, Linux CUDA wheels (`CuMesh`, `o_voxel`, `flash-attn`, `spconv`, `torch_scatter`, TensorRT `10.13+`), or `5–20` asset batches onto **Colab `G4` Blackwell (`RTX PRO 6000 Blackwell`, `sm_120`, `~96 GB` VRAM, `~176 GB` RAM, `~8.8–9.0 CU/hr`)** (or **`L4` `24 GB` ~`1.7–4 CU/hr`** for lightweight `8–22 GB` Linux jobs; `A100` fallback only with explicit user approval file):

```bash
# Use `COLAB_SHARED_ROOT` if configured, otherwise `../_colab-shared/` relative to the primary checkout, not a worktree. Stop if the directory or wrapper is missing. Run from that workspace ({inbox,outbox/<project>,scripts,logs}/).
# Always set COLAB_PROJECT=<repo> and COLAB_AGENT=antigravity

# 1. One-off ephemeral G4 job (auto-stops VM, never pass --keep; exit 42 = policy deny)
colab-safe-run -Gpu G4 -Timeout 1800 run_option1_burst.py --mode trellis2_bf16_1536 --webp off

# 2. Multi-asset warm batch (5-20 assets amortizing weight loads in 96 GB VRAM)
scp -r .\stage0_clean colab-g4:/content/work/<project>/
ssh colab-g4 "cd /content/work/<project> && python3 batch_pipeline.py"   # TRELLIS.2 bf16 1536^3, pixal3d_multiview_bf16, Step1X-3D, MV-Adapter, SkinTokens, Make-It-Animatable, Kimodo SOMA
scp -r colab-g4:/content/work/<project>/out "./outbox/<project>/"

# 3. Mandatory clean shutdown & credit verification after EVERY batch
colab stop -s pool-g4   # or colab stop --all
colab sessions          # must show 0 active billable sessions
colab usage             # verify CU ledger (80 CU/day limit, >= 200 CU floor)
```

> **Colab License & Policy Red-Lines:** Never run interactive `colab drivemount`/`colab auth`/`colab repl` or host public tunnels/services; enforce `.safetensors`/GGUF/ONNX only + provenance/territory logs. `Hunyuan3D-2.1` (`3.3B`+`Paint-v2-1`, `21–29 GB`) requires strict EU/UK/KR non-worldwide R&D territory gating (worldwide commercial ships via MIT `pixal3d.cpp` or Option 3 ON-HOLD `hy-3d-3.6` TokenHub). **NEVER** ship NC `nvdiffrast`, `BRIA RMBG 2.0`, `PartField`/`PartUV`, `Kimodo SMPL-X`, `CHORD`, `FLUX.2 [klein] 9B`, `Qwen-Image 2.1`, `IC-Light v2`, or `HY-Motion 1.0`.

---

## Stage 11 Universal 5-Engine Export & `gltfpack` v1.3 Matrix

**Universal Pre-Export Validation:** `npx @gltf-transform/cli validate asset.glb` + `python scripts/rig_pipeline.py validate asset.glb --engine <engine> --max-influences 4 --deform-only`. **NEVER run `gltfpack` on `.vrm` avatars** (strips `VRM`/`VRMC_vrm`). Always decode Draco inputs first via `npx @gltf-transform/cli copy`.

| Target Engine | Canonical Format & Extension Rules | Exact `gltfpack` v1.3 Command (`-kn -km -ke` Mandatory) | Collision & Engine `CLEAR` Verification |
|---|---|---|---|
| **Godot 4.7+** | **Uncompressed `.glb`** (`+Y` up, `1 m`, PNG textures — **rejects `EXT_texture_webp`, `EXT_meshopt_compression`, `KHR_mesh_quantization`**) | `gltfpack -i in.glb -o out.glb -noq -kn -km -ke` | Suffixes `-col`, `-colonly`, `-convcolonly`, `-loop`; `SkeletonProfileHumanoid` + `RetargetModifier3D`; `engine_smoke_runner.py run-smoke --engine godot` (`SCRIPT ERROR:`/`Parse Error:` fail-closed). |
| **Unity 6 (`glTFast 6.2`)** | `.fbx` (`add_leaf_bones=False`, `Humanoid` Mecanim) OR `.glb` (`Generic`, **`EXT_meshopt_compression` ONLY** — **NEVER `-cz` / `-ce khr` / `KHR_meshopt_compression` / `-tw` WebP**) | If `MESHOPT`+`KTX_UNITY` installed: `gltfpack -i in.glb -o out.glb -cc -kn -km -ke -tc color -tu normal,attrib`; else `-kn -km -ke` | Prefab primitive/convex `MeshCollider`; `rig_pipeline.py validate --engine unity`; `verify-unity` / `run-smoke --engine unity`. |
| **Unreal Engine 5.8** | `.glb` via native **`Interchange`** (auto-scales `1 m -> 100 cm`, flips `+Y -> -Y` normals) or `.fbx` (`global_scale=100.0`, `SK_`/`SM_`, **rejects `EXT_texture_webp` & stock `EXT_meshopt_compression`**) | `gltfpack -i in.glb -o out.glb -noq -kn -km -ke` | `UCX_<Mesh>_00` collision hulls; `SKEL_` parity + `IK Retargeter` (`ACL <= 0.01 cm`); `verify-unreal` / `run-smoke --engine unreal`. |
| **Three.js r187 / Web** | Compressed `.glb` with **`EXT_meshopt_compression` + KTX2 BasisU** (`-tu` for normals/ORM, `-tc` for color; register `MeshoptDecoder` & `KTX2Loader`) | `gltfpack -i in.glb -o out.glb -cc -kn -km -ke -tc color -tu normal,attrib -tl 2048` | `play` Playwright smoke + headless Chromium screenshot (`SSIM`), `verify-web` / `run-smoke --engine web`. |
| **Custom (`C++/Rust/wgpu/SDL3`)** | **`.glb` + KTX2 (`toktx`/`gltfpack`) + MIT `ozz-animation` / `ACL`**; **JoltPhysics** (`MIT`) simplified convex/capsule hulls (`gltf-validator` zero errors) | `gltfpack -i in.glb -o out.glb -cc -kn -km -ke -tc color -tu normal,attrib` *(if decoder linked; else `-noq -kn -km -ke`)* | Custom headless harness binary + deterministic replay (`verify-custom` / `run-smoke --engine custom --script ...`). |

---

## Option 3 ON-HOLD Activation Checklist (M0 Paid Opt-In Only)

Do **NOT** enable Option 3 APIs or plugins in `.agents/plugins/*` unless the project owner explicitly signs off M0 API spend and verifies live browser Terms of Service:
1. **Hi3D v3.0** (`hi3d-v3.0`, Rapidata #1 Elo 1378, `2048³` + 8K PBR): Read `https://hi3d.ai/terms` §4.3 in browser -> enable `.agents/plugins/hi3d-mcp` -> export API key in local env (never commit).
2. **Meshy 7.5 Pro** (`meshy-7.5`, Rapidata #2, `add_low_poly` + auto-rig): Confirm Pro/API commercial ownership at `https://www.meshy.ai/terms-of-use` (free tier CC-BY-4.0 is blocked) -> enable `.agents/plugins/meshy-mcp` -> export `MESHY_API_KEY`.
3. **Tencent Hunyuan3D 3.6** (`hy-3d-3.6`, commercial TokenHub API via `hunyuan3d_specialist`): Accept Tencent Cloud International ToS + HY 3D Global Online Terms -> claim 100-credit trial or `$0.02/credit` billing -> export `TENCENT_TOKENHUB_API_KEY` -> run `python scripts/hunyuan3d_pipeline.py preflight --model hy-3d-3.6`.
4. **Provenance for ALL Option 3 outputs:** Run mandatory Blender Stage 4–11 cleanup + `visual_pipeline.py record-provenance` + `asset_pipeline.py legal-brief --format markdown`.
