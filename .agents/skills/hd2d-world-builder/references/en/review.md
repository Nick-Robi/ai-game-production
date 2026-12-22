# Review the scene in play

[Skill](../../SKILL.md) · [Workflow](guide.md) · [简体中文](../review.md) · **English**

Confirm the game loaded the intended export. Match camera transform, character position, resolution, time and weather. Walk both ways. Isolate the first change that makes an area look wrong, repair that layer and capture it again.

| Compare | Look for | Try first |
| --- | --- | --- |
| Blockout and neutral clay | Repeated silhouettes, thin eaves, missing supports | Change entrances and volumes. Inspect side walls and bridge undersides. |
| Clay and base color | Plastic roofs or mismatched pixel scale | Isolate specular and normal effects. Match the character’s color clusters. |
| Street view and close-up | Identical cracks, snow patches, repeated handles | Map large wear across a whole surface. Fit a door or window once. |
| Local lights off and on | White windows, floating feet, dark ground | Separate emission, street lighting, bloom and contact shadows. |
| Cutouts and moving camera | White edges, floating roots or flat side views | Check alpha, anchoring and angle. Try crossed planes or geometry. |
| Depth of field off and on | Blurred followers and unreadable junctions | Cover party heads and feet in the focus range. |
| Outbound and return | Popping occlusion, gaps or edge shimmer | Check mesh contact, mipmaps and the exact route again. |

## Inspect a static GLB

Run from the Skill directory. The second path is optional.

```sh
node scripts/audit-art.mjs current.glb accepted/blockout.glb > art-review.json
```

- **matchingBaseline** lists unchanged local triangle geometry. **repeatedGeometry** groups identical meshes in the active scene. Shared beams and preserved terrain are often intentional.
- **uvReview** flags missing or collapsed texture coordinates. Check visible faces first. A thin edge can deliberately sample one color.
- **withoutBaseColorMap** lists nodes with no base color map. Inspect **details** for material names, primitive counts and texture slots. Vertex color and emissive materials can be deliberate.

Use ordinary uncompressed static triangle GLBs. The comparison ignores node transforms and materials. Rebuilding topology can change a match. Check the actual view and [clearance](clearance.md) separately. Report changes, reuse, placeholders and untested areas by location, with source files and reproducible views.
