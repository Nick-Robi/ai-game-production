# Six prompts for a playable map

[Skill](../../SKILL.md) · [Workflow](guide.md) · [简体中文](../prompts.md) · **English**

Start at the stage you need. Replace the brackets and attach the latest approved files. Tell the assistant which parts are fixed and which image tools and budget it may use.

## 1. Compare routes

> Design a [place] where the player travels from [entrance] to [destination] and experiences [idea]. Keep [landmarks] fixed. If my route preference is unclear, ask once whether I want a direct path or more exploration. Show two or three layouts in the same style and camera view. Draw the routes, mark the first landmark players see and explain how the return trip differs. Wait for me to choose.

## 2. Turn the concept into a plan

> Keep [chosen plan]. Reuse existing art where possible. Draw each level from above, mark inferred areas and use door height to set scale. Write world.json and routes.json in metres. Record the footprints, connectors and heights at crossings. Test the trip out and back plus a path that should hit a real barrier.

See [concept prompts](concepts.md) and the [map format](blockout.md).

## 3. Walk the blockout

> Run check-world.mjs, then blockout.mjs in a new folder. Deliver offline HTML, a GLB and a Godot project. Show the overview and player camera. Identify any failed segment by position and floor, fix it and walk it again. Pause for my approval.

## 4. Build editable models

> Preserve the approved routes. Start with [representative area], then finish [full scope]. With textures off, inspect silhouettes, entrances, supporting structures and the reverse view. Share components where useful. Check clearance, retain editable sources and list unfinished areas.

## 5. Paint the surfaces

> Match [reference] and the character’s pixel scale. Separate repeating materials, whole doors and windows, and transparent props. Set UVs to real dimensions. Check seams, identical wear marks, window light and shimmer in motion. Rework only affected pieces.

See [modeling](modeling.md) and [pixel art](pixel-art.md).

## 6. Review in play

> Keep the gameplay camera fixed. Compare neutral lighting, the intended lighting and depth of field separately. Follow the party out and back. If the scene looks too smooth or repetitive, isolate the first stage where that happens. Fix it, recapture and deliver the source files, runnable build, test results and remaining gaps.

See [lighting](lighting.md) and [visual review](review.md).
