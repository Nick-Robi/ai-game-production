import argparse
import base64
import json
import math
from pathlib import Path
import struct

COLORS = ("153047", "158f95", "80d6c7", "fff0c9", "ff7444", "351e32", "ffc754", "406781")


def linear(value):
    channel = value / 255
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def quaternion(axis, angle):
    q = [0, 0, 0, math.cos(angle / 2)]
    q[axis] = math.sin(angle / 2)
    return q


def camera(yaw):
    pitch = 0.21
    x, z = math.sin(yaw), math.cos(yaw)
    h, y = math.cos(pitch), math.sin(pitch)
    return [z, 0, -x, 0, -x*y, h, -z*y, 0, x*h, y, z*h, 0, 8*x*h, 8*y, 8*z*h, 1]


def bevel(rx, ry, steps):
    rim = []
    for quadrant, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for step in range(steps + 1):
            angle = (quadrant + step / steps) * math.pi / 2
            rim.append(((1 - rx)*sx + rx*math.cos(angle), (1 - ry)*sy + ry*math.sin(angle)))
    return rim


def prism(rim):
    n = len(rim)
    points = [(x, y, z) for z in (-1, 1) for x, y in rim]
    triangles = []
    for i in range(n):
        j = (i + 1) % n
        triangles.extend(((i, j, n+j), (i, n+j, n+i)))
    for i in range(1, n - 1):
        triangles.extend(((0, i+1, i), (n, n+i, n+i+1)))
    return points, triangles


class Beacon:
    def __init__(self, detail):
        self.data = bytearray()
        self.views, self.accessors, self.meshes, self.nodes = [], [], [], []
        self.primitives = {}
        self.detail = detail
        self.nodes.append({"name": "Hull", "children": [], "translation": [0.08, -0.08, 0],
                           "rotation": quaternion(1, -0.12)})

    def array(self, values, vertices):
        offset = len(self.data)
        for vector in values:
            self.data.extend(struct.pack("<fff" if vertices else "<HHH", *vector))
        self.views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(self.data) - offset})
        self.data.extend(bytes((-len(self.data)) % 4))
        spec = {"bufferView": len(self.views)-1, "componentType": 5123, "type": "SCALAR", "count": len(values)*3}
        if vertices:
            spec.update(componentType=5126, type="VEC3", count=len(values),
                        min=list(map(min, zip(*values))), max=list(map(max, zip(*values))))
        self.accessors.append(spec)
        return len(self.accessors) - 1

    def part(self, name, center, scale, color, rounding=0.25, rotation=None):
        if rounding == 1:
            n = self.detail*6
            rim = [(math.cos(math.tau*i/n), math.sin(math.tau*i/n)) for i in range(n)]
        else:
            radius = min(scale[:2])*rounding
            rim = bevel(radius/scale[0], radius/scale[1], self.detail)
        key = (tuple(rim), color)
        if key not in self.primitives:
            points, indices = prism(rim)
            self.primitives[key] = len(self.meshes)
            self.meshes.append({"primitives": [{"attributes": {"POSITION": self.array(points, True)},
                                                "indices": self.array(indices, False), "material": color}]})
        self.nodes[0]["children"].append(len(self.nodes))
        self.nodes.append({"name": name, "mesh": self.primitives[key], "translation": center, "scale": scale,
                           "rotation": rotation or [0, 0, 0, 1]})

    def assemble(self):
        self.part("Cabin", [0, .68, 0], [1.05, .76, .52], 3, .54)
        self.part("Visor rim", [0, .69, .55], [.93, .6, .04], 1, .58)
        self.part("Glass", [0, .69, .60], [.88, .55, .04], 0, .60)
        self.part("Latch", [0, .36, .66], [.13, .03, .03], 3, .5)
        self.part("Receiver", [.48, 1.62, -.16], [.045, .33, .045], 0)
        self.part("Beacon", [.48, 1.93, -.16], [.145, .145, .13], 4, 1)
        self.part("Tank", [0, -.56, -.52], [.56, .87, .32], 4)
        self.part("Jacket", [0, -.62, 0], [.76, .66, .49], 1, .44)
        self.part("Collar", [0, -.02, 0], [.58, .16, .38], 0)
        self.part("Console", [0, -.56, .50], [.54, .31, .045], 2)
        self.part("Dial", [-.23, -.55, .58], [.16, .16, .05], 3, 1)
        for i in range(3):
            self.part(f"Bar{i}", [.20, -.7 + i*.14, .57], [.17, .035, .025], 0)
        for side in (-1, 1):
            self.part(f"Lens{side}", [.4*side, .77, .66], [.094, .17, .03], 6, .9)
            self.part(f"Arm{side}", [.98*side, -.57, .03], [.17, .51, .16], 4, .72, quaternion(2, side*.3))
            self.part(f"Glove{side}", [1.13*side, -1, .05], [.23, .255, .23], 0, .72)
            self.part(f"Speaker{side}", [1.05*side, .65, 0], [.37, .37, .14], 1, 1, quaternion(1, 1.5708))
            self.part(f"Badge{side}", [1.2*side, .65, 0], [.25, .25, .09], 6, 1, quaternion(1, 1.5708))
            self.part(f"Leg{side}", [.4*side, -1.43, 0], [.22, .38, .23], 7)
            self.part(f"Foot{side}", [.4*side, -1.73, .09], [.33, .21, .52], 0, .54)
            self.part(f"Stripe{side}", [.4*side, -1.72, .63], [.21, .042, .025], 4)
        meshes = len(self.nodes) - 1
        cameras = []
        for i, yaw in enumerate((.57, 1.44, 2.87, -0.77)):
            name = f"View{i}"
            self.nodes.append({"name": name, "camera": i, "matrix": camera(yaw)})
            cameras.append({"name": name, "type": "perspective",
                            "perspective": {"aspectRatio": 1, "yfov": .61, "znear": .1, "zfar": 50}})
        light = "KHR_lights_punctual"
        self.nodes.append({"name": "Key", "matrix": camera(.7), "extensions": {light: {"light": 0}}})
        materials = [{"name": color, "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 1,
                      "baseColorFactor": [*map(linear, bytes.fromhex(color)), 1]}} for color in COLORS]
        return {"asset": {"version": "2.0", "generator": "Studio Beacon fixture"}, "scene": 0,
                "scenes": [{"nodes": [0, *range(meshes+1, len(self.nodes))]}], "nodes": self.nodes,
                "materials": materials, "meshes": self.meshes, "cameras": cameras,
                "buffers": [{"byteLength": len(self.data)}], "bufferViews": self.views, "accessors": self.accessors,
                "extensionsUsed": [light], "extensions": {light: {"lights": [{"type": "directional", "intensity": 1}]}}}


def write_new(path, data):
    with path.open("xb") as stream:
        stream.write(data)


def generate(root, detail=6):
    root.mkdir(parents=True)
    model = Beacon(detail)
    doc = model.assemble()
    chunk = json.dumps(doc, separators=(",", ":")).encode()
    chunk += b" " * (-len(chunk) % 4)
    header = struct.pack("<4sIII4s", b"glTF", 2, 28 + len(chunk) + len(model.data), len(chunk), b"JSON")
    write_new(root / "scene.glb", header + chunk + struct.pack("<I4s", len(model.data), b"BIN\0") + model.data)
    write_new(root / "scene.bin", model.data)
    doc["buffers"][0]["uri"] = "scene.bin"
    write_new(root / "scene.gltf", json.dumps(doc).encode())
    doc["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(model.data).decode()
    write_new(root / "inline.gltf", json.dumps(doc).encode())
    return doc


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("root", type=Path)
    generate(args.parse_args().root)
