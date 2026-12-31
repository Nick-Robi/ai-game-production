from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
from time import perf_counter

import bpy
import gpu
from mathutils import Vector
from mathutils.bvhtree import BVHTree

WIDTH, HEIGHT = 1280, 720
FLATS = [f"reference{i}.png" for i in range(5)]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def gltf(v):
    return [v.x, v.z, -v.y]


def load(root):
    path = root / "scene.glb"
    if not root.is_absolute() or path.is_symlink() or path.stat().st_size > 32*1024**2:
        raise ValueError("expected isolated scene.glb")
    for name in [*FLATS, "cycles.png", "reference.json"]:
        if (root / name).exists() or (root / name).is_symlink():
            raise FileExistsError(name)
    raw = path.read_bytes()
    magic, version, size, length, chunk = struct.unpack_from("<4sIII4s", raw)
    if (magic, version, size, chunk) != (b"glTF", 2, len(raw), b"JSON"):
        raise ValueError("expected binary glTF 2")
    doc = json.loads(raw[20:20+length])
    if doc.get("images") or len(doc["buffers"]) != 1 or "uri" in doc["buffers"][0]:
        raise ValueError("expected self-contained geometry")
    bpy.data.batch_remove(ids=list(bpy.context.scene.objects))
    result = bpy.ops.import_scene.gltf(filepath=str(path), export_import_convert_lighting_mode="RAW")
    if result != {"FINISHED"}:
        raise RuntimeError("world import failed")
    bpy.context.view_layer.update()
    return sha256(raw).hexdigest()


def setup(scene):
    render = scene.render
    render.engine = "BLENDER_WORKBENCH"
    render.resolution_x, render.resolution_y = WIDTH, HEIGHT
    render.resolution_percentage = 100
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA"
    render.image_settings.color_depth = "8"
    render.film_transparent = True
    render.dither_intensity = 0
    render.use_compositing = render.use_sequencer = False
    render.threads_mode = "FIXED"
    render.threads = 4
    scene.display_settings.display_device = "sRGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.display.render_aa = "OFF"
    shading = scene.display.shading
    shading.light, shading.color_type = "FLAT", "MATERIAL"
    shading.show_cavity = shading.show_shadows = False
    shading.show_specular_highlight = shading.show_object_outline = False
    shading.show_backface_culling = True


def emitter(obj):
    lamp, matrix = obj.data, obj.matrix_world
    if lamp.type not in ("SUN", "POINT"):
        raise ValueError("unexpected light")
    vector = matrix.col[2].xyz.normalized() if lamp.type == "SUN" else matrix.translation
    return {"kind": lamp.type, "name": obj.name, "vector": gltf(vector), "power": [c*lamp.energy for c in lamp.color]}


def paint(material):
    sockets = next(n.inputs for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    strength = sockets["Emission Strength"].default_value
    return {"base": sockets["Base Color"].default_value[:3],
            "emissive": [strength*c for c in sockets["Emission Color"].default_value[:3]]}


def geometry(scene, graph):
    points, faces, surfaces, nodes, lights = [], [], [], [], []
    paints = {}
    for source in scene.objects:
        obj = source.evaluated_get(graph)
        if obj.type == "LIGHT":
            lights.append(emitter(obj))
        if obj.type != "MESH":
            continue
        prefix, _ = obj.name.split("_", 1)
        if not prefix.startswith("N") or obj.matrix_world.determinant() <= 0:
            raise ValueError(f"unexpected mesh {obj.name}")
        node = int(prefix[1:])
        nodes.append(node)
        offset, matrix = len(points), obj.matrix_world
        points.extend(matrix @ v.co for v in obj.data.vertices)
        slots = [m.name for m in obj.data.materials]
        for mat in obj.data.materials:
            if mat.name not in paints:
                paints[mat.name] = paint(mat)
        for tri in obj.data.loop_triangles:
            faces.append(tuple(offset+i for i in tri.vertices))
            surfaces.append((node+1, slots[tri.material_index]))
    bounds = [[f(p.x for p in points), f(p.z for p in points), f(-p.y for p in points)] for f in (min, max)]
    counts = {"triangles": len(faces), "objects": len(nodes), "bounds": bounds, "lights": len(lights),
              "cameras": sum(obj.type == "CAMERA" for obj in scene.objects), "mesh_nodes": sorted(nodes)}
    return BVHTree.FromPolygons(points, faces, all_triangles=True), surfaces, counts, paints, lights


def trace(tree, surfaces, eye, ray, near, far, limit=3):
    step = ray.length
    direction = ray.normalized()
    start = eye + ray*near
    layers = []
    first = None
    for _ in range(256):
        point, normal, face, _ = tree.ray_cast(start, direction)
        if point is None:
            break
        z = (point-eye).length / step
        if z > far:
            break
        node, material = surfaces[face]
        if normal.dot(direction) < 0 and all(node != other and z-depth >= .05 for other, depth in layers):
            layers.append([node, z])
            if first is None:
                first = {"point": gltf(point), "normal": gltf(normal), "material": material}
            if len(layers) == limit:
                break
        start = point + direction*.0001
    else:
        raise RuntimeError("ray traversal did not converge")
    return {"layers": layers, **(first or {})}


def pixels(camera, graph, tree, surfaces, pitch, limit):
    obj = camera.evaluated_get(graph)
    if obj.data.type != "PERSP":
        raise ValueError("expected a perspective camera")
    p = obj.calc_matrix_camera(graph, x=WIDTH, y=HEIGHT)
    eye = obj.matrix_world.translation
    basis = obj.matrix_world.to_3x3().normalized()
    near, far = obj.data.clip_start, obj.data.clip_end
    for y in range(pitch//2, HEIGHT, pitch):
        for x in range(pitch//2, WIDTH, pitch):
            u = (2*(x+.5)/WIDTH-1)/p[0][0]
            v = (1-2*(y+.5)/HEIGHT)/p[1][1]
            ray = basis @ Vector((u, v, -1))
            yield {"x": x, "y": y, **trace(tree, surfaces, eye, ray, near, far, limit)}


def sample(camera, graph, tree, surfaces):
    obj = camera.evaluated_get(graph)
    basis = obj.matrix_world.to_3x3().normalized()
    projection = obj.calc_matrix_camera(graph, x=WIDTH, y=HEIGHT)
    return {"name": camera.name, "eye": gltf(obj.matrix_world.translation), "axes": [gltf(col) for col in basis.col],
            "focal_px": WIDTH*projection[0][0]/2, "near": obj.data.clip_start, "far": obj.data.clip_end,
            "rays": list(pixels(camera, graph, tree, surfaces, 20, 3))}


def river(camera, graph, tree, surfaces, lights):
    sun = next(lamp for lamp in lights if lamp["name"] == "Daybreak" and lamp["kind"] == "SUN")
    x, y, z = sun["vector"]
    toward_sun = Vector((x, -z, y))
    samples = []
    for hit in pixels(camera, graph, tree, surfaces, 4, 1):
        if hit.get("material") != "279aaa" or hit["normal"][1] < .99999:
            continue
        x, y, z = hit["point"]
        start = Vector((x, -z, y+.001))
        _, _, _, distance = tree.ray_cast(start, toward_sun)
        samples.append({**hit, "blocker_m": distance})
    return {"sun": sun["name"], "samples": samples}


def render(scene, camera, path):
    scene.camera = camera
    start = perf_counter()
    if bpy.ops.render.render(write_still=False) != {"FINISHED"}:
        raise RuntimeError(f"{scene.render.engine} failed")
    elapsed = 1000*(perf_counter()-start)
    bpy.data.images["Render Result"].save_render(filepath=str(path), scene=scene)
    return elapsed


def capture(scene, cameras, root):
    times = [render(scene, cam, root / name) for cam, name in zip(cameras, FLATS, strict=True)]
    workbench = {"engine": scene.render.engine, "adapter": gpu.platform.renderer_get(),
                 "driver": gpu.platform.version_get(), "api": gpu.platform.backend_type_get(),
                 "render_ms": times, "aa": scene.display.render_aa, "light": scene.display.shading.light,
                 "color": scene.display.shading.color_type, "culling": scene.display.shading.show_backface_culling}
    scene.render.engine = "CYCLES"
    cycles = scene.cycles
    cycles.device = "CPU"
    cycles.seed = 0
    cycles.samples = 8
    cycles.max_bounces = 3
    cycles.use_adaptive_sampling = cycles.use_denoising = False
    elapsed = render(scene, cameras[0], root / "cycles.png")
    return workbench, {"engine": scene.render.engine, "device": cycles.device, "samples": cycles.samples,
                       "threads": scene.render.threads, "light_mode": "RAW", "render_ms": elapsed,
                       "max_bounces": cycles.max_bounces, "denoise": cycles.use_denoising, "seed": cycles.seed,
                       "camera": scene.camera.name, "view_transform": scene.view_settings.view_transform}


def main(root):
    source = load(root)
    scene = bpy.context.scene
    setup(scene)
    graph = bpy.context.evaluated_depsgraph_get()
    tree, surfaces, counts, paints, lights = geometry(scene, graph)
    cameras = [scene.objects[f"View{i}"] for i in range(5)]
    views = [sample(cam, graph, tree, surfaces) for cam in cameras]
    water = river(cameras[0], graph, tree, surfaces, lights)
    del tree, surfaces
    workbench, cycles = capture(scene, cameras, root)
    hashes = {name: digest(root / name) for name in [*FLATS, "cycles.png", "scene.glb"]}
    if hashes["scene.glb"] != source:
        raise ValueError("scene changed during capture")
    report = {"blender": {"version": bpy.app.version_string, "hash": bpy.app.build_hash.decode()},
              "geometry": counts, "materials": paints, "lights": lights, "views": views,
              "workbench": workbench, "cycles": cycles, "river": water, "sha256": hashes}
    with (root / "reference.json").open("x", encoding="utf8") as output:
        json.dump(report, output, allow_nan=False)


if __name__ == "__main__":
    main(Path(sys.argv[sys.argv.index("--")+1]))
