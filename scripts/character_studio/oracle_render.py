from __future__ import annotations

from array import array
from contextlib import ExitStack
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.character_studio.output_checks import output_stamp, require_updated


def _track(cleanup, collection, item):
    cleanup.callback(collection.remove, item, do_unlink=True)
    return item


def _material(bpy, cleanup, mode):
    material = _track(cleanup, bpy.data.materials, bpy.data.materials.new("Oracle " + mode))
    material.use_nodes = True
    nodes = material.node_tree.nodes
    connect = material.node_tree.links.new
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    if mode == "untextured_clay":
        shader = nodes.new("ShaderNodeBsdfPrincipled")
        shader.inputs["Base Color"].default_value = (0.56, 0.51, 0.48, 1)
        shader.inputs["Roughness"].default_value = 0.8
    else:
        shader = nodes.new("ShaderNodeEmission")
        if mode == "wireframe":
            edges = nodes.new("ShaderNodeWireframe")
            edges.use_pixel_size = True
            edges.inputs["Size"].default_value = 1.25
            connect(edges.outputs[0], shader.inputs["Color"])
        elif mode == "zebra_curvature":
            normals = nodes.new("ShaderNodeTexCoord")
            dot = nodes.new("ShaderNodeVectorMath")
            dot.operation = "DOT_PRODUCT"
            dot.inputs[1].default_value = (0.8, 0.0, 0.6)
            connect(normals.outputs["Normal"], dot.inputs[0])
            phase = nodes.new("ShaderNodeMath")
            phase.operation = "MULTIPLY"
            phase.inputs[1].default_value = 45.0
            connect(dot.outputs["Value"], phase.inputs[0])
            wave = nodes.new("ShaderNodeMath")
            wave.operation = "SINE"
            connect(phase.outputs[0], wave.inputs[0])
            band = nodes.new("ShaderNodeMath")
            band.operation = "GREATER_THAN"
            band.inputs[1].default_value = 0.0
            connect(wave.outputs[0], band.inputs[0])
            connect(band.outputs[0], shader.inputs["Color"])
        else:
            raise ValueError(f"Unknown inspection material {mode}")
    connect(shader.outputs[0], output.inputs["Surface"])
    return material


def _place(camera, center, radius, yaw, elevation):
    az, el = math.radians(yaw), math.radians(elevation)
    direction = (math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el))
    camera.location = tuple(center[i] + radius * 3.0 * direction[i] for i in range(3))
    camera.rotation_euler = (center - camera.location).to_track_quat("-Z", "Y").to_euler()


def _capture(bpy, scene, path):
    scene.render.filepath = str(path)
    before = output_stamp(path)
    status = bpy.ops.render.render(scene=scene.name, write_still=True)
    if not status or "FINISHED" not in status:
        raise RuntimeError(f"Cancelled inspection render for {path.name}")
    require_updated(path, before)


def _turntable(bpy, scene, center, radius, path, views):
    size = scene.render.resolution_x
    steps = len(views[0])
    width = steps * size
    with TemporaryDirectory(prefix="oracle-") as tmp, ExitStack() as cleanup:
        images = bpy.data.images
        sheet = _track(cleanup, images, images.new("Inspection views", width, size * len(views), alpha=True, float_buffer=True))
        pixels = array("f", [0]) * (width * size * len(views) * 4)
        tile = array("f", [0]) * (size * size * 4)
        for row, angles in enumerate(views):
            for col, (yaw, elevation) in enumerate(angles):
                _place(scene.camera, center, radius, yaw, elevation)
                target = Path(tmp) / f"view_{row}_{col}.png"
                _capture(bpy, scene, target)
                image = images.load(str(target), check_existing=False)
                try:
                    if tuple(image.size) != (size, size):
                        raise RuntimeError(f"Unexpected inspection frame dimensions for {target.name}")
                    image.pixels.foreach_get(tile)
                finally:
                    images.remove(image)
                for y in range(size):
                    start = 4 * ((row * size + y) * width + col * size)
                    pixels[start:start + 4 * size] = tile[4 * y * size:4 * (y + 1) * size]
        sheet.pixels.foreach_set(pixels)
        sheet.update()
        sheet.file_format = "PNG"
        sheet.filepath_raw = str(path)
        before = output_stamp(path)
        sheet.save()
        require_updated(path, before)


def inspect_strips(bpy, target, out_dir, size, modes, views):
    from mathutils import Vector

    if size < 1 or target.type != "MESH":
        raise ValueError("A mesh and positive image resolution are required")
    name = bpy.path.clean_name(target.name)
    data = bpy.data
    results = {}
    with ExitStack() as cleanup:
        scene = _track(cleanup, data.scenes, data.scenes.new("Inspection"))
        scene.render.resolution_x = scene.render.resolution_y = size
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.film_transparent = True
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 8
        evaluated = target.evaluated_get(bpy.context.evaluated_depsgraph_get())
        geometry = _track(cleanup, data.meshes, data.meshes.new_from_object(evaluated))
        if not geometry.polygons:
            raise ValueError("No faces to inspect")
        def add_object(label, obj_data):
            obj = _track(cleanup, data.objects, data.objects.new(label, obj_data))
            scene.collection.objects.link(obj)
            return obj

        subject = add_object("Subject", geometry)
        subject.matrix_world = evaluated.matrix_world.copy()
        points = [subject.matrix_world @ Vector(corner) for corner in subject.bound_box]
        center = sum(points, Vector((0, 0, 0))) / len(points)
        radius = max((point - center).length for point in points)
        if not math.isfinite(radius) or radius <= 0:
            raise ValueError("Invalid subject bounds")
        camera = _track(cleanup, data.cameras, data.cameras.new("Inspection"))
        camera.type = "ORTHO"
        camera.ortho_scale = radius * 2.2
        camera.clip_start, camera.clip_end = radius * 0.01, radius * 6
        scene.camera = add_object("Camera", camera)
        for yaw, elevation, energy in [(-40, 45, 3.0), (120, 15, 1.4)]:
            lamp = _track(cleanup, data.lights, data.lights.new("Studio light", type="SUN"))
            lamp.energy = energy
            _place(add_object("Sun", lamp), center, radius, yaw, elevation)
        layer = scene.view_layers[0]
        for mode in modes:
            path = Path(out_dir) / f"{name}_{mode}.png"
            if mode == "neutral_lit_turntable":
                layer.material_override = None
                _turntable(bpy, scene, center, radius, path, views)
            else:
                layer.material_override = _material(bpy, cleanup, mode)
                yaw = {"untextured_clay": 0, "zebra_curvature": -35, "wireframe": 35}[mode]
                _place(scene.camera, center, radius, yaw, 10)
                _capture(bpy, scene, path)
            results[mode] = str(path)
    return results
