from functools import lru_cache
from math import cos, pi, sin, tau
from pathlib import Path

import bpy
from mathutils import Vector

BRASS, GOLD, LEMON, INK = "ad6128", "efb54b", "ffe39a", "101f32"
OCEAN, NIGHT, TILE, WALNUT = "12838c", "233654", "33506c", "772c29"
FIRE, EMERALD, DAWN = "ff9c25", "53ddbc", "ffcf69"
ZERO = (0., 0., 0.)


def radial(r, t, z=0.):
    return r*cos(t), r*sin(t), z


@lru_cache(None)
def paint(color):
    mat = bpy.data.materials.new(color)
    rgb = [((v/255+.055)/1.055)**2.4 if v > 10 else v/3294.6 for v in bytes.fromhex(color)]
    mat.diffuse_color = (*rgb, 1)
    ports = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED").inputs
    ports["Base Color"].default_value = mat.diffuse_color
    ports["Metallic"].default_value = .53 if color in (BRASS, GOLD, LEMON) else .05
    ports["Roughness"].default_value = .34
    if color in (DAWN, FIRE):
        ports["Emission Color"].default_value = (*rgb, 1)
        ports["Emission Strength"].default_value = 1.35
    return mat


def obj(name, pos, data=None, parent=None, rotation=ZERO):
    o = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(o)
    o.parent = parent
    o.location = pos
    o.rotation_euler = rotation
    return o


def mesh(name, color, points, faces, smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.materials.append(paint(color))
    data.update()
    if smooth:
        for face in data.polygons:
            face.use_smooth = True
    return data


@lru_cache(None)
def turned(color, profile, n, smooth):
    points = [radial(r, tau*i/n, z) for r, z in profile for i in range(n)]
    faces = []
    for ring in range(len(profile)):
        a = ring*n
        b = ((ring+1) % len(profile))*n
        for i in range(n):
            j = (i+1) % n
            faces.append((a+i, a+j, b+j, b+i))
    return mesh("Turned", color, points, faces, smooth)


def rim(color, pos, r, thickness, height, parent=None, rotation=ZERO, n=80):
    h, s = height/2, max(.0001, r-thickness)
    data = turned(color, ((r, -h), (r, h), (s, h), (s, -h)), n, False)
    return obj("Rim", pos, data, parent, rotation)


def hoop(color, pos, r, wire, parent=None, rotation=ZERO, n=72):
    profile = tuple((r+wire*cos(tau*i/8), wire*sin(tau*i/8)) for i in range(8))
    return obj("Hoop", pos, turned(color, profile, n, True), parent, rotation)


@lru_cache(None)
def sphere(color, sides):
    steps = sides//2
    points = [radial(sin(pi*i/steps), tau*j/sides, cos(pi*i/steps))
              for i in range(1, steps) for j in range(sides)]
    north = len(points)
    points.extend([(0., 0., 1.), (0., 0., -1.)])
    faces = []
    for i in range(sides):
        j = (i+1) % sides
        faces.extend([(north, i, j), (north+1, north-sides+j, north-sides+i)])
        for a in range(0, north-sides, sides):
            faces.append((a+i, a+sides+i, a+sides+j, a+j))
    return mesh("Sphere", color, points, faces, True)


def orb(color, pos, r, parent=None, n=24):
    o = obj("Orb", pos, sphere(color, n), parent)
    o.scale = (r,)*3
    return o


@lru_cache(None)
def block(color):
    points = [(x, y, z) for z in (-.5, .5) for x, y in ((-1,-1), (1,-1), (1,1), (-1,1))]
    faces = [(3, 2, 1, 0), (4, 5, 6, 7)]+[(i, (i+1)%4, (i+1)%4+4, i+4) for i in range(4)]
    return mesh("Block", color, points, faces)


def box(color, pos, size, t=0., parent=None):
    o = obj("Block", pos, block(color), parent, (0., 0., t))
    o.scale = size[0]*.5, size[1]*.5, size[2]
    return o


def bevel(o, width):
    edge = o.modifiers.new("Render fillet", "BEVEL")
    edge.width, edge.segments, edge.show_viewport = width, 3, False
    return o


def camera(name, pos, target, ortho=0):
    data = bpy.data.cameras.new(name)
    if ortho:
        data.type, data.ortho_scale = "ORTHO", ortho
    else:
        data.lens = 49
    cam = obj(name, pos, data)
    cam.rotation_euler = (Vector(target)-Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    data.clip_start = .15
    data.clip_end = 120.
    return cam


def lamp(name, pos, rgb, power, kind="SUN"):
    light = bpy.data.lights.new(name, kind)
    light.energy, light.color = power, rgb
    o = obj(name, pos, light)
    o.rotation_euler = Vector(pos).to_track_quat("Z", "Y").to_euler()


def spin(o, begin, finish):
    for f, t in ((1, begin), (25, (begin+finish)/2), (49, finish)):
        o.rotation_euler.z = t
        o.keyframe_insert("rotation_euler", index=2, frame=f)


def dial():
    for r, z, height, color in [(3.65,.16,.32,INK), (3.58,.34,.10,GOLD), (3.38,.53,.31,WALNUT),
                                (3.53,.73,.13,BRASS), (3.44,.82,.09,LEMON), (3.37,.88,.08,NIGHT)]:
        bevel(rim(color, (0,0,z), r, r, height, n=96), .022)
    for r in (3.28, 2.99, 2.53, 2.47, 2.17, 1.92, 1.36, .74):
        hoop(GOLD, (0,0,.925), r, .016)
    for j in range(96):
        t = j*tau/96
        box(GOLD if j%4 else LEMON, radial(3.15,t,.938), (.08 if j%4 else .21, .032,.028), t)
        if j%4 == 0:
            orb(BRASS, radial(3.396,t,.53), .067, n=10)
    for i, text in enumerate(("XII", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI")):
        a = pi/2-i*tau/12
        font = bpy.data.curves.new("Hour", "FONT")
        font.body, font.align_x, font.align_y = text, "CENTER", "CENTER"
        font.size, font.extrude = .31, .009
        font.materials.append(paint(LEMON))
        obj("Hour", radial(2.765,a,.933), font, rotation=(0,0,a-pi/2))
    for j in range(4):
        t = j*tau/4+.25
        gear = obj("Escapement", radial(1.51,t,1.0))
        spin(gear, t, t+(-1 if j%2 else 1)*3.7)
        rim(BRASS, ZERO, .7, .11, .095, gear, n=48)
        rim(GOLD, ZERO, .22, .22, .15, gear, n=24)
        orb(EMERALD, (0,0,.08), .10, gear, n=12)
        for k in range(24):
            a = k*tau/24
            box(GOLD, radial(.73,a), (.114,.114,.077), a, gear)
            if k%4 == 0:
                box(GOLD, radial(.41,a), (.43,.092,.062), a, gear)
    rim(GOLD, (0,0,1.66), .117, .117, 1.55, n=24)
    for z, r in ((1.,.62), (1.14,.4), (1.32,.29), (1.48,.23)):
        rim(BRASS, (0,0,z), r, r, .18, n=32)
        hoop(GOLD, (0,0,z+.088), r, .024, n=32)


def planets():
    heart = (0,0,3.12)
    orb(FIRE, heart, .77, n=48)
    for a in range(9):
        hoop(DAWN, heart, .771, .015, rotation=(pi/2,0,a*pi/9))
    hoop(GOLD, heart, .81, .031)
    for i, (r, tilt, start, speed, color, size) in enumerate((
            (1.19, .3, 2.81, -5.3, "ff6846", .174), (1.68, -.43, -2.62, 3.89, OCEAN, .405),
            (2.31, .35, .46, -2.99, "df773e", .36), (2.71, -.17, -1.2, 2.43, "8d7ff1", .21))):
        orbit = obj("Orbit", heart, rotation=(tilt,0,i*.17))
        hoop(GOLD, ZERO, r, .026, orbit)
        arm = obj("Arm", ZERO, parent=orbit)
        spin(arm, start, start+speed)
        pivot = obj("Bearing", (r,0,0), parent=arm, rotation=(.38,-.4,0))
        orb(color, ZERO, size, pivot, n=32)
        if i == 1:
            hoop(EMERALD, ZERO, size+.002, .027, pivot)
            hoop(EMERALD, (0,0,.24), size*.8, .031, pivot)
            orb(LEMON, (.04,-.59,.16), .096, pivot, n=14)
        if i == 2:
            for rad, width, c in ((.52,.10,GOLD), (.57,.028,LEMON), (.643,.052,BRASS)):
                rim(c, ZERO, rad, width, .025, pivot)
    arc = obj("Meridian", heart, rotation=(pi/2,0,.47))
    rim(BRASS, ZERO, 2.05, .135, .18, arc)
    for r in (2.055,1.914):
        hoop(LEMON, (0,0,.09), r,.022, arc)
    for i in range(48):
        t = i*tau/48
        orb(GOLD if i%4 else EMERALD, radial(1.98,t,.105), .032 if i%4 else .064, arc, n=10)
    for z in (2.155, 2.37):
        orb(GOLD, (0,z,0), .13 if z < 2.3 else .08, arc, n=16)
    hoop(BRASS, heart, 1.86, .049, rotation=(1.36,.7,-.46))


def gallery():
    for i in range(24):
        box("24415c" if i%2 else TILE, (0,(i-11.5)*.81,-.13), (22,.8,.24))
    for r in (3.96, 4.16, 5.5, 7.98):
        hoop(BRASS, (0,0,-.01), r, .031, n=128)
    for i in range(11):
        a = -.18+i*.373
        pos = radial(6.36,a)
        p = obj("Gallery", pos, rotation=(0,0,a))
        box(INK, (0,0,2.4), (.57,.57,4.8), parent=p)
        for z, r, h, c in ((.32,.65,.62,INK), (.7,.53,.16,BRASS), (.91,.47,.22,NIGHT),
                           (2.8,.37,3.57,TILE), (4.67,.49,.22,BRASS), (4.87,.55,.18,GOLD)):
            rim(c, (0,0,z), r, r, h, p, n=12)
        orb(DAWN, (0,0,5.18), .27, p)
        for t in (-.52, .52):
            box(GOLD, radial(.41,pi+t,2.85), (.041,.043,3.39), parent=p)
    for z in (.3, .56, .85):
        hoop(BRASS if z != .56 else GOLD, (0,0,z), 6.36, .051, n=120)


def setup():
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = 960, 540
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.frame_start, scene.frame_end = 1, 49
    scene.view_settings.view_transform = "Standard"
    lamp("Window", (-6,-4,7.4), (1.,.84,.64), 1.67)
    lamp("Skylight", (1,5,2.4), (.27,.57,1.), .82)
    lamp("Lantern", (3,-4,5), (1.,.79,.5), 21, "POINT")
    return scene


def write(name, frame):
    bpy.context.scene.frame_set(frame)
    path = Path.cwd()/(name+".blend")
    if path.exists():
        raise FileExistsError(name)
    bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = setup()
    scene.name = "Celestial Clock"
    scene.camera = camera("Gallery", (8.15,-15.02,9.28), (0,0,2.1))
    camera("Plan", (.1,-.5,16), (0,0,0), 13.79)
    close = camera("Helios", (4.5,-6.41,5.27), (0,0,2.8))
    scene.timeline_markers.new("Main", frame=1).camera = scene.camera
    scene.timeline_markers.new("Close", frame=25).camera = close
    dial()
    planets()
    gallery()
    write("observatory", 1)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    paint.cache_clear()
    turned.cache_clear()
    sphere.cache_clear()
    block.cache_clear()
    scene = setup()
    scene.name = "Workshop"
    scene.camera = camera("Rotor", (3,-6,5), (0,0,.3))
    box(WALNUT, (0,0,-.28), (5, 3.9,.3))
    rim(INK, ZERO, 1.77, 1.77, .25)
    template = bpy.data.collections.new("Shuttle")
    blade = box(EMERALD, (.97,0,0), (1.,.28,.24), .21)
    bpy.context.scene.collection.objects.unlink(blade)
    template.objects.link(blade)
    for k in range(9):
        inst = obj("Link", (0,0,.36), rotation=(0,0,tau*k/9))
        inst.instance_type, inst.instance_collection = "COLLECTION", template
    hub = orb(GOLD, (0,0,.49), .47, n=12)
    sub = hub.modifiers.new("Final mesh", "SUBSURF")
    sub.levels, sub.render_levels, sub.show_viewport = 0, 2, False
    box("ff00ff", (0,0,1.49), (4,3,1)).hide_render = True
    write("rotor", 17)
    bpy.data.objects.remove(scene.camera, do_unlink=True)
    write("unframed", 17)


if __name__ == "__main__":
    main()
