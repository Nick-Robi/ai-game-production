# Local sculpt tools

Studies 21–28 operate in model units. Stock fields are negative inside a solid. An outline is a signed 2D distance, negative inside the design and positive inside a letter counter or other hole. A face height of zero is the original surface, with positive height pointing out. Pass normalized axes when building a tool frame.

| Study | Caller supplies | Example |
| --- | --- | --- |
| 21 · Selected-edge finish | Two signed plane distances, their normal dot product, and the setback or radius. The three-plane function supports orthogonal corners. | Matching chamfered brass and filleted steel gauge blocks. |
| 22 · Local planar scrape | A point in a finite tool frame with its origin on the finished plane. Radius, reach, and shoulder control the footprint. | Swept, rounded-end scrape tracks across a bedded limestone blank. |
| 23 · Profiled engraving | Distance to a centreline, face height, depth, and a V, ball, or flat cutter. The V half-angle is in radians. | Three R cuts in one brass plate, with a finished edge and a local scrape at the corner. |
| 24 · Outline emboss and deboss | A closed outline, signed relief, wall draft, cap rounding, and available backing. | A B with two counters on a domed seal, a raised rim, and a pressed inner ring. |
| 25 · Stepped pocket | Outer outline, depth to the first ledge, total floor depth, and ledge width. | An aluminium housing with a recessed seat, milled slots, and counterbored mounting holes. |
| 26 · Fitted inlay | A shared outline, bed depth, insert top height, and clearance per side. | Brass marquetry in walnut. The result exposes the assembled exterior, each solid and a material ID. |
| 27 · Pinch and crease | Signed cross-stroke distance, width, draw, signed ridge height, end taper, and sharpness. | Three curved strokes on blue modelling wax. The inverse warp carries the underlying tool grain into the folds. |
| 28 · Directional scallop gouge | Two stroke endpoints, nose radius, bite depth, and independent entry and lift distances. | Overlapping, staggered gouge cuts inside a carved tray. |

## Applying the operators

**Selecting an edge.** For a convex intersection of two planar faces, replace the sharp field `max(a,b)` with `edgeFinishPair(a,b,normalDot,width,roundness)` before combining other face constraints. Use `edgeFinishInside` for an inside corner of a union. For a box with all edges selected, pass `abs(p) - halfSize` to `edgeFinishCorner`. Keep the tool smaller than adjacent features. Automatic edge detection and arbitrary three-plane mitres are outside these functions’ contracts.

**Sweeping a scrape.** Use `localScrapeStroke` with a half-travel distance to extend the footprint along the tool’s local X axis. At zero travel it evaluates the original circular cutter. Radius, shoulder and axial reach retain their original dimensions.

**Selecting a face.** Supply a continuous local chart around the operation. For a planar surface, project the sample onto two unit tangent axes for the outline or path, and onto the outward normal for height. On a curved surface, use the local parameterization and account for its stretch. Restrict the chart to the intended piece of stock when another wall shares its projection. For a blind pocket or deboss, reserve the desired back-wall thickness when setting depth.

**Combining cuts.** Feed the returned stock field into the next operation. Give each cutter its own depth and profile at crossings. For a constant-profile path, the stroke helpers in [study 16](lib/16_damgroove.glsl) supply the closest distance. To traverse a curve with a spoon gouge, split it into strokes and specify where the tool enters or lifts. A zero ramp leaves a rounded end cap.

**Pinching existing detail.** At signed distance `x`, evaluate `pinchCrease`. Sample the original chart at `uv + transverseDirection * sourceShift` and add `height` to the resulting surface height. A positive crest and its negative shoulders balance in a cross-section with constant settings. The result is a height displacement. A marcher must account for the combined slope of the base, warp, and relief.

**Material boundaries.** Use `FittedInlay.d` for the exterior and evaluate `material` at the surface hit. Use `host` and `insert` for separate stock and insert renders. A positive clearance opens a physical gap. At zero clearance the exterior has no buried zero sheet at the seat.

## Reproducing the gallery

Draw a full-screen triangle in WebGL2. Assemble a fragment shader in this order:

1. `#version 300 es`, `precision highp float;`, and `precision highp int;`.
2. `#define TOOL_STUDY 21`, substituting any ID through 28.
3. Append `sculpt/lib/00_common.glsl`, `sculpt/lib/16_damgroove.glsl`, and modules 21 through 28 in numeric order.
4. Append [tool_studies.glsl](examples/tool_studies.glsl). Set `uResolution` to the drawing-buffer size. Use `uView = 0` for the gallery camera, `1` for a grazing view, `2` for a cutaway, or `3` for a close-up. Vary `uLightAzimuth` in radians to sweep the light and its reflections around a fixed specimen.

The gallery JPEGs use a 960 × 720 render downsampled to 480 × 360. Lights, cameras, and procedural finishes are defined in the example shader.

## Dimensional checks

These examples use a planar support. Set optional rounding to zero when measuring a sharp intersection.

| Operation | Input | Expected result |
| --- | --- | --- |
| Edge finish | Perpendicular faces, chamfer setback 0.2 | The bevel intersects both faces 0.2 from the original edge. The point with face distances (−0.1, −0.1) is on the bevel. |
| Local scrape | Footprint radius 0.5, shoulder 0.05, reach 0.3 | The central disk of radius 0.45 is flat. Stock more than 0.3 above the cutting plane is beyond the tool. |
| Engraving | V half-angle 45°, depth 0.1 | The opening measures 0.2 across. At a crossing of two passes the deeper cutter determines the floor. |
| Outline stamp | Deboss depth 0.5 with available backing 0.12 | The floor stops at −0.12. A positive island in an embossed outline remains an open counter. |
| Pocket | Ledge depth 0.05, floor depth 0.15, ledge width 0.08 | A point 0.035 inside the outline lands on the ledge. A point 0.2 inside reaches the floor. |
| Inlay | Bed depth 0.08, top −0.02, clearance 0.01 | Insert thickness is 0.06, with a 0.01 side gap. Its bottom touches the seat. |
| Pinch | Width 1, unit draw, constant envelope | The warped cross-section stays ordered, and the positive and negative relief areas balance. Both outputs vanish at the footprint edge. |
| Gouge | Span 1, radius 0.1, depth 0.08, entry 0.2, lift 0.25 | The centreline reaches −0.08 between 0.2 and 0.75 along the stroke and returns to the face at the ends. |

## Cylinder engraving and chipped enamel

The [curved finish operators](operators/cylinder_coating.glsl) extend study 23. For cylindrical stock, transform samples into a local frame with the cylinder axis along Y. Specify stroke endpoints in model units as (unwrapped arc length, axial height). The cut follows the lateral surface across the angular seam. Set depth below the cylinder radius. Use successive segments for paths longer than one revolution. Doubly curved surfaces require a different chart.

For enamel, supply the signed field of the **finished exterior**, a signed chip outline, thickness and bevel setback. The substrate is an inward offset of that exterior. A negative chip outline exposes it. Use the returned material ID at the surface to select the enamel or metal finish. Thickness should fit within the stock's local feature size.

After the WebGL2 fragment header, concatenate study 23, the operators, and the [specimen renderer](examples/curved_finish.glsl). Set the drawing-buffer size in `uResolution` and sweep `uLightAzimuth` in radians. `uSpecimen` 0 and 1 compare the same 0.055-unit-deep chevron on brass cylinder and plate. Modes 2 and 3 show a chipped 0.052-unit enamel layer and a cutaway through its edge.
