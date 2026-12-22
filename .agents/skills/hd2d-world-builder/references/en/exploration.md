# Gameplay camera, seasons and party

[Skill](../../SKILL.md) · [Workflow](guide.md) · [简体中文](../exploration.md) · **English**

## Capture a repeatable view

1. Read the camera from the running level. Record the aspect ratio, projection, field of view or orthographic size, pitch, yaw, distance, target offset, follow speed, and depth of field. Scripts may override editor settings at entrances, on high ground, or under bridges. Identify the default view and save an overview separately.
2. Fix the character’s foot position and facing. After a teleport, reset the camera target, party formation, and weather emitters together. Let the scene settle. Use the same aspect ratio and camera transform for both captures. Line up lamps and windows before comparing them. Keep the originals.
3. Start where the foreground, a landmark, the distant landscape, and the entire party fit in the frame. Also save a spot with heavy occlusion for stress testing. After a camera change, revisit the opening and every spawn point.

## Match vegetation to the location

Sample the scene’s ground highlights, shadows, snow on roofs or rocks, dark foliage, and local lamp colors. Consider climate, elevation, prevailing wind, and human activity. Check existing assets, then use the chosen image tool or import art manually. A brief for an artist or image tool might read like this.

> Match the palette, lighting, pixel scale, and viewing angle of the reference. Draw separate sprites of [objects] for [location and season]. Vary silhouettes and branch directions. Match snow or other surface cover to [roof or ground], leaving room for highlights. Show each complete object with a clear base, transparent background, and padding between cells. Omit long baked shadows, text, and ground platforms.

In a snowy town, distribute windswept pines, heavily laden firs, bare trees, saplings, winter berries, firewood, and snowy rocks according to exposure and nearby homes. Check which branches catch the snow, how much foliage shows, and whether roots meet the ground. Vary the crowns of neighboring trees. Use mirroring, scale, and brightness for smaller variations. Save the seed and coordinates. Hand-place trees at bridges, signs, and windows.

- Keep houses, bridges, and structures with obvious parallax in 3D. For a fixed exploration camera, nearby trees and props can use transparent billboards that turn around the vertical axis. Give distant mountains a simple 3D silhouette. Check side and overhead views if the player can rotate freely or get close.
- Inspect atlas padding and visible pixel bounds. Remove halos and color bleed before assigning world height, the anchor at ground level, and pixel density. Use nearest filtering for characters. For foliage that shimmers at a distance, try mipmaps that preserve alpha test coverage. Check tips, cut edges and flicker while moving.
- For separate billboards, include the atlas, coordinates, orientation, and material settings. A scene GLB generally contains the exported meshes. Rebuild billboards, lights, and weather in the target engine as needed.

## Light the party and the snow together

Check silhouettes under neutral light. Add ambient color, a shadow-casting key light, local lights, and fog in stages. Adjust bloom and depth of field last. Keep blue-gray patches in shadowed snow and distinct brightness levels for snow, frames, and flame. Adjust the lamp’s emissive core, light on the path, and glow in the air separately.

For shaded pixel art, tint the sprite lightly with ambient and nearby lights and add a contact shadow beneath the feet. Check how trees and props receive and cast light so painted shadows don’t get doubled.

Frame a view with foreground eaves or a trunk. Include the last party member and feet on slopes in the focus range. Use the nearest and farthest members in camera space, with room for heads and feet. Smooth changes in fog and foreground shading during motion. If depth of field smears an occlusion outline, try a longer near transition. Test the outward walk, return, and stop for flicker or camera jumps.

## Move the party through occlusion

- Sample each follower’s position by distance along the leader’s actual 3D path. Use the local path direction and camera yaw for facing. Keep height even when the bridge deck and street share ground coordinates. On teleport, clear the old trail and rebuild the formation on reachable ground at the correct level. Check support and clearance on both sides before turning back.
- For an outline, keep the building and deck visible. Compare each character pixel’s depth to scene depth. Trace only hidden portions of the current animation frame’s alpha edge and leave the interior clear. Test fully visible, partly hidden, completely hidden, overlapping, and overview cases. Watch for transparent materials that skip depth writes.
- Test walking, running, sharp turns, teleporting, and taking manual control during automatic travel. Check that feet stay on the correct level, blocked routes stop movement, and both bridge routes work. Keep a few seconds of normal-speed footage. Record the platform, samples, failures and fixes. Fixed-step capture FPS does not measure real-time performance.

## Optional Godot outline

The [outline shader](../../templates/godot/occluded_silhouette.gdshader) was tested in Godot 4.8 Forward+ with centered, unscaled 64 × 64 frames and Y-axis billboarding. Give each actor its own `ShaderMaterial`. Add this function to the character script and pass the shader resource. For other frame sizes, update the shader’s pixel offset divisors and quad size. Verify depth reconstruction, units, and orientation for Compatibility, orthographic cameras, or other engines.

```gdscript
func attach_outline(actor: AnimatedSprite3D, outline: Shader) -> ShaderMaterial:
    var quad := QuadMesh.new()
    quad.size = Vector2.ONE * 64 * actor.pixel_size
    var rim := MeshInstance3D.new()
    rim.mesh = quad
    rim.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    var material := ShaderMaterial.new()
    material.shader = outline
    rim.material_override = material
    actor.add_child(rim)
    var sync_frame := func():
        var frames := actor.sprite_frames
        var frame := frames.get_frame_texture(actor.animation, actor.frame) as AtlasTexture
        if not frame:
            rim.visible = false
            return
        var size := frame.atlas.get_size()
        var uv := frame.region.position / size
        var span := frame.region.size / size
        material.set_shader_parameter("sprite_tex", frame.atlas)
        material.set_shader_parameter("region_uv", Vector4(uv.x, uv.y, span.x, span.y))
        rim.visible = true
    actor.frame_changed.connect(sync_frame)
    actor.animation_changed.connect(sync_frame)
    sync_frame.call()
    return material
```

Load and select a valid `AtlasTexture` animation first. Set the returned material’s `strength` to 0 in overview mode and restore it to 1 for exploration. For a standalone texture, bind the image directly and use the full region `(0, 0, 1, 1)`.

## Music, footsteps, and game integration

1. Use the game’s music manager. Check fade-in, loop points, gain, mute, and dialogue ducking. A standalone scene can play music itself if it has no manager. Try a one-time intro and blend the reverb tail into the loop. Check the encoded file and confirm that the previous track stops when changing levels.
2. Accumulate actual displacement over the walkable surface. Share progress between footfall sounds and left/right animation contacts. Avoid stray steps while stopped, pushing against walls, reforming, returning from battle, or teleporting. Track every member separately. Choose sounds using the surface at their feet, including its height. Test both levels of a crossing.
3. Prepare several short sounds per material, avoid immediate repeats, and tune stride, volume, and pitch for walking and running. Start with the leader, then add quieter followers one by one. Record the full group crossing from the loudest surface to a quiet one and stopping. Check the melody, footfall timing, and whether movement continues during dialogue.
4. Back up scene entry points and music before replacing a level. Rehearse in a copy. Keep location IDs and interaction keys. Verify spawn points, return positions, facing, and trigger radii. Test immediate re-entry, running through an exit, walking back, and restoring formation after battle. Walk from the entrance to the goal so a railing at spawn can’t escape detection.
5. After an automated run, stop movement and audio. Give the audio thread time to release playback instances before quitting. Record forced exits and normal window closes separately.
