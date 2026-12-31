# Corrective Joints, Scaled-Bone Spring Guards, Shared-Topology Canvas-Face & GRF-First Locomotion

Production reference for unmapped Humanoid corrective joints, Unity skinning/spring-bone failure modes, height/slider/adult-only softness contracts, shared-topology Canvas-Face + patent-free elastic `FaceTouch`, and Ground Reaction Force (GRF) natural locomotion.

---

## 1. Unmapped Humanoid Sibling Corrective Joints & Limb Hygiene

Augment base Humanoid skeletons with auxiliary deformers without breaking retargeting or adding per-garment JCM bloat:

- **Auxiliary Sibling Deform Bones**: `Deltoid`, `Pec_Corrective`, `Armpit_Front`, `Armpit_Back`, `Scapula_Slide`, `Elbow_Outer`, `Elbow_Inner`, `Wrist_Outer`, `Hip_Front`, `Hip_Outer`, `Glute_Corrective`, `Knee_Front`, `Knee_Back`.
  - **Math**: Drive 1-DoF hinges with **`0.5×` half-angle fans + bisectors**; drive 3-DoF ball joints (shoulders/hips) with **quaternion swing-twist RBF** helpers (zero Euler gimbal flips).
  - **Hierarchy & Budgets**: Parent all helpers as **unmapped Humanoid siblings** (`0` retarget drift), keep `<= 4` bone weights/vert, `LOD0 ~80–96` bones, and prune helpers at `LOD1–2` via `LODSync`. Garments inherit corrective weights automatically via harmonic/barycentric skin transfer.
  - **Execution Order**: `Clip/IK -> Corrective Burst Job -> Adult Springs -> Skinning/Cloth` (keep anatomical corrective bones strictly decoupled from adult soft-tissue springs).
- **2×6 Skirt-Hidden Anime Knee Diagnostic Board**: Render 6 mandatory views (`0° front`, `45° 3/4`, `90° side`, `90° 3/4`, `120° side`, `120° back`) checking `0°` rest invariance, `45°` patella facet + single inner crease, `90°` crisp patella corners + smooth cel terminator, and `120°` flat thigh/calf contact + lateral Poisson flesh bulge.
- **Forearm, Finger & Ankle Audits**:
  - **100% Forearm Twist**: Standard Humanoid avatars default to 50% forearm twist, leaving sleeves/cuffs **`27°` twisted off** — route **100% axial twist** to the forearm and verify in automated clip tests.
  - **Finger Swap & Hinge Ratios**: Explicitly assert `"Little"` and `"Index"` finger bone assignments are never swapped on imported rigs, and enforce anatomical curl coupling `DIP = 0.65–0.75 × PIP`.
  - **Ankle Weight Hygiene**: Keep shin bone weight **`<= 2%` (`0%` target)** below the ankle across bare body, socks, and footwear so shoes never pinch into calves.

---

## 2. Five Critical Unity Skinning & Spring-Bone Traps

Verify glTF/VRM assets ahead of engine import with `python scripts/rig_pipeline.py validate <asset.glb> --check-tangents --check-spring-scale`:

1. **`SkinQuality.Bone4` Forced Across All Quality Tiers**: Unity Low/Medium/High quality presets silently cut skinning to **2 bones**, and Very Low cuts to **1 bone**, causing bodies and garments to bend through each other! Force `SkinQuality.Bone4` on every character `SkinnedMeshRenderer`, and enable `forceMatrixRecalculationPerRender` whenever rendering multiple poses inside one GPU-skinned editor capture frame.
2. **`SkinnedMeshRenderer.BakeMesh(mesh, useScale: true)`**: Omitting `useScale: true` double-applies bone scale when baking posed meshes for collision, hit-testing, or brush calibration. Enforce `useScale: true` via static repo check.
3. **FBX `scale = 100` Spring-Collider Trap**: Imported FBX bones at `scale = 100` turn metre-authored collider offsets and radii into stadium-sized spheres metres away from the body. Convert all authored collider lengths through a `BoneScaleInRig` helper, run identical PlayMode spring tests at bone scale `1` and `100` (`< 0.1°` delta), and catch uncompensated scales statically via `--check-spring-scale`.
4. **UniVRM `FastSpringBone` Empty `center_bone` & Single-Solver Guard**: Assigning `center_bone = parent_bone` cancels all head/chest/hip motion before the spring solver sees it — hair and skirts stop swinging on turns! Leave `center_bone` **empty** (verified statically by `--check-spring-scale` and dynamically by asserting hair swings `>= 10°` on a `50°` head turn), and enforce **one spring solver per modular prefab** so legacy controllers never leak stale poses between fixed steps.
5. **Head-Mesh Skull Collider Fit**: On stylized/anime rigs, the `Head` bone sits near the **jaw**, not the cranium center. Fit skull colliders directly to actual head mesh geometry rather than hardcoded offsets from `Head`.

---

## 3. Height Ranges, Sliders, Analytical Adult-Only Softness & Creator Undo

- **Per-Body Height Ranges & Seated Compensation**: Enforce shared single-source height ranges (e.g., `1.60–1.90 m` male, `1.52–1.80 m` female) across UI, save clamping, movement, and portraits. Compensate seated characters via height-scaled elbow tuck (`ElbowsInPerMetre = 88f`) and lean-back so tall rigs clear tables/waistcoats; **guard against re-applying `localRotation` deltas when `Animator` is culled**.
- **Shape Sliders (`[-1, 1]` + Pairwise Corrections)**: Joints never translate except for Height; `0,0,0` neutral figure plays **bit-for-bit untouched**; slider changes fade cleanly over the final `25 mm` below the neck seam; re-cut garment lines MUST settle using the **exact runtime cloth stiffness** (otherwise cloth sinks into fuller hips after 2 s).
- **Analytical Adult-Only Softness**: Solve one damped spring per soft region **analytically per frame** (framerate-invariant across 30/60/144 fps, `<= 0.01 mm` Python-vs-engine parity, stored as blendshapes applied **after** shape sliders on skin, garments, and hair resting points within `8 mm`).
  - **Hard Policy Gate**: Require explicit **story-file adult age proof** before enabling soft-tissue configs (child NPCs strictly refused!). Ignore teleports and force softness **off** whenever `ReduceMotion` is enabled.
- **Continuous Slider Undo Coalescing (`CreatorHistory`)**: Maintain a bounded undo stack (e.g. `60` entries) coalescing continuous slider drags within **`0.8 s`** into a single undo snapshot.

---

## 4. Shared-Topology Canvas-Face & Patent-Free Elastic `FaceTouch`

- **Single Shared Topology Across Cast**: Keep one fixed vertex/triangle topology, canvas UV contract, and 3-bone neck/head weight layout so every brush, shader, expression, and automated test generalizes automatically.
- **Front-First, Z-Only 3/4 & Side Shaping**: Lock front silhouette killer ratios first (eye-to-eye, eye-to-mouth, eye-to-chin; chin `<= 1.5%`, mouth `<= 4%`), then refine side and 3/4 silhouettes via **depth (Z) adjustments only** so the approved front silhouette never drifts.
- **Convex Lower Face & Extruded 3D Jawline**: Keep lower face convex (sideways-only adjustments preserve side profile) and render the jawline as a **real zero-thickness 3D extruded edge curve** (`>= 22 mm` minimum bend radius, handing off cleanly to the skin outline so only one draws at a time).
- **Blinks & Expressions**: Author a dedicated **`blinkMid`** half-closed shape driven at **$4b(1-b)$** (linear interpolation clips eyeballs!), overlap shut lids by `0.06 mm`, and combine blinks/winks/expressions via **`max`**, never additive sums.
- **HLSL Tessellation Hull & MSAA Traps**:
  - **NO early `return`** inside an HLSL `[patchconstantfunc]` hull edge function — D3D compilers mis-evaluate shared edge corners asymmetrically, creating hairline skin gaps visible on dark complexions! Always render face checks against **2 contrasting background colors**.
  - Use **`centroid`** interpolation under MSAA and compute `ddx`/`ddy` from an un-warped plain UV copy to prevent stray outline pixels.
- **Real-Millimetre `BrushCalibration`**: Compensate local UV-to-mesh stretch (`1.0` radius = `333.3 mm`) so brush strokes stay round in real millimetres even across `6:1` squashed jaw UVs.
- **Patent-Free Elastic `FaceTouch`**:
  - **Explicit Patent Ban**: NEVER ship Regularized Kelvinlets (**`US10586401B2`**) or runtime XPBD (**`US11270041B2`**) in shipping game code.
  - Use a clean-room pre-factored sparse Cholesky/sheet solver emitting a GPU vertex displacement texture that deforms **skin, lashes, mouth lining (only `0.04 mm` behind closed lips!), and jawline together**.
  - On contact slip overflow, step pull back by 1 slip increment instead of zeroing lateral pull. Verify jawline parity against the **exact barycentric skin point (`<= 0.01 mm`)** (not nearest corner), and project synthetic test touch drags onto the **curved skin surface** (never straight floating air chords).

---

## 5. GRF-First Natural Locomotion & Ground Contact

- **Ground Reaction Force (GRF) Authoring Order**: Generate locomotion from **footsteps -> CoP/CoM ground reaction forces -> body trajectory -> IK legs**, never sine-wave joint curves that drag feet.
- **Dedicated `walkrun` Transition Clip**: Blending finished walk and jog loops jolts hips and slides feet. Author an explicit `walkrun` transition clip from the GRF plan with join frames matching **`<= 1 mm` and `<= 0.5°`**, verified **halfway between frames** as well as on integer frames.
- **Whole-Sole Refitting (`sole_fit`)**: Refit every shared clip to each character's actual shoe/sole height (never ankle height alone) and recompute no-slide playback speed so heels never sink `~27 mm` underground.
- **Visual-Terrain `FootPlanter` (`DrawnGround`)**: Sample actual rendered terrain height (`DrawnGround`, not coarse flat colliders) and schedule `FootPlanter` at execution order **`Cloth - 100`** (strictly before cloth and hair solvers run).
- **Zero-Shared-Code Movement Verifier (`scripts/locomotion_oracle.py`)**: Validate every clip and walk-to-run transition with an independent checker sharing zero code with the generator (`python scripts/locomotion_oracle.py audit-clip <clip.json> --max-slide-cm 1.0 --max-sink-mm 2.0 --max-float-mm 2.0` and `python scripts/locomotion_oracle.py audit-transition <src.json> <dst.json> --max-pos-mm 1.0 --max-rot-deg 0.5`):
  - Planted foot slide **`<= 1 cm`**; vertical sink/float **`<= 2 mm`**.
  - Knee bend-speed deltas within **Fukuchi 2017 (`CC-BY-4.0`) + 25%** (`<= 6.7°` walk, `<= 6.5°` jog, `<= 12.6°` stairs).
  - GRF never pulls on the floor and stays inside the support sole; integer and half-frame join parity `<= 1 mm` / `<= 0.5°`; **planted-fault negative controls MUST fail**.
