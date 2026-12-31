# Group 03: Shaders, Materials & Textures

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **61**.

## Shader Stages & Types

### Vertex Shader
- **Plain English**: The invisible stage that places and nudges every corner point of a 3D shape before it gets painted—used to make grass sway, water ripple, or banners billow without heavy animation files.
- **Aliases**: vert stage, vertex program, corner mover
- **Common Symptoms**: Make the grass and banners sway gently in the wind without lagging; Why does the whole tree bend as one stiff stick?; Make the potion surface ripple
- **Example Prompt**: Make the foliage and cloth bend smoothly directly on the graphics card so hundreds of them sway in the wind with almost no slowdown.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Offload low-frequency geometric motion to vertex stage (WPO / VERTEX offset); pass MODEL_MATRIX via varying in Godot MultiMesh; recompute/approximate normals or use analytic Jacobian (glsl-shader-toolkit common/wind.glsl); keep vertex bounds padded to prevent frustum pop-out and shadow-caster mismatch.
- **Tradeoff**: Cheap per-vertex deformation, but smoothness depends on mesh vertex density and needs padded bounds to avoid culling pops.
- **Verification**: Walk up close and spin the camera to check that leaves don't disappear at screen edges and shadows sway in sync.

### Fragment / Pixel Shader
- **Plain English**: The stage that decides the exact color, shine, and glow of every single tiny dot on screen—doing too much work here makes the game slow down at higher resolutions.
- **Aliases**: pixel stage, frag shader, surface painter
- **Common Symptoms**: The game runs great in a small window but tanks in fullscreen; The water looks flat—give it sparkling detail up close; My fancy material makes phones overheat
- **Example Prompt**: Move the heavy visual work out of the per-pixel paint step so fullscreen and phones stay smooth without losing surface richness.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Audit per-pixel ALU instructions, texture fetches, VGPR register pressure (ban local arrays that spill to scratch memory), and mobile TBDR Early-Z breaks (ban opaque discard/clip()); hoist invariant math to vertex stage; use half/mediump where banding-free; validate via shader_vfx_pipeline.py audit-shader.
- **Tradeoff**: Delivers rich per-pixel surface detail at the expense of fragment ALU, texture bandwidth, and mobile TBDR Early-Z breaks on discard.
- **Verification**: Test in fullscreen and on mobile—frame smoothness should hold steady even when zooming right into the surface.

### Geometry Shader
- **Plain English**: An older graphics trick that creates extra triangles on the fly (like turning points into grass blades or thick outlines), which runs poorly on modern phones and Macs.
- **Aliases**: primitive generator
- **Common Symptoms**: Generate grass blades or fur spikes automatically from the ground mesh; Why does this outline/fur effect crawl on Mac and mobile?
- **Example Prompt**: Instead of an older triangle-spawning trick that breaks on Mac and phones, build this using modern GPU instancing so it looks identical everywhere and stays fast on every device.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Hard modernization warning: Geometry shaders are deprecated/unsupported on Metal/iOS/macOS, slow on mobile TBDR and DX12/Vulkan, and stall GPU pipelines. Silently substitute GPU Instancing (MultiMesh/DrawMeshInstancedIndirect), Compute Shader expansion, or Mesh Shaders (with vertex-pulling fallback).
- **Tradeoff**: Creates primitives dynamically but stalls modern GPUs and is unsupported on Metal/iOS; prefer GPU instancing, compute, or mesh shaders.
- **Verification**: Check the edges and grass density on both desktop and mobile.

### Tessellation Shader
- **Plain English**: A live detail booster that splits coarse 3D surfaces into many smaller triangles only when the camera gets close, so cobblestones or snow footprints stick out in true 3D.
- **Aliases**: hull/domain shader, hardware subdivision, tess control/eval
- **Common Symptoms**: Cobblestones look flat when I walk right up to them; Let footprints sink into deep snow in real 3D; Snow tracks look blocky up close
- **Example Prompt**: Ensure up close, the ground physically sculpts itself into real 3D bumps and footprints, then simplifies automatically in the distance to save speed; on mobile it switches cleanly to a fast depth illusion.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Configure distance-adaptive tessellation factor (1x far -> 4–8x near) with crack-free displacement bounds; platform guard: Metal/WebGL2/mobile TBDR lack hardware tessellation or penalize it severely—provide automatic POM or pre-subdivided LOD0 fallback for mobile/Web/Apple tiers.
- **Tradeoff**: triangle cost
- **Verification**: Check silhouette and patch cracks; Walk right up to the ground and check the silhouette edge.

### Surface Shader
- **Plain English**: The standard "smart" material recipe that automatically reacts to sunlight, indoor lamps, shadows, and reflections so artists only plug in colors, bumpiness, and shininess.
- **Aliases**: material shader, PBR lit shader, lit surface
- **Common Symptoms**: Make this custom material still receive real sunlight and cast shadows properly; My custom glowing crystal ignores room lights
- **Example Prompt**: Connect the custom material to the world's real lighting system so it catches sunlight, casts shadows, and blends naturally into bright outdoors and dim rooms.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Author within the engine's native lit PBR pipeline (Unity URP Lit / Shader Graph Lit target, Godot spatial shader writing ALBEDO/ROUGHNESS/METALLIC/NORMAL_MAP, UE5 Material/Substrate, Three.js onBeforeCompile/TSL) outputting scene-linear values and preserving shadow/GI/fog integration; strip any study-level ACES/gamma.
- **Tradeoff**: Integrates automatically with scene lighting, shadows, and GI at higher instruction cost than unlit materials.
- **Verification**: Move it between sunlight and shade to confirm it matches nearby props.

### Unlit Shader
- **Plain English**: A material that displays its exact painted colors at constant brightness no matter where lights or shadows are—great for UI icons, sky paintings, magic sparks, or flat storybook art.
- **Aliases**: flat shader, self-lit, shadeless
- **Common Symptoms**: Keep this sign/magic glow/comic backdrop bright and clean even in dark shadows; Don't let room lights muddy my painted sky or UI cards
- **Example Prompt**: Set this surface to hold its exact painted colors regardless of room shadows, while tuning its brightness so it won't cause harsh white glare.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Use engine Unlit shader (Universal Render Pipeline/Unlit, Godot render_mode unshaded, UE5 Unlit shading model, Three.js MeshBasicMaterial); exempt from directional shadow/GI cost; calibrate linear luminance carefully so HDR Bloom does not accidentally blow out white UI or unlit sprites.
- **Tradeoff**: Zero lighting/shadow ALU overhead and exact painted hues, but objects will not respond to scene lights or cast/receive shaded depth.
- **Verification**: Check how it reads in both bright noon and night scenes.

### Toon / Cel Shader
- **Plain English**: A stylized look that groups light and shadow into crisp painted bands—like anime, hand-drawn cartoons, or comic books—instead of smooth photographic gradients.
- **Aliases**: cel shading, anime shader, stepped lighting, comic shader
- **Common Symptoms**: Make it look like Genshin Impact / anime / Zelda Wind Waker / a hand-drawn cartoon; Shadows on faces look muddy and realistic instead of clean anime shapes; Give characters crisp painted shadow bands
- **Example Prompt**: Switch the shading to clean painted light-and-shadow bands with warm tinted shadows and smooth anime facial lighting that never forms harsh nose shadows.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Implement MIT cel/toon pipeline (MToon, lilToon, godot-vrm, or custom URP/Godot .gdshader): multi-step shadow ramp LUT (hue-shifted shadows, never muddy grey), baked SDF face shadow maps + tilted-ellipsoid custom vertex normals (character_retopo_pipeline.py face-polish), view-aligned rim/hair angel-ring highlights, and shadow-floor clamping so night scenes never crush faces; ban GPL/ripped game shaders.
- **Tradeoff**: Delivers crisp iconic stylized bands, but requires deliberate SDF face normals and shadow ramps to avoid muddy or broken light transitions.
- **Verification**: Slowly rotate the camera around the character's face in both daylight and twilight to judge the shadow shapes.

### Triplanar Mapping
- **Plain English**: Automatically wraps a texture onto cliffs, caves, and sculpted rocks from top, front, and side at once so textures never stretch like melted taffy on steep slopes.
- **Aliases**: box projection mapping, 3-axis projection
- **Common Symptoms**: The rock texture looks stretched and smear-y down the cliff wall; Fix the pulled textures on these steep canyon sides
- **Example Prompt**: Switch the cliff surfaces to project cleanly from all directions so steep slopes stay crisp instead of stretching.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Project world/object-space XY, XZ, YZ samples weighted by pow(abs(worldNormal), sharpness) normalized to sum 1.0; blend tangent normals using Whiteout / UDN reorientation (never naive linear average); watch 3x texture bandwidth cost on mobile TBDR—bake or limit to terrain/hero cliffs, or use single-tap stochastic triplanar on low tier.
- **Tradeoff**: texture reads
- **Verification**: Inspect diagonal slopes; Walk alongside the steepest rock walls and check that corners blend smoothly without weird seams.

### Parallax Occlusion Mapping (POM)
- **Plain English**: Creates deep, realistic 3D cracks, bricks, or cobbles on a completely flat surface by shifting the texture based on your viewing angle—without adding any extra 3D geometry.
- **Aliases**: POM, fake 3D depth, raymarched relief
- **Common Symptoms**: Make these flat brick walls and stone tiles look deeply carved without hurting performance; The floor tiles look like flat wallpaper
- **Example Prompt**: Ensure the bricks and tiles show real recessed depth as you walk past them, even though the floor is still lightweight and flat underneath.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Ray-march heightfield in tangent view space (8–24 linear steps + 4 binary refinement steps, mip-aware step count scaling down at grazing angles and distance), clamp height scale (0.02–0.08) to avoid edge swimming, optional self-shadowing, and auto-downgrade to simple parallax/normal-only on mobile low tier.
- **Tradeoff**: grazing distortion
- **Verification**: Inspect steep angles; Look along the floor at a low angle to confirm the edges don't wobble or smear.

### Vertex Displacement
- **Plain English**: Physically pushes and pulls the actual 3D surface peaks and valleys outward or inward so silhouettes genuinely change shape (like ocean swells, breathing blobs, or carved bark).
- **Aliases**: WPO, world position offset, mesh displacement
- **Common Symptoms**: Make the water surface actually rise and fall in 3D waves; Push the snow mounds up so the edges aren't dead flat; Make the slime jiggle and bulge
- **Example Prompt**: Ensure the surface physically rises and curves in 3D rather than just looking bumpy in paint, and its silhouette actually changes shape.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Displace vertex positions along normal or world vector (WPO / VERTEX +=) using height texture or procedural waves; update or analytically derive perturbed normals; expand object culling bounds by max displacement amplitude; apply identical offset in shadow-caster/depth pre-pass to avoid floating shadows or depth mismatch.
- **Tradeoff**: triangle cost
- **Verification**: Check silhouette and patch cracks; View it from the side against the horizon to verify the waves and shadows line up.

### Vertex Painting
- **Plain English**: Painting invisible color markers onto corners of a 3D model so an artist can brush moss onto damp bricks, puddles onto roads, or wear onto armor edges directly in the scene.
- **Aliases**: vertex color blending, mesh painting
- **Common Symptoms**: Let me paint moss, dirt, or puddles onto parts of this wall so it doesn't all look identical; Break up this repeating stone floor with muddy patches
- **Example Prompt**: Enable brush-painted weathering on the mesh so mud, moss, and wear naturally settle into crevices first rather than fading like blurry spray paint.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Read COLOR.rgba (TEXCOORD/vertex color stream in linear space) to drive height-lerped multi-layer material blending (heightLerp using each layer's height map so mud fills cracks first); ensure gltfpack preserves vertex color attributes (-kn -km -ke) and verify vertex density is adequate for paint transition fidelity.
- **Tradeoff**: Zero extra texture memory for local material blends, but blend sharpness is limited by mesh vertex density.
- **Verification**: Check the mossy areas up close to see if the transition hugs the brick cracks.

### World-Space UVs
- **Plain English**: Locks a texture pattern to the real-world ground grid so bricks, wallpaper, or tiles line up seamlessly across neighboring walls and resized blocks without ever stretching.
- **Aliases**: world-aligned textures, world tiling
- **Common Symptoms**: When I stretch this wall wider, the bricks get huge and distorted; The tile grout doesn't line up between adjacent floor pieces
- **Example Prompt**: Ensure bricks and tiles stay at a consistent real-world size and line up neatly across adjoining walls no matter how wide you scale them.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Derive texture coordinates from worldPos.xz / worldPos.xy scaled by meters-per-tile (1.0 / tileSizeMeters); keep static architecture locked to world coordinates (never apply to moving/rotating props unless using object-space coordinates to prevent "swimming/chowder" effect).
- **Tradeoff**: Eliminates tile distortion and seams across scaled static walls, but textures swim if mistakenly applied to moving or rotating props.
- **Verification**: Check where two wall segments meet to confirm the grout lines flow straight across.

### Screen-Space Shaders
- **Plain English**: Visual effects painted flat across the camera lens rather than wrapped on 3D objects—used for rain droplets on the lens, damage vignette, comic screentone overlays, or underwater shimmer.
- **Aliases**: full-screen shaders, screen-aligned effects
- **Common Symptoms**: Put raindrops trickling down the screen; Give the whole screen a storybook watercolor paper texture; Add a frost border around the edges when freezing
- **Example Prompt**: Add the lens overlay across the camera view while keeping HUD buttons clear and readable on every screen shape.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Sample SCREEN_UV / full-screen triangle pass (never two-triangle quad seam) via URP Render Graph AddBlitPass (validate-urp-render-graph-renderer-feature), Godot CompositorEffect/CanvasLayer, UE5 PostProcess Material, or Three.js post pass; respect aspect ratio, safe areas (XAG/mobile notches), and Reduce Motion / PSE <= 3 Hz rules (audit-pse).
- **Tradeoff**: Fast resolution-bound effects regardless of scene polycount, but cannot read off-screen geometry and can artifact at viewport edges.
- **Verification**: Test on both widescreen and phone layouts to make sure nothing blocks menus or feels dizzying.

### Fresnel Effect
- **Plain English**: The real-world optical rule where glass, water, leather, and fabric look much more reflective and bright when you glance across their curved edges than when looking straight on.
- **Aliases**: grazing reflectance, edge sheen
- **Common Symptoms**: Water looks too see-through at the horizon; The silk dress and glass bottle look flat around their curves; Edges of glossy objects don't catch the sky
- **Example Prompt**: Ensure curved glass, water, and satin catch much stronger sky reflections along their edges while staying clear when viewed head-on.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Apply Schlick Fresnel F = F0 + (1 - F0) * pow(1 - saturate(dot(N, V)), 5) (or artist-tunable pow(1 - NdotV, power) for stylized sheen); lock dielectric F0 = 0.04 for PBR energy conservation; normalize interpolated world normal and view vectors in fragment stage to avoid facet artifacts.
- **Tradeoff**: exaggerated rims
- **Verification**: Compare normal and grazing views; Orbit around the object to check that the edge shine feels natural and never looks like a glowing neon outline.

### Dithering
- **Plain English**: A fine checkerboard or sand-grain dot pattern used either to fade objects smoothly out of the camera's way without pricey transparency glitches, or to prevent ugly color stripes in smooth skies.
- **Aliases**: stipple fade, ordered Bayer dither, blue-noise dither
- **Common Symptoms**: Walls between the camera and player pop out abruptly instead of fading cleanly; The twilight sky has ugly striped bands; Give it a retro Return of the Obra Dinn / PS1 stipple fade
- **Example Prompt**: Add subtle grainless stipple fading so blocking walls dissolve cleanly out of your view without sorting bugs, and smoothed out the striped color bands in the sky.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Use Interleaved Gradient Noise (IGN) or 64x64 Blue Noise texture for sky/gradient debanding (+-0.5/255 before quantization) and screen-door camera/LOD cross-fade (alpha_hash / DitheredLODTransition); TBDR warning: screen-door discard breaks mobile Early-Z—restrict dither-cutout strictly to active camera-occluding/fading materials, never static opaque geometry (audit-shader).
- **Tradeoff**: visible grain
- **Verification**: Compare low contrast ramps; Walk behind a pillar and look at the sky gradient to confirm both feel clean.

### Dissolve Shader
- **Plain English**: Makes an object smoothly burn, crumble, or magically vanish from invisible noise holes with a glowing ember or sparkling rim along the disappearing edge.
- **Aliases**: burn-away, disintegration, teleport fade
- **Common Symptoms**: Make enemies burn away into glowing ash when defeated; Make the magic mirror materialize from sparkles; Disappear smoothly with a bright gold edge
- **Example Prompt**: Ensure the object vanishes cleanly from organic patterns with a glowing rim along the receding edge, and stays completely spotless when fully visible.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Sample seamless noise/gradient texture n; compute cut = amount * (1 + edge) - edge (preventing glowing specks at amount == 0!); compute edgeMask = smoothstep(cut, cut + edge, n) for HDR emissive rim; keep dissolve transition bounded and <= 3 Hz PSE-safe; isolate discard to active dissolving instances only so static meshes preserve Early-Z.
- **Tradeoff**: High-impact spawn/death transitions with a single noise texture, but alpha-clip discard breaks mobile TBDR Early-Z if overused.
- **Verification**: Trigger the effect from start to finish to check the speed and edge glow width.

### Rim Shader
- **Plain English**: Paints a crisp luminous highlight right around the outer edge of a character or item so they pop cleanly off dark backgrounds, shadows, or busy foliage.
- **Aliases**: backlight edge, fresnel rim shader, edge glow shader
- **Common Symptoms**: My character gets lost against dark caves and bushes; Give heroes a bright anime edge highlight so they pop off the background; Outline shoulders with warm sunset light
- **Example Prompt**: Add a soft light-catching highlight around the character's outer contour so they stay instantly readable against dark rooms and busy trees.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Compute view-space / light-masked Fresnel rim (smoothstep(threshold, threshold + softness, 1 - NdotV) * saturate(dot(N, L) * 0.5 + 0.5) or depth-buffer offset rim for uniform screen-width anime edges); modulate with shadow/light mask so characters don't glow unnaturally in pitch-dark closets unless intentional; check >= 3:1 figure-ground value separation.
- **Tradeoff**: Boosts character silhouette readability in dim scenes, but excessive rim intensity looks plastic and flattens directional lighting.
- **Verification**: Walk into deep shade and dense greenery to check if the edge glow feels tasteful rather than radioactive.

### MatCap
- **Plain English**: A lightning-fast shading shortcut that paints a 3D object by copying lighting directly off a pre-painted shiny or clay ball—giving gorgeous stylized metal, porcelain, or sculpt lighting for almost zero GPU cost.
- **Aliases**: Material Capture, Lit Sphere, clay/chrome sphere shader
- **Common Symptoms**: Give this stylized clay/ceramic/chrome prop rich studio shading even on ultra-low phones; Make sculpt previews look like ZBrush clay; Make iridescent glass compacts gleam smoothly without heavy reflections
- **Example Prompt**: Give the material a baked studio-shine look that renders at a tiny fraction of normal reflection cost, making ceramic, gold, and iridescent finishes gleam smoothly even on budget phones.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Sample a 2D spherical texture using view-space normal uv = viewNormal.xy * 0.5 + 0.5 (corrected via view-vector cross-product tangent alignment to prevent polar distortion near screen edges); combine additively/multiplicatively over base albedo or use as stylized specular lobe (lilToon MatCap slot); note limitation: ignores dynamic world light directions.
- **Tradeoff**: Ultra-fast single-texture stylized shading for viewports or static lighting, but ignores real moving scene lights and shadows.
- **Verification**: Rotate the object and check whether the shine responds smoothly to camera turns.

### Procedural Woodblock / Linocut Grain Shader
- **Plain English**: A lightweight math-driven surface pattern drawn directly in 3D world space that adds handcrafted carved-print texture and subtle altitude mist without needing giant image files.
- **Aliases**: procedural woodblock grain shader, woodblock grain shader, linocut grain shader, world space print grain
- **Common Symptoms**: Stylized painterly surfaces look like flat untextured plastic; Repeating brush textures tile visibly on large walls and roofs
- **Example Prompt**: Add a world-space procedural woodblock grain shader with subtle altitude mist and ambient floor so stylized architecture feels hand-printed without tiling seams or extra texture memory.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Evaluate seamless 3D world-space carved grain noise layered with altitude haze and a calibrated ambient floor inside the stylized lit fragment shader; keep ALU compact for mobile TBDR and zero extra texture samplers.
- **Tradeoff**: Eliminates UV seam distortion and texture VRAM bloat at the cost of a few extra fragment math instructions.
- **Verification**: Inspect close-up and wide views of stylized buildings and confirm zero visible UV tiling seams or shimmering moire during camera pans.

### 4-Tier Sheer Fabric OIT Fallback
- **Plain English**: A smart hardware-scaled recipe for see-through cloth like lace and organza—using rich multi-layer transparency on desktop GPUs while falling back cleanly to a zero-extra-memory two-pass draw on phones.
- **Aliases**: sheer fabric oit fallback, tiered order independent transparency, tbdr sheer lace pass
- **Common Symptoms**: Sheer lace sleeves and veils flicker in the wrong order or vanish on phones; Transparent organza skirts make the character skin behind them disappear
- **Example Prompt**: Wire a 4-tier sheer fabric transparency fallback so lace and veils sort cleanly on desktop and mobile phones without hiding skin underneath or blowing mobile VRAM budgets.
- **Owning Roles**: `technical_artist`, `character_artist`
- **Guidance**: Scale sheer fabric rendering from 6-moment half-float MOIT (desktop RTX) and 4-moment MOIT (Apple silicon) to single-pass WBOIT (iOS) and 2-pass back-then-front sorted alpha (Android TBDR, 0 extra RTs); exclude IsSheer garments from opaque BodyZoneMask skin culling.
- **Tradeoff**: Higher-end GPUs get exact multi-layer sorting while low-tier mobile trades rare self-overlap edge cases for zero extra render-target bandwidth.
- **Verification**: Render layered sheer lace over skin across desktop and low-tier mobile profiles and verify zero missing skin patches or z-sorting pops.

## PBR Texture Maps

### Albedo / Base Color Map
- **Plain English**: The pure, flat paint color of a surface with all shadows, highlights, and room lighting removed—so the game's real lights can shade it cleanly from any angle.
- **Aliases**: diffuse color, base color, raw color texture
- **Common Symptoms**: This wood/fabric looks dirty or has fake shadows baked onto it when I move the lamp; Dark charcoal clothes look like pitch-black voids; White dresses glow blindingly under sunlight
- **Example Prompt**: Clean the base paint colors by removing baked-in fake shadows and keeping blacks and whites in a realistic range so sunlight and dim rooms both shade it naturally.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Enforce sRGB texture import (BaseColor); delight any photogrammetry/AI texture so zero directional shadows or specular highlights are baked in; clamp dielectric albedo strictly within studio PBR legal range [30–240 sRGB] (or SGMaka's 0.11..0.95 sRGB clamp; 50–243 strict charcoal-to-snow); verify via visual_pipeline.py audit-image --check-pbr-albedo.
- **Tradeoff**: Pure unlit diffuse reflectance keeps lighting consistent across biomes, but illegal values (<30 or >240 sRGB) break PBR energy balance.
- **Verification**: Check it under noon sun and shade to verify darks still show folds and whites don't clip.

### Normal Map (Tangent-Space & Object-Space)
- **Plain English**: A special color-coded detail map (usually blue-purple for flexible curved objects, or rainbow for rigid ones) that bends incoming light to show crisp stitches, pores, wood grain, and dents without adding heavy 3D triangles.
- **Aliases**: normal map, normal maps, purple bump map, MikkTSpace, tangent-space normal map, object-space normal map
- **Common Symptoms**: The engraved details look pushed inward instead of sticking out!; There's a weird bright/dark lighting seam down the middle of the jacket; Make leather grain and brick crevices catch the light sharply
- **Example Prompt**: Fix the surface detail map's lighting direction so every stitch, dent, and wood grain catches light from the right side with zero lighting seams.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Match engine tangent-space Y-channel handedness strictly (OpenGL +Y: Blender, Godot, Three.js, glTF 2.0, Unity; DirectX -Y: Unreal Engine 5 — flip G channel on conversion); bake with MikkTSpace tangent basis (blender-texture-baking); import as Linear / Non-Color (BC5 desktop / ASTC 4x4 or KTX2 UASTC mobile—never ETC1S or sRGB); use Tangent-Space for deforming characters/tiled assets and Object-Space only for static non-tiling unique meshes; suppress micro-normals (0.0–0.15) on stylized cel plaster/skin to prevent toon shadow acne.
- **Tradeoff**: seams
- **Verification**: Rotate light across UV seams; Rotate a light or walk around the asset to confirm raised details pop outward instead of looking inverted.

### Bump Map
- **Plain English**: A simple black-and-white height picture where white means raised and black means sunken; it's easy to paint by hand, though engines usually convert it into a Normal Map for crisper, faster lighting.
- **Aliases**: grayscale bump, legacy height bump
- **Common Symptoms**: I drew a black-and-white pattern for fabric embossing—make it catch the light; Why does my grayscale bump look blocky up close?
- **Example Prompt**: Convert the black-and-white embossed pattern into a smooth, high-precision surface lighting map so the raised trim catches light cleanly without blocky stair-stepping.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Prefer converting 16-bit grayscale bump inputs into tangent-space Normal Maps at authoring/import time (avoiding 8-bit staircase banding and runtime dFdx/dFdy screen-derivative blockiness on mobile); if used procedurally in shaders, evaluate analytic derivatives or central differences at 16-bit precision.
- **Tradeoff**: Simple single-channel height authoring, but inferior to tangent-space normal maps in grazing-angle lighting fidelity and precision.
- **Verification**: Zoom in close to check that the edges look crisp and smooth.

### Height / Displacement Map
- **Plain English**: A grayscale altitude map telling the engine how high or deep every millimeter of a surface really sits—powering deep 3D cobble illusions, real sculpted geometry, or smart blending where mud fills low cracks first.
- **Aliases**: height map, elevation map, depth map
- **Common Symptoms**: Make mud and snow fill the cracks between stones before covering the tops; Give the cobbles deep grooves; Carve the relief deeper
- **Example Prompt**: Wire a true surface-depth map so snow, dust, and wet pools collect in the lowest grooves first and deep details hold their shape from any angle.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Author as 16-bit Linear grayscale (avoiding 8-bit terracing); route to POM depth input, tessellated vertex displacement, or height-lerp material blending (heightLerp(mask, heightA, heightB, contrast)); pack 8-bit variant into channel-packed mask only when used purely for height-blending or low-amplitude POM.
- **Tradeoff**: triangle cost
- **Verification**: Check silhouette and patch cracks; Inspect the cracks between stones to check how naturally the layers settle.

### Roughness Map
- **Plain English**: A black-and-white map controlling how blurred or mirror-sharp reflections look—dark parts act slick and wet, bright parts act chalky and matte—giving surfaces believable wear, fingerprints, and dust.
- **Aliases**: roughness texture, matte/gloss map
- **Common Symptoms**: Everything looks like uniform cheap plastic; Add sweaty shine on cheekbones and matte powder on the chin; Make scratched paint shinier on worn edges and dusty in crevices
- **Example Prompt**: Paint realistic matte-to-glossy variation across the surface so smooth parts catch crisp highlights while dusty or powdery zones scatter light softly.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Import strictly as Linear / Non-Color (0.0 = mirror, 1.0 = chalky diffuse); pack into ORM Green channel; avoid uniform flat values—author micro-breakup (0.05–0.15 variance); apply specular anti-aliasing / roughness clamping (minRoughness >= 0.04 on curved specular surfaces) to eliminate shimmering pixel sparkles.
- **Tradeoff**: mixed pixel errors
- **Verification**: Check metal and dielectric swatches; Tilt the camera across the surface to check that plastic uniformity is gone and nothing sparkles awkwardly.

### Smoothness / Glossiness Map
- **Plain English**: The exact opposite scale of a Roughness Map (bright means shiny mirror, dark means matte)—especially important in Unity, where plugging in a Roughness Map backwards makes matte cloth look soaked in oil!
- **Aliases**: smoothness map, gloss map, inverted roughness
- **Common Symptoms**: Why did my matte sweater turn into shiny wet latex when imported into Unity?!; Everything imported with inverted shininess
- **Example Prompt**: Fix the upside-down shininess scale between the 3D editor and the game engine so matte cloth looks genuinely soft again and glossy polish shines only where intended.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Critical Cross-Engine Conversion Guard: Unity URP Lit uses Smoothness (1.0 - Roughness) packed in Metallic.A (or Albedo.A), whereas Blender, Godot, UE5, glTF 2.0, and Three.js use Roughness. Automatically invert G channel (1.0 - R) on Unity import/export, verify Linear import, and assert matte vs gloss swatch values via neutral greyball look-dev.
- **Tradeoff**: Direct Unity URP channel convention (1 - Roughness), but forgetting to invert Blender/glTF roughness maps makes matte cloth look wet.
- **Verification**: Compare the fabric and metal parts side by side in the viewport.

### Metallic Map
- **Plain English**: A simple mask telling the engine which parts of an object are bare metal (gold clasps, brass hinges, steel blades) and which are non-metal (skin, cloth, wood, paint) so reflections tint accurately.
- **Aliases**: metalness map, metal mask
- **Common Symptoms**: Gold trim looks like muddy yellow plastic; Painted metal has ugly gray halos around scratches; Why is the brass mirror frame barely reflecting?
- **Example Prompt**: Separate the bare metal parts cleanly from paint and fabric so gold, silver, and brass now reflect rich colored highlights instead of looking like flat yellow plastic.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Import strictly as Linear / Non-Color, pack into ORM Blue channel; enforce binary metalness (0.0 dielectric or 1.0 bare metal) except thin anti-aliased transition pixels or semi-opaque dust/rust layers; remember bare metals derive reflection tint from Albedo (180–255 sRGB realistic reflectance) with zero diffuse bounce.
- **Tradeoff**: mixed pixel errors
- **Verification**: Check metal and dielectric swatches; Check the seams where metal meets paint for clean edges with no weird gray halos.

### Specular Map
- **Plain English**: Controls how bright reflections appear on non-metals (like waxing wood, dampening lips, or muting chalk) or defines colored reflection strength in older non-metallic material setups.
- **Aliases**: spec map, dielectric F0 map, specular level
- **Common Symptoms**: Tone down the plastic shine on dry clay without making it blurry; Boost glassy wet lip gloss reflection without making skin metallic; My legacy asset came with a Specular texture instead of Metallic
- **Example Prompt**: Tune the surface's reflection strength for non-metals—keeping dry materials understated while letting glazed ceramic, gems, and gloss catch bright crisp highlights.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Distinguish Specular/Glossiness legacy workflow (convert to Metallic/Roughness for unified PBR pipeline when feasible) vs PBR Specular Level (F0 dielectric modulation 0.0–1.0, default 0.5 -> 4% F0, or KHR_materials_specular in glTF 2.0) for tuning gems (IOR 1.5–2.4), wet gloss, or cavity specular occlusion without touching base roughness.
- **Tradeoff**: Offers explicit F0 specular tint control for non-metallic workflows, at extra texture memory compared to compact metalness/roughness.
- **Verification**: Check both soft matte zones and glossy highlights under a moving light.

### Ambient Occlusion (AO) Map
- **Plain English**: A soft black-and-white shadow map pre-painted into tight folds, buttonholes, hair roots, and under collars so small nooks feel grounded and three-dimensional even in cloudy shade.
- **Aliases**: AO, baked AO, crevice shadow map, cavity map
- **Common Symptoms**: Clothes folds, collars, and corners look flat and pasted-on in overcast light; Underneath the hair bangs looks too bright and floaty
- **Example Prompt**: Add soft pre-baked crease shadows into folds, seams, and under overhangs so every detail feels grounded even in flat indoor light, without making direct sunlight look dirty.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Bake high-to-low raytraced AO in Blender Cycles (blender-texture-baking, linear non-color, neutral ray distance tuned to avoid dark smudges on moving joints); pack into ORM Red channel; multiply ONLY against indirect/ambient diffuse lighting (never crush direct sunlight or bake into Albedo!).
- **Tradeoff**: dirty corners
- **Verification**: Inspect open planes and corners; Check collars, hair roots, and furniture corners in shade.

### Emissive Map
- **Plain English**: A mask painting exactly which parts of an object generate their own light—like lantern glass, glowing runes, phone screens, or starry shimmer—so they shine brightly in the dark.
- **Aliases**: glow map, self-illumination map, emission mask, emissive map
- **Common Symptoms**: Make only the magic runes and lantern windows glow at night; Make the shimmer eyeshadow sparkle softly in dim lighting; Keep the screen glowing when the lights go out
- **Example Prompt**: Paint a dedicated self-glow map so only the intended runes, windows, and accents light up in the dark while the rest of the surface stays grounded.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Author in sRGB (or Linear HDR EXR for intensity > 1.0) paired with scalar HDR intensity multiplier so values exceeding 1.0 trigger selective Bloom cleanly; decouple emissive texture from albedo; check PSE <= 3 Hz if animated (audit-pse) and ensure bright emissive doesn't wash out adjacent UI/dialogue text.
- **Tradeoff**: noise
- **Verification**: Check emitter and nearby surfaces; Preview it in both night and daytime lighting to verify the glow intensity feels balanced.

### Opacity / Alpha Mask
- **Plain English**: A black-and-white stencil telling the engine which parts of a shape are solid (white), completely invisible (black—like lacy trim, leaves, or eyelashes), or see-through (gray—like sheer veils or glass).
- **Aliases**: alpha map, transparency mask, cutout mask
- **Common Symptoms**: Cut out the lace edges and eyelashes cleanly without blocky white fringes; Make the sheer silk veil semi-transparent; Why are there ugly white halos around leaf edges?
- **Example Prompt**: Cut out the delicate lace, leaves, and lashes cleanly and padded the hidden edges so zero white or black outlines bleed in from a distance.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Choose Alpha Cutout (Alpha Clip / Alpha-to-Coverage) for leaves, eyelashes, and lace (with 4–8 px RGB edge dilation / color-bleed padding to eliminate white/black mip halos!) vs Alpha Blending (or OIT / premultiplied alpha) for sheer fabric/glass; audit mobile TBDR overdraw and tight-cutout mesh geometry (visual_pipeline.py audit-image --check-alpha-coverage).
- **Tradeoff**: sorting or aliasing
- **Verification**: Compare overlapping cutouts; Inspect the cutouts up close and from far away against both bright sky and dark walls.

### Subsurface Map
- **Plain English**: Maps where light should softly pass through thin organic surfaces—like warm red glow in ears, noses, fingertips, flower petals, wax candles, or milky jade—instead of looking like hard plastic.
- **Aliases**: SSS map, thickness map, skin scatter mask
- **Common Symptoms**: Characters' skin looks like dead plastic mannequins; Make sunlit leaves, ears, and wax candles glow warmly from behind; Give porcelain and sheer skin a soft lifelike warmth
- **Example Prompt**: Ensure light softly filters through thin skin, ears, flower petals, and wax so characters feel alive and warm rather than hard plastic.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Bake inverted-normal raytraced Thickness Map + artistic scatter-tint/mask map (Linear Non-Color; mask out eyes/teeth/heavy opaque makeup); feed engine SSS profile (Unity HDRP Diffusion Profile / URP stylized wrap-diffuse + backlit translucency, Godot subsurf_scatter_texture, UE5 Substrate/Subsurface Profile, Three.js MeshPhysicalMaterial thicknessMap); calibrate scatter radius to real-world meters (1 unit = 1 m).
- **Tradeoff**: detail loss
- **Verification**: Compare backlit ears and pores; Stand them with sunlight behind their shoulders and check the warm glow along thin edges.

### Anisotropy Map
- **Plain English**: Tells shiny highlights which direction to stretch along tiny parallel grooves—creating realistic silky hair "angel rings," brushed metal circles, vinyl records, or satin weave sheen.
- **Aliases**: flow map, tangent direction map, brushed grain map
- **Common Symptoms**: Hair highlights look like blobby plastic dots instead of a sleek anime halo band; Brushed steel should gleam in circular streaks, not round blobs; Give satin ribbons directional sheen
- **Example Prompt**: Ensure reflections on hair, satin, and brushed metal stretch into smooth directional bands—giving hair clean sweeping shine rings instead of plastic dots.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Author RG tangent-space Flow / Direction Map (Linear, RG mapped [-1, 1] or rotation angle) + scalar anisotropy strength; feed Kajiya-Kay / Marschner hair specular or anisotropic GGX BRDF; keep UV island orientation consistent along hair strands/brushed lathe axes to prevent abrupt seam breaks in the highlight band.
- **Tradeoff**: tangent seams
- **Verification**: Rotate brushed samples; Rotate the character under a single overhead light to confirm the highlight ring flows uninterrupted.

### Clearcoat Map
- **Plain English**: Adds a second transparent glossy shell on top of a base material—like car paint, nail polish, glossy lip lacquer, glazed pottery, or wet rain varnish over matte stone.
- **Aliases**: coat mask, lacquer map, varnish layer
- **Common Symptoms**: Give the compact case a glossy lacquer finish over pearlescent glitter; Make lip gloss look like a wet glassy topcoat over matte pigment; Paint car/ceramic glaze without losing metallic sparkle underneath
- **Example Prompt**: Layer a crystal-clear glossy topcoat over the underlying pigment and sparkle so you see two distinct shines—sharp glaze on top and soft shimmer beneath.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Enable dual-lobe Clearcoat BRDF (Clearcoat weight + Clearcoat Roughness linear masks, optional dedicated coat normal map for smooth glaze over textured base); verify energy conservation so base diffuse dims physically under grazing coat reflection; provide single-lobe fallback on _PARLOUR_LOW_TIER / mobile low tier if ALU-bound.
- **Tradeoff**: extra shading
- **Verification**: Inspect dual highlights; Tilt the object under a bright light to verify both layers read clearly.

### Detail Map
- **Plain English**: A tiny, endlessly repeating close-up texture (skin pores, linen weave, wood fibers) blended on top of a big surface so it stays razor-sharp even when the camera zooms inches away.
- **Aliases**: micro-detail map, detail albedo/normal, macro+micro texture, detail map
- **Common Symptoms**: Clothes and skin look blurry and mushy whenever the camera zooms in for close-ups; Add fine woven fabric grain and skin pores without giant 8K textures
- **Example Prompt**: Layer fine repeating weave and skin grain that gently appears when you zoom in close, keeping close-ups crisp without bloating file size.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Pair base 1K–2K map with a high-tiling (8x–32x) seamless Detail Normal + Detail Albedo/Roughness map masked by a Detail Mask (e.g., excluding eyes/metal); fade detail strength smoothly with camera distance (mip/distance fade) to eliminate far-field specular aliasing and shimmer.
- **Tradeoff**: shimmer
- **Verification**: Compare near and far views; Zoom all the way in and then pull far back to verify it looks sharp up close and calm at a distance.

### Splat Map (Terrain Blending)
- **Plain English**: An invisible color-coded painter's stencil laid over the landscape where each color channel paints a different ground surface—grass, cobblestone paths, sandy shores, or dirt—seamlessly across hills.
- **Aliases**: terrain weight map, RGBA blend mask, ground layer mask
- **Common Symptoms**: Paint dirt trails, cobblestone walkways, and grassy hills across the valley without hard checkerboard seams; Blend beach sand smoothly into coastal grass
- **Example Prompt**: Ensure the ground blends grass, dirt paths, and cobblestones cleanly across the hills, with stones naturally peeking through the edges of dirt trails.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`, `gameplay_ai_pcg_engineer`
- **Guidance**: Author 4-channel (RGBA) linear weight map(s) summing to 1.0; blend terrain layers via Height-Lerp (using each terrain material's height map so pebbles poke through dirt naturally rather than mushy linear alpha); cap active layers per terrain chunk (<= 4 on mobile TBDR to avoid texture-tap explosion); integrate with Unity Terrain / Godot Terrain3D / UE5 Landscape layers.
- **Tradeoff**: texture cost
- **Verification**: Inspect object bases on slopes; Walk along the path borders to verify there are no blurry mushy edges or repeating tiles.

### Channel Packing (ORM / RMA)
- **Plain English**: Combines three or four black-and-white surface maps (Crease Shadows, Roughness, Metalness) into the Red, Green, and Blue slots of a single image file—cutting memory use and download size by 3x without changing how anything looks.
- **Aliases**: ORM texture, RMA packing, mask map packing
- **Common Symptoms**: The game download is huge and mobile phones are running out of memory from textures; Speed up material rendering without lowering visual quality
- **Example Prompt**: Merge three separate material maps into one smart combined file for every asset, slashing graphics memory and load times with zero visible drop in quality.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Pack strictly Linear / Non-Color scalar maps into one texture per engine contract: ORM (R=AO, G=Roughness, B=Metallic for glTF 2.0 / Godot ORMMaterial3D / Three.js / UE5), or Unity URP/HDRP Mask (Metallic.R, AO.G, Detail.B, Smoothness.A = 1 - Roughness); compress with BC7 (desktop) or KTX2 UASTC / ASTC 4x4–6x6 (mobile—never ETC1S on packed masks due to cross-channel bleed); verify via gltfpack -tu normal,attrib -tc color.
- **Tradeoff**: Cuts texture samplers and VRAM up to 3x, but requires strict linear/non-color import settings and cross-tool channel agreement.
- **Verification**: Compare a before-and-after screenshot to confirm every surface looks identical.

## Sampling & Math

### UV Unwrapping
- **Plain English**: Carefully peeling and flattening a 3D model's skin onto a flat 2D sheet—like a tailor's sewing pattern—so painted art, patterns, and makeup wrap onto the 3D shape cleanly without warping.
- **Aliases**: UV mapping, UV layout, flattening skin
- **Common Symptoms**: Patterns and makeup stretch and warp awkwardly across the face/dress; Why does drawing a straight line on the cheek turn crooked in 3D?; Fix texture distortion on this prop
- **Example Prompt**: Re-flatten the model's 2D paint pattern like a clean sewing template so patterns, stripes, and brush strokes sit straight with zero stretching.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Unwrap via Blender SLIM / Angle-Based or xatlas (MIT) with conformal distortion audit (blender-retopology-uv); allocate contiguous distortion-free islands to hero zones (e.g., face/eyes), pack with 4–8 px island bleed padding (>= 2–4 px for UV1 lightmaps), zero unintended overlaps; validate via blender-asset-qa (qa_check.py) + grading_rubric.py (UV distortion/overlap triggers <= 2.9/10 hard cap!).
- **Tradeoff**: Clean low-distortion seams maximize texel quality, at the cost of artist time and vertex splits along every UV seam.
- **Verification**: Inspect it with a test pattern and draw across curved areas to confirm lines stay true.

### Texel Density
- **Plain English**: Making sure every square inch of objects in the same scene gets the same texture sharpness—so a teacup doesn't look razor-sharp while the table right underneath it looks blurry and smeared.
- **Aliases**: pixels per meter, px/cm, texture sharpness balance
- **Common Symptoms**: The table looks blurry right next to the super-sharp character; Some parts of the outfit look fuzzy while other parts look super crisp
- **Example Prompt**: Balance the texture detail density across all nearby props and outfits so nothing looks awkwardly blurry next to something sharp.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Calibrate UV island scale to locked world-unit pixel density (Hero/Close-Up 10.24–20.48 px/cm, Third-Person 5.12–10.24 px/cm, Top-Down 2.56–5.12 px/cm, or project-locked contract like SGMaka's 3.657 px/mm face atlas); render live texel-density checkerboard debug view; enforce via blender-retopology-uv + blender-asset-qa.
- **Tradeoff**: memory cost
- **Verification**: Compare checker size across props; Stand back and walk close to confirm characters, furniture, and walls feel part of the same crisp world.

### UV Seams
- **Plain English**: The hidden "stitch lines" where a 3D model's flattened texture edges meet back together—placed along real clothing seams or hidden undersides so you never notice a break in the pattern.
- **Aliases**: texture cuts, seam lines, split edges
- **Common Symptoms**: There's a visible ugly cut line running right down the front of the character's arm/face; Why do bright dots show along edges when I zoom out?
- **Example Prompt**: Relocate the invisible texture stitch lines into natural garment seams and padded the edges so zoom-out blur never exposes lines.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Hide UV seams along natural garment stitches, underarms, hairlines, and hard normal splits (every hard normal split requires a UV seam to avoid bake artifacts); apply 4–8 px edge padding/dilation beyond UV island boundaries so mipmapping never bleeds background colors into seams; validate with blender-asset-qa seam/mip checks.
- **Tradeoff**: seams
- **Verification**: Rotate light across UV seams; Orbit all the way around the model up close and from a distance to confirm zero visible cuts.

### Bilinear / Trilinear Filtering
- **Plain English**: Smoothly blends neighboring texture pixels so surfaces look soft instead of blocky, and (with Trilinear) smoothly cross-fades sharpness levels into the distance so floors don't show a moving blurry line ahead of you.
- **Aliases**: smooth texture filtering, mip blending
- **Common Symptoms**: There's a weird horizontal line moving across the road ahead of me where the ground suddenly turns blurry; Textures look jagged and shimmering when walking
- **Example Prompt**: Smooth out how textures transition with distance so that moving blurry band across the road is gone and floors stay evenly crisp into the horizon.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Enable Trilinear Filtering (LINEAR_MIPMAP_LINEAR) paired with 4x–16x Anisotropic Filtering on ground, roads, and angled architectural surfaces; ensure full mipmap chain generation in correct color space (sRGB-aware box/Kaiser downsampling); watch bandwidth budget on mobile low tier (4x aniso cap).
- **Tradeoff**: Eliminates harsh pixel shimmer across distances, but softens fine detail at oblique angles without anisotropic filtering.
- **Verification**: Walk forward down a long street and watch the ground ahead to confirm the seam disappeared.

### Nearest-Neighbor (Point) Filtering
- **Plain English**: Keeps every single texture pixel sharp as a square tile without smearing them together—essential for crisp pixel art, retro PS1 textures, or sharp data lookup grids.
- **Aliases**: point sampling, crisp pixel filtering, no-blur sampling
- **Common Symptoms**: My pixel art sprites turned into blurry Vaseline smudges!; Make the retro textures look razor-sharp and chunky like classic PS1/SNES
- **Example Prompt**: Turn off texture smoothing on the pixel art so every single pixel stays razor-sharp and crisp with zero blurry smudging.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Set texture sampler filter to Point / Nearest (NEAREST, disable mipmaps on 2D pixel sprites or use nearest-mip for 3D retro, disable lossy BC/ASTC block compression on tiny pixel sprites); pair with integer camera scaling (configure-2d-pixel-perfect in Unity / canvas_items snap in Godot); verify zero mixels via visual_pipeline.py audit-image.
- **Tradeoff**: Preserves razor-crisp pixel art with zero blur, but causes severe crawling shimmer on non-integer scaling or 3D perspective.
- **Verification**: Check the sprites while moving to verify pixels stay crisp and evenly sized.

### Swizzling
- **Plain English**: Instantly rewiring which color slot (Red, Green, Blue, Alpha) feeds which visual job—for example fixing a texture whose redness and shininess got plugged into the wrong slots at zero speed cost.
- **Aliases**: channel routing, RGBA remapping, channel shuffle
- **Common Symptoms**: The mask texture's slots don't match what this engine expects; Move the alpha transparency into the red channel without re-saving dozens of images
- **Example Prompt**: Rewire the material's color channels to match the engine's exact layout without creating extra duplicate files.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Perform zero-cost hardware vector swizzle (.rgb, .rga, .bgr, .xyzw) inside shader sampling or GPU texture view swizzle mask to bridge cross-engine channel layouts (ORM <-> Unity MAS / UE5 ORD) without duplicating VRAM textures; validate channel semantics in unit/visual look-dev test.
- **Tradeoff**: Free single-cycle GPU component reordering, but careless swizzles create hard-to-spot color or normal-axis bugs.
- **Verification**: Check the asset under standard lighting to confirm shine, shadows, and metallic parts all land in the right places.

### Lerp (Linear Interpolation)
- **Plain English**: A smooth steady slider from 0% to 100% that blends two colors, textures, or states evenly—like mixing dry stone into wet stone, or fading daytime sky colors into sunset.
- **Aliases**: mix, linear blend, crossfade
- **Common Symptoms**: Blend smoothly between clean armor and muddy armor as you run through swamps; Fade the daylight palette gradually into evening orange
- **Example Prompt**: Wire a smooth blend control so the surface transitions seamlessly from clean to weathered (or day to dusk) with rich mid-tones instead of muddy gray in between.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Use mix(a, b, t) (GLSL/Godot) or lerp(a, b, t) (HLSL/Unity/UE5) in scene-linear color space (never raw sRGB—prevents dark muddy midpoint bands!) or perceptual OKLCH for artistic palette ramps; clamp t with saturate(t) to prevent overshoot artifacts/NaN.
- **Tradeoff**: Fast branchless blending primitive, but produces abrupt start/stop velocity snaps unless eased with Smoothstep or curves.
- **Verification**: Scrub the slider from 0% to 100% to check the halfway look.

### Smoothstep
- **Plain English**: A smarter blend slider that gently eases in and eases out instead of snapping abruptly—turning harsh jagged stripes, dissolve rims, or cel-shadow edges into silky, anti-aliased transitions.
- **Aliases**: soft threshold, S-curve edge, smooth feather
- **Common Symptoms**: The shadow edge/glow ring/puddle border looks too harsh and jagged—soften just the border; Make the magic barrier edge fade softly instead of a razor cut
- **Example Prompt**: Soften the harsh cut borders into smooth, anti-aliased transitions so shadow bands and effect edges look silky from any distance or screen resolution.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Replace branching if (x > edge) (which causes SIMD warp divergence and pixel stair-stepping) with smoothstep(edge0, edge1, x) using screen-derivative width fwidth(x) for resolution-independent anti-aliased edges; ensure edge0 < edge1 strictly to avoid undefined GPU behavior.
- **Tradeoff**: Eliminates sharp linear Mach-band creases with zero texture lookups, but clamps outside edges and hides steep threshold transitions.
- **Verification**: Check both close-up and zoomed-out views for crisp yet smooth edges.

### Dot Product
- **Plain English**: A super-fast angle detector that tells a surface how directly it faces the sun, the camera, or straight up—powering sunlight brightness, snow landing only on upward-facing roofs, and edge highlights.
- **Aliases**: angle alignment, facing test, N·L / N·V
- **Common Symptoms**: Put snow/dust only on upward-facing tops of rocks and roofs, never on undersides; Brighten surfaces facing the sun and cool down surfaces facing away
- **Example Prompt**: Set up automatic upward-facing detection so snow and dust settle naturally on flat roofs and rock tops while steep walls and undersides stay clean.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Evaluate dot(normalize(worldNormal), normalize(targetDir)) (N·L diffuse, N·V Fresnel/rim, N·Up snow/moss/dust accumulation); clamp via saturate() before pow() to avoid GLSL ES 3.00 NaN on negative bases (audit-shader); re-normalize interpolated vertex normals per fragment.
- **Tradeoff**: Cheap single-instruction angle/facing test for lighting and AI cones, but requires normalized inputs to stay accurate.
- **Verification**: Inspect overhangs and sloping roofs to adjust how steep a slope still catches snow.

### Cross Product
- **Plain English**: Finds the exact sideways direction perpendicular to two other directions—used behind the scenes to build accurate surface bump directions, align water flow around rocks, or keep glowing billboards facing the camera.
- **Aliases**: perpendicular direction, tangent frame, surface orientation
- **Common Symptoms**: The brushed metal grain twists weirdly along curved handles; Flat spark particles tilt sideways when I look straight up or down
- **Example Prompt**: Correct the directional framing on curved and mirrored surfaces so bumps, brushed highlights, and facing effects stay aligned without twisting or flipping backwards.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Construct orthonormal tangent-bitangent-normal (TBN) frames via bitangent = cross(normal, tangent.xyz) * tangent.w (respecting handedness sign tangent.w for mirrored UVs!) or camera-aligned billboard axes; watch GLSL column-major mat3(T,B,N) vs HLSL row-major float3x3 transpose trap (glsl-shader-toolkit Section 4).
- **Tradeoff**: Constructs exact orthogonal axes and tangent frames, but flips handedness if operand order or coordinate handedness is mismatched.
- **Verification**: Inspect mirrored parts like left/right sleeves and curved handles under a moving light.

### Signed Distance Fields (SDF)
- **Plain English**: A smart shape blueprint that knows how far any point is from an edge—keeping text, UI icons, glowing rings, and anime face shadows razor-sharp at any zoom level with zero pixelation.
- **Aliases**: SDF, MSDF, distance field shapes/shadows
- **Common Symptoms**: Icons and fonts get fuzzy when zoomed in; Keep anime face shadows clean and sculptural without blocky polygon shadow triangles; Draw crisp glowing magic rings on the ground
- **Example Prompt**: Upgrade the shapes and shadows to distance-field blueprints so icons, text, and stylized face shadows stay razor-sharp at any zoom level with zero jagged edges.
- **Owning Roles**: `technical_artist`, `game_programmer`
- **Guidance**: Deploy domain-appropriate SDF: MSDF (pyftsubset/TMP SDF) for crisp resolution-independent text/UI icons; Baked Face SDF Threshold Maps (L·R azimuth comparison + smoothstep feathering) for anime/stylized characters; Procedural 2D/3D SDFs from glsl-shader-toolkit (sculpt, materials, volumes) with conservative lower-bound pruning, minStep < 0.5 * hitThreshold, and tFar scene-depth clamping.
- **Tradeoff**: Resolution-independent crisp fonts, icons, and anime face shadows, but sharp corners round slightly without multi-channel MSDF.
- **Verification**: Zoom in tight and rotate the light around the face to verify smooth, clean curves.

### Perlin / Simplex / Worley (Voronoi) Noise
- **Plain English**: Math-generated natural randomness—smooth cloudy blotches (Perlin/Simplex) for mist, terrain, and rust, or cracked honeycomb/water-ripple cells (Worley/Voronoi) for cobblestones, cracked mud, scales, and pool caustics.
- **Aliases**: procedural noise, organic/cellular noise, Worley/Voronoi cells
- **Common Symptoms**: Break up the repeating wall/ground pattern so it looks organic; Add cracked dried mud / dragon scales / shimmering swimming-pool light webs; Give magic portals swirling energy
- **Example Prompt**: Add organic natural variation and cellular patterns so surfaces lose that robotic repeating look—giving water shimmering webs, surfaces natural wear, and mist believable swirls.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Choose noise basis by visual structure: Simplex/Gradient for smooth isotropic organic variation (smoke, patina, terrain); Worley/Voronoi for cellular caustics, scales, cracks, foam; prefer pre-baked tileable 2D/3D noise textures (256^2 / 64^3 channel-packed) over runtime multi-octave ALU evaluation on mobile TBDR; reference glsl-shader-toolkit (materials, liquids, wear) with David Hoskins sin-free hashes to avoid GPU precision artifacts.
- **Tradeoff**: Infinite non-tiling procedural breakup with zero VRAM, but runtime evaluation costs fragment ALU compared to baked noise textures.
- **Verification**: Scan wide open areas to confirm no obvious grid repeats remain.

### Fractal Brownian Motion (fBM)
- **Plain English**: Stacking the same natural noise pattern several times from big sweeping shapes down to tiny fine speckles—creating lifelike clouds, ragged coastline cliffs, marble veins, and billowing smoke.
- **Aliases**: fBM, layered octaves, multi-scale turbulence
- **Common Symptoms**: The clouds/smoke/marble look too blobby and simple—add realistic fluffy small-scale detail on top of the big shapes; Make worn rust look natural both far away and up close
- **Example Prompt**: Layer multiple scales of fine detail over the big shapes so clouds, stone veins, and smoke look rich and natural from far away all the way up close, without noisy flicker in the distance.
- **Owning Roles**: `technical_artist`, `environment_artist`, `character_artist`
- **Guidance**: Sum 3–6 octaves (lacunarity ~2.0, gain/persistence ~0.5, rotating each octave by a 2x2 irrational matrix to eliminate axis-aligned grid artifacts); apply domain warping (fBM(p + fBM(p))) for marble/swirling ink/smoke; clamp octave count by screen-space derivative (fwidth) or distance to prevent far-field aliasing and cap mobile fragment ALU cost (bake static fBM to tileable textures whenever dynamic warping isn't needed).
- **Tradeoff**: Adds rich multi-scale natural detail for clouds and terrain, at linearly scaling ALU cost per added octave.
- **Verification**: Check both wide views and close-ups for believable organic texture.

## Studio Core (Materials and surfaces)

### BRDF
- **Plain English**: Normalize directional reflectance
- **Aliases**: reflectance function
- **Common Symptoms**: nonphysical highlights
- **Example Prompt**: Address BRDF so the player sees clean results verified by: Check white furnace energy.
- **Owning Roles**: `technical_artist`
- **Guidance**: Normalize directional reflectance
- **Tradeoff**: model constraints
- **Verification**: Check white furnace energy

### GGX / microfacet model
- **Plain English**: Use consistent roughness distribution
- **Aliases**: ggx, microfacet model
- **Common Symptoms**: highlight tails wrong
- **Example Prompt**: Address GGX / microfacet model so the player sees clean results verified by: Sweep roughness on spheres.
- **Owning Roles**: `technical_artist`
- **Guidance**: Use consistent roughness distribution
- **Tradeoff**: bright outliers
- **Verification**: Sweep roughness on spheres

### Multi-scatter / energy compensation
- **Plain English**: Compensate lost multiple scattering
- **Aliases**: energy compensation, multi scatter
- **Common Symptoms**: rough metals too dark
- **Example Prompt**: Address Multi-scatter / energy compensation so the player sees clean results verified by: Measure rough furnace response.
- **Owning Roles**: `technical_artist`
- **Guidance**: Compensate lost multiple scattering
- **Tradeoff**: extra lookup
- **Verification**: Measure rough furnace response

### Sheen
- **Plain English**: Add grazing fiber response
- **Aliases**: fabric sheen
- **Common Symptoms**: cloth looks plastic
- **Example Prompt**: Address Sheen so the player sees clean results verified by: Compare cloth at glancing angles.
- **Owning Roles**: `technical_artist`
- **Guidance**: Add grazing fiber response
- **Tradeoff**: energy gain
- **Verification**: Compare cloth at glancing angles

### Translucency / transmission
- **Plain English**: Separate transmitted and reflected light
- **Aliases**: transmission, translucency
- **Common Symptoms**: glass looks opaque
- **Example Prompt**: Address Translucency / transmission so the player sees clean results verified by: Inspect layered panes.
- **Owning Roles**: `technical_artist`
- **Guidance**: Separate transmitted and reflected light
- **Tradeoff**: sorting errors
- **Verification**: Inspect layered panes

### Thin-film interference
- **Plain English**: Vary interference by thickness and angle
- **Aliases**: iridescence
- **Common Symptoms**: soap lacks rainbow
- **Example Prompt**: Address Thin-film interference so the player sees clean results verified by: Sweep film thickness.
- **Owning Roles**: `technical_artist`
- **Guidance**: Vary interference by thickness and angle
- **Tradeoff**: color aliasing
- **Verification**: Sweep film thickness

### Texture bombing / anti-tiling
- **Plain English**: Randomize seamless patch sampling
- **Aliases**: anti tiling, texture bombing
- **Common Symptoms**: obvious texture repeats
- **Example Prompt**: Address Texture bombing / anti-tiling so the player sees clean results verified by: Inspect wide terrain for patterns.
- **Owning Roles**: `technical_artist`
- **Guidance**: Randomize seamless patch sampling
- **Tradeoff**: lost features
- **Verification**: Inspect wide terrain for patterns

### Weathering / wear masks
- **Plain English**: Place wear by exposure and use
- **Aliases**: wear masks, weathering
- **Common Symptoms**: props look pristine
- **Example Prompt**: Address Weathering / wear masks so the player sees clean results verified by: Compare sheltered and exposed areas.
- **Owning Roles**: `technical_artist`
- **Guidance**: Place wear by exposure and use
- **Tradeoff**: repeated patterns
- **Verification**: Compare sheltered and exposed areas

### Wetness / puddles
- **Plain English**: Pool water in depressions and lower roughness
- **Aliases**: puddles, wetness
- **Common Symptoms**: rain leaves ground dry
- **Example Prompt**: Address Wetness / puddles so the player sees clean results verified by: Compare dry and wet slopes.
- **Owning Roles**: `technical_artist`
- **Guidance**: Pool water in depressions and lower roughness
- **Tradeoff**: overly glossy ground
- **Verification**: Compare dry and wet slopes

### Snow / dust accumulation
- **Plain English**: Mask deposits by orientation and shelter
- **Aliases**: snow accumulation, dust accumulation
- **Common Symptoms**: snow sticks to walls
- **Example Prompt**: Address Snow / dust accumulation so the player sees clean results verified by: Inspect overhangs and slopes.
- **Owning Roles**: `technical_artist`
- **Guidance**: Mask deposits by orientation and shelter
- **Tradeoff**: static buildup
- **Verification**: Inspect overhangs and slopes

### Scanned / photogrammetry materials
- **Plain English**: Remove captured illumination
- **Aliases**: photogrammetry materials, scanned materials
- **Common Symptoms**: baked lighting in textures
- **Example Prompt**: Address Scanned / photogrammetry materials so the player sees clean results verified by: Relight under reversed direction.
- **Owning Roles**: `technical_artist`
- **Guidance**: Remove captured illumination
- **Tradeoff**: lost surface cues
- **Verification**: Relight under reversed direction
