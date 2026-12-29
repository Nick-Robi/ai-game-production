from __future__ import annotations

import math
from typing import Any, Mapping, Sequence


def box_charts(vertices: Sequence[tuple[float, float, float]], polys: list[list[int]], faces: list[tuple[int, int, int]]):
    side = math.ceil(math.sqrt(len(polys)))
    triangles = []
    offset = 0
    for index, polygon in enumerate(polys):
        first = faces[offset]
        origin, right, opposite = (vertices[v] for v in first)
        width = math.dist(origin, right)
        height = math.dist(right, opposite)
        scale = 0.9 / (side * max(width, height))
        base_u = (index % side + 0.05) / side
        base_v = (index // side + 0.05) / side
        x_axis = [(r - o) / width for r, o in zip(right, origin)]
        chart = {}
        for vertex in polygon:
            delta = [x - o for x, o in zip(vertices[vertex], origin)]
            u = sum(d * x for d, x in zip(delta, x_axis))
            v = math.sqrt(max(0, sum(d * d for d in delta) - u * u))
            chart[vertex] = (base_u + u * scale, base_v + v * scale)
        for face in faces[offset:offset + len(polygon) - 2]:
            triangles.append(tuple(chart[v] for v in face))
        offset += len(polygon) - 2
    return triangles


def export_mesh_to_bpy(mesh: Mapping[str, Any], name: str | None = None) -> Any:
    import bpy
    bmesh_data = bpy.data.meshes.new(name or str(mesh.get("part_id", "parametric_part")))
    bmesh_data.from_pydata(list(mesh["vertices"]), [], list(mesh["faces"]))
    if mesh.get("corner_uvs"):
        layer = bmesh_data.uv_layers.new(name="UVMap")
        for polygon, chart in zip(bmesh_data.polygons, mesh["corner_uvs"], strict=True):
            for loop, uv in zip(polygon.loop_indices, chart, strict=True):
                layer.data[loop].uv = uv
    bmesh_data.update()
    obj = bpy.data.objects.new(bmesh_data.name, bmesh_data)
    bpy.context.collection.objects.link(obj)
    return obj
