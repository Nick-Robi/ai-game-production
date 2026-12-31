# Group 01: Lighting & Global Illumination

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **72**.

## Direct & Indirect Lighting

### Global Illumination (GI)
- **Plain English**: The way real sunlight or lamplight bounces off floors, walls, and ceilings to gently light up shadowed corners with subtle color bleed (like a red rug tinting a nearby white wall slightly warm).
- **Aliases**: GI, global illumination, bounced scene light, room bounce
- **Common Symptoms**: Shadows indoors look pitch black and dead; The room feels flat like an old 2005 game; Sunlight hits the floor but doesn't brighten the rest of the room
- **Example Prompt**: Turn on bounced room lighting so sunlight hitting the floor softly lifts the shadows on the walls and ceiling instead of leaving dark corners dead black.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Select GI strategy by target platform & time-of-day requirement: static worlds -> Baked Lightmaps + Light Probes/APV; dynamic day-night or moving sun -> Dynamic GI (Unity 6 APV Scenario Blending, Godot 4.7 SDFGI/VoxelGI, UE 5.9 Lumen). Enforce physical wall thickness >= 10–20 cm to stop light leaks and keep dielectric albedos clamped to [30–240 sRGB] so bounce energy stays physically plausible.
- **Tradeoff**: runtime GPU cost vs. memory/bake time.
- **Verification**: Compare bounce enabled and disabled; Walk into the shaded corners — does the room feel warm and natural now, or too bright?

### Baked GI
- **Plain English**: Calculating all the soft light bounces ahead of time while building the game and saving the result onto the walls and floors like a photograph, so the game looks lush even on phones and older laptops.
- **Aliases**: baked global illumination, precomputed GI, static baked lighting, lightmap baking, baked lighting
- **Common Symptoms**: Make the lighting look super cozy and realistic without making phones lag; This indoor shop never changes lighting, why is it so slow?; Shadows look flat on mobile
- **Example Prompt**: Pre-calculate the sunlit room bounces ahead of time so the parlour keeps its soft golden glow even on phones and laptops without slowing the game down.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Mark static architecture Contribute GI / Static; generate clean non-overlapping UV1 lightmap charts (>= 2–4 px padding); bake directional/color lightmaps (BC6H desktop / ASTC mobile) paired with Light Probes or APV for moving characters.
- **Tradeoff**: zero runtime bounce cost and smooth mobile 60 fps, but static lights/walls cannot move at runtime; disk/VRAM budget increases per lightmap atlas.
- **Verification**: Compare bounce enabled and disabled; Notice how the corners feel softly lit while frame rate stays locked — check if any furniture edges show dark smudges.

### Real-Time GI
- **Plain English**: Computing soft light bounces live every frame while you play, so opening a shutter, swinging a lantern, or moving from noon to sunset immediately shifts how light fills the room.
- **Aliases**: realtime GI, live global illumination, interactive bounce light
- **Common Symptoms**: When I open the door or carry a torch, the walls don't light up naturally; As the sun moves across the sky, the indoor bounce color stays stuck at noon
- **Example Prompt**: Enable live bounced lighting so moving light sources and time-of-day shifts naturally brighten nearby walls as they move.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Enable engine real-time GI backend matched to GPU tier (UE 5.9 Lumen Software/Hardware RT, Godot 4.7 SDFGI/VoxelGI, Unity 6 Enlighten Realtime GI or APV multi-scenario blending for smooth time-of-day on URP mobile). Bound GPU pass budget (<= 2.5 ms desktop 60 fps), verify temporal stability (0 flickering corners), and add Low-Tier probe fallback.
- **Tradeoff**: significant GPU cost and potential subtle lag/noise when lights jump suddenly.
- **Verification**: Measure response after light changes; Try advancing the time from morning to sunset — does the room color shift smoothly without flickering?

### Dynamic GI
- **Plain English**: Live bounced lighting specifically designed for worlds where walls, furniture, weather, or doors can change during gameplay without pre-baking anything.
- **Aliases**: dynamic global illumination, moving-world GI, runtime dynamic bounce
- **Common Symptoms**: When the player places new furniture or remodels the room, the old shadows stay frozen on the floor!; We have procedural levels so we can't pre-bake lighting
- **Example Prompt**: Switch player-customizable rooms away from frozen shadows to live dynamic room bounce, so placing or removing a cabinet updates the surrounding light right away.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Replace static lightmaps on player-modifiable zones with dynamic bounce (UE 5.9 Lumen with modular meshes <= 12 Surface Cache cards; Godot 4.7 SDFGI/VoxelGI; Unity 6 DDGI/SSGI on desktop or dynamic probe blending + contact occlusion on mobile). Disable static lightmap contribution on movable decor prefabs so no ghost shadows remain when players move furniture.
- **Tradeoff**: higher GPU/VRAM overhead and light-leak sensitivity on thin geometry (< 15 cm).
- **Verification**: Measure response after light changes; Try moving a piece of furniture — make sure no old shadow stays stuck on the floor.

### Indirect Lighting
- **Plain English**: All the soft, wrap-around light that reaches a surface after bouncing off something else (sky, floor, walls) rather than shining straight from a bulb or the sun.
- **Aliases**: indirect light, secondary lighting, ambient bounce, fill bounce
- **Common Symptoms**: The sunny side of my character looks great, but the shaded side is pure black mud; The shady side of buildings has zero detail
- **Example Prompt**: Lift the soft reflected light in the shaded areas so details on the dark side of buildings and faces stay readable with a gentle cool tint instead of turning muddy black.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Calibrate indirect diffuse intensity (0.8–1.2 physical scale), sky/hemisphere irradiance, and specular IBL balance against art_director's >= 3:1 value hierarchy so shadow areas preserve color-temperature separation (cool sky shadows against warm sun) with zero crushed-black [< 30 sRGB] pockets.
- **Tradeoff**: cranking indirect light too high washes out contrast and makes scenes look flat/milky.
- **Verification**: Compare bounce enabled and disabled; Check the shady side of the character — can you still read all the outfit folds clearly?

### Bounce Light
- **Plain English**: Light reflecting off a colored surface onto nearby surfaces — like sunlight bouncing off warm terracotta tiles to cast a cozy peach glow under a wooden table.
- **Aliases**: light bounce, color bleed, multi-bounce light, reflected glow
- **Common Symptoms**: Sunlight hits the warm floor, I want that warm glow to reflect up onto the ceiling and under the character's chin; Why does the room feel sterile instead of cozy?
- **Example Prompt**: Increase the warm light bouncing off the floor and walls so sunlit surfaces softly tint the undersides of tables and faces.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Configure >= 2–3 diffuse bounce iterations in Lightmapper/Lumen/Vork (std/final or std/path) or place low-intensity non-shadow-casting bounce fill lights on mobile/low-tier where real-time multi-bounce is unavailable. Verify albedo legality [30–240 sRGB] because over-saturated/illegal albedos (> 240) cause runaway neon color bleed.
- **Tradeoff**: extra bake time or GPU bounce passes; excessive saturation muddies skin tones.
- **Verification**: Plot convergence by bounce; Look under the eaves and around the character's chin — does it feel pleasantly warm without tinting makeup colors inaccurately?

### Light Probes
- **Plain English**: Invisible floating "light sensors" tucked around a room that measure the baked bounce light at each spot, so moving characters naturally brighten near windows and darken in hallways.
- **Aliases**: light probe group, SH probes, character indirect probes, moving-object GI probes
- **Common Symptoms**: The room looks warmly lit, but my character looks pasted-on and glowing in dark corners; When my character walks from outside into the shop, their brightness snaps suddenly
- **Example Prompt**: Place invisible lighting sensors across the doorway and inside the shop so characters smoothly pick up warm window light and dim naturally as they step into shade.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Place dense Light Probe tetrahedral grids (or upgrade to Unity 6 Adaptive Probe Volumes) around doorways, lighting transitions, window pools, and character head-height (1.2–1.7 m). Verify zero probes embedded inside solid wall meshes (causes black character pops).
- **Tradeoff**: cheap runtime SH evaluation (L1/L2), but coarse probe spacing causes light leaking across thin walls.
- **Verification**: Walk across probe boundaries; Walk back and forth across the doorway — does the character blend into the room without sudden brightness pops?

### Reflection Probes
- **Plain English**: Invisible 360-degree mini-cameras placed in rooms and streets that capture the surroundings so glass, water, mirrors, and shiny lipstick or brass reflect the actual room they are sitting in.
- **Aliases**: cubemap probes, environment reflection probes, box-projected reflections, box projection, reflection probes
- **Common Symptoms**: Metal and glass indoors are reflecting the outdoor sky!; My gold compact looks dull grey instead of shiny metallic; Reflections slide weirdly when I walk past a shiny wall
- **Example Prompt**: Capture local 360-degree room reflections for the parlour so brass, glass jars, and shiny cosmetics reflect the warm wooden interior instead of the outside sky.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Bake per-room local Reflection Probes (128–256 px cubemaps, HDR BC6H/ASTC) with Box Projection fitted to interior room bounding boxes and smooth blend distances across doorways; ensure Reflection Probe Blending is active on Desktop/Console and atlas-packed on Mobile (m_ReflectionProbeAtlas).
- **Tradeoff**: VRAM per cubemap and box-mismatch parallax errors if room bounds are sloppy.
- **Verification**: Walk across probe boundaries; Rotate the camera around a shiny bottle — do the reflections match the room around it?

### Irradiance Volumes
- **Plain English**: An automatic 3D grid of light sensors filling an entire neighborhood or building that adapts its density near walls and corners, saving artists from placing thousands of individual light probes by hand.
- **Aliases**: probe volumes, Adaptive Probe Volumes (APV), DDGI volumes, 3D light grids
- **Common Symptoms**: Characters get weird dark blotches walking through doorways; We want smooth morning-to-night lighting transitions across a whole village without hand-placing probes
- **Example Prompt**: Upgrade the area to an automatic 3D lighting grid that hugs doorways and walls tightly, preventing light leaks and keeping moving characters smoothly lit across the whole village.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Configure Unity 6 Adaptive Probe Volumes (APV) (m_LightProbeSystem = 1, L1 SH bands on mobile / L2 on desktop, virtual offset + dilation enabled to kill wall leaks, Scenario Blending for day/night) or Blender EEVEE Irradiance Volume / Godot 4.7 LightmapGI probe subdivisions. Budget memory (<= 64–256 MB streaming pool) and test thin wall boundaries (>= 15 cm).
- **Tradeoff**: higher VRAM and bake setup complexity vs. vastly cleaner seamless open-world GI.
- **Verification**: Move lights near thin walls; Walk near interior walls — check that no dark smudges or outdoor glow bleed through.

### Lightmaps
- **Plain English**: Special saved "lighting images" painted onto floors, walls, and buildings ahead of time so the game only has to look up a picture instead of recalculating complex shadows every frame.
- **Aliases**: baked lightmaps, shadowmask, directional lightmap, baked light textures
- **Common Symptoms**: Shadows on the walls look blocky and pixelated; Why is my game file size huge after baking lighting?; Why do static buildings look blurry in shadowed areas?
- **Example Prompt**: Sharpen the saved wall-and-floor lighting maps in the main rooms while keeping distant buildings lightweight so shadows stay crisp without bloating memory.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Calibrate lightmap texel density (10–40 texels/m hero interiors, 4–10 texels/m exterior vista), pack into 1024×1024 or 2048×2048 atlases (BC6H/dLDR/RGBM or ASTC mobile), enable bicubic lightmap filtering (m_PrefilterBicubicLightmapSampling) and Shadowmask mixed lighting for seamless near-real-time / far-baked shadows.
- **Tradeoff**: VRAM & disk footprint scale quadratically with texel density.
- **Verification**: Look closely at wall corners and window frames — are the shadow edges smooth instead of blocky?

### Lightmap UV
- **Plain English**: A tidy, flat blueprint laying out every face of a 3D wall or prop with zero overlapping pieces and breathing room between edges, so saved lighting never bleeds from a dark corner onto a sunlit surface.
- **Aliases**: UV1 lightmap, UV2 lightmap channel, non-overlapping lightmap unwrap, bake UVs
- **Common Symptoms**: There are weird black blotches and glowing bright seams along wall corners; Why did shadows from the back of the building appear on the front wall?
- **Example Prompt**: Lay out a clean non-overlapping lighting map for the building surfaces with breathing room between edges so shadows stay where they belong.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Unwrap dedicated non-overlapping UV1 (Unity/Godot) / UV2 (Blender/UE5) charts aligned to texel grids with >= 2–4 px margin padding at target lightmap resolution; validate via blender-asset-qa (qa_check.py) and grading_rubric.py (< 3.0 cap on overlapping lightmap UVs).
- **Tradeoff**: slightly more vertex splits along UV seams; prevents irreversible baking artifacts.
- **Verification**: Check the wall corners and trim — are the weird dark blotches and bright edge seams gone?

### Directional Light
- **Plain English**: A giant far-away light source like the sun or moon whose rays travel straight and parallel across the entire world, casting consistent shadows everywhere at once.
- **Aliases**: sun light, moon light, parallel light, infinite sky light
- **Common Symptoms**: Make it feel like golden-hour afternoon sun; The whole village looks overcast — give me crisp sunlight from the left; Moonlight at night feels too harsh and bright
- **Example Prompt**: Angle the main sunlight lower across the street with a warm late-afternoon tint so rooftops and characters cast long, clear shadows across the cobbles.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Configure single primary shadow-casting Directional Light per outdoor scene anchored to photometric illuminance (80,000–120,000 lux noon sun, 10,000–25,000 lux golden hour, 0.2–1.0 lux stylized moonlight shifted cool #7FA6D6 — never black-crushed) with 15°–35° hero grazing angles to carve silhouettes (>= 3:1 value separation).
- **Tradeoff**: casting shadows across large distances demands Cascaded Shadow Maps.
- **Verification**: Does the sun direction make the scene feel warm and easy to read?

### Point Light
- **Plain English**: A bare light bulb, candle, or hanging lantern that shines equally outward in every direction like a glowing sphere and fades out with distance.
- **Aliases**: omni light, bulb light, lantern light, radial light
- **Common Symptoms**: Put a warm candle glow on the vanity table; Make the street lanterns cast cozy warm pools of light at dusk; Too many lamps in the tavern are making the frame rate tank!
- **Example Prompt**: Place warm glowing bulb lights inside the hanging lanterns and vanity candles, tuned so each pool stays cozy around its lamp without bogging down frame rate.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Place Point Lights with physically plausible inverse-square attenuation and strict outer attenuation radii (2–8 m, never overlapping > 4 per object in Forward URP without Forward+/Clustered); disable realtime cube shadow maps on minor decorative bulbs (6 shadow passes per point light!) or bake static lamps into Mixed/Baked GI.
- **Tradeoff**: realtime shadow-casting point lights cost 6× shadow rendering overhead.
- **Verification**: Walk down the evening lane — do the warm pools guide your eye cleanly?

### Spot Light
- **Plain English**: A light shaped like a cone or beam — like a theater spotlight, desk lamp, headlight, or flashlight — lighting only what sits inside its cone with a soft or sharp outer edge.
- **Aliases**: cone light, flashlight, stage spotlight, focused lamp
- **Common Symptoms**: Put a soft overhead salon lamp directly over the makeup chair; Make the character's flashlight sweep a sharp beam across the alley; Focus attention on the main doorway
- **Example Prompt**: Aim a focused overhead lamp straight down onto the vanity chair with a gentle soft edge so the character's face stands out clearly from the background.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Configure Spot Light with inner/outer cone angle (25°–45° inner, 50°–70° outer for soft penumbra falloff), bounded range, single frustum shadow map (512–1024 px if hero-critical, 0 shadow on fill spots), and optional cookie/IES profile for realistic lampshade scallops.
- **Tradeoff**: 6× cheaper to shadow than a Point Light (1 shadow map vs 6), ideal for hero pools.
- **Verification**: Does the chair feel like the natural focal point of the room?

### Area Light
- **Plain English**: Light coming from a broad glowing surface — like a sunlit windowpane, studio softbox, or frosted ceiling panel — creating buttery-soft shadows that stay crisp right where objects touch and feather smoothly further away.
- **Aliases**: area lights, softbox light, window panel light, finite emitter, area light
- **Common Symptoms**: The shadows on the face look too harsh like a bare flashlight — make it feel like soft daylight coming through a big studio window; I want flattering beauty-studio lighting
- **Example Prompt**: Replace the harsh pinpoint light with broad window-style softbox lighting so shadows gently wrap around the face and give soft, flattering reflections in the eyes.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Use Baked Area Lights in Unity URP / mobile (URP Forward lacks real-time analytic LTC area lights), real-time LTC Area Lights in HDRP / UE 5.9 / Three.js RectAreaLight (RectAreaLightUniformsLib), or baked softbox + directional proxy for real-time characters. Match window physical dimensions (1.2×1.8 m) so specular eye catchlights look naturally rectangular rather than tiny dots.
- **Tradeoff**: real-time analytic area lights are expensive on mobile; bake for static rooms and pair with soft proxy fill for dynamic characters.
- **Verification**: Check penumbra by distance; Check the cheek and nose shadows — do they feel soft and studio-like now?

### Rect Light
- **Plain English**: A rectangular glowing panel light — like a TV screen, shop window, lightbox sign, or overhead fluorescent bar — casting directional soft light from a flat rectangle shape.
- **Aliases**: rectangular light, panel light, window portal light, strip light
- **Common Symptoms**: Make the glowing shopfront display window spill soft light onto the sidewalk; Put a glowing vanity mirror strip light around the makeup mirror
- **Example Prompt**: Add rectangular panel lights matching the exact shape of the shop window and vanity mirror frame so the light spills naturally across the counter without lighting up the back wall behind it.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Author UE 5.9 RectLight (with barn-door angle + source texture) / Unity HDRP Rectangle Area Light / Blender Area (Rectangle) / Vork light: rectangle (inputs.size: [w, h]); in Unity URP or Godot 4.7 (no native realtime rect light), approximate real-time dynamic reflection/fill via baked rectangle lightmap + wide Spot/Line proxy or LTC shader lobe for hero close-ups like vanity mirrors.
- **Tradeoff**: barn-door shaping prevents unwanted light spill onto adjacent walls.
- **Verification**: Check penumbra by distance; Check the reflections on the glass — do they match the mirror's shape?

### Emissive Lighting
- **Plain English**: Making an object's own surface glow — like neon signs, glowing runes, fireflies, magic potions, or lit paper lanterns — and optionally letting that glow softly illuminate nearby surfaces.
- **Aliases**: emissive surfaces, emission maps, glowing material light, self-lit objects, emissive lighting, glowing surface light
- **Common Symptoms**: Make the paper lanterns and glowing crystals actually look lit up and cast a soft glow on nearby wood; My neon sign looks flat bright yellow instead of actually glowing
- **Example Prompt**: Make the lanterns glow softly on their own and spill a gentle matching tint onto the wood frames right beside them, without blinding the rest of the screen.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Separate self-emission (HDR emissive intensity > 1.0 feeding calibrated Bloom without blowing out hue under AgX/PBR Neutral) from nearby surface illumination (baked into Lightmaps via Emissive -> Baked, captured by UE5 Lumen / Godot VoxelGI, or backed by a cheap low-radius non-shadow Point Light for dynamic characters). Enforce <= 3 Hz PSE safety via scripts/shader_vfx_pipeline.py audit-pse if pulsing.
- **Tradeoff**: tiny high-intensity emissives cause GI firefly noise in ray/Lumen pipelines unless backed by explicit analytic lights.
- **Verification**: Check emitter and nearby surfaces; Do the glowing objects feel alive and grounded in the room?

### Image-Based Lighting (IBL)
- **Plain English**: Wrapping a 360-degree picture of the surrounding sky and world around every object so shiny metals, glossy fabrics, and skin naturally pick up realistic sky blues above and warm ground tones below.
- **Aliases**: IBL, environment lighting, cubemap lighting, sky reflection lighting
- **Common Symptoms**: Metal armor and glass look pitch black or flat plastic; Characters look disconnected from the outdoor sky color; Everything looks like it's lit in a dark vacuum
- **Example Prompt**: Wrap realistic sky-and-ground environment reflections around every surface so metals gleam with sky tones on top and warm ground tones underneath instead of looking flat grey.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Supply calibrated linear HDR 16-bit/32-bit .exr/.hdr cubemaps convolved into split-sum diffuse irradiance + GGX prefiltered specular mip chains (PMREMGenerator in Three.js, Skybox/Reflection Probe in Unity/Godot, SkyLight in UE5). Validate neutral greyball (0.18) + chrome/matte spheres so IBL intensity never clips highlights (<= 5% clipped pixels) or breaks [30–240 sRGB] albedo balance.
- **Tradeoff**: static IBL does not self-shadow indoors without local Reflection Probes / Specular Occlusion.
- **Verification**: Rotate a reference sphere; Turn the camera around the character's jewelry and eyes — do the surfaces feel anchored in the world?

### HDRI Skybox
- **Plain English**: A high-dynamic-range 360-degree sky dome photo (capturing both blazing sun brightness and delicate cloud shadows) that surrounds the entire world as both the visible sky background and the natural outdoor light source.
- **Aliases**: HDRI sky, 360 HDR sky, panoramic environment map, HDRI dome
- **Common Symptoms**: Replace this flat blue background with a rich sunset sky that actually lights the whole world in golden tones; Give me a bright studio lighting dome for inspecting characters
- **Example Prompt**: Replace the plain background with a full 360-degree golden-hour sky dome and line up the directional sunlight with the sun in the clouds so shadows and reflections agree everywhere.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Source commercial-safe CC0 HDRIs (Poly Haven via scripts/asset_pipeline.py or Blockade Labs Skybox AI logged in asset_provenance.json / CREDITS.json, linear EXR/HDR 2K–4K BC6H/ASTC_HDR), align primary Directional Light azimuth/elevation with the HDRI sun hotspot so shadows match sky highlights, and keep VRAM capped (<= 8–16 MB compressed).
- **Tradeoff**: static clouds/sun angle unless swapped/blended by time-of-day or replaced by procedural Sky Atmosphere.
- **Verification**: Rotate a reference sphere; Look up and around the horizon — does the sky mood match the light falling on the village?

### Ambient Light
- **Plain English**: A gentle, directionless base glow across the entire scene that keeps shadows from turning into unreadable black voids — ideally using a subtle sky color from above and a warm ground bounce color from below.
- **Aliases**: ambient fill, base scene fill, hemisphere ambient, minimum shadow lift
- **Common Symptoms**: Nighttime is so dark I literally can't see where to walk!; Shadows are way too pitch-black and harsh; Everything looks washed-out grey and has no depth
- **Example Prompt**: Tune the subtle sky-and-ground fill light so night scenes feel moody and blue without hiding walkways or turning shadows into unreadable black holes.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Replace flat uniform ambient color (which destroys 3D form) with a Trilight / Hemisphere Gradient (Sky / Equator / Ground) or Skybox SH irradiance calibrated so night shifts color temperature (cool indigo/slate) and value without dropping playable silhouettes below >= 3:1 focal luminance contrast (art_director rule).
- **Tradeoff**: raising flat ambient too high destroys shadow depth and makes characters look like unlit stickers.
- **Verification**: Try walking through the shadowed alley — can you clearly spot doorways and characters while keeping the cozy night mood?

## Shadows

### Shadow Mapping
- **Plain English**: How a game engine figures out what is in shadow: it takes a quick hidden "distance snapshot" from the light's point of view so anything hidden behind a wall or person knows it shouldn't get hit by that light.
- **Aliases**: shadow maps, depth shadows, cast shadows, sun shadow map
- **Common Symptoms**: Objects aren't casting shadows on the ground; Shadows look super jagged, blocky, and stair-stepped like Minecraft pixels; Shadows suddenly pop out of existence 20 feet away
- **Example Prompt**: Tighten the sunlight's shadow coverage around the camera and raise its resolution so building and character shadows stay sharp instead of jagged and blocky.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Configure shadow map resolution by tier (2048–4096 px desktop, 1024–2048 px mobile floor, 512–1024 px low-tier), fit shadow distance tightly to gameplay camera frustum (20–55 m stylized town, 100–250 m open vista), and strip shadow casting from tiny non-silhouette clutter (grass blades, tiny tabletop pins).
- **Tradeoff**: larger shadow maps sharpen edges at higher GPU memory/fill cost.
- **Verification**: Inspect near and distant edges; Look at the shadows on the pavement near your feet — do the edges look clean now?

### Cascaded Shadow Maps (CSM)
- **Plain English**: Splitting sunlight shadows into 2 to 4 layered zones — super crisp right in front of the player, medium sharpness mid-range, and lightweight far away — so close shadows stay razor sharp even in big outdoor worlds.
- **Aliases**: CSM, cascaded shadows, shadow cascades, directional shadow splits
- **Common Symptoms**: Shadows look super blurry right in front of my character whenever I'm outdoors; There's a weird moving line across the ground where shadows suddenly get blurry as I walk!
- **Example Prompt**: Layer the outdoor shadows into near, mid, and far sharpness zones with smooth blending between them so shadows right by your character stay crisp without a visible blur line moving across the road.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Enable 4 cascades on Desktop/Console (splits: 0.067 / 0.20 / 0.467, shadowDistance: 60–150 m), 2 cascades on Mobile Floor (split: 0.25, shadowDistance: 35–45 m), and 1 tight cascade (20 m) on Android Low-Tier; enable texel-snapped cascade stabilization and 0.15–0.20 cascade border blend to eliminate shimmering and hard split seams.
- **Tradeoff**: each extra cascade adds a full shadow-caster draw pass (CPU + GPU).
- **Verification**: Pan across cascade splits; Walk down the street watching the ground ahead — are shadows sharp up close with no sudden jump?

### Percentage-Closer Filtering (PCF)
- **Plain English**: Softening jagged, staircase-like shadow edges by checking several neighboring shadow pixels and blending them smoothly together.
- **Aliases**: PCF, soft shadow filtering, smooth shadow edges, multi-tap shadow filter
- **Common Symptoms**: Shadow edges look saw-toothed and pixelated up close; Shadows shimmer like crawling ants when the camera moves
- **Example Prompt**: Turn on smooth shadow-edge filtering to melt away the staircase jaggies along shadow borders.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Enable hardware-accelerated PCF (URP Soft Shadows Quality Medium/High 5×5 or 7×7 tent filter on desktop; Low 4-tap PCF on mobile; Godot SHADOW_FILTER_PCF5/PCF13; Three.js PCFSoftShadowMap). Pair with texel-grid stabilization for directional lights.
- **Tradeoff**: uniform softness regardless of distance from the casting object, plus extra shadow texture taps per lit pixel.
- **Verification**: Check hard contact and soft distant edges; Look closely at tree and building shadows on the ground — do the edges look clean and smooth when you pan the camera?

### Percentage-Closer Soft Shadows (PCSS)
- **Plain English**: Smarter soft shadows that stay crisp and tight right where a shoe or table leg touches the floor, then gradually blur and feather softer further away — just like real sunlight!
- **Aliases**: PCSS, contact-hardening shadows, variable softness shadows, realistic soft shadows
- **Common Symptoms**: Shadows look equally blurry right under feet as they do far away — it makes things feel slightly disconnected; I want realistic cinema-style soft shadows that sharpen where objects touch
- **Example Prompt**: Enable realistic distance-softening shadows on desktop so shadows stay crisp right where shoes and furniture touch the ground and gently feather out further along the floor.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Enable PCSS blocker-search + variable-radius PCF on Desktop/Console (Unity HDRP PCSS, Godot 4.7 light_angular_distance > 0 PCSS, UE 5.9 Virtual Shadow Maps/Ray-Traced soft shadows); fall back to fixed PCF + short-range Contact Shadows on Mobile TBDR (PCSS blocker search exceeds mobile ALU/bandwidth budgets).
- **Tradeoff**: high fragment texture-tap cost (16–32+ taps/pixel), requiring blue-noise jitter + TAA to avoid banding.
- **Verification**: Check hard contact and soft distant edges; Check where a chair leg meets the floor versus the top of the chair's shadow — does it feel grounded and natural?

### Variance Shadow Maps (VSM)
- **Plain English**: A fast soft-shadow technique that stores statistical averages so the engine can smoothly blur shadows just like a normal photo — great for silky-soft shadows, though overlapping objects can sometimes cause faint light leaks.
- **Aliases**: VSM, variance shadows, filterable shadow maps, moment shadow maps
- **Common Symptoms**: Can we get super soft dreamy shadows cheaply?; Why is there a faint glowing halo bleeding through the middle of overlapping shadows?
- **Example Prompt**: Adjust the soft-shadow blending and clamp light bleed so overlapping furniture and tree shadows don't glow pale through each other.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Apply VSM (RG16F/RG32F moments + separable Gaussian blur + lightBleedReduction clamp 0.2–0.4) only for specialized soft-shadow spotlights or custom stylized passes (Three.js VSMShadowMap / custom shaders); prefer PCF/PCSS or Exponential VSM (EVSM) when heavy multi-layer occluders (foliage, railings) would cause VSM light bleeding.
- **Tradeoff**: fast separable blur and mipmapping support vs. 2× shadow-buffer precision and light-bleeding artifacts on stacked occluders.
- **Verification**: Check where two shadows overlap on the floor — does the overlap stay cleanly dark?

### Contact Shadows
- **Plain English**: Tiny, razor-crisp dark shadows tucked right into the hairline gap where shoes meet pavement, cups sit on tables, or eyelashes meet skin — immediately stopping objects from looking like they are floating.
- **Aliases**: contact shading, micro shadows, grounding shadows, feet shadows
- **Common Symptoms**: My characters and tabletop props look like they're floating half an inch off the surface!; Small details like jewelry, lashes, and cups don't feel grounded on the table
- **Example Prompt**: Add tight grounding shadows right underneath shoes, tabletop props, and small facial details so everything sits solidly on its surface instead of hovering.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Enable short-range screen-space ray-marched Contact Shadows (0.05–0.3 m world ray length) on Desktop/Console, or dedicated baked/analytical contact occlusion / AnimeFaceMakeupContactShadow / soft decal foot-blobs on Mobile TBDR where full-screen ray marches cost too much bandwidth. Fade smoothly near screen edges to avoid disocclusion pops.
- **Tradeoff**: screen-space depth only sees on-screen geometry and can thin out at viewport borders.
- **Verification**: Inspect object bases during pans; Look at the character's feet on the floor and bottles on the vanity — do they feel firmly planted now?

### Screen-Space Shadows
- **Plain English**: Computing all the main sunlight shadows into one clean screen-sized overlay first before painting materials, so intricate overlapping details get sharp shadows and each pixel doesn't have to repeat shadow math over and over.
- **Aliases**: screen space shadows, deferred shadow resolve, full-screen shadow mask
- **Common Symptoms**: Can we combine crisp close-up shadow detail with regular sun shadows without making every material super heavy?; Transparent items aren't picking up the same crisp shadows
- **Example Prompt**: Route the main shadow math into a shared high-precision screen pass on desktop so close-up details get crisp shadows without slowing down complex materials.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Use Unity URP ScreenSpaceShadows Renderer Feature (when Deferred or Depth Pre-Pass is already active on Desktop/Console) or UE 5.9 Screen-Space Contact Shadows paired with Shadow Maps; avoid enabling an extra Depth Pre-Pass + Screen-Space Shadow buffer on Mobile TBDR (m_RequireDepthTexture: 0) unless already paying for depth priming.
- **Tradeoff**: saves per-material shadow sampling in complex Forward+ scenes at the cost of a full-screen resolve target and bandwidth.
- **Verification**: Inspect object bases during pans; Inspect railings and fine trim — are shadows cleaner while frame rate stays smooth?

### Ray-Traced Shadows
- **Plain English**: Tracing invisible pinpoint light beams directly from every pixel toward the light using modern graphics-card ray-tracing hardware, producing razor-accurate shadows with zero pixel blocks, zero gaps, and natural softness.
- **Aliases**: RT shadows, hardware ray-traced shadows, DXR/Vulkan RT shadows
- **Common Symptoms**: Even high-res shadows still look slightly blocky on thin lace; fences; and hair — can we make high-end PC shadows look like an animated movie?
- **Example Prompt**: Enable movie-grade ray-traced shadows for the High PC quality tier so thin fences, window muntins, and hair cast clean, naturally soft shadows with zero jagged blocks, while keeping standard smooth shadows on laptops and phones.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Gate Hardware Ray-Traced Shadows (DXR 1.1 / Vulkan VK_KHR_ray_query, UE 5.9 Hardware RT, Unity HDRP RT Shadows, Vork std/final/std/path) strictly to Desktop High/Ultra PC & Current-Gen Console profiles backed by SVGF/NRD temporal denoising (1 spp) and BVH/TLAS maintenance. Always keep CSM/PCF fallback for non-RT GPUs, macOS M2 budget tiers, and Mobile.
- **Tradeoff**: high GPU/BVH cost and temporal denoiser trailing on fast thin alpha geometry.
- **Verification**: Compare thin fence, lace, and hair shadow edges against CSM/PCF on Desktop High and confirm zero jagged stair-stepping or denoiser ghosting.

### Signed Distance Field (SDF) Shadows
- **Plain English**: Using invisible smooth 3D shape maps (or specially painted face light maps) that tell the game instantly how far light is from an object — creating silky long-distance outdoor shadows OR clean, flattering anime face shadows with zero ugly nose polygons.
- **Aliases**: SDF shadows, distance field shadows, mesh distance field shadows, SDF face shadows
- **Common Symptoms**: Harsh ugly triangular shadow blobs appear across my anime character's nose and cheeks when the sun turns!; Distant mountains and towers stop casting shadows too close to the player
- **Example Prompt**: Wire up smooth shape-guided face shadows so as sunlight rotates around the character, the cheek and nose shadows sweep smoothly like hand-drawn anime art instead of breaking into harsh polygonal blobs.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Distinguish two vital uses: (1) Stylized Anime Face SDF Shadows: bake 8-angle threshold SDF face shadow map (TEXCOORD_1 / face atlas) comparing light yaw against forward/right head vectors so nose/cheek shadow shapes stay clean and hand-art-directed from every camera angle (SGMaka AnimeFaceMakeupURP); (2) World Far-Field SDF Shadows: UE 5.9 Distance Field Shadows (beyond CSM distance) or Godot SDFGI occlusion.
- **Tradeoff**: stylized face SDFs need clean symmetrical authoring; world SDFs require watertight proxy volumes and cannot shadow skeletal meshes directly.
- **Verification**: Spin the light slowly around the face — does the shadow glide cleanly?

### Shadow Bias
- **Plain English**: A tiny invisible safety nudge applied to shadows so surfaces don't accidentally cast speckled stripes onto themselves — too little causes fuzzy stripes, too much makes shadows detach and float away.
- **Aliases**: depth bias, normal bias, shadow offset, shadow nudge
- **Common Symptoms**: There are weird flickering stripes on flat walls; OR when I fixed the stripes the shadows floated away from the walls!
- **Example Prompt**: Balance the shadow alignment offset so flat walls stay free of ugly stripes while shoes and furniture stay firmly connected to their shadows.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Tune Slope-Scaled Depth Bias + Normal Bias (URP m_ShadowDepthBias, m_ShadowNormalBias, Godot shadow_bias/shadow_normal_bias, Three.js shadow.bias + shadow.normalBias) jointly per cascade, preferring Normal Bias (0.02–0.05 m) over aggressive Depth Bias to kill acne without detaching contact shadows; verify grazing sunlit walls AND grounded shoes simultaneously.
- **Tradeoff**: classic seesaw between Shadow Acne (too low) and Peter-Panning (too high).
- **Verification**: Test grazing surfaces and grounded props; Check both flat sunlit walls and chair legs on the floor — no stripes and no floating gaps?

### Shadow Acne
- **Plain English**: Ugly diagonal zebra stripes, dark speckles, or crawling static noise that show up on sunlit walls and faces when a surface mistakenly casts a shadow onto itself.
- **Aliases**: self-shadowing stripes, shadow banding artifact, shadow speckles, z-fighting shadows
- **Common Symptoms**: Why are there weird shimmering zebra stripes / dirty speckled bands across my sunlit walls and characters' faces?
- **Example Prompt**: Eliminate the shimmering zebra stripes on the sunlit walls by tightening shadow precision and tuning the surface offset without disconnecting any ground shadows.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Diagnose root cause before raising bias blindly: check near-clip plane (push camera/shadow near plane up from 0.01 to 0.1–0.3 m for depth precision), tighten shadow distance, enable front-face culling in shadow pass where geometry is closed/watertight (>= 10 cm walls), and increase normalBias incrementally (+0.01 steps) until striping vanishes at grazing light angles.
- **Tradeoff**: over-correcting introduces Peter-Panning.
- **Verification**: Test grazing surfaces and grounded props; Look across the flat plaster walls as the sun moves — are the stripes completely gone?

### Peter-Panning
- **Plain English**: When an object's shadow pulls away from its base like Peter Pan's runaway shadow, leaving a bright gap under shoes, walls, or furniture so everything looks like it is hovering in mid-air.
- **Aliases**: detached shadows, floating shadows, disconnected shadow gap
- **Common Symptoms**: Shadows don't touch the bottom of my characters' shoes!; There's a weird bright gap between the wall and its shadow on the floor — everything looks floating
- **Example Prompt**: Pull the detached shadows back right up against the bases of walls, shoes, and furniture and give thin walls real thickness so nothing looks like it's hovering.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Reduce excessive depthBias (shift stabilization to smaller normalBias), ensure walls/floors have real thickness (>= 10–20 cm, never single-sided planes), tighten shadow cascade near range, and layer short-range Contact Shadows / baked foot AO so base contact stays rock-solid.
- **Tradeoff**: lowering bias too aggressively re-introduces Shadow Acne on grazing slopes.
- **Verification**: Test grazing surfaces and grounded props; Check the bottom of the doorway and the character's feet — do the shadows meet the ground cleanly now?

### Penumbra
- **Plain English**: The soft, fuzzy outer transition border of a shadow where light is only partially blocked — wider and dreamier on cloudy days or near big windows, razor-thin under harsh desert sun.
- **Aliases**: soft shadow edge, shadow feathering, half-shadow rim, outer shadow blur
- **Common Symptoms**: The shadows look like harsh black paper cutouts — soften the outer edge so it feels gentle and cozy; Make the noon shadows sharper and crisper
- **Example Prompt**: Soften the outer border of the cast shadows so they transition gently like warm afternoon daylight instead of sharp cardboard cutouts.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Author angular sun size (0.53° clear sun for tight penumbra, 3°–8° stylized cozy overcast/golden softness) and light source radius (Area/Spot/PCSS/RT) to physically control penumbra growth with occluder distance; on mobile PCF, tune filter radius (SoftShadowQuality) and ambient fill contrast to convey soft penumbra affordably.
- **Tradeoff**: wide penumbras demand larger filter kernels or denoising samples.
- **Verification**: Check penumbra by distance; Do the shadows feel cozy and natural, or would you like them crisper?

### Umbra
- **Plain English**: The darkest solid core right inside a shadow where direct light is completely blocked — giving scenes rich depth and crisp contrast when kept cleanly tinted instead of dead black.
- **Aliases**: shadow core, full shadow interior, deep shadow center
- **Common Symptoms**: Shadows feel weak and milky even right underneath a roof overhang; The deep parts of shadows are pure black ink with zero color
- **Example Prompt**: Deepen the core shadows under roof overhangs while keeping a gentle cool blue tint inside them so the scene has strong depth without turning dark areas into unreadable black ink.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Calibrate shadow strength (0.75–0.92 stylized vs. 1.0 physical with GI fill), indirect bounce tint, and shadow-floor clamping (>= 0.11 sRGB in stylized palettes like SGMaka) so umbra cores read solidly darker than sunlit zones (>= 3:1 focal ratio) while preserving atmospheric hue (cool sky blue / warm twilight plum) and legibility.
- **Tradeoff**: weakening shadow strength too far makes scenes look washed-out and kills depth cues.
- **Verification**: Do the shaded porches feel rich and clear now?

## Atmospheric & Artistic

### Volumetric Lighting
- **Plain English**: Making the air itself catch light — so beams from windows, lamps, or headlights glow softly through mist, dust, or morning air with real 3D depth instead of looking invisible.
- **Aliases**: 3D light beams, lit air, dusty air light, participating light
- **Common Symptoms**: I want the air in the shop to feel magical and dusty with glowing light pouring through the window; Lanterns in the foggy night should have soft glowing halos around them in the air
- **Example Prompt**: Add glowing light-catching air around the windows and street lanterns so the space has soft, dreamy atmosphere while keeping characters clear to read.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Deploy Froxel Volumetric Fog (Desktop/Console) or stylized low-cost translucent cone meshes / fresnel depth-faded light-beam cards (<= 2× overdraw, near-plane camera fade >= 0.5 m) on Mobile TBDR; calibrate Henyey-Greenstein scattering anisotropy (g = 0.4–0.75 for forward glow) and albedo density so silhouettes remain >= 3:1 readable.
- **Tradeoff**: real-time 3D volumetrics cost 1.5–3.5 ms GPU on desktop and overwhelm mobile fill-rate unless approximated with cards.
- **Verification**: Move lights through fog; Does the haze feel magical and subtle, or is it clouding up the room too much?

### Volumetric Fog
- **Plain English**: True 3D fog that hugs valleys, catches colored light from lamps and sunsets, and lets solid buildings cast real dark shadow tunnels straight through the mist.
- **Aliases**: 3D fog, lit fog, depth-lit mist, volumetric mist
- **Common Symptoms**: Regular fog looks like a flat grey filter pasted over the screen; I want thick morning mist along the canal that glows golden where sunlight hits it and stays cool blue in the shadows
- **Example Prompt**: Switch the flat grey haze to true 3D lit mist along the canal so sunlight turns the mist warm gold while shadowed alleys stay cool blue, with a lightweight matching mist on mobile.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Enable engine Volumetric Fog (Unity HDRP Volumetric Fog / URP custom froxel pass on desktop, Godot 4.7 WorldEnvironment.volumetric_fog_enabled, UE 5.9 ExponentialHeightFog + VolumetricFog); pair with low-cost Height Fog + Distance Aerial Perspective fallback on Mobile Floor / Android Low-Tier so mobile maintains 60/30 fps without losing the artistic color script.
- **Tradeoff**: temporal reprojection trails if fast lights move rapidly through dense fog.
- **Verification**: Move lights through fog; Walk along the water — does the depth look dreamy without washing out nearby buildings?

### Froxel Fog
- **Plain English**: The clever 3D camera-grid trick modern games use to render glowing, shadowed 3D fog smoothly in real time by dividing the air in front of the camera into a neat stack of soft light-catching cells.
- **Aliases**: froxels, frustum voxel fog, 3D camera-grid fog, froxel fog, froxel volumetric fog
- **Common Symptoms**: My 3D fog looks blocky/striped near lamps or leaves ghostly smear trails when I turn the camera fast; Volumetric fog is tanking our frame rate!
- **Example Prompt**: Smooth out the 3D fog grid around nearby lamps and tighten its camera response so glowing mist stays silky with no blocky bands or smear trails when you turn quickly.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Tune froxel 3D texture grid (160×90×64 Desktop High, 128×72×48 Mid, off on Mobile TBDR), exponential Z-slice distribution (higher precision near camera 0.5–30 m), temporal reprojection blend (0.85–0.92 clamped on camera cuts to kill ghosting), and blue-noise slice jitter to erase depth banding.
- **Tradeoff**: finer froxel grids sharpen near-lamp beams at cubic 3D-texture VRAM/compute cost.
- **Verification**: Move lights through fog; Spin the camera past a lit lantern — does the mist stay clean and smooth?

### God Rays / Crepuscular Rays
- **Plain English**: Dramatic visible beams of sunlight streaming through tree canopies, clouds, cathedral windows, or alley gaps into slightly hazy air.
- **Aliases**: god rays, crepuscular rays, sunbeams, heaven rays, radial sun streaks
- **Common Symptoms**: I want dramatic beams of sunlight slanting down through the forest trees and high parlour windows; Give me dreamy morning sunbeams
- **Example Prompt**: Add slanted morning sunbeams streaming through the high windows and tree gaps so they stay visible no matter which way you turn the camera, gently fading as you walk through them.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Select method by camera/platform: (1) 3D Volumetric Shadowed Beams (Desktop/Console via Froxel Fog + shadow map sampling, works even when sun is offscreen); (2) Screen-Space Radial Blur (cheap post-pass, fades when sun leaves viewport); (3) Artist-Placed Depth-Faded Geometry Sunbeam Cards (best for Unity URP stylized interiors & Mobile TBDR — zero full-screen cost, art-directable angle, <= 2× overdraw, near-camera fade).
- **Tradeoff**: screen-space radial rays vanish as soon as the player looks away from the sun; geometry cards or 3D froxels persist from any angle.
- **Verification**: Move occluders across sun; Do the beams feel warm and atmospheric without blocking your view of characters?

### Rim Lighting
- **Plain English**: A crisp glowing highlight tracing the outer edges of a character's hair, shoulders, and silhouette so they pop cleanly off dark or busy backgrounds.
- **Aliases**: rim light, edge light, back-edge glow, silhouette highlight, Fresnel rim
- **Common Symptoms**: My character blends right into the dark background!; Make characters pop like anime or Pixar heroes with a nice bright edge outline; Give the hero a magical sunlit glow around their hair and shoulders
- **Example Prompt**: Add a subtle sunlight edge glow tracing the outline of characters' hair and shoulders so they stand out cleanly against darker rooms and busy streets, while fading naturally in deep shade.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Implement either physical kicker Back Light (portrait/cutscene) or view-dependent Fresnel Rim inside character master shader (pow(1.0 - saturate(dot(N, V)), rimPower) masked by directional light wrap + shadow attenuation so rim never glows inexplicably inside pitch-dark basements). Keep rim intensity calibrated against art_director grayscale value hierarchy (>= 3:1 figure-ground separation).
- **Tradeoff**: unmasked Fresnel rims make characters look plastic or radioactive indoors.
- **Verification**: Check the character against both bright walls and shaded alleys — do they stay crisp and easy to spot?

### Key / Fill / Back (Three-Point) Lighting
- **Plain English**: The classic photography and movie portrait recipe: one main Key light to sculpt the face, a softer Fill light on the opposite side to gently soften shadows, and a Back light behind the subject to separate hair and shoulders from the backdrop.
- **Aliases**: three-point lighting, 3-point studio lighting, key fill rim, portrait studio rig
- **Common Symptoms**: Make the character creator / makeup chair / shop preview look like a gorgeous professional photo studio; The character looks super flat and lifeless in the customization screen
- **Example Prompt**: Set up a classic three-light portrait studio around the vanity chair: a warm main light to shape the face, a gentle cool side fill to keep shadows flattering, and a subtle back light to lift the hair off the background.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Author calibrated 3-point portrait rig: Key (35°–45° azimuth, 25°–35° elevation, warm 5200–5600 K, intensity 1.0), Fill (-45° opposite azimuth, eye-level, cool 6500–7500 K, 0.25–0.40× key intensity — never casting competing double shadows), Back/Rim (135°–160° behind/above, 0.6–0.9× key, separating hair silhouette), plus locked exposure (EV100) so makeup/outfit colors maintain CIELAB ΔE₀₀ <= 2.0 accuracy.
- **Tradeoff**: keep portrait rigs layer-isolated from world lights so daytime shifts don't ruin cosmetic color judgment.
- **Verification**: Check how makeup colors and facial contours look now — flattering and color-accurate?

### Chiaroscuro
- **Plain English**: Bold, theatrical contrast between bright pools of light and deep, moody shadows — like a candlelit Renaissance painting or mystery movie — used to draw the player's eye straight to the drama.
- **Aliases**: high-contrast lighting, dramatic light and shadow, Rembrandt lighting, noir contrast
- **Common Symptoms**: Make this secret basement / gala cutscene feel super dramatic, moody, and theatrical like an oil painting; Everything is lit too evenly — I want pools of warm light surrounded by deep shadow
- **Example Prompt**: Dial back the overall room glow and focused warm pools of light on the key moments surrounded by deep, velvety twilight shadows for that theatrical painted look, while keeping doorways and interactive items clearly readable.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Lower ambient hemisphere fill (0.15–0.30× daylight baseline), concentrate >= 6:1 luminance pools onto narrative focal actors/props via tight Spot/Motivated lights, warm key (2700–3500 K) vs. deep indigo shadow tint (#1C2438, strictly >= 0.11 sRGB floor so displays never crush to pure #000000), and verify XAG/readability of interactive targets (>= 3:1).
- **Tradeoff**: high drama can hide gameplay interactables or obstacles unless wayfinding accents stay lit.
- **Verification**: Does the mood feel dramatic without making navigation frustrating?

### Motivated Lighting
- **Plain English**: Every patch of light in a scene visibly comes from a real thing in the world — a window, a candle, a streetlamp, a fireplace, or a glowing sign — instead of floating mysteriously out of nowhere.
- **Aliases**: story-driven lighting, practical lighting, diegetic light sources, justified lights
- **Common Symptoms**: Why is this dark hallway randomly glowing when there's no lamp or window?; Make the lighting feel believable and cozy like everything has a real source
- **Example Prompt**: Tie every pool of light in the parlour and street directly to visible candles, windows, and lanterns with matching warm or cool hues so nothing feels artificially lit out of nowhere.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Audit every scene light against visible world emitters (window, lantern, candle, hearth, skylight, moon). Anchor hidden artistic fill/bounce lights strictly to bounce off those visible sources with matching color temperature (1900 K candle, 2700 K tungsten lantern, 5600 K window skylight) and turn off lights cleanly when their physical fixture is turned off or unbuilt.
- **Tradeoff**: requires level/environment artists to place architectural windows, sconces, and lanterns along gameplay sightlines first.
- **Verification**: Look around the room — can you tell where every glow is coming from?

### Subsurface Scattering (SSS)
- **Plain English**: The soft, lifelike glow when light enters slightly translucent materials — like sunlight shining red-warm through human ears and cheeks, golden through autumn leaves, or milky through wax candles and jade.
- **Aliases**: SSS, skin scattering, waxy translucency, backlit skin and leaves
- **Common Symptoms**: Characters' skin looks like hard plastic mannequin paint instead of soft living skin; Tree leaves look like flat cardboard when the sun is behind them; Candles and frosted glass look dead and chalky
- **Example Prompt**: Add subtle light-through-skin warmth to characters' ears and cheeks and gentle sunlit glow through tree leaves so skin feels alive instead of plastic and canopies glow warmly against the sun, while keeping fine makeup lines razor-sharp.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Match SSS cost to target: Desktop/Console -> Screen-Space Separable SSS / Burley Diffusion Profile (UE5 Substrate/Subsurface Profile, Unity HDRP Diffusion Profile, Godot BaseMaterial3D.subsurface_scatter_enabled); Stylized / Mobile TBDR -> Pre-Integrated Skin BRDF LUT + Backlit Wrap/Thickness Map (thickness * pow(saturate(dot(-L, V)), p) * warmTint, 0 extra full-screen passes — ideal for anime skin & backlit foliage canopies). Calibrate scatter radius in world meters (1–3 mm skin, 5–15 mm wax/jade) so small props don't turn gummy/waxy.
- **Tradeoff**: over-wide scatter radius blurs facial pores and makeup edges.
- **Verification**: Backlight character ears, nostrils, and thin foliage; confirm warm subsurface transmission without waxy highlights or diffuse spill onto opaque props.

### Caustics
- **Plain English**: The dancing, shimmering web of bright light lines projected onto a canal floor, swimming pool tiles, boat hulls, or a tabletop beneath clear rippling water or cut crystal glass.
- **Aliases**: water light patterns, shimmering pool light, focused light ripples, glass light sparkles
- **Common Symptoms**: The canal water and fountain look lifeless — add those pretty dancing sunlight ripples on the stones underneath!; Make sunlight shining through the crystal perfume bottle project bright shimmering sparkles onto the wooden table
- **Example Prompt**: Project gentle, dancing sunlight ripples onto the canal stones beneath the water and soft refracted glints beside glass bottles so water and crystal feel sparkling and alive.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Use Projected Dual-Layer Scrolling Voronoï/Caustic Flipbook modulated by water depth, surface normal, and directional light mask (cheap, crisp on Unity URP / Godot / Three.js / Mobile; scripts/shader_vfx_pipeline.py toolkit-search caustics for MIT glsl-shader-toolkit dielectric/caustic reference math), reserving real-time ray/photon caustics strictly for offline Vork std/path renders or high-end trailers. Clamp shimmer frequency so reflections never exceed <= 3 Hz PSE safety or shimmer temporally under TAA.
- **Tradeoff**: projected caustics cost a single additive texture sample vs. prohibitive real-time photon tracing.
- **Verification**: Compare moving pool patterns; Watch the canal bed — does the shimmer feel natural and calming rather than distracting?

### Light Shafts
- **Plain English**: Soft, tangible columns of light cutting diagonally through a room from windows, skylights, or arches — especially cozy when tiny floating dust motes drift slowly across the beam.
- **Aliases**: sun shafts, window light beams, dusty sunbeams, volumetric shafts
- **Common Symptoms**: Put cozy slanted shafts of sunlight coming through the parlour dormer windows onto the wooden floor; Highlight the doorway with a welcoming column of light
- **Example Prompt**: Place soft, slanted shafts of daylight streaming through the windows, automatically synced to the moving sun angle and gently fading whenever you walk close so they never block your view.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Pair window-fitted stylized Light Shaft geometry (Fresnel edge fade + Depth fade + Camera near-clip fade >= 0.8 m, additive/premultiplied alpha <= 0.25 peak opacity, capped <= 2× overdraw) with low-count floating dust GPU particles (<= 40 motes) on Mobile/URP, or drive automatically from shadowed Volumetric Fog on Desktop/UE5. Always sync beam angle and tint to VillageDayClock / Directional Light rotation so shafts never disagree with actual floor sun patches.
- **Tradeoff**: desynced static beam meshes instantly look fake if the sun moves.
- **Verification**: Move occluders across sun; Do the window beams make the room feel warm and inviting?

### Sky Atmosphere / Rayleigh & Mie Scattering
- **Plain English**: Simulating how Earth's air and tiny mist particles bend sunlight naturally — turning midday skies crisp blue, stretching sunsets into fiery peach and violet, wrapping a soft bright halo around the sun, and gently tinting distant hills misty blue.
- **Aliases**: atmospheric scattering, physical sky, Rayleigh scattering, Mie scattering, realistic sunrise sunset sky, sky atmosphere
- **Common Symptoms**: Our sky looks like a fake flat gradient sticker; When time moves from noon to sunset, the sky doesn't smoothly turn golden, pink, and twilight blue; Distant mountains look too sharp and dark — push them back into soft hazy air
- **Example Prompt**: Replace the static sky gradient with a live atmospheric sky that shifts smoothly from bright daytime blue to warm peach sunset and indigo twilight, automatically softening distant hills into hazy blue air so foreground buildings and characters stand out cleanly.
- **Owning Roles**: `environment_artist`, `technical_artist`, `art_director`
- **Guidance**: Configure physically based Bruneton/Hillaire Sky Atmosphere (UE5 SkyAtmosphere, Godot PhysicalSkyMaterial, Unity HDRP Physically Based Sky or LUT-baked stylized Rayleigh/Mie shader in URP / Three.js Sky shader): separate Rayleigh (altitude air molecules -> blue zenith / warm sunset horizon) from Mie (aerosols/mist -> bright sun halo + warm horizon haze, anisotropy g ~ 0.76–0.85), coupled with Aerial Perspective depth LUT for distant vista contrast compression (art_director Tier 3 backdrop).
- **Tradeoff**: precomputed transmittance/multi-scatter LUTs keep runtime cost < 0.3 ms even on mid-tier GPUs vs. expensive per-pixel raymarching.
- **Verification**: Compare horizon at sunrise and noon; Scrub through the day cycle — do morning, noon, and sunset all feel natural?

### Celestial Orbital Clock & Twilight Handover
- **Plain English**: A real astronomy-inspired sun and moon timer that stretches dawn and dusk smoothly across seasons and hands off sunlight to readable moonlight without a dark blackout gap.
- **Aliases**: celestial orbital clock, twilight key light handover, season stretched palette time
- **Common Symptoms**: Sunrises and sunsets feel wrong in winter versus summer; The world goes pitch dark for a second during dusk before moonlight kicks in; Multi-moon phases drift out of sync after fifty in-game days
- **Example Prompt**: Calibrate the sky cycle with a season-stretched twilight clock and smooth key-light handover so winter sunsets and night transitions stay readable without sudden brightness drops.
- **Owning Roles**: `technical_artist`, `environment_artist`, `art_director`
- **Guidance**: Compute sun and multi-moon azimuth/elevation on a tilted ecliptic with season-stretched PaletteTime (acos(-tan(lat)*tan(dec))/(2*pi)), elevate twilight key-light handover with a minimum readable night intensity floor, and guard exact blend >= 1 endpoints to prevent multi-day float drift.
- **Tradeoff**: Adds modest sky-cycle math and dual date+time dirty checks while guaranteeing smooth seasonal lighting across long campaigns.
- **Verification**: Simulate 100 in-game days across solstices and assert continuous twilight luminance with zero frame-pop or boundary drift.

## Studio Core (Light)

### BVH / BLAS / TLAS
- **Plain English**: Separate mesh and instance acceleration structures
- **Aliases**: bvh, blas, tlas
- **Common Symptoms**: slow ray traversal
- **Example Prompt**: Address BVH / BLAS / TLAS so the player sees clean results verified by: Time static and moving scenes.
- **Owning Roles**: `technical_artist`
- **Guidance**: Separate mesh and instance acceleration structures
- **Tradeoff**: rebuild cost
- **Verification**: Time static and moving scenes

### Surfels
- **Plain English**: Distribute samples over visible surfaces
- **Aliases**: surface elements
- **Common Symptoms**: sparse bounce coverage
- **Example Prompt**: Address Surfels so the player sees clean results verified by: Inspect coverage behind edges.
- **Owning Roles**: `technical_artist`
- **Guidance**: Distribute samples over visible surfaces
- **Tradeoff**: memory
- **Verification**: Inspect coverage behind edges

### Voxel GI
- **Plain English**: Voxelize scene radiance
- **Aliases**: voxel lighting
- **Common Symptoms**: missing coarse bounce
- **Example Prompt**: Address Voxel GI so the player sees clean results verified by: Test thin room dividers.
- **Owning Roles**: `technical_artist`
- **Guidance**: Voxelize scene radiance
- **Tradeoff**: grid leaks
- **Verification**: Test thin room dividers

### ReSTIR (DI / GI)
- **Plain English**: Resample weighted light candidates
- **Aliases**: restir, reservoir sampling
- **Common Symptoms**: many lights noisy
- **Example Prompt**: Address ReSTIR (DI / GI) so the player sees clean results verified by: Compare moving lights to converged frames.
- **Owning Roles**: `technical_artist`
- **Guidance**: Resample weighted light candidates
- **Tradeoff**: history bias
- **Verification**: Compare moving lights to converged frames

### Importance sampling
- **Plain English**: Sample by expected contribution
- **Aliases**: weighted sampling
- **Common Symptoms**: wasted ray samples
- **Example Prompt**: Address Importance sampling so the player sees clean results verified by: Check equal mean at lower variance.
- **Owning Roles**: `technical_artist`
- **Guidance**: Sample by expected contribution
- **Tradeoff**: biased estimates if misweighted
- **Verification**: Check equal mean at lower variance

### Next-event estimation
- **Plain English**: Sample emitters explicitly
- **Aliases**: direct light sampling
- **Common Symptoms**: small lights noisy
- **Example Prompt**: Address Next-event estimation so the player sees clean results verified by: Compare variance at fixed time.
- **Owning Roles**: `technical_artist`
- **Guidance**: Sample emitters explicitly
- **Tradeoff**: extra shadow rays
- **Verification**: Compare variance at fixed time

### Russian roulette
- **Plain English**: Reweight surviving paths by survival probability
- **Aliases**: path termination
- **Common Symptoms**: long light paths expensive
- **Example Prompt**: Address Russian roulette so the player sees clean results verified by: Check mean against deep paths.
- **Owning Roles**: `technical_artist`
- **Guidance**: Reweight surviving paths by survival probability
- **Tradeoff**: variance
- **Verification**: Check mean against deep paths

### Photometric lights / IES profiles
- **Plain English**: Use measured angular light profiles
- **Aliases**: ies profiles, photometric lights
- **Common Symptoms**: lamps lack shape
- **Example Prompt**: Address Photometric lights / IES profiles so the player sees clean results verified by: Compare intensity slices.
- **Owning Roles**: `technical_artist`
- **Guidance**: Use measured angular light profiles
- **Tradeoff**: data cost
- **Verification**: Compare intensity slices

### Physically based sun and sky intensity
- **Plain English**: Calibrate sun and sky in matching units
- **Aliases**: physical sun, sky intensity
- **Common Symptoms**: daylight looks unbalanced
- **Example Prompt**: Address Physically based sun and sky intensity so the player sees clean results verified by: Compare noon and dusk gray cards.
- **Owning Roles**: `technical_artist`
- **Guidance**: Calibrate sun and sky in matching units
- **Tradeoff**: exposure sensitivity
- **Verification**: Compare noon and dusk gray cards

## Studio Core (Shadows and darkness)

### Virtual shadow maps
- **Plain English**: Allocate visible shadow pages
- **Aliases**: virtual shadows
- **Common Symptoms**: shadow atlas full
- **Example Prompt**: Address Virtual shadow maps so the player sees clean results verified by: Measure page misses during travel.
- **Owning Roles**: `technical_artist`
- **Guidance**: Allocate visible shadow pages
- **Tradeoff**: cache churn
- **Verification**: Measure page misses during travel

### Specular occlusion
- **Plain English**: Attenuate blocked reflection directions
- **Aliases**: reflection occlusion
- **Common Symptoms**: light leaks in glossy corners
- **Example Prompt**: Address Specular occlusion so the player sees clean results verified by: Compare glossy recesses.
- **Owning Roles**: `technical_artist`
- **Guidance**: Attenuate blocked reflection directions
- **Tradeoff**: overdarkening
- **Verification**: Compare glossy recesses

### Bent normals
- **Plain English**: Encode average unblocked direction
- **Aliases**: bent normal
- **Common Symptoms**: ambient light from wrong side
- **Example Prompt**: Address Bent normals so the player sees clean results verified by: Rotate environment over concavities.
- **Owning Roles**: `technical_artist`
- **Guidance**: Encode average unblocked direction
- **Tradeoff**: texture cost
- **Verification**: Rotate environment over concavities

### Capsule shadows (characters)
- **Plain English**: Approximate limb occlusion with capsules
- **Aliases**: capsule shadows
- **Common Symptoms**: characters float indoors
- **Example Prompt**: Address Capsule shadows (characters) so the player sees clean results verified by: Inspect foot contact during walk.
- **Owning Roles**: `technical_artist`
- **Guidance**: Approximate limb occlusion with capsules
- **Tradeoff**: loose outlines
- **Verification**: Inspect foot contact during walk

## Studio Core (Reflections)

### Ray-traced reflections
- **Plain English**: Trace reflected rays selectively
- **Aliases**: rt reflections
- **Common Symptoms**: offscreen reflections missing
- **Example Prompt**: Address Ray-traced reflections so the player sees clean results verified by: Compare occluded mirrors.
- **Owning Roles**: `technical_artist`
- **Guidance**: Trace reflected rays selectively
- **Tradeoff**: denoising cost
- **Verification**: Compare occluded mirrors

### Planar reflections
- **Plain English**: Render a clipped mirrored view
- **Aliases**: mirror planes
- **Common Symptoms**: flat mirrors distorted
- **Example Prompt**: Address Planar reflections so the player sees clean results verified by: Check alignment at oblique angles.
- **Owning Roles**: `technical_artist`
- **Guidance**: Render a clipped mirrored view
- **Tradeoff**: extra scene pass
- **Verification**: Check alignment at oblique angles

### Glossy reflections
- **Plain English**: Correct probe direction against room bounds
- **Aliases**: box projection
- **Common Symptoms**: reflections slide indoors
- **Example Prompt**: Address Glossy reflections so the player sees clean results verified by: Walk along reflective walls.
- **Owning Roles**: `technical_artist`
- **Guidance**: Correct probe direction against room bounds
- **Tradeoff**: box mismatch
- **Verification**: Walk along reflective walls

## Studio Core (Sky, air and water)

### Aerial perspective
- **Plain English**: Accumulate scattering with depth
- **Aliases**: distance haze
- **Common Symptoms**: distant hills too crisp
- **Example Prompt**: Address Aerial perspective so the player sees clean results verified by: Compare near and far silhouettes.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Accumulate scattering with depth
- **Tradeoff**: lost contrast
- **Verification**: Compare near and far silhouettes

### Volumetric clouds
- **Plain English**: March layered density with self shadow
- **Aliases**: cloud marching
- **Common Symptoms**: clouds look flat
- **Example Prompt**: Address Volumetric clouds so the player sees clean results verified by: Inspect cloud edges in motion.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: March layered density with self shadow
- **Tradeoff**: ray cost
- **Verification**: Inspect cloud edges in motion

### Participating media
- **Plain English**: Balance absorption and scattering
- **Aliases**: volume scattering
- **Common Symptoms**: smoke ignores light
- **Example Prompt**: Address Participating media so the player sees clean results verified by: Measure transmission through increasing density.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Balance absorption and scattering
- **Tradeoff**: noise
- **Verification**: Measure transmission through increasing density

### Height fog
- **Plain English**: Fade density exponentially by altitude
- **Aliases**: ground fog
- **Common Symptoms**: valleys lack mist
- **Example Prompt**: Address Height fog so the player sees clean results verified by: Ascend through fog layer.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Fade density exponentially by altitude
- **Tradeoff**: hard boundaries
- **Verification**: Ascend through fog layer

### Rain / rain streaks / splashes
- **Plain English**: Mask precipitation by shelter
- **Aliases**: rain streaks, splashes
- **Common Symptoms**: rain passes indoors
- **Example Prompt**: Address Rain / rain streaks / splashes so the player sees clean results verified by: Walk between cover and open ground.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Mask precipitation by shelter
- **Tradeoff**: collision cost
- **Verification**: Walk between cover and open ground

### FFT ocean
- **Plain English**: Combine spectral wave bands
- **Aliases**: spectral ocean
- **Common Symptoms**: waves repeat
- **Example Prompt**: Address FFT ocean so the player sees clean results verified by: Inspect long loops and seams.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Combine spectral wave bands
- **Tradeoff**: simulation cost
- **Verification**: Inspect long loops and seams

### Foam / whitecaps
- **Plain English**: Spawn foam from compression
- **Aliases**: whitecaps, sea foam
- **Common Symptoms**: wave crests lack detail
- **Example Prompt**: Address Foam / whitecaps so the player sees clean results verified by: Verify decay behind crests.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Spawn foam from compression
- **Tradeoff**: persistent trails
- **Verification**: Verify decay behind crests

### Shoreline wetness
- **Plain English**: Track recent wave coverage
- **Aliases**: wet shoreline
- **Common Symptoms**: dry waterline
- **Example Prompt**: Address Shoreline wetness so the player sees clean results verified by: Observe receding tide.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Track recent wave coverage
- **Tradeoff**: history memory
- **Verification**: Observe receding tide

### Underwater scattering / absorption
- **Plain English**: Attenuate wavelengths by path length
- **Aliases**: underwater absorption, underwater scattering
- **Common Symptoms**: underwater colors wrong
- **Example Prompt**: Address Underwater scattering / absorption so the player sees clean results verified by: Compare shallow and deep targets.
- **Owning Roles**: `environment_artist`, `technical_artist`
- **Guidance**: Attenuate wavelengths by path length
- **Tradeoff**: reduced visibility
- **Verification**: Compare shallow and deep targets
