# Detailed models and walkable space

[Skill](../../SKILL.md) · [Workflow](guide.md) · [简体中文](../clearance.md) · **English**

## Review the geometry

Keep the approved coordinates, foot heights, and blocked areas fixed. Work in a new directory and capture a representative street first. Compare the clay and finished models from the same camera. With textures off, you should still see entrances, roof thickness, supports, eaves, window recesses, and distinctive silhouettes.

Reuse small parts where useful. Record each house’s orientation, ridge line, and identifying feature. Check the backs of buildings, signs, awnings, bridge joints, landings, and where props meet the ground.

Group editable sources by building, roof, bridge, support, occluder, and moving part. Put pivots on the actual axes of rotation and keep bearings separate. Verify axes, textures, and vertex colors after import. Document how procedural pieces were made and what can still be edited. Leave the final call on appearance to the user.

## Test movement and the visible model

Replay routes that should pass and routes that should stop in the engine. Check spawn points. Separately sample the visible geometry at regular intervals along the passable paths. Cast down for support and up from above step height for obstructions. A gap in a bridge can be invisible to the movement data.

Run the [Blender check](../../scripts/check-clearance.py) from the installed Skill directory. Substitute your scene and JSON files. The command leaves the scene unsaved.

```sh
blender -b scene.blend --python-exit-code 1 -P scripts/check-clearance.py -- world.json routes.json --height 1.86 --radius 0.247 --spacing 0.1 --step 0.217
```

- Use meters. Map world coordinates to Blender as `(x, −z, y)`. Use the visible view layer and exclude hidden colliders and staging planes.
- In `world.json`, each rectangle in `floors` has `x, z, X, Z, y, end, axis`. The first four fields define its extent. Omit `axis` or set it to an empty string for flat ground. For `x` or `z`, height varies linearly from `y` to `end` along that axis. Slope selection uses `player.step` (0.35 m by default in v1). The preview requires a spawn in `spots`, formatted as `[["name", x, z, height]]`.
- `routes.json` contains an array of polylines. Each point is `[x, z, height]`. To mark a segment that should be blocked, append `false` to its final point. Put that point at the end of the route. The script skips this segment. Test it in the game, along with overall connectivity.
- Adjust `--height` for actor height, `--radius` for lateral offsets, `--spacing` for maximum sample spacing, and `--step` for geometry tolerance, independent of `player.step`. One central ray checks support. The center and four offsets check clearance. Thin geometry, side obstacles, and unsampled regions still need continuous collision testing in play.
- Move the character before placing the follow camera. Record separate heights on the bridge and under it. Capture entry and exit at arches. Keep the supporting surface when hiding obstructions. Label gameplay captures, offline renders, and clay views separately.

## Check moving parts

Inspect the imported node names and types. Godot may interpret a mill mesh ending in `_Wheel` as a vehicle component. Rename it for export or disable suffix processing where appropriate, then reimport. Play several frames. The axle should stay put, the wheel should turn, and the supports should remain still. Save the import settings with the project.

## Soften exposed edges

Find the longest straight edges and sharpest corners in the gameplay view, especially where snow meets a wall. Preserve collision. Merge adjacent patches at the same height on each level. Exclude internal seams, covered surfaces, and flush connections to bridges or ramps. Split the remaining edges into sections and mark which way each faces and whether anyone can walk underneath.

- Preserve structural lines and railing spacing. Give the snow depth. Let it project outward, fold down, and taper toward the path. Shape a few large drifts and add smaller gaps and shadows underneath. Wrap the snow around outside corners and leave room for buildup in inside corners.
- Hand-place rocks supported by the wall, clusters of icicles at drip points, and twigs in the gaps. Leave some masonry visible. Use a separate random seed so changes stay local.
- Group the added meshes separately. Starting about one character radius from the edge, sample several rows of previously walkable positions. Check for new geometry between ankle and head height and for overhangs above the lower path. Repeat the route with stairs, bridge approaches, and the last party member in view. Compare day and night from matching angles for overlaps or floating stones.
