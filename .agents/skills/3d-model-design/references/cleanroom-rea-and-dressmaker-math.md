# Clean-Room Reverse-Engineering Architecture (REA) & Parametric Dressmaker Math

High-signal reference for clean-room architectural study, parametric garment sizing without live collision explosions, dual-UV textile separation, TBDR-safe sheer OIT rendering, rigid hardware anti-warp, ergonomic atelier camera/input systems, atomic modular wardrobe swaps, and 3D liquid-glass lip optics.

---

## 1. Two-Lane Clean-Room REA Protocol & Strict IP Firewall

When studying reference mechanics or competitor runtime capabilities, separate static metadata inspection from serialized asset inventory and enforce a hard IP firewall:

1. **Lane 1 — Static CIL Metadata (`rea@7.2.0`, Zero Decompiler)**:
   - Run `rea-dotnet-static` metadata/CIL inspection (`rea inspect-managed-artifact`, `rea inspect-managed-members`, `rea inventory-managed-features`) with `--detail summary` across assemblies, then `--max-metadata-representation-bytes 536870912 --detail complete` on the primary assembly to map types, call edges, field accesses, and behavioral state machines without decompiling source code.
2. **Lane 2 — Segfault-Isolated Serialized Asset Inventory (`UnityPy`)**:
   - Never parse dozens of `.assets`/`.bundle`/level files inside one long-lived Python process: a damaged or complex serialized bundle can segfault the entire run.
   - Spawn **one fresh worker subprocess per file (`timeout=1200`)** from a thin parent coordinator emitting clean CSV/JSON inventories (object counts, shaders, meshes, materials, clips, scenes).
3. **Strict IP Firewall & Website ToS Guard**:
   - Keep raw `_evidence/` strictly outside target game repositories (`0` references in git).
   - Clean-room specifications contain **only** mathematical equations, behavioral state machines, performance budgets, and original engine mappings (`0` copied source, IL, HLSL, JSON, or asset bytes).
   - Always check website Terms of Service before running automated scraping: where bots/scripts are prohibited, hard-block scraping and generate clean-room **3-Angle (`Front / 3/4 / Side`) × 3-Modality (`3D Clay` + `Line Art` + `Metric Depth`)** reference sheets directly on your canonical Blender 5.3 mannequin at `$0`.

---

## 2. Homeomorphic Hermite FFD Sizing & `UpdateMode.Pause` (`0.00 ms/frame`)

For interactive body-size / dress-form tailoring (bust, waist, hips), avoid brittle runtime cloth collision solvers:

- Pre-author pleats, ruffles, and darts directly into panel meshes plus baked normal and AO maps.
- Evaluate **one shared 3D Tricubic Catmull-Rom / Hermite FFD lattice** $H(p_{-1}, p_0, p_1, p_2; t)$ ($C^1$-continuous, $\det J_F > 0$) identically across anatomical vertical slices (`y=4` bust, `y=3` waist, `y=0..2` hips) on **both** the base body and every mounted garment panel. Because the diffeomorphism is strictly homeomorphic ($\det J_F > 0$), inner/outer layer ordering stays preserved with zero runtime collision solver.
- Immediately switch settled deformable meshes to **`UpdateMode.Pause` (`0.00 ms/frame`)** until the user adjusts a sizing control again.

---

## 3. Analytic Dual-Capsule `ArmMask`

Prevent torso bust expansion from inflating or warping sleeves by isolating arm vertices with a tapered dual-capsule weight field (suitable for Burst `IJobParallelFor`, batch size 64):

$$
w_{\text{arm}} = 1 - \operatorname{sat}\!\left(\frac{r - r_{\text{in}}(s)}{r_{\text{out}}(s) - r_{\text{in}}(s)}\right)^{\text{bias}}
$$

- Inside the inner arm capsule $r \le r_{\text{in}}(s)$, sleeve distortion remains strictly `0%`.
- Translate shoulder/arm regions rigidly in X to track bust width without shearing sleeves:

$$
\Delta x = \operatorname{sign}(v_x)\cdot \operatorname{lerp}(x_{\min}, x_{\max}, t_{\text{bust}})\cdot w_{\text{arm}}
$$

---

## 4. Dual-UV Separation (`UV0` Structure vs `UV1` Textile)

- **`UV0` (Immutable Structural Panel UV)**: Stores baked fold normals, fold AO, exact-area 3D-to-2D unfolded pattern geometry, `20 mm` mitered seam allowance, and `±22.5°` octant grain-alignment scoring. Never mutate `UV0` during fabric swaps or recutting.
- **`UV1` (Textile Print & Weave Projection)**: Stores bolt-projected fabric prints, stripes, and anisotropic weave rotation so recutting or rotating fabric grain never corrupts baked structural fold normals or seam allowances.

---

## 5. Four-Tier Sheer Fabric OIT & TBDR Fallback Matrix

| Tier | Target Hardware | Sheer / Lace / Organza Transparency Strategy | Extra RT / VRAM Overhead |
|---|---|---|---|
| **Tier 0** | Desktop RTX / High-end GPU | 6-moment half-float Trigonometric MOIT (`RenderGraph`) | 6-moment buffers |
| **Tier 1** | Mid-tier Desktop / Apple Silicon | 4-moment half-float MOIT | 4-moment buffers |
| **Tier 2** | Mobile High (iOS Metal) | Single-pass WBOIT (`RGBA16F` accum + `R8` revealage) | 2 compact RTs |
| **Tier 3** | Low-tier Mobile TBDR (Android) | **2-pass back-then-front sorted alpha** | **`0` extra RTs / `0 MiB` VRAM** |

- **Sheer Culling Invariant**: Never cull body skin behind sheer lace, mesh, or organza panels — strictly exclude any garment flagged `IsSheer` from `BodyZoneMask` skin culling!
- **Colorblind-Safe Semantic Overlays**: Pair semantic `RenderingLayerMask` borders (`GrainAligned`, `GrainUnaligned`, `CutOutline`, `Highlight`) with diagonal hatch fills (`CrossedOut`) rather than hue-only coding; under `ReduceMotion`, replace pulsing borders with static high-contrast strokes.

---

## 6. Single-Anchor Rigid Hardware Anti-Warp

Rigid buttons, brooches, clasps, belt buckles, and bells distort visibly if vertices inherit smoothly interpolated bust/waist skin weights or non-isometric morphs:

- Bind **100% of vertices** on every rigid hardware piece to the **single center anchor triangle's `BoneWeight`s** and orthonormal triangle frame (`scripts/modular_garment_worker.py` enforces **`<= 0.5%` edge stretch** and **`<= 0.2°` dihedral distortion**).
- Batch repeated point hardware (studs, buttons, pearls) through instanced rendering (`Graphics.RenderMeshInstanced`, up to `1023` instances/call).
- For conformal path trims (piping, lace ribbons), store `(panelIdx, triIdx, u, v, w)` per vertex with `+3.2 mm` normal offset, Gaussian twist smoothing (`TWIST_STIFFNESS = 0.5`), 2 mm UV march + raymarch fallback, and 12-step silhouette walkback.

---

## 7. Ramanujan Ellipse Measuring Tape, `PointerOwner` Mutex & Atelier Ergonomics

- **Ramanujan Ellipse Perimeter (`< 0.04%` error, `< 10 ns`)**: From 2 orthogonal BoxCasts + 2 Raycasts measuring semi-axes $(a, b)$ in metres, compute centimetre circumference directly:

$$
C = 100\pi\left[3(a + b) - \sqrt{(3a + b)(a + 3b)}\right]
$$

- **Exclusive Single-Frame `PointerOwner` Mutex**: Enforce strict ownership priority `None < UI < Accessory < Panel < Mannequin < Pan` so dragging a trim or UI slider never simultaneously spins the turntable.
- **Framerate-Independent Turntable Inertia**: $\omega' = \operatorname{lerp}(\omega, 0, 1 - 0.005^{\Delta t})$ with portrait telephoto FOV `25° -> 7°` macro loupe (`pitch ±88°`).
- **Camera-Stack Sidebar `Rect` Propagation**: When reserving screen width for a sidebar panel, propagate the adjusted viewport `Rect` (combined with `Screen.safeArea` and `>= 44 pt / 48 dp` touch targets) to **every camera in `cameraStack`** so outline and OIT overlays stay pixel-locked.
- **Dependency-Safe Seam Ripper & Anti-Arbitrage**: Refuse unsewing a seam while dependent trims remain attached (flash blocking trims instead). Cap garment upcycle/salvage refund at **`<= 70%` of `actual_paid_mats`** to eliminate craft-refund economy arbitrage. Keep parametric garment recipes compact (`~2 KiB` typical, `<= 4.7 KiB` max; store thumbnails as out-of-band PNGs, zero Base64 in saves).

---

## 8. `IModularWardrobeRig` Five-Step Atomic Same-Frame Handoff

Execute modular outfit swaps in one atomic same-frame sequence so skin never flashes through garments or pops for 1 frame:

1. **`BodySkinCuller.ApplyMask(opaqueCoveredMask)`** — apply bitmask for **opaque** garments only (`IsSheer` excluded).
2. **`RebindOutfit`** — force `SkinQuality.Bone4` on every skinned part and merge static/same-material sub-parts into `<= 2–3` `SkinnedMeshRenderer`s per outfit.
3. **`CharacterFigure.Reapply()` + `BodySoftness.SyncSkins()`** — reapply body slider morphs and soft-tissue blendshapes on the exact same frame (`0`-frame pop).
4. **`FastSpringBone.ResetDynamics()`** — clear spring velocity history so teleported hems/hair never snap or invert.
5. **`UpdateSoleHeight()`** — update whole-sole ground elevation offset for shoes/heels before the first grounded movement frame.

---

## 9. 3D Liquid-Glass Lip Optics (Full-3D Spec)

Deliver wet-gloss and matte-lipstick fidelity across all skin tones without flat 2D sprite overlays:

- **Dual Normals**: Evaluate diffuse lip shading with the micro-creased `normalWS`, and evaluate specular gloss reflections with a smooth macro **`glossNormalWS`** so fine lip creases never shatter specular highlights into noisy speckles.
- **Karis 3:1 Strip-Softbox Analytic Specular Ribbon (`~18 ALU`, `0 MB` VRAM)**: Compute an analytic horizontal ribbon highlight starting **`0.8 mm`** outside the mouth seam and reaching full intensity at **`4.0 mm`** (prevents false tooth-like white specks directly on the mouth crease).
- **Beer-Lambert Wet Darkening**: Deepen under-coat pigment absorption along the optical thickness of the gloss layer.
- **Melanin-Safe Lip Light Recoloring**: Detect drawn highlight regions on bare lips and recolor them to incident lamp tint under opaque lipstick (preventing salmon/brown chalk stripes on deep complexions), capping opaque lipstick highlight blend at **`<= 50%`** (`25%` on dark drawn lips, `100%` under clear gloss).
