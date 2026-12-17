from collections import Counter
from statistics import median
from math import isfinite, sqrt


def _intersect(a, b):
    for tri in (a, b):
        for i, (x, y) in enumerate(tri):
            u, v = tri[i - 1]
            nx, ny = y - v, u - x
            left = [nx * s + ny * t for s, t in a]
            right = [nx * s + ny * t for s, t in b]
            overlap = min(max(left), max(right)) - max(min(left), min(right))
            if overlap <= 1e-8 * (abs(nx) + abs(ny)):
                return False
    return True


def _overlaps(triangles):
    spans = []
    for tri in triangles:
        x, y = zip(*tri)
        spans.append((min(x), max(x), min(y), max(y), tri))
    active = []
    count = 0
    for start, end, low, high, tri in sorted(spans):
        active = [entry for entry in active if entry[0] > start]
        for _, bottom, top, other in active:
            if high > bottom and top > low and _intersect(tri, other):
                count += 1
                if count >= 100:
                    return count
        active.append((end, low, high, tri))
    return count


def _seams(mesh, coords):
    first = {}
    cuts = set()
    continuous = 0
    for face in mesh.polygons:
        indices = face.loop_indices
        for i, index in enumerate(indices):
            following = indices[(i + 1) % len(indices)]
            loop = mesh.loops[index]
            edge = mesh.edges[loop.edge_index]
            pair = coords[index], coords[following]
            if edge.vertices[0] != loop.vertex_index:
                pair = pair[::-1]
            if edge.index in first:
                if first[edge.index] != pair:
                    cuts.add(edge.index)
                elif edge.use_seam:
                    continuous += 1
            first[edge.index] = pair
    return {
        "marked_seams": sum(e.use_seam for e in mesh.edges),
        "uv_cuts": len(cuts),
        "uncut_marked_seams": continuous,
        "unmarked_cuts": sum(not mesh.edges[i].use_seam for i in cuts),
    }


def _stretch(points, uv):
    a, b, c = points
    (u, v), (x, y), (s, t) = uv
    x, y, s, t = x - u, y - v, s - u, t - v
    determinant = abs(x * t - y * s)
    p, q = b - a, c - a
    area = p.cross(q).length
    if determinant <= 1e-14 or area == 0:
        raise ValueError("collapsed UV or surface triangle")
    du, dv = p * t - q * y, q * x - p * s
    trace = (du.length_squared + dv.length_squared) / (area * determinant)
    return (trace + sqrt(max(0, trace * trace - 4))) / 2, sqrt(determinant / area)


def audit(mesh, points):
    layer = mesh.uv_layers.active
    if not layer:
        raise ValueError("missing active UV map")
    coords = [tuple(item.vector) for item in layer.uv]
    if not all(isfinite(axis) for pair in coords for axis in pair):
        raise ValueError("nonfinite UV")
    triangles, stretches, densities = [], [], []
    for tri in mesh.loop_triangles:
        uv = tuple(coords[i] for i in tri.loops)
        stretch, density = _stretch([points[i] for i in tri.vertices], uv)
        triangles.append(uv)
        stretches.append(stretch)
        densities.append(density)
    return {
        **_seams(mesh, coords),
        "uv_overlap_pairs": _overlaps(triangles),
        "uv_max_anisotropy": max(stretches),
        "uv_density_ratio": max(densities) / min(densities),
    }

def isolate_distortion(mesh, world):
    uv = mesh.uv_layers.active.uv
    samples = []
    bad = set()
    for tri in mesh.loop_triangles:
        try:
            ratio, density = _stretch([world @ mesh.vertices[i].co for i in tri.vertices],
                                      [uv[i].vector for i in tri.loops])
            samples.append((tri.polygon_index, ratio, density))
        except ValueError:
            bad.add(tri.polygon_index)
    if not samples:
        return 0
    typical = median(item[2] for item in samples)
    bad.update(index for index, ratio, density in samples if ratio > 4 or not typical / 2 <= density <= typical * 2)
    if len(bad) > len(mesh.polygons) * 0.1:
        return 0
    sides = Counter(mesh.loops[i].edge_index for face in bad for i in mesh.polygons[face].loop_indices)
    added = 0
    for index, count in sides.items():
        edge = mesh.edges[index]
        if count == 1 and not edge.use_seam:
            edge.use_seam = True
            added += 1
    return added
