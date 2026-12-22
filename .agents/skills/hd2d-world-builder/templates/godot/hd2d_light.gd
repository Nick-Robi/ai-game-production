extends RefCounted
## Godot 4.4+ Forward+. Use one instance per gameplay camera.
## Each row: ambient, ambient energy, sun, sun energy, haze, lamp, lamp multiplier, fog density.
const LOOKS = {
    "neutral": ["d4e0ee", .65, "fff3de", .82, "bed1df", "ffd7a2", .7, .42],
    "snow": ["93aada", .435, "becffb", .345, "849cc7", "ffc580", 1.46, .86],
    "forest": ["a5c8bd", .49, "ffe3a2", .79, "92afa1", "ffb66d", .96, .71],
    "coast": ["bde2ff", .72, "fff1ce", 1.08, "a6dcec", "ffe0ad", .26, .38],
    "overcast": ["c3ced1", .67, "dbe2df", .29, "9eaeb2", "ffc189", .94, .68],
    "lantern": ["8684af", .32, "a2acd9", .19, "534f74", "ffb361", 1.66, .72],
    "cavern": ["96afa9", .29, "a8bab9", 0., "344546", "ffb875", 1.78, .58]
}
var camera: Camera3D
var sun: DirectionalLight3D
var lamps: Array = []
var powers: Array[float] = []
var env: Environment
var lens: CameraAttributesPractical
var depth_enabled := true
var blur := .105
var margin := 2.35
var transition := Vector2(3.2,6.2)
var focus_range := Vector2.ZERO
var look := "neutral"

func attach(view: Camera3D, key: DirectionalLight3D, local_lights: Array = []) -> void:
    camera = view
    sun = key
    lamps = local_lights.duplicate()
    powers.clear()
    for lamp in lamps:
        powers.append(lamp.light_energy)
    # Private resources so a shared Environment is never edited in place.
    env = Environment.new()
    lens = CameraAttributesPractical.new()
    camera.environment = env
    camera.attributes = lens
    env.background_mode = Environment.BG_COLOR
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.tonemap_mode = Environment.TONE_MAPPER_ACES
    env.tonemap_exposure = .76
    env.glow_enabled = true
    env.glow_intensity = .32
    env.glow_bloom = .012
    env.glow_hdr_threshold = 1.14
    env.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE
    env.fog_enabled = true
    env.fog_mode = Environment.FOG_MODE_DEPTH
    if RenderingServer.get_current_rendering_method() == "forward_plus":
        env.ssao_enabled = true
        env.ssao_radius = .87
        env.ssao_intensity = 1.75
        env.ssao_light_affect = .34
    sun.shadow_enabled = true
    sun.shadow_blur = 2.
    sun.shadow_bias = .029
    sun.shadow_normal_bias = 1.12
    focus_range = Vector2.ZERO
    set_look(look)

func set_look(preset: String) -> void:
    if not LOOKS.has(preset):
        push_warning("Unknown look: " + preset)
        return
    look = preset
    if env == null: return
    var p: Array = LOOKS[preset]
    env.ambient_light_color = Color(p[0])
    env.ambient_light_energy = p[1]
    sun.light_color = Color(p[2])
    sun.light_energy = p[3]
    env.background_color = Color(p[4])
    env.fog_light_color = Color(p[4])
    env.fog_density = p[7]
    for i in lamps.size():
        lamps[i].light_color = Color(p[5])
        lamps[i].light_energy = powers[i] * p[6]

## Call after the camera follows the party. Feet are global positions.
## The view and lens can change without moving the camera or changing the palette.
func focus(feet: Array, height := 1.8, overview := false, delta := 0.0) -> void:
    var active := depth_enabled and not overview and not feet.is_empty() and blur > 0.0
    if RenderingServer.get_current_rendering_method() == "gl_compatibility": active = false
    lens.dof_blur_far_enabled = active
    lens.dof_blur_near_enabled = active
    if feet.is_empty(): return
    var eye := camera.global_position
    var axis := camera.global_basis.z
    var center: float = axis.dot(eye - feet[0] - Vector3.UP * height * .75)
    env.fog_depth_begin = maxf(.1,center * (.78 if overview else .954))
    env.fog_depth_end = maxf(env.fog_depth_begin+1.,center + (maxf(90.,center) if overview else 23.))
    env.fog_depth_curve = 1.4
    sun.directional_shadow_max_distance = maxf(24., center+41.)
    if not active:
        focus_range = Vector2.ZERO
        return
    var lo := center-margin
    var hi := center+margin
    for foot in feet:
        var a: float = axis.dot(eye-foot)
        var b: float = axis.dot(eye-foot-Vector3.UP*height)
        lo = minf(lo, minf(a,b)-.25)
        hi = maxf(hi, maxf(a,b)+.25)
    if delta>0. and focus_range.y>0.:
        # Widen immediately so no party member blurs. Narrow gradually.
        var weight := 1.-exp(-6.*delta)
        lo = minf(lo,lerpf(focus_range.x,lo,weight))
        hi = maxf(hi,lerpf(focus_range.y,hi,weight))
    focus_range = Vector2(maxf(.05,lo),maxf(.1,hi))
    lens.dof_blur_near_distance = focus_range.x
    lens.dof_blur_far_distance = focus_range.y
    lens.dof_blur_near_transition = transition.x
    lens.dof_blur_far_transition = transition.y
    lens.dof_blur_amount = clampf(blur,0.,1.)
