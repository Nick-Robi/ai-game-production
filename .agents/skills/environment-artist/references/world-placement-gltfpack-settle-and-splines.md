# World Placement, `gltfpack` 14-Bit Settle Solver & Spline Track Hygiene

Empirical environment-assembly, architecture quantization, grounding, winding, and spline-track invariants for multi-building 3D worlds.

## 1. Single-Source Placement Crosswalk & `SURVEY_HOLD`

- **Single Canonical Placement Manifest**: Maintain one versioned placement JSON (`{id, x, z, yaw, doorX, doorZ, floor, road}`) as the sole authority for 2D illustrated maps, 3D terrain cutters/walls, route graphs, runtime spawners, and recovery audits.
- **Strict Drift & Crosswalk Tolerances**:
  - Reject duplicate IDs across placement tables and fail CI on any undeclared landmark drift `>= 0.1 m`.
  - Enforce plot placement tolerances: position `<= 0.001 m`, yaw `<= 0.01°`, lossy scale drift `< 0.001` (uniform `1,1,1`), and map-vs-3D wall parity `hausdorff_distance(3D_walls, 2D_map_walls) < 0.025 m`.
  - **Survey-Hold Gate**: Refuse automated stand-in mesh replacement with `SURVEY_HOLD` whenever `slot.HasIssues == true`.

## 2. Foundations, Road Grading, Walls, Kerbs, Props & Waterwheels

- **High-Dry Cuts, Freeboard & Alley Clearances**:
  - Cut **only high dry terrain** inside open-floor building slabs, extrude foundation skirts `0.38 m` below the lowest perimeter ground sample, and use matching **triangulated floor colliders** for non-rectangular footprints (4-corner checks miss concave interior gaps).
  - Enforce **`+0.05 m` minimum waterline freeboard** at waterfront thresholds, **`< 0.10 m`** max-minus-min floor ground levelness across every building footprint, and **touching OR `>= 1.98 m` clear alley gap** between every pair of buildings.
- **Monotonic Road Grading & Cross-Join Tangents**:
  - Smoothly blend `8 m` of adjoining public roads onto terrain (`<= 0.08 m` junction deviation) using a monotonic forward/backward `max_accumulate` grade envelope (`forward = max_accumulate(levels + rise) - rise`; `backward` symmetric).
  - Match tangents across shared stops (e.g. Chaikin corner-cutting rounds) and validate bend angles **across** road joins, not merely inside individual polylines.
- **Live-Stamped Wall Footings & Plinth-Subtracted Kerbs**:
  - Sample the **live stamped terrain `heights` grid** (never stale survey elevation deltas!) for surface-following walls and fences. Mirror the opposite end's slope (`EndRise`) whenever an endpoint crosses an unstamped tile seam.
  - Bury wall footings `-0.32 m` and fence posts `-0.22 m` below ground, verifying all 4 bottom corners of every wall block sit strictly below ground (`exposed < 0`).
  - Subtract `union(building_plinths).buffer(kerb_width + 0.12 m)` from kerb curves before extrusion and assert zero triangle intersection between raised kerbs and plinth footprints.
- **Real-Door Prop Checks, Sloped Footings, Mesh Bounds & Vistas**:
  - Measure trade/exterior prop proximity `< 5.0 m` from the **finished building's real door** against real `MeshCollider` geometry (not simplified boxes) plus a `4.0 m` street line-of-sight raycast at `y = 0.4 m`.
  - Seat sloped street props from measured foot-contact points with `<= 5 cm` leveling plinths (`<= 3 cm` max foot air gap).
  - Always call `mesh.RecalculateBounds()` after `SetVertexBufferData` (otherwise empty bounds at `(0,0,0)` frustum-cull town ground), and never call `SetActive(true)` inside `OnDestroy()`.
  - Protect scenic sightlines as 2D wedge exclusion polygons, round maximum tree crown scale **downward** against all placed crowns and live walls, and test all legacy tree marks uniformly against roads/doors/rails.
- **Waterwheel 72-Angle Clearance**: Anchor river wheels over live water (`Depth > Draft`, `Draft = 0.18 * diameter`, `hub.y = surface.Height + radius - Draft`) and sweep **72 angles (`0..355°` step `5°`)** verifying `>= 1.0 m` minimum river-bed clearance, `±0.04 m` immersion tolerance, static bearing, and downstream lower-stroke direction.

## 3. `gltfpack` 14-Bit Quantization Settle, Grounding & Support-Chain LODs

- **Why 14-Bit Quantization Breaks Unsettled Kits**: `gltfpack` snaps mesh vertices to a **14-bit grid (`16,383` steps along longest extent)**. Solids closer than `< 1.6 mm` weld into non-manifold 4-face edges, and `gap = 0` touch-only contacts crack open after quantization.
- **Settle Solver Constants & Convergence**:
  - Enforce `WELD = 1.7 mm` (`0.0017 m`), `NEAR = 3.2 mm` (`0.0032 m`), `GAP = 4.6 mm` (`0.0046 m`), `DRIFT = 60 mm` (`0.06 m`), and `NOISE = 1e-13` using the dominant projection axis for exact coplanarity tests.
  - Converge multi-face roofs iteratively over **12 substeps** per normal direction (capped at `4 * GAP`), escape `> 3`-bounce oscillation via local 3D pocket search, emit quad strips (never sliver n-gons) on `paired_skin` caps, and **fail loudly with offending AABBs** if clashes persist or drift exceeds `60 mm`.
  - Verify statically via `scripts/asset_kit_retarget.py:check_gltfpack_quantization_weld()` (or `inspect_3d_asset(..., check_quantization_weld=True)`).
- **Two-Stage Prop Grounding & Recursive Child-Node Colliders**:
  - Stage 1 (`heaps` + `fall`): group loose movable props surviving a `GRIP = 0.4 mm` lift test, raycast downward/upward (`PITCH = 5 cm`), and drop each heap by `gap + SINK (1.2 mm)` to embed firmly.
  - Stage 2 (`fasten` + `wrap`): close ungrounded support gaps within `STRETCH = 32 mm` by `gap + BITE (3 mm)` (bounded iterations) and expand `COL_` boxes in each collider's **local yaw frame** (`ROOM = 12 mm`) around stacked props.
  - **Recursive Child-Node `MeshCollider`**: Quantized glTF relocates mesh transforms onto child nodes beneath named parents (`FLOOR_`, `COL_`). Always traverse recursively and attach `MeshCollider` to the transformed mesh child.
- **Support-Chain LOD Pinning & `1024 px` Ortho Parity**:
  - During greedy LOD reduction, if simplifying any part breaks support connectivity, pin the **entire support chain down to ground** (`DATUM = 4 mm`, or `lowest + DATUM` below `-BEDDING = -5 cm`) plus all walkable `FLOOR_` treads (`<= 4 mm` delta).
  - Evaluate orthographic architectural elevation parity at **`1024 px`** (`512 px` downsampling shifts thin roof edges by 1 texel) and fail closed whenever an orbit landmark verification ray misses.

## 4. Splines, Tunnels, Doubled-Graph Winding & Drift-Free Kinematics

- **Pre-Subdivided Spline Fitting (`spread()`)**: Drop near-duplicate waypoints (`<= 0.1 m`) and **subdivide spans to `<= 5.0 m` BEFORE fitting `CubicSpline`** (eliminates `20 m` lateral / `10 m` vertical spline overshoot on curve-to-straight joins), then arc-length sample at `0.25 m` (`<= 0.25 m` max route deviation). Project parallel sidings onto the main line to inherit elevation `y`.
- **Bridge Ballast & Tunnel Threshold Sealing**:
  - Lay full-width ballast across bridge decks and tunnel bores so sleepers never float above lowered decks.
  - Hold tunnel mortar floors flat at portal height for `4.0 m`, then smoothstep onto track grade over `6.0 m` (`threshold()`, `<= 0.02 m` slit-free).
  - Overlap tunnel walls **`LAP = 0.25 m`** inside portal linings (verified in `[0.20, 0.40] m`) capped by a `0.3 m` collar rib.
- **Doubled-Graph `outward()` Winding Verification & Repair**:
  - Weld vertices at `1e-5 m` and construct the **`2*n` doubled face-adjacency orientation graph** (`n` original + `n` flipped face nodes) to verify unified shell orientation without double-sided DCC masking.
  - Reject non-orientable or mixed-winding shells, flip negative-volume closed shells outward (and open shells to majority face area), and invert vertex normals + `tangent.w` together.
  - Audit statically via `scripts/asset_kit_retarget.py:check_shell_winding_consistency()` (or `inspect_3d_asset(..., check_winding=True)`).
- **GPU Cubic Hermite Track Bending & Conservative Bounds**: Bend instanced track segments in the vertex shader via per-instance `MaterialPropertyBlock` start/end tangents (`positionOS`, `normalOS`, `tangentOS` in place) and expand conservative 8-corner bounds by `Sag` so bent pieces never frustum-cull.
- **Drift-Free Mechanical Kinematics**: Pre-bake a **96-step lookup table** of rod/linkage poses relative to fixed rest anchors and evaluate purely from `Repeat(distance / radius * Rad2Deg, 360)` rather than incremental frame-by-frame transform accumulation (eliminates cumulative wheel/rod drift).
