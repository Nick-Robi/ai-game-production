# Glass and liquid interfaces

The ten specimens share a receiver with ruled lines that show refractive displacement. Each specimen sets its camera height, target and focal length. Two studio softboxes reveal changes in surface orientation. The separate light pass measures where refracted packets land on the table.

| Specimen | What to inspect |
| --- | --- |
| Half-filled tumbler | Above the waterline a side ray crosses glass and air. Below it the inner wall meets water. The water surface rises toward the inner wall. |
| Oil over water | The amber upper layer adds an oil–water transition. Its selective absorption increases with path length. |
| Entrained bubbles | Five closed air pockets reverse the index transition inside the water. Grazing rays can undergo total internal reflection. |
| Fluted crystal | Fourteen flutes vary the outer normal around a smooth inner wall and spread the transmitted flux across the receiver. |
| Submerged lens | Two intersecting spherical surfaces form a biconvex inclusion with a higher index than its surrounding water. |
| Inverted air bell | A submerged glass dome encloses trapped air above an internal waterline. A ray can meet both glass walls and the air pocket. |
| Dye cuvette | Flat parallel walls isolate path-length-dependent absorption. The narrow side of the rectangular cell transmits a different colour from the broad face at oblique incidence. |
| Ripple dish | A pair of interfering damped ripples changes the free-surface normals while the wall stays fixed. Update both passes when changing time. |
| Pendant drop | A water neck joins a suspended bulb beneath a hollow tube. Its curved underside concentrates the table irradiance. |
| Dispersive prism | Three representative visible-band indices trace separate refractions and light footprints through a triangular prism. |

## Camera pass

Use a full-screen triangle. Concatenate these sources, separated by newlines:

1. `#version 300 es`, `precision highp float;` and `precision highp int;`.
2. [Common geometry](lib/00_common.glsl) and one numbered scene from `lib/`.
3. [Boundary transport](examples/transport.glsl).
4. [Camera fragment entry point](examples/render.glsl).

Set `uResolution` to the drawing-buffer size, `uTime` in seconds and `uLightAzimuth` in radians. With `uDebug=1` the output is the number of interface crossings divided by 18. Use `uDebug=2` to isolate the radiance returned by ordinary reflected branches. Inspect the lip, the waterline and the thick base of the tumbler with the fast-reflection switch on and off. The camera can run by itself with `uHasReceiver=false`. Use the light pass below for the concentrated table light in the previews.

## Table caustic pass

1. Allocate a square 256 × 256 RGBA16F texture, enable `EXT_color_buffer_float`, attach the texture to a framebuffer and check completeness. Use linear filtering and clamp-to-edge wrapping. Clear the target to zero, disable depth testing and enable additive blending with ONE, ONE.
2. For the vertex shader, concatenate the camera source list through step 3 and append [receiver.vert.glsl](examples/receiver.vert.glsl). For the fragment shader, use the precision/version header and [receiver.frag.glsl](examples/receiver.frag.glsl).
3. Set `uGrid=384`, `uMapSize=256` and the same light angle and time as the camera. Draw 384² points. Each vertex launches a parallel packet toward the scene. A packet that crosses the object and reaches the table deposits its surviving RGB flux with a normalized five-pixel kernel. TIR redirects the packet. Ordinary transmission reduces its energy by the Fresnel reflection fraction.
4. Restore the display framebuffer and viewport, disable blending, bind the texture to `uReceiver` and set `uHasReceiver=true`. Rebuild the map after a light change or a ripple animation update. The receiver spans 5.6 × 5.6 scene units in XZ. Direct light is added separately where the light ray clears the specimen.

The receiver estimates local irradiance from packet density, following the light-path principle used in photon mapping. It is a finite planar map. Changing the grid, map resolution or filter size changes the peak brightness and blur. [Jensen, Global Illumination Using Photon Maps](https://graphics.stanford.edu/~henrik/papers/ewr7/ewr7.html)

## Optical assumptions

Each location is classified as air, wall glass, bulk liquid or an inclusion. Rays refine a detected change of medium, apply the index ratio of those two media, attenuate over the traversed distance, and continue across up to 18 interfaces. At each ordinary Fresnel split the camera follows the reflected branch through up to 12 more boundaries. Absorption and total internal reflection continue along that branch. When it escapes, it sees the table, its caustic map, or the studio sky. Further ordinary splits along that secondary branch use a sky lookup. Set `uFastReflection=true` to use that lookup at the first split as well. TIR follows the reflected direction through the specimen. The method omits recursive reflected caustics, and very thin or grazing features can reach the crossing-search budget. The prism uses three bands. The glass and dye coefficients are illustrative. Water uses a representative visible-light index of 1.333; measured water indices vary with wavelength, temperature and pressure. [PBRT on dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission) · [IAPWS water-index release](https://iapws.org/technical-guidance/release/Rindex)

The meniscus uses exponential decay with distance from the wall, a form motivated by the linearized static wall-meniscus equation. Heights and decay lengths are tuned in scene units. The model does not solve the full contact-angle and fixed-volume boundary problem. [Bush, Interfacial Phenomena, lecture notes](https://ocw.mit.edu/courses/18-357-interfacial-phenomena-fall-2010/04759cfc15c79928ca9f72a18b3864dd_MIT18_357F10_lec_all.pdf)

## Numerical checks

Use the half-filled tumbler, then substitute [tumbler.glsl](checks/tumbler.glsl) for the camera entry point. Draw 64 × 32 pixels into an unblended RGBA8 framebuffer. White means pass. RGBA respectively test normal-incidence Fresnel, the critical-angle transition, ordered media across the top and both side walls, and intersection heights. All 2,048 samples passed on Chrome WebGL2, Apple M4 / ANGLE Metal.

All ten receiver maps produced finite, nonnegative flux and focused some light above the unobstructed direct-light density. At the gallery settings, the tumbler peaked at 7.33 times that density; across the ten specimens the range was 1.88–40.92. These are rendered estimates, not photometric measurements.

For the [reflected-path check](checks/reflection.glsl), assemble the complete tumbler camera shader, rename its entry point to `cameraMain`, and append the check. Disable the receiver and draw 64 × 32 pixels. Red and green verify a reflected branch reaching the table or escaping into the sky. Blue checks a vertical underwater ray against absorption over the known depth and the normal-incidence Fresnel split at the free surface. All 2,048 pixels passed.
