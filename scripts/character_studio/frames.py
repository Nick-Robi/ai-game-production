import os
from pathlib import Path
import re
import time
import uuid

if __package__:
    from . import uv_metrics
else:
    import uv_metrics


def publish(folder, label, objects):
    if not folder:
        return
    import bpy
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    stem = f"{time.time_ns()}-{re.sub('[^A-Za-z0-9_-]', '_', label)}-{uuid.uuid4().hex[:8]}"
    path = root / (stem + ".ply")
    part = root / ("." + stem + ".ply")
    selected = bpy.context.selected_objects[:]
    active = bpy.context.view_layer.objects.active
    try:
        bpy.ops.object.select_all(action="DESELECT")
        for obj in objects:
            obj.select_set(True)
            if not obj.select_get():
                raise ValueError(f"Cannot preview hidden mesh {obj.name}")
        result = bpy.ops.wm.ply_export(filepath=str(part), export_selected_objects=True, export_uv=False,
                                       export_normals=True, export_triangulated_mesh=False, apply_modifiers=True)
        if "FINISHED" not in result or not part.is_file():
            raise RuntimeError("Failed to export preview")
        os.replace(part, path)
    finally:
        bpy.ops.object.select_all(action="DESELECT")
        for obj in selected:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = active


def pending(folder, seen):
    for path in sorted(Path(folder).glob("*.ply")):
        if re.fullmatch(r"[0-9]+-[a-zA-Z0-9_-]+-[a-f0-9]{8}\.ply", path.name) and path.name not in seen:
            if path.is_file() and not path.is_symlink() and path.resolve().parent == Path(folder).resolve():
                return path
    return None


def unwrap(bpy):
    try:
        if "FINISHED" not in bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.01):
            raise RuntimeError("UV unwrap cancelled")
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")

    obj = bpy.context.active_object
    metrics = uv_metrics.audit(obj.data, [obj.matrix_world @ v.co for v in obj.data.vertices])
    if (metrics["uv_overlap_pairs"] or metrics["uncut_marked_seams"]
            or metrics["uv_max_anisotropy"] > 4 or metrics["uv_density_ratio"] > 4):
        raise ValueError(f"Unusable unwrap. Revise artist seams before export: {metrics}")
