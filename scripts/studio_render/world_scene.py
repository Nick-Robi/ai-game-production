from collections import defaultdict
import json
import math
import struct

if __package__:
    from .fixture import linear, quaternion
else:
    from fixture import linear, quaternion

LIGHTS = "KHR_lights_punctual"
SIZE = (1280, 720)
NEAR, FAR = .45, 360.
GOLD, IRON, BLACK, RED = "e7a644", "374759", "1c2737", "c73727"
GLASS, CREAM, BULB, RIVER = "25566a", "ffe6ae", "ffca60", "279aaa"


def facing(eye, target):
    x, y, z = (a-b for a, b in zip(eye, target, strict=True))
    r, length = math.hypot(x, z), math.hypot(x, y, z)
    c, s, h, v = z/r, x/r, r/length, y/length
    return [c, 0, -s, 0, -v*s, h, -v*c, 0, x/length, v, z/length, 0, *eye, 1]


def circle(n, radius, offset=0.):
    return [(radius*math.cos(i*math.tau/n+offset), radius*math.sin(i*math.tau/n+offset)) for i in range(n)]


def axis_point(center, axis, u, v, height):
    x, y, z = center
    if axis == "x":
        return (x+height, y+u, z+v)
    if axis == "z":
        return (x+u, y+v, z+height)
    return (x+u, y+height, z-v)


class Model:
    def __init__(self):
        self.faces = defaultdict(list)

    def polygon(self, paint, points):
        for i in range(1, len(points)-1):
            self.faces[paint].append((points[0], points[i], points[i+1]))

    def loft(self, paint, rings):
        self.polygon(paint, rings[0][::-1])
        for lower, upper in zip(rings, rings[1:]):
            for j in range(len(lower)):
                self.polygon(paint, [lower[j-1], lower[j], upper[j], upper[j-1]])
        self.polygon(paint, rings[-1])

    def extrude(self, paint, center, depth, profile, axis="z"):
        self.loft(paint, [[axis_point(center, axis, u, v, h) for u, v in profile] for h in (-depth/2, depth/2)])

    def box(self, paint, center, size):
        x, y, z = (a*.5 for a in size)
        self.extrude(paint, center, 2*z, [(-x, -y), (x, -y), (x, y), (-x, y)])

    def rod(self, paint, center, radius, length, axis="y", sides=16):
        self.extrude(paint, center, length, circle(sides, radius), axis)

    def beam(self, paint, start, end, width, depth, z):
        dx, dy = (b-a for a, b in zip(start, end))
        r = width/(2*math.hypot(dx, dy))
        nx, ny = -dy*r, dx*r
        self.extrude(paint, (0, 0, z), depth, [
            (x + sign*nx, y + sign*ny) for (x, y), sign in ((start, -1), (end, -1), (end, 1), (start, 1))
        ])


class World:
    def __init__(self):
        self.data = bytearray()
        self.paint = {}
        self.lights = []
        self.doc = {"asset": {"version": "2.0", "generator": "Studio Alpine crossing"},
                    "nodes": [], "scene": 0, "scenes": [{"nodes": []}], "meshes": [], "bufferViews": [],
                    "accessors": [], "materials": [], "cameras": [], "extensionsUsed": [LIGHTS],
                    "extensions": {LIGHTS: {"lights": self.lights}}}

    def material(self, color):
        if color not in self.paint:
            self.paint[color] = len(self.paint)
            metal = .68 if color in (IRON, GOLD, BLACK) else 0.
            rough = .14 if color in (GLASS, RIVER) else .35 if metal else .82
            rgba = [*map(linear, bytes.fromhex(color)), 1.]
            mat = {"name": color, "pbrMetallicRoughness": {"baseColorFactor": rgba,
                   "metallicFactor": metal, "roughnessFactor": rough}}
            if color == BULB:
                mat["emissiveFactor"] = [1., .52, .16]
            self.doc["materials"].append(mat)
        return self.paint[color]

    def array(self, points, index=False):
        start = len(self.data)
        fmt = struct.Struct("<III" if index else "<fff")
        for p in points:
            self.data.extend(fmt.pack(*p))
        views = self.doc["bufferViews"]
        attr = {"bufferView": len(views), "componentType": 5125 if index else 5126,
                "type": "SCALAR" if index else "VEC3", "count": len(points)*(3 if index else 1)}
        views.append({"buffer": 0, "byteOffset": start, "byteLength": len(self.data)-start,
                      "target": 34963 if index else 34962})
        if not index:
            attr.update(min=list(map(min, zip(*points))), max=list(map(max, zip(*points))))
        self.doc["accessors"].append(attr)
        return len(self.doc["accessors"])-1

    def mesh(self, name, model):
        primitives = []
        for color, faces in model.faces.items():
            points = {}
            triangles = [tuple(points.setdefault(v, len(points)) for v in face) for face in faces]
            primitives.append({"attributes": {"POSITION": self.array(points)},
                               "indices": self.array(triangles, True), "material": self.material(color)})
        self.doc["meshes"].append({"name": name, "primitives": primitives})
        return len(self.doc["meshes"])-1

    def node(self, parent=None, **values):
        index = len(self.doc["nodes"])
        if parent is None:
            self.doc["scenes"][0]["nodes"].append(index)
        else:
            self.doc["nodes"][parent].setdefault("children", []).append(index)
        self.doc["nodes"].append(values)
        return index

    def place(self, mesh, at=(0, 0, 0), scale=None, yaw=0, parent=None):
        name = self.doc["meshes"][mesh]["name"]
        values = {"mesh": mesh, "name": f"N{len(self.doc['nodes'])}_{name}", "translation": at}
        if scale is not None:
            values["scale"] = scale
        if yaw:
            values["rotation"] = quaternion(1, yaw)
        return self.node(parent, **values)

    def camera(self, eye, target, angle):
        index = len(self.doc["cameras"])
        name = f"View{index}"
        self.doc["cameras"].append({"name": name, "type": "perspective", "perspective": {
            "aspectRatio": SIZE[0]/SIZE[1], "yfov": math.radians(angle), "znear": NEAR, "zfar": FAR}})
        self.node(name=name, camera=index, matrix=facing(eye, target))

    def light(self, name, direction, intensity, color, point=False):
        index = len(self.lights)
        self.lights.append({"type": "point" if point else "directional", "name": name,
                            "color": color, "intensity": intensity})
        transform = {"translation": direction} if point else {"matrix": facing((0, 0, 0), [-d for d in direction])}
        self.node(name=name, extensions={LIGHTS: {"light": index}}, **transform)

    def glb(self):
        self.doc["buffers"] = [{"byteLength": len(self.data)}]
        chunk = json.dumps(self.doc, separators=(",", ":"), allow_nan=False).encode()
        chunk += b" " * (-len(chunk) % 4)
        head = struct.pack("<4sIII4s", b"glTF", 2, 28+len(chunk)+len(self.data), len(chunk), b"JSON")
        return head + chunk + struct.pack("<I4s", len(self.data), b"BIN\0") + self.data


def bridge(world):
    span = Model()
    stones = ["a89880", "ae9f88", "b6a68d", "cec0a5", "bfad93"]
    pier, deck = "928375", "b4a48b"
    span.box(pier, (4.5, 1.75, 0), (1.56, 5.02, 3.58))
    for y, w, h in [(.36, 2.15, 1.45), (1.07, 1.92, .25), (4.33, 1.85, .26)]:
        span.box(stones[1], (4.5, y, 0), (w, h, w+2.13))
    n = 21
    for i in range(n):
        def stone(r, j):
            return r*math.sin(j*math.pi/n-math.pi/2), 4.42+r*math.cos(j*math.pi/n-math.pi/2)
        a, b = stone(4.47, i), stone(4.47, i+1)
        span.extrude(deck, (0, 0, 0), 3.46, [a, b, (b[0], 9.38), (a[0], 9.38)])
        span.extrude(stones[(3*i)%5], (0, 0, 0), 3.74+.06*(i%2),
                     [stone(3.70, i), stone(3.70, i+1), b, a])
    for x in (-4.486, 4.486):
        span.box(deck, (x, 6.90, 0), (.032, 4.96, 3.46))
    span.box("847566", (0, 9.47, 0), (9., .22, 3.97))
    span.box("dbccb2", (0, 9.67, 0), (9., .18, 4.24))
    span.box(IRON, (0, 9.805, 0), (9., .09, 3.54))
    for side in (-1, 1):
        span.box(IRON, (0, 9.97, side*.76), (9., .15, .11))
        for i in range(6):
            span.box("42474d", (-4.5+i*1.5, 10.11, side*1.86), (.07, .76, .075))
        for y in (10.08, 10.49):
            span.box(IRON, (0, y, side*1.86), (9., .053, .055))
    for i in range(15):
        span.box("694938", (-4.2+i*.6, 9.89, 0), (.23, .13, 2.5))
    unit = world.mesh("Viaduct", span)
    for i in range(-4, 5):
        world.place(unit, (i*9., 0, 0))


def wheel(m, x, r, side, spokes):
    z = side*.895
    for factor, paint, d in [(1, BLACK, 0), (.91, IRON, .082), (.80, "782a27", .117)]:
        m.rod(paint, (x, r, z+side*d), r*factor, .137, "z", 26)
    if spokes:
        for u, v in circle(7, r*.84):
            m.beam(RED, (x-u, r-v), (x+u, r+v), .061, .062, z+side*.202)
    m.rod(GOLD, (x, r, z+side*.225), r*.22, .11, "z")


def engine():
    m = Model()
    m.box(BLACK, (0, 1.27, 0), (8.8, .46, 1.77))
    m.box(RED, (0, 1.51, 0), (8.95, .15, 2.43))
    m.rod("aa3125", (.88, 2.37, 0), .885, 5.03, "x", 40)
    for x in (-1.46, -.46, .55, 1.56, 2.57, 3.31):
        m.rod(GOLD, (x, 2.37, 0), .905, .066, "x", 40)
    for x, paint, r, depth in [(3.64, BLACK, .924, .65), (4., IRON, .78, .15), (4.1, BLACK, .63, .13),
                                (4.18, GOLD, .246, .11), (4.25, RED, .18, .07)]:
        m.rod(paint, (x, 2.37, 0), r, depth, "x", 36)
    for y, z in circle(12, .7):
        m.rod(GOLD, (4.092, 2.37+y, z), .036, .05, "x", 8)
    for y, r, height, paint in [(3.42, .24, .65, BLACK), (3.73, .32, .2, IRON),
                                 (3.97, .46, .32, BLACK), (4.13, .51, .11, GOLD)]:
        m.rod(paint, (3.06, y, 0), r, height, sides=28)
    for x in (-.57, 1.29):
        m.rod(GOLD, (x, 3.24, 0), .31, .53)
        m.rod(RED, (x, 3.49, 0), .24, .11)
    m.box(RED, (-3., 2.55, 0), (2.7, 2.07, 2.36))
    m.box("601f23", (-3., 3.61, 0), (2.86, .17, 2.62))
    m.box(BLACK, (-3., 3.78, 0), (3.03, .18, 2.76))
    m.rod(GOLD, (4.06, 3.4, 0), .235, .37, "x")
    m.rod(BULB, (4.26, 3.4, 0), .19, .05, "x")
    for side in (-1, 1):
        for x in (-3.56, -2.44):
            m.box(CREAM, (x, 2.99, 1.19*side), (.95, .93, .042))
            m.box(GLASS, (x, 2.99, 1.22*side), (.83, .79, .04))
        m.box(GOLD, (-3., 2.14, 1.195*side), (2.60, .083, .06))
        m.rod(GOLD, (.84, 2.58, .921*side), .047, 5.45, "x", 8)
        for x in (-3.03, -1.27, .49, 2.25):
            wheel(m, x, .82, side, True)
        wheel(m, 3.73, .56, side, False)
        m.box("b7bec3", (-.4, .70, side*1.21), (5.82, .133, .097))
        m.rod("8b2023", (4.47, 1.07, .82*side), .24, .32, "x")
        m.box(BLACK, (4.65, 1.07, .82*side), (.12, .48, .52))
    return m


def coach():
    m = Model()
    m.box(BLACK, (0, 1.06, 0), (10.63, .35, 2.22))
    m.box("a42624", (0, 1.6775, 0), (10.36, 1.035, 2.5))
    m.box(CREAM, (0, 2.78, 0), (10.36, 1.17, 2.5))
    m.box(GOLD, (0, 1.76, 0), (10.41, .079, 2.54))
    m.box(RED, (0, 3.34, 0), (10.43, .16, 2.55))
    roof = [(3.39, -1.4)] + [(3.44+.34*math.cos(t/6*math.pi/2), t*1.4/6) for t in range(-6, 7)]
    m.extrude(IRON, (0, 0, 0), 10.72, roof+[(3.39, 1.4)], "x")
    for i in (-3, 0, 3):
        m.box(BLACK, (i, 3.78, 0), (1.05, .22, .78))
    for side in (-1, 1):
        for i in range(-4, 5):
            x = i*1.08
            m.box(BLACK, (x, 2.72, side*1.252), (.896, .867, .074))
            m.box(GLASS, (x, 2.72, side*1.294), (.787, .747, .047))
            m.box("7ab2ba", (x, 2.98, side*1.323), (.754, .15, .028))
        for x in (-4.23, -3., 3., 4.23):
            wheel(m, x, .56, side, False)
    return m
