# Ginkgo in a broadside gust

The attachment stays fixed. The stalk bends first, the fan rolls as the gust builds, and the two sides flex by slightly different amounts. The shader evaluates a pose directly from time, so scrubbing or skipping a frame preserves the motion. In a WebGL2 host, set `uResolution` in drawing-buffer pixels, `uTime` in seconds and `uWindStrength` in the range 0–1. Zero is the default. Set `uCamFov` to 46 degrees for matched framing when comparing strengths.

## What the experiments support

Tadrist, Julio, Saudreau and de Langre measured the onset of torsional flutter in a wind tunnel. Orientation mattered. Even the two *Ficus benjamina* specimens had different natural torsional frequencies, 14.1 and 8.4 Hz. That supports separating load-driven bending from oscillatory twist and cautions against transferring a frequency across species. Here the roll starts above a tuned load threshold and the fan twists around the petiole axis. [Leaf flutter by torsional galloping, 2015](https://yakari.polytechnique.fr/Django-pub/documents/tadrist2015rp-1pp.pdf)

A whole-tree wind experiment distinguished individual leaf flutter from the lower-frequency movement of branches under turbulent loading. The fixed attachment in this study isolates the individual leaf. Vogel also measured broad leaves changing their configuration as wind speed rose. Extrapolating the flutter amplitude indefinitely would miss that behavior. This shader covers one repeatable gust with a bounded load. It does not model branch sway, folding in high winds, or a transition between wind directions. [Foliage motion under wind, 2018](https://pmc.ncbi.nlm.nih.gov/articles/PMC6000177/) · [Drag and Reconfiguration of Broad Leaves in High Winds, 1989](https://academic.oup.com/jxb/article-abstract/40/8/941/605983)

## How the shader uses those findings

The load envelope is a raised cosine to the fourth power over five seconds. For bending, the shader evaluates the periodic response of a damped linear oscillator separately for each of the envelope's four Fourier harmonics. This gives the stalk a phase lag and recoil without keeping state between frames. The 0.67 Hz natural bending frequency, 0.24 damping ratio, 1.6 Hz flutter and phase offsets are animation parameters. Strength has no conversion to metres per second. Calibration would require time-resolved ginkgo measurements with known leaf dimensions, orientation and air speed.

Along the stalk, normalized station *u* goes from zero at the attachment to one at the fan. The deflection profile is *u²(3−u)/2*, the normalized small-deflection cantilever profile under a tip force. Its slope vanishes at the root. The fan continues along the tip tangent. A separate smooth roll increases along the stalk, and a smaller delayed flex grows across the fan toward its margins. This construction preserves the shared junction and permits some stretching. It omits inextensibility and aerodynamic feedback.

The inverse deformation preserves the longitudinal coordinate, so each world-space sample can recover its material coordinates without iteration. Blade thickness, veins, face labels and fine grain all use those coordinates. Normals differentiate the deformed field. Ray bounds expand with bend and roll, and a bound on the inverse map's stretch reduces march steps during the gust. The original leaf field remains approximate near fine veins and grazing intersections. [Hart, Sphere tracing](https://graphics.stanford.edu/courses/cs348b-20-spring-content/uploads/hart.pdf)

## Render and geometry checks

These measurements used WebGL2 in Chrome with ANGLE Metal on an Apple M4. The baseline was the ginkgo shader at commit `e1abe45`.

| Check | Method | Result |
|---|---|---|
| Still leaf | Compare zero wind to the baseline in hero, underside and grazing views at 320 × 240 | Face and stalk IDs matched exactly. Largest channel difference was 1/255 in the lit render and 2/255 in the vein/thickness diagnostic. |
| Attachment and surface coordinates | Forward-transform six landmarks in double precision at 40 evenly spaced times, then recover them through the shader with a floating-point framebuffer | Maximum coordinate error was 4.1 × 10⁻⁷ scene units. At the attachment it was 2.4 × 10⁻⁸. |
| Loop | Compare full-strength renders at 0 and 5 s, then repeat 5 ms on either side | All three pairs matched pixel for pixel at 320 × 240. |
| Thin silhouette | Compare the production march to one capped at 0.0015 scene units per step with a 4,096-step budget. Use three views at 160 × 120 and times 0, 1.8, 2.36, 2.62, 2.85, 3.3 and 5 s | One coverage disagreement among 29,701 foreground pixel observations. It appeared in the hero view. The grazing and underside silhouettes agreed at every sampled time. |
| Bounding box | Expand the primary ray box by another 0.4 scene units on every face and raise the iteration budget | Identical silhouettes in all 21 comparisons. Face or stalk classification could still differ near surface boundaries. |
| Rendering cost | Twelve timed draws at 480 × 360 around the peak gust, after a warmup, synchronized by pixel readback | Median 1.20 ms for the original static shader and 1.95 ms for full wind, each using its default framing. These are local draw-and-readback timings. |

The smaller-step reference shares the same underlying implicit leaf and hit tolerance as the production shader. It checks march behavior. It cannot validate the original leaf surface or botanical accuracy. Mobile GPU performance and species-specific motion remain unmeasured.

## Pinned dew

Set `uDew` to 1 to add a sessile drop to the upper fan. The control scales its contact radius up to 0.083 model units. The contact surface uses the vein relief and blade thickness at each sample in rest coordinates. The drop follows the same inverse deformation as the leaf. The renderer uses the capillary-limited profile and water Fresnel equations from the [dew material](../materials/lib/18_dew.glsl), then traces the refracted ray against the moving leaf. In diagnostic views the drop is cyan. This study covers a pinned drop; sliding and detachment require a separate contact model.
