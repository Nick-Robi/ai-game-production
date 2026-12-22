# Group 02: Rendering Pipeline & Graphics Architecture

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **57**.

## Pipelines

### Forward Rendering
- **Plain English**: The engine draws each object one by one and figures out its lighting right on the spot — super fast and crisp for phones, stylized/anime looks, transparent glass, and clean edges, as long as there aren't dozens of glowing lamps hitting the exact same spot.
- **Aliases**: forward path, classic forward pipeline, single-pass rendering
- **Common Symptoms**: We need custom anime skin, hair, and glass shaders that run silky-smooth on phones; Why do lights suddenly turn off on objects when I put more than 4 lamps in a room?
- **Example Prompt**: Keep our phone-friendly forward rendering path active so custom anime hair, skin, and glass stay crisp and fast, and bake extra room lamps into lightmaps so no lights drop out when more than four overlap.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Default choice for mobile TBDR (iOS/Android) and stylized multi-shader projects (Unity URP Forward, Godot Mobile, Three.js). Supports hardware MSAA (2×/4×), arbitrary per-material BRDFs (cel/hair/eye/makeup), and low SRAM tile bandwidth. Enforce per-object realtime additional light cap (<= 4 in standard Forward) or upgrade to Forward+ when scenes require > 8 overlapping dynamic lights.
- **Tradeoff**: shading cost grows as O(objects × lights).
- **Verification**: Check the parlor lamps — are all of them shining evenly?

### Deferred Rendering
- **Plain English**: A two-step drawing method built for scenes packed with dozens or hundreds of real-time streetlamps, neon signs, and glowing sparks: first the engine records what every pixel is made of, then it paints all the lights onto the screen in one sweep.
- **Aliases**: deferred shading, G-buffer pipeline, multi-light deferred
- **Common Symptoms**: Our cyberpunk/festival street has 80 glowing lanterns and it turns into a slideshow!; Why did switching to lots of lights make transparent glass and custom anime shaders harder or edges look blurrier?
- **Example Prompt**: Switch the desktop night-festival mode to a multi-light rendering path that handles dozens of live lanterns smoothly at once, and smooth the edges with temporal anti-aliasing so outlines stay clean.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Select Deferred (Unity URP Deferred / HDRP, UE5 Deferred, Three.js rarely) for desktop/console realistic scenes with heavy dynamic light density and screen-space decals/SSAO/SSR. Account for
- **Tradeoff**: No hardware MSAA (requires TAA/SMAA), high G-Buffer memory bandwidth (heavy penalty on mobile TBDR unless using tile-local RenderPass / Subpass), and transparent materials still fall back to a Forward pass. Tradeoff: fixed material-model G-Buffer layout limits quirky stylized shading models.
- **Verification**: Walk down the lantern street — does frame rate stay steady?

### Forward+ (Tiled Forward)
- **Plain English**: The best-of-both-worlds upgrade to standard Forward rendering: the engine chops the screen into tiny invisible tiles and only calculates the lamps touching each tile, letting you keep crisp stylized materials, glass, and smooth edges while lighting up a busy street with dozens of lamps.
- **Aliases**: Forward+, tiled forward rendering, light-tiled forward
- **Common Symptoms**: I want lots of glowing shop lanterns AND keep my crisp anime shaders and clean edges without lamps flickering off!
- **Example Prompt**: Upgrade the renderer so the engine smartly groups lanterns by screen zone — now you can place dozens of glowing lamps across the village without any lamps switching off and while keeping our crisp stylized shaders intact.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Enable Unity 6 URP Forward+ (m_RenderingMode = 2, supports up to 256 active visible lights on desktop / 32 mobile with zero per-object 4-light cutoff, keeps MSAA + custom AnimeFace/Hair shaders + Reflection Probe Blending) or Godot 4.7 Forward+ (clustered/tiled Vulkan backend). Verify light-list tile budget and depth pre-pass overhead on mid-tier mobile GPUs before enabling on Android Low-Tier.
- **Tradeoff**: compute/tile culling step adds fixed baseline cost, not ideal for ultra-low-end mobile chips.
- **Verification**: Stress overlapping light volumes; Check the busy market square — do every lantern and character look evenly lit?

### Clustered Shading
- **Plain English**: Like tiled lighting, except split into 3D depth slices too (near, mid, and far) so a bright lantern far behind a wall never wastes time lighting your character's face right in front of the camera — keeping transparent smoke, glass, and dense towns fast.
- **Aliases**: clustered forward, 3D light clustering, frustum light clusters
- **Common Symptoms**: Looking down a long street with lamps far in the distance slows the game down even when nothing close is lit; Transparent windows and fog don't pick up nearby lamps properly
- **Example Prompt**: Configure 3D depth-aware light grouping so distant streetlamps never slow down foreground characters, and transparent glass and mist pick up nearby lamps cleanly.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Leverage 3D frustum-aligned cluster grids (X × Y × Z exponential depth bins, built into Godot 4.7 Forward+, Unity 6 URP Forward+, UE 5.9 Clustered Deferred/Forward) so both opaque AND transparent/volumetric passes share one O(1) cluster light lookup without depth-discontinuity blowup. Monitor cluster-list overflow ceilings (<= 32–64 lights/cluster).
- **Tradeoff**: small per-frame cluster-assignment compute pass and SSBO memory overhead.
- **Verification**: Stress overlapping light volumes; Stand at the end of the long canal street — is performance steady looking all the way down?

### Physically Based Rendering (PBR)
- **Plain English**: Material rules based on how real light actually behaves on wood, silk, brass, skin, and glass — so a shiny gold compact or matte wool coat still looks convincing whether you walk from bright noon sunlight into a candlelit room.
- **Aliases**: PBR, physically based materials, real-world shading
- **Common Symptoms**: My textures look fine at noon, then look weirdly neon or chalky at night; Brass looks like yellow plastic instead of real metal; Materials don't feel consistent across different artists
- **Example Prompt**: Calibrate the wood, fabric, and brass materials to follow real-world light rules so objects look convincing automatically in morning sun, cozy lamplight, and twilight without needing custom tweaks per room.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Enforce strict Metallic/Roughness PBR energy conservation (GGX microfacet, linear ORM channel packing, sRGB dielectric albedo clamped [30–240 sRGB] / [0.11..0.95] stylized, metallic binary 0.0 or 1.0 except micro-blends, calibrated greyball 0.18 look-dev scene under AgX / Khronos PBR Neutral). Gate every texture via python scripts/visual_pipeline.py audit-image --check-pbr-albedo.
- **Tradeoff**: requires disciplined material calibration rather than painting fake highlights into color maps.
- **Verification**: Compare under several environments; Take the gold compact from indoors out into the sun — does it still read as real gleaming metal?

### Rasterization
- **Plain English**: The ultra-fast workhorse engine method that projects 3D triangles onto your flat screen like painting by numbers millions of times a second — how almost every smooth 60–120 fps game draws its world.
- **Aliases**: triangle rasterization, standard GPU rendering, scanline rendering
- **Common Symptoms**: Why does my game run at 60 fps while Blender takes 30 seconds to render one frame?; Can we make this look close to our offline render while still running fast on normal laptops and phones?
- **Example Prompt**: Keep our fast real-time rasterization pipeline active for locked 60 FPS, pairing it with smart baked lighting and local reflection probes to match the look-dev target.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Treat hardware rasterization as the primary real-time path across all four targets (Windows, macOS, iOS, Android), compensating for rasterization's lack of automatic offscreen reflections/bounces via Baked GI/APV, Reflection Probes, Planar Mirrors (for hero vanity glass), and Shadow Maps. Keep triangle counts and overdraw within device budgets (<= 2.0M tris desktop, <= 500k mobile floor, <= 200k low-tier).
- **Tradeoff**: blistering real-time speed vs. needing explicit approximations for reflections, soft shadows, and GI.
- **Verification**: Profile the main scene frame time at 60 FPS on target hardware and compare against reference renders to confirm baked lighting and reflections hold visual parity.

### Ray Tracing
- **Plain English**: Shooting invisible laser-like light rays from the camera into the 3D world using modern graphics-card hardware so mirrors reflect things behind your back, glass bends light accurately, and shadows line up with real geometry.
- **Aliases**: hardware ray tracing, RT, DXR, Vulkan ray queries, RTX lighting, raytraced
- **Common Symptoms**: Reflections vanish as soon as the reflected object leaves the edge of the screen!; Can we turn on RTX reflections and accurate shadows for high-end gaming PCs?
- **Example Prompt**: For high-end PCs, turn on hardware ray-traced reflections so shiny glass and mirrors reflect the entire room even when objects are behind the camera, while keeping fast pre-captured reflections on laptops and phones.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Use selective Hardware Ray Queries (DXR 1.1 / Vulkan VK_KHR_ray_query / Metal RT) ONLY on Desktop High/Ultra tiers or offline look-dev (Vork / Blender Cycles), backed by maintained BLAS/TLAS BVHs and temporal denoising (SVGF/NRD). Never require RT on Mobile or Low-Tier GPUs — always ship probe/SSR/planar fallbacks.
- **Tradeoff**: steep GPU + BVH rebuild cost and denoiser ghosting on fast motion.
- **Verification**: Compare RT reflections, shadows, and GI against a path-traced reference render while confirming 1 spp denoising stays temporally clean within the GPU budget.

### Path Tracing
- **Plain English**: The "gold-standard movie-camera" lighting simulator that traces thousands of multi-bounce light paths across every mirror, window, and translucent surface — usually used for trailers, key art, or checking how a scene should look before optimizing it for real-time play.
- **Aliases**: full path tracing, unbiased reference render, Monte Carlo path tracer, offline movie rendering
- **Common Symptoms**: Render a gorgeous movie-quality still for our Steam store art and lighting reference; Why does our reference render look slightly noisy/grainy before it finishes?
- **Example Prompt**: Render a movie-grade reference frame using full light-path simulation so we have an exact visual north star for your store art and real-time lighting match.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Route path-traced stills, lighting ground-truth references, and capsule/key art to Blender 5.2+ Cycles OptiX (blender-rendering) or Vork std/path (scripts/vork_pipeline.py iterate --profile std/path --require-final, GPU OIDN denoiser, invalid_pixel_count == 0). Never target real-time gameplay path tracing on mobile/mid-range hardware.
- **Tradeoff**: physically exact multi-bounce GI/caustics vs. seconds-to-minutes per frame.
- **Verification**: Compare increasing sample counts; Compare this target shot against the in-game view — does the mood match what you pictured?

### Ray Marching
- **Plain English**: Stepping carefully forward through 3D space bit by bit inside a shader to draw fluffy 3D clouds, glowing mist, bumpy deep brickwork, or sculpted liquid/magic orbs that aren't made of ordinary triangles.
- **Aliases**: sphere tracing, volumetric ray marching, SDF ray marching, stepped ray tracing
- **Common Symptoms**: Make soft fluffy 3D clouds / swirling magic potion inside the glass bottle / deep carved cobblestone bricks that shift realistically as I look from the side
- **Example Prompt**: Sculpt the swirling potion and deep brickwork using stepped depth shading with strict mobile-safe limits so they look richly 3D as you tilt the camera without tanking frame rate.
- **Owning Roles**: `technical_artist`, `game_programmer`, `environment_artist`
- **Guidance**: Bound step counts strictly (8–16 steps POM/contact shadows, 32–64 steps half-res clouds/volumes + blue-noise jitter + temporal reprojection) and audit with scripts/shader_vfx_pipeline.py audit-shader (plus toolkit-search in .agents/skills/glsl-shader-toolkit for verified SDF/volume step bounds). Ban unbounded fragment ray-march loops on Mobile TBDR (<= 8 steps or replace with baked flipbooks/cards).
- **Tradeoff**: high per-pixel ALU/texture cost scales linearly with step count and screen coverage.
- **Verification**: Inspect steep angles; Tilt the camera sideways past the stones and bottle — do they keep their depth cleanly?

### Hybrid Rendering
- **Plain English**: Mixing lightning-fast classic rendering for the main scene with targeted bursts of ray tracing strictly where your eyes notice it most — like shiny mirrors, water reflections, or soft shadows — getting movie-like sheen at playable game speeds.
- **Aliases**: hybrid raster + ray tracing, raster + RT pipeline, selective ray tracing
- **Common Symptoms**: I want high-end PC players to get crisp true reflections and soft lighting without needing a $2; 000 graphics card to hit 60 fps
- **Example Prompt**: Pair our fast everyday rendering with selective ray tracing solely on glossy mirrors and hero shadows for the High PC tier, keeping frame rate locked at 60 fps while giving glass and metal true room reflections.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Keep primary visibility + opaque/stylized base pass rasterized, then layer budgeted ray-traced passes (RT Reflections on smoothness > 0.6, RT Shadows on hero directional light, or Lumen/hybrid GI) with smooth confidence-weighted fallback to Reflection Probes/SSR. Profile total frame time (<= 16.67 ms 60 fps via audit-frametimes).
- **Tradeoff**: combines raster memory footprint with BVH traversal/denoising overhead; transitions between RT and probe fallback must blend smoothly.
- **Verification**: Cross fallback boundaries slowly; Profile total frame time (<= 16.67 ms 60 fps via audit-frametimes).

### Radiosity
- **Plain English**: The classic architectural way of calculating soft room lighting by splitting walls and floors into patches and computing how much warm or cool color each wall gently radiates onto every neighboring wall.
- **Aliases**: diffuse patch GI, precomputed bounce patches, classic surface bounce
- **Common Symptoms**: Give this sunlit interior that super soft; clean architectural daylight glow where white plaster subtly picks up the color of the wooden floor
- **Example Prompt**: Bake smooth wall-to-wall color bounce across the sunlit plaster and floorboards so the whole interior glows softly like an architectural photo, paired with local reflections for shiny surfaces.
- **Owning Roles**: `technical_artist`, `environment_artist`
- **Guidance**: Apply via modern progressive/path-traced Lightmap bakes (Unity Progressive GPU / Enlighten Realtime Radiosity for smooth dynamic light-color swaps, Godot LightmapGI, Blender Cycles diffuse bake). Enforce watertight interior patches and clean UV1 lightmap padding so patch boundaries never show seams.
- **Tradeoff**: captures smooth matte/diffuse bounce cleanly, but ignores glossy specular reflections (must pair with Reflection Probes / IBL).
- **Verification**: Inspect interior corners and colored-floor walls after lightmap bake to verify natural diffuse color bleed with zero dark corner blotches.

### Mesh Shaders
- **Plain English**: A modern graphics-card supercharger that breaks giant detailed 3D models into bite-sized triangle clusters and lets the GPU toss invisible clusters away before drawing — keeping super-detailed cities and ornate buildings running smoothly.
- **Aliases**: mesh shading, meshlet pipeline, amplification + mesh shaders, GPU geometry culling
- **Common Symptoms**: Our intricately sculpted hero buildings and statues make the game stutter on desktop even when half the statue is hidden behind a wall
- **Example Prompt**: On modern PCs and Apple Silicon, enable cluster-based geometry drawing so the graphics card skips hidden carvings automatically instead of processing whole statues behind walls, while keeping smooth standard detail levels on older devices.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Use on DX12 Ultimate / Vulkan 1.3 / Metal 3+ desktop/console targets (UE 5.9 Nanite, custom task/mesh shaders, or meshoptimizer meshopt_buildMeshlets 64 verts / 124–126 tris per meshlet with cone/frustum/Hi-Z culling). Always maintain classic vertex-buffer + LOD fallback for older mobile GPUs and WebGL2.
- **Tradeoff**: hardware-tier gated; requires cluster-friendly mesh preprocessing (gltfpack).
- **Verification**: Compare GPU frame time and triangle culling counts against the traditional vertex-shader pipeline on dense geometry while verifying identical silhouette output.

### Compute Shaders
- **Plain English**: Using the graphics card's thousands of tiny parallel calculators for heavy visual math behind the scenes — like simulating flowing silk hair, blowing thousands of petals, stamping 1:1 makeup brush strokes, or hiding unseen props at lightning speed.
- **Aliases**: GPU compute, compute dispatch, general-purpose GPU pass, async compute, compute shader, compute shaders
- **Common Symptoms**: Simulating swaying grass; floating cherry petals; or realistic cloth makes the CPU lag whenever lots of characters are on screen
- **Example Prompt**: Move the heavy cloth, petal, and visibility calculations onto the graphics card's parallel processors so they run smoothly in the background without freezing the main game logic.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Offload massively parallel spatial tasks (GPU culling/Hi-Z, particle sims, cloth/NeDO garment solvers, froxel fog injection, skinning deformers, makeup brush compositing) to Compute Shaders (HLSL/GLSL/WGSL/Slang in Vork compute()), sizing threadgroups to hardware wave/warp widths (64 AMD / 32 NVIDIA / 8×8 2D image passes) and preventing CPU-GPU readback stalls (AsyncGPUReadback only). Verify shader_vfx_pipeline.py audit-shader and Metal/GLES 3.1/WebGPU fallback parity.
- **Tradeoff**: careless UAV barriers stall GPU pipelines; WebGL2 lacks compute shaders (requires transform feedback or WebGPU).
- **Verification**: Compare GPU timelines; Try walking through a crowded windy square — does movement stay buttery smooth?

### Render Graph / Frame Graph
- **Plain English**: The master choreography blueprint for every single frame — telling the graphics card the exact order to draw shadows, walls, mirrors, makeup, glass, and glow, while automatically recycling temporary graphics memory so phones and laptops don't run out of RAM.
- **Aliases**: render graph, frame graph, RDG, automatic pass scheduler
- **Common Symptoms**: After adding a custom mirror or brush effect; the screen went black; flickered
- **Example Prompt**: Wire the custom visual effect cleanly into the engine's frame scheduler so it runs in the exact right step and recycles temporary graphics memory automatically, keeping phone memory well under budget with zero black-frame glitches.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Author all custom rendering passes through native Render Graph APIs (Unity 6 URP Render Graph RecordRenderGraph, UE 5.9 RDG, Godot 4.7 CompositorEffect): derive descriptors from active graph resources (activeColorTexture.GetDescriptor(renderGraph)), declare exact UseTexture / SetRenderAttachment lifetimes, use static render functions with freshly populated PassData, simplify blits via AddBlitPass, and keep transient targets Memoryless in mobile TBDR tile SRAM (mobile-game-production). Validate every Unity URP feature with global Unity URP Render Graph validation (`validate-urp-render-graph-renderer-feature`).
- **Tradeoff**: strict resource declaration upfront eliminates silent black-frame leaks and halves transient VRAM.
- **Verification**: Audit custom render passes with RenderDoc and Unity Render Graph validation to confirm zero transient-resource leaks, redundant clears, or sync hazards.

## Buffers & Passes

### G-Buffer
- **Plain English**: The stack of invisible "ingredient sheets" a Deferred renderer fills out first — one sheet for pure surface colors, one for bump angles, one for shininess/metalness — before lighting everything in a single combined pass.
- **Aliases**: geometry buffer, GBuffer, deferred surface targets, MRT surface buffers
- **Common Symptoms**: Why does Deferred rendering eat so much graphics memory and make phones run hot?; Why do smooth curved surfaces look slightly faceted or banded in reflections?
- **Example Prompt**: Keep the surface-data layout lean and enable higher-precision surface angle storage where curved glossy objects showed faint banding, while keeping mobile on our memory-saving tile path so phones stay cool.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Keep G-Buffer compact (<= 3–4 render targets, octahedral-encoded 10:10:10:2 / R16G16 normals to prevent normal banding, m_AccurateGbufferNormals when smooth curved hero surfaces show specular faceting), and on mobile TBDR prefer Forward / Forward+ or Native RenderPass (m_UseNativeRenderPass = 1) tile-local subpasses so G-Buffer never flushes to external DRAM.
- **Tradeoff**: huge memory bandwidth on high-res mobile displays if flushed off-chip.
- **Verification**: Capture a frame in RenderDoc/PIX to verify G-Buffer target count <= 4, octahedral normals free of banding, and acceptable tile bandwidth on target GPUs.

### Depth Buffer (Z-Buffer)
- **Plain English**: An invisible "distance map" of the screen storing how far away every pixel is from the camera, so closer objects automatically appear in front of farther ones and fog/water know exactly how thick they are.
- **Aliases**: Z-buffer, depth texture, distance buffer, scene depth, z-fighting, depth fighting
- **Common Symptoms**: Two overlapping walls or rugs are flickering wildly through each other!; Things far away are popping in front of closer objects; Water doesn't softly fade at the shoreline
- **Example Prompt**: Tighten the camera's depth precision and separate the overlapping floor surfaces slightly so rugs and wall trims stop flickering through each other, while letting shoreline water fade smoothly against the bank.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Enforce Reversed-Z floating-point depth (1.0 near -> 0.0 far, native in Unity/UE5/Godot; logarithmicDepthBuffer / reversed depth in Three.js) and keep camera near-clip plane sensible (>= 0.1–0.2 m, NEVER 0.001 m unless close-up portrait camera has tight far plane <= 50 m) to prevent Z-fighting. Separate coplanar decals/trim by >= 2–5 mm or use DBuffer decals. Flag any z-fighting as a < 3.0 hard cap in blender-asset-qa / grading_rubric.py.
- **Tradeoff**: copying depth to a sampled texture costs a pass unless Depth Priming or Native RenderPass is active.
- **Verification**: Move rapidly past occluders; Move the camera around the rugs and shore — is all the flickering gone?

### Stencil Buffer
- **Plain English**: An invisible paper-cutout stencil painted over specific shapes — letting the engine say "draw the mirror world ONLY inside this golden compact frame", "draw glowing outlines ONLY around the highlighted character", or "show a silhouette through walls when blocked.
- **Aliases**: stencil mask, pixel cutout mask, portal mask, outline mask
- **Common Symptoms**: Make the mirror reflection stay neatly clipped inside the oval compact lid; Show a soft outline of my character whenever they walk behind a tall building; Keep makeup sparkles strictly inside the eyelid area
- **Example Prompt**: Use an invisible cutout mask shaped to the exact golden compact frame so the mirror image stays crisply inside the glass border with zero bleeding over the edges.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Allocate explicit bitmasks in the 8-bit D24S8 / D32F_S8 stencil channel (document bit reservations across features so mirror masks, character outlines, occluded silhouettes, and UI masks never overwrite each other — e.g., bits 0–1 portal/mirror, bit 2 hero outline, bit 3 X-ray silhouette). Verify DefaultStencilState clean clears per camera.
- **Tradeoff**: virtually zero extra VRAM (shares depth attachment) and zero alpha-overdraw penalty.
- **Verification**: Open and tilt the compact — does the reflection stay cleanly inside the frame?

### Framebuffer
- **Plain English**: The digital painting canvas in graphics memory where the engine assembles each finished picture (combining color, depth, and stencil layers) before flipping it onto your monitor or phone screen.
- **Aliases**: render target, FBO, backbuffer, canvas target, swapchain target
- **Common Symptoms**: The character portrait bust or mirror reflection looks pixelated compared to the rest of the screen; Switching between views causes a brief black flash or memory spike
- **Example Prompt**: Size the offscreen portrait and mirror canvases to match your screen's sharpness without wasting memory and make sure old canvases are recycled cleanly when changing scenes.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Size offscreen render targets (MakeupCompositeRT, planar mirror RT, dialogue bust RT) strictly to perceptual pixel needs (1024×1024 face composite, 512–1024 planar mirror with RG16F/R11G11B10F or RGBA8_SRGB matching pipeline), explicitly release/pool temporary RTs (RTHandle / Render Graph / Three.js .dispose() verified by 50-cycle scene-reload leak test), and align swapchain presentation to VRR/VSync.
- **Tradeoff**: oversized or leaked framebuffers quickly trigger iOS Jetsam OOM crashes.
- **Verification**: Open the dialogue portrait and mirror — do they look crisp with zero black flashes?

### Color Buffer
- **Plain English**: The main color layer of the canvas where all the painted reds, greens, and blues of the scene live — ideally holding extra "high-dynamic-range" brightness headroom so sunlit windows and sparkles stay rich instead of turning into flat white blobs.
- **Aliases**: color target, HDR color buffer, scene color attachment
- **Common Symptoms**: Bright sunlit flowers and shiny lip gloss blow out into ugly flat white patches; Smooth sunset gradients show ugly staircase stripes of color
- **Example Prompt**: Preserve high-brightness color precision on desktop and high-tier phones so sunlit sparkles and sunset skies stay rich and smooth instead of washing out to flat white, while adding subtle smoothing on low-end phones to prevent color stripes.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Use HDR R11G11B10F (Desktop/Mobile High — zero alpha overhead, 32 bpp bandwidth!) or RGBA16F (when alpha output/extreme precision needed) before AgX/Khronos PBR Neutral tone mapping; drop cleanly to RGBA8 SDR (m_SupportsHDR = 0) only on Android Low-Tier with blue-noise dithering to eliminate 8-bit sky banding.
- **Tradeoff**: RGBA16F doubles color bandwidth (64 bpp) vs. R11G11B10F (32 bpp) on mobile TBDR.
- **Verification**: Inspect bright sky gradients and HDR highlights in a frame capture to confirm zero banding, no washed-out highlight clipping, and clean tone-map handoff.

### Velocity / Motion Vector Buffer
- **Plain English**: An invisible "speed-and-direction map" tracking where every single pixel moved since the last frame — helping anti-aliasing, upscaling, and soft motion blur stay razor sharp instead of leaving ghostly trails behind swaying hair or running characters.
- **Aliases**: motion vectors, velocity buffer, per-pixel motion map, optical flow buffer
- **Common Symptoms**: Swaying hair, spinning skirts, and running characters leave ugly blurry ghost trails behind them!; Moving foliage looks smeared when the camera pans
- **Example Prompt**: Hook up movement tracking for swaying hair, cloth, and animated trees so the edge-smoothing system knows exactly where each strand moved instead of leaving ghostly blur trails behind.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Ensure skinned meshes, custom vertex-displacement shaders (wind foliage, cloth, AnimeHair), and procedural objects output accurate previous-frame vertex positions into the Motion Vector pass whenever TAA, DLSS/FSR/XeSS, or Motion Blur is active. Inspect Motion Vector debug view (red/green streaks) to catch missing previous-matrix updates.
- **Tradeoff**: extra vertex transform + RG16F buffer bandwidth; unnecessary when running pure MSAA with no TAA/upscaler.
- **Verification**: Inspect animated velocity debug view; Pan the camera while the character turns — do hair and ribbons stay crisp?

### Shadow Pass
- **Plain English**: A fast hidden pre-step where the engine redraws simplified silhouettes of shadow-casting buildings and characters from the sun's viewpoint so it knows where shadows fall before painting any colors.
- **Aliases**: shadow caster pass, shadow depth pass, shadow map render pass
- **Common Symptoms**: Turning shadows on cut our frame rate almost in half!; Tiny pebbles and interior clutter are slowing down outdoor scenes
- **Example Prompt**: Trim tiny ground clutter and hidden indoor props out of the sunlight shadow step while keeping every building, tree, and character casting full shadows — recovering smooth frame rate without changing how the village looks.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Audit ShadowCaster pass cost in RenderDoc/PIX/Metal Debugger: disable Cast Shadows on tiny ground clutter, interior props unseen outdoors, and distant alpha-tested leaves (use 8-azimuth 45° shadow cards for hemi-octahedral forest impostors per .agents/skills/technical-artist/references/foliage-impostor-optimization.md); use simplified LOD1/LOD2 shadow-proxy meshes for dense hero architecture.
- **Tradeoff**: cutting too many casters breaks grounding; keep all human-scale structures and characters casting.
- **Verification**: Profile the ShadowCaster pass in RenderDoc/PIX and confirm tiny non-silhouette clutter and out-of-range props are excluded from shadow draws.

### Depth Pre-Pass (Z-Prepass)
- **Plain English**: Drawing an ultra-fast blank "distance blueprint" of solid walls and objects first, so when the engine paints expensive skin, hair, and brick materials next, it skips any pixel hidden behind a wall — never wasting work on pixels you can't see.
- **Aliases**: Z-prepass, depth priming, early depth pass, Z-only pass
- **Common Symptoms**: Standing inside a detailed city street looking at overlapping buildings makes GPU time spike even with few lights
- **Example Prompt**: Enable a depth pre-pass on desktop PCs so complex materials behind walls are skipped before shading, while letting mobile TBDR chips rely on built-in hidden-surface removal.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Enable Depth Priming (Z-Prepass) on Desktop/Console IMR GPUs when opaque fragment shaders are heavy (AnimeFace, SSS, multi-layer terrain) and opaque overdraw exceeds > 1.5×. On Mobile TBDR GPUs (Apple GPU HSR, Adreno LRZ, Mali FPK), benchmark carefully or leave m_DepthPrimingMode = 0 because TBDR hardware already performs Hidden Surface Removal on-chip and an explicit Z-Prepass doubles vertex-tiling work!
- **Tradeoff**: saves heavy pixel shading on desktop IMR vs. extra vertex pass cost on mobile TBDR.
- **Verification**: Benchmark GPU frame time with Z-Prepass toggled on desktop IMR vs mobile TBDR to confirm overdraw savings exceed extra vertex cost.

### Opaque Pass
- **Plain English**: The main drawing phase for everything completely solid — walls, cobblestones, wooden chairs, clothes, and characters — drawn nearest-first so closer walls immediately block wasted painting behind them.
- **Aliases**: solid geometry pass, opaque base pass, front-to-back pass
- **Common Symptoms**: Solid objects shouldn't be slowing down simple rooms — why is GPU work higher than expected?
- **Example Prompt**: Organize solid buildings, furniture, and characters into a clean nearest-first drawing order with no hidden cutout slowdowns so the graphics card skips everything blocked behind solid walls.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Sort opaque draws front-to-back (maximizing hardware Early-Z / TBDR Hidden Surface Removal), keep opaque shaders strictly free of clip()/discard (which disables Early-Z/FPK on Mali/Adreno/Apple TBDR — enforced by python scripts/shader_vfx_pipeline.py audit-shader), and maximize SRP Batcher / PSO material grouping.
- **Tradeoff**: moving cutout foliage out of Opaque into dedicated Alpha-Test queue keeps solid walls at peak Early-Z speed.
- **Verification**: Inspect opaque draw order in RenderDoc to verify front-to-back sorting and confirm zero clip()/discard calls inside the main opaque shader pass.

### Transparent Pass
- **Plain English**: The delicate second phase drawn after solid objects for anything you can see through — glass jars, water, lace veils, sheer eyeshadow shimmer, smoke, and light shafts — layered carefully from farthest to closest so everything mixes cleanly.
- **Aliases**: translucent pass, alpha pass, back-to-front pass, glass and VFX pass
- **Common Symptoms**: A glass vase behind a window keeps popping in front of the window!; Smoke particles vanish awkwardly behind water or sheer curtains; Looking through two windows tanks frame rate
- **Example Prompt**: Order the see-through layers cleanly — water first, then glass bottles and sheer fabrics, then floating sparkles on top — so glass jars stop popping weirdly in front of windows.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Sort transparent renderers back-to-front by pivot/bounds, split large intersecting transparent surfaces (e.g., separate inside/outside glass domes or split canal water chunks), enforce ZWrite Off for soft alpha-blended VFX/glass while using explicit render-queue tiers (2900 water -> 3000 glass/lace -> 3100 VFX/sparks -> 3200 foreground UI/FX), and cap transparent overdraw <= 2×–3× on mobile TBDR (<= 4× desktop combat).
- **Tradeoff**: per-object back-to-front sorting fails when two concave transparent meshes interpenetrate (requires mesh splitting, Alpha-to-Coverage, or OIT).
- **Verification**: Tilt the camera behind the glass shelves — do all the layers stay in the right front-to-back order?

### Alpha Blending
- **Plain English**: Smoothly mixing a see-through surface — like tinted lip gloss, frosted glass, soft dust beams, or wispy smoke — with whatever sits behind it at any percentage from 1% whisper-thin to 99% nearly solid.
- **Aliases**: soft transparency, smooth opacity, premultiplied alpha, translucent blending
- **Common Symptoms**: The lace trim / wispy smoke / sheer veil has harsh crunchy edges instead of fading smoothly; Dark smoke looks washed-out grey/white when glowing sparks overlap it
- **Example Prompt**: Switch the sheer fabrics, wispy smoke, and glossy tints to smooth layered blending so edges feather gently with no harsh fringe halos or washed-out smoke.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Prefer Premultiplied Alpha (Blend One OneMinusSrcAlpha) for VFX/smoke/cosmetics so dark pigment and bright emissive shimmer coexist cleanly in one pass without dark fringe halos or additive washout; restrict full-screen soft alpha blends on Mobile TBDR to <= 2×–3× overdraw and apply camera near-plane fade (>= 0.5 m).
- **Tradeoff**: disables Early-Z depth writes and requires back-to-front sorting.
- **Verification**: Compare overlapping cutouts; Look closely at the veil edges and candle smoke — do they blend softly over both light and dark walls?

### Alpha Clipping / Alpha Test
- **Plain English**: A crisp "cookie-cutter" transparency mode where every pixel is either 100% solid or 100% gone — perfect for leaves, eyelashes, wrought-iron fences, and lace embroidery because pieces never pop out of order and can cast sharp shadows.
- **Aliases**: alpha clipping, alpha test, alpha cutout, masked opacity, alpha-to-coverage
- **Common Symptoms**: Tree leaves and eyelashes keep sorting backwards through each other!; Cutout tree leaves look super thin and vanish in the distance!; Why are dense bushes slowing down mobile phones?
- **Example Prompt**: Set eyelashes, lace cutouts, and tree leaves to crisp cutout transparency with thickness-preserving distance scaling so they never pop out of order, cast clean shadows, and stay full-bodied even from across the street.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Use Alpha Clipping (clip(alpha - cutoff)) strictly in dedicated AlphaTest queue (2450) — NEVER inside general Opaque pass on TBDR (shader_vfx_pipeline.py audit-shader flags opaque discard); trim foliage/card meshes tightly around opaque pixels to kill empty-corner waste (49.6% overdraw reduction via DP 8-strip cutouts); pair with Alpha-to-Coverage (MSAA) for silky anti-aliased leaf/lash edges and Alpha-Weighted Mip Scaling (e.g., SGMaka AlphaWeightedMipDownsample.shader) so distant foliage/lashes never thin out and vanish.
- **Tradeoff**: harsh aliased edge without MSAA/A2C or TAA; breaks Early-Z on affected pixels.
- **Verification**: Compare overlapping cutouts; Step back from the trees and check close-up lashes — crisp with no popping?

### Order-Independent Transparency (OIT)
- **Plain English**: A smart graphics technique that mixes tangled see-through layers — like overlapping sheer ribbons, multi-strand hair, and nested glass bottles — cleanly in the right visual order automatically without flickering when you spin the camera.
- **Aliases**: OIT, weighted blended OIT, sorting-free transparency, per-pixel transparency
- **Common Symptoms**: Whenever I spin the camera around a character with sheer layered tulle skirts or translucent hair ribbons; the layers keep snapping in front of and behind each other!
- **Example Prompt**: Fix the snapping sheer skirt and glass layers by switching overlapping translucent pieces to order-safe layering so spinning 360 degrees around the character never flips back layers in front of front layers.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Evaluate cost-matched OIT: Weighted Blended OIT (McGuire & Bavoil) (2 accumulation buffers RGBA16F + R8) for affordable cross-platform tangled glass/FX, or K-Buffer / Per-Pixel Linked Lists / Stochastic Alpha Hashing + TAA for desktop hero translucent hair/tulle; on Mobile TBDR where multi-layer OIT buffers bust bandwidth, solve structurally via Alpha-to-Coverage cutouts, Dithered Alpha + TAA, or front/back sub-mesh splits (RenderQueue offset).
- **Tradeoff**: extra render targets / memory bandwidth or slight dither noise under motion.
- **Verification**: Reverse draw order and compare; Orbit all the way around the outfit — does every sheer layer stay stable?

### Overdraw
- **Plain English**: Painting the exact same pixel on your screen 5, 10, or 20 times in a single frame because invisible transparent borders of grass blades, clouds, sparkles, or UI boxes are stacked on top of each other — quietly choking phones and laptops.
- **Aliases**: pixel overdraw, transparent overdraw, fill-rate bottleneck, stacked transparent layers
- **Common Symptoms**: Frame rate drops like a rock whenever I walk into tall grass, stand near smoke, or open a fancy particle burst!; My phone gets super hot and lags when looking at trees
- **Example Prompt**: Trim away the invisible empty glass margins around grass, leaves, and sparkle effects and make nearby particles fade smoothly before filling the lens, cutting wasted screen repainting by more than half.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Audit Overdraw Heatmap view mode (RenderDoc / Unity Scene Overdraw / Unreal Shader Complexity): trim empty alpha corners on foliage cards and particle quads (tight 6–8 vertex cutouts or DP 8-strip foliage impostors), cap combat VFX overdraw <= 4× desktop / <= 2×–3× mobile TBDR, enforce camera near-plane particle fade (0.5–1.5 m), disable invisible empty UI Image/Raycast fullscreen panels, and verify with scripts/shader_vfx_pipeline.py audit-vfx-budget + mobile_release_pipeline.py audit-mobile-soak.
- **Tradeoff**: trimming tight card polygons adds a handful of cheap vertices to slash massive expensive pixel fill.
- **Verification**: Inspect overdraw heatmap; Walk right into the garden bushes and trigger sparkles — does the phone stay cool and smooth?

## Culling & Optimization

### Frustum Culling
- **Plain English**: Automatically skipping everything behind your back or off the left and right edges of your screen so the engine only spends effort drawing what your camera is actually looking at.
- **Aliases**: camera view culling, offscreen culling, view-cone culling
- **Common Symptoms**: A tall animated banner or big curved prop suddenly blinks out of existence right at the edge of my screen!; Why is the game still slow when I stare at a blank wall?
- **Example Prompt**: Expand the visibility safety boxes on swaying banners and animated hair so they never blink out early at the edge of your screen, while keeping everything behind the camera cleanly skipped.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Keep automatic Frustum Culling active on all renderers; fix edge pop-out bugs by expanding localBounds / Bounds on vertex-displaced shaders (wind sway, cloth, skinned hair, GPU particles) so conservative bounding boxes never leave the frustum while displaced geometry is still onscreen. Remember Frustum Culling alone does NOT skip objects in front of you hidden behind a wall (that requires Occlusion Culling).
- **Tradeoff**: overly inflated bounds defeat culling efficiency; undersized bounds cause edge pop-out.
- **Verification**: Compare against unculled views; Slowly pan past the tall flags — do they stay solid all the way off the screen edge?

### Occlusion Culling
- **Plain English**: Smartly skipping whole rooms, alleys, and props that are sitting right in front of you behind a solid building or closed wall — so standing inside your cozy parlour doesn't waste time drawing the entire village market outside.
- **Aliases**: hidden-object culling, visibility culling, behind-wall culling
- **Common Symptoms**: I'm just standing inside a small closed room, why is the frame rate just as heavy as standing on a hill overlooking the whole town?!; When I whip the camera around a corner, a building blinks in for a split second
- **Example Prompt**: Mark the solid building shells as vision blockers (keeping glass windows transparent) so standing inside the parlour skips drawing the hidden streets outside.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Configure baked Umbra Occlusion Culling (Unity static occluders/occludees with accurate Smallest Occluder = 2–4 m, marking glass windows as non-occluders!), Godot 4.7 OccluderInstance3D box/quad shells inside walls, or GPU Hi-Z Occlusion Culling (UE 5.9 / Unity 6 GPU Resident Drawer on Desktop). Always validate fast corner-turns (180° whip pan) to catch 1-frame pop-in false rejections.
- **Tradeoff**: baked occlusion takes memory + setup; conservative bounds prevent visible pop-in.
- **Verification**: Compare against unculled views; Walk inside and whip the camera around — does frame rate jump up with zero buildings blinking late around corners?

### Backface Culling
- **Plain English**: Skipping the hidden inside faces of solid closed objects (like the hollow inside of a stone wall or teapot) — instantly cutting geometry work roughly in half, though single-sheet paper items like curtains, leaves, and dress hems need both sides turned on so they don't go invisible from behind.
- **Aliases**: back-face culling, one-sided polygon culling, winding-order culling
- **Common Symptoms**: Half of my character's skirt hem / ribbon / curtain / leaf turns invisible when I look at it from behind!; This 3D building looks inside-out like you can see right through the front wall!
- **Example Prompt**: Fix the flipped surface directions on the building wall and turn on two-sided drawing strictly for thin ribbons, dress hems, and leaves so nothing turns invisible from behind while keeping solid walls fast.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Keep Cull Back enabled on all solid watertight meshes (saves ~50% triangle rasterization); enable Cull Off (Double-Sided with VFACE/IsFrontFace normal flip!) ONLY on truly paper-thin single-sheet surfaces (ribbons, lace trim, leaves, open hems). Catch inside-out normals automatically before engine import via global blender-asset-qa (qa_check.py, < 3.0/10 hard cap in scripts/grading_rubric.py).
- **Tradeoff**: turning Cull Off globally doubles fragment cost and breaks shadow bias assumptions.
- **Verification**: Orbit behind the character's skirt and doorway — do all surfaces stay solid?

### Hi-Z Culling
- **Plain English**: Using a fast, progressively zoomed-out summary of the previous frame's distance map directly on the graphics card so thousands of props hidden behind hills, buildings, or big trucks get tossed out in a fraction of a millisecond without asking the CPU.
- **Aliases**: HZB, Hierarchical Z-buffer, GPU occlusion culling, depth-pyramid culling
- **Common Symptoms**: Even with regular culling; huge open-world streets with thousands of dynamic props and NPCs still bog down the CPU
- **Example Prompt**: On desktop PCs, enable GPU-side depth-pyramid hiding so the graphics card skips thousands of hidden street props behind buildings automatically without waiting on the CPU, with a quick safety check so nothing blinks late when turning corners.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Enable GPU Hi-Z / HZB occlusion culling on Desktop/Console (UE 5.9 HZB, Unity 6 GPU Resident Drawer + m_GPUResidentDrawerEnableOcclusionCullingInCameras = 1 on Desktop High, custom Compute Hi-Z pyramid with max-depth mip chain + two-phase disocclusion re-test to avoid 1-frame pop-in on rapid camera cuts). Keep disabled on Mobile Low-Tier (URP_Android_LowTier where baked Umbra/Portal culling is lighter).
- **Tradeoff**: 1-frame reprojection latency unless paired with a two-phase re-check pass.
- **Verification**: Pan rapidly past tall occluders in an occlusion-debug view and confirm hidden geometry is culled with zero one-frame pop-in lag.

### Portal Culling
- **Plain English**: Treating enterable rooms and hallways like connected boxes with invisible "peek-through windows" at every doorway and window — so if a door is closed or you can't see through the doorway, nothing inside the next room is drawn at all.
- **Aliases**: room-and-portal culling, doorway culling, interior sector visibility
- **Common Symptoms**: We have 15 enterable shops and cottages in one seamless village — how do we keep frame rate smooth without loading screens when walking indoors?
- **Example Prompt**: Set up smart doorway visibility zones for every enterable shop so all the tiny jars, furniture, and cosmetics inside a shop are completely skipped while you're outside on the street, then appear seamlessly as you approach the door with zero loading screens.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Partition seamless interior-to-exterior buildings (SGMaka enterable village shops & parlour!) into Room Sectors + Doorway/Window Portals (or distance/occlusion trigger volumes + opaque closed-door occluders), unloading/culling interior micro-clutter (bottles, compacts, furniture) whenever the player is outside and the shop portal frustum is closed/occluded.
- **Tradeoff**: requires disciplined interior/exterior prefab hierarchy; guarantees crisp zero-loading-screen traversal on mobile 8 GB / 600 MB VRAM ceilings.
- **Verification**: Stand outside a closed doorway in wireframe/stats view to verify interior props are culled until sightlines open through the portal.

### Level of Detail (LOD)
- **Plain English**: Keeping 3 or 4 versions of each 3D building, tree, or character — super detailed up close, simpler mid-range, and ultra-lightweight far away — and smoothly swapping them as you walk closer or farther so distant objects don't waste detail you couldn't see anyway.
- **Aliases**: LOD, LOD0-LOD3, distance detail levels, mesh simplification
- **Common Symptoms**: Standing on a hill looking at the village drops FPS hard; Trees and rooftops visibly snap and morph abruptly as I walk toward them!
- **Example Prompt**: Generate smooth close, mid, and far detail tiers for buildings and trees with gentle fade transitions between them so distant rooftops run lightweight while never noticeably snapping as you walk closer.
- **Owning Roles**: `technical_artist`, `environment_artist`, `game_programmer`
- **Guidance**: Author LOD0 -> LOD1 (50%) -> LOD2 (25%) -> LOD3/Cull (10%) chains via gltfpack -si R -se 0.02 -slb (preserving borders/seams and -kn -km -ke) or Blender decimate with preserved sharp creases; enable Dithered LOD Cross-Fade (m_EnableLODCrossFade = 1) to hide transition pops; calibrate screen-height thresholds (LOD0 > 40%, LOD1 > 18%, LOD2 > 7%, Cull < 1.5%). Audit silhouette stability across sweep distances.
- **Tradeoff**: extra disk/memory for extra mesh levels (~+33%) and brief alpha-dither cost during crossfade windows.
- **Verification**: Sweep transition distances; Walk down the main road watching the far roofs — do the transitions stay invisible?

### Hierarchical LOD (HLOD)
- **Plain English**: Merging an entire distant street block, cluster of houses, and its signs into one single lightweight proxy model with one combined texture once you're far away — keeping sweeping scenic overlooks silky smooth.
- **Aliases**: HLOD, merged skyline proxies, distant town chunks, cluster LOD
- **Common Symptoms**: The village runs great up close; but from the train overlook or hilltop vista the whole screen stutters because there are thousands of tiny roofs and props!
- **Example Prompt**: Merge distant village blocks into single lightweight skyline proxies when viewed from far overlooks, cutting hundreds of separate building draws down to a handful while preserving the exact rooftop silhouettes.
- **Owning Roles**: `technical_artist`, `environment_artist`, `game_programmer`
- **Guidance**: Group spatially partitioned world cells (64×64 m or 128×128 m village districts) into baked HLOD proxy meshes (1 draw call + 1 merged 1024 px atlas per district) triggered past 60–120 m, replacing hundreds of individual modular building + prop draw calls simultaneously. Validate skyline silhouette parity via diff-frames from every elevated vantage point.
- **Tradeoff**: offline bake time + extra proxy disk storage; requires re-bake when district layouts change.
- **Verification**: Compare skyline and submissions; Stand at the hilltop vista — does the camera pan smoothly while the town skyline still looks identical?

### Impostors / Billboards
- **Plain English**: Replacing super-far-away trees, bushes, or crowds with clever flat "cardboard cutouts" — or smart multi-angle photo cards that seamlessly rotate to match your viewing angle — so you can have a lush forest of 10,000 trees at a fraction of the cost.
- **Aliases**: impostors, billboards, octahedral impostors, distant tree cards, flat sprite proxies
- **Common Symptoms**: Our forest hillside tanks frame rate!; Far-away trees look like flat spinning paper cutouts when I look down from a hill!
- **Example Prompt**: Swap distant hillside trees to multi-angle photo proxies shaped tightly around each tree canopy so the forest stays lush from high hills and low roads alike with zero spinning cardboard look and huge frame-rate gains.
- **Owning Roles**: `technical_artist`, `environment_artist`
- **Guidance**: Replace single spinning billboards (which collapse from elevated viewpoints) with Hemi-Octahedral Impostors (12×12 = 144 baked upper-hemisphere orthographic views, 3 vertical-strip atlases Color / Normal+Depth / Baked Light, DP-optimized 8-strip silhouette meshes cutting transparent overdraw ~49.6%, plus 8 45°-azimuth shadow cards — full spec in .agents/skills/technical-artist/references/foliage-impostor-optimization.md). Orbit transition boundaries to verify zero popping.
- **Tradeoff**: tiny memory cost for 3 atlases vs. massive triangle & draw-call savings across vistas.
- **Verification**: Orbit transition boundaries; Pan across the distant hills — do the trees blend smoothly with nearby ones?

### Draw Calls
- **Plain English**: Each individual "hey graphics card, draw this piece with this paint!" instruction the CPU sends every frame — too many tiny separate instructions create a traffic jam on the CPU even if the graphics card itself is barely breaking a sweat.
- **Aliases**: draw submissions, render calls, batch count, CPU render submissions
- **Common Symptoms**: Lowering screen resolution didn't speed the game up at all!; Putting lots of small decorative bottles, flower pots, and fence posts in one room makes FPS plummet
- **Example Prompt**: Combine repeated decorative props and shared materials so the game sends far fewer separate drawing instructions per frame, clearing up the CPU traffic jam inside busy rooms.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Enforce strict per-target Draw Call ceilings (<= 2,000 Desktop High, <= 750 Mobile Floor, <= 350 Android Low-Tier per SGMaka / mobile-game-production budgets): enable SRP Batcher (m_UseSRPBatcher = 1), merge shared materials via Texture Atlasing / Trim Sheets, GPU Instance repeated props/foliage, and Static Batch immovable architectural kits. Profile via Frame Debugger / RenderDoc / gltfpack -r report.json.
- **Tradeoff**: aggressive merging reduces culling granularity (huge merged chunks cannot be frustum-culled piecewise).
- **Verification**: Compare draw counts and CPU time; Walk into the fully decorated parlour — does the frame rate feel noticeably snappier?

### Static Batching
- **Plain English**: Gluing together nearby immovable objects that share the same material — like cobblestone pavers, market stalls, and wall trims — into one bigger shared bundle so the graphics card draws them in a single quick gulp instead of dozens of tiny steps.
- **Aliases**: static mesh batching, combined static geometry, static draw merging
- **Common Symptoms**: Our town street has 500 individual stone blocks and trims using the same material; and frame rate crawls
- **Example Prompt**: Group immovable wall trims and architectural moldings inside each city block into shared bundles so the engine draws whole facades in one pass instead of hundreds of separate ticks, while keeping memory lean.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Mark immovable architectural pieces Batching Static sharing unified trim/atlas materials (Unity) or merge per spatial streaming cell (16–32 m chunks, never whole-level merges that break Frustum/Occlusion Culling or inflate vertex-buffer RAM). Avoid Static Batching on identically repeated objects like 500 identical cobblestones or trees — use GPU Instancing instead to avoid duplicating vertex memory 500×.
- **Tradeoff**: duplicates transformed vertex buffers in RAM per batched instance; incompatible with moving objects.
- **Verification**: Inspect draw-call counts and static batch vertex memory in the profiler on a dense modular street to confirm batching cuts draw calls without blowing memory.

### Dynamic Batching
- **Plain English**: An automatic on-the-fly bundler that scoops up tiny moving meshes (like coins, petals, or small loose buttons) on the CPU each frame to draw them together — helpful on simple old setups, though modern games usually prefer SRP Batcher or GPU Instancing so the CPU doesn't work overtime.
- **Aliases**: runtime small-mesh batching, CPU dynamic batching, tiny-prop batching
- **Common Symptoms**: Should we turn on Dynamic Batching for all our moving props?; CPU render-thread time spiked after enabling dynamic batching!
- **Example Prompt**: Instead of making the CPU bundle tiny moving objects from scratch every frame, route them through the graphics card's modern fast-batching path so both the CPU and GPU stay relaxed.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Keep m_SupportsDynamicBatching = 0 in modern Unity 6 URP projects where SRP Batcher (m_UseSRPBatcher = 1) + GPU Instancing dominate (Dynamic Batching costs CPU vertex-transform time every frame, only fits < 300 vertex meshes, and conflicts with SRP Batcher!). Reserve dynamic batching solely for legacy non-SRP tiny-quad systems (e.g., procedural UI/2D particle quads without instancing).
- **Tradeoff**: CPU vertex-copy overhead frequently outweighs draw-call savings on modern silicon.
- **Verification**: Profile small moving props in the frame debugger to confirm qualifying low-vertex meshes batch automatically without excessive CPU transform overhead.

### GPU Instancing
- **Plain English**: Telling the graphics card "here is ONE flower, ONE fence post, or ONE cobblestone — stamp 2,000 copies of it across this meadow with slightly different sizes and colors in a single instant!
- **Aliases**: hardware instancing, InstancedMesh, MultiMesh, ISM/HISM, per-instance rendering
- **Common Symptoms**: Our garden full of flowers, grass tufts, and repeating fence posts makes frame rate crawl!; I want lush flowerbeds and forests without killing mobile performance
- **Example Prompt**: Convert the garden flowers, grass tufts, and repeating street posts to single-command stamping with subtle per-flower size and color variation, dropping hundreds of draw steps down to one while keeping the garden looking lush and varied.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Route repeated meshes through Graphics.RenderMeshInstanced / GPU Resident Drawer (Unity 6), MultiMeshInstance3D (Godot 4.7 — note fragment() MODEL_MATRIX quirk: pass per-instance transform from vertex() via varying!), ISM/HISM (UE 5.9), or THREE.InstancedMesh / BatchedMesh (Three.js r187). Use per-instance buffers (tint, swayPhase, scale) so fields never look like identical clones.
- **Tradeoff**: all instances share one mesh/material state; individual instances need GPU frustum/Hi-Z culling or chunking for huge worlds.
- **Verification**: Compare draw-call count and GPU frame time on 1,000+ repeated foliage/prop instances against uninstanced draws while verifying per-instance color/scale variation.

### Texture Atlasing
- **Plain English**: Packing lots of smaller textures — like wooden trims, window latches, icons, makeup pan labels, or flower petals — neatly onto one bigger sticker sheet so the graphics card doesn't have to keep swapping picture files mid-frame.
- **Aliases**: texture atlas, trim sheet packing, combined material sheet, uv atlas
- **Common Symptoms**: Opening the makeup inventory or looking at a cluttered vanity shelf with 30 different little jars causes stutters; Why are there thin dark or colored lines bleeding along the edges of our UI icons and modular tiles?
- **Example Prompt**: Pack the matching shop props and UI icons onto shared sticker sheets with protective color margins around each tile so menus open smoothly and no weird edge lines bleed when zoomed out.
- **Owning Roles**: `technical_artist`, `environment_artist`
- **Guidance**: Combine prop/UI/trim textures into Power-of-Two (1024/2048) atlases (SpriteAtlas / Trim Sheets / ORM packed) with >= 4–8 px dilated gutter padding (or edge-pixel bleeding) to prevent mipmap color bleed across neighboring sub-textures. Verify with python scripts/visual_pipeline.py audit-image --check-pot and audit-sprite (zero fringe/bleed).
- **Tradeoff**: sub-textures inside an atlas cannot natively hardware-tile (WRAP) without shader fractional-UV math + manual derivative gradients (ddx/ddy).
- **Verification**: Check the compact shelves and icons — crisp and smooth?

### Mipmapping
- **Plain English**: Saving a neat ladder of progressively smaller copies of every texture (full-size, half-size, quarter-size...) so detailed brick patterns, fabric weaves, and lace look silky smooth from far away instead of sparkling like TV static.
- **Aliases**: mip maps, mipmaps, mipmap pyramid, distance texture filtering
- **Common Symptoms**: Distant cobblestone roads, striped wallpapers, and fine lace fabrics sparkle, shimmer, and crawl like ants when I walk!; Distant textures look grainy and noisy
- **Example Prompt**: Enable properly filtered distance copies for the cobblestone, wallpaper, and fabric textures — with coverage protection on fine leaves and lashes — so distant patterns look smooth and calm instead of shimmering like TV static as you move.
- **Owning Roles**: `technical_artist`, `environment_artist`
- **Guidance**: Enable linear/sRGB-correct Mipmap generation on ALL 3D world textures (trilinear filtering, KTX2 pre-baked mips via gltfpack -tc color -tu normal,attrib, Kaiser/Lanczos filter + Alpha-Weighted Mip Downsampling for foliage/lash cutouts so alpha coverage stays intact across mips, and Roughness-from-Normal-Variance mip baking to kill specular aliasing!). Disable mipmaps ONLY on pixel-exact 2D UI sprites (Canvas icons) where blur is unwanted.
- **Tradeoff**: +33% texture VRAM footprint — virtually always mandatory in 3D for both visual stability AND GPU texture-cache speed.
- **Verification**: Inspect receding checkerboard; Walk down the cobbled street — is the crawling shimmer gone?

### Anisotropic Filtering
- **Plain English**: Keeping floors, cobblestone roads, carpets, and walls razor sharp when you look along them at a shallow grazing angle instead of turning into a blurry smear ten feet ahead of your shoes.
- **Aliases**: aniso, AF 8x/16x, angled texture sharpening, texture anisotropy
- **Common Symptoms**: Cobblestone streets and wooden floors turn into blurry soup just a few steps ahead of my character!; Walls look super blurry when I stand close and look down a hallway
- **Example Prompt**: Turn on angled surface sharpening (8× desktop / 4× mobile) so cobblestones, rugs, and hallway walls stay crisp all the way down the street instead of turning into a blurry smear a few steps ahead.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Enforce 8×–16× Anisotropic Filtering on Desktop/Console and 4× Anisotropic Filtering on Mobile Floor (2× Low-Tier) for floors, roads, terrain, rugs, and trim sheets (Texture.anisotropicFiltering, anisoLevel = 8, renderer.capabilities.getMaxAnisotropy() in Three.js). Very low modern GPU cost on tiled caches relative to its huge perceptual sharpness boost.
- **Tradeoff**: minor extra texture-sampler latency on extreme low-end mobile chips if set to 16× universally.
- **Verification**: Inspect grazing ground textures; Look down the road in front of your character — can you still see crisp stone seams far ahead?

### Virtual Texturing / Megatexture
- **Plain English**: Instead of loading giant 4K textures for an entire open-world valley into memory all at once, the engine slices them into tiny smart tiles and streams in only the exact microscopic patches currently visible on your screen.
- **Aliases**: virtual texturing, SVT, RVT, sparse textures, megatexture, texture streaming pages
- **Common Symptoms**: Our open-world terrain and unique painted buildings ran out of video memory and crashed on 8 GB laptops / phones!; Textures stay blurry for a second right after I spin around fast
- **Example Prompt**: Set up smart tile-by-tile texture streaming (or lightweight shared trim sheets where faster) so detailed landscapes fit comfortably inside laptop and phone memory without crashing, tuned so textures stay crisp even when you turn quickly.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Use Streaming Virtual Texturing (SVT) for ultra-high unique texture budgets (UDIM hero buildings/terrain) and Runtime Virtual Texturing (RVT) (UE 5.9) to bake expensive multi-layer terrain/decal blends into cached virtual pages. Enforce tile-cache residency budgets and mip-bias safety so rapid 180° turns don't expose blank/blurry page faults; for stylized mobile worlds (SGMaka), prefer Trim Sheets + Tileable Atlases + KTX2/ASTC over VT unless VRAM truly exceeds 900 MB mobile / 2.4 GB M2 limits.
- **Tradeoff**: indirection texture lookup cost + momentary pop-in on slow storage/rapid camera cuts.
- **Verification**: Whip-pan the camera rapidly across high-res tiled terrain and inspect page residency to confirm zero visible low-mip popping or tile stalls.

### Nanite / Virtualized Micropolygon Geometry
- **Plain English**: Unreal Engine's automatic super-geometry system that breaks film-quality multi-million-triangle statues and rocks into tiny pixel-sized clusters and streams just enough detail for your screen resolution — eliminating manual LOD popping on modern PCs and consoles.
- **Aliases**: Nanite, virtualized geometry, meshlets, micropolygon rendering, auto-LOD clusters
- **Common Symptoms**: We imported a sculpted statue with millions of triangles in Unreal and don't want visible LOD popping as you walk up to it; Can we use Nanite-like detail in Unity or mobile phones?
- **Example Prompt**: Enable Nanite automatic pixel-scale detail streaming on Unreal desktop/console so sculpted statues stay crisp with zero LOD popping, and pair Unity/mobile targets with baked normals and smooth fading LOD tiers.
- **Owning Roles**: `technical_artist`, `environment_artist`, `game_programmer`
- **Guidance**: In UE 5.9, enable Nanite on rigid/modular architecture, rocks, and hero static props (respecting Nanite restrictions: avoid non-opaque/masked heavy foliage overdraw without Nanite Foliage / Preserve Area tuning, check mobile SM6/hardware requirements). In Unity 6 (SGMaka) / Godot 4.7 / Three.js, there is NO drop-in UE Nanite — translate the user's goal ("film-grade silhouette without LOD pop") into GPU Resident Drawer + LOD0–LOD3 with Dithered Cross-Fade + Normal/Curvature Baking + Hemi-Octahedral Impostors (gltfpack -si).
- **Tradeoff**: Nanite requires DX12/Vulkan SM6 hardware and significant disk space; unsuitable for Android/iOS TBDR low-tier targets.
- **Verification**: Compare Nanite wireframe clusters and silhouette quality from 1 m to 200 m against LOD meshes while confirming zero alpha-masked fallback artifacts.

## Studio Core (Performance)

### Percentile frame times (p99 / 1 % lows)
- **Plain English**: Track tail frame times
- **Aliases**: p99, 1 percent lows
- **Common Symptoms**: average fps hides drops
- **Example Prompt**: Address Percentile frame times (p99 / 1 % lows) so the player sees clean results verified by: Repeat identical traversal and compare p99.
- **Owning Roles**: `game_programmer`, `technical_artist`
- **Guidance**: Track tail frame times
- **Tradeoff**: long samples
- **Verification**: Repeat identical traversal and compare p99

### Bandwidth-bound / fill-rate-bound
- **Plain English**: Measure pixel traffic
- **Aliases**: fill rate bound, bandwidth bound
- **Common Symptoms**: resolution tanks fps
- **Example Prompt**: Address Bandwidth-bound / fill-rate-bound so the player sees clean results verified by: Sweep target size and formats.
- **Owning Roles**: `game_programmer`, `technical_artist`
- **Guidance**: Measure pixel traffic
- **Tradeoff**: counter availability
- **Verification**: Sweep target size and formats

### State changes
- **Plain English**: Sort compatible states
- **Aliases**: render state switches
- **Common Symptoms**: pipeline switches dominate
- **Example Prompt**: Address State changes so the player sees clean results verified by: Count state binds.
- **Owning Roles**: `technical_artist`
- **Guidance**: Sort compatible states
- **Tradeoff**: sorting cost
- **Verification**: Count state binds

### GPU-driven rendering
- **Plain English**: Move visibility lists to GPU
- **Aliases**: gpu culling
- **Common Symptoms**: cpu submission bottleneck
- **Example Prompt**: Address GPU-driven rendering so the player sees clean results verified by: Compare visible sets and frame cost.
- **Owning Roles**: `technical_artist`
- **Guidance**: Move visibility lists to GPU
- **Tradeoff**: buffer complexity
- **Verification**: Compare visible sets and frame cost

### Indirect draws
- **Plain English**: Generate draw arguments on GPU
- **Aliases**: indirect rendering
- **Common Symptoms**: draw count stalls
- **Example Prompt**: Address Indirect draws so the player sees clean results verified by: Validate zero and maximum counts.
- **Owning Roles**: `technical_artist`
- **Guidance**: Generate draw arguments on GPU
- **Tradeoff**: debug complexity
- **Verification**: Validate zero and maximum counts

### Asset compression (texture, mesh)
- **Plain English**: Choose formats by error budget
- **Aliases**: texture compression, mesh compression
- **Common Symptoms**: assets too large
- **Example Prompt**: Address Asset compression (texture, mesh) so the player sees clean results verified by: Measure bytes and visual error.
- **Owning Roles**: `technical_artist`
- **Guidance**: Choose formats by error budget
- **Tradeoff**: decode cost
- **Verification**: Measure bytes and visual error

### Shader precompilation / pipeline cache
- **Plain English**: Warm common pipelines
- **Aliases**: shader precompilation, pipeline cache
- **Common Symptoms**: first use hitch
- **Example Prompt**: Address Shader precompilation / pipeline cache so the player sees clean results verified by: Compare first and second runs.
- **Owning Roles**: `technical_artist`
- **Guidance**: Warm common pipelines
- **Tradeoff**: startup time
- **Verification**: Compare first and second runs

### Shader permutations
- **Plain English**: Strip impossible combinations
- **Aliases**: shader variants
- **Common Symptoms**: shader build explosion
- **Example Prompt**: Address Shader permutations so the player sees clean results verified by: Exercise supported material matrix.
- **Owning Roles**: `technical_artist`
- **Guidance**: Strip impossible combinations
- **Tradeoff**: missing variants
- **Verification**: Exercise supported material matrix

### Register pressure / occupancy
- **Plain English**: Shorten register lifetimes
- **Aliases**: register pressure, occupancy
- **Common Symptoms**: low gpu occupancy
- **Example Prompt**: Address Register pressure / occupancy so the player sees clean results verified by: Inspect spills and wave occupancy.
- **Owning Roles**: `technical_artist`
- **Guidance**: Shorten register lifetimes
- **Tradeoff**: recomputation
- **Verification**: Inspect spills and wave occupancy

### Time slicing / amortization
- **Plain English**: Spread bounded work across ticks
- **Aliases**: time slicing, amortization
- **Common Symptoms**: periodic cpu spikes
- **Example Prompt**: Address Time slicing / amortization so the player sees clean results verified by: Measure peak work and completion.
- **Owning Roles**: `game_programmer`
- **Guidance**: Spread bounded work across ticks
- **Tradeoff**: stale results
- **Verification**: Measure peak work and completion

### Variable rate shading (VRS)
- **Plain English**: Shade low detail regions coarsely
- **Aliases**: vrs, variable rate shading
- **Common Symptoms**: peripheral shading expensive
- **Example Prompt**: Address Variable rate shading (VRS) so the player sees clean results verified by: Inspect text and motion at reduced rates.
- **Owning Roles**: `technical_artist`
- **Guidance**: Shade low detail regions coarsely
- **Tradeoff**: edge artifacts
- **Verification**: Inspect text and motion at reduced rates

### Thermal throttling
- **Plain English**: Scale load before sustained heating
- **Aliases**: thermal limits
- **Common Symptoms**: fps drops after minutes
- **Example Prompt**: Address Thermal throttling so the player sees clean results verified by: Run a device soak and log clocks.
- **Owning Roles**: `technical_artist`
- **Guidance**: Scale load before sustained heating
- **Tradeoff**: lower fidelity
- **Verification**: Run a device soak and log clocks
