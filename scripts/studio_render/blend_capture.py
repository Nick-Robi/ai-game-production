import json
from pathlib import Path
import sys
from time import perf_counter


def elapsed(start):
    return round((perf_counter() - start) * 1000, 4)


def read_request(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536 or path.stat().st_nlink != 1:
        raise ValueError("Expected local request.json")
    data = json.loads(path.read_bytes())
    required = {"frames", "cameras", "scene", "width", "height", "engine"}
    if not isinstance(data, dict) or data.keys() - {"materials"} != required:
        raise ValueError("Invalid capture request")
    if "materials" in data and (data["materials"] is not True or data["engine"] != "rust"):
        raise ValueError("Expected materials=true for Rust capture only")
    frames, cameras = data["frames"], data["cameras"]
    if data["engine"] not in ("rust", "workbench", "cycles"):
        raise ValueError("Unknown capture engine")
    if not isinstance(frames, list) or not isinstance(cameras, list):
        raise ValueError("Expected frame and camera lists")
    if any(type(f) is not int or abs(f) > 1048574 for f in frames):
        raise ValueError("Invalid frame")
    if not all(cameras) or any(not isinstance(n, str) or len(n) > 255 or not n.isprintable()
                               for n in [data["scene"], *cameras]):
        raise ValueError("Invalid scene or camera name")
    if len(set(frames)) != len(frames) or len(set(cameras)) != len(cameras):
        raise ValueError("Duplicate frames or cameras")
    width, height = data["width"], data["height"]
    if any(type(x) is not int or not 4 <= x <= 2048 for x in (width, height)):
        raise ValueError("Expected Blender dimensions from 4 to 2048")
    total = max(1, len(frames)) * max(1, len(cameras))
    if total > 32 or total * width * height > 16 * 1024**2:
        raise ValueError("Capture exceeds image or pixel budget")
    return data


def select_scene(bpy, name):
    if not bpy.app.background or bpy.app.version[:2] != (5, 3) or not bpy.data.is_saved:
        raise ValueError("Use background Blender 5.3 with a trusted saved scene")
    if bpy.app.online_access or bpy.context.preferences.filepaths.use_scripts_auto_execute or bpy.app.autoexec_fail:
        raise ValueError("Only offline scenes without automatic scripts are supported")
    brushes = Path(bpy.utils.system_resource("DATAFILES", path="assets/brushes"))
    files = bpy.utils.blend_paths(packed=False)
    if bpy.data.libraries or any(Path(f).parent != brushes or not Path(f).name.startswith("essentials_brushes-")
                                 for f in files if f):
        raise ValueError("External files and linked libraries are unsupported. Use a self-contained scene")
    for group in bpy.data.node_groups:
        if any(n.bl_idname.startswith(("GeometryNodeImport", "GeometryNodeBake")) for n in group.nodes):
            raise ValueError("External geometry and bake nodes are unsupported")
    scene = bpy.data.scenes.get(name) if name else bpy.context.scene
    if scene is None:
        raise ValueError("Requested scene was not found")
    if scene.render.use_multiview or sum(layer.use for layer in scene.view_layers) != 1:
        raise ValueError("Use a single enabled view layer without multiview")
    if scene.compositor_effects or (scene.sequence_editor and scene.sequence_editor.strips):
        raise ValueError("Compositor effects and sequencer strips are unsupported")
    if scene.render.use_border or scene.render.use_crop_to_border:
        raise ValueError("Render borders are unsupported")
    bpy.context.window.scene = scene
    return scene


def configure(scene, request):
    render = scene.render
    render.resolution_x, render.resolution_y = request["width"], request["height"]
    render.resolution_percentage = 100
    render.pixel_aspect_x = render.pixel_aspect_y = 1
    render.film_transparent = True
    render.use_compositing = render.use_sequencer = render.use_freestyle = False
    render.use_motion_blur = render.use_stamp = render.use_render_cache = False
    render.use_auto_generate_texture_cache = render.use_texture_cache = False
    render.use_single_layer = render.use_persistent_data = False
    render.threads_mode, render.threads = "FIXED", 4
    render.filepath = str(Path.cwd() / "preview")
    image = render.image_settings
    image.media_type, image.file_format = "IMAGE", "PNG"
    image.color_mode, image.color_depth, image.color_management = "RGBA", "8", "FOLLOW_SCENE"
    render.dither_intensity = 0
    scene.display_settings.display_device = "sRGB"
    view = scene.view_settings
    view.view_transform, view.look = "Standard", "None"
    view.exposure, view.gamma = 0, 1
    view.use_curve_mapping = view.use_white_balance = False
    if request["engine"] == "workbench":
        render.engine = "BLENDER_WORKBENCH"
        scene.display.render_aa = "OFF"
        shading = scene.display.shading
        shading.light, shading.color_type = "FLAT", "MATERIAL"
        shading.show_cavity = shading.show_shadows = shading.show_xray = False
        shading.show_object_outline = shading.show_specular_highlight = False
        shading.show_backface_culling = shading.use_dof = False
    elif request["engine"] == "cycles":
        render.engine = "CYCLES"
        cycles = scene.cycles
        cycles.device, cycles.samples, cycles.seed = "CPU", 8, 0
        cycles.max_bounces = 3
        cycles.use_adaptive_sampling = cycles.use_denoising = cycles.use_animated_seed = False
        for layer in scene.view_layers:
            layer.samples = 0


def render(bpy, scene, camera):
    scene.camera = camera
    start = perf_counter()
    result = bpy.ops.render.render(write_still=False, scene=scene.name)
    if result != {"FINISHED"} or scene.camera != camera or bpy.app.autoexec_fail:
        raise RuntimeError("Blender failed to evaluate the requested camera")
    return elapsed(start)


def select_cameras(scene, names, engine):
    if not names and scene.camera is None and engine == "rust":
        return []
    cameras = [scene.objects.get(name) for name in names] if names else [scene.camera]
    if any(c is None or c.type != "CAMERA" for c in cameras):
        raise ValueError("Missing camera in the requested scene")
    return cameras


def evaluate(bpy, scene, cameras):
    if cameras:
        return render(bpy, scene, cameras[0])
    # WHY(platform): Blender requires a camera to build the render graph even when Rust frames the geometry.
    lens = bpy.data.cameras.new("Evaluation")
    camera = bpy.data.objects.new("Evaluation", lens)
    try:
        scene.collection.objects.link(camera)
        return render(bpy, scene, camera)
    finally:
        scene.camera = None
        bpy.data.objects.remove(camera, do_unlink=True)
        bpy.data.cameras.remove(lens)


def snapshot(bpy, scene, cameras, frame, index, materials=False):
    from blend_geometry import Snapshot
    captures, errors = [], []

    class CaptureEngine(bpy.types.RenderEngine):
        bl_idname = "STUDIO_CAPTURE"
        bl_label = "Studio capture"

        def render(self, graph):
            try:
                if graph.mode != "RENDER" or graph.scene_eval.frame_current != frame:
                    raise ValueError("Expected render evaluation at the requested frame")
                data = Snapshot(materials)
                settings = scene.render
                for camera in cameras:
                    data.camera(camera, graph, settings.resolution_x, settings.resolution_y)
                data.collect(graph)
                captures.append(data)
            except Exception as exc:
                # WHY(platform): Blender catches RenderEngine callback exceptions before returning to the caller.
                errors.append(exc)

    previous = scene.render.engine
    bpy.utils.register_class(CaptureEngine)
    try:
        scene.render.engine = CaptureEngine.bl_idname
        render_ms = evaluate(bpy, scene, cameras)
        if errors:
            raise errors[0]
        if len(captures) != 1:
            raise RuntimeError("Expected a single evaluated render layer")
    finally:
        scene.render.engine = previous
        bpy.utils.unregister_class(CaptureEngine)
    start = perf_counter()
    if not cameras:
        captures[0].warnings.add("No active camera. Rust uses automatic orthographic framing")
    counts = captures[0].save(Path(f"f{index}.glb"))
    return {**counts, "evaluation": "RENDER", "render_ms": render_ms, "export_ms": elapsed(start)}


def reference(bpy, scene, cameras, index):
    render_ms = export_ms = 0
    for n, camera in enumerate(cameras):
        path = Path.cwd() / f"f{index}-c{n}.png"
        if path.is_symlink() or path.exists():
            raise ValueError("Reference output already exists")
        render_ms += render(bpy, scene, camera)
        start = perf_counter()
        bpy.data.images["Render Result"].save_render(filepath=str(path), scene=scene)
        export_ms += elapsed(start)
    cycles = scene.render.engine == "CYCLES"
    warnings = ["Cycles CPU uses 8 samples and 3 bounces"] if cycles else ["Workbench flat material colors only"]
    return {"evaluation": scene.render.engine, "render_ms": render_ms, "export_ms": export_ms, "warnings": warnings}


def run(bpy, request):
    scene = select_scene(bpy, request["scene"])
    names = request["cameras"]
    if names:
        # WHY(platform): Blender camera markers otherwise override explicit camera choices at render time.
        for marker in scene.timeline_markers:
            marker.camera = None
    results = []
    for index, frame in enumerate(request["frames"] or [scene.frame_current]):
        start = perf_counter()
        scene.frame_set(frame)
        frame_set_ms = elapsed(start)
        cameras = select_cameras(scene, names, request["engine"])
        configure(scene, request)
        if request["engine"] == "rust":
            stats = snapshot(bpy, scene, cameras, frame, index, request.get("materials", False))
        else:
            stats = reference(bpy, scene, cameras, index)
        results.append({**stats, "frame": frame, "cameras": [c.name for c in cameras] or ["[Auto]"],
                        "auto_camera": not cameras,
                        "capture_ms": elapsed(start), "frame_set_ms": frame_set_ms})
    return {"engine": request["engine"], "blender": bpy.app.version_string, "scene": scene.name, "frames": results}


def write(path, data):
    with Path(path).open("x", encoding="utf8") as stream:
        json.dump(data, stream, allow_nan=False)


if __name__ == "__main__":
    import bpy
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        write("capture.json", run(bpy, read_request(Path("request.json"))))
    except Exception as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "Blender capture failed"
        write("error.json", {"error": reason[:240]})
        raise
