# Build a playable blockout

[Skill](../../SKILL.md) · [Workflow](guide.md) · [简体中文](../blockout.md) · **English**

Use Node.js 18+ from the installed Skill folder. Three.js is bundled. Each output directory must be new or empty. Copy [the harbor](../../examples/terraces) or [the grove](../../examples/grove) to start your own project.

```sh
node scripts/check-world.mjs examples/terraces/world.json
node scripts/blockout.mjs examples/terraces/world.json ../demo-port
node scripts/blockout.mjs examples/grove/world.json ../demo-forest
```

Both tools read routes.json beside world.json. An explicit path can be added as the last argument. Without routes only the standing points are checked.

- Open index.html offline. Use WASD or arrows, Shift to run, Space for overview, drag to rotate, wheel to zoom, R to reset. The on-screen joystick works on touchscreens.
- Import project.godot in Godot 4.8 Forward+. Use B for overview, N for the next spot, R to reset, H for the HUD, 1–7 for [lighting](lighting.md), F for depth of field.
- Import blockout.glb for the meshes and materials. Movement, lighting and camera logic live in the preview scripts. Edit the source data and regenerate in a fresh folder.

## Format v1

Use metres. X points right, Z points south and Y points up. Point arrays use **[x,z,y]**. See the [world schema](../../schemas/world.schema.json) and [route schema](../../schemas/routes.schema.json).

| Field | Meaning |
| --- | --- |
| version, name | 1 and the map name |
| player | Optional height, radius and step. Defaults are 1.8, 0.32 and 0.35 m. |
| floors | Named rectangles with x < X, z < Z and elevation y. For slopes set axis to x or z and end to the height at the larger coordinate. Types include land, deck, bridge, ramp and stairs. |
| solids | Rectangles from y to absolute top. Use box, house, tower or tree. |
| lights | Optional lamp centers with x, z and y. The posts block movement. |
| spots | At least one [name,x,z,y]. The first is the spawn. Give stacked paths separate heights. |
| routes.json | Each polyline has at least two points. Only its last point may have a fourth value of false, indicating that the last segment must be blocked. |

## Small test

**world.json**

```json
{"version":1,"name":"Gate","floors":[{"name":"Court","x":-6,"z":-4,"X":6,"Z":4,"y":0}],"solids":[{"kind":"house","x":1,"z":-2,"X":4,"Z":2,"y":0,"top":3}],"spots":[["Entry",-4,0,0]]}
```

**routes.json**

```json
[[[-4,0,0],[0,0,0],[0,3,0],[5,3,0]],[[-4,0,0],[2,0,0,false]]]
```

Save both files together. Remove false from the second route to check that the house blocks it. Preserve both approved files for [model checks](guide.md). Sampling covers the supplied paths and spots. Test nearby edges in play as well.
