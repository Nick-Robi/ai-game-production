from functools import lru_cache
from math import cos, pi, sin, tau
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path.cwd()
ZERO = (0., 0., 0.)
GOLD, BRASS, SHELL, INK = "e8b461", "ac6b30", "ffedbe", "14232a"
CORAL, SLATE, LAMP = "ee4a21", "344149", "ff6f30"
TEXTURES = {"weave", "wood", "enamel", "cover", "brand", "scale", "chart", "screen", "slope"}
CHART = (1.65, .94, .61, 4., 44.)


def linear(hexcode):
    return tuple(x/12.92 if x <= .04045 else ((x+.055)/1.055)**2.4 for x in
                 (n/255 for n in bytes.fromhex(hexcode)))


@lru_cache(None)
def paint(key):
    mat = bpy.data.materials.new(key)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    ports = next(n for n in nodes if n.type == "BSDF_PRINCIPLED").inputs
    color = linear(key) if key not in TEXTURES else (.56, .56, .56)
    mat.diffuse_color = (*color,1.)
    ports["Base Color"].default_value = (*color,1.)
    ports["Roughness"].default_value = {GOLD:.29, BRASS:.36, SLATE:.32, INK:.45}.get(key,.54)
    ports["Metallic"].default_value = {GOLD:.83, BRASS:.76, SLATE:.69, INK:.12}.get(key,0.)
    if key == LAMP:
        ports["Emission Color"].default_value = (1.,.12,.008,1.)
        ports["Emission Strength"].default_value = 2.5

    def tex(suffix=""):
        name = key+suffix+".png"
        image = bpy.data.images.load(str(HERE/name))
        image.colorspace_settings.name = "Non-Color" if suffix else "sRGB"
        image.pack()
        image.filepath = "//"+name
        node = nodes.new("ShaderNodeTexImage")
        node.image = image
        node.interpolation = "Closest" if key in ("chart", "screen") else "Linear"
        node.extension = "EXTEND" if key in ("brand","scale","chart","cover") else "REPEAT"
        return node.outputs["Color"]

    if key == "slope":
        tangent = nodes.new("ShaderNodeNormalMap")
        links.new(tex("-normal"),tangent.inputs["Color"])
        links.new(tangent.outputs["Normal"],ports["Normal"])
    elif key in TEXTURES:
        base = tex()
        links.new(base, ports["Base Color"])
        if key == "screen":
            links.new(base.node.outputs["Alpha"], ports["Alpha"])
        if key in ("scale","chart"):
            links.new(base, ports["Emission Color"])
            ports["Emission Strength"].default_value = 1. if key == "chart" else .5
        if key in ("enamel","wood","weave"):
            split = nodes.new("ShaderNodeSeparateColor")
            links.new(tex("-orm"),split.inputs["Color"])
            links.new(split.outputs["Green"], ports["Roughness"])
            links.new(split.outputs["Blue"], ports["Metallic"])
            tangent = nodes.new("ShaderNodeNormalMap")
            tangent.inputs["Strength"].default_value = .68
            links.new(tex("-normal"),tangent.inputs["Color"])
            links.new(tangent.outputs["Normal"],ports["Normal"])
    return mat


def put(name, pos, data, rotation=ZERO):
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location, obj.rotation_euler = pos, rotation
    return obj


def shape(key, pos, points, faces, rotation=ZERO, smooth=False, repeat=(1,1)):
    data = bpy.data.meshes.new(key)
    data.from_pydata(points, [], faces)
    data.update()
    data.materials.append(paint(key))
    if smooth:
        for face in data.polygons:
            face.use_smooth = len(face.vertices) == 4
    if key in TEXTURES:
        uvs = data.uv_layers.new(name="UVMap").data
        spans = [(min(axis),max(axis)) for axis in zip(*points)]
        for face in data.polygons:
            axis = max(range(3),key=lambda i:abs(face.normal[i]))
            pair = [(1,2),(0,2),(0,1)][axis]
            for link in face.loop_indices:
                point = points[data.loops[link].vertex_index]
                uvs[link].uv = [r*(point[i]-spans[i][0])/max(spans[i][1]-spans[i][0],1e-6)
                                for i, r in zip(pair,repeat)]
    return put(key, pos, data, rotation)


def panel(key, pos, dims, radius=.035, bevel=.012, rotation=ZERO, circle=0, teeth=0, repeat=(1,1)):
    w, d, h = (n/2 for n in dims)
    r = min(radius,w,h)
    b = min(bevel,r*.9,d*.9)
    profile = []
    for side in (-1,1):
        for i in range(5):
            t = (i if side < 0 else 4-i)*pi/8
            profile.append((side*(d-b+b*cos(t)),b*(1-sin(t))))
    points = []
    for y, inset in profile:
        if circle:
            for i in range(circle):
                a = tau*i/circle
                rim = w-inset-(teeth if i%2 else 0.)
                points.append((rim*cos(a),y,rim*sin(a)))
        else:
            for j in range(4):
                x,z = (w-r)*(1 if j in (0,3) else -1), (h-r)*(1 if j < 2 else -1)
                for i in range(8):
                    a = j*pi/2+i*pi/14
                    points.append((x+(r-inset)*cos(a),y,z+(r-inset)*sin(a)))
    n = len(points)//len(profile)
    faces = [tuple(range(n)),tuple(reversed(range(len(points)-n,len(points))))]
    for start in range(0,len(points)-n,n):
        for i in range(n):
            a,k = start+i,start+(i+1)%n
            faces.append((a,a+n,k+n,k))
    return shape(key,pos,points,faces,rotation,not teeth,repeat)


def disc(key, pos, r, depth, teeth=0, rotation=ZERO):
    return panel(key,pos,(2*r,depth,2*r),r,min(depth*.21,r*.15,.04),rotation,128 if teeth else 64,teeth)


def bar(key, start, end, radius):
    a,b = Vector(start),Vector(end)
    direction = b-a
    return panel(key,(a+b)*.5,(radius*2,direction.length,radius*2),radius,.009,
                 direction.to_track_quat("Y","Z").to_euler(),24)


def dial(x,z,r):
    for key, y, scale, d, teeth in ((INK,-1.201,1.05,.105,0),(GOLD,-1.267,.97,.063,0),
                                   (SLATE,-1.4,.829,.235,.023),(BRASS,-1.539,.793,.056,0),
                                   (GOLD,-1.577,.73,.054,0),(SHELL,-1.61,.617,.031,0)):
        disc(key,(x,y,z),r*scale,d,teeth)
    a = .71
    bar(INK,(x+r*.24*sin(a),-1.631,z+r*.24*cos(a)),(x+r*.59*sin(a),-1.631,z+r*.59*cos(a)),.024)
    if r > .4:
        for i in range(27):
            a = (i-13)*.169
            p = lambda length:(x+sin(a)*length,-1.143,z+cos(a)*length)
            bar(GOLD,p(r*1.118),p(r*1.118+(.097 if i%3 == 1 else .043)),.014)


def cabinet():
    panel("wood",(0,0,2.221),(6.62,1.99,3.88),.43,.095,repeat=(1.4,1))
    panel(INK,(0,-.954,2.221),(6.53,.13,3.81),.39,.03)
    panel(GOLD,(0,-1.024,2.221),(6.46,.094,3.738),.36,.028)
    panel("enamel",(0,-1.069,2.221),(6.36,.14,3.636),.33,.052)
    for key,y,w,h,r in [(BRASS,-1.143,3.32,3.166,.238),(SHELL,-1.18,3.263,3.109,.209),
                        (INK,-1.211,3.151,2.994,.176),("weave",-1.247,3.063,2.911,.151)]:
        panel(key,(-1.345,y,2.221),(w,.079,h),r,.022)
    panel(GOLD,(-1.345,-1.312,2.23),(1.718,.107,.522),.053,.028)
    panel("brand",(-1.345,-1.374,2.23),(1.637,.034,.452),.025,.008)
    panel(BRASS,(1.687,-1.176,3.244),(2.414,.157,.945),.14,.032)
    panel(INK,(1.687,-1.26,3.244),(2.327,.103,.86),.125,.027)
    panel("scale",(1.687,-1.324,3.244),(2.232,.048,.72),.07,.013)
    needle = panel(CORAL,(1.38,-1.372,3.244),(.032,.038,.647),.009,.006)
    for f,x in ((1,1.42),(24,2.33)):
        needle.location.x=x
        needle.keyframe_insert("location", index=0,frame=f)
    for i in range(7):
        key = CORAL if i == 0 else SHELL if i < 5 else SLATE
        panel(INK,(.7+i*.33,-1.169,2.435),(.311,.106,.343),.043,.02)
        panel(key,(.7+i*.33,-1.28,2.435),(.25,.254,.245),.025,.018)
    dial(1.289,1.442,.545)
    dial(2.482,1.447,.285)
    disc(INK,(2.482,-1.19,.933),.103,.117)
    disc(LAMP,(2.482,-1.272,.933),.064,.072)
    for x in (-2.646,2.646):
        for y in (-.58,.58):
            panel(INK,(x,y,.164),(.574,.587,.326),.096,.047)
        for key,r,depth,extra in ((BRASS,.302,.1,0.),(GOLD,.214,.084,.084),(SLATE,.096,.077,.147)):
            disc(key,(x/abs(x)*(3.323+extra),-.126,3.503),r,depth,rotation=(0,0,pi/2))
        bar(GOLD,(x,-.1,4.13),(x,-.1,4.918),.081)
        panel(BRASS,(x,-.1,4.192),(.382,.55,.128),.049,.035)
    panel(GOLD,(0,-.1,4.946),(5.47,.267,.205),.099,.035)
    panel("wood",(0,-.1,4.962),(4.5,.385,.344),.129,.053)
    for i in range(7):
        y = -.51+i*.161
        panel(INK,(1.362,y,4.168),(1.647,.067,.027),.013,.008)
    for i in range(8):
        y = -.56+i*.147
        bar(INK,(3.31,y,1.44),(3.31,y,2.87),.022)


def studio():
    panel("wood",(0,0,-.154),(32,20,.29),.06,.016,repeat=(3.8,3))
    panel("315159",(0,5,4.7),(44,.12,18))
    panel("cover",(-6.085,2.11,2.248),(4.59,.161,4.59),.028,.013,(-.233,0,.245))
    for key,r,z in ((INK,1.616,.037), (SLATE,1.54,.065), (INK,1.454,.075),
                    (SLATE,1.331,.084),(INK,1.257,.09),(CORAL,.58,.101),(SHELL,.18,.113),(INK,.084,.128)):
        disc(key,(4.24,-1.955,z),r,.025,rotation=(pi/2,0,0))
    for i in range(8):
        bar("c77638",(-7+i*.44,4.76,.01),(-7+i*.44,4.76,8),.066)


def camera(name,pos,aim,focal=47):
    cam = bpy.data.cameras.new(name)
    cam.lens,cam.sensor_width = focal,36
    cam.clip_start,cam.clip_end = .1,150
    return put(name,pos,cam,(Vector(aim)-Vector(pos)).to_track_quat("-Z","Y").to_euler())


def source(name,kind,pos,power,color=(1,1,1),target=(0,0,1.7)):
    light = bpy.data.lights.new(name,kind)
    light.energy,light.color = power,color
    if kind == "AREA":
        light.shape,light.size,light.size_y = "RECTANGLE",3.5,1.72
    if kind == "SUN":
        light.angle = .003
    return put(name,pos,light,(Vector(pos)-Vector(target)).to_track_quat("Z","Y").to_euler())


def setup(name, ambient):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    paint.cache_clear()
    scene = bpy.context.scene
    scene.name = name
    scene.render.resolution_x,scene.render.resolution_y = 1200,750
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.render.film_transparent = True
    scene.world = bpy.data.worlds.new("Sky")
    bg = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (*ambient,1)
    bg.inputs["Strength"].default_value = 1.
    return scene


def save(name):
    scene = bpy.context.scene
    scene.frame_set(1)
    file = HERE/(name+".blend")
    if file.exists():
        raise FileExistsError(name)
    assert bpy.ops.wm.save_as_mainfile(filepath=str(file), compress=True) == {"FINISHED"}


def instruments():
    scene = setup("Tabletop",(.163,.203,.241))
    cabinet()
    studio()
    scene.camera = camera("Receiver",(7.38,-15.86,7.42),(-.45,0,2.27),51)
    camera("Tuner",(4.39,-6.091,3.82),(1.634,-1.248,2.28),47)
    camera("Sleeve",(-9.45,-10.9,6.53),(-1.324,0,2.21),49)
    source("Window","SUN",(-5.1,-5.7,8.4),2.08,(1.,.822,.669))
    source("Strip","AREA",(-3.1,-3.2,7.7),187.,(1.,.817,.654))
    light = source("Rim","POINT",(3.2,-2.4,4.942),63.,(.543,.782,1.))
    light.data.shadow_soft_size = .02
    for frame, pos in ((1,(3.2,-2.4,4.942)),(24,(1.15,-3.68,2.32))):
        light.location = pos
        light.keyframe_insert("location",frame=frame)
    save("receiver")


def chart():
    w,h,t,d,f = CHART
    scene = setup("Targets",ZERO)
    points = [(-w,0,-h),(w,0,-h),(w,0,h),(-w,0,h)]
    shape("chart",ZERO,points,[(0,1,2,3)],(0,0,t))
    scene.camera = camera("Target",(0,-d,0),ZERO,f)
    save("chart")


def exposure():
    scene = setup("Light meter",(.15,.12,.09))
    shape("95795e",ZERO,[(-1,0,-1),(1,0,-1),(1,0,1),(-1,0,1)],[(0,1,2,3)])
    scene.camera = camera("Sensor",(0,-3,0),ZERO,44)
    for index,(kind,power) in enumerate((("SUN",2.6), ("AREA",48.), ("POINT",96.), ("SPOT",165.)),2):
        pos = (3,-4,0) if kind == "SUN" else (0,-3,0)
        lamp = source("Test "+kind, kind, pos, 0., (1.,.8,.6), ZERO)
        for frame in range(1,6):
            lamp.data.energy = power if frame == index else 0.
            lamp.data.keyframe_insert("energy",frame=frame)
    save("meter")


def perforations():
    scene = setup("Screen",(.06,.06,.06))
    def plane(key, pos, x, z):
        shape(key,pos,[(-x,0,-z),(x,0,-z),(x,0,z),(-x,0,z)],[(0,1,2,3)])
    plane("437675",ZERO,1.915,.9)
    plane("screen",(-.9,-1,0),.72,.72)
    scene.camera = camera("Shadow",(0,-4,0),ZERO)
    scene.camera.data.type, scene.camera.data.ortho_scale = "ORTHO",4.
    source("Key","SUN",(-1.8,-1,0),5.,target=ZERO)
    save("screen")


def direction():
    scene = setup("Direction",ZERO)
    shape("slope",ZERO,[(-1,0,-1),(1,0,-1),(1,0,1),(-1,0,1)],[(0,1,2,3)])
    scene.camera = camera("Eye",(0,-4,0),ZERO)
    scene.camera.data.type, scene.camera.data.ortho_scale = "ORTHO",2.5
    source("Key","SUN",(0,-4,3),2.6,target=ZERO)
    save("slope")


if __name__ == "__main__":
    instruments()
    chart()
    exposure()
    perforations()
    direction()
