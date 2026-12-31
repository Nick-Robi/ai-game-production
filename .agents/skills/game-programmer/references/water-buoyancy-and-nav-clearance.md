# Synchronized Water, Implicit Buoyancy, Terrain Seams & Swept-Capsule Navigation

Empirical runtime simulation, terrain-water topology, camera-boom clearance, and navigation invariants for 3D worlds with shorelines, craft, wading/swimming, and tight architectural clearances.

## 1. CPU/GPU Vertex Wave Sync & Wave-Lifted Bed Invariant

- **Exact Vertex Wave Mirroring**: Evaluate the identical multi-swell displacement function (`lift = gain * gain * (Wave(swell) + Wave(crosswind))`) at water mesh vertices on GPU and barycentrically across each water triangle on CPU so hull buoyancy and wading queries match rendered waves even across `25 m` ocean triangles.
- **Time-Invariant Physical Bed**: Add wave `lift` to **both** sampled `Height` and `Depth` (`depth = Max(0, bedDepth + lift)`) so the physical bed elevation `Height - Depth` remains strictly invariant across wave crests and troughs.
- **Zero Dry-Seam Transport**: Scale inland current speed by submerged channel width and shore distance, and force `lift = 0; velocity = 0;` whenever `bedDepth <= 0` so dry shoreline vertices never drift or propel grounded props.
- **Dual-Phase Flow & Optical Absorption**: Advect surface normals across two `0.5`-shifted phases (`frac(t)`, `frac(t + 0.5)`) with `+0.37` UV decorrelation and triangle weight `abs(2 * phase - 1)` to eliminate UV stretching. Compute optical path length via `path = depth * rsqrt(0.44 + 0.56 * NdotV^2)` and dampen near-bank refraction against the sampled riverbed to avoid artificial shore-edge color stripes.

## 2. Terrain-Water Seam Welding & URP Underwater Ordering

- **Border-Only Vertex Welding**: Weld exact XZ coordinates strictly on **tile border vertices** (`local.x == 0 || local.z == 0 || local.x == tileSpan || local.z == tileSpan`). Never snap/truncate interior vertices onto a coarse grid after bank smoothing (collapses wet triangles and tears shorelines).
- **Smoothing Cap & Coast Pinning**: Cap bank-smoothing displacement to **`0.45 m`** (preserving a `0.05 m` margin inside a `0.5 m` grid) applied identically to both wet and dry copies. Pin `0 m` wet coast survey edges before applying dry relief so bilinear dry slopes cannot pull coast seams below water level.
- **Deferred `UploadMeshData` & Neighbor Sync**: Call `mesh.UploadMeshData(true)` immediately only on pure open-water tiles (`subMeshCount == 1`); defer CPU mesh release on mixed shore/lake tiles until bed lowering finishes and neighbor mixed tiles have updated edge UV depth/current channels.
- **Terrain Cutter Attribute Preservation**: Copy full `Vector3` UVs (keeping bed depth in `UV.z`), full `Color32` vertex colors, and wave-swell-padded `bounds` (`bounds.Encapsulate(mesh.bounds)`) whenever cutting piers or water access channels.
- **True-Plunge Cascade Classification**: Classify waterfall chutes strictly by verified plunge geometry (`>= 4 m` lip drop, vertical velocity `v.y < -4`, and `>= 0.5 m` landing pool with slow runout) rather than local surface slope alone, which falsely streaks sloping lake rims.
- **URP Underwater Pass Ordering**: Because URP copies scene depth after transparents, enqueue the opaque submerged bed pass at `RenderPassEvent.AfterRenderingOpaques` and the depth-aware underwater haze full-screen pass at `RenderPassEvent.BeforeRenderingPostProcessing` with `ConfigureInput(ScriptableRenderPassInput.Depth)`. Exclude replaced mixed/lake tiles from redundant ocean floor draws to prevent double-floor Z-fighting.

## 3. Implicit Buoyancy, Swept Immersion, Bank Climb & Wading Hysteresis

- **Implicit Partial-Submersion Spring Damping**: Stabilize partial-submersion buoyancy without explicit-Euler spring explosions using:
  `lift.y = (lift.y + g) / (1 + 0.5 * k * dt^2) - g`, where `k = -g * fullLift / height`.
- **Analytical Swept Trapezoidal Immersion (`0 B` GC)**: Integrate exact linear interval overlap `Immersion()` across `start` to `end = start + (water.vy - vy) * dt` so fast falling bodies crossing the entire water column in a single fixed tick receive exact impulse with zero heap allocations.
- **Energy-Bounded Bank Climb**:
  - Test the full candidate step `end = centre + next * dt` (including lateral moves from above water onto rising banks). Zero horizontal velocity and clamp against local bed if the destination is dry inside world bounds.
  - Bound uphill projection speed strictly by the kinetic energy removed from horizontal velocity (so `v^2` can never spike uphill), and recheck the reduced step **once** against steeper adjacent bank faces.
- **4-Corner Hull Stability**: Compute displacement arms and vertical rotational inertia (`h^2 / 12`) from real half-span geometry and clamp angular acceleration (e.g. `<= 40 rad/s^2`).
- **Self-Excluding Obstacle & Wake Feedback**:
  - Register `WaterObstacle` volumes only when they actually **straddle** the live surface (`y - half < Height && y + half > Height`), scaling radius by `sqrt(immersed)`.
  - Sample flow via `TrySample(..., ignore: self)` so moored hulls do not cancel the current driving them, gate wake pulse emission on `velocity.sqrMagnitude >= 0.09f` so stationary hulls never self-excite, and test vertical wake contact over the swept interval `[min(offset, end), max(offset, end)]`.
- **Wading / Swimming Hysteresis & Camera Blend**:
  - Prevent bobbing mode flicker with explicit hysteresis: enter swim at `draft >= 1.0 && depth >= 1.32`, exit swim at `draft <= 0.78 || depth <= 1.12`.
  - Smooth underwater camera blend continuously via `CameraBlend = SmoothStep(InverseLerp(0.025, 0.7, draft))` instead of snapping on a boolean `isWet` flag; clamp diving depth to `depth - 0.18 m` bed clearance.
- **Live-Timestamp Wave Tests**: Never test buoyancy equilibrium against a `OneTimeSetUp`-frozen water height. Sample live water at the exact evaluation timestamp across `[fixedTime, waveCrestTime, waveTroughTime]`.

## 4. PhysX `MeshCollider` Power-of-2 Scale Normalization

- PhysX cooks local mesh vertices **before** applying small transform scales on imported architecture, causing oversized-triangle cooking warnings (`> 500 m` local triangles) and imprecise hits.
- Normalize local mesh vertices by `scale = NextPowerOfTwo(Ceil(bounds.size.magnitude / 32f))`, place the `MeshCollider` on a child node with `localScale = Vector3.one * scale`, and disable the unnormalized collider.

## 5. Camera Boom Ground/Bank Clearance & Manual Input Handoff

- **Decoupled Look vs Boom Pitch**: Allow steep upward look angles (e.g. `LowestPitch = -65°` to view sky/moons) while clamping boom arm pitch independently via `lowestArm = -Asin((EyeLine - 0.9f) / Max(ClosestLens, dist)) * Rad2Deg` (`MinimumOrbitHeight = 0.9 m`) so the lens never drops into foliage or terrain.
- **Shore Bank Lift & Manual Handoff**: Sample a `1 m` backward terrain height grid along the boom (`BankLift`) lifting arm pitch up to `+0.25 * FOV` over rising banks behind shore players. Cancel forward auto-framing on frame 1 of manual camera input (`< 0.05°` residual pull).
- **Combined `SphereCast + Raycast`**: Always pair `Physics.SphereCast` with an origin-anchored `Physics.Raycast` when resolving boom occlusion; Unity's `SphereCast` ignores colliders that already overlap the cast origin sphere.

## 6. Swept-Capsule Navigation, Junction Span, Turn Cap & Safe-Snap

- **Voxel-Padded Obstacle Reservations**: Expand NavMesh obstacle footprints by **`actor_radius + 2 voxels`** (covering actor body overlap plus voxel corner quantization) and verify swept-capsule clearance against oriented solid footprints at every `0.25 m` path sample.
- **Endpoint Occupancy & Solid Interiors**: Check capsule occupancy directly at **both start and end endpoints** even when pathfinding returns partial, surfacing the exact physical blocker rather than generic path failure. Stamp closed/unreleased building interiors and walled courtyards solid—never assume open-space area tags are walkable.
- **Single-Span Junction Step Budget (`<= 0.25 m`)**: Enforce `<= 0.25 m` total elevation span across **all** edges meeting at any junction (comparing two edges independently against a midpoint lets two legal `0.20 m` offsets stack into an unwalkable `0.40 m` vertical step). Project onto the live road deck first and assert step height directly at each join.
- **Walker Turn-Rate Cap (`<= 240°/s`)**: Hard-cap character angular turn velocity to **`<= 240°/s`** (avoiding proportional smoothing spikes of `600–1500°/s` when brushing posts that whip cloth/hair and break visual continuity).
- **`WalkableGround` Safe-Snap Recovery**: Always wrap controller teleports cleanly: `controller.enabled = false -> transform.position = safePoint + lift -> Physics.SyncTransforms() -> controller.enabled = true`.
