from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import tempfile
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.character_studio.frames import publish, unwrap
from scripts.character_face_wrap import (
    build_facial_socket_anchors,
    compute_ellipsoid_face_normals,
    distinct_paths,
    estimate_geometric_face_landmarks,
)
from scripts.character_mesh_segment import PART_TAXONOMY, build_segmentation_plan

SANITIZATION_PIPELINE: tuple[str, ...] = (
    "transform_apply_rot_scale",
    "delete_loose_verts_and_wires",
    "remove_doubles_1e-5",
    "prune_non_manifold_gt2_faces",
    "recalc_face_normals",
    "mark_sharp_edges_35deg",
)


def resolve_qremeshify_dir(repo_root: Path) -> Path | None:
    candidate = repo_root / "tools" / "3d-pipeline" / "QRemeshify" / "QRemeshify"
    if (candidate / "lib" / "__init__.py").is_file():
        return candidate
    return None


def build_quadriflow_kwargs(target_faces: int, use_symmetry: bool = False) -> dict[str, Any]:
    return {
        "mode": "FACES",
        "target_faces": max(64, int(target_faces)),
        # WHY(platform): Blender 5.2+ requires use_mesh_symmetry in quadriflow_remesh.
        "use_mesh_symmetry": bool(use_symmetry),
        "use_preserve_sharp": True,
        "use_preserve_boundary": True,
        "preserve_attributes": False,
        "smooth_normals": True,
        "seed": 0,
    }


def build_export_kwargs(out_glb: Path, engine: str, allow_web_webp: bool = False) -> dict[str, Any]:
    img_fmt = "WEBP" if (engine == "web" and allow_web_webp) else "AUTO"
    return {
        "filepath": str(out_glb),
        "export_format": "GLB",
        "use_selection": True,
        "export_apply": True,
        "export_normals": True,
        "export_materials": "EXPORT",
        "export_image_format": img_fmt,
    }


def _select_only(bpy: Any, objs: list[Any]) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        obj.select_set(True)
    if objs:
        bpy.context.view_layer.objects.active = objs[0]


def _sanitize_mesh_object(bpy: Any, bmesh: Any, obj: Any) -> dict[str, Any]:
    _select_only(bpy, [obj])
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    for v in [v for v in bm.verts if not v.link_faces]:
        bm.verts.remove(v)
    for e in [e for e in bm.edges if e.is_wire]:
        bm.edges.remove(e)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5)
    bad_faces = [f for f in bm.faces if any(len(e.link_faces) > 2 for e in f.edges)]
    if bad_faces:
        bmesh.ops.delete(bm, geom=bad_faces, context="FACES")
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    thresh = math.radians(35.0)
    for e in bm.edges:
        if (len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thresh) or len(e.link_faces) == 1:
            e.smooth = False
    open_edges = [e for e in bm.edges if e.is_boundary]
    capped_holes = len(bmesh.ops.holes_fill(bm, edges=open_edges, sides=0).get("faces", [])) if 0 < len(open_edges) <= 48 else 0
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return {"capped_holes": capped_holes}


def _apply_segmentation_tags(bmesh: Any, obj: Any, face_labels: list[str], face_set_ids: list[int]) -> dict[str, list[int]]:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    fs_layer = bm.faces.layers.int.get(".sculpt_face_set") or bm.faces.layers.int.new(".sculpt_face_set")
    part_faces: dict[str, list[int]] = {}
    for idx, f in enumerate(bm.faces):
        if idx < len(face_labels):
            lbl = face_labels[idx]
            f[fs_layer] = int(face_set_ids[idx])
            part_faces.setdefault(lbl, []).append(idx)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return part_faces


def _run_qremeshify_ctypes(bpy: Any, bmesh: Any, part_obj: Any, qremesh_dir: Path, scale_fact: float) -> Any | None:
    parent = str(qremesh_dir.parent)
    if parent not in sys.path:
        sys.path.insert(0, parent)
    try:
        from QRemeshify.lib import Quadwild
        from QRemeshify.util import exporter, importer
    except Exception:
        return None

    with tempfile.TemporaryDirectory() as tmp:
        obj_path = Path(tmp) / f"{part_obj.name}.obj"
        bm = bmesh.new()
        bm.from_mesh(part_obj.data)
        bmesh.ops.triangulate(bm, faces=list(bm.faces))
        for e in bm.edges:
            if len(e.link_faces) == 2 and math.degrees(e.calc_face_angle(0.0)) > 35.0:
                e.smooth = False
        exporter.export_mesh(bm, str(obj_path))
        qw = Quadwild(str(obj_path))
        exporter.export_sharp_features(bm, qw.sharp_path, 35.0)
        bm.free()
        qw.remeshAndField(remesh=True, enableSharp=True, sharpAngle=35.0)
        if not qw.trace():
            return None
        qw.quadrangulate(
            True, max(0.25, min(4.0, float(scale_fact))), 0, 0.005, "LEASTSQUARES", 90, 0.0, 0.4,
            True, True, True, 0.9, True, 0.1, True, False, False, True, True, "SIMPLE", "DEFAULT",
            [3.0, 5.0, 10.0, 20.0, 30.0, 60.0, 90.0, 120.0], [0.005, 0.02, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3],
        )
        out_path = qw.output_smoothed_path if Path(qw.output_smoothed_path).is_file() else qw.output_path
        if not Path(out_path).is_file():
            return None
        new_mesh = importer.import_mesh(out_path)
        if len(new_mesh.polygons) == 0:
            return None
        new_obj = bpy.data.objects.new(f"{part_obj.name}_quadwild", new_mesh)
        bpy.context.collection.objects.link(new_obj)
        return new_obj


def _decimate_qem(bpy: Any, obj: Any, target_faces: int) -> str:
    cur = max(len(obj.data.polygons), 1)
    if cur <= target_faces:
        return "decimate_qem_skipped_under_budget"
    _select_only(bpy, [obj])
    mod = obj.modifiers.new("QEM_Decimate", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = max(0.05, min(1.0, float(target_faces) / float(cur)))
    mod.delimit = {"SHARP", "MATERIAL", "UV"}
    bpy.ops.object.modifier_apply(modifier=mod.name)
    return "decimate_qem"


def _quadriflow_with_voxel_fallback(bpy: Any, obj: Any, target_faces: int) -> str:
    _select_only(bpy, [obj])
    kwargs = build_quadriflow_kwargs(target_faces=target_faces, use_symmetry=False)
    try:
        res = bpy.ops.object.quadriflow_remesh(**kwargs)
        if "FINISHED" in res and len(obj.data.polygons) > 0:
            return "quadriflow_remesh"
    except Exception:
        pass
    try:
        mod = obj.modifiers.new("VoxelCleanup", "REMESH")
        mod.mode = "VOXEL"
        max_dim = max(obj.dimensions.x, obj.dimensions.y, obj.dimensions.z, 0.05)
        mod.voxel_size = max_dim / 96.0
        bpy.ops.object.modifier_apply(modifier=mod.name)
        res2 = bpy.ops.object.quadriflow_remesh(**kwargs)
        if "FINISHED" in res2:
            return "voxel_then_quadriflow"
    except Exception:
        pass
    return _decimate_qem(bpy, obj, target_faces)


def _apply_reproj_normals_uv(bpy: Any, bmesh: Any, target: Any, source: Any, unwrap_uv: bool) -> None:
    _select_only(bpy, [target])
    sw = target.modifiers.new("HighPolyShrinkwrap", "SHRINKWRAP")
    sw.wrap_method = "NEAREST_SURFACEPOINT"
    sw.target = source
    bpy.ops.object.modifier_apply(modifier=sw.name)

    dt = target.modifiers.new("CustomNormalTransfer", "DATA_TRANSFER")
    dt.object = source
    dt.use_loop_data = True
    dt.data_types_loops = {"CUSTOM_NORMAL"}
    dt.loop_mapping = "POLYINTERP_NEAREST"
    bpy.ops.object.modifier_apply(modifier=dt.name)

    if unwrap_uv:
        bm = bmesh.new()
        bm.from_mesh(target.data)
        seam_thresh = math.radians(60.0)
        for e in bm.edges:
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > seam_thresh:
                e.seam = True
        bm.to_mesh(target.data)
        bm.free()
        if not target.data.uv_layers:
            target.data.uv_layers.new(name="UVMap")
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        unwrap(bpy)


def _polish_face_normals(obj: Any, tilt_deg: float = 10.0, strength: float = 0.72) -> None:
    mesh = obj.data
    positions = [(float(v.co.x), float(v.co.y), float(v.co.z)) for v in mesh.vertices]
    raw_normals = [(float(v.normal.x), float(v.normal.y), float(v.normal.z)) for v in mesh.vertices]
    if not positions:
        return
    ellipsoid_normals = compute_ellipsoid_face_normals(positions, raw_normals=raw_normals, tilt_deg=tilt_deg, strength=strength)
    try:
        mesh.normals_split_custom_set_from_vertices(ellipsoid_normals)
    except Exception:
        pass


def execute_blender_job(job_path: Path) -> dict[str, Any]:
    import bmesh
    import bpy

    job = json.loads(job_path.read_text(encoding="utf-8"))
    in_path = Path(job["input_mesh"])
    out_glb = Path(job["output_glb"])
    outputs = [Path(job[k]) for k in ("output_glb", "landmarks_out", "report_out") if job.get(k)]
    distinct_paths([in_path, job_path], outputs)
    repo_root = Path(job["repo_root"])
    engine = str(job.get("engine") or "godot")
    profile = str(job.get("profile") or "stylized_humanoid")
    target_tris = int(job.get("target_tris") or 24000)
    stage = str(job.get("stage") or "run-all")
    allow_qremeshify = bool(job.get("use_qremeshify", True)) and stage in ("retopo", "run-all")
    do_retopo = stage in ("retopo", "run-all")
    do_face_polish = stage in ("face-polish", "run-all")
    allow_web_webp = bool(job.get("allow_web_webp", False))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    if in_path.suffix.lower() == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(in_path))
    else:
        bpy.ops.import_scene.gltf(filepath=str(in_path))

    mesh_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and len(o.data.polygons) > 0]
    if not mesh_objs:
        raise ValueError(f"No mesh objects found in {in_path}")

    review = job.get("review_dir")
    publish(review, "source", mesh_objs)
    _select_only(bpy, mesh_objs)
    if len(mesh_objs) > 1:
        bpy.ops.object.join()
    work_obj = bpy.context.view_layer.objects.active
    tri_before = sum(max(1, len(p.vertices) - 2) for p in work_obj.data.polygons)
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    sanitize_stats = _sanitize_mesh_object(bpy, bmesh, work_obj)

    bm_tris = bmesh.new()
    bm_tris.from_mesh(work_obj.data)
    bmesh.ops.triangulate(bm_tris, faces=list(bm_tris.faces))
    bm_tris.to_mesh(work_obj.data)
    bm_tris.free()
    positions = [(float(v.co.x), float(v.co.y), float(v.co.z)) for v in work_obj.data.vertices]
    faces = [(int(p.vertices[0]), int(p.vertices[1]), int(p.vertices[2])) for p in work_obj.data.polygons]

    seg = build_segmentation_plan(positions, faces, profile=profile, target_tris=target_tris)
    part_faces = _apply_segmentation_tags(bmesh, work_obj, seg["face_labels"], seg["face_set_ids"])

    src_mesh = work_obj.data.copy()
    src_obj = bpy.data.objects.new("HighPolySource", src_mesh)
    bpy.context.collection.objects.link(src_obj)
    qremesh_dir = resolve_qremeshify_dir(repo_root) if allow_qremeshify else None

    part_reports: dict[str, dict[str, Any]] = {}
    output_objs: list[Any] = []
    for part_name, f_indices in part_faces.items():
        part_mesh = src_mesh.copy()
        part_obj = bpy.data.objects.new(f"Part_{part_name}", part_mesh)
        bpy.context.collection.objects.link(part_obj)
        bm_p = bmesh.new()
        bm_p.from_mesh(part_obj.data)
        keep_set = set(f_indices)
        bm_p.faces.ensure_lookup_table()
        drop_faces = [f for idx, f in enumerate(bm_p.faces) if idx not in keep_set]
        bmesh.ops.delete(bm_p, geom=drop_faces, context="FACES")
        drop_verts = [v for v in bm_p.verts if not v.link_faces]
        for v in drop_verts:
            bm_p.verts.remove(v)
        bm_p.to_mesh(part_obj.data)
        bm_p.free()
        part_obj.data.update()

        meta = PART_TAXONOMY[part_name]
        strategy = str(meta["strategy"])
        t_faces = int(seg["parts"][part_name]["target_faces"])
        method_used = strategy
        if strategy == "preserve_model_first" or not do_retopo or (part_mesh.uv_layers.active and len(part_mesh.polygons) <= t_faces):
            if (part_name in ("head_skin", "face_zone")) and do_face_polish:
                _polish_face_normals(part_obj)
            method_used = "preserve_model_first_ellipsoid_normals" if do_face_polish else "segment_only_preserve"
        elif strategy in ("quad_feature", "quad_organic"):
            if strategy == "quad_feature" and len(part_obj.data.polygons) > 50000:
                _decimate_qem(bpy, part_obj, 25000)
            qw_obj = _run_qremeshify_ctypes(bpy, bmesh, part_obj, qremesh_dir, 1.0) if (strategy == "quad_feature" and qremesh_dir) else None
            if qw_obj is not None:
                for mat in part_obj.data.materials:
                    qw_obj.data.materials.append(mat)
                bpy.data.objects.remove(part_obj, do_unlink=True)
                part_obj = qw_obj
                method_used = "qremeshify_quadwild_bimdf"
            else:
                method_used = _quadriflow_with_voxel_fallback(bpy, part_obj, t_faces)
            _apply_reproj_normals_uv(bpy, bmesh, part_obj, src_obj, unwrap_uv=True)
        else:
            method_used = _decimate_qem(bpy, part_obj, t_faces)
            _apply_reproj_normals_uv(bpy, bmesh, part_obj, src_obj, unwrap_uv=False)

        output_objs.append(part_obj)
        publish(review, part_name, output_objs)
        part_reports[part_name] = {
            "strategy": strategy,
            "method_used": method_used,
            "faces_after": len(part_obj.data.polygons),
        }

    head_positions = [
        (float(v.co.x), float(v.co.y), float(v.co.z))
        for obj_i in output_objs
        if ("head_skin" in obj_i.name or "face_zone" in obj_i.name)
        for v in obj_i.data.vertices
    ] or positions
    landmarks_3d = estimate_geometric_face_landmarks(head_positions)
    socket_anchors = build_facial_socket_anchors(landmarks_3d)

    bpy.data.objects.remove(work_obj, do_unlink=True)
    bpy.data.objects.remove(src_obj, do_unlink=True)
    _select_only(bpy, output_objs)
    tri_after = sum(max(1, len(p.vertices) - 2) for o in output_objs for p in o.data.polygons)
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    publish(review, "candidate", output_objs)
    export = bpy.ops.export_scene.gltf(**build_export_kwargs(out_glb, engine=engine, allow_web_webp=allow_web_webp))
    if "FINISHED" not in export:
        raise RuntimeError("GLB export cancelled")

    report = {
        "schema_version": "1.0.0",
        "engine": engine,
        "profile": profile,
        "tri_before": tri_before,
        "tri_after": tri_after,
        "sanitization": sanitize_stats,
        "qremeshify_available": qremesh_dir is not None,
        "protected_eye_faces_count": len(seg["protected_eye_faces"]),
        "parts": part_reports,
        "socket_anchors": socket_anchors,
        "output_glb": str(out_glb),
    }
    if job.get("landmarks_out"):
        Path(job["landmarks_out"]).write_text(json.dumps(socket_anchors, indent=2) + "\n", encoding="utf-8")
    if job.get("report_out"):
        Path(job["report_out"]).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    argv = sys.argv
    if "--" not in argv:
        return 2
    args = argv[argv.index("--") + 1 :]
    if not args:
        return 2
    execute_blender_job(Path(args[0]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
