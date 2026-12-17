# Running the geometry check

Render a full-screen triangle into a 128 × 32 RGBA8 framebuffer in WebGL2. Disable blending and read the raw four channels. Assemble the fragment source in this order:

1. `#version 300 es`, followed by `precision highp float;` and `precision highp int;`.
2. [Wind](../wind.glsl).
3. [Profiled engraving](../../sculpt/lib/23_profile_engrave.glsl).
4. [Cylinder and coating operators](../../sculpt/operators/cylinder_coating.glsl).
5. [Check entry point](geometry.glsl).

All 4,096 pixels should return (255,255,255,255). A failing channel identifies the group below. For a negative control, change the expected exposed material ID from 1 to 0 and check that the alpha channel reads zero.

| Channel | What it tests |
| --- | --- |
| Red | The attachment remains fixed under bend and twist. |
| Green | Inverse deformation recovers a moved sample to within 2 × 10⁻⁶ model units. |
| Blue | Surface distance on both sides of the cylinder seam, the floor and opening of a 45° V-cut, clearance inside the cut, and solid stock below the floor. |
| Alpha | A chip exposes substrate at the specified coating depth. The intact outer face has the enamel material ID. |
