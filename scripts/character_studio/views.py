import math

import bpy
from mathutils import Vector


def checker(candidate):
    graph = bpy.context.evaluated_depsgraph_get()
    data = bpy.data.meshes.new_from_object(candidate.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
    if not data.uv_layers.active:
        return None
    data.uv_layers.active.active_render = True
    obj = bpy.data.objects.new("UV inspection", data)
    bpy.context.scene.collection.objects.link(obj)
    obj.matrix_world = candidate.matrix_world
    data.materials.clear()
    mat = bpy.data.materials.new("UV inspection")
    mat.use_nodes = True
    data.materials.append(mat)
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.new("Grid", width=2048, height=2048)
    tex.image.generated_type = "UV_GRID"
    mat.node_tree.nodes.active = tex
    obj.hide_render = True
    return obj


def capture(source, candidate, output):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = scene.render.resolution_y = 768
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = True
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.use_border = False
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "SINGLE"
    scene.display.shading.show_cavity = True
    scene.display.shading.show_object_outline = False
    bounds = [source.matrix_world @ Vector(c) for c in source.bound_box]
    center = sum(bounds, Vector()) / 8
    span = max((c - center).length for c in bounds) * 2.1
    camera = bpy.data.objects.new("Comparison", bpy.data.cameras.new("Matched"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = span
    camera.data.clip_start = span * 0.01
    camera.data.clip_end = span * 8
    for obj in scene.objects:
        obj.hide_render = obj != camera
    grid = checker(candidate)
    for angle in (0, 45, 90, 180):
        az = math.radians(angle)
        offset = Vector((math.sin(az), -math.cos(az), 0)) * (span * 2)
        camera.location = center + offset
        camera.rotation_euler = (-offset).to_track_quat("-Z", "Y").to_euler()
        for label, obj in (("sculpt", source), ("candidate", candidate), ("checker", grid)):
            if not obj:
                continue
            scene.display.shading.color_type = "TEXTURE" if obj == grid else "SINGLE"
            obj.hide_render = False
            scene.render.filepath = str(output / f"{angle:03}-{label}.png")
            if "FINISHED" not in bpy.ops.render.render(write_still=True):
                raise RuntimeError("Workbench comparison failed")
            obj.hide_render = True
