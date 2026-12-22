# Pixel textures, windows and props

[Skill](../../SKILL.md) · [Workflow](guide.md) · [简体中文](../pixel-art.md) · **English**

Choose the prompts that match the model. Replace brackets before sending them to your image tool or artist. Reuse approved assets and check the budget before requesting more. State which reference controls the palette and which controls scale.

## Match the character

Use the visible pixel height from feet to head, excluding transparent margins and display scaling. A 48-pixel character standing 1.6 m tall suggests about 30 source pixels per metre. Try 96 effective pixels across a 3.2 m wall. Check at gameplay size with depth of field off. A high-resolution file can still contain large, readable color clusters.

## Surfaces

**Roof**

> Paint an original pixel-art base color tile for [local roofing]. Look straight at the surface. Keep the ridge direction horizontal and the top of the slope at the top. Stagger about [count] shingles per row. Use short stepped highlights on a few edges and quiet areas between them. Match opposite edges under even diffuse light. Fill the square without sky, roof outline, text or cast shadows.

Map by slope length. Place snow, moss and repairs across the whole roof so a distinctive patch appears only once.

**Stone and plaster**

> Paint [stone or brick] at [real dimensions]. Stagger joints, vary block sizes and group related tones. Keep edge chips sparse. Make all four edges tile cleanly. Omit long cracks, strong center motifs, perspective and directional shadows.

> Paint a single [width by height] plaster wall. Keep most of the surface quiet. Expose [underlying material] near a damp corner in a few hard-edged clusters. Omit doors and beams. Fill the panel.

For a long wall, combine a plain tile and separate wear patches. Avoid stretching masonry around corners.

**Timber**

> Paint [wood] with grain along [beam direction], long color bands and sparse knots. Use a single board if the mesh already contains each plank. Keep edges continuous and omit repeated nail heads.

## One image per opening

**Shop glass**

> Paint only the inside of a [shop] window, straight on at [aspect ratio]. Leave a small pool of light near the center and dark corners. Put [wares] along the sill and [second object] to one side. Use clear pixel silhouettes. Fill the opening without exterior glow, wall, text or mullions.

Stretch one illustration across the whole opening behind modeled bars. Vary the interiors by trade. Keep some rooms dark. Control the picture, emission, light falling on the street and bloom separately.

**Door and sign**

> Paint one complete [door] with hinges on [side] and the handle at [height]. Show panel construction, worn lower edges and a few metal highlights. Fill the leaf without the frame, steps, wall or text.

> Draw a single [trade symbol] for a [size] sign on transparent pixels. Keep a readable silhouette and clear margins. Leave lettering and brackets for separate layers.

Remove painted hardware already modeled in 3D. Apply each panel once with local UVs.

## Transparent cutouts

> Draw separate [plants or objects] for [region, season, viewing angle]. Vary the silhouette of each piece. Match the character’s pixel clusters and the ground’s shadow colors. Keep the crown, root or base visible with transparent padding. Omit baked ground shadows, outlines in white, backdrop, text and checkerboards.

Check alpha against light and dark backgrounds, anchor the base and test movement. For a compact harbor atlas, try four equal opaque cells containing slate, boards, a door and a shop interior. Check actual crop lines before splitting. Repeat-test the two surfaces and use the other panels once. Keep transparent objects separate. For a failed cell, preserve its palette and orientation and request only that replacement. See [materials](materials.md) and [review](review.md).
