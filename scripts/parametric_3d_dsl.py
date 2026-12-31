from __future__ import annotations

import ast
from collections import Counter
import math

if __package__:
    from .character_studio.primitive_uv import box_charts, export_mesh_to_bpy
else:
    from character_studio.primitive_uv import box_charts, export_mesh_to_bpy
from typing import Any, Mapping, Sequence

FORBIDDEN_RAW_NAMES = frozenset({"vertices", "verts", "faces", "triangles", "indices", "raw_mesh"})
FORBIDDEN_RAW_CALLS = frozenset({"from_pydata", "from_mesh"})
ALLOWED_PRIMITIVES = frozenset({"hair_lock", "beret", "eyelash_ribbon", "accessory_box", "strap_ribbon"})
ALLOWED_BUILDER_NAMES = frozenset({"build_hair_lock", "build_beret", "build_eyelash_ribbon", "build_accessory_box", "build_strap_ribbon"})
MAX_NUMERIC_3TUPLE_SEQ = 8
REQUIRED_PRIMITIVE_FIELDS: dict[str, tuple[str, ...]] = {
    "hair_lock": ("bezier_ctrl_pts_4", "width_profile_3", "thickness_mm", "twist_deg"),
    "beret": ("center_xyz", "radii_xyz", "tilt_deg_xyz", "rim_band_mm"),
    "eyelash_ribbon": ("ctrl_pts_4", "width_mm", "wing_flare_mm"),
    "accessory_box": ("center_xyz", "half_extents_xyz", "rot_deg_xyz", "chamfer_mm"),
    "strap_ribbon": ("ctrl_pts_4", "width_mm", "thickness_mm"),
}
Vec3 = tuple[float, float, float]


def _is_finite_num(val: Any) -> bool: return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))
def _is_numeric_3tuple(val: Any) -> bool: return isinstance(val, (list, tuple)) and len(val) == 3 and all(_is_finite_num(x) for x in val)
def _is_numeric_3tuple_ast(node: ast.AST) -> bool: return isinstance(node, (ast.Tuple, ast.List)) and len(node.elts) == 3 and all(_is_numeric_ast(e) for e in node.elts)


def _is_numeric_ast(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return isinstance(node.value, (int, float)) and not isinstance(node.value, bool)
    return isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)) and _is_numeric_ast(node.operand)


def lint_recipe_source(source_text: str) -> dict[str, Any]:
    if not isinstance(source_text, str) or not source_text.strip():
        return {"valid": False, "errors": ["Recipe source must be a non-empty string"], "primitive_calls": 0}
    try:
        tree = ast.parse(source_text)
    except SyntaxError as exc:
        return {"valid": False, "errors": [f"Syntax error at line {exc.lineno}: {exc.msg}"], "primitive_calls": 0}
    errors: list[str] = []
    primitive_calls = 0
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        if isinstance(node, ast.Name) and node.id.lower() in FORBIDDEN_RAW_NAMES:
            errors.append(f"Line {line}: forbidden raw mesh identifier '{node.id}'")
        elif isinstance(node, ast.Attribute) and (node.attr.lower() in FORBIDDEN_RAW_NAMES or node.attr.lower() in FORBIDDEN_RAW_CALLS):
            errors.append(f"Line {line}: forbidden raw mesh attribute '{node.attr}'")
        elif isinstance(node, ast.keyword) and node.arg and node.arg.lower() in FORBIDDEN_RAW_NAMES:
            errors.append(f"Line {line}: forbidden raw mesh keyword '{node.arg}'")
        elif isinstance(node, ast.Dict):
            for k in node.keys:
                if isinstance(k, ast.Constant) and isinstance(k.value, str) and k.value.lower() in FORBIDDEN_RAW_NAMES:
                    errors.append(f"Line {line}: forbidden raw mesh dict key '{k.value}'")
        elif isinstance(node, (ast.List, ast.Tuple)):
            tri_count = sum(1 for elt in node.elts if _is_numeric_3tuple_ast(elt))
            if tri_count > MAX_NUMERIC_3TUPLE_SEQ:
                errors.append(f"Line {line}: numeric 3-tuple sequence length {tri_count} exceeds limit {MAX_NUMERIC_3TUPLE_SEQ}")
        elif isinstance(node, ast.Call):
            fn = node.func
            fn_name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
            if fn_name in ALLOWED_BUILDER_NAMES:
                primitive_calls += 1
    return {"valid": len(errors) == 0, "errors": errors, "primitive_calls": primitive_calls}


def _scan_raw_json(obj: Any, path: str, errors: list[str]) -> None:
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            key_s = str(k)
            if key_s.lower() in FORBIDDEN_RAW_NAMES:
                errors.append(f"{path}.{key_s}: forbidden raw mesh key '{key_s}'")
            _scan_raw_json(v, f"{path}.{key_s}", errors)
    elif isinstance(obj, (list, tuple)):
        tri_count = sum(1 for item in obj if _is_numeric_3tuple(item))
        if tri_count > MAX_NUMERIC_3TUPLE_SEQ:
            errors.append(f"{path}: numeric 3-tuple array length {tri_count} exceeds limit {MAX_NUMERIC_3TUPLE_SEQ}")
        for idx, item in enumerate(obj):
            _scan_raw_json(item, f"{path}[{idx}]", errors)


def _validate_primitive_spec(spec: Any, path: str, errors: list[str]) -> None:
    if not isinstance(spec, Mapping):
        errors.append(f"{path}: primitive entry must be an object")
        return
    ptype = spec.get("primitive")
    if not isinstance(ptype, str) or ptype not in ALLOWED_PRIMITIVES:
        errors.append(f"{path}: unknown primitive type {ptype!r}; expected one of {sorted(ALLOWED_PRIMITIVES)}")
        return
    for field in REQUIRED_PRIMITIVE_FIELDS[ptype]:
        if field not in spec:
            errors.append(f"{path}: missing required parameter '{field}' for '{ptype}'")
            continue
        val = spec[field]
        if field.endswith("_4") and (not isinstance(val, (list, tuple)) or len(val) != 4 or not all(_is_numeric_3tuple(p) for p in val)):
            errors.append(f"{path}.{field}: must be 4 finite 3D control points")
        elif (field.endswith("_3") or field.endswith("_xyz")) and not _is_numeric_3tuple(val):
            errors.append(f"{path}.{field}: must be a finite 3-tuple")
        elif not (field.endswith("_4") or field.endswith("_3") or field.endswith("_xyz")) and not _is_finite_num(val):
            errors.append(f"{path}.{field}: must be a finite number")


def validate_recipe_dict(recipe: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(recipe, Mapping):
        return {"valid": False, "errors": ["Recipe must be a JSON object"], "primitive_count": 0}
    errors: list[str] = []
    _scan_raw_json(recipe, "$", errors)
    if "primitive" in recipe and "primitives" in recipe:
        errors.append("Ambiguous recipe with both primitive and primitives")
    if "primitives" in recipe:
        prims = recipe["primitives"]
        if not isinstance(prims, list) or not prims:
            errors.append("$.primitives: must be a non-empty list of typed primitives")
            return {"valid": False, "errors": errors, "primitive_count": 0}
        for idx, item in enumerate(prims):
            _validate_primitive_spec(item, f"$.primitives[{idx}]", errors)
        return {"valid": len(errors) == 0, "errors": errors, "primitive_count": len(prims)}
    if "primitive" in recipe:
        _validate_primitive_spec(recipe, "$", errors)
        return {"valid": len(errors) == 0, "errors": errors, "primitive_count": 1}
    errors.append("$: recipe must declare 'primitives' list or a typed 'primitive'")
    return {"valid": False, "errors": errors, "primitive_count": 0}


def _v_add(a: Vec3, b: Vec3) -> Vec3: return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _v_sub(a: Vec3, b: Vec3) -> Vec3: return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _v_scale(a: Vec3, s: float) -> Vec3: return (a[0] * s, a[1] * s, a[2] * s)
def _v_dot(a: Vec3, b: Vec3) -> float: return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _v_cross(a: Vec3, b: Vec3) -> Vec3: return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def _v_len(a: Vec3) -> float: return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def _v_norm(a: Vec3, fallback: Vec3 = (0.0, 1.0, 0.0)) -> Vec3:
    length = _v_len(a)
    return (a[0] / length, a[1] / length, a[2] / length) if length >= 1e-12 else fallback


def _to_vec3(pt: Sequence[float]) -> Vec3:
    if len(pt) != 3 or not all(_is_finite_num(c) for c in pt):
        raise ValueError(f"Expected finite 3D vector, got {pt!r}")
    return (float(pt[0]), float(pt[1]), float(pt[2]))


def _rot_xyz(pt: Vec3, deg_xyz: Vec3) -> Vec3:
    rx, ry, rz = math.radians(deg_xyz[0]), math.radians(deg_xyz[1]), math.radians(deg_xyz[2])
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    x0, y0, z0 = pt
    y1, z1 = y0 * cx - z0 * sx, y0 * sx + z0 * cx
    x2, z2 = x0 * cy + z1 * sy, -x0 * sy + z1 * cy
    return (x2 * cz - y1 * sz, x2 * sz + y1 * cz, z2)


def _eval_cubic_bezier(pts: tuple[Vec3, Vec3, Vec3, Vec3], t: float) -> tuple[Vec3, Vec3]:
    u, (p0, p1, p2, p3) = 1.0 - t, pts
    b0, b1, b2, b3 = u * u * u, 3.0 * u * u * t, 3.0 * u * t * t, t * t * t
    pos = tuple(b0 * p0[a] + b1 * p1[a] + b2 * p2[a] + b3 * p3[a] for a in range(3))
    d0, d1, d2 = 3.0 * u * u, 6.0 * u * t, 3.0 * t * t
    tan = tuple(d0 * (p1[a] - p0[a]) + d1 * (p2[a] - p1[a]) + d2 * (p3[a] - p2[a]) for a in range(3))
    if _v_len(tan) < 1e-9:
        tan = _v_sub(p3, p0)
    return (pos[0], pos[1], pos[2]), _v_norm((tan[0], tan[1], tan[2]), (0.0, -1.0, 0.0))


def _compute_vertex_normals(vertices: Sequence[Vec3], faces: Sequence[tuple[int, int, int]]) -> list[Vec3]:
    acc = [[0.0, 0.0, 0.0] for _ in vertices]
    for i0, i1, i2 in faces:
        cr = _v_cross(_v_sub(vertices[i1], vertices[i0]), _v_sub(vertices[i2], vertices[i0]))
        for idx in (i0, i1, i2):
            acc[idx][0] += cr[0]
            acc[idx][1] += cr[1]
            acc[idx][2] += cr[2]
    return [_v_norm((a[0], a[1], a[2]), (0.0, 1.0, 0.0)) for a in acc]


def verify_manifold_mesh(vertices: Sequence[Sequence[float]], faces: Sequence[Sequence[int]]) -> dict[str, Any]:
    n_verts, degenerate_faces, signed_vol6 = len(vertices), 0, 0.0
    undirected: Counter[tuple[int, int]] = Counter()
    directed: Counter[tuple[int, int]] = Counter()
    for face in faces:
        if len(face) < 3 or len(set(face)) != len(face) or any(idx < 0 or idx >= n_verts for idx in face):
            degenerate_faces += 1
            continue
        for k in range(1, len(face) - 1):
            v0, v1, v2 = _to_vec3(vertices[face[0]]), _to_vec3(vertices[face[k]]), _to_vec3(vertices[face[k + 1]])
            if 0.5 * _v_len(_v_cross(_v_sub(v1, v0), _v_sub(v2, v0))) <= 1e-12:
                degenerate_faces += 1
            signed_vol6 += _v_dot(v0, _v_cross(v1, v2))
        m = len(face)
        for k in range(m):
            u, v = int(face[k]), int(face[(k + 1) % m])
            undirected[(u, v) if u < v else (v, u)] += 1
            directed[(u, v)] += 1
    boundary_edges = sum(1 for c in undirected.values() if c == 1)
    non_manifold_edges = sum(1 for c in undirected.values() if c != 2)
    winding_errors = sum(1 for (u, v), c in undirected.items() if c == 2 and not (directed[(u, v)] == 1 and directed[(v, u)] == 1))
    consistent = winding_errors == 0 and non_manifold_edges == 0
    return {
        "valid": len(faces) > 0 and non_manifold_edges == 0 and degenerate_faces == 0 and consistent,
        "vertex_count": n_verts, "face_count": len(faces), "edge_count": len(undirected),
        "non_manifold_edges": non_manifold_edges, "boundary_edges": boundary_edges,
        "winding_errors": winding_errors, "degenerate_faces": degenerate_faces,
        "consistent_winding": consistent, "signed_volume": round(signed_vol6 / 6.0, 6),
    }


def _pack_mesh(vertices: list[Vec3], faces: list[tuple[int, int, int]], uvs: list[tuple[float, float]], part_id: str) -> dict[str, Any]:
    topo = verify_manifold_mesh(vertices, faces)
    return {
        "vertices": vertices, "faces": faces, "uvs": uvs,
        "normals": _compute_vertex_normals(vertices, faces), "part_id": part_id,
        "non_manifold_edges": topo["non_manifold_edges"], "degenerate_faces": topo["degenerate_faces"],
    }


def _build_swept_closed_tube(ctrl_pts_4: Sequence[Sequence[float]], profile_fn: Any, twist_deg: float, spans: int, part_id: str, start_ext: float = 0.2, end_ext: float = 0.5) -> dict[str, Any]:
    if len(ctrl_pts_4) != 4:
        raise ValueError(f"Expected 4 Bezier control points, got {len(ctrl_pts_4)}")
    pts = (_to_vec3(ctrl_pts_4[0]), _to_vec3(ctrl_pts_4[1]), _to_vec3(ctrl_pts_4[2]), _to_vec3(ctrl_pts_4[3]))
    n_spans = max(2, int(spans))
    samples = [_eval_cubic_bezier(pts, i / n_spans) for i in range(n_spans + 1)]
    t0 = samples[0][1]
    ref = (0.0, 0.0, 1.0) if abs(_v_dot(t0, (0.0, 0.0, 1.0))) < 0.9 else (1.0, 0.0, 0.0)
    n_vec = _v_norm(_v_sub(ref, _v_scale(t0, _v_dot(ref, t0))), (1.0, 0.0, 0.0))
    frames: list[tuple[Vec3, Vec3, Vec3, Vec3]] = []
    for i, (pos, tan) in enumerate(samples):
        proj = _v_sub(n_vec, _v_scale(tan, _v_dot(n_vec, tan)))
        if _v_len(proj) < 1e-8:
            alt = (1.0, 0.0, 0.0) if abs(tan[0]) < 0.9 else (0.0, 1.0, 0.0)
            proj = _v_sub(alt, _v_scale(tan, _v_dot(alt, tan)))
        n_vec, b_vec = _v_norm(proj), _v_norm(_v_cross(tan, _v_norm(proj)))
        ang = math.radians(float(twist_deg)) * (i / n_spans)
        ca, sa = math.cos(ang), math.sin(ang)
        frames.append((pos, tan, _v_add(_v_scale(n_vec, ca), _v_scale(b_vec, sa)), _v_add(_v_scale(n_vec, -sa), _v_scale(b_vec, ca))))
    vertices: list[Vec3] = []
    uvs: list[tuple[float, float]] = []
    rings: list[list[int]] = []
    for i, (pos, _, nt, bt) in enumerate(frames):
        t = i / n_spans
        prof = profile_fn(t)
        n_prof = len(prof)
        ring: list[int] = []
        for k, (px, py) in enumerate(prof):
            ring.append(len(vertices))
            vertices.append(_v_add(pos, _v_add(_v_scale(nt, px), _v_scale(bt, py))))
            uvs.append((k / n_prof, t))
        rings.append(ring)
    n_prof = len(rings[0])
    start_idx, end_idx = len(vertices), len(vertices) + 1
    vertices.append(_v_sub(frames[0][0], _v_scale(frames[0][1], max(0.05, start_ext))))
    vertices.append(_v_add(frames[-1][0], _v_scale(frames[-1][1], max(0.05, end_ext))))
    uvs.extend(((0.5, 0.0), (0.5, 1.0)))
    faces: list[tuple[int, int, int]] = []
    for i in range(n_spans):
        r0, r1 = rings[i], rings[i + 1]
        for k in range(n_prof):
            kn = (k + 1) % n_prof
            faces.extend(((r0[k], r0[kn], r1[kn]), (r0[k], r1[kn], r1[k])))
    for k in range(n_prof):
        kn = (k + 1) % n_prof
        faces.extend(((start_idx, rings[0][kn], rings[0][k]), (end_idx, rings[-1][k], rings[-1][kn])))
    return _pack_mesh(vertices, faces, uvs, part_id)


def build_hair_lock(bezier_ctrl_pts_4: Sequence[Sequence[float]], width_profile_3: Sequence[float], thickness_mm: float, twist_deg: float, cross_section: str = "diamond", spans: int = 8, part_id: str = "hair_lock") -> dict[str, Any]:
    if len(width_profile_3) != 3 or not all(_is_finite_num(w) for w in width_profile_3):
        raise ValueError("width_profile_3 must contain 3 finite numbers")
    w0, w1, w2 = (max(0.4, float(w)) for w in width_profile_3)
    w_ref, th, sec = max(w0, w1, 1.0), max(0.4, float(thickness_mm)), cross_section.lower()
    if sec == "diamond":
        unit_ring = [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)]
    else:
        n_sides = 6 if sec == "hexagon" else 8
        unit_ring = [(math.cos(2.0 * math.pi * k / n_sides), math.sin(2.0 * math.pi * k / n_sides)) for k in range(n_sides)]

    def _profile(t: float) -> list[tuple[float, float]]:
        u = 1.0 - t
        wt = max(0.4, u * u * w0 + 2.0 * u * t * w1 + t * t * w2)
        ht = max(0.3, th * (0.25 + 0.75 * (wt / w_ref)))
        return [(ux * 0.5 * wt, uy * 0.5 * ht) for ux, uy in unit_ring]

    return _build_swept_closed_tube(bezier_ctrl_pts_4, _profile, twist_deg, spans, part_id, start_ext=0.2 * th, end_ext=0.4 * max(w2, th))


def build_beret(center_xyz: Sequence[float], radii_xyz: Sequence[float], tilt_deg_xyz: Sequence[float], rim_band_mm: float, u_segs: int = 20, v_segs: int = 10, part_id: str = "beret") -> dict[str, Any]:
    cx, cy, cz = _to_vec3(center_xyz)
    rx, ry, rz = (max(1.0, abs(float(r))) for r in _to_vec3(radii_xyz))
    tilt, nu, nv = _to_vec3(tilt_deg_xyz), max(8, int(u_segs)), max(4, int(v_segs))
    band = min(max(0.0, float(rim_band_mm)), 0.45 * min(rx, ry, rz))
    rim_ratio = band / max(rx, rz, 1.0)
    xform = lambda p: _v_add(_rot_xyz(p, tilt), (cx, cy, cz))
    vertices: list[Vec3] = [xform((0.0, -ry, 0.0))]
    uvs: list[tuple[float, float]] = [(0.5, 0.0)]
    rings: list[list[int]] = []
    for j in range(1, nv):
        t = j / nv
        theta = -0.5 * math.pi + math.pi * t
        tuck = 1.0 - 0.35 * rim_ratio * max(0.0, 1.0 - t / 0.25)
        rad_mul = max(0.15, math.cos(theta) * tuck * (1.0 + 0.08 * math.sin(math.pi * t)))
        ring: list[int] = []
        for k in range(nu):
            phi = 2.0 * math.pi * k / nu
            ring.append(len(vertices))
            vertices.append(xform((rx * rad_mul * math.cos(phi), ry * math.sin(theta), rz * rad_mul * math.sin(phi))))
            uvs.append((k / nu, t))
        rings.append(ring)
    north_idx = len(vertices)
    vertices.append(xform((0.0, ry, 0.0)))
    uvs.append((0.5, 1.0))
    faces: list[tuple[int, int, int]] = [(0, rings[0][k], rings[0][(k + 1) % nu]) for k in range(nu)]
    for j in range(len(rings) - 1):
        r0, r1 = rings[j], rings[j + 1]
        for k in range(nu):
            kn = (k + 1) % nu
            faces.extend(((r0[k], r1[k], r1[kn]), (r0[k], r1[kn], r0[kn])))
    faces.extend((north_idx, rings[-1][(k + 1) % nu], rings[-1][k]) for k in range(nu))
    return _pack_mesh(vertices, faces, uvs, part_id)


def build_eyelash_ribbon(ctrl_pts_4: Sequence[Sequence[float]], width_mm: float, wing_flare_mm: float, spans: int = 8, part_id: str = "eyelash_ribbon") -> dict[str, Any]:
    base_w, flare = max(0.4, float(width_mm)), max(0.0, float(wing_flare_mm))
    th = max(0.25, 0.18 * base_w)
    prof = lambda t: [(0.5 * (base_w + flare * (t ** 1.5)), -0.5 * th), (0.5 * (base_w + flare * (t ** 1.5)), 0.5 * th), (-0.5 * (base_w + flare * (t ** 1.5)), 0.5 * th), (-0.5 * (base_w + flare * (t ** 1.5)), -0.5 * th)]
    return _build_swept_closed_tube(ctrl_pts_4, prof, 0.0, spans, part_id, start_ext=0.2 * th, end_ext=0.25 * th)


def build_strap_ribbon(ctrl_pts_4: Sequence[Sequence[float]], width_mm: float, thickness_mm: float, spans: int = 10, part_id: str = "strap_ribbon") -> dict[str, Any]:
    hw, ht = max(0.25, 0.5 * float(width_mm)), max(0.2, 0.5 * float(thickness_mm))
    rect = [(hw, -ht), (hw, ht), (-hw, ht), (-hw, -ht)]
    return _build_swept_closed_tube(ctrl_pts_4, lambda _t: rect, 0.0, spans, part_id, start_ext=0.25 * ht, end_ext=0.25 * ht)


def build_accessory_box(center_xyz: Sequence[float], half_extents_xyz: Sequence[float], rot_deg_xyz: Sequence[float], chamfer_mm: float, part_id: str = "accessory_box") -> dict[str, Any]:
    cx, cy, cz = _to_vec3(center_xyz)
    hx, hy, hz = (max(0.5, abs(float(e))) for e in _to_vec3(half_extents_xyz))
    rot, c = _to_vec3(rot_deg_xyz), min(max(0.0, float(chamfer_mm)), 0.45 * min(hx, hy, hz))
    local_verts: list[Vec3] = []
    polys: list[list[int]] = []
    if c <= 1e-4:
        local_verts = [(sx * hx, sy * hy, sz * hz) for sx in (-1.0, 1.0) for sy in (-1.0, 1.0) for sz in (-1.0, 1.0)]
        polys = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    else:
        im: dict[tuple[int, int, int, int], int] = {}
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    for ax, pt in enumerate(((sx * hx, sy * (hy - c), sz * (hz - c)), (sx * (hx - c), sy * hy, sz * (hz - c)), (sx * (hx - c), sy * (hy - c), sz * hz))):
                        im[(sx, sy, sz, ax)] = len(local_verts)
                        local_verts.append(pt)
        for s in (-1, 1):
            polys.append([im[(s, -1, -1, 0)], im[(s, 1, -1, 0)], im[(s, 1, 1, 0)], im[(s, -1, 1, 0)]])
            polys.append([im[(-1, s, -1, 1)], im[(1, s, -1, 1)], im[(1, s, 1, 1)], im[(-1, s, 1, 1)]])
            polys.append([im[(-1, -1, s, 2)], im[(1, -1, s, 2)], im[(1, 1, s, 2)], im[(-1, 1, s, 2)]])
        for a in (-1, 1):
            for b in (-1, 1):
                polys.append([im[(-1, a, b, 1)], im[(1, a, b, 1)], im[(1, a, b, 2)], im[(-1, a, b, 2)]])
                polys.append([im[(a, -1, b, 0)], im[(a, 1, b, 0)], im[(a, 1, b, 2)], im[(a, -1, b, 2)]])
                polys.append([im[(a, b, -1, 0)], im[(a, b, 1, 0)], im[(a, b, 1, 1)], im[(a, b, -1, 1)]])
        polys.extend([im[(sx, sy, sz, 0)], im[(sx, sy, sz, 1)], im[(sx, sy, sz, 2)]] for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1))
    faces: list[tuple[int, int, int]] = []
    for poly in polys:
        cent = tuple(sum(local_verts[i][a] for i in poly) / len(poly) for a in range(3))
        nrm = _v_cross(_v_sub(local_verts[poly[1]], local_verts[poly[0]]), _v_sub(local_verts[poly[2]], local_verts[poly[0]]))
        ordered = poly if _v_dot(nrm, (cent[0], cent[1], cent[2])) > 0.0 else list(reversed(poly))
        faces.extend((ordered[0], ordered[k], ordered[k + 1]) for k in range(1, len(ordered) - 1))
    vertices = [_v_add(_rot_xyz(v, rot), (cx, cy, cz)) for v in local_verts]
    uvs = [(0.5 + .35 * x / hx + .10 * z / hz, 0.5 + .35 * y / hy + .07 * z / hz) for x, y, z in local_verts]
    mesh = _pack_mesh(vertices, faces, uvs, part_id)
    mesh["corner_uvs"] = box_charts(local_verts, polys, faces)
    return mesh


def build_primitive(spec: Mapping[str, Any]) -> dict[str, Any]:
    if isinstance(spec, Mapping) and "primitives" in spec:
        raise ValueError("build_primitive requires a single typed primitive, not a batch")
    check = validate_recipe_dict(spec)
    if not check["valid"]:
        raise ValueError("; ".join(check["errors"]))
    ptype, pid = str(spec["primitive"]), str(spec.get("part_id", spec["primitive"]))
    if ptype == "hair_lock":
        return build_hair_lock(spec["bezier_ctrl_pts_4"], spec["width_profile_3"], float(spec["thickness_mm"]), float(spec["twist_deg"]), cross_section=str(spec.get("cross_section", "diamond")), spans=int(spec.get("spans", 8)), part_id=pid)
    if ptype == "beret":
        return build_beret(spec["center_xyz"], spec["radii_xyz"], spec["tilt_deg_xyz"], float(spec["rim_band_mm"]), u_segs=int(spec.get("u_segs", 20)), v_segs=int(spec.get("v_segs", 10)), part_id=pid)
    if ptype == "eyelash_ribbon":
        return build_eyelash_ribbon(spec["ctrl_pts_4"], float(spec["width_mm"]), float(spec["wing_flare_mm"]), spans=int(spec.get("spans", 8)), part_id=pid)
    if ptype == "accessory_box":
        return build_accessory_box(spec["center_xyz"], spec["half_extents_xyz"], spec["rot_deg_xyz"], float(spec["chamfer_mm"]), part_id=pid)
    return build_strap_ribbon(spec["ctrl_pts_4"], float(spec["width_mm"]), float(spec["thickness_mm"]), spans=int(spec.get("spans", 10)), part_id=pid)
