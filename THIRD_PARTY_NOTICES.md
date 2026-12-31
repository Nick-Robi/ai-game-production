# Third-Party Notices & License Boundary Register

This repository contains vendored agent skill packages under `.agents/skills/` and pinned external Git submodules under `tools/3d-pipeline/` and `tools/gamedev-ecosystem/`.

> **Shipping Boundary (`never_ship_in_game: true`):** Every Git submodule under `tools/` lives strictly outside `game/`. When carrying this studio template into a commercial game project, **never copy raw submodule directories into `game/`**. Stage only audited, permissive runtime components via package managers or explicit SPDX-verified imports, obey all `embedded_subcomponent_guards` in [`tools/3d-pipeline/manifest.json`](tools/3d-pipeline/manifest.json) and [`tools/gamedev-ecosystem/manifest.json`](tools/gamedev-ecosystem/manifest.json), and run:
>
> ```bash
> python scripts/release_compliance_pipeline.py audit-third-party-compliance
> ```

---

## 1. Vendored Agent Skills (`.agents/skills/`)

All vendored skill directories preserve their upstream `LICENSE` / `LICENSE.txt` and `NOTICE` / `THIRD_PARTY_NOTICES.md` files in-place.

| Upstream Repository | Local Skill Path(s) | License | Upstream Attribution & Studio Modifications |
|---|---|---|---|
| `gamedev-skills/awesome-gamedev-agent-skills` (`93d39af18706`) | `godot-export`, `godot-gdscript-headless-testing`, `godot-multiplayer`, `steam-publish`, `threejs-gltf-loading`, `unity-build-pipeline`, `unity-csharp-scripting`, `unreal-cpp-gameplay`, `unreal-niagara`, `unreal-packaging` | `Apache-2.0` | Copyright 2026 Abhishek Barali and the awesome-gamedev-agent-skills contributors. Verbatim `LICENSE.txt` and upstream `NOTICE` preserved in each skill's `NOTICE.md` (Apache-2.0 §4(d)); studio craft-framing header added to `SKILL.md` (marked per Apache-2.0 §4(b)). |
| `anthropics/skills` (`e4bb5d960d87`) | `mcp-builder`, `skill-creator`, `webapp-testing` | `Apache-2.0` *(selective)* | Selective vendoring of Apache-2.0 skill folders only (`LICENSE.txt` and `NOTICE.md` preserved; studio craft-framing header marked in `SKILL.md` per Apache-2.0 §4(b)). Proprietary/source-available document skills (`docx`, `pdf`, `pptx`, `xlsx`) are strictly excluded. |
| `pbakaus/impeccable` (`v4.12.0`) | `impeccable` | `Apache-2.0` | Verbatim `LICENSE` and `NOTICE.md` preserved (including MIT attribution to `ehmo/platform-design-skills`). Upstream binary CLI (`scripts/`) and browser extension (`extension/`, including MPL-2.0 `consent-rules.js` and OFL-1.1 fonts) omitted. `SKILL.md` and 19 adapted files in `reference/` carry Apache-2.0 §4(b) modification notices. |
| `Leonxlnx/taste-skill` (`v2.5.1`) | `design-taste-frontend` | `MIT` | Copyright (c) 2026 Leonxlnx (`LICENSE` preserved). Security-hardened local servers (`127.0.0.1`, `realpathSync`); Claude `Stop` hook, external scrapers (`photos.mjs`, `icons.mjs`), and Unsplash/demo rasters stripped. |
| `emilkowalski/skills` | `emil-design-eng` | `MIT` | Copyright (c) 2026 Emil Kowalski (`LICENSE` preserved). Studio craft-framing header added to `SKILL.md`. |
| `jakubkrehel/make-interfaces-feel-better` | `make-interfaces-feel-better` | `MIT` | Copyright (c) 2026 Jakub Krehel (`LICENSE` preserved). Studio craft-framing header added to `SKILL.md`. |
| `erkamyaman/unslop-anything` (`v3.3.1`) | `unslop-anything` | `MIT` | Copyright (c) 2026 Erkam Yaman (`LICENSE` preserved). Interactive installer, demo rasters, and scrapers omitted; pure stdlib static detector retained. |
| `vercel-labs/agent-skills` & `vercel-labs/web-interface-guidelines` | `web-design-guidelines` | `MIT` | Copyright (c) 2025 Vercel Labs (`LICENSE` preserved). Offline-pinned guidelines snapshot. |
| `gokayfem/glsl-studies` (`eedc89ba8008`) | `glsl-shader-toolkit` | `MIT` | Copyright (c) 2026 Gökay Aydoğan (`LICENSE`, `THIRD_PARTY_NOTICES.md`, and `credit.md` preserved verbatim — covering MIT/CC0/Public-Domain helpers by David Hoskins, Stephen Hill/MJP, Krzysztof Narkowicz, Inigo Quilez, Austin Appleby, and Jorge Jimenez). Preview rasters omitted; all 479 `.glsl` files retained unmodified. |
| `Return7-T/hd2d-world-builder` (`861b79c2649e`, `v0.3.0`) | `hd2d-world-builder` | `MIT` | Copyright (c) 2026 Return7-T (`LICENSE` and `NOTICE.md` preserved; bundled Three.js r180 MIT notice preserved at `templates/web/vendor/THREE-LICENSE.txt`). English `SKILL.md` crafted with studio framing; 12 official English guides imported from `docs/en/` into `references/en/` with standalone-relative links; unused `agents/openai.yaml` and preview rasters omitted; 5 trailing-whitespace lines trimmed in `three.min.js`. |
| `AidenKim923/MonkeyMode` (`baeef399c345`) | `mm-terminology` | `MIT` | Copyright (c) 2026 MonkeyMode contributors (`LICENSE` and `NOTICE.md` preserved). Upgraded for autonomous non-coder symptom decoding (`disable-model-invocation: true` removed), 13 deterministically synced progressive-disclosure reference packs, and `scripts/lookup_term.py`; MonkeyMode `NO_COMMENT` guardrail hook, `setup_project.py`, `mm-agents/*`, and `mm-concept-art` are strictly excluded. |
| Google Gemini (`gemini-original`) | `deep-research`, `gemini-frontend-design` | `Apache-2.0` | `LICENSE` (Apache-2.0) included in each skill directory. |

---

## 2. Pinned Git Submodules & External Tool Entries (`tools/3d-pipeline/` & `tools/gamedev-ecosystem/`)

All **73 Git submodules** (`20` in `tools/3d-pipeline/` + `53` in `tools/gamedev-ecosystem/`) are unmodified upstream Git pointers tracked in [`.gitmodules`](.gitmodules), paired with **17 pinned external/package authoring entries** in `tools/3d-pipeline/manifest.json` (`rust-blender-mcp`, `pixal3d.cpp`, `humanoit-cleanroom`, `oidn`, `three-gpu-pathtracer`, `partcrafter`, `text-to-cad`, `freecad`, `cadquery`, `mpfb2`, `material-maker`, `armorpaint`, `materialx`, `colmap`, `brush`, `supersplat`, `model-viewer` — all strictly offline outside `game/`) and 2 selective skill entries (`anthropics-skills` Apache-2.0 & `monkeymode` MIT, **92 manifest entries total**):

- **64 Permissive Submodules (`MIT`, `Apache-2.0`, `MIT AND CC-BY-4.0`, `BSD-3-Clause`, `Zlib`, `ISC`, `Apache-2.0 WITH LLVM-exception`):** Free to use and modify; if any library, shader, or addon is staged into a shipping `game/` build, preserve its license notice in your game's shipping `THIRD_PARTY_NOTICES.txt` and enforce the embedded subcomponent quarantine rules in Section 3 below (including the `GPL-3.0-or-later` Blender client/extension guards inside Apache-2.0 `rust-blender-mcp`, `newton-blender`, `ppf-contact-solver`, and `any-hair`, `CC-BY-4.0` reference assets in `Anime-Character-AI-Guide`, offline-only XPBD/binary guards in `any-hair`, `NatuPy`, and `symplect3d`, offline-only zero-dependency biomechanical oracle `gait-motion-lab`, MIT GitHub Light model boundary in `ICT-FaceKit` where the separate full high-res ICT Face Model is excluded, and opt-in window-jailed workstation reference `windows-computer-use-mcp`).
- **9 `GPL-3.0` Submodules (Authoring / Internal QA Only — NEVER Ship in `game/`):**
  - `tools/3d-pipeline/{ac9_cloth_sim,blender-mcp,geometry-script,NodeToPython,QRemeshify,TexTools-Blender,BlenderProc,Blender-Launcher-V2}` — offline Blender authoring/DCC tools (`ac9_cloth_sim` carries `Apache-2.0` Newton patches and a `CC0-1.0` avatar). User-authored exported art (`.glb`/`.fbx`/`.png`) is not covered by Blender/addon GPL.
  - `tools/gamedev-ecosystem/AltTester-Unity-SDK` (`GPL-3.0-only`) — internal dev/QA automation only; must be guarded behind `#if ALT_TESTER && DEVELOPMENT_BUILD` and stripped from all distributed builds unless a commercial AltTester Pro license is purchased.

*(Removed legacy submodules: `tools/gamedev-ecosystem/Hunyuan3D-2` [EU/UK/SK Community License exclusions — replaced by Option 1 MIT `pixal3d.cpp` + Option 3 ON-HOLD TokenHub `hy-3d-3.6`] and `tools/3d-pipeline/blender-mcp-server` [replaced by Apache-2.0 `rust-blender-mcp`].)*

---

## 3. Embedded Non-Permissive Subcomponents Inside Permissive Submodules

Several permissive submodules contain nested third-party files, DLLs, sample assets, or optional wrappers under stricter licenses. These are formally quarantined in `embedded_subcomponent_guards` inside both tool manifests and enforced automatically by `scripts/release_compliance_pipeline.py audit-third-party-compliance`:

| Submodule (Root License) | Quarantined Subcomponent(s) | Subcomponent License | Required Enforcement Rule |
|---|---|---|---|
| `rust-blender-mcp` (`Apache-2.0` CLI/server) | `crates/server/extension/**`; `crates/bridge/**`; `bmcp_bridge.dll` | `Apache-2.0` (loaded in `GPL-3.0-or-later` `bpy` runtime) | Offline Blender 5.2+/5.3 authoring MCP only; never copy extension or bridge binaries into `game/`. |
| `tools/3d-pipeline/GarmentCode` (`MIT`) | `pygarment/pattern/cairo_dlls/**`; `assets/bodies/*smpl*` | `LGPL-3.0-only` (Cairo/GTK DLLs); `CC-BY-4.0` (SMPL bodies) | Offline authoring only. Never copy Cairo/GTK DLLs or SMPL mannequin meshes into `game/`. |
| `tools/3d-pipeline/newton-blender` (`Apache-2.0`) | `addon/newton_blender/**` | `GPL-3.0-or-later` | Offline Blender authoring only. Export clean standalone retopologized meshes/textures to `game/`; never copy `addon/newton_blender/**` into `game/`. |
| `tools/3d-pipeline/ppf-contact-solver` (`Apache-2.0`) | `blender_addon/**`; `examples/blender/**`; `addon_host_tests/**` | `GPL-3.0-or-later` | Offline Blender authoring only. Export clean user-authored meshes to `game/`; never copy `blender_addon/**`, `examples/blender/**`, or `addon_host_tests/**` into `game/`. |
| `tools/3d-pipeline/opencv` (`Apache-2.0`) | `3rdparty/ffmpeg/**` | `LGPL-2.1-or-later` / optional `GPL` | Offline CV/QA only. If ever compiling OpenCV for runtime use, build with `-DWITH_FFMPEG=OFF` (or clear dynamic LGPL compliance for non-console targets). |
| `partcrafter` (`MIT` external repo) | `src/models/briarmbg.py`; `scripts/inference_partcrafter.py`; `pretrained_weights/RMBG-1.4/**` | `LicenseRef-BRIA-RMBG-1.4-NC` | **BAN** stock `scripts/inference_partcrafter.py` (unconditionally downloads NC `briaai/RMBG-1.4` `.pth`/`.bin` even without `--rmbg`); invoke `PartCrafterPipeline` directly from a clean studio wrapper with `allow_patterns=["*.json","*.safetensors"]`, MIT `BiRefNet` pre-matting, and explicit `--num_parts` (forbid `--part_suggest`/`--style_transfer`). `PartCrafter-Scene` (3D-FRONT) is blocked pending `policy_analyst` provenance review. |
| `text-to-cad` (`MIT` PyPI `cad==0.11.30`) | `**/OCP*.pyd`; `**/TK*.dll`; `**/libTK*.so*` | `LGPL-2.1-only` (OCCT runtime) | Install pinned `uv tool install cad==0.11.30` with auto-update disabled (forbid `curl\|sh`/`irm\|iex` plugin auto-installers), restrict strictly to `skills/cad`, and never copy OCCT/OCP binaries into `game/`. |
| `freecad` (`LGPL-2.1-or-later` external binary) | `bin/FreeCAD*`; `lib/FreeCAD*` | `LGPL-2.1-or-later` | Offline headless `freecadcmd` CAD authoring only; export clean tessellated meshes via Blender 5.2+/5.3 and never copy FreeCAD/OCCT binaries into `game/`. |
| `cadquery` (`Apache-2.0` PyPI `cadquery==2.8.0`) | `**/OCP*.pyd`; `**/TK*.dll`; `**/libTK*.so*` | `LGPL-2.1-only` (OCCT runtime) | Offline Python OCCT authoring venvs only; export clean tessellated meshes via Blender 5.2+/5.3 and never copy OCCT/OCP binaries into `game/`. |
| `mpfb2` (`GPL-3.0-only` addon / `CC0-1.0` outputs) | `src/mpfb/**` | `GPL-3.0-only` | Keep GPL-3.0 Blender addon scripts strictly outside `game/`; validate exported `CC0-1.0` human meshes via `rig_pipeline.py` & `asset_pipeline.py`. |
| `colmap` (`BSD-3-Clause` external binary) | `bin/colmap*` (optional source-build deps) | `BSD-3-Clause` (optional `GPL`/`LGPL` deps) | Offline SfM/MVS reference capture only; never bundle COLMAP binaries/libs into `game/`. |
| `tools/gamedev-ecosystem/KTX-Software` (`Apache-2.0`) | `external/etcdec/etcdec.cxx` | `LicenseRef-ETCSLA` (Ericsson — **not open source**) | Offline `toktx`/`ktx` CLI is safe. If compiling `libktx` into `game/`, pass `-DLIBKTX_FEATURE_ETC_UNPACK=NO` (or obtain Ericsson license clearance). |
| `tools/gamedev-ecosystem/IRIS` (`BSD-3-Clause`) | Linked FFmpeg (`NOTICE.txt`) | `LGPL-2.1-or-later` | Offline PSE QA screening only. Never statically link into console/shipping builds. |
| `tools/gamedev-ecosystem/JoltPhysics` (`MIT`) | `Assets/Racetracks/**`; `Assets/LICENSE` (hair research refs) | `LGPL-3.0-only` (racetracks); research terms (hair) | Link only core C++ runtime (`Jolt/**`). Never copy `Assets/**` sample data into `game/`. |
| `tools/gamedev-ecosystem/limboai` (`MIT`) | `LOGO_LICENSE.md`; `demo/LICENSE_ASSETS.md` | `CC-BY-4.0` | Stage only core GDExtension/code. Exclude LimboAI logo and `demo/assets/**` from `game/`. |
| `tools/gamedev-ecosystem/postprocessing` (`Zlib`) | `manual/static/img/textures/**`; `manual/static/models/rigged-simple/**` | `CC-BY-4.0` | Consume via npm package `postprocessing` (code only); never copy `manual/static/**` assets into `game/`. |
| `tools/gamedev-ecosystem/godot-ci` (`MIT`) | `test-project/**` | `GPL-3.0-only` | CI Docker/workflow templates only. Never copy `test-project/**` into `game/`. |
| `tools/gamedev-ecosystem/godot-demo-projects` (`MIT`) | Per-demo `*.LICENSE.md`, `fonts/LICENSE.txt` | `CC-BY-4.0`, `CC-BY-SA-4.0`, `OFL-1.1` | Reference samples only. Never copy demo art/audio/fonts into `game/` without per-file SPDX verification (`scripts/asset_pipeline.py`). |
| `tools/gamedev-ecosystem/Pixelorama` (`MIT`) | `installer/utils/**` | `GPL-3.0-only` | Offline authoring DCC only; never copy `installer/utils/**` into `game/`. |
| `tools/gamedev-ecosystem/GameFactory-3A` (`Apache-2.0`) | Optional model wrappers (`WooshDFlowModel`, `RMBGModel` BRIA RMBG-1.4, `WorldPlayModel`, academic models) | `CC-BY-NC-4.0` / community-restricted | Restrict shipping generation to commercial-safe `.safetensors` weights allowlisted in `scripts/visual_pipeline.py`. |
| `tools/gamedev-ecosystem/agones` (`Apache-2.0`) | `vendor/github.com/hashicorp/{golang-lru,hcl}/**` | `MPL-2.0` | Server-side Kubernetes orchestrator only. If modifying any MPL-2.0 vendored Go file, release modifications to that file under MPL-2.0. |
| `tools/gamedev-ecosystem/godotsteam` (`MIT`) | External Valve Steamworks SDK | `LicenseRef-Valve-Steamworks-SDK` (Proprietary) | Download Steamworks SDK per-project from Steamworks Partner Portal; never commit SDK binaries/headers into a public or shared template repo. |
| `tools/gamedev-ecosystem/unity-builder` (`MIT`) | External Unity Editor runtime | `LicenseRef-Unity-EULA` (Proprietary) | Provide per-project Unity license credentials exclusively via encrypted CI secrets. |
| `tools/3d-pipeline/Anime-Character-AI-Guide` (`MIT AND CC-BY-4.0`) | `*.md`; `Sections.json`; `docs/**`; `Face_Lab/**/*.{md,html,glb,obj,png,svg,csv,json}` | `CC-BY-4.0` | Offline parametric anatomy/face reference only; never copy upstream `CC-BY-4.0` docs, meshes, textures, or `Face_Lab` assets into `game/`. |
| `tools/3d-pipeline/ICT-FaceKit` (`MIT` Light model only) | Separate full high-resolution ICT Face Model (excluded from repo) | Separate non-MIT terms (full model excluded) | Use strictly the MIT GitHub Light ASCII `.obj`/`.mtl`/`.json` model as an offline facial topology and blendshape reference outside `game/`. |
| `tools/3d-pipeline/NatuPy` (`MIT`) | `validation/fem/dance.zip` | Unaudited validation fixture | Offline soft-tissue ROM reference only; export clean-room runtime tables strictly as JSON or `.bytes` with `ReduceMotion` bypass (never copy `dance.zip` or `.bin` files into `game/`). |
| `tools/3d-pipeline/any-hair` (`Apache-2.0`) | `addon/any_hair/**`; `web/public/samples/**`; `web/public/draco/**`; `web/vendor/baitouwuya-webgpu-xpbd*` | `GPL-3.0-or-later` (`bpy` addon); unaudited samples; `US11270041B2` XPBD ban | Offline Blender 5.3 hair-card generator only; export clean user-authored hair meshes, UVs, and `motion.json` to `game/` and never copy addon, samples, Draco decoders, or XPBD solvers into `game/`. |
| `tools/3d-pipeline/gait-motion-lab` (`MIT`) | Sample pose exports (male sample contains a documented jolt) | `MIT` (offline QA oracle only) | Zero-dependency Python stdlib biomechanical CoM/CoP/GRF/foot-slide QA oracle strictly outside `game/`; preserve MIT notice and do not copy raw sample poses unchanged into `game/`. |
| `tools/3d-pipeline/symplect3d` (`MIT`) | `src/soft_tissue/400_bra.bin`; `src/cloth/layered.rs` | `.bin` suffix policy; `US11270041B2` XPBD runtime ban | Offline Rust physics oracle only (flat `restAngle=0.0`); never copy `.bin` or XPBD `layered.rs` into `game/` (port only solver-agnostic `Slab`/`truncate` math). |
| `tools/gamedev-ecosystem/windows-computer-use-mcp` (`MIT`) | Unscoped desktop input automation primitives | `MIT` (opt-in workstation QA only) | Offline workstation automation reference strictly outside `game/`; invoke exclusively through opt-in disabled-by-default G1-G6 window-jailed MCP guardrails. |

---

## 4. Shipping a Commercial Game From This Template

Before any public demo, beta, or commercial release (`M5`/`M6`):
1. Run `python scripts/release_compliance_pipeline.py audit-third-party-compliance --project-root . --target <pc|mobile|console|web>`.
2. Run `python scripts/release_compliance_pipeline.py audit-sbom <sbom.json> --target <pc|mobile|console|web>`.
3. Compile a game-specific `THIRD_PARTY_NOTICES.txt` containing the verbatim license/copyright texts of every third-party library, engine, shader, font, and CC-BY/OFL asset actually bundled in `game/`.
4. Have qualified legal counsel review your final shipping SBOM, storefront disclosures, and any proprietary SDK/EULA terms before launch.
