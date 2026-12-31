import json
from pathlib import Path
import sys
from time import perf_counter_ns

import bpy
import gpu


def elapsed(start):
    return (perf_counter_ns() - start) / 1e6


def reply(data):
    print("BENCH " + json.dumps({"ok": True, "result": data}), flush=True)


def unlit_cycles(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    scene.cycles.pixel_filter_type = "GAUSSIAN"
    scene.cycles.filter_width = .01
    scene.render.use_persistent_data = True
    for material in {m for obj in scene.objects if obj.type == "MESH" for m in obj.data.materials}:
        tree = material.node_tree
        base = next(node for node in tree.nodes if node.type == "BSDF_PRINCIPLED")
        value = tuple(base.inputs["Base Color"].default_value)
        output = next(node for node in tree.nodes if node.type == "OUTPUT_MATERIAL")
        emission = tree.nodes.new("ShaderNodeEmission")
        emission.inputs["Color"].default_value = value
        tree.links.new(emission.outputs[0], output.inputs["Surface"])


def load(root, engine, motion):
    start = perf_counter_ns()
    bpy.data.batch_remove(ids=list(bpy.context.scene.objects))
    options = {}
    if motion:
        bpy.context.scene.render.fps = 24
        bpy.context.scene.render.fps_base = 1
        options["disable_bone_shape"] = True
    if bpy.ops.import_scene.gltf(filepath=str(root / "scene.glb"), **options) != {"FINISHED"}:
        raise RuntimeError("GLB import failed")
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15
    scene.render.film_transparent = True
    scene.render.resolution_percentage = 100
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.dither_intensity = 0
    scene.display_settings.display_device = "sRGB"
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.display.render_aa = "OFF"
    display = scene.display.shading
    display.light = "FLAT"
    display.color_type = "MATERIAL"
    display.show_cavity = False
    display.show_shadows = False
    display.show_specular_highlight = False
    display.show_object_outline = False
    display.show_backface_culling = True
    if engine == "cycles":
        unlit_cycles(scene)
    bpy.context.view_layer.update()
    import_ms = elapsed(start)
    meshes = [obj for obj in scene.objects if obj.type == "MESH"]
    points = [obj.matrix_world @ v.co for obj in meshes for v in obj.data.vertices]
    bounds = [[f(p.x for p in points), f(p.z for p in points), f(-p.y for p in points)] for f in (min, max)]
    reply({"import_ms": import_ms, "triangles": sum(len(obj.data.loop_triangles) for obj in meshes),
           "objects": len(meshes), "cameras": sum(obj.type == "CAMERA" for obj in scene.objects),
           "lights": sum(obj.type == "LIGHT" for obj in scene.objects), "bounds": bounds})


def sample(scene, call):
    time = call["time"]
    if call["animation"] != 0 or time not in (0, .25, .5, .75):
        raise ValueError("invalid benchmark sample")
    start = perf_counter_ns()
    scene.frame_set(round(time*24))
    return {"animation": 0, "time": time, "sample_ms": elapsed(start)}


def verify_pose(request):
    sample(bpy.context.scene, request)
    obj = bpy.data.objects["Picker"].evaluated_get(bpy.context.evaluated_depsgraph_get())
    pts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    corners = [[pts[i].x, pts[i].z, -pts[i].y] for face in obj.data.loop_triangles for i in face.vertices]
    reply({"mesh": {"positions": corners}})


def frame(root, call):
    scene = bpy.context.scene
    width, height, camera = call["width"], call["height"], call["camera"]
    filename = call["output"]
    if not (4 <= width == height <= 2048 and camera in range(4) and filename.endswith(".png")
            and filename[:-4].isascii() and filename[:-4].isalnum() and not (root / filename).exists()):
        raise ValueError("invalid benchmark frame")
    motion = sample(scene, call) if "time" in call else {}
    start = perf_counter_ns()
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.camera = bpy.data.objects[f"View{camera}"]
    if bpy.ops.render.render(write_still=False) != {"FINISHED"}:
        raise RuntimeError(f"{scene.render.engine} render failed")
    render_ms = elapsed(start)
    start = perf_counter_ns()
    bpy.data.images["Render Result"].save_render(filepath=str(root / filename), scene=scene)
    encode_ms = elapsed(start)
    device = ({"adapter": scene.cycles.device, "engine": "CYCLES", "samples": scene.cycles.samples,
               "filter_width": scene.cycles.filter_width} if scene.render.engine == "CYCLES" else
              {"adapter": gpu.platform.renderer_get(), "driver": gpu.platform.version_get(),
               "api": gpu.platform.backend_type_get(), "engine": scene.render.engine})
    return {"output": filename, "camera": camera, "render_ms": render_ms, "readback_ms": None,
            "encode_ms": encode_ms, "write_ms": None, **device, **motion}


def main():
    root = Path(sys.argv[-1]).resolve(strict=True)
    for line in sys.stdin:
        request = json.loads(line)
        match request["op"]:
            case "inspect":
                reply({"version": bpy.app.version_string, "hash": bpy.app.build_hash.decode()})
            case "load":
                load(root, request["engine"], request.get("motion", False))
            case "verify_pose":
                verify_pose(request)
            case "batch":
                reply([frame(root, call) for call in request["calls"]])
            case _:
                raise ValueError("unexpected command")


if __name__ == "__main__":
    main()
