# Hemi-Octahedral 8-Strip Foliage Impostor Optimization

Reference architecture for rendering massive forests (`100k+` trees) at real-time frame rates using GTA 6-inspired hemi-octahedral impostors, Dynamic Programming (DP) 8-strip overdraw cutout geometry, lightweight 8-angle shadow cards, and Godot 4.7 `MultiMesh` / `SubViewport` benchmarking hygiene.

- **Owners**: `technical_artist` (baking/raymarch/shadow shaders, overdraw & frame-time budgets) and `environment_artist` (source foliage assets, 3-atlas bakes, 8-strip silhouette meshes, 45°-quantized placement & HLOD tiers), with `engine_harness_engineer` owning automated offscreen benchmark harnesses.
- **Source & Attribution**: Translated and adapted from Japanese technical notes by `@KanaWorks_AI` (`https://x.com/KanaWorks_AI/status/2127178787620307256`), validated in **Godot 4.7** on an `8 km × 8 km` Japanese *satoyama* scene (`103,453` trees, Poly Haven CC0 foliage models).

---

## Measured Reference Benchmark (Godot 4.7, Mac, `1920×1080`)

| Configuration | Scope | Frame Time | FPS | Forest Transparent Pixels / Frame | Notes |
|---|---|---:|---:|---:|---|
| Unoptimized full meshes | Only `~100` nearby trees | `292.0 ms` | `3.4 fps` | — | Baseline full geometry cost |
| Single-quad impostor card | `103,453` trees (`8 km × 8 km`) | `51.4 ms` | `19.5 fps` | `27.13M` | Heavy empty-alpha quad overdraw |
| **DP 8-strip impostor** | `103,453` trees (`8 km × 8 km`) | **`33.7 ms`** | **`29.6 fps`** | **`13.67M` (`−49.6%`)** | Per-tree transparent pixels **`−31%` at `30 m`**, **`−48%` at `100 m`** |

*Note*: Running full depth raymarching inside the shadow pass originally exceeded **`> 1,000 ms` (`> 1 s`/frame)** until replaced with dedicated 8-angle single-fetch shadow cards.

---

## 1. Hemi-Octahedral Multi-View Baking (`12×12 = 144` Views)

- **View Grid**: Partition the upper hemisphere into a **`12×12` (`144`-view) hemi-octahedral mapping**.
- **Capture Setup**: Render each view using an **orthographic camera** with **`4×` supersampling** to eliminate fine twig/leaf aliasing in the baked atlases.
- **3-Atlas Packing Layout**:
  1. **Color Atlas**: Albedo + opacity alpha.
  2. **Normal + Depth Atlas**: Encoded view/object normals + linear depth along the capture ray.
  3. **Baked Lighting Atlas**: Pre-integrated foliage self-occlusion / ambient canopy lighting.
- **Zero-Margin Vertical Strip Cells**: Pack each view as a **tall vertical strip** tightly fitted to the tree's horizontal silhouette with **zero left/right empty padding**, maximizing usable texel density per atlas pixel.

---

## 2. Parallax Depth-Marched 3-View Barycentric Rendering

- **3-View Blending**: For every fragment, locate the **3 closest capture views** to the current view direction on the hemi-octahedral grid and blend them using **barycentric coordinates**.
- **Two-Stage Depth Raymarching**: March along the view ray through the depth map:
  1. **Coarse Canopy Shell Lookup**: Sample a **blurred `mip+4` depth mip** first to rapidly find the outer shell of the canopy without wasting steps in empty space.
  2. **Binary-Search Refinement**: Converge onto the exact surface intersection via **binary search** around the coarse hit.
- **Anti-Ghosting & Anti-Flicker Fade**: Compare sampled depths/values across the 3 blended views; **fade out views with large inter-view disagreement** to suppress silhouette ghosting and frame-to-frame shimmer.
- **Frontmost Bounding-Plane Placement**: Anchor the impostor billboard/strip geometry at the **frontmost face of the tree's bounding volume** facing the camera. Under perspective projection, points deeper inside the volume strictly **shrink inward** rather than expanding outward, guaranteeing the raymarched canopy never bulges past or clips against the card edges.

---

## 3. DP-Optimized "8-Strip" Silhouette Geometry (Overdraw Cutout)

Standard billboard quads waste nearly half of all shaded fragments on empty transparent corners around conical/rounded tree crowns and narrow trunks. Replace the single quad with an **8-strip horizontal cutout mesh**:

1. **Per-Row Alpha Envelope**: Scan the alpha channel across all `144` baked views to record the leftmost and rightmost opaque pixels for each horizontal row.
2. **Elevation-Band Unions**: Partition the `144` views into **4 elevation-angle bands** and compute the horizontal **union** of opaque bounds per row within each band.
3. **Dynamic Programming (DP) Strip Partitioning**: Run DP over row heights to find the **8 horizontal strip cut heights** that **minimize total enclosed strip area**.
   - Keep the **8 Y-split heights shared** across all 4 elevation bands (single topology / consistent vertex layout).
   - Store **per-elevation-band strip widths** so the silhouette tightens dynamically with camera pitch.
4. **Perspective Non-Overlap Guarantee**: Because tree crowns are widest near the center and taper toward the top and trunk, the resulting horizontal strips **do not overlap one another under perspective projection**.
5. **Measured Overdraw Reduction**: Compared to a single-quad impostor, wasted transparent pixels drop by **`−31%` at `30 m`**, **`−48%` at `100 m`**, and **`−49.6%` forest-wide** (`27.13M → 13.67M` transparent pixels/frame).

---

## 4. Dedicated Lightweight 8-Angle Shadow Impostors

Never run full 3-view parallax depth raymarching in directional shadow passes (doing so can push frame times past `> 1,000 ms`).

- **8 Dedicated Sun-Aligned Shadow Bakes**: Bake **8 shadow-only views** along the sun direction at **`45°` azimuth increments**.
- **Quantized Instance Yaw**: Snap/quantize placed tree instance yaw rotations to **`45°` increments** so every instance maps cleanly to one of the 8 pre-baked shadow views without blending.
- **Single-Card, Single-Fetch Shadow Pass**: In the shadow pass, draw **one tightly-packed card** and execute **one texture lookup** (`alpha_scissor`/cutout) per shadow fragment.

---

## 5. Engine Implementation & Profiling Pitfalls (Godot 4.7+)

- **Godot `MultiMesh` `MODEL_MATRIX` Gotcha in `fragment()`**:
  - In Godot `MultiMesh` shaders, **`MODEL_MATRIX` inside `fragment()` does NOT include the per-instance transform**.
  - Whenever writing custom world-space `DEPTH` or `NORMAL` in `fragment()` (as required for depth-marched impostors), extract and pass the combined instance model matrix from `vertex()` to `fragment()` via **`varying`** interpolators.
- **Minimized-Window Main-Loop Throttling Trap**:
  - Minimizing a Godot window clamps the main loop to a fixed low-rate interval, producing invalid GPU/CPU frametime readings.
  - For unattended or automated benchmarks, render continuously to an **offscreen `SubViewport`** and begin recording timings only **after background shader/PSO compilation has fully settled**.

---

## Cross-Engine Portability Notes

While benchmarked in **Godot 4.7**, all four rendering stages map directly across studio engines:
- **Unity 6 (`URP`/`HDRP`)**: `Graphics.RenderMeshInstancedIndirect` / GPU Resident Drawer + HLSL `tex2Dlod(..., mip+4)` coarse march + custom `ShadowCaster` pass reading the 8-angle shadow atlas.
- **Unreal Engine 5**: `HISM`/PCG instancing + Custom HLSL Material Function (`Texture2DSampleLevel` at `mip+4`) + separate lightweight shadow-pass material switch (avoiding virtual shadow map raymarch invalidation).
- **Web (`Three.js` / `WebGPU` / `WebGL2`)**: `InstancedMesh` + WGSL/GLSL ES 3.00 `textureLod` (`mip+4`) + `customDepthMaterial` using the 8-angle single-fetch shadow atlas (verify shaders with `scripts/shader_vfx_pipeline.py audit-shader`).
