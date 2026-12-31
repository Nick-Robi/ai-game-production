import hashlib
import json
import math
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory, mkdtemp
from types import SimpleNamespace
import unittest
import zlib

HERE = Path(__file__).resolve().parent
SCRATCH = HERE / "target" / "surfaces-w2"
REQUEST = {"engine": "rust", "scene": "", "frames": [1, 8], "cameras": ["Camera"],
           "width": 128, "height": 128, "materials": True}
ALBEDO = [(220, 44, 33, 0), (40, 96, 200, 255), (11, 123, 64, 255), (89, 201, 134, 255)]


class MaterialTests(unittest.TestCase):
    def test_request(self):
        from scripts.studio_render.blend_capture import read_request
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=SCRATCH) as root:
            request = Path(root) / "request.json"
            request.write_text(json.dumps(REQUEST))
            self.assertEqual(read_request(request), REQUEST)
            for change in ({"engine": "cycles"}, {"engine": "workbench"}, {"materials": 1},
                           {"materials": False}, {"materials": None}, {"path": "x"}):
                request.write_text(json.dumps({**REQUEST, **change}))
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, "materials|request"):
                    read_request(request)

    def test_texture_bounds_before_decode(self):
        from scripts.studio_render.blend_images import dimensions, png
        packed = SimpleNamespace(size=128, data=png(2, 1, bytes(9)))
        image = SimpleNamespace(source="FILE", packed_file=packed, packed_files=[packed])
        self.assertEqual(dimensions(image), (2, 1))
        for blob in (b"", b"unsupported", png(4097, 1, b""), png(2, 0, b"")):
            packed.data = blob
            with self.assertRaises(ValueError):
                dimensions(image)
        packed.size = 32 * 1024**2 + 1
        with self.assertRaisesRegex(ValueError, "size limit"):
            dimensions(image)
        image.packed_file = None
        with self.assertRaisesRegex(ValueError, "packed"):
            dimensions(image)
        image.source = "GENERATED"
        image.generated_width, image.generated_height = 1, 4096
        self.assertEqual(dimensions(image), (1, 4096))

    def test_sampler(self):
        from scripts.studio_render.blend_images import sampler
        defaults = {"projection": "FLAT", "interpolation": "Linear", "extension": "MIRROR"}
        self.assertEqual(sampler(SimpleNamespace(**defaults)), (9729, 33648))
        for change in ({"projection": "BOX"}, {"interpolation": "Cubic"}, {"extension": "CLIP"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                sampler(SimpleNamespace(**{**defaults, **change}))

    def test_shader_restrictions(self):
        from scripts.studio_render.blend_materials import ambient, direct, require_uv
        self.assertEqual(ambient(None), [0, 0, 0])
        with self.assertRaisesRegex(ValueError, "render UV"):
            require_uv(SimpleNamespace(uv_map="Wrong"), "Render")
        node = SimpleNamespace(type="TEX_IMAGE", mute=False)
        link = SimpleNamespace(is_valid=True, is_muted=False, from_node=node, from_socket=SimpleNamespace(name="Color"))
        socket = SimpleNamespace(name="Base Color", is_linked=True, links=[link])
        self.assertIs(direct(socket, "TEX_IMAGE", "Color"), node)
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            direct(socket, "TEX_IMAGE", "Alpha")
        node.mute = True
        with self.assertRaisesRegex(ValueError, "muted"):
            direct(socket, "TEX_IMAGE", "Color")


def make_fixture():
    import bpy
    scene = bpy.context.scene
    bpy.data.objects.remove(scene.objects["Cube"], do_unlink=True)
    mesh = bpy.data.meshes.new("Seam")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2), (0, 2, 3)])
    obj = bpy.data.objects.new("Test", mesh)
    scene.collection.objects.link(obj)
    layer = mesh.uv_layers.new(name="Render")
    for item, uv in zip(layer.uv, ((.125, .25), (.5, .25), (.5, .75),
                                  (.625, .125), (.875, .875), (.625, .875)), strict=True):
        item.vector = uv
    array = obj.modifiers.new("Render copies", "ARRAY")
    array.show_viewport, array.count = False, 2
    mat = bpy.data.materials.new("Printed")
    mesh.materials.append(mat)
    panel = bpy.data.meshes.new("Pentagon")
    panel.from_pydata([(0, 0, 0), (1, 0, 0), (1, 0, .5), (.5, 0, 1), (0, 0, .5)], [], [(0, 1, 2, 3, 4)])
    panel.materials.append(mat)
    for item, point in zip(panel.uv_layers.new(name="Render").uv, panel.vertices, strict=True):
        item.vector = (point.co.x, point.co.z)
    scene.collection.objects.link(bpy.data.objects.new("Pentagon", panel))
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    inputs = next(n.inputs for n in nodes if n.type == "BSDF_PRINCIPLED")
    coords = nodes.new("ShaderNodeUVMap")
    coords.uv_map = layer.name

    def texture(name, pixels, space="Non-Color"):
        image = bpy.data.images.new(name, width=2, height=2, alpha=True)
        image.colorspace_settings.name = space
        image.pixels[:] = [channel / 255 for pixel in pixels for channel in pixel]
        image.pack()
        node = nodes.new("ShaderNodeTexImage")
        node.image = image
        link(coords.outputs["UV"], node.inputs["Vector"])
        return node

    base = texture("Label", ALBEDO, "sRGB")
    base.interpolation, base.extension = "Closest", "EXTEND"
    link(base.outputs["Color"], inputs["Base Color"])
    link(base.outputs["Color"], inputs["Emission Color"])
    link(base.outputs["Alpha"], inputs["Alpha"])
    for frame, strength in ((1, .25), (8, 2.5)):
        inputs["Emission Strength"].default_value = strength
        inputs["Emission Strength"].keyframe_insert("default_value", frame=frame)
    orm = texture("Channels", [(73, 64, 192, 255)] * 4)
    split = nodes.new("ShaderNodeSeparateColor")
    link(orm.outputs["Color"], split.inputs["Color"])
    link(split.outputs["Green"], inputs["Roughness"])
    link(split.outputs["Blue"], inputs["Metallic"])
    normal = nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = .625
    bump = texture("Normal", [(125, 155, 240, 255)] * 4)
    link(bump.outputs["Color"], normal.inputs["Color"])
    link(normal.outputs["Normal"], inputs["Normal"])
    world = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")
    world.inputs["Color"].default_value = (.1, .25, .5, 1)
    world.inputs["Strength"].default_value = 2
    lamp = scene.objects["Light"].data
    lamp.energy, lamp.exposure = 32, 1
    area = bpy.data.lights.new("Panel", "AREA")
    area.shape, area.size, area.size_y, area.energy = "RECTANGLE", 2, 3, 16
    panel = bpy.data.objects.new("Panel", area)
    panel.scale = (2, 3, 1)
    scene.collection.objects.link(panel)
    bpy.ops.wm.save_as_mainfile(filepath=str(Path.cwd() / "packed.blend"))
    link(nodes.new("ShaderNodeTexNoise").outputs["Color"], inputs["Base Color"])
    bpy.ops.wm.save_as_mainfile(filepath=str(Path.cwd() / "unsupported.blend"))
    link(base.outputs["Color"], inputs["Base Color"])
    scene.collection.objects.unlink(obj)
    scene.collection.objects.unlink(scene.objects["Pentagon"])
    curved = curved_fixture(bpy, mat)
    capacity_fixture(bpy, curved)


def curved_fixture(bpy, mat):
    grid = [(x, y) for x in range(-2, 3) for y in range(-1, 2)] + [(-1.5, 1.22), (1.5, 1.22)]
    points = [(x, y, .055*x*x + .025*y*y + .018*x*y) for x, y in grid]
    faces = [(0, 3, 4, 1), (1, 4, 5, 15, 2), (3, 6, 7), (3, 7, 4), (4, 7, 8, 5),
             (6, 9, 10), (6, 10, 7), (7, 10, 11, 8), (9, 12, 13, 10), (10, 13, 14, 16, 11)]
    mesh = bpy.data.meshes.new("Curved")
    mesh.from_pydata(points, [], faces)
    mesh.materials.append(mat)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("Curved", mesh))
    uv = mesh.uv_layers.new(name="Render")
    for face in mesh.polygons:
        face.use_smooth = True
        mirrored = sum(points[i][0] for i in face.vertices) > 0
        for corner in face.loop_indices:
            x, y = grid[mesh.loops[corner].vertex_index]
            uv.uv[corner].vector = (1 - x / 4 if mirrored else .5 + x / 4, (y + 1) * .4)
    mesh.update()
    mesh.calc_loop_triangles()
    loops = [i for tri in mesh.loop_triangles for i in tri.loops]
    ref = bpy.data.meshes.new("Triangulated")
    ref.from_pydata(points, [], [tuple(tri.vertices) for tri in mesh.loop_triangles])
    coords = ref.uv_layers.new(name="Render")
    for face in ref.polygons:
        face.use_smooth = True
    for item, i in zip(coords.uv, loops, strict=True):
        item.vector = uv.uv[i].vector
    ref.update()
    ref.normals_split_custom_set([tuple(mesh.corner_normals[i].vector) for i in loops])
    ref.calc_tangents(uvmap=coords.name)
    reference = [(points[loop.vertex_index], tuple(coords.uv[i].vector), tuple(loop.tangent), loop.bitangent_sign)
                 for i, loop in enumerate(ref.loops)]
    Path("reference.json").write_text(json.dumps(reference))
    bpy.data.meshes.remove(ref)
    bpy.ops.wm.save_as_mainfile(filepath=str(Path.cwd() / "curved.blend"))
    return mesh


def capacity_fixture(bpy, mesh):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    red = b"\0" + bytes((204, 51, 34, 255)) * 4096
    blue = b"\0" + bytes((17, 68, 136, 255)) * 4096
    stream = zlib.compressobj(2)
    pixels = b"".join(stream.compress(red if y < 2048 else blue) for y in range(4096)) + stream.flush()
    header = struct.pack(">IIBBBBB", 4096, 4096, 8, 6, 0, 0, 0)
    disk = Path.cwd() / "original.png"
    disk.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b""))
    mat = bpy.data.materials.new("Capacity")
    mesh.materials[0] = mat
    nodes, link = mat.node_tree.nodes, mat.node_tree.links.new
    inputs = next(n.inputs for n in nodes if n.type == "BSDF_PRINCIPLED")
    base = nodes.new("ShaderNodeTexImage")
    base.image = bpy.data.images.load(str(disk))
    base.image.pack()
    base.image.filepath = "//packed-only.png"
    link(base.outputs["Color"], inputs["Base Color"])
    bpy.ops.wm.save_as_mainfile(filepath=str(Path.cwd() / "capacity.blend"))
    extra = nodes.new("ShaderNodeTexImage")
    extra.image = bpy.data.images.new("One pixel", 1, 1, alpha=True)
    extra.image.pixels[:] = [.25, .75, .125, 1.]
    extra.image.pack()
    link(extra.outputs["Color"], inputs["Emission Color"])
    inputs["Emission Strength"].default_value = 1
    bpy.ops.wm.save_as_mainfile(filepath=str(Path.cwd() / "over.blend"))


def read_snapshot(path):
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:20+size])

    def view(index):
        slot = doc["bufferViews"][index]
        start = 28 + size + slot["byteOffset"]
        return raw[start:start + slot["byteLength"]]

    return doc, view


def check_curved(root):
    case = unittest.TestCase()
    doc, view = read_snapshot(root / "curved" / "f0.glb")
    part = doc["meshes"][0]["primitives"][0]

    def array(index, fmt):
        return list(struct.iter_unpack("<" + fmt, view(doc["accessors"][index]["bufferView"])))

    attrs = part["attributes"]
    points, uv = array(attrs["POSITION"], "3f"), array(attrs["TEXCOORD_0"], "2f")
    frames = array(attrs["TANGENT"], "4f")
    reference = json.loads((root / "reference.json").read_bytes())
    case.assertEqual(sorted(row[3] for row in reference), [-1] * 27 + [1] * 27)
    for (xyz, coords, tangent, sign), (i,) in zip(reference, array(part["indices"], "I"), strict=True):
        case.assertLess(math.dist(xyz, points[i]), 1e-6)
        case.assertLess(math.dist(coords, (uv[i][0], 1 - uv[i][1])), 1e-6)
        case.assertEqual(frames[i][3], sign, "mirrored tangent handedness")
        case.assertLess(math.dist(tangent, frames[i][:3]), .005)


def check_capacity(root):
    case = unittest.TestCase()
    doc, view = read_snapshot(root / "capacity" / "f0.glb")
    image, = doc["images"]
    data = view(image["bufferView"])
    case.assertEqual(data[16:26], struct.pack(">IIBB", 4096, 4096, 8, 6))
    decoder, compressed = zlib.decompressobj(), data[41:-16]
    for y in range(4096):
        row = decoder.decompress(compressed, 1 + 4096*4)
        compressed = decoder.unconsumed_tail
        pixel = (204, 51, 34, 255) if y < 2048 else (17, 68, 136, 255)
        case.assertEqual(row, b"\0" + bytes(pixel)*4096)
    case.assertTrue(decoder.eof and not compressed)


def inspect_snapshot(path, strength):
    case = unittest.TestCase()
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    doc, payload = json.loads(raw[20:20+size]), raw[28+size:]
    def primitive(name):
        node = next(node for node in doc["nodes"] if node["name"] == name)
        return doc["meshes"][node["mesh"]]["primitives"][0]

    part = primitive("Test")
    material = doc["materials"][part["material"]]
    pbr = material["pbrMetallicRoughness"]

    def view(index):
        data = doc["bufferViews"][index]
        offset = data["byteOffset"]
        case.assertEqual(offset % 4, 0)
        return payload[offset:offset+data["byteLength"]]

    def attribute(name, width):
        acc = doc["accessors"][part["attributes"][name]]
        case.assertEqual(acc["type"], f"VEC{width}")
        return list(struct.iter_unpack(f"<{width}f", view(acc["bufferView"])))

    def pixels(info):
        texture = doc["textures"][info["index"]]
        image = doc["images"][texture["source"]]
        case.assertEqual(image["mimeType"], "image/png")
        case.assertNotIn("uri", image)
        data = view(image["bufferView"])
        case.assertEqual(data[16:26], struct.pack(">IIBB", 2, 2, 8, 6))
        case.assertEqual(data[37:41], b"IDAT")
        return zlib.decompress(data[41:-16])

    points = attribute("POSITION", 3)
    uvs = attribute("TEXCOORD_0", 2)
    seam = sorted(uv for pt, uv in zip(points, uvs, strict=True) if pt == (0, 0, 0))
    case.assertEqual(seam, [(.125, .75), (.625, .875)], "UV seam or Blender V conversion")
    case.assertEqual(len(points), 12)
    case.assertTrue(all(t[3] == 1 and t[0] > .99 for t in attribute("TANGENT", 4)))
    part = primitive("Pentagon")
    case.assertEqual(doc["accessors"][part["indices"]]["count"], 9)
    case.assertEqual(attribute("TANGENT", 4), [(1, 0, 0, 1)] * 5)
    case.assertEqual(attribute("NORMAL", 3), [(0, -1, 0)] * 5)
    matrix = next(n["matrix"] for n in doc["nodes"] if n["name"] == "Pentagon")
    case.assertEqual(matrix[8:11], [0, 1, 0])
    case.assertEqual(material["alphaMode"], "MASK")
    case.assertEqual(material["alphaCutoff"], .5)
    case.assertEqual(material["normalTexture"]["scale"], .625)
    case.assertEqual(pbr["metallicFactor"], 1)
    case.assertEqual(pbr["roughnessFactor"], 1)
    case.assertEqual(pbr["baseColorFactor"], [1, 1, 1, 1])
    case.assertEqual(material["extensions"]["KHR_materials_emissive_strength"]["emissiveStrength"], strength)
    rows = bytes((0, *ALBEDO[2], *ALBEDO[3], 0, *ALBEDO[0], *ALBEDO[1]))
    case.assertEqual(pixels(pbr["baseColorTexture"]), rows, "sRGB or PNG row orientation")
    case.assertEqual(pixels(pbr["metallicRoughnessTexture"]), (b"\0" + bytes([255, 64, 192, 255]) * 2) * 2)
    case.assertEqual(pixels(material["normalTexture"]), (b"\0" + bytes([125, 155, 240, 255]) * 2) * 2)
    case.assertEqual(pixels(material["emissiveTexture"])[10:13], bytes(ALBEDO[0][:3]))
    texture = doc["textures"][pbr["baseColorTexture"]["index"]]
    case.assertEqual(doc["samplers"][texture["sampler"]],
                     {"minFilter": 9728, "magFilter": 9728, "wrapS": 33071, "wrapT": 33071})
    for value, expected in zip(doc["scenes"][0]["extras"]["studioAmbient"], [.2, .5, 1], strict=True):
        case.assertAlmostEqual(value, expected)
    lights = doc["extensions"]["KHR_lights_punctual"]["lights"]
    point = next(light for light in lights if "extras" not in light)
    area = next(light for light in lights if "extras" in light)
    case.assertEqual(area["extras"]["studioArea"], [4, 9])
    case.assertAlmostEqual(area["intensity"], 16 / (4 * math.pi))
    case.assertAlmostEqual(point["intensity"], 64 / (4 * math.pi))
    return len(doc["textures"]), len(doc["images"])


def smoke(capture_script=HERE / "blend_capture.py"):
    from test_blend_capture import invoke
    SCRATCH.mkdir(parents=True, exist_ok=True)
    root = Path(mkdtemp(dir=SCRATCH))
    print(root, flush=True)
    invoke(root, Path(__file__).resolve())
    case = unittest.TestCase()

    def capture(name, source="packed.blend", error=None, **changes):
        folder = root / name
        folder.mkdir()
        (folder / "request.json").write_text(json.dumps({**REQUEST, **changes}))
        digest = hashlib.sha256((root / source).read_bytes()).hexdigest()
        invoke(folder, capture_script, root / source, success=error is None)
        case.assertEqual(digest, hashlib.sha256((root / source).read_bytes()).hexdigest())
        if error:
            case.assertIn(error, json.loads((folder / "error.json").read_bytes())["error"])
            case.assertFalse((folder / "f0.glb").exists())
        else:
            return json.loads((folder / "capture.json").read_bytes())["frames"]

    frames = capture("material")
    for index, (frame, strength) in enumerate(zip(frames, (.25, 2.5), strict=True)):
        case.assertEqual((frame["triangles"], frame["vertices"], frame["evaluation"]), (7, 17, "RENDER"))
        counts = inspect_snapshot(root / "material" / f"f{index}.glb", strength)
        case.assertEqual((frame["texture_count"], frame["image_count"]), counts)
        case.assertFalse(any("Viewport" in message for message in frame["warnings"]))
    capture("node", "unsupported.blend", "Unsupported Base Color")
    capture("camera", error="Missing camera", cameras=["Unassigned"])
    capture("reference", error="Rust capture only", engine="cycles")
    capture("curved", "curved.blend", frames=[1])
    check_curved(root)
    capture("capacity", "capacity.blend", frames=[1])
    check_capacity(root)
    capture("over", "over.blend", "16 Mi pixels", frames=[1])
    print("PASS", flush=True)


if __name__ == "__main__":
    if sys.argv[-1] == "--fixture":
        make_fixture()
    elif sys.argv[-1] == "--smoke":
        smoke()
    else:
        unittest.main()
