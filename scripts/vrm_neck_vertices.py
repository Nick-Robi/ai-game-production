import math
from typing import Any, Mapping


def inline_vertices(vertices: Any) -> list[dict[str, Any]]:
    if not isinstance(vertices, list):
        raise ValueError("vertex list expected")
    for index, vertex in enumerate(vertices):
        if not isinstance(vertex, Mapping):
            raise ValueError(f"vertex {index} must be an object")
        for key in ("xyz_m", "normal_xyz"):
            vector = vertex.get(key)
            if not isinstance(vector, (list, tuple)) or len(vector) != 3:
                raise ValueError(f"vertex {index} requires three components for {key}")
            if any(type(x) not in (int, float) or not math.isfinite(x) for x in vector):
                raise ValueError(f"vertex {index} requires finite {key}")
        weights = vertex.get("weights", {})
        if not isinstance(weights, Mapping) or any(type(x) not in (int, float) or not math.isfinite(x) for x in weights.values()):
            raise ValueError(f"vertex {index} requires finite weights")
    return [dict(vertex) for vertex in vertices]
