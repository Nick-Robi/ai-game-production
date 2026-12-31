from __future__ import annotations

import importlib.util
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.calibration_diff_oracle import encode_png
from scripts.character_studio.canonical_base_fixture import CULL_REGIONS_24, build_cull_atlas_metadata

Vec3, Mat3 = tuple[float, float, float], tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]
DEFAULT_LOD_CLEARANCE_MM: dict[str, float] = {"lod0": 0.0, "lod1": 0.5, "lod2": 1.2, "lod3": 2.5}
RIM_SOLIDIFY_RANGE_MM, ERODE_PX_RANGE = (1.5, 3.5), (2, 4)
MAX_SKIN_INFLUENCES, RIGID_MAX_STRETCH_PCT, RIGID_MAX_DIHEDRAL_DEG, PLEAT_MAX_DIHEDRAL_DEG = 4, 0.5, 0.2, 6.0
INTERACTION_ZONE_STATES: dict[str, tuple[str, ...]] = {"waist_hem": ("untucked", "tucked", "half_tuck"), "ankle_cuff": ("over_pants", "under_pants"), "wrist_cuff": ("over_gloves", "under_gloves", "rolled"), "collar_neck": ("open", "closed", "folded"), "front_placket": ("open", "closed"), "thigh_pocket": ("flush", "cargo_expanded", "under_skirt")}

_ZONE_EFFECTS: dict[tuple[str, str], tuple[tuple[tuple[tuple[str, ...], str, float], ...], tuple[tuple[str, ...], str], tuple[str, ...]]] = {
    ("waist_hem", "tucked"): (((("top",), "waist_hem_tuck_shrink", 1.0), (("bottom",), "waistband_tuck_flare", 0.35)), (("top",), "waist_below_belt_plane"), ("abdomen", "pelvis_front", "pelvis_back")),
    ("waist_hem", "half_tuck"): (((("top",), "waist_hem_half_tuck_shrink", 0.6), (("bottom",), "waistband_tuck_flare", 0.2)), (("top",), "waist_front_half_plane"), ()),
    ("waist_hem", "untucked"): (((("top",), "waist_hem_untuck_flare", 1.0), (("bottom",), "waistband_under_top_shrink", 0.7)), ((), ""), ()),
    ("ankle_cuff", "over_pants"): (((("bottom",), "ankle_cuff_under_boot_shrink", 1.0), (("footwear",), "boot_cuff_over_pants_flare", 0.35)), (("bottom",), "shin_inside_boot_cavity"), ("shin_left", "shin_right", "foot_left", "foot_right")),
    ("ankle_cuff", "under_pants"): (((("footwear",), "boot_shaft_under_pants_shrink", 1.0), (("bottom",), "hem_over_boot_flare", 0.8)), (("footwear",), "boot_upper_shaft_plane"), ()),
    ("wrist_cuff", "over_gloves"): (((("gloves",), "glove_wrist_under_sleeve_shrink", 1.0), (("top", "outerwear"), "sleeve_cuff_over_glove_flare", 0.45)), ((), ""), ()),
    ("wrist_cuff", "under_gloves"): (((("top", "outerwear"), "sleeve_cuff_under_glove_shrink", 1.0), (("gloves",), "glove_gauntlet_flare", 0.4)), (("top", "outerwear"), "wrist_inside_glove_gauntlet"), ()),
    ("wrist_cuff", "rolled"): (((("top", "outerwear"), "sleeve_cuff_rolled", 1.0),), ((), ""), ()),
    ("collar_neck", "closed"): (((("top", "outerwear"), "collar_closed", 1.0),), ((), ""), ("neck",)),
    ("collar_neck", "folded"): (((("top", "outerwear"), "collar_folded", 1.0),), ((), ""), ()),
    ("front_placket", "open"): (((("outerwear",), "placket_open_spread", 1.0), (("top",), "chest_under_jacket_shrink", 0.15)), ((), ""), ()),
    ("front_placket", "closed"): (((("outerwear",), "placket_closed", 1.0), (("top",), "chest_under_jacket_shrink", 0.85)), (("top",), "chest_hidden_under_closed_jacket"), ("chest_upper", "chest_lower", "back_upper", "back_lower")),
    ("thigh_pocket", "under_skirt"): (((("bottom",), "thigh_pocket_flatten", 1.0),), ((), ""), ()),
    ("thigh_pocket", "cargo_expanded"): (((("bottom",), "thigh_pocket_expand", 1.0),), ((), ""), ()),
}

CLOTH_BACKENDS: tuple[dict[str, Any], ...] = (
    {"id": "ac9_cloth_sim", "rel_dir": "tools/3d-pipeline/ac9_cloth_sim", "modules": ("ac9_cloth_sim", "warp"), "requires_gpu": True, "out_of_process": False},
    {"id": "ppf-contact-solver", "rel_dir": "tools/3d-pipeline/ppf-contact-solver", "modules": ("ppf_contact_solver",), "requires_gpu": True, "out_of_process": True},
    {"id": "newton-blender", "rel_dir": "tools/3d-pipeline/newton-blender", "modules": ("newton_blender",), "requires_gpu": True, "out_of_process": True},
    {"id": "blender_builtin_shrinkwrap_cloth", "rel_dir": "", "modules": (), "requires_gpu": False, "out_of_process": False},
)

def _vadd(a: Vec3, b: Vec3) -> Vec3: return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def _vsub(a: Vec3, b: Vec3) -> Vec3: return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def _vmul(a: Vec3, s: float) -> Vec3: return (a[0] * s, a[1] * s, a[2] * s)
def _vdot(a: Vec3, b: Vec3) -> float: return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _vcross(a: Vec3, b: Vec3) -> Vec3: return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def _vnorm(a: Vec3) -> float: return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])
def _vunit(a: Vec3) -> Vec3:
    n = _vnorm(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else (0.0, 0.0, 0.0)
def _m3_mul_vec(m: Mat3, v: Vec3) -> Vec3: return (_vdot(m[0], v), _vdot(m[1], v), _vdot(m[2], v))
def _m3_t(m: Mat3) -> Mat3: return ((m[0][0], m[1][0], m[2][0]), (m[0][1], m[1][1], m[2][1]), (m[0][2], m[1][2], m[2][2]))
def _m3_mul(a: Mat3, b: Mat3) -> Mat3:
    bt = _m3_t(b)
    return ((_vdot(a[0], bt[0]), _vdot(a[0], bt[1]), _vdot(a[0], bt[2])), (_vdot(a[1], bt[0]), _vdot(a[1], bt[1]), _vdot(a[1], bt[2])), (_vdot(a[2], bt[0]), _vdot(a[2], bt[1]), _vdot(a[2], bt[2])))
def _tri_normal_area(a: Vec3, b: Vec3, c: Vec3) -> tuple[Vec3, float]:
    cr = _vcross(_vsub(b, a), _vsub(c, a))
    mag = _vnorm(cr)
    return ((cr[0] / mag, cr[1] / mag, cr[2] / mag), 0.5 * mag) if mag > 1e-12 else ((0.0, 0.0, 1.0), 0.0)
def _triangulate_faces(faces: Sequence[Sequence[int]]) -> list[tuple[int, int, int]]:
    return [(int(f[0]), int(f[k]), int(f[k + 1])) for f in faces if len(f) >= 3 for k in range(1, len(f) - 1)]


def require_non_empty_mesh(vertices: Sequence[Vec3], faces: Sequence[Sequence[int]] | None = None, label: str = "mesh") -> list[tuple[int, int, int]]:
    if not vertices: raise ValueError(f"{label} must contain at least 1 vertex (empty 0-vertex meshes invert BVH bounds)")
    if faces is None: return []
    tris = _triangulate_faces(faces)
    if not tris: raise ValueError(f"{label} must contain at least 1 triangle")
    return tris

def compute_mesh_bounds_mm(vertices: Sequence[Vec3], label: str = "mesh") -> tuple[Vec3, Vec3]:
    require_non_empty_mesh(vertices, None, label)
    xs, ys, zs = [float(v[0]) * 1000.0 for v in vertices], [float(v[1]) * 1000.0 for v in vertices], [float(v[2]) * 1000.0 for v in vertices]
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))

def measure_submm_clearance_mm(query_verts_m: Sequence[Vec3], surface_verts_m: Sequence[Vec3], surface_faces: Sequence[Sequence[int]], *, min_clearance_mm: float = 0.5, allow_native: bool = True) -> dict[str, Any]:
    require_non_empty_mesh(query_verts_m, None, "query_mesh")
    tris = require_non_empty_mesh(surface_verts_m, surface_faces, "surface_mesh")
    q_mm = [(float(v[0]) * 1000.0, float(v[1]) * 1000.0, float(v[2]) * 1000.0) for v in query_verts_m]
    s_mm = [(float(v[0]) * 1000.0, float(v[1]) * 1000.0, float(v[2]) * 1000.0) for v in surface_verts_m]
    backend, dists_mm = "stdlib_mm_bvh", []
    if allow_native:
        try:
            # WHY(platform): Python libigl AABB ray/distance tolerances drop sub-mm triangles in metres; evaluate in mm and convert back.
            import igl, numpy as np
            sq_d, _, _ = igl.point_mesh_squared_distance(np.asarray(q_mm, dtype=np.float64), np.asarray(s_mm, dtype=np.float64), np.asarray(tris, dtype=np.int32))
            dists_mm, backend = [math.sqrt(max(0.0, float(x))) for x in np.atleast_1d(sq_d)], "igl_mm_bvh"
        except (ImportError, ModuleNotFoundError, AttributeError): dists_mm = []
    if not dists_mm: dists_mm = [min(closest_point_on_triangle(pt, s_mm[a], s_mm[b], s_mm[c])[2] for a, b, c in tris) for pt in q_mm]
    min_mm, max_mm = min(dists_mm), max(dists_mm)
    return {"backend": backend, "unit": "mm", "query_count": len(q_mm), "surface_tri_count": len(tris), "min_clearance_mm": round(min_mm, 6), "max_clearance_mm": round(max_mm, 6), "min_clearance_m": round(min_mm * 1e-3, 9), "passes": min_mm >= float(min_clearance_mm)}

def unwrap_garment_uvs(vertices: Sequence[Vec3], faces: Sequence[Sequence[int]], *, allow_native: bool = True) -> dict[str, Any]:
    tris = require_non_empty_mesh(vertices, faces, "garment_mesh")
    if allow_native:
        try:
            import numpy as np, xatlas
            vmapping, indices, uvs = xatlas.parametrize(np.asarray(vertices, dtype=np.float32), np.asarray(tris, dtype=np.uint32))
            return {"backend": "xatlas", "uvs": [(float(u), float(v)) for u, v in uvs], "indices": indices.tolist(), "vmapping": vmapping.tolist()}
        except (ImportError, ModuleNotFoundError): pass
    lo_mm, hi_mm = compute_mesh_bounds_mm(vertices, "garment_mesh")
    span_x, span_y, span_z = max((hi_mm[0] - lo_mm[0]) * 1e-3, 1e-6), max((hi_mm[1] - lo_mm[1]) * 1e-3, 1e-6), max((hi_mm[2] - lo_mm[2]) * 1e-3, 1e-6)
    uvs_out = [(round((0.0 if (y - (lo_mm[1] * 1e-3 + 0.5 * span_y)) >= 0.0 else 0.5) + 0.48 * ((x - lo_mm[0] * 1e-3) / span_x) + 0.01, 6), round(0.96 * ((z - lo_mm[2] * 1e-3) / span_z) + 0.02, 6)) for x, y, z in vertices]
    return {"backend": "stdlib_lscm_fallback", "uvs": uvs_out, "indices": tris, "center_xz": (0.5 * (lo_mm[0] + hi_mm[0]) * 1e-3, 0.5 * (lo_mm[2] + hi_mm[2]) * 1e-3)}

def select_cloth_drape_backend(preferred: str = "auto", *, repo_root: Path | None = None, gpu_available: bool | None = None, available_modules: set[str] | None = None) -> dict[str, Any]:
    root, has_gpu, by_id = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[1], bool(gpu_available), {b["id"]: b for b in CLOTH_BACKENDS}
    if preferred != "auto" and preferred not in by_id: raise ValueError(f"Unknown cloth drape backend {preferred!r}; expected 'auto' or one of {tuple(by_id.keys())}")
    order = [by_id[preferred]] + [b for b in CLOTH_BACKENDS if b["id"] != preferred] if preferred != "auto" else list(CLOTH_BACKENDS)
    for spec in order:
        bid = spec["id"]
        if bid == "blender_builtin_shrinkwrap_cloth": return {"backend": bid, "requested": preferred, "out_of_process": False, "requires_gpu": False, "fallback_used": preferred != bid, "reason": "deterministic_ci_fallback", "tool_path": None}
        tool_dir = (root / spec["rel_dir"]).resolve()
        ready = spec["modules"][0] in available_modules if available_modules is not None else all(importlib.util.find_spec(name) is not None for name in spec["modules"])
        if has_gpu and ready: return {"backend": bid, "requested": preferred, "out_of_process": bool(spec["out_of_process"]), "requires_gpu": True, "fallback_used": preferred not in ("auto", bid), "reason": "cuda_solver_ready", "tool_path": str(tool_dir) if tool_dir.exists() else None}
    return {"backend": "blender_builtin_shrinkwrap_cloth", "requested": preferred, "out_of_process": False, "requires_gpu": False, "fallback_used": True, "reason": "deterministic_ci_fallback", "tool_path": None}

def validate_rim_solidify_mm(thickness_mm: float) -> float:
    lo, hi, val = RIM_SOLIDIFY_RANGE_MM[0], RIM_SOLIDIFY_RANGE_MM[1], float(thickness_mm)
    if not math.isfinite(val) or not (lo <= val <= hi): raise ValueError(f"Rim solidify thickness must be in [{lo}, {hi}] mm, got {thickness_mm!r}")
    return val

def find_boundary_rim_vertices(faces: Sequence[Sequence[int]], ring_depth: int = 1) -> set[int]:
    if ring_depth < 1: raise ValueError(f"ring_depth must be >= 1, got {ring_depth}")
    ec: dict[tuple[int, int], int] = {}
    adj: dict[int, set[int]] = {}
    for f in faces:
        for i in range(len(f)):
            a, b = int(f[i]), int(f[(i + 1) % len(f)])
            ec[(min(a, b), max(a, b))] = ec.get((min(a, b), max(a, b)), 0) + 1
            adj.setdefault(a, set()).add(b); adj.setdefault(b, set()).add(a)
    rim = {v for (a, b), c in ec.items() if c == 1 for v in (a, b)}
    for _ in range(ring_depth - 1): rim |= {nb for v in rim for nb in adj.get(v, ())}
    return rim

def compute_vertex_normals(vertices: Sequence[Vec3], faces: Sequence[Sequence[int]]) -> list[Vec3]:
    acc = [[0.0, 0.0, 0.0] for _ in vertices]
    for a, b, c in _triangulate_faces(faces):
        n, area = _tri_normal_area(vertices[a], vertices[b], vertices[c])
        w = max(area, 1e-12)
        for idx in (a, b, c): acc[idx][0], acc[idx][1], acc[idx][2] = acc[idx][0] + n[0] * w, acc[idx][1] + n[1] * w, acc[idx][2] + n[2] * w
    return [_vunit((v[0], v[1], v[2])) for v in acc]

def inflate_lod_clearance(vertices: Sequence[Vec3], faces: Sequence[Sequence[int]], lod_level: str = "lod0", clearance_table_mm: Mapping[str, float] | None = None) -> list[Vec3]:
    require_non_empty_mesh(vertices, faces, "garment_mesh")
    table = dict(DEFAULT_LOD_CLEARANCE_MM if clearance_table_mm is None else clearance_table_mm)
    if lod_level not in table: raise ValueError(f"Unknown LOD level {lod_level!r}; expected one of {tuple(table.keys())}")
    offset_m = float(table[lod_level]) * 1e-3
    if offset_m < 0.0: raise ValueError(f"LOD clearance must be >= 0 mm, got {table[lod_level]!r}")
    return [(float(v[0]), float(v[1]), float(v[2])) for v in vertices] if offset_m == 0.0 else [_vadd(v, _vmul(n, offset_m)) for v, n in zip(vertices, compute_vertex_normals(vertices, faces))]

def _orthonormal_tri_frame(tri: Sequence[Vec3]) -> Mat3:
    a, b, c = tri[0], tri[1], tri[2]
    e1, n = _vunit(_vsub(b, a)), _vunit(_vcross(_vsub(b, a), _vsub(c, a)))
    if _vnorm(e1) < 0.5 or _vnorm(n) < 0.5: raise ValueError("Degenerate rivet anchor triangle")
    e2 = _vunit(_vcross(n, e1))
    return ((e1[0], e2[0], n[0]), (e1[1], e2[1], n[1]), (e1[2], e2[2], n[2]))

def compute_rigid_rivet_transform(tri_rest: Sequence[Vec3], tri_deformed: Sequence[Vec3], uvw: Vec3) -> dict[str, Any]:
    u, v, w = float(uvw[0]), float(uvw[1]), float(uvw[2])
    if abs((u + v + w) - 1.0) > 1e-4: raise ValueError(f"Barycentric coordinates must sum to 1.0, got {uvw!r}")
    r0, r1 = _orthonormal_tri_frame(tri_rest), _orthonormal_tri_frame(tri_deformed)
    p0 = _vadd(_vadd(_vmul(tri_rest[0], u), _vmul(tri_rest[1], v)), _vmul(tri_rest[2], w))
    p1 = _vadd(_vadd(_vmul(tri_deformed[0], u), _vmul(tri_deformed[1], v)), _vmul(tri_deformed[2], w))
    return {"rotation": _m3_mul(r1, _m3_t(r0)), "origin_rest": p0, "origin_deformed": p1, "translation": _vsub(p1, p0), "frame_rest": r0, "frame_deformed": r1}

def apply_rigid_rivet_morph(vertices: Sequence[Vec3], tri_rest: Sequence[Vec3], tri_deformed: Sequence[Vec3], uvw: Vec3) -> list[Vec3]:
    xf = compute_rigid_rivet_transform(tri_rest, tri_deformed, uvw)
    rot, p0, p1 = xf["rotation"], xf["origin_rest"], xf["origin_deformed"]
    return [_vadd(p1, _m3_mul_vec(rot, _vsub(v, p0))) for v in vertices]

def measure_dihedral_angles_deg(vertices: Sequence[Vec3], faces: Sequence[Sequence[int]]) -> dict[tuple[int, int], float]:
    tris = _triangulate_faces(faces)
    normals = [_tri_normal_area(vertices[a], vertices[b], vertices[c])[0] for a, b, c in tris]
    et: dict[tuple[int, int], list[int]] = {}
    for ti, (a, b, c) in enumerate(tris):
        for u, v in ((a, b), (b, c), (c, a)): et.setdefault((min(u, v), max(u, v)), []).append(ti)
    return {e: math.degrees(math.acos(max(-1.0, min(1.0, _vdot(normals[ts[0]], normals[ts[1]]))))) for e, ts in et.items() if len(ts) == 2}

def measure_rigid_isometry(verts_rest: Sequence[Vec3], verts_deformed: Sequence[Vec3], faces: Sequence[Sequence[int]]) -> dict[str, Any]:
    edges = {(min(a, b), max(a, b)) for x, y, z in _triangulate_faces(faces) for a, b in ((x, y), (y, z), (z, x))}
    max_stretch = max((abs(_vnorm(_vsub(verts_deformed[b], verts_deformed[a])) - _vnorm(_vsub(verts_rest[b], verts_rest[a]))) / _vnorm(_vsub(verts_rest[b], verts_rest[a])) * 100.0 for a, b in edges if _vnorm(_vsub(verts_rest[b], verts_rest[a])) > 1e-12), default=0.0)
    ang0, ang1 = measure_dihedral_angles_deg(verts_rest, faces), measure_dihedral_angles_deg(verts_deformed, faces)
    max_drift = max((abs(ang1[e] - ang0[e]) for e in ang0 if e in ang1), default=0.0)
    return {"max_edge_stretch_pct": round(max_stretch, 6), "max_dihedral_drift_deg": round(max_drift, 6), "passes": max_stretch <= RIGID_MAX_STRETCH_PCT and max_drift <= RIGID_MAX_DIHEDRAL_DEG}


def _green_tri_contrib(eta: Vec3, v0: Vec3, v1: Vec3, v2: Vec3) -> tuple[float, float, float, float]:
    q, (n, area) = (_vsub(v0, eta), _vsub(v1, eta), _vsub(v2, eta)), _tri_normal_area(v0, v1, v2)
    if area <= 1e-14:
        return 0.0, 0.0, 0.0, 0.0
    r = (_vnorm(q[0]), _vnorm(q[1]), _vnorm(q[2]))
    if min(r) < 1e-10:
        out = [0.0, 0.0, 0.0]
        out[min(range(3), key=lambda k: r[k])] = 1.0
        return out[0], out[1], out[2], 0.0
    num = _vdot(q[0], _vcross(q[1], q[2]))
    den = r[0] * r[1] * r[2] + _vdot(q[0], q[1]) * r[2] + _vdot(q[1], q[2]) * r[0] + _vdot(q[2], q[0]) * r[1]
    omega, h, inv_4pi = 2.0 * math.atan2(num, den), _vdot(q[0], n), 1.0 / (4.0 * math.pi)
    p, pot_sum, wx, wy, wz = _vmul(n, h), 0.0, 0.0, 0.0, 0.0
    for k in range(3):
        qa, qb, ra, rb = q[k], q[(k + 1) % 3], r[k], r[(k + 1) % 3]
        ek = _vsub(qb, qa)
        lk = _vnorm(ek)
        if lk <= 1e-12:
            continue
        tk = (ek[0] / lk, ek[1] / lk, ek[2] / lk)
        mk, sa, sb = _vcross(tk, n), _vdot(qa, tk), _vdot(qb, tk)
        pk = math.log(max(rb + sb, 1e-15) / max(ra + sa, 1e-15)) if (sa >= 0.0 and sb >= 0.0) else (math.log(max(ra - sa, 1e-15) / max(rb - sb, 1e-15)) if (sa < 0.0 and sb < 0.0) else math.log(max((rb + sb) * (ra - sa), 1e-15) / max(ra * ra - sa * sa, 1e-15)))
        pot_sum, wx, wy, wz = pot_sum + _vdot(qa, mk) * pk, wx - h * pk * mk[0], wy - h * pk * mk[1], wz - h * pk * mk[2]
    psi, wvec, inv_2a = (pot_sum - h * omega) * inv_4pi, (wx * inv_4pi, wy * inv_4pi, wz * inv_4pi), 1.0 / (2.0 * area)
    phis = [_vdot(_vcross(_vsub(q[(i + 2) % 3], q[(i + 1) % 3]), _vadd(wvec, _vmul(_vsub(p, q[(i + 1) % 3]), omega * inv_4pi))), n) * inv_2a for i in range(3)]
    return phis[0], phis[1], phis[2], psi


def compute_green_coordinates(points: Sequence[Vec3], cage_verts: Sequence[Vec3], cage_faces: Sequence[Sequence[int]]) -> dict[str, Any]:
    tris, n_cv, phi_rows, psi_rows = _triangulate_faces(cage_faces), len(cage_verts), [], []
    for pt in points:
        phi, psi = [0.0] * n_cv, [0.0] * len(tris)
        for tj, (i0, i1, i2) in enumerate(tris):
            p0, p1, p2, pj = _green_tri_contrib(pt, cage_verts[i0], cage_verts[i1], cage_verts[i2])
            phi[i0], phi[i1], phi[i2], psi[tj] = phi[i0] + p0, phi[i1] + p1, phi[i2] + p2, pj
        phi_rows.append(phi)
        psi_rows.append(psi)
    return {"phi": phi_rows, "psi": psi_rows, "cage_tris": tris, "cage_verts_rest": [tuple(float(c) for c in v) for v in cage_verts]}


def deform_with_green_coordinates(gc: Mapping[str, Any], cage_verts_deformed: Sequence[Vec3]) -> list[Vec3]:
    tris, rest_v, scales, normals_def = gc["cage_tris"], gc["cage_verts_rest"], [], []
    for i0, i1, i2 in tris:
        u0, v0 = _vsub(rest_v[i1], rest_v[i0]), _vsub(rest_v[i2], rest_v[i0])
        u1, v1 = _vsub(cage_verts_deformed[i1], cage_verts_deformed[i0]), _vsub(cage_verts_deformed[i2], cage_verts_deformed[i0])
        denom = math.sqrt(2.0) * _vnorm(_vcross(u0, v0))
        num_sq = max(0.0, _vdot(u1, u1) * _vdot(v0, v0) - 2.0 * _vdot(u1, v1) * _vdot(u0, v0) + _vdot(v1, v1) * _vdot(u0, u0))
        scales.append(math.sqrt(num_sq) / denom if denom > 1e-12 else 1.0)
        normals_def.append(_tri_normal_area(cage_verts_deformed[i0], cage_verts_deformed[i1], cage_verts_deformed[i2])[0])
    out: list[Vec3] = []
    for phi, psi in zip(gc["phi"], gc["psi"]):
        x = sum(w * cv[0] for w, cv in zip(phi, cage_verts_deformed) if w) + sum(pj * sj * nj[0] for pj, sj, nj in zip(psi, scales, normals_def) if pj)
        y = sum(w * cv[1] for w, cv in zip(phi, cage_verts_deformed) if w) + sum(pj * sj * nj[1] for pj, sj, nj in zip(psi, scales, normals_def) if pj)
        z = sum(w * cv[2] for w, cv in zip(phi, cage_verts_deformed) if w) + sum(pj * sj * nj[2] for pj, sj, nj in zip(psi, scales, normals_def) if pj)
        out.append((x, y, z))
    return out


def _solve_linear_system(mat: list[list[float]], rhs: list[list[float]]) -> list[list[float]]:
    n, m, a, b = len(mat), len(rhs[0]), [row[:] for row in mat], [row[:] for row in rhs]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[piv][col] = a[piv][col] if abs(a[piv][col]) >= 1e-14 else 1e-14
        a[col], a[piv], b[col], b[piv] = a[piv], a[col], b[piv], b[col]
        inv = 1.0 / a[col][col]
        for r in range(col + 1, n):
            fac = a[r][col] * inv
            if fac:
                for c in range(col, n): a[r][c] -= fac * a[col][c]
                for k in range(m): b[r][k] -= fac * b[col][k]
    x = [[0.0] * m for _ in range(n)]
    for r in range(n - 1, -1, -1):
        inv = 1.0 / a[r][r]
        x[r] = [(b[r][k] - sum(a[r][c] * x[c][k] for c in range(r + 1, n))) * inv for k in range(m)]
    return x

def deform_biharmonic_rbf(target_verts: Sequence[Vec3], source_rest_verts: Sequence[Vec3], source_deformed_verts: Sequence[Vec3], *, max_controls: int = 96, attenuation_radius: float = 0.25, regularization: float = 1e-6) -> list[Vec3]:
    n_src = len(source_rest_verts)
    if n_src != len(source_deformed_verts) or n_src == 0:
        raise ValueError("source_rest_verts and source_deformed_verts must be non-empty and equal length")
    idx = list(range(0, n_src, max(1, math.ceil(n_src / max(4, max_controls)))))[:max_controls]
    k, ctrl = len(idx), [source_rest_verts[i] for i in idx]
    mat, rhs = [[0.0] * (k + 4) for _ in range(k + 4)], [[0.0, 0.0, 0.0] for _ in range(k + 4)]
    for i, c_i in enumerate(ctrl):
        d_i = _vsub(source_deformed_verts[idx[i]], c_i)
        mat[i][i], rhs[i] = regularization, [d_i[0], d_i[1], d_i[2]]
        for j in range(i + 1, k): mat[i][j] = mat[j][i] = _vnorm(_vsub(c_i, ctrl[j]))
        for c, pv in enumerate((1.0, c_i[0], c_i[1], c_i[2])): mat[i][k + c] = mat[k + c][i] = pv
    sol = _solve_linear_system(mat, rhs)
    weights, poly, out = sol[:k], sol[k:], []
    for pt in target_verts:
        att = math.exp(-((max(0.0, min(_vnorm(_vsub(pt, c)) for c in ctrl) - attenuation_radius * 0.25) / max(attenuation_radius, 1e-6)) ** 2))
        d = [poly[0][a] + poly[1][a] * pt[0] + poly[2][a] * pt[1] + poly[3][a] * pt[2] + sum(weights[i][a] * _vnorm(_vsub(pt, c)) for i, c in enumerate(ctrl)) for a in range(3)]
        out.append((pt[0] + d[0] * att, pt[1] + d[1] * att, pt[2] + d[2] * att))
    return out


def closest_point_on_triangle(p: Vec3, a: Vec3, b: Vec3, c: Vec3) -> tuple[Vec3, Vec3, float]:
    ab, ac, ap = _vsub(b, a), _vsub(c, a), _vsub(p, a)
    d1, d2 = _vdot(ab, ap), _vdot(ac, ap)
    if d1 <= 0.0 and d2 <= 0.0: return a, (1.0, 0.0, 0.0), _vnorm(ap)
    bp = _vsub(p, b)
    d3, d4 = _vdot(ab, bp), _vdot(ac, bp)
    if d3 >= 0.0 and d4 <= d3: return b, (0.0, 1.0, 0.0), _vnorm(bp)
    vc = d1 * d4 - d3 * d2
    if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
        v = d1 / max(d1 - d3, 1e-15); q = _vadd(a, _vmul(ab, v))
        return q, (1.0 - v, v, 0.0), _vnorm(_vsub(p, q))
    cp = _vsub(p, c)
    d5, d6 = _vdot(ab, cp), _vdot(ac, cp)
    if d6 >= 0.0 and d5 <= d6: return c, (0.0, 0.0, 1.0), _vnorm(cp)
    vb, va = d5 * d2 - d1 * d6, d3 * d6 - d5 * d4
    if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
        w = d2 / max(d2 - d6, 1e-15); q = _vadd(a, _vmul(ac, w))
        return q, (1.0 - w, 0.0, w), _vnorm(_vsub(p, q))
    if va <= 0.0 and (d4 - d3) >= 0.0 and (d5 - d6) >= 0.0:
        w = (d4 - d3) / max((d4 - d3) + (d5 - d6), 1e-15); q = _vadd(b, _vmul(_vsub(c, b), w))
        return q, (0.0, 1.0 - w, w), _vnorm(_vsub(p, q))
    denom = 1.0 / max(va + vb + vc, 1e-15)
    v, w = vb * denom, vc * denom
    u = 1.0 - v - w
    q = _vadd(_vadd(_vmul(a, u), _vmul(b, v)), _vmul(c, w))
    return q, (u, v, w), _vnorm(_vsub(p, q))

def transfer_skin_weights_barycentric(target_verts: Sequence[Vec3], source_verts: Sequence[Vec3], source_faces: Sequence[Sequence[int]], source_weights: Sequence[Mapping[str, float]], *, max_influences: int = MAX_SKIN_INFLUENCES) -> list[dict[str, float]]:
    require_non_empty_mesh(target_verts, None, "target_mesh")
    tris, out = require_non_empty_mesh(source_verts, source_faces, "source_mesh"), []
    for pt in target_verts:
        best_d, best_tri, best_uvw = float("inf"), tris[0], (1.0, 0.0, 0.0)
        for tri in tris:
            _, uvw, dist = closest_point_on_triangle(pt, source_verts[tri[0]], source_verts[tri[1]], source_verts[tri[2]])
            if dist < best_d: best_d, best_tri, best_uvw = dist, tri, uvw
        blended: dict[str, float] = {}
        for vi, bw in zip(best_tri, best_uvw):
            for bone, val in source_weights[vi].items():
                if bw > 0.0: blended[bone] = blended.get(bone, 0.0) + bw * float(val)
        top = sorted(((w, b) for b, w in blended.items() if w > 0.0), reverse=True)[:max_influences]
        total = sum(w for w, _ in top)
        out.append({b: round(w / total, 6) for w, b in top} if total > 0.0 else {"hips": 1.0})
    return out

def resolve_interaction_states(equipped_parts: Sequence[Mapping[str, Any]], requested_states: Mapping[str, str] | None = None) -> dict[str, Any]:
    req, by_slot, morphs, culls, body_regions = dict(requested_states or {}), {}, {}, {}, set()
    for part in equipped_parts:
        pid = str(part["part_id"])
        by_slot.setdefault(str(part["slot_id"]), []).append(pid)
        morphs[pid], culls[pid] = {}, []
        body_regions.update(str(r) for r in part.get("body_cull_regions", ()))
    resolved, conflicts = {}, []
    for zone, allowed in INTERACTION_ZONE_STATES.items():
        st = req.get(zone, allowed[0])
        if st not in allowed: conflicts.append(f"Invalid state {st!r} for zone {zone!r}; allowed={allowed}"); continue
        resolved[zone] = st
        if (zone, st) in _ZONE_EFFECTS:
            m_specs, (c_slots, c_name), regions = _ZONE_EFFECTS[(zone, st)]
            for m_slots, m_name, m_val in m_specs:
                for pid in (p for s in m_slots for p in by_slot.get(s, ())): morphs[pid][m_name] = m_val
            if c_name:
                for pid in (p for s in c_slots for p in by_slot.get(s, ())): culls[pid].append(c_name)
            if all(any(slot in by_slot for slot in slots) for slots, _, _ in m_specs): body_regions.update(regions)
    valid_regions = {r for r, _ in CULL_REGIONS_24}
    bitmask = sum(1 << idx for idx, (name, _) in enumerate(CULL_REGIONS_24) if name in body_regions)
    return {"valid": len(conflicts) == 0, "resolved_states": resolved, "morph_weights": morphs, "zone_cull_masks": culls, "body_cull_regions": sorted(r for r in body_regions if r in valid_regions), "body_cull_bitmask_32": bitmask, "unresolved_conflicts": conflicts, "clearance_schedule_mm": dict(DEFAULT_LOD_CLEARANCE_MM)}

def bake_eroded_body_cull_mask(culled_regions: Sequence[str], out_png_path: Path | str | None = None, *, width: int = 256, height: int = 256, erode_px: int = 3, component_local_micro_ao: bool = True) -> dict[str, Any]:
    lo, hi = ERODE_PX_RANGE
    if not (lo <= int(erode_px) <= hi): raise ValueError(f"erode_px must be in [{lo}, {hi}], got {erode_px!r}")
    atlas_by_name = {item["name"]: item for item in build_cull_atlas_metadata()}
    unknown = [r for r in culled_regions if r not in atlas_by_name]
    if unknown: raise ValueError(f"Unknown body cull regions: {unknown!r}")
    bitmask, raw, r_px = 0, [False] * (width * height), int(erode_px)
    for rname in sorted(set(culled_regions)):
        rec = atlas_by_name[rname]
        bitmask |= 1 << int(rec["region_id"])
        u0, v0, u1, v1 = rec["uv_rect"]
        for y in range(max(0, int(math.floor((1.0 - v1) * height))), min(height, int(math.ceil((1.0 - v0) * height)))):
            for x in range(max(0, int(math.floor(u0 * width))), min(width, int(math.ceil(u1 * width)))): raw[y * width + x] = True
    eroded = [r_px <= y < height - r_px and r_px <= x < width - r_px and raw[y * width + x] and all(raw[(y + dy) * width + (x + dx)] for dy in range(-r_px, r_px + 1) for dx in range(-r_px, r_px + 1)) for y in range(height) for x in range(width)]
    png_bytes, written = encode_png(width, height, bytearray(b"".join(b"\xff\xff\xff\xff" if f else b"\x00\x00\x00\xff" for f in eroded))), None
    if out_png_path is not None:
        target = Path(out_png_path); target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(png_bytes); written = str(target)
    return {"bitmask_32": bitmask, "uv_mask_path": written or "in_memory_cull_mask.png", "erode_px": r_px, "width": width, "height": height, "raw_culled_px": sum(raw), "eroded_culled_px": sum(eroded), "component_local_micro_ao": bool(component_local_micro_ao), "png_bytes_len": len(png_bytes)}


def drape_garment_in_blender(garment_obj_name: str, body_obj_name: str, *, preferred_backend: str = "auto", rim_solidify_mm: float = 2.0, lod_level: str = "lod0", gpu_available: bool = False) -> dict[str, Any]:
    import bmesh, bpy
    thick_mm = validate_rim_solidify_mm(rim_solidify_mm)
    route = select_cloth_drape_backend(preferred_backend, gpu_available=gpu_available)
    garment, body, bm = bpy.data.objects[garment_obj_name], bpy.data.objects[body_obj_name], bmesh.new()
    bm.from_mesh(garment.data)
    rim_verts = sorted(find_boundary_rim_vertices([tuple(v.index for v in f.verts) for f in bm.faces], ring_depth=1))
    bm.free()
    vg = garment.vertex_groups.get("rim_solidify_vgroup") or garment.vertex_groups.new(name="rim_solidify_vgroup")
    if rim_verts:
        vg.add(rim_verts, 1.0, "REPLACE")
    sw, sol = garment.modifiers.new("DrapeShrinkwrap", "SHRINKWRAP"), garment.modifiers.new("RimSolidify", "SOLIDIFY")
    sw.target, sw.wrap_method, sw.wrap_mode, sw.offset = body, "NEAREST_SURFACEPOINT", "OUTSIDE_SURFACE", (1.8 + DEFAULT_LOD_CLEARANCE_MM.get(lod_level, 0.0)) * 1e-3
    sol.thickness, sol.offset, sol.use_rim_only = thick_mm * 1e-3, 1.0, True
    if rim_verts:
        sol.vertex_group = vg.name
    garment.modifiers.new("GarmentCloth", "CLOTH").settings.quality = 4
    bpy.context.view_layer.update()
    eval_obj = garment.evaluated_get(bpy.context.evaluated_depsgraph_get())
    eval_mesh = eval_obj.to_mesh()
    vert_count, poly_count = len(eval_mesh.vertices), len(eval_mesh.polygons)
    eval_obj.to_mesh_clear()
    return {"backend": "blender_builtin_shrinkwrap_cloth", "fallback_used": preferred_backend != "blender_builtin_shrinkwrap_cloth", "selected_backend": route["backend"],
            "rim_solidify_mm": thick_mm, "rim_vertex_count": len(rim_verts), "lod_level": lod_level, "evaluated_vertices": vert_count, "evaluated_faces": poly_count}
