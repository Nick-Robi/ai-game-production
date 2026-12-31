---
name: glsl-shader-toolkit
description: Procedural GLSL ES 3.00 / WebGL2 shader toolkit (454 studies across 34 collections + shared wind deformation, modular SDF/volume/dielectric-caustic libraries, GPU numerical self-checks, and measured optimization learnings; vendored & security-hardened from gokayfem/glsl-studies).
license: MIT
metadata:
  author: Gökay Aydoğan (gokayfem)
  upstream: https://github.com/gokayfem/glsl-studies
  commit: eedc89ba80088e3037cd4b8c739bc658a9e850db
---

> **Studio Adaptation & Security Note:** Vendored from `gokayfem/glsl-studies` (commit `eedc89b`, MIT License) with static security, license, and size hardening:
> 1. **Zero-Executable / Zero-Malware Guarantee:** Confirmed 0 executable scripts (`.js`/`.py`/`.sh`/binaries), 0 symlinks, 0 non-`100644` git modes, 0 Trojan-Source/bidi/invisible Unicode characters, and 0 prompt-injection payloads. All 479 `.glsl` files, 9 domain guides, 2 JSON QA summaries, `references/prompt.md`, `LICENSE`, `THIRD_PARTY_NOTICES.md`, and `credit.md` are retained as pure auditable UTF-8 LF text, indexed in `catalog.json`, and continuously verifiable via `python scripts/shader_vfx_pipeline.py toolkit-audit`.
> 2. **License Purity & Attribution:** Root license is **MIT**; all third-party shader helpers documented in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [credit.md](credit.md) are permissive (**David Hoskins** Hash without Sine MIT, **Stephen Hill / MJP** ACES MIT, **Krzysztof Narkowicz** ACES CC0-1.0, **Inigo Quilez** SDF/smin/Voronoi/normals MIT, **Austin Appleby** MurmurHash3 Public Domain, **Jorge Jimenez** IGN formula). Upstream used non-bundled Seedream stills solely as moodboard inspiration for the 4 VFX collections — zero generated images, textures, meshes, or weights are bundled.
> 3. **Size & Hygiene Trimming:** Omitted ~79.4 MB of pre-rendered preview/review `.jpg`/`.png` rasters (`previews/`, `*/review/*.png`) and upstream repo-maintenance git-push instructions (`AGENTS.md`).
> 4. **Game Production & PSE Hardening:** Four reference studies contain high-frequency `uTime` flicker terms (`> 3.0 Hz`: `thermal/09_welding_arc_and_molten_slag_pool`, `vfx_realistic/02_muzzle_flash_supersonic_blast`, `vfx_realistic/07_artillery_dirt_geyser_impact`, `vfx_realistic/09_jet_afterburner_mach_diamonds`). Whenever adapting *any* study into `game/shaders/**` or `game/vfx/**`, gate flashes with `reduced_flash` / `u_vfx_flash_scale`, enforce `scripts/shader_vfx_pipeline.py audit-shader` + `audit-pse` (`<= 3 Hz` ITU-R BT.1702-3), preserve mobile TBDR `Early-Z` (zero opaque `discard`), and strip study-level ACES/gamma when writing scene-linear PBR outputs into engine render pipelines (`OCIO v2` / AgX / Khronos PBR Neutral).

# GLSL Shader Expert's Toolkit (`glsl-studies`)

Use this toolkit (backed by the cloned shallow Git submodule `tools/gamedev-ecosystem/glsl-studies` [MIT, commit `eedc89ba80`] plus the security-hardened local `library/` & `catalog.json` verified by `scripts/shader_vfx_pipeline.py`) as a zero-texture procedural shader library, mathematical look-dev reference, SDF/volumetric/wind building-block kit, and GPU optimization manual across `technical_artist`, `vfx_artist`, `environment_artist`, `character_artist`, `art_director`, `cinematics_trailer_director`, and `game_programmer` workflows.

- **Raw Starting Material:** Start from the target material/effect physical parameters, engine render pipeline color space (scene-linear `OCIO v2` / AgX), target GPU/TBDR frame budget, and `catalog.json` + pure `#version 300 es` source modules under `library/` — never hand-pasting unverified shader snippets or double-tonemapped study outputs.
- **Unprompted Expert Practices:** Assemble dependencies deterministically via `toolkit-assemble` rather than hand-copying; strip study ACES/gamma when porting into engine PBR pipelines; gate any `> 3.0 Hz` modulation with `u_vfx_flash_scale` / `reduced_flash`; eliminate large local arrays (register spills), clamp volumetric `tFar` to scene depth, and verify `glslangValidator` + GPU self-checks before profiling on hardware.

## 1. CLI Workflow (`scripts/shader_vfx_pipeline.py`)

Never hand-copy multi-file dependencies or manually grep 479 shaders when deterministic tooling is available:

```bash
# 1. Search all 479 GLSL files (454 studies + shared libs/checks) by topic, collection, or kind
python scripts/shader_vfx_pipeline.py toolkit-search flame --collection volumes
python scripts/shader_vfx_pipeline.py toolkit-search wind --kind common
python scripts/shader_vfx_pipeline.py toolkit-search --collection vfx_animated

# 2. Deterministically assemble any modular or standalone study with exact dependency order
python scripts/shader_vfx_pipeline.py toolkit-assemble sculpt/13_chiseledge --output game/shaders/ref_chiseledge.glsl
python scripts/shader_vfx_pipeline.py toolkit-assemble volumes/14_soot_flame --with-example --output game/shaders/ref_soot_flame.glsl
python scripts/shader_vfx_pipeline.py toolkit-assemble interfaces/01_half_filled_tumbler --with-example
python scripts/shader_vfx_pipeline.py toolkit-assemble interfaces/01_half_filled_tumbler --pass caustic-vert
python scripts/shader_vfx_pipeline.py toolkit-assemble common/wind --with-example
python scripts/shader_vfx_pipeline.py toolkit-assemble sculpt/11_claystrips --glslang-compat

# 3. Assemble GPU numerical self-checks (white RGBA8 pass oracle in WebGL2)
python scripts/shader_vfx_pipeline.py toolkit-assemble common/checks/geometry
python scripts/shader_vfx_pipeline.py toolkit-assemble volumes/checks/slab
python scripts/shader_vfx_pipeline.py toolkit-assemble volumes/22_two_deck_lidar --check experiments
python scripts/shader_vfx_pipeline.py toolkit-assemble interfaces/checks/tumbler

# 4. Audit any authored/ported game shader (TBDR discard, while(), license, TIME/_Time.y/uTime >3Hz PSE, NaN pow, array spills)
python scripts/shader_vfx_pipeline.py audit-shader game/shaders/my_shader.gdshader

# 5. Verify toolkit integrity, zero malware/symlinks/disallowed extensions, and catalog parity
python scripts/shader_vfx_pipeline.py toolkit-audit
```

## 2. Collection & Module Map (454 Studies · 35 Directories)

All source files live under `library/<collection>/` and are indexed in `catalog.json`.

### A. Composable Function Modules & Shared Libraries (97 Modular Studies + Shared Core)

| Collection | Count | Integration & Guide | Key Capabilities |
|---|---:|---|---|
| `common` | 1 lib + example + check | [library/common/WIND.md](library/common/WIND.md) · [checks](library/common/checks/README.md) | `wind.glsl`: world-space `windVelocity`, passive `windAdvect`, anchored forward `windDeform`, analytic Jacobian `windDeformNormal`, inverse `windRestPoint` + conservative `windPaddingRadius` / `windMarchScale` for SDF raymarchers, multi-instance gust wave `windInstanceSample`. |
| `sculpt` | 28 modules + cylinder/coating ops | `00_common.glsl` (+ `00_fibre.glsl` for `10`/`20`, `12_facetnoise.glsl` for `13`/`18`) · [library/sculpt/TOOLS.md](library/sculpt/TOOLS.md) | 01–20 surface relief/displacement (`terrace`, `mudcrack`, `hammered`, `scales`, `knurl`, `panels`, `strata`, `weave`, `claystrips`, `facetnoise`, `chiseledge`, `fracture`, `damgroove`, `weldbead`, `peellayer`, `gyroidinfill`, `wrinkle`); 21–28 local CAD/sculpt tools (chamfer/fillet, scrape, engraving, emboss/deboss, stepped pocket, fitted inlay, pinch/crease, scallop gouge) + `operators/cylinder_coating.glsl`. |
| `materials` | 19 modules | `00_common.glsl` (+ `00_fibre.glsl` for `01`/`02`) | Microstructure SDF/material modules: `feather`, `brocade`, `jelly`, `citrus`, `thinfilm` (soap interference), `endgrain`, `ferrofluid`, `frost`, `opal`, `honeycomb`, `kelp`, `coral`, `wax`, `leather`, `rosette`, `coiling`, `dew`, `damascus`, `gills`. |
| `volumes` | 40 modules + 3 renderers + 3 checks | `00_common.glsl` (+ `experiment_common.glsl` for 21–40) · [library/volumes/README.md](library/volumes/README.md) | 01–10 single-scatter Beer–Lambert + HG phase (cumulus, plume, oculus, vortex ring, godrays, dust devil, underwater shafts, eclipse); 11–20 chromatic extinction/emission/2nd scatter (crossed beams, aurora, soot flame, twilight limb, shock cells); 21–40 transient transport & angular optics (lidar, light echo, fluorescence, ice halo/sundogs/pillar, corona, Mie glory/fogbow, polarized sky, dipole SSS milk/marble, nebula, airglow). |
| `interfaces` | 10 modules + transport + caustic pass + 2 checks | `00_common.glsl` -> `<scene>` -> `examples/transport.glsl` -> `render.glsl` / `receiver.*.glsl` · [library/interfaces/README.md](library/interfaces/README.md) | Multi-interface dielectric refraction, Fresnel splits, TIR, Beer–Lambert absorption, capillary meniscus, dispersive prism, and additive `RGBA16F` photon-packet table caustics. |

### B. Standalone Procedural Shaders (357 Studies · `#version 300 es` + `void main()`)

| Domain Group | Collections (Study Count) | Notable Guides & Techniques |
|---|---|---|
| **Real-Time Game VFX** | `vfx_palette` (10), `vfx_stylized` (10), `vfx_realistic` (10), `vfx_animated` (10), `thermal` (10) | Seamless 3.0 s harmonic loops (`fract(uTime / 3.0)`), volumetric fireballs/smoke plumes/shockwaves, arcane portals/beams/novas, plasma arcs, welding/magma. *Check `pse_strobe_advisory_hz` in `catalog.json` before shipping.* |
| **Organic, Bio & Nature** | `fur` (10), `fibres` (10), `leaves` (10), `terrain` (30), `skin` (10), `plants` (15), `animal` (13), `fungi_marine` (10) | [library/fur/FUR_REPORT.md](library/fur/FUR_REPORT.md) (Marschner/Yan/Chiang), [library/fibres/README.md](library/fibres/README.md) (sub-pixel coverage AA & relighting), [library/leaves/GINKGO_WIND.md](library/leaves/GINKGO_WIND.md) (harmonic wind cantilever + pinned dew), [library/terrain/README.md](library/terrain/README.md) (30 procedural landscapes + 4 seasons). |
| **PBR Surfaces & Industrial** | `metals` (10), `ceramics` (10), `textiles` (15), `wear` (16), `construction` (15), `mechanical` (11), `urban` (10), `minerals` (14), `print` (11), `electronics` (10) | Anisotropic brushed/damascus/cast metals, celadon crackle/kintsugi/bone-china SSS, knitted/woven fabrics, rust/verdigris/soot/charring wear masks, masonry/joinery, gears/bearings, asphalt/paving, agate/geode/pyrite crystals, halftone/watercolor/woodblock print, PCB/LCD subpixel arrays. |
| **Fluids, Optics & Soft Matter** | `liquids` (15), `ice` (11), `optics` (11), `deformation` (10), `foams` (10), `granular` (10), `food` (10) | Capillary ripples/menisci/splashes, frost/icicles/glaciers, lenses/Fresnel/diffraction/iridescence, buckling/tearing/origami/wrinkles, soap/aerogel foams, wet-dry capillary sand/soils, open-crumb/laminated/caramelized microstructures. |

## 3. Standalone Uniform Contract & Module Assembly Rules

- **Standard Standalone Uniforms (newest 26 collections):** `uResolution` (`vec2`), `uTime` (`float`, seconds), `uOpen` (`float`, `0..1` cutaway/alternate state), `uLightMode` (`int`: `0` Hero, `1` Neutral Grayscale `R==G==B` with emissive muted, `2` Grazing, `3` Backlit), `uCamMode` (`int`: `0` Hero, `1` Macro close-up). Renders cleanly with `uResolution` alone.
- **Collection-Specific Uniforms:**
  - `fibres`: set `uLightMask = 7` (bits 1=key, 2=fill, 4=rim/internal; `0` turns all lights off). See `library/fibres/README.md` camera table.
  - `fur`: `uLightMode`, `uColorMode`, `uDensity`, `uLength`, `uModeParam`, `uSeed`, `uDebugMode`, `uBgColor`.
  - `terrain`: `uView` (0/1/2), `uEye`, `uTarget`, `uSlide`, `uLight`, `uDebug`, `uReference` (+ `uWindStrength`/`uWindHeading` on birch peat upland).
  - `volumes`: `uDebug` (`1` transmittance, `2` direct scatter, `3` emission, `4` 2nd scatter), `uReference=1` finer integrator.
  - `interfaces`: `uLightAzimuth`, `uDebug`, `uHasReceiver`, `uFastReflection`; caustic pass renders `384x384` `GL_POINTS` into `256x256 RGBA16F` with `ONE, ONE` additive blending.
- **`glslang 16.6.0` Compatibility:** `sculpt/lib/11_claystrips.glsl` exposes `ClayStripsSpec.length` by default; pass `--glslang-compat` to `toolkit-assemble` (which inserts `#define CLAY_STRIPS_LENGTH_FIELD stripLength`) when compiling under strict `glslang 16.6.0`.

## 4. Cross-Engine Porting Matrix (GLSL ES 3.00 -> Game Engines)

When porting math, SDFs, wind deformation, or VFX kernels from `library/` into shipping game passes under `game/shaders/**`:

| GLSL ES 3.00 (`library/`) | Godot 4.7 `.gdshader` | Unity 6 URP/HDRP `.hlsl` | UE5 HLSL / Material | Critical Pitfall |
|---|---|---|---|---|
| `mix(a, b, t)` | `mix(a, b, t)` | `lerp(a, b, t)` | `lerp(a, b, t)` | Exact equivalent. |
| `fract(x)` | `fract(x)` | `frac(x)` | `frac(x)` | Exact equivalent (`x - floor(x)`). |
| `mod(x, y)` | `mod(x, y)` | `x - y * floor(x / y)` | `x - y * floor(x / y)` | **NEVER blindly replace `mod` with HLSL `fmod`!** `fmod` truncates toward zero and flips sign for negative `x`, breaking periodic cells/tiling. |
| `mat3(c0, c1, c2) * v` | `mat3(c0, c1, c2) * v` | `mul(m, v)` *(transpose or row-construct!)* | `mul(m, v)` | GLSL `mat3(c0,c1,c2)` takes **columns**; HLSL `float3x3(r0,r1,r2)` takes **rows**. Transpose when porting `windFrame` or orthonormal bases! |
| `atan(y, x)` | `atan(y, x)` | `atan2(y, x)` | `atan2(y, x)` | Guard `(0.0, 0.0)` to avoid driver-dependent NaN. |
| `pow(x, y)` | `pow(max(x, 1e-6), y)` | `pow(max(x, 1e-6), y)` | `pow(max(x, 1e-6), y)` | `pow(negative, 2.0)` produces NaN in GLSL ES 3.00 & SPIR-V/HLSL. Use `x * x` for squares! |
| `uTime` | `TIME` | `_Time.y` | `View.GameTime` | Gate any `> 3.0 Hz` modulation with `u_vfx_flash_scale` / `reduced_flash` (`audit-shader` enforces this). |
| Study ACES + `pow(c, 1/2.2)` | **STRIP!** Output scene-linear `ALBEDO` / `EMISSION` | **STRIP!** Output linear `SurfaceData` | **STRIP!** Output linear BaseColor / Emissive | Never double-tonemap! Engine post-processing owns `OCIO v2` / AgX / Khronos PBR Neutral / HDR10 PQ. Keep dielectric `ALBEDO` in `[30–240 sRGB]` linear equivalent. |
| Full-screen SDF raymarch | Use for procedural baking, decals, impostors, skyboxes, or bounded bounding-box volumes | Compute/RenderFeature bake or bounded volume shader | Custom HLSL / Material Function / Volume | Do not replace mesh rasterization with full-screen raymarching on mobile TBDR; clamp `tFar` to scene depth (`DEPTH_TEXTURE`), cap iterations, and ban opaque `discard`. |

## 5. Measured GPU Optimization & WebGL2 Safety Rules

Full measured benchmarks (Apple M4 / ANGLE Metal + WebGL2 SwiftShader) live in [references/prompt.md](references/prompt.md). Apply these rules on every shader edit:

1. **Eliminate Large Local Arrays (Register-Spill Prevention — up to 2.01x speedup):** Local `vec3 S[81]` / `float A[81]` arrays spill from VGPRs to slow scratch memory. Track only top-`K` winners in scalars/vecs and recompute cheap hashes on the fly.
2. **Conservative Lower-Bound Pruning:** Before cubic Bezier Newton solvers, 5x5x5 Voronoi outer shells, or nested SDF branches, test an exact AABB/sphere lower bound against `best + k` (never tighter than `smin` blend radius `k`, and always guard `dot(v, v) > thr * thr` with `thr > 0.0`).
3. **Split Distance-Only vs Shading Paths:** Defer `atan`, tangent frames, material IDs, and gap derivatives to the final surface hit; keep the raymarch loop distance-only.
4. **Volumetric Raymarching Discipline:** Intersect tight analytical bounds `[tNear, tFar]`, clamp `tFar = min(tFar, tSolidHit)`, terminate Beer–Lambert loops at `transmittance < 0.02`, keep budgets at `48–64` steps with smooth boundary density fade, and avoid coarse checkerboard/IGN dithering (`< 0.35 * dt`).
5. **GLSL ES 3.00 Correctness Hazards:**
   - Never call `pow(negative, 2.0)` -> use `d * d` or `pow(max(x, 1e-6), y)`.
   - Tetrahedral normals: use unit-sign weights `const vec2 k = vec2(1.0, -1.0);` — never multiply by `e` twice (`eps^2` underflow).
   - Keep `minStep < 0.5 * hitThreshold` + 4–5 step bisection on `d < 0.0` to prevent concentric contour slicing.
   - Avoid triangulated `ph` soft-shadow formulas on non-unit SDFs (causes zebra banding); use `res = min(res, k * h / t)` with normal bias.
   - Drive looping VFX from `float phase = fract(uTime / 3.0);` with integer harmonics of `TAU * phase`.

## 6. External Ground-Truth Oracles & Verification

- **Toolkit Integrity & Security Gate:** `python scripts/shader_vfx_pipeline.py toolkit-audit` (proves zero disallowed extensions, zero symlinks, zero bidi/null bytes, zero GPL/CC-BY-NC markers, zero TBDR `discard`/`while`/`FRAME_COUNT`, and 100% `catalog.json` parity across all 479 shaders).
- **Ported Shader Static Gate:** `python scripts/shader_vfx_pipeline.py audit-shader <path>` (catches TBDR opaque `discard`/`clip()`, unbounded `while()`, FPS-coupled `FRAME_COUNT`/`gl_FrameID`, `> 3.0 Hz` `TIME`/`_Time.y`/`View.GameTime`/`u_time`/`uTime` strobes without `reduced_flash` guard, negative-literal `pow()`, and large non-const array register-spill warnings).
- **Compiler & GPU Self-Check Oracles:** Run `glslangValidator -S frag <assembled.glsl>` when installed in the environment, render the 6 GPU numerical self-checks (`common/checks/geometry`, `volumes/checks/{slab,emission,experiments}`, `interfaces/checks/{tumbler,reflection}`) into unblended RGBA8 targets expecting `(255,255,255,255)` across all pixels, audit animated VFX captures via `python scripts/shader_vfx_pipeline.py audit-pse`, and profile ported game shaders in RenderDoc / PIX / AMD RGP / Xcode Metal Debugger / Arm Performance Studio on physical min-spec hardware.

- **Pinned Shader Validation & Source Ecosystem (`tools/gamedev-ecosystem/manifest.json`)**: `tools/gamedev-ecosystem/glsl-studies` (MIT; full cloned upstream source repo at `eedc89ba80` including reference previews and upstream study history), `tools/gamedev-ecosystem/glslang` (`glslangValidator`, BSD-3/Apache-2.0; compile-checks GLSL ES 3.00 studies during `toolkit-audit`), and `tools/gamedev-ecosystem/slang` (Apache-2.0 w/ LLVM-exception).
