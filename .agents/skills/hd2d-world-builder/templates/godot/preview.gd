extends Node3D
const LightRig = preload("res://hd2d_light.gd")
var rig = LightRig.new()
var world: Dictionary
var actor: Node3D
var cam: Camera3D
var sun: DirectionalLight3D
var label: Label
var point: Vector3
var center: Vector3
var extent := 12.
var overview := false
var location := 0
var body_height := 1.8
var radius := .32
var max_step := .35
var preset := "neutral"
var rim: Array[Vector2] = []
var geometry: Node3D
var hidden_parts: Array[MeshInstance3D] = []

func _ready():
    world = JSON.parse_string(FileAccess.get_file_as_string("res://walk-data.json"))
    body_height = world.player.height
    radius = world.player.radius
    max_step = world.player.step
    for i in 8: rim.append(Vector2.RIGHT.rotated(i*PI/4.) * radius)
    geometry = load("res://blockout.glb").instantiate()
    add_child(geometry)
    var low := Vector3(INF,INF,INF)
    var high := -low
    for f in world.floors:
        low = low.min(Vector3(f.x,minf(f.y,f.end),f.z))
        high = high.max(Vector3(f.X,maxf(f.y,f.end),f.Z))
    for b in world.solids: high.y = maxf(high.y,b.top)
    center = (low+high)*.5
    var size := high-low
    extent = maxf(maxf(size.x,size.z),maxf(size.y,8.))
    cam = Camera3D.new()
    add_child(cam)
    cam.current = true
    cam.fov = 24.5
    cam.far = maxf(465.,extent*24.)
    sun = DirectionalLight3D.new()
    add_child(sun)
    sun.rotation_degrees = Vector3(-43.,-38.,0.)
    var lamps := []
    for item in world.lights:
        var light := OmniLight3D.new()
        light.position = Vector3(item.x,item.y,item.z)
        light.light_energy = .95
        light.omni_range = 5.3
        light.omni_attenuation = 1.15
        lamps.append(light)
        add_child(light)
    rig.attach(cam,sun,lamps)
    actor = Node3D.new()
    add_child(actor)
    var marker := MeshInstance3D.new()
    var capsule := CapsuleMesh.new()
    capsule.radius = minf(radius,body_height*.48)
    capsule.height = body_height
    marker.mesh = capsule
    marker.position.y = body_height*.5
    var mat := StandardMaterial3D.new()
    mat.albedo_color = Color("fb6732")
    mat.emission_enabled = true
    mat.emission = Color("802000")
    marker.material_override = mat
    actor.add_child(marker)
    var hud := CanvasLayer.new()
    add_child(hud)
    label = Label.new()
    hud.add_child(label)
    label.position = Vector2(25,18)
    label.add_theme_color_override("font_outline_color",Color("132939"))
    label.add_theme_constant_override("outline_size",6)
    label.add_theme_font_size_override("font_size",19)
    warp(0)

func inside(f: Dictionary,x: float,z: float) -> bool:
    return x>=f.x-.00001 and x<=f.X+.00001 and z>=f.z-.00001 and z<=f.Z+.00001

func level(f: Dictionary,x: float,z: float) -> float:
    if f.axis=="x": return lerpf(f.y,f.end,(x-f.x)/(f.X-f.x))
    if f.axis=="z": return lerpf(f.y,f.end,(z-f.z)/(f.Z-f.z))
    return f.y

func ground(x: float,z: float,h: float) -> float:
    var best := max_step+.00001
    var y := INF
    for f in world.floors:
        if not inside(f,x,z): continue
        var value := level(f,x,z)
        var diff := absf(value-h)
        if diff<best or (f.axis!="" and diff<=max_step):
            best = diff
            y = value
    if is_inf(y): return INF
    for b in world.solids:
        if not inside(b,x,z): continue
        var top: float = level(b.slope,x,z)-.29 if b.get("slope") else b.top
        if y<top-.00001 and y+body_height>b.y+.00001: return INF
    for f in world.floors:
        if inside(f,x,z):
            var cap := level(f,x,z)
            if cap>y+max_step and cap-f.thickness<y+body_height-.00001: return INF
    return y

func walk(d: Vector2):
    for v in [Vector2(d.x,0),Vector2(0,d.y)]:
        if v==Vector2.ZERO: continue
        var q: Vector2 = Vector2(point.x,point.z)+v
        var y := ground(q.x,q.y,point.y)
        if is_inf(y): continue
        var valid := true
        for r in rim:
            if is_inf(ground(q.x+r.x,q.y+r.y,y)):
                valid = false
                break
        if valid: point = Vector3(q.x,y,q.y)

func warp(i: int):
    location = i%world.spots.size()
    var s: Array = world.spots[location]
    point = Vector3(s[1],s[3],s[2])
    overview = false
    refresh(0.)

func _unhandled_key_input(event):
    if not event.pressed or event.echo: return
    if event.keycode>=KEY_1 and event.keycode<=KEY_7:
        preset = ["neutral","snow","forest","coast","overcast","lantern","cavern"][event.keycode-KEY_1]
        rig.set_look(preset)
    match event.keycode:
        KEY_F: rig.depth_enabled = not rig.depth_enabled
        KEY_B: overview = not overview
        KEY_R: warp(0)
        KEY_N: warp(location+1)
        KEY_H: label.visible = not label.visible
    refresh(0.)

func _physics_process(delta):
    var d := Input.get_vector("ui_left","ui_right","ui_up","ui_down")
    d += Vector2(int(Input.is_key_pressed(KEY_D))-int(Input.is_key_pressed(KEY_A)),int(Input.is_key_pressed(KEY_S))-int(Input.is_key_pressed(KEY_W)))
    if d.length_squared()>.001:
        overview = false
        var distance: float = delta*(7.4 if Input.is_key_pressed(KEY_SHIFT) else 4.5)
        var n := ceili(distance/minf(.055,radius*.5))
        for i in n: walk(d.normalized()*distance/n)
    refresh(delta)

func refresh(delta: float):
    actor.position = point
    var aspect := get_viewport().get_visible_rect().size.aspect()
    var dist := extent*3.05/minf(aspect,1.) if overview else 26.5*body_height/1.8
    var pitch := deg_to_rad(46. if overview else 29.)
    var target := center if overview else point+Vector3.UP*body_height*.77
    cam.position = target+Vector3(0,sin(pitch),cos(pitch))*dist
    cam.look_at(target)
    rig.focus([point],body_height,overview,delta)
    # Temporary occlusion treatment is confined to this whitebox.
    for part in hidden_parts: part.transparency = 0.
    hidden_parts.clear()
    if not overview:
        var ray := point+Vector3.UP*body_height*.7
        for m in geometry.find_children("*","MeshInstance3D",true,false):
            var bounds: AABB = m.global_transform*m.get_aabb()
            if bounds.end.y>point.y+.1 and bounds.intersects_segment(ray,cam.position)!=null:
                m.transparency = .86
                hidden_parts.append(m)
    label.text = "%s    ·    %s    ·    %.1f m    ·    DOF %s\nWASD / ↑ ↓ ← →    Shift · Run    N · Next    R · Home    B · Overview    F · Focus    H · HUD\n1 Neutral    2 Snow    3 Forest    4 Coast    5 Overcast    6 Lantern    7 Cavern" % [world.name,preset,point.y,"on" if rig.lens.dof_blur_far_enabled else "off"]
