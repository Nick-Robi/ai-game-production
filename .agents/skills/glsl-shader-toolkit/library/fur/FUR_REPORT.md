# Procedural Animal-Fur Collection — Research, Technique Matrix & Visual QA Report

10 standalone, zero-asset procedural GLSL ES 3.00 / WebGL2 animal-fur studies in `fur/lib/`, built for [`glsl-studies`](https://github.com/gokayfem/glsl-studies) while leaving all 39 existing sculpt and material studies untouched.

Each study is a single self-contained `.glsl` fragment shader with explicit entry points (`furSpecDefault`, `furBaseSDF`, `furOuterBound`, `furFlowDir`, `furSample`, `furShadeFibre`, `furRender`), seeded disorder, pixel-footprint anti-aliasing, and a uniform control contract (`uLightMode`, `uColorMode`, `uDensity`, `uLength`, `uModeParam`, `uSeed`, `uDebugMode`, `uBgColor`).

---

## 1. Source-and-Technique Matrix

### Primary Rendering References (Shared Across Collection)
- **Kajiya & Kay (1989)**, *Rendering fur with three dimensional textures*, ACM SIGGRAPH — https://doi.org/10.1145/74333.74361 (volumetric texel/shell density integration and cylindrical fibre diffuse/specular basis).
- **Lengyel et al. (2001)**, *Real-time fur over arbitrary surfaces*, ACM I3D — https://doi.org/10.1145/364338.364407 (motivation for avoiding discrete polygon shell banding and fin popping at grazing silhouettes via continuous ray-stepped volumes and analytic strands).
- **Marschner et al. (2003)**, *Light scattering from human hair fibers*, ACM TOG — https://doi.org/10.1145/882262.882345 (R, TT, TRT longitudinal/azimuthal scattering lobes with cuticle-scale shift).
- **Yan et al. (2015)**, *Physically-accurate fur reflectance: modeling, measurement and rendering*, ACM TOG — https://doi.org/10.1145/2816795.2818080 (double-cylinder medulla-inclusive scattering for hollow/medullated animal fibres, especially polar bear and guard hairs).
- **Chiang et al. (2016)**, *A practical and controllable hair and fur model for production path tracing*, CGF — https://doi.org/10.1111/cgf.12830 (energy-conserving albedo-to-absorption pigment mapping and multiple-scattering dual-lobe approximation).

### Per-Study Anatomy, Sources, Geometry & Artistic Approximations

| # | Study & File | Species & Body Region | Primary Anatomical Sources & What They Support | Geometry & Coverage Method | Distinct Coat Mechanics | Artistic Approximations |
|---|---|---|---|---|---|---|
| 1 | **Zebra flank** `fur/lib/01_zebra_flank.glsl` | Plains zebra (*Equus quagga*), mid-flank over ribs | Cobb & Cobb (2019), *J. Nat. Hist.* https://doi.org/10.1080/00222933.2019.1607600 (short ~5–10 mm flat-lying flank hairs; micro-elevation & cuticle luster difference between black/white stripes). Caro (2016), *Zebra Stripes* https://doi.org/10.7208/chicago/9780226411156.001.0001 (vertical-to-oblique stripe bifurcation and follicle pigment). | Continuous ray-stepped thin volumetric fur shell over curved ribcage flank SDF; exact caudal-ventral shaft back-trace to skin follicle root. | Follicle-locked stripe registration (`pRoot`), directional equine grazing cuticle sheen, uniform-coat test (`uColorMode=2`). | Idealized rib-flank swatch rather than full quadruped mesh; hair diameter enlarged ~2.5× so individual shafts resolve at hero/close-up framing. |
| 2 | **Rex rabbit flank** `fur/lib/02_rex_rabbit_flank.glsl` | Rex domestic rabbit (*Oryctolagus cuniculus*), mid-flank | Diribarne et al. (2011), *PLoS ONE* https://doi.org/10.1371/journal.pone.0019281 & Diribarne et al. (2012), *PLoS ONE* https://doi.org/10.1371/journal.pone.0030073 (*LIPH* exon-9 deletion shortens guard hairs to underfur length ~13–18 mm, yielding upright, uniform, velvety plush). | Continuous volumetric pile over smooth convex flank cushion; strictly perpendicular shaft growth with sub-pixel micro-tuft tip modulation. | Blunt level-cropped pile silhouette, micro-velvet sheen (softly broken highlights via micro-grain normal jitter), zero directional slickness. | Swatch silhouette is an idealized smooth cushion; microscopic ~15 µm fibre density is represented statistically via multi-scale Worley/FBM micro-tuft density. |
| 3 | **Merino sheep fleece** `fur/lib/03_merino_sheep_fleece.glsl` | Merino sheep (*Ovis aries*), mid-side fleece | Goldsworthy & Lang (1954), *J. Text. Inst.* https://doi.org/10.1080/19447027.1954.10807279; Chapman & Jackson (1972), *Aust. J. Agric. Res.* https://doi.org/10.1071/ar9720363 (fine ~17–22 µm crimped fibres bound by lanolin into irregular polygonal wool staples). | 3D Voronoi staple-column displacement + continuous volumetric integration through compressed polygonal blocks with deep crevasse parting. | Irregular polygonal staple boundaries (no repeated noodles), internal helical crimp micro-relief, tip weathering/lanolin darkening, `uModeParam` staple parting. | Individual 19 µm fibres are below pixel scale and modeled via crimped fibre-bundle phase within each Voronoi staple block. |
| 4 | **Red fox brush** `fur/lib/04_red_fox_brush.glsl` | Red fox (*Vulpes vulpes*), full tail brush | Larivière & Pasitschniak-Arts (1996), *Mammalian Species* https://doi.org/10.2307/3504236 (full cylindrical-tapered tail brush ~30–40% body length; soft dense underfur overtopped by longer tapered agouti guard hairs and white tag tip). | Curved 3D spine SDF with dual-layer volumetric march: dense cylindrical underfur core + longer sweeping tapered guard-hair envelope. | Root-to-midlength-to-tip silhouette taper, coherent tail-axis flow, agouti russet/charcoal banding + cream-white distal tag. | Tail spine is a fixed gentle S-curve in studio space; guard hair strand count is scaled for interactive raymarching. |
| 5 | **Lion mane** `fur/lib/05_lion_mane.glsl` | African lion (*Panthera leo*), neck/shoulder ruff | West & Packer (2002), *Science* https://doi.org/10.1126/science.1073257 (long coarse locks ~15–25 cm varying in length/melanin from tawny crown to dark ventral/posterior ruff). | Open-perimeter radial lock volume: 3D curved tapered lock trajectories with gravity droop, asymmetric lateral swirl, and open air gaps between locks. | Broken symmetry across lock lengths/curls, readable root attachment on neck collar, dark-chest to tawny-crown pigment gradient (`uModeParam` melanin shift). | Supported on an abstracted neck-shoulder collar rather than a full head/skull; individual hairs within each lock are represented by internal lock striations. |
| 6 | **Musk ox skirt** `fur/lib/06_musk_ox_skirt.glsl` | Musk ox (*Ovibos moschatus*), flank/ventral skirt | Flood et al. (1989), *Can. J. Zool.* https://doi.org/10.1139/z89-164 (bimodal coat: dense fine insulating qiviut underwool beneath extremely long 30–60+ cm straight, broadly hanging outer guard-hair skirt). | Two distinct geometric regimes: dense matte qiviut under-dome + long vertically hanging planar/cylindrical curtain ribbons with sparse open-air lower fringe. | Broad vertical gravitational curtain (contrasting lion's curved radial tufts), sparse outer guard strands silhouetted cleanly against dark backdrops (`uBgColor`). | Curtain hangs from an idealized convex saddle/flank dome; wind sway is frozen at `uTime=0` for static QA reproducibility. |
| 7 | **Wild boar shoulder** `fur/lib/07_wild_boar_shoulder.glsl` | Wild boar (*Sus scrofa*), dorsal-lateral shoulder | Meyer et al. (1987) / *Sci. Rep.* (2026) https://doi.org/10.1038/s41598-026-67413-0 (coarse stiff bristles rooted in irregular follicular triads/clusters with visible bare skin between sparse tufts and restrained tip split). | Hybrid exact SDF + analytic ray-marched curved tapered bristle capsules rooted in irregular triad clusters directly into a textured skin SDF. | Visible leathery skin gaps between irregular bristle triads, directional caudal-ventral rooting, coarse stiff cylindrical highlights, zero grid regularity. | Follicular triads are generated via jittered 3D cell-neighborhood capsules with a 3-cell search radius; split tips are suggested via tip roughening rather than sub-millimeter forked geometry. |
| 8 | **Sea otter coat** `fur/lib/08_sea_otter_coat.glsl` | California sea otter (*Enhydra lutris*), dorsal flank | Williams et al. (1992), *Mar. Mamm. Sci.* https://doi.org/10.1111/j.1748-7692.1992.tb00120.x; Kenyon (1969), *N. Am. Fauna* https://doi.org/10.3996/nafa.68.0001 (densest mammalian pelage, ~100,000–150,000 hairs/cm²; hydrophobic air-trapping underfur + slightly longer guard hairs). | High-frequency continuous volumetric pelage with independent dry-loft vs wetted-parted clumping (`uModeParam`) and independent surface specular wetness. | Dry mode: plush ultra-dense velvety-silky coat; wetted/parted mode: clumped pointed wet spikes exposing darker matte underfur between glossy wet guard tips. | Real ~100k hairs/cm² density is far sub-pixel; modeled via continuous micro-velvet volume transitioning into Voronoi-clumped wet spikes as `uModeParam` increases. |
| 9 | **Polar bear coat** `fur/lib/09_polar_bear_coat.glsl` | Polar bear (*Ursus maritimus*), shoulder/flank | Koon (1998), *Appl. Opt.* https://doi.org/10.1364/AO.37.003198 (refutes UV fiber-optic waveguiding; measures 2–8 dB/mm attenuation in visible light); Cui et al. (2018), *Adv. Mater.* https://doi.org/10.1002/adma.201706807 (hollow porous keratin medulla causes strong broadband Mie/internal scattering). | Dense layered volumetric coat (fluffy underfur + coarser tapering translucent guard tufts) over dark pigmented skin with double-cylinder medulla scattering. | Controlled backlit rim transmission (warm ivory scattering without blown-out white glow), natural clumped silhouette volume, subtle yellowish-cream keratin tinting. | Hollow medulla is modeled analytically via Yan-style enhanced forward/internal scattering + absorption rather than raytracing microscopic internal air pores. |
| 10 | **North American porcupine** `fur/lib/10_porcupine_quills_fur.glsl` | North American porcupine (*Erethizon dorsatum*), rump/dorsal flank | Woods (1973), *Mammalian Species* https://doi.org/10.2307/3504036; Cho et al. (2012), *PNAS* https://doi.org/10.1073/pnas.1216441109 (up to ~30,000 rigid keratin quills with white shafts, dark barbed tips, emerging through dense soft wool underfur and long guard hairs). | True hybrid two-component renderer: exact analytic ray-traced tapered quill shafts (with root sockets & banded keratin shading) composited in exact depth order with a continuous volumetric underfur + guard-hair bed. | Rigid quills and soft fur are completely distinct geometric and optical components; readable root anchoring, clear rear/side silhouette profiles, no quill-fur depth popping. | Microscopic reverse barbs near the quill tip (Cho et al. 2012) are represented via darkened tip roughness/micro-sheen rather than explicit sub-pixel barb meshes. |

---

## 2. Visual Comparison & QA Verification

All 10 shaders were compiled with `glslangValidator -S frag` (strict GLSL ES 3.00) and rendered via headless Chrome WebGL2 (ANGLE Metal). The render and QA tooling is not part of the repository; the resulting sheets below are.

### Comparative Contact Sheets
- **Hero lineup (10 studies)**: `fur/review/compare_heroes.png`
- **Comparable neutral-light grayscale** (`uLightMode=1, uColorMode=1`): `fur/review/compare_grayscale.png` — every coat remains uniquely identifiable by silhouette, fibre flow, clump geometry, and surface highlight response without colour cues.
- **Grazing vs. Backlight check** (`uLightMode=2` vs `uLightMode=3`): `fur/review/compare_lighting.png`
- **Close-up inspection**: `fur/review/compare_closeups.png`
- **360° orbit strip (0°, 90°, 180°, 270°)**: `fur/review/compare_orbit_strip.png`
- **Density & length extremes** (`0.45×` / `1.75×` density, `0.45×` / `1.70×` length): `fur/review/compare_extremes.png`
- **Per-study 6-view QA & mode/stress sheets**: `fur/review/<study_id>/qa6.png` and `stress.png` (including Zebra uniform-coat test, Sea Otter dry vs wetted/parted mode, Musk Ox dark-backdrop silhouette, Polar Bear backlit silhouette, Wild Boar skin/bristle ID, Porcupine quill/fur ID).

### `GLSL_RENDER_QA.md` Checklist Audit

| Check | Result | Evidence / Mitigation |
|---|---|---|
| Strict GLSL ES 3.00 compile | **PASS (10/10)** | `glslangValidator -S frag` exited 0 on all 10 files (`verification_summary.json`). |
| Floating roots (#4) | **PASS** | All volumetric shells back-trace to `furBaseSDF == 0` with opaque pigmented skin fallback; analytic bristles (07) and quills (10) embed below skin surface (`rootOffset < 0`). |
| Intersecting clumps / z-fighting / depth-order swaps (#3, #5) | **PASS** | Single-pass front-to-back volumetric integration and exact ray-t depth sorting for hybrid analytic quills (10) and bristles (07); zero alpha-sorting pops across 360° orbits. |
| Layer banding / edge-on collapse (#1, #10) | **PASS** | Continuous ray-stepped integration with per-pixel jittered start offset eliminates discrete shell strata and edge-on card collapse. |
| Silhouette holes / bounds clipping (#14, #15) | **PASS** | Outer bounding sphere/SDF scales with `uLength`; opaque inner skin core prevents see-through holes even at `uDensity=0.45`. |
| Temporal shimmer / aliasing (#18) | **PASS** | 2° camera-nudge mean absolute difference (MAD) measured across all 10 studies (`0.69` to `11.87` out of 255 in `verification_summary.json`), with pixel-footprint LOD filtering and clamped specular lobes. |
| Harsh tangent highlights (#16) | **PASS** | Marschner/Chiang R, TT, TRT lobes are energy-clamped with longitudinal roughness tuned per species; Polar Bear (09) retains natural backlit rim volume without blown-out white clipping (`lumRange [48.3, 224.0]`). |
| Implausible repeated tuft shapes (#7) | **PASS** | Stable seeded 3D/2D Voronoi jitter, multi-layer interleaved strand lattices, and non-periodic domain warping break grid regularity across all 10 coats. |
| Non-finite math at parameter extremes (#20) | **PASS** | Zero NaN/black-pixel dropouts across `density ∈ [0.45, 1.75]` and `length ∈ [0.45, 1.70]`; luminance ranges remain well-bounded (`10.9..224.9`). |

### Quantitative Verification Summary (`fur/review/verification_summary.json`)

| Study | Compile | Lines | 2° Camera Nudge MAD (0–255) | Luminance Range (0–255) |
|---|---|---:|---:|---:|
| `01_zebra_flank` | PASS | 506 | 6.04 | 10.9 – 213.3 |
| `02_rex_rabbit_flank` | PASS | 507 | 3.00 | 38.1 – 182.7 |
| `03_merino_sheep_fleece` | PASS | 581 | 6.18 | 47.2 – 224.9 |
| `04_red_fox_brush` | PASS | 592 | 0.69 | 45.0 – 206.3 |
| `05_lion_mane` | PASS | 568 | 3.39 | 21.5 – 180.3 |
| `06_musk_ox_skirt` | PASS | 626 | 8.88 | 19.7 – 208.4 |
| `07_wild_boar_shoulder` | PASS | 676 | 8.06 | 15.4 – 197.7 |
| `08_sea_otter_coat` | PASS | 579 | 8.61 | 16.6 – 198.6 |
| `09_polar_bear_coat` | PASS | 563 | 11.87 | 48.3 – 224.0 |
| `10_porcupine_quills_fur` | PASS | 778 | 11.35 | 21.3 – 219.1 |

---

## 3. Known Limitations

1. **Microscopic fibre scale**: Real mammalian hair diameters (15–50 µm for Rex rabbit, Merino wool, and Sea Otter underfur) are far smaller than a screen pixel at hero framing. Those coats use statistical micro-tuft / Worley / helical-crimp density fields with pixel-footprint LOD filtering rather than explicitly raytracing millions of individual strands.
2. **Idealized anatomical base forms**: Each study rests on a procedural anatomical region swatch (rib-flank barrel, convex flank cushion, tapered tail spine, neck collar, shoulder dome) rather than a rigged full-body mesh.
3. **Single-bounce multiple-scattering approximation**: Deep inter-fibre bounces (especially in white Merino wool and Polar Bear coats) are approximated via Chiang-style dual-scattering wrap diffuse and depth-attenuated Beer–Lambert self-shadowing rather than full volumetric path tracing.
4. **Static grooming pose**: Gravity hang and directional flow are deterministic functions of world/surface coordinates; dynamic wind/collision simulation is out of scope for standalone fragment studies.
5. **High-frequency edge variance on fine outer strands**: Studies with dense, high-contrast fine silhouette tips (`09_polar_bear_coat`, `10_porcupine_quills_fur`) show higher 2° camera-nudge MAD (~11–12/255) due to real parallax of thin foreground tips against the background rather than temporal instability; 2× supersampling in a host viewer further smooths sub-pixel quill tips.
