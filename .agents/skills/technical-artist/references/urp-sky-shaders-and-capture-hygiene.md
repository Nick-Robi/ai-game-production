# URP Sky, Shaders, Celestial Clocks & Offscreen Capture Hygiene

Empirical rendering, shader-compiler, and visual-QA invariants distilled across Unity 6 URP RenderGraph, DXC/IL2CPP, and headless 2D/3D verification pipelines.

## 1. Tilted-Ecliptic Sun & Multi-Moon Celestial Clock

- **Multi-Moon Orbital Conjunctions**: Parameterize independent synodic periods (e.g. `28` d and `42` d -> `lcm(28, 42) = 84` d alignment cadence) with inclined orbital planes (`+4°`, `-7°`). Enforce `dot(moonDir, pole) == 0`, continuous wrap across `t = 1.0 -> nextDay t = 0.0`, and midnight-centered phase age (`age = offset + (t - 0.75)` when normalized day start `t = 0` is 06:00).
- **Tilted-Ecliptic Horizon Frame**: Build the orthonormal basis from site latitude (e.g. `39°`) and axial obliquity (`23.44°`). Offset solar hour angle by the equation-of-time right ascension `meridian = (time - 0.25) * 2*pi + atan2(sin(lon) * cos(tilt), cos(lon))` so solar noon and equinox bearings align with world compass directions.
- **Season-Stretched `PaletteTime`**: Compute exact half-day sunset angle `sunset = acos(-tan(lat) * tan(dec)) / (2 * pi)` and piecewise-warp time-from-noon onto the palette domain so sunrise and sunset hit dawn/dusk keyframes accurately on both summer and winter solstices.
- **Elevated Twilight Key-Light Handover & Readable Night Floor**:
  - Combine moon directional flux with zenith fallback `fill = moon + (1 - moon.y) * (0, 0.55, -0.13)` so moonless nights never collapse to flat black.
  - Elevate the directional shadow vector through twilight handover: `transition = lerp(fill, sun, direct); transition.y = max(0, transition.y + 1.5 * direct * (1 - direct)); keyDir = normalize(transition);` to eliminate horizon shadow flips and dark dips.
  - Enforce a minimum readable night light floor (`MinimumReadableNightIntensity = 0.90`) across all seasonal palettes.
- **Exact Endpoint Blend Guard & Date+Time Dirty Tracking**:
  - Guard day-boundary weather/sky interpolation with `if (blend >= 1) return today;` instead of `prior + (today - prior) * blend`, eliminating IEEE-754 floating-point endpoint drift across saved day transitions.
  - Track both `lastDate` and `lastOrbitTime` with exact inequality so changing only the saved calendar date (at identical clock time) immediately rebinds sun declination and all moon directions.

## 2. Skybox `Stack<bool>` vs RenderGraph Atmosphere Isolation

- **Skybox Pipeline Scoping**: Maintain a per-camera `Stack<bool>` across `RenderPipelineManager.beginCameraRendering` / `endCameraRendering`. Clear global sky/weather/cloud uniforms whenever `!(camera.clearFlags == CameraClearFlags.Skybox && skybox.material == skyMat)` so planar mirrors, UI cameras, and preview probes never inherit leaked fog or shadows. Copy the source camera's enabled `Skybox` material onto planar reflection cameras.
- **RenderGraph Full-Screen Atmosphere**:
  - Honor external camera skyboxes: set `_PaintSky = (clearFlags == CameraClearFlags.SolidColor ? 1 : 0)` and return `0` at sky depth when an external skybox is assigned.
  - Attenuate outdoor fog/haze smoothly to `0` indoors via an oriented doorway signed-distance box test.
  - **Night Contact AO Invariant**: Never gate screen-space contact AO (`_CONTACT_VOLUMES` / volumetric contact keyword) on `day > 0`. Select contact shading by device/quality tier (`!isMobile && !lowTier && tier >= High`), and gate solar shafts and DXR solar visibility separately on `day > 0` so depth-based contact shading survives at night.
  - **Explicit View-Space Eye Depth**: Never rely on `SV_POSITION.w` for eye depth across backends. Pass an explicit `eyeDepth = -viewPos.z` interpolator and compare against `LinearEyeDepth(SampleSceneDepth(uv), _ZBufferParams)` for volumetric sprites, petals, and lantern halos.
  - **Punctual Light Cap & Backdrop Blur Eligibility**: Cap volumetric lantern/mist light lists (e.g. `32` lights) by evicting the weakest entry (`Lights[i].w`) when full. Run Dual Kawase HUD backdrop blur (`B10G11R11_UFloatPack32` with `R8G8B8A8_UNorm` fallback, pooled `MaterialPropertyBlock`) only on eligible main game cameras (`IsEligibleCamera`), preventing offscreen/preview cameras from clobbering the global HUD backdrop texture.

## 3. Unity 6, DXC, HLSL & IL2CPP Hard Traps

- **HLSL Reserved Identifier `line`**: Declaring `float line =`, `half line =`, or `int line =` fails DXC compilation because `line` is a geometry-shader primitive modifier. Enforced statically by `python scripts/shader_vfx_pipeline.py audit-shader`.
- **Negative-Base Fractional `pow(sin(...), ...)`**: Single-precision `sin(PI)` or unbounded `sin(x)` dips below zero and turns fractional `pow()` into `NaN`/undefined in HLSL and GLSL ES 3.00. Always wrap with `saturate(...)`, `clamp(..., 0.0, 1.0)`, or `max(0.0, ...)`. Enforced by `python scripts/shader_vfx_pipeline.py audit-shader`.
- **Hull `[patchconstantfunc]` Early Returns**: Never write conditional/early `return` statements inside HLSL `[patchconstantfunc]` hull patch-constant functions; Direct3D compilers can emit asymmetric edge-factor splits that open single-pixel gaps on curved meshes. Compute all edge/inside factors unconditionally and `return` once at the end. Enforced by `python scripts/shader_vfx_pipeline.py audit-shader`.
- **`MathF.Cbrt` IL2CPP Crash**: `MathF.Cbrt(...)` succeeds under Editor Mono but throws `MissingMethodException` in built Unity IL2CPP players. Always use `(float)Math.Cbrt(...)`. Enforced across `.cs` files by `tools/rehab/rules/unity-mathf-cbrt.json`.
- **Unity 6 DXR & ShaderLab Declarations**:
  - `RayTracingAccelerationStructure.AddInstance(in config, matrix)` requires **`in`** (readonly ref), never `ref`.
  - Declare 3D visibility textures in ShaderLab `Properties` even when sampled only inside `#if _DXR` variants; omitting them makes `Material.GetTexture` fail on fresh materials.
- **Unity 6 UI Quad UV Channels**: `VertexHelper.AddUIVertexQuad` drops `UV2` and `UV3` in Unity 6; emit 4 explicit vertices preserving `UV0–UV3` for SDF UI shaders.
- **Editor Asset Hygiene & D3D12 Teardown Safety**:
  - Guard `urpAsset.renderScale` writes behind `if (Application.isPlaying)` and reset static state under `[RuntimeInitializeOnLoadMethod(SubsystemRegistration)]`.
  - Put `[ExecuteAlways]` on components holding `RenderTexture`s or swapping `sharedMaterials` so EditMode `OnDisable()` cleans up deterministically.
  - Use `MaterialPropertyBlock` instead of churning temporary unlit `Material` instances per test frame; repeated temp material creation/destruction triggers `D3D12Core.dll` teardown crashes (`-1073741819`) after test XML passes. Always gate CI on both passing XML and process exit code `0`.
- **PBR/Stylized Edge Sharpness, Wind Freeze & Height-Blend Endpoints**:
  - Compute direct Fresnel from `dot(L, H)` (never `dot(N, V)`), enable `AlphaToMask [_AlphaToMask]` on cutout architecture shaders, and collapse degenerate outline vertices when `_OutlineWidth <= 1e-6`.
  - Expose `_GlobalWindHold` (or equivalent global wind-freeze scalar) so foliage sway locks deterministically during visual-regression captures.
  - Use exact-endpoint `TEXTURE2D_ARRAY` height-blending `smoothstep(-0.12, 0.12, high - low + (share * 2.0 - 1.0) * 1.13)` so weights reach exact `0` and `1` at transitions, hiding discrete array-slice switches cleanly.

## 4. URP Camera-Stack Offscreen Capture & Test Isolation

- **Overlay UI Camera Readback (`CompositeOver`)**: URP overlay cameras do not reliably composite into headless `RenderTexture` readbacks. Detach overlay `uiCam` from the base camera's `cameraStack`, temporarily promote `uiCam` to `CameraRenderType.Base` with `SolidColor(0, 0, 0, 0)`, render to `uiRt`, manually alpha-composite (`CompositeOver`) over `sceneRt`, and restore `Overlay` + `cameraStack` inside `try/finally`.
- **Deterministic Shader & Scene Teardown**:
  - Set `ShaderUtil.allowAsyncCompilation = false` (restored in `finally`), perform double-render warmup + `GL.Flush()` before synchronous `ReadPixels`, and validate locked camera/sun/projection metadata with `JToken.DeepEquals`.
  - Keep the GPU active in EditMode shader-readback runs (never default to `-nographics`).
  - In `[UnityTearDown]`, create a clean active scene, `yield return SceneManager.UnloadSceneAsync(scene)`, and sweep `HideFlags.DontSave` objects via `Resources.FindObjectsOfTypeAll<GameObject>()` (excluding persistent assets) so leaked `Main Camera` instances never hijack `Camera.main` in subsequent suites.

## 5. Procedural Woodblock/Cel Shaders, 2D Plate Mastering & Visual Oracles

- **Zero-Texture Stylized Lit Shader**: Combine `CBUFFER_START(UnityPerMaterial)` SRP-Batcher compatibility, `half` precision, a 2-to-3-band `fwidth`-antialiased cel ramp, zero-texture world-space procedural `WoodblockGrain(posWS)` stripes, altitude-reactive mist, and an `_AmbientFloor` so shadowed surfaces never crush to black.
- **Seamless 2D Plate Mastering (`sharp`)**: Disable `sharp.cache(false)` between iterative runs, preserve untouched `orig_*` source plates, feather 360° sky wraps via `mirrorHorizontalEdges` (`(1 - smoothstep(dx / band))^1.35`), auto-align planetary/horizon crests (`shiftY` clamped to `[-200, 200]`) while reusing the verified original atmospheric alpha curve, and stage image + manifest writes atomically with rollback if manifest replacement fails.
- **Automated Verification Oracles**:
  - Shader & PSE streaming (`<= 2` live frames in RAM, 8-byte header sniff): `python scripts/shader_vfx_pipeline.py audit-shader <path_or_dir>` and `python scripts/shader_vfx_pipeline.py audit-pse <frames_dir>`.
  - Exact CIEDE2000 pale-vs-deep complexion parity (`>= 6.0` close-up / `>= 3.5` world) & localized-blur `7×7` integral-image windowed SSIM: `python scripts/visual_pipeline.py audit-color-parity <spec.json>`, `python scripts/visual_pipeline.py audit-integral-ssim <candidate.png> <reference.png> --min-window-ssim 0.85`, and `python scripts/visual_pipeline.py audit-image <img.png> --ssim-reference <ref.png>`.
  - Streaming sequence QA (`<= 2` live frames in RAM): `python scripts/engine_qa_pipeline.py audit-sequence <frames_dir>` and `python scripts/engine_qa_pipeline.py diff-frames <ref.png> <cand.png>`.
