from __future__ import annotations

import json
import math
from pathlib import Path
import struct
from typing import Any

GLB_MAGIC = 0x46546C67
GLB_VERSION = 2
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942
ACCESSOR_TYPE_COUNTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
COMPONENT_FORMATS: dict[int, tuple[str, int]] = {
    5120: ("b", 1),
    5121: ("B", 1),
    5122: ("h", 2),
    5123: ("H", 2),
    5125: ("I", 4),
    5126: ("f", 4),
}

DEFAULT_STANDARD_FACE_CONTRACT: dict[str, tuple[float, float]] = {
    "eye_left_outer": (0.28, 0.40),
    "eye_left_inner": (0.42, 0.40),
    "eye_right_inner": (0.58, 0.40),
    "eye_right_outer": (0.72, 0.40),
    "brow_left_arch": (0.34, 0.30),
    "brow_right_arch": (0.66, 0.30),
    "nose_tip": (0.50, 0.56),
    "mouth_left": (0.40, 0.72),
    "mouth_right": (0.60, 0.72),
    "chin_tip": (0.50, 0.88),
}


def compute_ellipsoid_face_normals(
    positions: list[tuple[float, float, float]],
    raw_normals: list[tuple[float, float, float]] | None = None,
    face_vertex_mask: list[bool] | None = None,
    tilt_deg: float = 10.0,
    strength: float = 0.72,
) -> list[tuple[float, float, float]]:
    if not positions:
        return []
    n_verts = len(positions)
    mask = [True] * n_verts if face_vertex_mask is None else list(face_vertex_mask)
    active_pts = [p for p, m in zip(positions, mask) if m] or positions
    xs = [p[0] for p in active_pts]
    ys = [p[1] for p in active_pts]
    zs = [p[2] for p in active_pts]
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))
    cz = 0.5 * (min(zs) + max(zs))
    rx = max(0.5 * (max(xs) - min(xs)), 1e-4)
    ry = max(0.5 * (max(ys) - min(ys)), 1e-4)
    rz = max(0.5 * (max(zs) - min(zs)), 1e-4)
    rad = math.radians(tilt_deg)
    cos_t = math.cos(rad)
    sin_t = math.sin(rad)

    out: list[tuple[float, float, float]] = []
    for idx, (px, py, pz) in enumerate(positions):
        dx = (px - cx) / rx
        dy = (py - cy) / ry
        dz = (pz - cz) / rz
        ty = dy * cos_t - dz * sin_t
        tz = dy * sin_t + dz * cos_t
        ex, ey_t, ez_t = dx / rx, ty / ry, tz / rz
        ey = ey_t * cos_t + ez_t * sin_t
        ez = -ey_t * sin_t + ez_t * cos_t
        e_len = math.sqrt(ex * ex + ey * ey + ez * ez)
        if e_len > 1e-12:
            en = (ex / e_len, ey / e_len, ez / e_len)
        else:
            en = (0.0, -1.0, 0.0)
        if raw_normals is not None and idx < len(raw_normals):
            rn = raw_normals[idx]
        else:
            rn = en
        w = strength if mask[idx] else 0.0
        bx = (1.0 - w) * rn[0] + w * en[0]
        by = (1.0 - w) * rn[1] + w * en[1]
        bz = (1.0 - w) * rn[2] + w * en[2]
        b_len = math.sqrt(bx * bx + by * by + bz * bz)
        if b_len > 1e-12:
            out.append((bx / b_len, by / b_len, bz / b_len))
        else:
            out.append(en)
    return out


def estimate_geometric_face_landmarks(
    positions: list[tuple[float, float, float]],
    face_vertex_mask: list[bool] | None = None,
) -> dict[str, tuple[float, float, float]]:
    pts = [p for p, m in zip(positions, face_vertex_mask)] if face_vertex_mask else positions
    if not pts:
        pts = positions
    if not pts:
        raise ValueError("Empty vertex positions for facial landmark estimation")
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    zs = [p[2] for p in pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    min_z, max_z = min(zs), max(zs)
    cx = 0.5 * (min_x + max_x)
    half_w = max(0.5 * (max_x - min_x), 1e-4)
    h = max(max_z - min_z, 1e-4)
    front_y = min_y + 0.12 * (max_y - min_y)

    rel_offsets: dict[str, tuple[float, float, float]] = {
        "eye_left_outer": (-0.55, 0.10, 0.58),
        "eye_left_inner": (-0.18, 0.02, 0.58),
        "eye_right_inner": (0.18, 0.02, 0.58),
        "eye_right_outer": (0.55, 0.10, 0.58),
        "brow_left_arch": (-0.36, 0.04, 0.72),
        "brow_right_arch": (0.36, 0.04, 0.72),
        "nose_tip": (0.0, -0.06, 0.42),
        "mouth_left": (-0.22, 0.04, 0.25),
        "mouth_right": (0.22, 0.04, 0.25),
        "chin_tip": (0.0, 0.08, 0.05),
    }
    return {
        name: (cx + rx * half_w, front_y + ry * half_w, min_z + rz * h)
        for name, (rx, ry, rz) in rel_offsets.items()
    }


def map_2d_keypoints_to_3d(
    keypoints_2d: dict[str, tuple[float, float]],
    raycast_hits: dict[str, tuple[float, float, float]],
) -> dict[str, tuple[float, float, float]]:
    mapped: dict[str, tuple[float, float, float]] = {}
    for name in keypoints_2d:
        hit = raycast_hits.get(name)
        if hit is not None and len(hit) == 3:
            mapped[name] = (float(hit[0]), float(hit[1]), float(hit[2]))
    return mapped


def build_facial_socket_anchors(landmarks_3d: dict[str, tuple[float, float, float]]) -> dict[str, Any]:
    def _mid(k1: str, k2: str) -> list[float] | None:
        if k1 in landmarks_3d and k2 in landmarks_3d:
            p1, p2 = landmarks_3d[k1], landmarks_3d[k2]
            return [round(0.5 * (p1[i] + p2[i]), 6) for i in range(3)]
        return None

    return {
        "schema_version": "1.0.0",
        "mode": "model_first_layered_sockets",
        "eye_l": _mid("eye_left_outer", "eye_left_inner"),
        "eye_r": _mid("eye_right_inner", "eye_right_outer"),
        "brow_l": list(landmarks_3d["brow_left_arch"]) if "brow_left_arch" in landmarks_3d else None,
        "brow_r": list(landmarks_3d["brow_right_arch"]) if "brow_right_arch" in landmarks_3d else None,
        "mouth_center": _mid("mouth_left", "mouth_right"),
        "landmarks_3d": {k: [round(v[0], 6), round(v[1], 6), round(v[2], 6)] for k, v in landmarks_3d.items()},
    }


def _tps_kernel(d2: float, dim: int) -> float:
    if dim == 2:
        return d2 * math.log(d2) if d2 > 1e-24 else 0.0
    return math.sqrt(max(d2, 0.0))


def _solve_linear_system(mat_a: list[list[float]], rhs: list[list[float]]) -> list[list[float]]:
    n = len(mat_a)
    cols = len(rhs[0])
    aug = [list(mat_a[r]) + list(rhs[r]) for r in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[piv][col]) < 1e-14:
            aug[piv][col] = 1e-12
        aug[col], aug[piv] = aug[piv], aug[col]
        inv = 1.0 / aug[col][col]
        for j in range(col, n + cols):
            aug[col][j] *= inv
        for r in range(n):
            if r == col or abs(aug[r][col]) < 1e-16:
                continue
            factor = aug[r][col]
            for j in range(col, n + cols):
                aug[r][j] -= factor * aug[col][j]
    return [aug[r][n:] for r in range(n)]


def fit_tps(src_pts: list[tuple[float, ...]], dst_uv: list[tuple[float, float]], reg: float = 1e-7) -> dict[str, Any]:
    n = len(src_pts)
    dim = len(src_pts[0])
    if n < dim + 1:
        raise ValueError(f"Need at least {dim + 1} landmarks for {dim}D TPS, got {n}")
    center = [sum(p[d] for p in src_pts) / n for d in range(dim)]
    centered = [[p[d] - center[d] for d in range(dim)] for p in src_pts]
    mean_r2 = sum(sum(v * v for v in row) for row in centered) / n
    scale = max(math.sqrt(mean_r2), 1e-6)
    ctrl = [[row[d] / scale for d in range(dim)] for row in centered]

    size = n + dim + 1
    sys_mat = [[0.0] * size for _ in range(size)]
    for i in range(n):
        for j in range(n):
            d2 = sum((ctrl[i][d] - ctrl[j][d]) ** 2 for d in range(dim))
            sys_mat[i][j] = _tps_kernel(d2, dim) + (reg if i == j else 0.0)
        sys_mat[i][n] = 1.0
        sys_mat[n][i] = 1.0
        for d in range(dim):
            sys_mat[i][n + 1 + d] = ctrl[i][d]
            sys_mat[n + 1 + d][i] = ctrl[i][d]
    rhs = [[dst_uv[i][0], dst_uv[i][1]] for i in range(n)] + [[0.0, 0.0] for _ in range(dim + 1)]
    sol = _solve_linear_system(sys_mat, rhs)
    return {"ctrl": ctrl, "center": center, "scale": scale, "dim": dim, "weights": sol[:n], "affine": sol[n:]}


def remap_uv1_coords(
    query_points: list[tuple[float, ...]],
    src_landmarks: dict[str, list[float] | tuple[float, ...]],
    contract_landmarks: dict[str, tuple[float, float]],
    face_vertex_mask: list[bool] | None = None,
    flip_v_for_gltf: bool = True,
    reg: float = 1e-7,
) -> list[tuple[float, float]]:
    if not query_points:
        return []
    shared = [k for k in src_landmarks if k in contract_landmarks]
    src_pts = [tuple(float(v) for v in src_landmarks[k]) for k in shared]
    dst_pts = [contract_landmarks[k] for k in shared]
    warp = fit_tps(src_pts, dst_pts, reg=reg)
    dim = warp["dim"]
    ctrl = warp["ctrl"]
    center = warp["center"]
    scale = warp["scale"]
    weights = warp["weights"]
    affine = warp["affine"]
    mask = [True] * len(query_points) if face_vertex_mask is None else face_vertex_mask

    out: list[tuple[float, float]] = []
    for idx, pt in enumerate(query_points):
        if not mask[idx]:
            out.append((0.0, 0.0))
            continue
        norm = [(pt[d] - center[d]) / scale for d in range(dim)]
        u = affine[0][0] + sum(affine[1 + d][0] * norm[d] for d in range(dim))
        v = affine[0][1] + sum(affine[1 + d][1] * norm[d] for d in range(dim))
        for k_idx, c_pt in enumerate(ctrl):
            d2 = sum((norm[d] - c_pt[d]) ** 2 for d in range(dim))
            kv = _tps_kernel(d2, dim)
            u += weights[k_idx][0] * kv
            v += weights[k_idx][1] * kv
        # WHY(invariant): Clamp `TEXCOORD_1` into [0.002, 0.998] so UV-space shader masks stay off wrapping borders.
        u = max(0.002, min(0.998, u))
        v = max(0.002, min(0.998, v))
        if flip_v_for_gltf:
            v = 1.0 - v
        out.append((u, v))
    return out


def load_contract_landmarks(contract_path: Path | None) -> dict[str, tuple[float, float]]:
    if contract_path is None:
        return dict(DEFAULT_STANDARD_FACE_CONTRACT)
    data = json.loads(contract_path.read_text(encoding="utf-8"))
    landmarks = data.get("landmarks") or {}
    out: dict[str, tuple[float, float]] = {}
    for name, entry in landmarks.items():
        uv = entry.get("uv") if isinstance(entry, dict) else entry
        if isinstance(uv, (list, tuple)) and len(uv) == 2:
            out[str(name)] = (float(uv[0]), float(uv[1]))
    if not out:
        raise ValueError(f"No valid landmarks found in contract: {contract_path}")
    return out


def read_glb(path: Path) -> tuple[dict[str, Any], bytes]:
    raw = path.read_bytes()
    if len(raw) < 20:
        raise ValueError(f"Truncated GLB file: {path}")
    magic, version, total_len = struct.unpack_from("<III", raw, 0)
    if magic != GLB_MAGIC or version != GLB_VERSION or total_len > len(raw):
        raise ValueError(f"Invalid GLB header in {path}")
    offset = 12
    gltf_obj: dict[str, Any] | None = None
    bin_bytes = b""
    while offset < total_len:
        chunk_len, chunk_type = struct.unpack_from("<II", raw, offset)
        offset += 8
        chunk_data = raw[offset : offset + chunk_len]
        offset += chunk_len
        if chunk_type == CHUNK_JSON:
            gltf_obj = json.loads(chunk_data.decode("utf-8").rstrip(" \x00"))
        elif chunk_type == CHUNK_BIN:
            bin_bytes = chunk_data
    if gltf_obj is None:
        raise ValueError(f"Missing JSON chunk in {path}")
    return gltf_obj, bin_bytes


def write_glb(path: Path, gltf_obj: dict[str, Any], bin_bytes: bytes) -> None:
    json_raw = json.dumps(gltf_obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    json_pad = (-len(json_raw)) % 4
    json_chunk = json_raw + b" " * json_pad
    bin_pad = (-len(bin_bytes)) % 4
    bin_chunk = bin_bytes + b"\x00" * bin_pad
    total_len = 12 + 8 + len(json_chunk) + (8 + len(bin_chunk) if bin_chunk else 0)
    header = struct.pack("<III", GLB_MAGIC, GLB_VERSION, total_len)
    parts = [header, struct.pack("<II", len(json_chunk), CHUNK_JSON), json_chunk]
    if bin_chunk:
        parts.extend([struct.pack("<II", len(bin_chunk), CHUNK_BIN), bin_chunk])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(parts))


def _read_accessor_vec(gltf_obj: dict[str, Any], bin_bytes: bytes, acc_idx: int) -> list[tuple[float, ...]]:
    acc = gltf_obj["accessors"][acc_idx]
    bv = gltf_obj["bufferViews"][acc["bufferView"]]
    count = int(acc["count"])
    comp_fmt, comp_size = COMPONENT_FORMATS[int(acc["componentType"])]
    t_count = ACCESSOR_TYPE_COUNTS[acc["type"]]
    stride = int(bv.get("byteStride") or (comp_size * t_count))
    base = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    rows: list[tuple[float, ...]] = []
    for i in range(count):
        off = base + i * stride
        vals = struct.unpack_from("<" + comp_fmt * t_count, bin_bytes, off)
        rows.append(tuple(float(v) for v in vals))
    return rows


def distinct_paths(inputs, outputs):
    protected = [path.resolve() for path in inputs if path is not None]
    for raw in outputs:
        if raw is None:
            continue
        path = raw.resolve()
        if path in protected or any(path.exists() and other.exists() and path.samefile(other) for other in protected):
            raise ValueError(f"Output aliases another input or output: {path}")
        protected.append(path)


def remap_glb_uv1(
    in_glb: Path,
    out_glb: Path,
    contract_path: Path | None = None,
    landmarks_json: Path | None = None,
    landmark_space: str = "position",
    flip_v_for_gltf: bool = True,
) -> dict[str, Any]:
    distinct_paths([in_glb, contract_path, landmarks_json], [out_glb])
    gltf_obj, bin_bytes = read_glb(in_glb)
    contract = load_contract_landmarks(contract_path)
    src_landmarks_raw: dict[str, Any] = {}
    if landmarks_json is not None and landmarks_json.is_file():
        lm_doc = json.loads(landmarks_json.read_text(encoding="utf-8"))
        src_landmarks_raw = lm_doc.get("landmarks_3d") or lm_doc.get("landmarks") or lm_doc

    buf_data = bytearray(bin_bytes)
    updated_primitives = 0
    for mesh in gltf_obj.get("meshes") or []:
        for prim in mesh.get("primitives") or []:
            attrs = prim.get("attributes") or {}
            attr_name = "POSITION" if landmark_space == "position" else "TEXCOORD_0"
            if attr_name not in attrs:
                continue
            pts = _read_accessor_vec(gltf_obj, bytes(buf_data), int(attrs[attr_name]))
            src_lm = src_landmarks_raw
            if not src_lm and landmark_space == "position":
                src_lm = estimate_geometric_face_landmarks([(p[0], p[1], p[2]) for p in pts])
            uv1 = remap_uv1_coords(pts, src_lm, contract, flip_v_for_gltf=flip_v_for_gltf)
            if len(buf_data) % 4 != 0:
                buf_data.extend(b"\x00" * (4 - (len(buf_data) % 4)))
            bv_offset = len(buf_data)
            for u_val, v_val in uv1:
                buf_data.extend(struct.pack("<ff", u_val, v_val))
            bv_len = len(buf_data) - bv_offset
            bv_idx = len(gltf_obj.setdefault("bufferViews", []))
            gltf_obj["bufferViews"].append({"buffer": 0, "byteOffset": bv_offset, "byteLength": bv_len, "target": 34962})
            min_u = min(c[0] for c in uv1) if uv1 else 0.0
            min_v = min(c[1] for c in uv1) if uv1 else 0.0
            max_u = max(c[0] for c in uv1) if uv1 else 0.0
            max_v = max(c[1] for c in uv1) if uv1 else 0.0
            acc_idx = len(gltf_obj.setdefault("accessors", []))
            gltf_obj["accessors"].append({
                "bufferView": bv_idx,
                "componentType": 5126,
                "count": len(uv1),
                "type": "VEC2",
                "min": [min_u, min_v],
                "max": [max_u, max_v],
            })
            attrs["TEXCOORD_1"] = acc_idx
            updated_primitives += 1

    if gltf_obj.get("buffers"):
        gltf_obj["buffers"][0]["byteLength"] = len(buf_data)
    write_glb(out_glb, gltf_obj, bytes(buf_data))
    return {"schema_version": "1.0.0", "out_glb": str(out_glb), "updated_primitives": updated_primitives}
