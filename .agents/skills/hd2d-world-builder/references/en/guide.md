# HD-2D map workflow

[Skill](../../SKILL.md) · **English**

Start from a sentence, an angled sketch, a blockout, or an existing scene. The installed Skill is [hd2d-world-builder](../../SKILL.md). This page explains its workflow in English.

Check the project conventions and handoff notes first. Resume from the last approved stage and deliver the stage the user asks for. Record what is ready, what remains, where the files are, and how to verify them. For paid image generation, check prior runs and existing assets first. Respect the user’s choice of tool and budget. They can also supply artwork or use prompts for manual import.

**v0.3.0** · [Six prompts](prompts.md) · [Concepts](concepts.md) · [Map data](blockout.md) · [Modeling](modeling.md) · [Pixel art](pixel-art.md) · [Lighting](lighting.md) · [Review](review.md)

## Pick a layout

- If the route is unclear, ask once whether the player should take a direct path or explore side streets. Choose scale, height changes, and the number of crossings to fit the place.
- The default visual reference is the HD-2D look of *Octopath Traveler*. Give the map its own layout and landmarks. Follow the user’s style preference if they specify one.
- Compare options with the same camera and art direction. Explain what changes along the journey, including elevation and connections. A, B, and C label individual proposals. Vary the structure each time and keep an approved design.
- Mark boundaries, main paths, landmarks, entrances, exits, and connections between levels. Flag inferred stretches behind buildings. Keep measurements in world units alongside the illustration. See [Layout and routes](layout.md).

## Build a playable blockout

Derive terrain and walkable surfaces from shared data. Add a character at game scale. Provide both an overview and the gameplay camera. Deliver a scene that launches and test the outbound route, return path, boundaries, and occlusion. When extending the town, keep approved landmarks fixed and limit changes to affected blocks.

Use Node.js 18+ in the Skill directory. Start with a copy of [the sample map](../../examples/terraces) and use a fresh output folder. In metres, positions use `[x,z,y]` with height last. The first spot is the spawn. A final `[x,z,y,false]` marks a segment that should be blocked.

```sh
node scripts/check-world.mjs examples/terraces/world.json
node scripts/blockout.mjs examples/terraces/world.json ../demo-port
node scripts/blockout.mjs examples/grove/world.json ../demo-forest
```

Open `index.html` offline to walk with WASD. Space toggles the overview. The GLB contains geometry and materials. Import `project.godot` in Godot 4.8 Forward+ for the playable preview. Press 1–7 for neutral daylight, snowy dusk, woodland, coast, overcast, lantern night or cavern. Cavern sets direct sunlight to zero. Place local lights where the player needs to read the route. F toggles depth of field. B switches to a sharp overview. When integrating [the light script](../../templates/godot/hd2d_light.gd), call `attach` once, then pass the whole party’s foot positions to `focus` after the camera moves. Keep the original camera framing.

## Model, then texture

1. Save the approved blockout and walk data. List which pieces to build, combine, or reuse. Start detailed modeling with neutral materials. Include a character, ground, buildings, and local lights. If the user wants the finished scene now, continue through materials, lighting and in-engine review in the same pass.
2. Judge the silhouettes, massing, construction, and clearance. Save matching views of the clay model and final scene. Keep editable sources, including any original `.blend` files. Distinguish hand-built, reused, and procedural elements. Keep early geometry tests as comparisons.
3. In Blender, align footprints and elevations to the blockout. Preserve `world.json`, routes, and collision. Check bounds and scale before placing a replacement. Retain the GLB and export settings, then reimport and verify axes, scale and clearance in the target engine.
4. Follow [Models and clearance](clearance.md) to inspect landmarks, façades, street levels, and representative player views. Test the game’s movement rules and separately check the visible geometry for ground support and headroom.
5. Follow [Materials](materials.md) for texture work. Reuse approved textures where possible. From the installed Skill directory, run the relevant check with your own filenames.

```sh
node scripts/check-modeling.mjs accepted/world.json current/world.json current/model.glb
node scripts/check-stage.mjs accepted/world.json current/world.json current/town.glb
```

The first command checks an untextured detailed model. The second checks a textured GLB, including UVs and embedded base color images. Both compare the walk data. Walk the route in the engine as well.

For static GLBs, run `node scripts/audit-art.mjs current.glb accepted/blockout.glb`. Check the listed nodes for unchanged geometry, duplicate parts and collapsed texture coordinates. Shared beams and unmodified terrain are expected in many projects. Compare the actual camera view before deciding what to rebuild.

## Bring the party into the scene

Reuse existing sprite sheets and animation frames in Godot. Verify grid size, directions, frame ranges, and transparent margins before wiring up `AnimatedSprite3D` or an equivalent. Use nearest filtering and the intended billboard orientation. Verify foot placement, eight-way facing, and idle, walk, and run transitions separately from the environment.

Use [Camera, seasons and party](exploration.md) for vegetation, lighting, depth of field, party occlusion, sound, and integration. Match the actual gameplay camera. Check foreground obstructions, overlapping paths, turns, and the last party member. Run across different surfaces, listen to the mix, and test exits and the return route. For straight wall tops, riverbanks, and platform corners, use the [edge checks](clearance.md) on every exposed level.

## Hand off the work

Deliver reusable models and materials, map coordinates, collision and route data. Record what each engine actually loaded and what you tested in play. Keep the blockout, geometry comparisons, editable detailed model, and in-game verification distinct. Put project-specific decisions in `handoff.md`. Keep reusable, tested practices in the Skill.
