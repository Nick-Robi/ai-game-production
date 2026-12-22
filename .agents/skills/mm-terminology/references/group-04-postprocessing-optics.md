# Group 04: Post-Processing, Color & Camera Optics

<!-- Generated deterministically by scripts/sync_terminology.py — do not hand-edit. -->

Total concepts in this reference pack: **48**.

## Tone & Color

### HDR (High Dynamic Range)
- **Plain English**: Lets the game store super-bright sunlight, candle flames, and deep shadows at full richness before fitting them to your screen—so bright lights glow smoothly instead of turning into flat chalky white blobs.
- **Aliases**: HDR rendering, high dynamic range, unclamped light, hdr
- **Common Symptoms**: Bright windows and lamps clip into ugly flat white patches; Bloom doesn't glow right on bright magic sparks; Support modern HDR TVs and OLED phones
- **Example Prompt**: Enable full high-range lighting so bright sunbeams, lamps, and sparkles keep rich color and smooth glow instead of blowing out into chalky white blobs.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Enable floating-point HDR render target (R11G11B10F or RGBA16F, URP supportsHDR = true, Godot HDR 3D, Three.js HalfFloatType); keep all lighting/post-processing unclamped scene-linear prior to Tone Mapping; separate UI/HUD white anchor (BT.2408 203 nits reference white on HDR10 ST.2084 PQ displays).
- **Tradeoff**: buffer precision
- **Verification**: Inspect bright gradients; Look at a bright window and a sunlit white surface to confirm detail stays visible.

### Tone Mapping (ACES, Filmic, Reinhard, AgX)
- **Plain English**: The final "film stock" curve that squeezes ultra-bright game light onto your monitor—deciding whether bright colors stay true to your art palette (AgX / PBR Neutral), look moody and Hollywood (ACES), or stay soft and gentle (Reinhard/Filmic).
- **Aliases**: tonemap, display transform, ACES, AgX, Filmic, Reinhard
- **Common Symptoms**: My bright pinks and reds turn weird muddy orange in sunlight!; Shadows look crushed and overly cinematic instead of cozy storybook; Highlights wash out like an old webcam
- **Example Prompt**: Switch the camera's color film curve to preserve true, vibrant hues even under bright sunlight—stopping pinks, corals, and blues from shifting into harsh orange or purple.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Select view transform by art direction (OCIO v2): prefer Khronos PBR Neutral or AgX for stylized/cosmetics/exact color fidelity (prevents ACES's infamous red->orange and blue->purple hue skew on bright makeup/palettes!); use ACES for high-contrast filmic realism; never double-tonemap inside individual shaders; test swatches across -2..+2 EV exposures.
- **Tradeoff**: hue shifts
- **Verification**: Check color ramps across exposures; Check bright pastel colors in both sun and shade to verify they match your palette.

### Color Grading
- **Plain English**: Final movie-style color tuning across shadows, midtones, and highlights—like warming up golden-hour sunlight, tinting twilight shadows cozy violet, or dialing saturation to match each chapter's mood.
- **Aliases**: color correction, color balance, mood grading
- **Common Symptoms**: Make the village feel warmer and more nostalgic like a Ghibli afternoon; Nighttime feels pitch-black instead of a dreamy blue evening; Colors across levels feel disconnected
- **Example Prompt**: Tune the overall color mood to warm up the sunlight and give shadows a gentle evening tint while keeping characters and paths easy to read.
- **Owning Roles**: `technical_artist`, `art_director`, `cinematics_trailer_director`
- **Guidance**: Apply non-destructive post-tonemap grading (ColorAdjustments, Lift/Gamma/Gain, Shadows/Midtones/Highlights, OKLCH biome Color Scripts) rather than tinting raw PBR albedo textures; preserve >= 3:1 foreground-to-ground luminance separation in grayscale; represent night as a cool hue/value shift without crushing navigability.
- **Tradeoff**: crushed shadows
- **Verification**: Check neutral ramp and skin tones; Walk between indoors, noon, and twilight—does the mood shift feel cohesive without getting hard to see?

### LUT (Look-Up Table)
- **Plain English**: A lightweight reusable color "filter preset" (like a studio-crafted film recipe) that transforms every color in the game consistently in one tiny fraction of a millisecond.
- **Aliases**: color LUT, 3D LUT, .cube LUT
- **Common Symptoms**: Match the game's colors exactly to my concept art/reference painting; Give each season or biome its own consistent signature look
- **Example Prompt**: Bake the color mood into a fast reusable studio filter preset so every scene matches your reference artwork accurately at almost zero speed cost.
- **Owning Roles**: `technical_artist`, `art_director`, `cinematics_trailer_director`
- **Guidance**: Author 32³ (or 65³ desktop) monotonic .cube 3D LUT in OCIO v2 / DaVinci Resolve / Lattice matching art_director's Color Script (operating in Log/HDR or post-tonemap sRGB space matching the engine's exact LUT input contract!); validate zero NaN/clamping/inversion via python scripts/visual_pipeline.py audit-lut <file.cube>.
- **Tradeoff**: crushed shadows
- **Verification**: Check neutral ramp and skin tones; Compare a live screenshot side by side with your reference art to confirm the palette matches.

### White Balance
- **Plain English**: Shifts the whole image warmer (candlelight amber) or cooler (crisp winter blue), plus green-to-magenta tint, so white paper or sunlit rooms feel naturally inviting instead of sickly yellow or sterile blue.
- **Aliases**: color temperature, warm/cool tint, Kelvin
- **Common Symptoms**: Everything looks sickly greenish/cold like hospital lights; Make the parlour feel like a warm golden bakery; Neutral white surfaces look weirdly tinted
- **Example Prompt**: Adjust the lighting warmth so indoor spaces feel naturally cozy while whites and skin tones stay clean rather than tinted green or cold blue.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Tune Temperature and Tint in camera post-processing anchored to a neutral 0.18 middle-grey calibration card (art_director greyball look-dev rig) so skin tones and cosmetic shades stay accurately judgeable (e.g., neutral 5500–6500 K inside makeup/character customization views, warmer 4200–5000 K in cozy parlour exteriors).
- **Tradeoff**: lost mood
- **Verification**: Compare gray patches under warm and cool lights; Check a white surface and a character's skin under the lamps to make sure colors read cleanly.

### Exposure
- **Plain English**: Controls how bright or dark the camera picture is overall—like adjusting a real camera's brightness dial so sunny meadows aren't blinding and candlelit parlours aren't murky.
- **Aliases**: manual exposure, EV100, brightness stops, exposure compensation, exposure
- **Common Symptoms**: The whole game is way too dark / way too blown out; When I switch to photo mode the shot is overexposed; Brightness feels uneven between scenes
- **Example Prompt**: Calibrate the camera's overall brightness dial against a neutral lighting reference so sunny scenes don't blow out and cozy interiors stay clear and readable.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Calibrate fixed/manual exposure in physical EV100 stops (0.18 middle-grey target, PostExposure offset) paired with photometric directional sun (lux) and punctual lights (lm/cd); verify histogram via vork_pipeline.py audit-meta / visual_pipeline.py (clipped <= 5%, near_black <= 60%).
- **Tradeoff**: slow transitions
- **Verification**: Move between dark and bright rooms; Compare a bright exterior and a shaded room to confirm both feel comfortably lit.

### Auto-Exposure (Eye Adaptation)
- **Plain English**: Mimics how real human eyes gradually adjust when stepping from a dim room into bright sunshine—keeping every room comfortable to see without jarring sudden flashes.
- **Aliases**: eye adaptation, automatic brightness
- **Common Symptoms**: Stepping outside blinds me for 5 seconds!; The screen keeps pulsing brighter and darker when I turn the camera; Walking into a cave stays pitch black
- **Example Prompt**: Balance how the camera adapts between dark rooms and bright outdoors—and lock brightness steady during close-up color menus—so the screen never pumps or blinds you.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Use histogram-based (center-weighted, ignoring extreme 5% dark/5% bright outliers) auto-exposure with tightly clamped [minEV, maxEV] bounds and smooth asymmetric adaptation rates (speedUp ~2.0–3.0, speedDown ~1.0–1.5); disable or lock Auto-Exposure during color-critical customization screens (so painting dark eyeliner doesn't brighten the whole face!); check <= 3 Hz PSE compliance.
- **Tradeoff**: slow transitions
- **Verification**: Move between dark and bright rooms; Walk through a doorway from indoors to outside and turn around slowly to confirm smooth transitions.

### Gamma Correction
- **Plain English**: Translates the engine's internal light math into how human eyes and screens perceive brightness—when done wrong, mid-tones look washed out like milky fog or shadows crush into harsh black ink.
- **Aliases**: gamma 2.2, display encoding, brightness curve
- **Common Symptoms**: Everything looks weirdly washed-out and milky, like brightness is turned way up; Gradients between bright and dark look horribly harsh and muddy; My web build looks completely different from Unity
- **Example Prompt**: Fix a brightness-curve mismatch that was washing out mid-tones and muddying gradients so colors now match across desktop, mobile, and web builds.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Verify single encode at final display output (Linear -> sRGB OETF, never double-gamma pow(c, 1/2.2) inside shaders or un-decoded sRGB albedo textures!); enforce Linear Project Color Space in Unity (PlayerSettings.colorSpace = ColorSpace.Linear), THREE.SRGBColorSpace output + renderer.outputColorSpace in Three.js, and sRGB flag ON for color textures / OFF for data maps.
- **Tradeoff**: conversion cost
- **Verification**: Check midpoint blends; Check soft shadows and mid-tone colors—they should look rich rather than milky or crushed.

### Linear Color Space vs. sRGB
- **Plain English**: Keeps light mixing physically truthful inside the engine (Linear) while storing art files in eye-friendly sRGB—preventing dark muddy rings around glowing lights, soft shadows, and blended makeup strokes.
- **Aliases**: linear lighting, sRGB decode, color working space, srgb, linear vs srgb, srgb color space
- **Common Symptoms**: Blending red and green paint turns into ugly dark brown mud; Soft light fades look weirdly dark in the middle; Colors from Photoshop don't match in-game
- **Example Prompt**: Align all color files and lighting math so overlapping lights, soft fades, and painted layers blend cleanly without turning muddy gray or dark in the middle.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Enforce strict Linear working space across all render pipelines (Unity URP/HDRP Linear, Godot Vulkan Linear, UE5 Linear/ACEScg, Three.js ColorManagement.enabled = true): mark Albedo/Emissive/UI textures sRGB, mark Normal/Roughness/Metallic/AO/Height/STMap Linear (NoColorSpace); verify midpoint blend ramps programmatically.
- **Tradeoff**: conversion cost
- **Verification**: Check midpoint blends; Try blending two soft colors together and check that the transition stays bright and clean.

### Vignette
- **Plain English**: Gently darkens the far outer corners of the screen like a classic camera lens, softly pulling your eyes toward the center subject or signaling low health/focus without cluttering the screen.
- **Aliases**: edge darkening, frame border shading
- **Common Symptoms**: Focus attention on the center of the portrait/parlour; Add a subtle cinematic frame around the edges; Why are my corner HUD buttons hard to read?
- **Example Prompt**: Add a gentle darkening around the outer screen corners to draw your eye toward the center without dimming any corner buttons or menus.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Apply subtle smooth elliptical vignette (intensity 0.15–0.30, smoothness >= 0.45, rounded) strictly before UI/HUD rendering so corner menus and minimaps are never darkened; verify peripheral interactables remain readable and provide clean disable in color-critical editing/photo modes.
- **Tradeoff**: hidden cues
- **Verification**: Test peripheral targets; Check all four corners of the screen to confirm HUD icons stay bright and crisp.

### Chromatic Aberration
- **Plain English**: Splits tiny red and blue color fringes near the far edges of the screen like a vintage camera lens—subtle for cinematic drama or brief combat impact bursts, though overusing it causes eye strain and blurry text.
- **Aliases**: color fringing, RGB split, lens fringe
- **Common Symptoms**: Give magic impacts or damage hits a brief glitchy prism punch; Why does the edge of the screen look blurry with red and blue outlines?; Text near the sides looks doubled!
- **Example Prompt**: Keep color-fringing off during normal play so edges and text stay razor-sharp, reserving a tiny prism flash only for dramatic beats (with an easy off switch in settings).
- **Owning Roles**: `technical_artist`, `art_director`, `cinematics_trailer_director`
- **Guidance**: Default to OFF or ultra-subtle (<= 0.05) during steady gameplay; use only as brief decayed impulse (<= 250 ms) on heavy hits/portals or stylistic vintage camera filters; never apply over HUD/text, pair with Reduce Motion / comfort toggle, and forbid continuous heavy RGB splitting (XAG visual comfort).
- **Tradeoff**: text fringes
- **Verification**: Inspect high contrast edges and HUD; Check text near the screen edges to verify zero color doubling.

### Film Grain
- **Plain English**: Adds ultra-fine moving cinema grain across the screen to break up sterile digital smoothness and hide faint color bands in dark skies—without making the image look snowy or compressed.
- **Aliases**: sensor noise, analog grain, subtle texture
- **Common Symptoms**: The scene looks too sterile and plastic-CG; Give cutscenes a warm 35mm movie texture; Why do YouTube/trailer captures look blocky and noisy?
- **Example Prompt**: Add a delicate, movie-like micro-grain that removes the sterile digital look while keeping details crisp and clean in screenshots and video.
- **Owning Roles**: `technical_artist`, `art_director`, `cinematics_trailer_director`
- **Guidance**: Use subtle exposure-weighted luminance grain (intensity 0.04–0.12, finer in highlights, slightly richer in shadows, animated via temporal blue-noise/hash); reduce or disable during video trailer encoding (cinematics_trailer_director) where H.264/bitrate compression turns heavy grain into macroblocking; provide settings toggle.
- **Tradeoff**: compression artifacts
- **Verification**: Compare compressed captures; Check dark shadows and skin close-ups to confirm it feels soft rather than noisy.

### Posterization
- **Plain English**: Deliberately reduces millions of smooth shades down to a small handful of bold painted color steps—creating instant comic-book, screenprint, retro console, or watercolor-block aesthetics.
- **Aliases**: color banding style, stepped colors, quantize
- **Common Symptoms**: Make the game look like a silkscreen poster / Into the Spider-Verse / retro 16-bit palette; Turn smooth gradients into crisp artistic color blocks
- **Example Prompt**: Step the color gradients into bold artistic bands for a crisp printed-poster feel while stabilizing the edges so they don't flicker when you move the camera.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Quantize luminance or perceptual OKLCH L (preserving hue better than naive per-channel RGB quantization!) into N steps (4–16 levels) with optional small blue-noise dither along band boundaries to prevent crawling shimmer during camera motion; apply before UI so text stays crisp.
- **Tradeoff**: Creates striking comic/retro color bands cleanly, but aggressive quantization crushes subtle skin gradients and readable UI cues.
- **Verification**: Pan across a lit curved wall to check if you want more or fewer color steps.

### Halftone
- **Plain English**: Turns shaded areas into classic comic-book or manga dot patterns—bigger dots in dark shadows, tiny dots in bright areas—like a printed graphic novel come to life.
- **Aliases**: comic dots, Ben-Day dots, screentone, manga dots
- **Common Symptoms**: Add Spider-Verse comic dots inside shadows; Give shadows a manga screentone print look
- **Example Prompt**: Layer subtle comic-book dots into the shadow areas at a classic print angle, anti-aliased so the dots never flicker or create wavy patterns when moving.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Generate screen-space or triplanar-anchored rotated dot grid (45° classic screen angle) driven by inverted luminance (dotRadius = smoothstep(...) with fwidth() anti-aliasing so dots never moire/shimmer at distance!); reference glsl-shader-toolkit print collection; keep Reduce Motion / high-contrast readability intact.
- **Tradeoff**: Authentic print/manga aesthetic, but fine dot patterns moire and shimmer harshly on low-resolution or compressed video streams.
- **Verification**: Walk past a shadowed character and check if the dot size feels tasteful.

### Scanlines
- **Plain English**: Faint horizontal dark stripes across the screen imitating classic glass arcade monitors and old bedroom TVs—giving pixel art and retro menus authentic warm nostalgia.
- **Aliases**: retro TV lines, CRT horizontal lines
- **Common Symptoms**: Give the retro mini-game / security monitor an old 90s TV feel; Add subtle arcade screen lines without making text unreadable
- **Example Prompt**: Add subtle, evenly spaced retro monitor lines scaled cleanly to your screen so there are zero wavy stripes and menus stay easy to read.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Render resolution-scaled sine/box horizontal lines (opacity 0.08–0.22) aligned to virtual pixel rows (preventing moire interference on arbitrary 1080p/1440p/4K/mobile scalings!); never drop text contrast below WCAG 2.2 AA (4.5:1); gate behind explicit CRT Effects accessibility toggle.
- **Tradeoff**: Evokes nostalgic CRT texture cheaply, but reduces overall image brightness and shimmers badly on non-integer display scales.
- **Verification**: Check small text to confirm it stays sharp and toggleable.

### CRT Curvature
- **Plain English**: Gently bows the edges of the screen outward like the rounded glass front of a vintage television, often paired with scanlines and subtle corner shadow for a nostalgic arcade vibe.
- **Aliases**: barrel screen warp, curved tube TV
- **Common Symptoms**: Make the screen look like you're playing on a curved old arcade TV; Warp the corners slightly for the retro camera filter
- **Example Prompt**: Give the view a gentle curved glass tube shape with a clean border, and keep mouse/touch taps lined up accurately with every button.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Apply mild radial barrel UV warp (k ~0.04–0.12) with soft bezel mask + clean black out-of-bounds clamping; critical UX guard: remap mouse/touch pointer coordinates through the inverse curvature transform if UI sits inside the curved pass (or keep interactive UI unwarped), and always expose a flat-screen comfort toggle.
- **Tradeoff**: Strong retro framing, but warps corner HUD elements and forces extra overscan safe-area margins.
- **Verification**: Click buttons near the corners to verify taps land right on target, and toggle it off anytime in settings.

## Blur, Glow & AA

### Bloom
- **Plain English**: Wraps intensely bright objects—lanterns, magic sparks, sunlit water glints, neon signs—in a soft dreamy halo of light so bright things actually feel luminous rather than flat white.
- **Aliases**: light bloom, bloom glow, bright halo, bloom, hdr bloom
- **Common Symptoms**: Make the lanterns, fireflies, and shiny shimmer really glow!; Why does the whole screen look blurry and foggy like Vaseline?; White menus are glowing blindingly!
- **Example Prompt**: Tune the soft light glow so only truly bright lamps, sun glints, and magic accents radiate a dreamy halo while normal walls, faces, and menus stay crystal-clear.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Configure HDR-thresholded Dual-Kawase / 6-tap pyramid Bloom (threshold >= 1.0–1.2 linear so normal [30–240 sRGB] diffuse surfaces NEVER bloom!, intensity 0.15–0.45, scatter/diffusion 0.55–0.70, soft knee 0.5, optional clamp to stop fireflies); run strictly before HUD/UI pass; check PSE safety on pulsing glows (audit-pse).
- **Tradeoff**: washed contrast
- **Verification**: Inspect signage readability; Check a lantern next to a bright white wall—only the lantern should glow.

### Lens Flare
- **Plain English**: The subtle glowing rings, starbursts, and bright streaks that dance across a real camera lens when you glance toward the sun or a dazzling spotlight.
- **Aliases**: sun flare, lens ghosts, optical starburst
- **Common Symptoms**: Add warm cinematic sun sparkle when looking up past roofs toward the sun; The sun feels like a flat yellow sticker in the sky
- **Example Prompt**: Add delicate sun sparkles and soft rings that appear when you glance toward bright light sources and smoothly tuck away behind roofs and trees.
- **Owning Roles**: `technical_artist`, `art_director`, `cinematics_trailer_director`
- **Guidance**: Bind visibility-occluded (depth/ray-tested) data-driven lens flare (SRP LensFlareComponentSRP in Unity URP, screen-space occluded ghosts in Godot/UE5/Three.js) that fades smoothly as tree branches or roofs pass in front of the light; cap screen area & brightness so it never blinds combat reads or trips PSE limits.
- **Tradeoff**: distraction
- **Verification**: Occlude the source gradually; Pan the camera across a sunny roofline to check that the flare fades naturally behind solid objects.

### Anamorphic Flare
- **Plain English**: The signature long horizontal streaks of light stretching side-to-side from headlights, magic flashes, or bright gems—giving cutscenes and hero reveals an iconic widescreen movie feel.
- **Aliases**: horizontal cinematic streak, widescreen blue/gold streak
- **Common Symptoms**: Give bright magic sparkles and streetlamps those long horizontal sci-fi / widescreen movie light streaks; Make the 5-star reveal feel like a blockbuster film
- **Example Prompt**: Add long, delicate horizontal light streaks to the brightest sparkles and lamps for that widescreen movie polish, while keeping normal surfaces completely clean.
- **Owning Roles**: `technical_artist`, `art_director`, `cinematics_trailer_director`
- **Guidance**: Author horizontal-stretched directional Bloom/Flare pass (aspect ratio 4:1–8:1, thresholded high >= 1.8 HDR so only peak specular glints/emissives streak, subtle warm gold or cool cinema tint matching Color Script); keep mobile cost minimal via 1D separable horizontal blur pyramid.
- **Tradeoff**: distraction
- **Verification**: Occlude the source gradually; Trigger a bright reveal or look at a streetlamp to judge the streak length.

### Depth of Field (DoF)
- **Plain English**: Keeps your main subject razor-sharp while softly blurring the distant background (or extreme foreground)—just like portrait mode on a phone camera—making characters, compacts, and story beats pop.
- **Aliases**: DoF, background blur, camera focus
- **Common Symptoms**: Blur the background softly during close-up chats and makeup sessions like portrait mode; Make miniature village shots look like a tiny tilt-shift diorama; Why is the character's nose blurry?!
- **Example Prompt**: Turn on portrait-style focus so the person or item you're looking at stays razor-sharp while the distant background melts softly away.
- **Owning Roles**: `technical_artist`, `art_director`, `cinematics_trailer_director`
- **Guidance**: Use physical focus distance tied to active target/subject bone (Unity URP Bokeh/Gaussian DoF, Godot CameraAttributesPhysical, UE5 Cinematic DoF, Three.js BokehPass); platform split: crisp Gaussian DoF on mobile/low tier, Bokeh DoF on desktop/Photo Mode (50 mm, f/2.8–f/5.6); keep near-focus disabled or soft to avoid foreground silhouette halos, and clamp max blur radius (<= 4–6 px gameplay, fuller in Photo Mode).
- **Tradeoff**: blur halos
- **Verification**: Check focus pulls across edges; Check the character's hair and glasses edges to confirm no weird blurry halo bleeds around them.

### Bokeh
- **Plain English**: The glowing round (or hexagonal/heart-shaped) discs of light that distant lamps, sunlit leaves, and sparkles turn into when softly out of focus—making twilight streets and portrait shots feel magical.
- **Aliases**: bokeh circles, dreamy light orbs, blurred light shapes
- **Common Symptoms**: Turn blurry background fairy lights and lanterns into dreamy glowing circles; The out-of-focus background looks muddy instead of sparkling cinema orbs
- **Example Prompt**: Ensure out-of-focus lanterns and sunlit sparkles blossom into soft glowing cinema circles instead of muddy smears.
- **Owning Roles**: `technical_artist`, `art_director`, `cinematics_trailer_director`
- **Guidance**: Pair HDR pre-tonemap highlights with circular/polygonal 5–7 blade aperture Bokeh kernel (BladeCount, BladeCurvature, Aperture f/2.0–f/2.8) inside DoF pass; clamp highlight energy (MaxCoC / firefly suppression) so bokeh circles look silky rather than flickering dots; gate full Bokeh DoF to desktop/high tier (Gaussian on _PARLOUR_LOW_TIER).
- **Tradeoff**: blur halos
- **Verification**: Check focus pulls across edges; Check a twilight portrait with lamps behind the character to see if the glowing orbs feel dreamy without stealing focus.

### Motion Blur (Per-Object & Camera)
- **Plain English**: Gently smears fast-moving objects (like a swinging sword or spinning wheels) or rapid camera pans so motion feels fluid and cinematic rather than choppy—always paired with a clean off switch for players prone to motion sickness.
- **Aliases**: velocity blur, shutter blur, fast-pan blur
- **Common Symptoms**: Fast attacks and spinning wheels look choppy/strobe-y; Camera spinning makes me feel dizzy and blurry—turn it off!; Keep the world sharp while only blurring fast swings
- **Example Prompt**: Add subtle speed blur to fast-moving actions while keeping camera pans clean and crisp—and wire an instant off switch in Comfort Settings for motion-sensitive players.
- **Owning Roles**: `technical_artist`, `art_director`, `cinematics_trailer_director`
- **Guidance**: Separate Per-Object Motion Blur (driven by vertex/skinned Velocity/Motion Vectors—great for combat punch and wheels!) from Camera Motion Blur (default subtle 0.2–0.35 or OFF on competitive/cozy UI cameras); clamp max velocity radius (<= 5% viewport), expose dedicated Motion Blur 0–100% / OFF accessibility toggle (XAG motion comfort), and disable cleanly on low-tier mobile if velocity buffer costs excess bandwidth.
- **Tradeoff**: motion discomfort
- **Verification**: Compare pans with blur disabled; Spin the camera quickly and test an action swing to confirm it feels smooth, never nauseating.

### Radial Blur
- **Plain English**: Streaks blur outward from one center point (like zooming into warp speed, landing a dramatic punch, or feeling dizzy)—giving huge bursts of speed or impact focus for a split second.
- **Aliases**: zoom blur, speed-lines blur, impact burst blur
- **Common Symptoms**: Add an anime speed-zoom blur when dashing or opening a rare treasure!; Give heavy impacts a brief outward burst around the edges
- **Example Prompt**: Add a quick outward speed-blur around the outer frame during high-energy moments while keeping the center subject and menus sharp—and it automatically turns off under Reduce Motion.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Implement lightweight 6–10 sample center-masked radial gather shader (center = screenPos, clearRadius protecting center focal subject and HUD text, strength <= 0.08, duration <= 300 ms); auto-disable when Reduce Motion is enabled (XAG) and verify <= 3 Hz PSE compliance.
- **Tradeoff**: Conveys explosive speed or impact focus cheaply, but excessive edge blur degrades peripheral readability and can trigger motion discomfort.
- **Verification**: Trigger the burst to check if the punch feels exciting without feeling dizzying.

### Gaussian Blur
- **Plain English**: The classic velvety-smooth blur used behind pause menus ("frosted glass"), soft shadows, and gentle transitions—clean and high quality, though wide blur radii can slow down mobile GPUs if not split efficiently.
- **Aliases**: smooth blur, frosted glass blur, soft blur
- **Common Symptoms**: Give pause menus and pop-ups a soft frosted-glass background blur; Smooth out harsh shadow edges
- **Example Prompt**: Add a velvety frosted-glass blur behind overlay menus so buttons and text stand out cleanly over busy backgrounds without slowing down the frame rate.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Implement two-pass separable 1D (horizontal + vertical) bilinear-offset Gaussian weights on a half- or quarter-res render target (cutting tap count from N² to 2N, or ~N with linear hardware tap offsets); for wide frosted-glass UI blurs on mobile TBDR, silently upgrade to Dual Kawase Blur for 3–5x lower fill-rate cost.
- **Tradeoff**: Smooth artifact-free blur, but large radii become expensive on fill-rate unless separated into two passes or replaced with Kawase.
- **Verification**: Open a menu over a colorful sunlit scene to verify legibility.

### Kawase Blur
- **Plain English**: A clever, ultra-fast blur technique that achieves silky wide frosted-glass blurs and lush light blooms on phones and handhelds at a tiny fraction of the battery and speed cost of traditional blurs.
- **Aliases**: Dual Kawase, fast mobile blur, pyramid blur
- **Common Symptoms**: My frosted glass menu / wide glow tanks frame rate on phones and Steam Deck!; Make wide background blurs super smooth and fast on mobile
- **Example Prompt**: Swap the heavy background blur to a streamlined multi-step blur that looks just as velvety-smooth while running much faster and cooler on phones and laptops.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Replace wide-radius Gaussian passes with Dual Kawase Downsample (5-tap) + Upsample (8-tap) Pyramid across 3–5 mip levels in Render Graph / Compositor; preserves crisp energy conservation, zero ringing/banding, and keeps mobile TBDR fill-rate inside 65% sustained thermal headroom (mobile-game-production).
- **Tradeoff**: Approximates wide soft bloom/blur at a fraction of Gaussian fill-rate cost, at slight box-filter quality tradeoff on tiny radii.
- **Verification**: Open and close menus on mobile to confirm zero frame drop.

### Anti-Aliasing (AA)
- **Plain English**: Smooths out jagged "staircase" edges on diagonal lines, hair strands, fences, and powerlines so the whole game looks crisp and clean instead of pixelated and shimmering.
- **Aliases**: AA, edge smoothing, jaggies fix, anti-aliasing, antialiasing, jaggies
- **Common Symptoms**: Everything has jagged staircase edges!; Thin fences and hair shimmer and crawl when I walk; Why did turning on edge-smoothing make the whole game look blurry?
- **Example Prompt**: Enable edge-smoothing tailored to this platform so diagonal edges, hair, and railings look crisp and steady without turning the picture blurry.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Select AA method by render pipeline, art style, and hardware tier: Forward / Mobile TBDR (4x MSAA on-chip tile memory, near-zero bandwidth cost!), Deferred / Thin-foliage Desktop (TAA + CAS sharpening or DLSS/FSR/XeSS), Low-cost Crisp Stylized (SMAA), Emergency Ultra-Low (FXAA); test stationary & panning diagonal silhouettes (engine_qa_pipeline.py).
- **Tradeoff**: ghost trails
- **Verification**: Pan across thin geometry; Walk slowly past fences and roof edges to check that jagged stair-steps and crawling shimmer are gone.

### FXAA
- **Plain English**: The fastest, simplest edge-smoother that softens jagged edges after the image is finished—great for ultra-low-end devices, though it can slightly soften fine textures and crisp UI text if not placed carefully.
- **Aliases**: Fast Approximate Anti-Aliasing
- **Common Symptoms**: Give budget laptops/phones cheap edge smoothing without tanking speed; Why did text and fine fabric weave get slightly fuzzy?
- **Example Prompt**: Enable lightweight edge-smoothing for low-power mode while keeping all UI text completely untouched and crisp.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Place FXAA (FXAA 3.11 quality preset 12–29, operating on luma in green/alpha channel post-tonemap) strictly before UI/HUD rendering so menus and subtitles never blur; reserve for low-tier fallback where MSAA is unavailable (Deferred) and TAA causes excess ghosting.
- **Tradeoff**: bandwidth or blur
- **Verification**: Inspect diagonal edges and frame cost; Check fine fabric details and diagonal roofs on low settings to verify the balance between smoothness and sharpness.

### MSAA
- **Plain English**: Hardware edge-smoothing that checks multiple points along every 3D polygon edge for razor-sharp, ghost-free lines—especially magical on mobile phones and VR where chip memory makes 4x MSAA practically free!
- **Aliases**: Multisample Anti-Aliasing, 2x/4x MSAA
- **Common Symptoms**: Give my stylized 3D game crystal-clear edges with zero blurry motion trails!; Make mobile phones look super crisp without overheating
- **Example Prompt**: Turn on hardware edge-smoothing that keeps every 3D silhouette razor-sharp with zero blurry trails—and runs almost for free inside phone graphics chips.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Ideal for Forward / Forward+ pipelines (Unity URP Forward+, Godot Mobile/Forward+, WebGL2) and Mobile TBDR GPUs (Apple/Adreno/Mali resolve 4x MSAA inside on-chip tile SRAM with Memoryless depth/MSAA buffers!); pair with Alpha-to-Coverage for crisp foliage/eyelash cutouts; note: incompatible with classic Deferred G-Buffer shading and does not fix internal shader specular aliasing (pair with specular roughness filtering).
- **Tradeoff**: bandwidth or blur
- **Verification**: Inspect diagonal edges and frame cost; Rotate around characters and hair strands to confirm crisp edges with zero ghosting.

### TAA (Temporal Anti-Aliasing)
- **Plain English**: Blends tiny sub-pixel shifts across several consecutive frames to erase both jagged edges and sparkling metal shimmer—super clean when tuned well, though poorly tuned TAA can look soft or leave faint "ghost trails" behind moving things.
- **Aliases**: TAA, temporal smoothing
- **Common Symptoms**: Thin wires and shiny jewelry sparkle uncontrollably when I move!; Why do moving characters leave faint smudgy ghost trails behind them?; The whole scene turns blurry whenever I walk!
- **Example Prompt**: Enable multi-frame edge smoothing to stop thin lines and shiny jewelry from sparkling, and tighten history checks plus subtle sharpening so moving characters stay crisp with no ghost trails.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Jitter projection matrix via Halton (2,3) 8–16 sequence; supply accurate per-object skinned Motion Vectors (MotionVectorPass); clamp reprojected history in YCoCg variance-clipped AABB (gamma 1.0–1.25) to kill ghosting/disocclusion smearing; pair with light CAS Sharpening (0.2–0.4) to restore texture crispness; inspect fast-moving silhouettes frame-by-frame.
- **Tradeoff**: ghost trails
- **Verification**: Pan across thin geometry; Pan past shiny trim and run across a bright floor to check for trails.

### SMAA
- **Plain English**: A smart post-process edge smoother that detects diagonal patterns accurately—much sharper than FXAA with zero temporal ghosting trails, making it a favorite for crisp stylized and cozy games.
- **Aliases**: Subpixel Morphological Anti-Aliasing
- **Common Symptoms**: Smooth jagged edges without TAA's ghosting trails and without FXAA's blurry smudge
- **Example Prompt**: Switch to crisp pattern-aware edge smoothing so outlines and furniture stay sharp with zero blurry smear and zero moving ghost trails.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Deploy SMAA 1x (3-pass edge detection -> area/search LUT blending weight -> neighborhood blend) post-tonemap, strictly pre-UI; works identically on Forward and Deferred pipelines with zero motion-vector overhead; combine with mip/roughness filtering for specular stability.
- **Tradeoff**: bandwidth or blur
- **Verification**: Inspect diagonal edges and frame cost; Inspect diagonal roofs, hair, and text side by side.

### DLSS / FSR / XeSS (Temporal Upscaling)
- **Plain English**: Smartly renders the game at a lighter resolution behind the scenes and reconstructs a crisp 4K/Retina picture using AI and motion history—giving huge frame-rate boosts while often looking sharper than native resolution.
- **Aliases**: DLSS, FSR, XeSS, MetalFX, STP, AI super-resolution
- **Common Symptoms**: Let players run smoothly at 4K / high resolution on mid-range PCs; Mac; or Steam Deck without turning the game into blurry soup
- **Example Prompt**: Wire smart resolution scaling so high-resolution monitors and handhelds run dramatically faster while keeping fine textures and edges crisp.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Integrate engine-native upscaling pipeline (Unity 6 STP / DLSS / FSR 2-3 / MetalFX, Godot 4.7 FSR 2.2, UE5.9 TSR + DLSS/FSR/XeSS plugins) with negative texture Mip Bias (log2(renderRes/displayRes)) so textures stay crisp, exact jitter + animated Motion Vectors, reactive mask for transparents/particles/UI overlays, and explicit Quality / Balanced / Performance / Native presets in Graphics Settings.
- **Tradeoff**: Boosts frame rate sharply by rendering at lower internal resolution, at the risk of ghosting on fast particles or missing motion vectors.
- **Verification**: Compare moving edges at native scale; Test the Quality and Balanced settings and watch moving effects to confirm zero shimmering or trails.

### Sharpening (CAS)
- **Plain English**: Gently restores fine texture crispness lost to temporal smoothing or upscaling by sharpening soft details without creating ugly glowing white halos around already-sharp high-contrast edges.
- **Aliases**: Contrast Adaptive Sharpening, RCAS, clarity boost
- **Common Symptoms**: After turning on TAA/FSR the world looks slightly soft—bring back crisp fabric and stone texture without harsh oversharpened outlines
- **Example Prompt**: Add smart adaptive sharpening that brings back crisp stone, foliage, and fabric detail without putting harsh crunchy outlines around edges.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Run AMD FidelityFX CAS / RCAS (sharpness 0.20–0.45, never > 0.65 which rings/halos!) after TAA/Upscaling and before Film Grain and UI/HUD; verify zero white-ring halos around dark hair against bright sky.
- **Tradeoff**: Recovers crisp texture micro-detail after TAA or upscaling cheaply, but over-sharpening produces bright ringing halos around edges.
- **Verification**: Check fine fabric weave and dark silhouettes against bright sky for natural crispness.

## Screen-Space Effects

### SSAO (Screen-Space Ambient Occlusion)
- **Plain English**: Automatically adds soft, natural contact shadows wherever objects touch floors, walls, or furniture corners in real time—making moved props and walking characters feel grounded instead of floating.
- **Aliases**: SSAO, live corner shading
- **Common Symptoms**: Furniture and characters look like they're floating slightly off the floor; Room corners and shelves look flat and paper-thin
- **Example Prompt**: Add real-time contact shading so furniture, feet, and room corners settle naturally onto floors instead of looking floaty—while keeping characters' faces clean and smudge-free.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Enable depth+normal SSAO pass (Unity URP ScreenSpaceAmbientOcclusion Renderer Feature AfterOpaque or DepthNormals, Godot ssao_enabled, UE5 AO, Three.js N8AO) with bilateral depth-aware blur (radius 0.3–0.6 m, intensity 0.4–0.8, fade cleanly near camera/sky, exclude/attenuate on stylized anime faces so noses/eyes don't get dirty gray smudges!); prefer half-res on mobile or disable on _PARLOUR_LOW_TIER in favor of baked AO.
- **Tradeoff**: dirty corners
- **Verification**: Inspect open planes and corners; Check where chairs meet the floor and look closely at faces to confirm zero muddy gray corners.

### HBAO / GTAO
- **Plain English**: Upgraded, physically accurate versions of live corner shading that eliminate muddy dark halos around foreground characters and give furniture, steps, and folds true-to-life depth.
- **Aliases**: Horizon-Based AO, Ground-Truth AO, high-precision contact shadows
- **Common Symptoms**: The corner shading puts weird dark foggy halos around my character against the sky!; Contact shadows look dirty and blotchy instead of crisp and natural
- **Example Prompt**: Upgrade the live contact shading to a higher-precision horizon method that eliminates those dark foggy halos around characters while making steps, alcoves, and furniture feel genuinely grounded.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Upgrade basic SSAO to GTAO (Ground-Truth Ambient Occlusion—visibility-bitmask/horizon integration with multi-bounce color-bleed approximation so shadows stay rich, not muddy gray!) or HBAO+ on desktop/high tier; enable spatial-temporal denoising and half-res depth-upsampling for ~0.4–0.8 ms cost; fall back to baked AO + light SSAO on low-tier mobile.
- **Tradeoff**: dirty corners
- **Verification**: Inspect open planes and corners; Walk in front of a bright sky and inspect room corners to verify clean edges.

### SSR (Screen-Space Reflections)
- **Plain English**: Reflects whatever is currently visible on your screen onto wet streets, marble floors, puddles, and glossy compacts—super fast and crisp, smoothly fading to room reflection probes when reflected things leave the camera edge.
- **Aliases**: SSR, wet-floor reflections, screen reflections
- **Common Symptoms**: Puddles and polished floors should mirror nearby lamps and characters; Why do floor reflections suddenly vanish or leave ugly streaks at the bottom edge of the screen?
- **Example Prompt**: Ensure polished floors, water, and puddles mirror nearby lights and characters, and blend smoothly into room reflections near the screen edges instead of abruptly snapping off.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Implement hierarchical-Z (Hi-Z) ray-marched SSR modulated by material Roughness (glossy cone trace / stochastic filter + temporal denoise); mandatory edge & back-face fade blending smoothly into box-projected Reflection Probes / IBL so reflections never pop off at screen borders; disable on mobile _PARLOUR_LOW_TIER (use box-projected Reflection Probes + planar vanity mirror where needed).
- **Tradeoff**: missing offscreen detail
- **Verification**: Pan reflected objects offscreen; Look down at a wet floor and tilt the camera up and down to verify smooth fading.

### SSGI (Screen-Space Global Illumination)
- **Plain English**: Lets bright colored walls, glowing lamps, and sunlit floors bounce soft colored light onto nearby characters and ceilings in real time—making rooms feel rich and alive without waiting for offline lighting bakes.
- **Aliases**: SSGI, SSIL, live color bounce
- **Common Symptoms**: The bright terracotta wall / neon sign isn't casting any warm colored bounce light onto nearby furniture; Indoors feels flat and disconnected when lights turn on/off
- **Example Prompt**: Ensure bright sunlit floors, warm walls, and glowing accents gently bounce soft colored light onto nearby objects in real time, falling back smoothly to room lighting probes when you look away.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Enable SSGI / SSIL (Godot ssil_enabled, Unity HDRP SSGI, UE5 Lumen Screen Traces, Three.js SSGI) at half-res with temporal accumulation + spatial-bilateral denoiser; pair with Light Probes / APV / Irradiance fallback so lighting doesn't suddenly go dark when bright bounce walls leave the camera frustum; gate strictly to Desktop/High tier (replace with Baked Lightmaps + APV/Probes on mobile TBDR).
- **Tradeoff**: offscreen loss
- **Verification**: Pan past bright surfaces; Stand near a sunlit colorful wall and turn the camera slowly to verify smooth bounce.

### Screen-Space Decals
- **Plain English**: Projects flat details—like puddles, footsteps, cracks, fallen petals, chalk art, or makeup splatters—right onto curved stairs, uneven ground, and walls like magic stickers without creating overlapping flickering geometry.
- **Aliases**: DBuffer decals, projected stickers/marks, deferred decals
- **Common Symptoms**: Footprints and rugs clip through uneven stairs or flicker weirdly!; Scatter puddles, cracks, and petals across stone walkways without editing every rock model
- **Example Prompt**: Switch surface details like puddles, footsteps, and fallen petals to projected decals that hug uneven ground and stairs with zero clipping or flickering—and masked characters out so floor marks never accidentally paint onto their feet.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Use engine depth-reconstructed / DBuffer Decal pipeline (Unity URP DecalRendererFeature DBuffer/ScreenSpace, Godot Decal node, UE5 Deferred/DBuffer Decal); angle-fade based on dot(surfaceNormal, decalForward) so decals never streak across vertical sides of steps; enforce strict Layer/Rendering-Layer Masks so floor puddles/dirt never accidentally project onto characters' shoes or dresses!
- **Tradeoff**: overdraw
- **Verification**: Inspect adjacent geometry; Walk right over a puddle or cobblestone decal to verify.

### Heat Haze / Refraction Distortion
- **Plain English**: Subtly bends and ripples the background image behind hot campfires, shimmering desert air, underwater ripples, glass bottles, or magical shockwaves—making air and glass feel physically tangible.
- **Aliases**: heat shimmer, shockwave warp, air distortion
- **Common Symptoms**: Make the air shimmer above the hearth/candle flames; Bend the background slightly through the curved glass compact lid; Add a rippling air wave when a spell hits
- **Example Prompt**: Add subtle rippling air/glass bending behind flames and glass surfaces while protecting anything in front of them from getting accidentally warped.
- **Owning Roles**: `technical_artist`, `art_director`, `environment_artist`
- **Guidance**: Sample CameraOpaqueTexture / HINT_SCREEN_TEXTURE offset by scrolling tangent normal/noise (strength 0.005–0.025, depth-tested against CameraDepthTexture so foreground objects in front of the flame don't accidentally get warped into the heat haze!); watch mobile TBDR cost—opaque-texture copy breaks single-pass tile rendering, so keep disabled on _PARLOUR_LOW_TIER or isolate to hero close-up scenes.
- **Tradeoff**: screen edge artifacts
- **Verification**: Inspect backgrounds through curved glass; Rotate behind the glass or fireplace—you should see gentle background distortion with clean foreground edges.

### Outline Pass (Sobel / Roberts Cross Edge Detection)
- **Plain English**: Automatically draws crisp ink outlines around every object, crease, and silhouette across the whole scene by spotting sharp changes in depth and surface angle—creating instant sketchbook, comic, or anime line art.
- **Aliases**: edge-detection outline, screen-space ink lines, comic outline pass
- **Common Symptoms**: Give the whole world clean hand-inked comic outlines!; Why do distant trees turn into solid black ink blobs?; Keep outlines crisp on characters without making noisy clutter on grass
- **Example Prompt**: Add clean automatic ink lines that trace object contours and crisp creases while gently fading in the distance so faraway trees never turn into dark blobs.
- **Owning Roles**: `technical_artist`, `art_director`
- **Guidance**: Run full-screen Roberts Cross (4-tap, faster for mobile/URP Render Graph) or Sobel (8-tap, cleaner gradients) over Depth (grazing-angle adjusted via 1 - N·V to stop flat floors from turning black!) + View Normals + optional Object/Material ID buffer; attenuate outline thickness/opacity cleanly with camera distance (preventing far trees turning into black blobs!) and support hybrid mode (inverted-hull vertex-color outlines on hero characters for artistic weight control + selective depth/normal outlines on architecture/props).
- **Tradeoff**: Applies uniform screen-space ink outlines without doubling mesh geometry, but depth/normal thresholds can chatter on foliage and distant objects.
- **Verification**: Check both a close-up object and a wide vista to confirm the line weight feels clean and readable.

## Studio Core (Camera)

### Physical camera (aperture, shutter, ISO)
- **Plain English**: Link aperture shutter and sensitivity
- **Aliases**: camera aperture, physical camera
- **Common Symptoms**: exposure feels synthetic
- **Example Prompt**: Address Physical camera (aperture, shutter, ISO) so the player sees clean results verified by: Compare equivalent exposure stops.
- **Owning Roles**: `technical_artist`
- **Guidance**: Link aperture shutter and sensitivity
- **Tradeoff**: coupled settings
- **Verification**: Compare equivalent exposure stops

### Lens distortion
- **Plain English**: Calibrate radial lens coefficients
- **Aliases**: barrel distortion
- **Common Symptoms**: straight lines curve
- **Example Prompt**: Address Lens distortion so the player sees clean results verified by: Inspect a grid after correction.
- **Owning Roles**: `technical_artist`
- **Guidance**: Calibrate radial lens coefficients
- **Tradeoff**: edge cropping
- **Verification**: Inspect a grid after correction

### Halation
- **Plain English**: Spread warm highlight energy narrowly
- **Aliases**: highlight bleed
- **Common Symptoms**: bright edges too clinical
- **Example Prompt**: Address Halation so the player sees clean results verified by: Inspect bright edges against black.
- **Owning Roles**: `technical_artist`
- **Guidance**: Spread warm highlight energy narrowly
- **Tradeoff**: color bleed
- **Verification**: Inspect bright edges against black

### Image stability
- **Plain English**: Stabilize subpixel sampling
- **Aliases**: stable image
- **Common Symptoms**: image crawls
- **Example Prompt**: Address Image stability so the player sees clean results verified by: Compare stationary frame differences.
- **Owning Roles**: `technical_artist`
- **Guidance**: Stabilize subpixel sampling
- **Tradeoff**: softness
- **Verification**: Compare stationary frame differences

### Ghosting
- **Plain English**: Reject inconsistent history
- **Aliases**: temporal trails
- **Common Symptoms**: moving objects leave trails
- **Example Prompt**: Address Ghosting so the player sees clean results verified by: Measure trails on moving silhouettes.
- **Owning Roles**: `technical_artist`
- **Guidance**: Reject inconsistent history
- **Tradeoff**: flicker
- **Verification**: Measure trails on moving silhouettes

### Disocclusion
- **Plain English**: Invalidate history on depth changes
- **Aliases**: history rejection
- **Common Symptoms**: newly visible pixels smear
- **Example Prompt**: Address Disocclusion so the player sees clean results verified by: Move foreground objects away.
- **Owning Roles**: `technical_artist`
- **Guidance**: Invalidate history on depth changes
- **Tradeoff**: noisy reveals
- **Verification**: Move foreground objects away

### Denoising (SVGF / a-trous)
- **Plain English**: Filter samples using depth and normal similarity
- **Aliases**: svgf, a trous, noise reduction
- **Common Symptoms**: noisy lighting
- **Example Prompt**: Address Denoising (SVGF / a-trous) so the player sees clean results verified by: Compare moving details to converged reference.
- **Owning Roles**: `technical_artist`
- **Guidance**: Filter samples using depth and normal similarity
- **Tradeoff**: detail loss
- **Verification**: Compare moving details to converged reference

### Specular aliasing
- **Plain English**: Filter roughness by normal variance
- **Aliases**: highlight shimmer
- **Common Symptoms**: sparkling metal
- **Example Prompt**: Address Specular aliasing so the player sees clean results verified by: Pan across glossy normals.
- **Owning Roles**: `technical_artist`
- **Guidance**: Filter roughness by normal variance
- **Tradeoff**: muted highlights
- **Verification**: Pan across glossy normals

### Temporal stability / flicker
- **Plain English**: Stabilize history weights and sample positions
- **Aliases**: temporal flicker, temporal stability
- **Common Symptoms**: lights flicker
- **Example Prompt**: Address Temporal stability / flicker so the player sees clean results verified by: Measure static variance and moving response.
- **Owning Roles**: `technical_artist`
- **Guidance**: Stabilize history weights and sample positions
- **Tradeoff**: response lag
- **Verification**: Measure static variance and moving response
