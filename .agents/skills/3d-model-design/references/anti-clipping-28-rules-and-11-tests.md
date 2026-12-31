# Anti-Clipping 28 Rules, `O(N+M)` Boundary Envelope, 11 Cloth Tests & Cubic Bézier Hair

Production contract for eliminating garment poke-through, seam flashing, stiff skirts, spring-bone explosions, and hair-vs-outfit combinatorial test blowup across arbitrary wardrobes and hairstyles.

---

## 1. `O(N+M)` Shared Body Boundary Envelope

Never test $N \times M$ outfit-by-hair pairs combinatorially:

- Define **one shared body boundary envelope** positioned **`0.5 mm` outside standard garments** and skinned identically to the body.
- **Invariant**: Every standard garment stays strictly **inside** the envelope; every hairstyle stays strictly **`>= 0.5 mm` outside** the envelope (`>= 2.0 mm` at rest, `>= 1.0 mm` in motion).
- Only oversized outerwear (capes, heavy fur collars, thick scarves) ships an expanded custom envelope. Swinging ribbons/tassels stay outside the static envelope and are tested directly against adjacent layers.

---

## 2. The 28 Anti-Clipping Rules

1. **Freeze Joint Positions First**: Lock skeleton pivot positions before fitting or cutting any garment.
2. **Shared Body Weight Field**: Garments inherit normalized deform weights from the body's shared weight field (max `<= 4` influences/vert with fade-out before bone swaps to eliminate weight spikes).
3. **Ribs Stay With Chest**: Upper-rib cloth regions bind cleanly to chest bones rather than drifting onto arms.
4. **Torso-Locked Structured Bodices**: Corsets and waistcoats stay locked to torso bones while sleeves slide cleanly; lower the **coat armpit** below the body armpit so arm-blend spreads across the side panel and sleeve underside.
5. **Shared Hip & Shoulder Guide Lines**: Route skirts along 12 shared hip guide lines and capes along 12 shared shoulder guide lines.
6. **Strict Layer Ordering (`>= 3 mm` Gaps)**: Enforce strict stacking order **`socks/shorts -> shirt/dress -> skirt -> vest -> belt -> cape`** with explicit clearance tiers (e.g. `5.2 / 6.6 / 7.6 / 3.2 mm`); **outer layers push inner layers only**, never the reverse.
7. **Inward Hidden-Skin Offset**: Pull hidden bare skin inward `<= 6 mm` under fitted garments while leaving the final `8 mm` before garment openings untouched.
8. **Lapped Side-by-Side Seams**: Overlap lapped seams **`3 mm` under** and **`> 1 mm` lower** projecting straight out with identical weights to the cover (level side-by-side edges zigzag and flash in motion).
9. **Exact-Vertex Butt Seams**: Edge-to-edge seams (cuff-to-sleeve) MUST share **exact vertex positions** — even a `0.3 mm` gap flashes bright under directional lighting.
10. **Cover Copy & Feather**: Covered regions copy the cover layer's motion with a **`30 mm` edge feather**.
11. **Whole-Piece Normal for Pleats**: Resolve pleated garment cover distance using the **whole-piece macro normal**, never noisy per-pleat face normals.
12. **Max Edge Length & Curve Bisection**: Cap cloth edge length at **`<= 34 mm`**; after sweeping all clips, bisect any edge straying **`> 1 mm`** from the smooth curve.
13. **Real-Thickness Backface Culling**: Cull backfaces on double-walled/real-thickness garments so inner lining cannot bleed through; keep genuine single-sheet ribbons double-sided.
14. **Single-Anchor Small Rigid Assemblies**: Hang touching small hardware (bell + rim + jump-ring; tassel cap + knot) from **one shared anchor point** (`0` relative drift) and seat buttons/brooches on identically weighted flat patches sunk slightly into fabric.
15. **Spring Weight by Distance From BODY (Never Outer Surface)**: Compute hanging/spring weights strictly from distance to the **BODY**, never distance to an outer skirt shell — otherwise skirt linings lag behind on thighs and spike through the outer fabric.
16. **Solid Hoop Belts**: Model belts as closed solid hoops with uniform stiffness so buckles never pinch into the waist.
17. **Generous Opening Margins & Zero Swinging-Layer Culling**: Retain bare skin **`>= 35 mm`** inside garment openings (`14 cm` inside wide sleeves; `10 cm` around wrists and neck base), and **never count swinging layers (skirts, capes, loose cuffs) as valid skin-culling cover**.
18. **Fix Geometry Notches & Slivers in Mesh**: Eliminate mirrored-tangent notches and paper-thin sliver speckles in topology, never via shader hacks.
19. **Inside-Out Solve Order**: Always step secondary chains strictly inside-out: **`skirt -> tassels -> arms -> cape`**.
20. **Animator `0.1 s` Look-Ahead (`MotionAhead`) + Transition Frame-0 Guard**: Query the Animator `0.1 s` ahead instead of extrapolating velocity (velocity extrapolation overshoots arms by `35–52 mm`). **Transition Frame-0 Guard**: On frame 0 of an Animator transition, engines often report transitioning before naming next-state clips — weighting next clips to `0` drops predicted hips `~0.5 m` and causes skirts to billow upward at every start/stop. Keep **100% weight on the current clip** until next clip names appear.
21. **Capped Fallback Pose Guess**: Cap fallback joint extrapolation at `<= 25°/joint`; points immediately beside hinge joints never demand radial lifts, and minor grazing touches only push clear.
22. **Calm-Cloth Search Stability**: Always include the **current angle** in coarse cloth search candidates, and lift chest spots only on lines carrying **`> 30%` chest weight** (stops capes hopping during quiet idle).
23. **Body-Local Frame & Acceleration-Only Response**: Solve cloth in body-local coordinates reacting to **acceleration, never steady velocity** (prevents false headwind streaming skirts behind steady jogs).
24. **Lively Skirt Back-Line Budget & Vertical-Only Air Lag**: Author real pleat depth and measure **skirt back lines alone** (`>= 45 mm` walk swing, `>= 100 mm` jog swing — whole-hem averages mask board-stiff backs). Apply air-lift lag strictly on the **vertical axis** (horizontal lag causes start/stop jerk) and damp harder during the first `1.0 s` after spawn.
25. **Lowered-Waistband Corner Guard**: Under narrow waists, demanding full `10 mm` clearance immediately beneath the belt flips a single vertical line past `100°`. Ask only **`+3 mm`** beyond what a `12°` lift wins, and cap adjacent neighbor slope difference at **`<= 25°`**.
26. **Quarter-Turn Centrifugal Ramp**: Gate centrifugal skirt flare by **cumulative angle turned** — near `0` at `90°`, ramping smoothly to full around `180°`, resetting to `0` on turn reversal, lag `<= 9°`, and unchanged below `115°/s` angular velocity (stops skirts flying up on bench-exit quarter turns).
27. **Neck Twist Isolation**: Assign **`100% Head`** weight to face, jaw, ears, and chin; isolate neck twist strictly between jawline and collar (`3 cm` blend into `Chest` below collar, guarding adjacent seam vertices against tearing gaps).
28. **Head/Jaw Hair Resting Points (`125` Points)**: Include **`125` head/cheek/jaw resting points** in the hair ride table (inheriting exact body-slider and soft-tissue displacements within `8 mm`) so full-chest slider presets never deflect front hair locks into the jaw.

---

## 3. Eleven Mandatory Cloth Verification Tests (With Planted-Fault Negative Controls)

Run all 11 tests across **12 synthetic motions** (`idle`, `walk`, `run`, `sit`, `stairs`, `squat`, `arms up`, `reach`, `bend`, `twist`, `spin`, `hop`) plus **every real gameplay clip**:

| # | Gate | Method & Pass Threshold | Mandatory Planted-Fault Control |
|---|---|---|---|
| **1** | **Player's-View Poke** | 24-direction backface-aware ray/render audit; max exposed inner patch `<= 25 mm²`, reported per piece | Planted `8 mm` inward poke MUST fail |
| **2** | **No Culling Holes** | 312-ray + 5-sub-edge diff comparing with vs without culled body zones (`0` exposed holes) | Removing an exposed torso triangle MUST fail |
| **3** | **Exact Edge×Tri Crossings** | Spatial hashed-grid edge×triangle intersection check (`0` non-adjacent crossings; reject `0`-vertex meshes first!) | Planted penetrating tri MUST fail |
| **4** | **Boundary Envelope** | Clothes strictly inside `0.5 mm` envelope; hair strictly `>= 0.5 mm` outside | Shifting a hair lock `2 mm` inside MUST fail |
| **5** | **Thin Seam Slits** | Lower-layer exposure through `<= 3 px` gaps averages `< 5 mm²` per view | Opening a `0.5 mm` butt seam MUST fail |
| **6** | **Slider Corners** | Test all min/max and pairwise body-slider corners (`<= 0.1 mm` parity vs offline bake; pleat inner hem `<= 0.3 mm`) | Removing pairwise correction MUST fail |
| **7** | **Arms vs Clothes** | Exact arm/sleeve/hand clearance against skirt/trousers across reach/swing | Planted `30 mm` inward arm push MUST fail |
| **8** | **World-Origin Invariance** | Identical clip at `(0,0,0)` vs `+30 m` world offset differs by `<= 0.05 mm` | World-space velocity leak MUST fail |
| **9** | **Steady Travel vs In-Place** | Translating vs in-place clip (ALWAYS test walk — stiff pieces hide faults in jog!); `<= 7.6°` walk / `<= 13.5°` jog | Enabling steady-velocity drag MUST fail |
| **10** | **No Twitching / Shake** | 60 fps acceleration delta `<= 5 mm` above body demand, including sudden start/stop look-ahead | Disabling Frame-0 guard MUST fail |
| **11** | **Calm Loops** | Double-length idle/sit/talk loops; `<= 4 mm` sudden **cloth-point** jump (measure cloth points, never distant joint origins) | Seamed loop jump MUST fail |

---

## 4. Four-Step Cubic Bézier Crescent Hair & Error-Bounded LODs

Author stylized game hair in 4 deterministic steps (empirically achieves **`-64%` triangles** in a single pass, e.g. `18,295 -> 6,542` tris, while eliminating boxy "udon noodle" bulk):

1. **Clump Curves**: Define ~20 primary hair clumps as independent 4-point cubic Bézier curves (~58 segments on master).
2. **Bishop-Frame Crescent Cross-Section**: Sweep a thin crescent profile along twist-free Bishop frames (convex front face, flat inner face).
3. **Single-Vertex Monotonic Taper**: Taper every lock monotonically to strictly **`tip_vertex_count == 1`** (eliminates blunt square tips and micro-sliver aliasing).
4. **Motion Clearance**: Verify `0` face/jaw clips across combined per-hairstyle max `(yaw, pitch, roll)` head turns (`~20°/9°/5°`) and walk clips.

**Error-Bounded Hair LODs & Linear Texture Naming Guard**:
- Size hair LODs by **geometric error limits, never arbitrary triangle targets**: 99.9% surface distance **`0.15 / 0.4 / 3.3 mm`**, max motion delta **`0.2 / 0.7 / 5.0 mm`**, silhouette parity **`<= 1 px` (99.8%)**, `0` penetrations.
- Switch LODs by screen-space **sharpness (`0.42` and `3.47 mm/px`)**, never raw camera distance. Transfer LOD bone weights from the **same parametric position on the same lock** (never nearest-neighbor across adjacent locks!).
- **Texture Naming Guard**: Name non-standard linear hair data maps **without `"albedo"` or `"normal"` substrings** (e.g. `strand_tone`, `strand_relief`) so generic engine `AssetPostprocessor` rules never overwrite linear/trilinear flags into sRGB, and disable low-quality mip-halving where it destroys thin strands.

---

## 5. Bare-Body Normal Transfer & Per-Vertex Outline Push

- **High-Res -> Low-Poly Bare-Body Normal Transfer**: Average vertex normals onto the low-poly body from the approved high-res sculpt (keeping **`p75 < 9°`** neighbor turn) so coarse limb triangles never create stepped cel-shading bands across knees and forearms.
- **Per-Vertex Outline Push**: Store variable outline extrusion per vertex — **`1.2 mm`** on hands and torso detail vs **`25 mm`** on limbs (uniform small steps break into loose dashes on knees; uniform large steps wipe thumb and palm creases).
- Enforce finite unit-length glTF `TANGENT` vectors (`|len - 1.0| <= 0.02`, `w in {-1, +1}`) on every exported mesh via `python scripts/rig_pipeline.py validate <asset.glb> --check-tangents`.
