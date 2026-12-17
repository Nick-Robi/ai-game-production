# Fibre Rendering & Relighting Studies

Ten standalone GLSL ES 3.00 fragment shaders. Each one models a different fibre architecture and responds clearly when you relight it. Everything is procedural: no textures, baked atlases, external geometry or trained weights.

Ambition reference: Yuri Artiukh, [Cocoon](https://akella.github.io/codevember-2026/20/) ([notes](https://akella.github.io/codevember-2026/20/notes.html)). Cocoon's silk is convincing for three reasons. First, individual fibres of several kinds lie over a supporting shell. Second, every fibre is drawn at least one pixel wide, and a thinner one fades in proportion instead of vanishing. Third, light from outside and light from inside are kept separate until the final mix. Cocoon learns its transport with neural PRT. These studies keep the same structural ideas but replace the learned transport with analytic fibre lobes, Beer–Lambert transmission and SDF shadows.

## Using the shaders

The repository contains only the GLSL. Each file is a complete `#version 300 es` fragment shader with its own `main()`. To run one, draw a full-screen triangle in any WebGL2 or OpenGL ES 3.0 host and set the uniforms below. Set `uLightMask = 7`, because a mask of 0 switches every light off. Unset `uLightPreset`, `uExposure` and `uCamFov` fall back to the hero preset, exposure 1 and the study's default FOV.

Reference cameras used for `previews/fibres/*.jpg` and the review sheets (4:3 aspect):

| Study | `uCamPos` | `uCamTarget` | `uCamFov` | `uInternalLight` (hero / backlit sheet) |
|---|---|---|---|---|
| 01 milkweed seed | (0.00, 0.18, 2.55) | (0, 0.12, 0) | 35 | 0.65 / 1.45 |
| 02 spider web dew | (0.15, 0.10, 2.35) | (0, 0, 0) | 36 | 0.40 / 1.10 |
| 03 silk membrane | (0.25, 0.32, 2.45) | (0, 0, 0) | 36 | 0.85 / 1.50 |
| 04 torn paper edge | (0.10, 0.42, 2.25) | (0, 0, 0) | 34 | 0.50 / 1.35 |
| 05 glass-fibre bundle | (0.20, 0.22, 2.45) | (0.05, 0, 0) | 35 | 1.15 / 1.80 |
| 06 copper wire wool | (0.15, 0.25, 2.30) | (0, 0, 0) | 35 | 0.35 / 1.00 |
| 07 carbon-fibre tow | (0.30, 1.05, 3.45) | (0.08, 0, 0) | 35 | 0.30 / 0.90 |
| 08 dry grass awns | (0.15, 0.25, 2.55) | (0, 0.10, 0) | 35 | 0.45 / 1.15 |
| 09 hemp rope end | (0.22, 0.28, 2.40) | (0.05, 0, 0) | 35 | 0.35 / 1.00 |
| 10 hyphal mat | (0.00, 1.05, 2.45) | (0, −0.08, 0) | 36 | 0.90 / 1.60 |

The Front/Key and Grazing comparison panels use `uInternalLight = 0`, so they show external light only.

## Shared shader contract

Every study declares the same uniforms, so one host can drive any file:

| Uniform | Meaning |
|---|---|
| `uResolution`, `uTime` | Viewport size and time (time is unused, so renders are deterministic) |
| `uCamPos`, `uCamTarget`, `uCamFov` | Look-at camera, vertical FOV in degrees |
| `uLightPreset` | 0 Hero, 1 Front/Key, 2 Grazing, 3 Backlit/Internal, 4 Custom |
| `uLightDir` | Custom key direction (preset 4) |
| `uInternalLight` | 0–2. Rim, rear-lamp, end-light, translucency or condenser strength, depending on the study |
| `uExposure` | Linear multiplier before ACES; the presets and comparison sheets use 1.0 |
| `uLightMask` | Bits: 1 key, 2 fill, 4 rim/internal. Each light can be shown alone |
| `uSeed` | Stable disorder seed |
| `uDebugMode` | 0 beauty, 1 tangent/normal, 2 component/strand ID, 3 optical depth/coverage/AO |

Rules shared by all studies:

- Lights are summed in linear radiance, then ACES-tonemapped and gamma-encoded.
- Albedos are diffuse colour only; specular and scattering come from the lighting terms.
- Relighting changes only the lights. Geometry, camera and exposure stay fixed (see `review/relighting_comparison.png`).
- Thin fibres use energy-preserving coverage: a half-width of at least 0.55 px, with alpha scaled by `(2r/px)^~0.75`.

Each file documents its public entry points in its header.

## Studies

| # | File | Representation | Relighting response | Approximations (stated in each header) | Key references |
|---|---|---|---|---|---|
| 01 | `01_milkweed_seed.glsl` | 84 tapered quadratic-Bézier filaments (8 segments each) rooted on a raymarched achene crown | The rim light resolves the silhouette against black; backlight brightens TT | R/TT/TRT lobes. The hollow lumen is approximated as a boosted TT lobe plus wrap. Achene shadow by SDF ray. Crown occlusion is an analytic gradient | Marschner 2003; Chiang 2016; Yan 2015; Cummins 2018 |
| 02 | `02_spider_web_dew.glsl` | 14 radial spokes and 9 catenary capture rings on a bowed orb, with prolate droplets centred on evaluated strand points | Silk shows thin anisotropic glints; drops show a sharp front glint and a caustic crescent on the far side from the light | Droplet refraction is a single bent backdrop lookup, not a full two-interface trace. The caustic is an analytic lobe | Zheng 2010; Vollrath & Porter 2006; Marschner 2003 |
| 03 | `03_silk_membrane.glsl` | Anticlastic saddle sheet built from 3 crossed strand fields, 3 thin windows, scallop-chord gossamer and corner anchor threads | Lit from the front, the thin windows read dark. Lit from behind by the same lamp, they glow amber | Beer–Lambert optical depth plus a Henyey–Greenstein forward lobe, with no volumetric path | Aliaga 2017; Khungurn 2015; Chiang 2016 |
| 04 | `04_torn_paper_edge.glsl` | Curled sheet SDF with a two-ply stepped bevel, plus 64 fibrils rooted inside the bevel | Raking light carves flocculation relief; backlight makes the thin bevel glow | Kubelka–Munk-like warm transmission from an analytic local thickness | Kubelka & Munk 1931; Donner & Jensen 2005; Niskanen 2008 |
| 05 | `05_glass_fibre_bundle.glsl` | 48 cubic-Bézier glass fibres (12 segments) in a ferrule, with exact disc end-faces | Side light gives only Fresnel R/TT glints. The end light (`uInternalLight`) lights the cleaved cores cyan and leaks only at the outer side of the bend | TIR transport is analytic. Guided radiance is attenuated along *s*; bend leakage scales with curvature κ(s); the exit uses an NA-like lobe. No internal bounces are traced | Snyder & Love 1983; Hecht 2017; Marschner 2003 |
| 06 | `06_copper_wire_wool.glsl` | 6 rotated, pole-free shells of curled wire rings with a hard min-union, plus 28 analytic loops whose ends tuck back into the pad | Highlights stretch along the wire tangent; the dark interior deepens under backlight | Conductor Fresnel (Johnson & Christy) with anisotropic GGX. Interreflection is approximated by an F0² term. The occluder core is shaded as a near-black cavity | Johnson & Christy 1972; Gulbrandsen 2014; Kajiya & Kay 1989 |
| 07 | `07_carbon_fibre_tow.glsl` | 5 unequal sub-bundles with ~95° axial twist, count-variation swell, splay, plus 38 split-end and stray filaments. No weave | The gloss band moves along the tow as the light crosses it; grazing light leaves the body dark | Micro-filament striation replaces individual 7 µm fibres. Graphite F0 ≈ 0.18 | Kajiya & Kay 1989; Aliaga 2017; Palik |
| 08 | `08_dry_grass_awns.glsl` | Culm, 12 spindle spikelets and 44 geniculate awns rooted in the lemmas | Strong grazing glint on the awns; backlight lights the papery glume edges | Waxy silica cuticle uses R + TT lobes. Husk translucency is analytic | Elbaum 2007; Marschner 2003 |
| 09 | `09_hemp_rope_end.glsl` | 3-level hierarchy: 3 Z-laid strands, 3 S-laid yarns each, 48 loose bast whiskers. Twist unlays with a C2 rate integral | The rope's dense core goes to silhouette under backlight while the whisker halo glows | Twist relief is an SDF ridge, not resolved bast cells | Costello 1997; Hearle et al. 1969; Sadeghi 2013 |
| 10 | `10_hyphal_mat.glsl` | 3 strata of smin-joined curved capsules with anastomoses, tips and vertical bridges. The boundary comes from node pruning, not clipping | Raking epi-light shows top topography only. Brightfield transmission shows deep strata, absorbing septa and dark refractive rims | 4-tap optical-thickness probe with Beer–Lambert. The aperture loss at rims is analytic | Fricker 2017; Bartnicki-Garcia 2002 |

## QA record (against `GLSL_RENDER_QA.md`)

For every study, `review/<id>/qa_sheet.png` shows eight panels:

- Front, grazing and backlit lighting, all with the same camera and exposure.
- A macro view.
- An orbit grazing camera and an opposite camera.
- Tangent/normal and ID debug views.

`review/relighting_comparison.png` holds the matched-camera lighting comparison. `review/<id>/orbit_strip.png` shows 6 of 24 orbit frames, and `review/orbit_stability.json` holds the temporal numbers.

Defects found and fixed in this pass:

| Study | Checklist item | Defect | Cause and fix |
|---|---|---|---|
| 03 | #15 clipping / exposure | Sheet overfilled the frame; backlit view blown out; strays floated as dashes off the edge | Shrank the mask. The HG lobe was scaled ×2.8, so it is now energy-bounded. Strays are now chords between bisected boundary points plus four corner anchor threads |
| 06 | #17 / appearance | The smooth occluder core read as a glossy blob | The core is shaded as a near-black cavity (≈ zero direct or single-bounce light at 3–4 layers deep) |
| 07 | #15 | Tow and split ends clipped at both edges of the frame | Reframed the reference camera (table above). Cylinder strays scaled to the same radiance range as the ribbon body |
| 09 | #16 normal crease | A vertical crease across every yarn at the unravel point | Confirmed by moving `X_UNRAVEL`, which moved the crease with it. Cause: the twist-rate drop had an unbounded second derivative. Replaced with the closed-form integral of a smoothstep rate (C2) |
| 09 | geometry | Hooks at the tail ends and flat slicing | Added one closest-point refinement along the yarn curve and reduced the tail kink |
| 10 | #9 / #15 | A flat "propeller" blade with an exposed tube section | `max(d, length(p.xz) - 1)` sliced the hyphae. Replaced with topological node pruning, so every boundary hypha now ends in a capsule cap |
| 10 | relighting | Transmitted mode washed out (hyphae brighter than the field) | Brightfield model: field × Beer × aperture loss, so walls absorb and rims read dark |
| 01 | #2 / #1 | The achene base pinched to a needle | Widened the width floor and capped the wing |

Checks run (the render and QA tooling used for these checks is not part of the repository; the resulting images and numbers are):

- All 10 shaders pass `glslangValidator -S frag` and compile and link in Chrome WebGL2 (ANGLE Metal). Clip fraction is 0% on every hero.
- The shared uniforms were exercised interactively in a WebGL2 host: lighting presets change the rendered pixels (hero 26129, backlit 30030, grazing 9829, summed RGB on a probe row), and a frame takes about 144 ms at 1365×768.
- Non-finite values (#20): the hemp orbit had 71 pure-black pixels across 24 frames. A probe build with `isnan`/`isinf` flags showed no NaN or Inf in either shading branch at those pixels; they are crevice pixels that are dark under AO and shadow. The other studies had 0 or 1 such pixels.

## Known limitations

- **One sample per pixel.** Coverage AA applies only to the analytic curve fibres. Raymarched SDF wires and tubes (06 interior, 09 yarns, 10 hyphae) alias at small scale. In `orbit_stability.json`, the mean 2nd temporal difference is 22 for 06 copper, against 2–10 for the other studies. Part of that is real parallax at 1.5° steps, but 06 still shimmers visibly in motion. Supersampling or a coverage pass is the fix and has not been done.
- **Depth-unsorted strand compositing.** Studies 01/02/04/05/07/08 accumulate fibres in loop order using front-to-back alpha but no depth sort, so where two strands cross, the farther one can draw over the nearer. This is minor at the shipped fibre counts.
- **Cut ends.** The frayed yarn ends in 09 terminate as rounded caps of tapered tubes. Some read as flat chisel ends rather than broomed fibres.
- **No inter-fibre shadows between curve fibres.** Curve fibres are shadowed only by the solid parts (seed, paper, rope, tow body), not by each other. Crown or root occlusion is analytic.
- **Droplet optics (02)** use one refracted lookup, not a two-interface trace. Glass TIR (05) is analytic transport, not traced.
- **Performance.** Hero renders take about 0.1–0.4 s per frame at 2 Mpx on an M-series GPU. Interactive hosts should render at 1× device pixel ratio.

For the hemp rope, set `uWindStrength` to 0–1 and `uTime` in seconds. The intact braid bends from the whipping collar. Beyond the unravel point, the individual yarns and free whisker tips gain additional motion. The optional local `uWindDirection`, world-space `uWindAnchorWorld`, `uWindWaveVector` and persistent `uWindID` use the [shared wind convention](../common/WIND.md).
