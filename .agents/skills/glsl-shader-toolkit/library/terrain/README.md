# Terrain studies

Each numbered file in [lib](lib) is a complete GLSL ES 3.00 fragment shader. The [terrain credits and study index](../../credit.md#terrain-studies) groups the collection into [studies 01–10](../../credit.md#shader-terrain-lib-01-glacial-trough), [11–20](../../credit.md#shader-terrain-lib-11-impact-crater), and [21–30 (four seasons)](../../credit.md#photographic-references-for-series-iii).

Draw a full-screen triangle in WebGL2 and set `uResolution` to the drawing-buffer size. Start with the remaining uniforms at zero. The shader supplies its reference camera and lighting.

| Uniform | Use |
| --- | --- |
| `uView` | Select the built-in hero (0), close (1), or reverse (2) camera. |
| `uEye`, `uTarget` | Set distinct positions for a custom camera. World coordinates use metres with +Y up. |
| `uSlide` | Translate the camera sideways in metres. |
| `uLight` | Select the default sun (0) or alternate illumination (1 or 2). |
| `uDebug` | Use 0 for the final image. Modes 1 and 2 expose study-specific diagnostics. |
| `uReference` | Enable finer traversal when checking intersections. |

Some water studies expose additional controls. For example, [tidal marsh](lib/08_tidal_marsh.glsl) accepts both `uTide` and `uTime`.

Birch peat upland supports `uWindStrength` (0–1), `uTime` (seconds), and `uWindHeading` (world XZ direction). A gust front travels 48 metres in five seconds, sampled at each tree root. The trunk and main fork keep their original geometry. Outer branches, foliage intersections and the shadows cast by those crowns follow the gust.
