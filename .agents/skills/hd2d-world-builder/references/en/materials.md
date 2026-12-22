# Materials and texture review

[Skill](../../SKILL.md) · [Workflow](guide.md) · [简体中文](../materials.md) · **English**

After the blockout passes, use a neutral material to judge silhouettes, massing, structure, and clearance. Start on textures once the sample model is approved or the user asks for them. Keep the original scene and a snapshot of the walk data. Reuse wall sections, doors, windows, and tiles across a dense street. Give each building a recognizable silhouette. Reserve custom geometry for landmarks and features that change the route.

## Prepare and map textures

- Inventory existing materials first. To save generation costs, request several related tileable base colors in one grid. Specify each row, equal full cells, a straight-on view, and even diffuse light. Keep borders, lettering, and directional shadows out. Save the source, reference IDs, prompt, generation status, grid positions, and area in meters. Check each cell boundary and export each tile separately before repeating it to avoid color bleeding.
- Set UV scale in world units. Unwrap walls by horizontal distance and height, roofs by slope length. Run tile courses parallel to the ridge, wood grain along beams, and masonry continuously around the building. Use nearest filtering for close-up pixels and mipmaps at distance. Move through the scene to catch shimmer and repetition.
- Check base color, occlusion, and lighting before adding normal maps. Separate window emission from light on the pavement. Keep the signboard and precise lettering on separate layers.
- Compare the approved blockout and the detailed sample from the same camera. Check roofs, corners, stairs, arches, and scale against the character. If materials split a mesh into primitives, keep the occlusion groups organized by physical part so a whole roof, bridge deck, or support fades together. Replay the approved route with the actual characters.

## Vary neighboring façades

1. Find a view with three or four buildings. Compare the snow or wear on each roof, the color pattern across each wall, and what is visible in each window. Choose displays that fit the shop, such as books, loaves, or drying herbs. Look for damage or interiors repeated at exactly the same height.
2. Stagger masonry courses and keep color shifts stable per wall section. Use world coordinates for broad patches of snow and wear. Map a door, window scene, or crest once using local UVs so it stays intact and handles don’t repeat.
3. Tune the frame, interior, and halo separately. Use the interior’s color and brightness to drive emission. Preserve dark muntins and reflections. Where the artwork already draws the frame, reduce overlapping 3D trim. Inspect the material by day and check for blown-out interiors at night.
4. Save matching before and after views of the street and a close-up of the windows. Walk the route to catch sliding textures, flickering highlights, or distortion. Prioritize repeated pieces visible together in one shot.

When switching engines, check highlights on pale surfaces. Compare snow, window frames, and steps. Tune ambient, key, and local lights independently for each engine. Look at close views for hard rectangular edges and low-resolution seams that disappear in an overview.
