import bpy
import numpy as np


def _points(data):
    points = np.empty((len(data.vertices), 3), dtype=np.float32)
    data.vertices.foreach_get("co", points.ravel())
    if not np.isfinite(points).all():
        raise ValueError("Nonfinite mesh coordinates")
    return points.astype(float)


def _edges(data):
    edges = np.empty((len(data.edges), 2), dtype=np.int32)
    data.edges.foreach_get("vertices", edges.ravel())
    return edges.T


def _influences(data, bones):
    points = _points(data)
    width = np.linalg.norm(np.ptp(points, axis=0)) * 0.02
    scores = np.empty((len(points), len(bones)))
    for i, bone in enumerate(bones):
        start = np.array(bone.head_local)
        axis = np.array(bone.tail_local) - start
        offset = points - start
        t = np.clip((offset @ axis) / (axis @ axis), 0, 1)
        dist = np.linalg.norm(offset - t[:, None] * axis, axis=1)
        scores[:, i] = (dist**2 + width**2) ** -2
    nearest = scores.argmax(axis=1)
    connected = np.array([[a == b or a.parent == b or b.parent == a or a.parent == b.parent
                           for a in bones] for b in bones])
    scores *= connected[nearest]
    scores /= scores.sum(axis=1, keepdims=True)
    a, b = _edges(data)
    degree = np.maximum(np.bincount(np.concatenate([a, b]), minlength=len(points)), 1)
    passes = min(16, max(4, round(len(points) ** 0.5 / 7)))
    for _ in range(passes):
        neighbors = np.zeros_like(scores)
        np.add.at(neighbors, a, scores[b])
        np.add.at(neighbors, b, scores[a])
        scores = (scores + neighbors / degree[:, None]) / 2
    indices = np.argsort(-scores, axis=1, kind="stable")[:, :4]
    weights = np.take_along_axis(scores, indices, axis=1)
    if len(bones) > 4:
        weights -= np.partition(scores, -5, axis=1)[:, -5, None] * 0.98
    weights[weights < weights.max(axis=1, keepdims=True) * 0.0001] = 0
    return indices, weights / weights.sum(axis=1, keepdims=True)


def bind(mesh, armature):
    bones = list(armature.data.bones)
    indices, weights = _influences(mesh.data, bones)
    groups = []
    for bone in bones:
        group = mesh.vertex_groups.get(bone.name) or mesh.vertex_groups.new(name=bone.name)
        group.remove(list(range(len(indices))))
        groups.append(group)
    for vertex, (slots, row) in enumerate(zip(indices, weights)):
        for index, weight in zip(slots, row):
            if weight > 0:
                groups[index].add([vertex], weight, "REPLACE")
    mesh.data.update()


def _rotations(mesh, armature, metrics):
    rotations = np.array(
        [
            (b.matrix @ b.bone.matrix_local.inverted()).to_3x3()
            for b in (armature.pose.bones[g.name] for g in mesh.vertex_groups)
        ]
    )
    weights = np.zeros((len(mesh.data.vertices), len(rotations)))
    for v in mesh.data.vertices:
        for g in v.groups:
            weights[v.index, g.group] = g.weight
    if not np.isfinite(weights).all():
        raise ValueError("Nonfinite skin weights")
    error = float(np.max(np.abs(weights.sum(axis=1) - 1)))
    count = int(np.count_nonzero(weights, axis=1).max())
    metrics.update(
        max_weight_error=error,
        max_influences=count,
        unweighted=int(np.count_nonzero(weights.sum(axis=1) == 0)),
    )
    if error > 1e-5 or count > 4 or weights.min() < 0:
        raise ValueError("Invalid skin weights")
    return (weights @ rotations.reshape(-1, 9)).reshape(-1, 3, 3)


def _normals(points, triangles):
    a, b, c = points[triangles].transpose(1, 0, 2)
    return np.cross(b - a, c - a)


def _measure(mesh, armature, metrics):
    bpy.context.view_layer.update()
    if not any(
        m.type == "ARMATURE" and m.object == armature and m.show_viewport and m.use_vertex_groups
        for m in mesh.modifiers
    ):
        raise ValueError("Missing or disabled skin modifier")
    rotations = _rotations(mesh, armature, metrics)
    rest = _points(mesh.data)
    obj = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
    posed = _points(obj.data)
    if rest.shape != posed.shape:
        raise ValueError("Topology changed after bind")
    a, b = _edges(mesh.data)
    triangles = np.array([t.vertices[:] for t in mesh.data.loop_triangles])
    if not len(triangles):
        raise ValueError("No faces to evaluate")
    before, after = (_normals(p, triangles) for p in (rest, posed))
    lengths = np.linalg.norm(rest[a] - rest[b], axis=1)
    areas = np.linalg.norm(before, axis=1)
    if not lengths.min() or not areas.min():
        raise ValueError("Degenerate rest mesh")
    stretch = np.linalg.norm(posed[a] - posed[b], axis=1) / lengths
    area_ratio = np.linalg.norm(after, axis=1) / areas
    predicted = np.einsum("ijk,ik->ij", rotations[triangles].mean(axis=1), before)
    metrics.update(
        vertices=len(rest),
        triangles=len(areas),
        max_displacement=float(np.linalg.norm(posed - rest, axis=1).max()),
        max_strain=float(np.abs(stretch - 1).max()),
        min_edge_ratio=float(stretch.min()),
        min_area_ratio=float(area_ratio.min()),
        flips=int(np.count_nonzero((predicted * after).sum(axis=1) < 0)),
    )


def evaluate(mesh, armature):
    metrics = {}
    errors = []
    try:
        _measure(mesh, armature, metrics)
        if metrics["max_strain"] > 1 or metrics["min_edge_ratio"] < 0.25:
            errors.append("Excessive edge strain")
        if metrics["min_area_ratio"] < 0.15:
            errors.append("Triangle collapse")
        if metrics["flips"]:
            errors.append("Reversed triangles")
    except (ValueError, IndexError, KeyError, RuntimeError) as exc:
        errors.append(str(exc))
    return {"status": "FAIL" if errors else "PASS", "errors": errors, "metrics": metrics}
