from math import isfinite, sqrt

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

import uv_metrics


def _validate(obj, label):
    if getattr(obj, "type", None) != "MESH" or obj.mode != "OBJECT" or not obj.data.polygons:
        raise ValueError(f"{label} requires a nonempty mesh in Object Mode")


class _Surface:
    def __init__(self, obj):
        mesh = obj.data
        self.mesh = mesh
        world = obj.matrix_world
        self.points = [world @ v.co for v in mesh.vertices]
        if not self.points or not all(isfinite(c) for p in self.points for c in p):
            raise ValueError("empty or nonfinite geometry")
        self.low = Vector(tuple(min(p[i] for p in self.points) for i in range(3)))
        self.high = Vector(tuple(max(p[i] for p in self.points) for i in range(3)))
        self.diagonal = (self.high - self.low).length
        if not isfinite(self.diagonal) or self.diagonal <= 0 or not world.determinant():
            raise ValueError("collapsed mesh or transform")
        normal_matrix = world.to_3x3().inverted().transposed()
        self.normals = [(normal_matrix @ n.vector).normalized() for n in mesh.corner_normals]
        self.faces = [tuple(t.vertices) for t in mesh.loop_triangles]
        if not self.faces:
            raise ValueError("empty surface")
        for i in range(len(self.faces)):
            a, b, c = self.triangle(i)
            if (b - a).cross(c - a).length <= self.diagonal ** 2 * 1e-14:
                raise ValueError("collapsed triangle")
        self.tree = BVHTree.FromPolygons(self.points, self.faces, all_triangles=True)

    def triangle(self, index):
        return tuple(self.points[i] for i in self.faces[index])

    def nearest(self, point):
        hit, _, index, distance = self.tree.find_nearest(point)
        if hit is None or not isfinite(distance):
            raise ValueError("surface query outside numeric range")
        return hit, index, distance

    def shading(self, index, point):
        normals = [self.normals[i] for i in self.mesh.loop_triangles[index].loops]
        return barycentric_transform(point, *self.triangle(index), *normals).normalized()


def _measure(origin, target, scale):
    peak = total = agreement = 0.0
    for point in origin.points:
        distance = target.nearest(point)[2]
        peak = max(peak, distance)
        total += distance ** 2
    for i in range(len(origin.faces)):
        a, b, c = origin.triangle(i)
        center = (a + b + c) / 3
        hit, index, distance = target.nearest(center)
        peak = max(peak, distance)
        total += distance ** 2
        agreement += origin.shading(i, center).dot(target.shading(index, hit))
    return {
        "max": peak / scale,
        "rms": sqrt(total / (len(origin.points) + len(origin.faces))) / scale,
        "normal_cosine": min(1.0, agreement / len(origin.faces)),
    }


def _silhouette(source, candidate, axis):
    direction = Vector((0, 0, 0))
    direction[axis] = 1
    start = (source.high + source.low) / 2 - direction * source.diagonal
    side, up = (axis + 1) % 3, (axis + 2) % 3
    step = source.diagonal / 128
    intersection = union = 0
    for x in range(128):
        ray = start.copy()
        ray[side] += (x - 63.5) * step
        for y in range(128):
            ray[up] = start[up] + (y - 63.5) * step
            a = source.tree.ray_cast(ray, direction)[0] is not None
            b = candidate.tree.ray_cast(ray, direction)[0] is not None
            intersection += a and b
            union += a or b
    return intersection / union if union else 0.0


def _topology(mesh):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        return {
            "nonmanifold_edges": sum(not e.is_manifold for e in bm.edges),
            "nonmanifold_vertices": sum(not v.is_manifold for v in bm.verts),
            "winding_errors": sum(e.is_manifold and not e.is_contiguous for e in bm.edges),
            "quad_ratio": sum(len(f.verts) == 4 for f in bm.faces) / len(bm.faces),
            "high_valence": sum(len(v.link_edges) > 6 for v in bm.verts),
            "regular_ratio": sum(len(v.link_edges) == 4 for v in bm.verts) / len(bm.verts),
        }
    finally:
        bm.free()


def _audit(source, candidate, metrics):
    _validate(source, "source")
    _validate(candidate, "candidate")
    graph = bpy.context.evaluated_depsgraph_get()
    reference = _Surface(source.evaluated_get(graph))
    result = _Surface(candidate.evaluated_get(graph))
    metrics.update(_topology(result.mesh))
    metrics["source_diagonal"] = reference.diagonal
    metrics["source_to_candidate"] = _measure(reference, result, reference.diagonal)
    metrics["candidate_to_source"] = _measure(result, reference, reference.diagonal)
    metrics["silhouette_iou"] = [_silhouette(reference, result, i) for i in range(3)]
    metrics.update(uv_metrics.audit(result.mesh, result.points))


def _errors(metrics):
    errors = [key for key in ("nonmanifold_edges", "nonmanifold_vertices", "winding_errors",
                              "uv_overlap_pairs", "uncut_marked_seams") if metrics[key]]
    if metrics["quad_ratio"] < 0.8 or metrics["high_valence"]:
        errors.append("quad flow")
    if min(metrics["silhouette_iou"]) < 0.95:
        errors.append("silhouette IoU")
    for key in ("source_to_candidate", "candidate_to_source"):
        values = metrics[key]
        if values["max"] > 0.02 or values["rms"] > 0.005:
            errors.append(key + " deviation")
        if values["normal_cosine"] < 0.95:
            errors.append(key + " shading")
    if metrics["uv_max_anisotropy"] > 4 or metrics["uv_density_ratio"] > 4:
        errors.append("UV distortion")
    return errors


def _finite(value):
    if isinstance(value, dict):
        return all(_finite(v) for v in value.values())
    if isinstance(value, list):
        return all(isfinite(v) for v in value)
    return isfinite(value)


def compare(source, candidate):
    metrics = {}
    try:
        _audit(source, candidate, metrics)
        errors = _errors(metrics)
    except (ValueError, ArithmeticError, RuntimeError) as exc:
        errors = [str(exc)]
    if not _finite(metrics):
        return {"status": "FAIL", "errors": ["nonfinite measurement"], "metrics": {}}
    return {"status": "FAIL" if errors else "PASS", "errors": errors, "metrics": metrics}


def _project(reference, cage):
    surface = _Surface(cage)
    points = surface.points
    limits = [reference.diagonal * 0.02] * len(points)
    for edge in cage.data.edges:
        a, b = edge.vertices
        radius = (points[a] - points[b]).length / 5
        if edge.use_seam or edge.use_edge_sharp:
            radius = 0
        limits[a] = min(limits[a], radius)
        limits[b] = min(limits[b], radius)
    projected = points.copy()
    for i, point in enumerate(points):
        hit, _, distance = reference.nearest(point)
        if 0 < distance <= limits[i]:
            projected[i] = hit
    for i, (u, v, w) in enumerate(surface.faces):
        a, b, c = surface.triangle(i)
        normal = (b - a).cross(c - a)
        after = (projected[v] - projected[u]).cross(projected[w] - projected[u])
        if normal.dot(after) < 0.5 * normal.length_squared:
            raise ValueError("projection would fold or collapse a face")
    inverse = cage.matrix_world.inverted()
    for i, vertex in enumerate(cage.data.vertices):
        if projected[i] is not points[i]:
            vertex.co = inverse @ projected[i]
    cage.data.update()


def _chart_edges(mesh):
    first = {}
    for face in mesh.polygons:
        normal = face.normal
        axis = max(range(3), key=lambda i: abs(normal[i]))
        chart = axis, normal[axis] > 0
        for index in face.loop_indices:
            edge = mesh.edges[mesh.loops[index].edge_index]
            if first.setdefault(edge.index, chart) != chart or edge.use_edge_sharp:
                edge.use_seam = True


def _unwrap(obj, repair):
    _chart_edges(obj.data)
    layer = obj.data.uv_layers.new(name="Studio UV", do_init=False)
    if layer is None:
        raise ValueError("No free UV channel")
    obj.data.uv_layers.active = layer
    view = bpy.context.view_layer
    active = view.objects.active
    selected = list(bpy.context.selected_objects)
    try:
        for item in selected:
            item.select_set(False)
        obj.select_set(True)
        view.objects.active = obj
        _solve_uv()
        if repair:
            obj["studio_extra_cuts"] = uv_metrics.isolate_distortion(obj.data, obj.matrix_world)
            if obj["studio_extra_cuts"]:
                _solve_uv()
    finally:
        if obj.mode == "EDIT":
            bpy.ops.object.mode_set(mode="OBJECT")
        obj.select_set(False)
        for item in selected:
            item.select_set(True)
        view.objects.active = active


def _solve_uv():
    try:
        if bpy.ops.object.mode_set(mode="EDIT") != {"FINISHED"}:
            raise ValueError("could not edit cage copy")
        bpy.ops.mesh.reveal()
        bpy.ops.mesh.select_all(action="SELECT")
        if bpy.ops.uv.unwrap(method="ANGLE_BASED", correct_aspect=False, margin=0.01) != {"FINISHED"}:
            raise ValueError("unwrap failed")
    finally:
        if bpy.context.mode == "EDIT_MESH":
            bpy.ops.object.mode_set(mode="OBJECT")


def _transfer(reference, obj):
    mesh = obj.data
    world = obj.matrix_world
    local_normal = world.to_3x3().transposed()
    to_world = local_normal.inverted()
    normals = []
    for face in mesh.polygons:
        axis = (to_world @ face.normal).normalized()
        for loop in face.loop_indices:
            original = mesh.corner_normals[loop].vector.copy()
            co = world @ mesh.vertices[mesh.loops[loop].vertex_index].co
            hit, index, distance = reference.nearest(co)
            normal = reference.shading(index, hit)
            if distance > reference.diagonal * 0.02 or normal.dot(axis) < 0.5:
                normals.append(original)
            else:
                normals.append((local_normal @ normal).normalized())
    for face in mesh.polygons:
        face.use_smooth = True
    mesh.normals_split_custom_set(normals)
    mesh.update()


def prepare(source, cage, *, new_uv=False, transfer=False):
    _validate(cage, "artist cage")
    _validate(source, "source")
    if bpy.context.mode != "OBJECT" or cage.data.shape_keys or cage.modifiers:
        raise ValueError("use Object Mode and a static cage without shape keys or modifiers")
    graph = bpy.context.evaluated_depsgraph_get()
    reference = _Surface(source.evaluated_get(graph))
    obj = cage.copy()
    obj.data = cage.data.copy()
    try:
        obj.animation_data_clear()
        obj.constraints.clear()
        obj.parent = None
        obj.matrix_world = cage.matrix_world.copy()
        obj.hide_viewport = obj.hide_select = False
        bpy.context.scene.collection.objects.link(obj)
        bpy.context.view_layer.update()
        _project(reference, obj)
        if new_uv or not obj.data.uv_layers:
            _unwrap(obj, new_uv)
        if transfer:
            _transfer(reference, obj)
        return obj
    except Exception:
        mesh = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(mesh)
        raise
