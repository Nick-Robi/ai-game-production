# Lighting and depth of field

[Skill](../../SKILL.md) · [Workflow](guide.md) · [简体中文](../lighting.md) · **English**

Run the generated project in Godot 4.8 Forward+. Keep the gameplay camera fixed. Use F to compare depth of field and B to switch to a sharp overview.

| Key | Preset | What to check |
| --- | --- | --- |
| 1 | neutral | Default daylight. Check actual material colors first. |
| 2 | snow | Cool dusk. Keep warm window detail visible. |
| 3 | forest | Green shade and warm sunlight. Check the trail under the canopy. |
| 4 | coast | Clear daylight. Watch pale walls for clipped highlights. |
| 5 | overcast | Weaker direct light. Keep junctions and contact shadows legible. |
| 6 | lantern | Violet ambient light. Vary bright shops and dark rooms. |
| 7 | cavern | No direct sun. Place local lights at turns, steps and hazards. |

Pick a starting point by direct light, reflected light and the position of local sources. A rainy port may use overcast. A clear snowfield can start with neutral. A torchlit cave needs actual lamps. Add terrain, weather and foliage separately.

## Use your own camera

Copy [hd2d_light.gd](../../templates/godot/hd2d_light.gd) into a project copy. Substitute your Camera3D, DirectionalLight3D, OmniLight3D nodes and character references. Call attach once. It assigns a new camera environment and attributes and changes the supplied lights. Preserve existing post-processing settings before integrating.

```gdscript
var rig = preload("res://hd2d_light.gd").new()

func _ready():
    rig.attach($Camera3D, $Sun, [$Lamp])
    rig.set_look("forest")
    rig.blur = 0.075

func _process(delta):
    rig.focus([$Hero.global_position, $Follower.global_position], 1.8, false, delta)
```

Call focus after the camera follows the party. Supply world-space foot positions with the leader first, character height, overview status and elapsed time. Use one position for solo play and zero elapsed time after a warp. The focus range expands immediately and contracts smoothly. Set depth_enabled independently of the chosen look. Compatibility rendering disables depth of field.

For a custom look, copy a LOOKS entry and adjust ambient color and energy, sun color and energy, fog color, lamp color, lamp multiplier and fog density in order. Select the new name with set_look. The number keys select the seven built-ins. Recheck highlights and party focus in [the actual game](review.md).
