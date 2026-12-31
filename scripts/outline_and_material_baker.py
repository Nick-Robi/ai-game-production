from __future__ import annotations

import math
import struct
from pathlib import Path
from typing import Any, Sequence

from scripts.calibration_diff_oracle import encode_png

OUTLINE_CHANNEL_VRM = "vrm_smooth_normal"
OUTLINE_CHANNEL_TEXCOORD2 = "texcoord2_octahedral"
FORBIDDEN_OUTLINE_CHANNEL = "COLOR_0"
VRM_SEAM_MIN_DOT = 0.995
SKINNED_SEAM_MIN_DOT = 0.9995
DELIGHTED_SRGB_MIN = 35
DELIGHTED_SRGB_MAX = 235


def _dot3(a: Sequence[float], b: Sequence[float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross3(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _sub3(a: Sequence[float], b: Sequence[float]) -> tuple[float, float, float]:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _normalize3(v: Sequence[float]) -> tuple[float, float, float]:
    mag = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    return (0.0, 0.0, 1.0) if mag <= 1e-12 else (v[0] / mag, v[1] / mag, v[2] / mag)


def _weld_groups(vertices: Sequence[Sequence[float]], eps: float = 1e-6) -> list[list[int]]:
    n = len(vertices)
    if n == 0:
        return []
    cell = max(float(eps), 1e-9)
    eps2 = cell * cell
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    buckets: dict[tuple[int, int, int], list[int]] = {}
    for idx, v in enumerate(vertices):
        gx, gy, gz = int(math.floor(v[0] / cell)), int(math.floor(v[1] / cell)), int(math.floor(v[2] / cell))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for other in buckets.get((gx + dx, gy + dy, gz + dz), ()):
                        ov = vertices[other]
                        if (v[0] - ov[0]) ** 2 + (v[1] - ov[1]) ** 2 + (v[2] - ov[2]) ** 2 <= eps2:
                            ra, rb = find(idx), find(other)
                            if ra != rb:
                                parent[max(ra, rb)] = min(ra, rb)
        buckets.setdefault((gx, gy, gz), []).append(idx)

    grouped: dict[int, list[int]] = {}
    for idx in range(n):
        grouped.setdefault(find(idx), []).append(idx)
    return list(grouped.values())


def compute_welded_smooth_normals(
    vertices: Sequence[Sequence[float]],
    faces: Sequence[Sequence[int]],
    eps: float = 1e-6,
) -> list[tuple[float, float, float]]:
    groups = _weld_groups(vertices, eps=eps)
    vert_to_group = [0] * len(vertices)
    for g_idx, members in enumerate(groups):
        for v_idx in members:
            vert_to_group[v_idx] = g_idx
    accum = [[0.0, 0.0, 0.0] for _ in range(len(groups))]
    for face in faces:
        for k in range(1, len(face) - 1):
            tri = (int(face[0]), int(face[k]), int(face[k + 1]))
            p0, p1, p2 = vertices[tri[0]], vertices[tri[1]], vertices[tri[2]]
            cr = _cross3(_sub3(p1, p0), _sub3(p2, p0))
            area2 = math.sqrt(_dot3(cr, cr))
            if area2 <= 1e-18:
                continue
            fn = (cr[0] / area2, cr[1] / area2, cr[2] / area2)
            area = 0.5 * area2
            pts = (p0, p1, p2)
            for corner in range(3):
                u = _normalize3(_sub3(pts[(corner + 1) % 3], pts[corner]))
                w = _normalize3(_sub3(pts[(corner + 2) % 3], pts[corner]))
                wt = area * math.acos(max(-1.0, min(1.0, _dot3(u, w))))
                g_id = vert_to_group[tri[corner]]
                accum[g_id][0] += fn[0] * wt
                accum[g_id][1] += fn[1] * wt
                accum[g_id][2] += fn[2] * wt
    group_normals = [_normalize3(vec) for vec in accum]
    return [group_normals[vert_to_group[i]] for i in range(len(vertices))]


def _check_seam_continuity(vertices: Sequence[Sequence[float]], normals: Sequence[Sequence[float]], eps: float = 1e-6) -> tuple[float, int]:
    min_dot, pair_count = 1.0, 0
    for members in _weld_groups(vertices, eps=eps):
        for i in range(len(members)):
            ni = _normalize3(normals[members[i]])
            for j in range(i + 1, len(members)):
                min_dot = min(min_dot, _dot3(ni, _normalize3(normals[members[j]])))
                pair_count += 1
    return min_dot, pair_count


def _build_outline_width_mask_rgba(width: int, height: int) -> bytes:
    buf = bytearray(width * height * 4)
    for y in range(height):
        v = (y + 0.5) / height
        for x in range(width):
            u = (x + 0.5) / width
            in_left_eye = ((u - 0.36) / 0.11) ** 2 + ((v - 0.38) / 0.08) ** 2 <= 1.0
            in_right_eye = ((u - 0.64) / 0.11) ** 2 + ((v - 0.38) / 0.08) ** 2 <= 1.0
            in_nose = abs(u - 0.50) <= 0.045 and 0.34 <= v <= 0.62
            in_lips = ((u - 0.50) / 0.12) ** 2 + ((v - 0.72) / 0.055) ** 2 <= 1.0
            on_outer = u <= 0.14 or u >= 0.86 or v <= 0.14 or v >= 0.86
            g_val = 0 if (in_left_eye or in_right_eye or in_nose or in_lips) else (255 if on_outer else 200)
            idx = (y * width + x) * 4
            buf[idx : idx + 4] = bytes((g_val, g_val, g_val, 255))
    return bytes(buf)


def bake_vrm_smooth_normals(
    vertices: Sequence[Sequence[float]],
    faces: Sequence[Sequence[int]],
    *,
    eps: float = 1e-6,
    mask_size: int = 64,
    out_mask_png: Path | str | None = None,
) -> dict[str, Any]:
    smooth = compute_welded_smooth_normals(vertices, faces, eps=eps)
    min_dot, pair_count = _check_seam_continuity(vertices, smooth, eps=eps)
    png_bytes = encode_png(mask_size, mask_size, _build_outline_width_mask_rgba(mask_size, mask_size))
    written_path: str | None = None
    if out_mask_png is not None:
        target = Path(out_mask_png)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(png_bytes)
        written_path = str(target)
    errors = [f"VRM seam normal continuity {min_dot:.6f} below {VRM_SEAM_MIN_DOT}"] if min_dot < VRM_SEAM_MIN_DOT else []
    return {
        "valid": len(errors) == 0,
        "outline_channel": OUTLINE_CHANNEL_VRM,
        "uses_color_0": False,
        "smooth_normals": smooth,
        "min_seam_dot": min_dot,
        "seam_pair_count": pair_count,
        "outline_width_mask_size": mask_size,
        "outline_width_png_bytes": png_bytes,
        "outline_width_mask_path": written_path,
        "errors": errors,
    }


def _sign_not_zero(val: float) -> float:
    return 1.0 if val >= 0.0 else -1.0


def oct_encode(normal: Sequence[float]) -> tuple[float, float]:
    nx, ny, nz = _normalize3(normal)
    l1 = abs(nx) + abs(ny) + abs(nz)
    px, py = nx / l1, ny / l1
    if nz < 0.0:
        px, py = (1.0 - abs(py)) * _sign_not_zero(px), (1.0 - abs(px)) * _sign_not_zero(py)
    return struct.unpack("<2f", struct.pack("<2f", px, py))


def oct_decode(encoded: Sequence[float]) -> tuple[float, float, float]:
    ex, ey = float(encoded[0]), float(encoded[1])
    nz = 1.0 - abs(ex) - abs(ey)
    if nz < 0.0:
        nx, ny = (1.0 - abs(ey)) * _sign_not_zero(ex), (1.0 - abs(ex)) * _sign_not_zero(ey)
    else:
        nx, ny = ex, ey
    return _normalize3((nx, ny, nz))


def _orthonormal_tbn(normal: Sequence[float], tangent_xyzw: Sequence[float]) -> tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]:
    n = _normalize3(normal)
    t_raw = (float(tangent_xyzw[0]), float(tangent_xyzw[1]), float(tangent_xyzw[2]))
    t_w = 1.0 if float(tangent_xyzw[3]) >= 0.0 else -1.0
    proj = _dot3(n, t_raw)
    t_ortho = _normalize3((t_raw[0] - n[0] * proj, t_raw[1] - n[1] * proj, t_raw[2] - n[2] * proj))
    cr = _cross3(n, t_ortho)
    return t_ortho, (cr[0] * t_w, cr[1] * t_w, cr[2] * t_w), n


def encode_texcoord2_octahedral_outlines(
    vertices: Sequence[Sequence[float]],
    faces: Sequence[Sequence[int]],
    normals: Sequence[Sequence[float]],
    tangents: Sequence[Sequence[float]],
    *,
    eps: float = 1e-6,
) -> dict[str, Any]:
    if not (len(vertices) == len(normals) == len(tangents)):
        raise ValueError("vertices, normals, and tangents must have identical lengths")
    smooth = compute_welded_smooth_normals(vertices, faces, eps=eps)
    texcoord2: list[tuple[float, float]] = []
    for n_smooth, n_geo, tan in zip(smooth, normals, tangents):
        t_p, b_p, n_p = _orthonormal_tbn(n_geo, tan)
        texcoord2.append(oct_encode((_dot3(n_smooth, t_p), _dot3(n_smooth, b_p), _dot3(n_smooth, n_p))))
    return {
        "valid": True,
        "outline_channel": OUTLINE_CHANNEL_TEXCOORD2,
        "attribute": "TEXCOORD_2",
        "component_type": "FLOAT32",
        "uses_color_0": False,
        "texcoord2": texcoord2,
        "smooth_normals": smooth,
        "vertex_count": len(vertices),
    }


def decode_skinned_outline_normal(
    texcoord2_uv: Sequence[float],
    skinned_normal: Sequence[float],
    skinned_tangent_xyzw: Sequence[float],
) -> tuple[float, float, float]:
    n_ts = oct_decode(texcoord2_uv)
    t_p, b_p, n_p = _orthonormal_tbn(skinned_normal, skinned_tangent_xyzw)
    return _normalize3((
        n_ts[0] * t_p[0] + n_ts[1] * b_p[0] + n_ts[2] * n_p[0],
        n_ts[0] * t_p[1] + n_ts[1] * b_p[1] + n_ts[2] * n_p[1],
        n_ts[0] * t_p[2] + n_ts[1] * b_p[2] + n_ts[2] * n_p[2],
    ))


def skin_normal_and_tangent(
    normal: Sequence[float],
    tangent_xyzw: Sequence[float],
    mat3: Sequence[Sequence[float]],
) -> tuple[tuple[float, float, float], tuple[float, float, float, float]]:
    (a, b, c), (d, e, f), (g, h, i) = mat3[0], mat3[1], mat3[2]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) <= 1e-12:
        raise ValueError("Singular 3x3 skinning matrix")
    inv_t = (
        ((e * i - f * h) / det, -(d * i - f * g) / det, (d * h - e * g) / det),
        (-(b * i - c * h) / det, (a * i - c * g) / det, -(a * h - b * g) / det),
        ((b * f - c * e) / det, -(a * f - c * d) / det, (a * e - b * d) / det),
    )
    nx, ny, nz = normal
    sn = _normalize3((_dot3(inv_t[0], (nx, ny, nz)), _dot3(inv_t[1], (nx, ny, nz)), _dot3(inv_t[2], (nx, ny, nz))))
    tx, ty, tz, tw = tangent_xyzw
    st = _normalize3((a * tx + b * ty + c * tz, d * tx + e * ty + f * tz, g * tx + h * ty + i * tz))
    handedness = 1.0 if float(tw) >= 0.0 else -1.0
    return sn, (st[0], st[1], st[2], -handedness if det < 0 else handedness)


def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _linear_to_srgb(c: float) -> float:
    cl = max(0.0, min(1.0, c))
    return 12.92 * cl if cl <= 0.0031308 else 1.055 * (cl ** (1.0 / 2.4)) - 0.055


def srgb_to_oklch(srgb: Sequence[float]) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_linear(max(0.0, min(1.0, float(c)))) for c in srgb)
    l_ = math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m_ = math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s_ = math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    ok_l = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    ok_a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    ok_b = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    chroma = math.hypot(ok_a, ok_b)
    hue = (math.degrees(math.atan2(ok_b, ok_a)) % 360.0) if chroma > 1e-9 else 0.0
    return (ok_l, chroma, hue)


def oklch_to_srgb(oklch: Sequence[float]) -> tuple[float, float, float]:
    ok_l, chroma, rad = float(oklch[0]), max(0.0, float(oklch[1])), math.radians(float(oklch[2]))
    ok_a, ok_b = chroma * math.cos(rad), chroma * math.sin(rad)
    l_lin = (ok_l + 0.3963377774 * ok_a + 0.2158037573 * ok_b) ** 3
    m_lin = (ok_l - 0.1055613458 * ok_a - 0.0638541728 * ok_b) ** 3
    s_lin = (ok_l - 0.0894841775 * ok_a - 1.2914855480 * ok_b) ** 3
    r = +4.0767416621 * l_lin - 3.3077115913 * m_lin + 0.2309699292 * s_lin
    g = -1.2684380046 * l_lin + 2.6097574011 * m_lin - 0.3413193965 * s_lin
    b = -0.0041960863 * l_lin - 0.7034186147 * m_lin + 1.7076147010 * s_lin
    return (_linear_to_srgb(r), _linear_to_srgb(g), _linear_to_srgb(b))


def derive_mtoon_palette_oklch(base_srgb: Sequence[float], *, hue_shift_deg: float | None = None) -> dict[str, Any]:
    raw = [float(c) for c in base_srgb]
    srgb_255 = raw if max(raw) > 1.0 else [c * 255.0 for c in raw]
    delighted_ok = all(DELIGHTED_SRGB_MIN <= c <= DELIGHTED_SRGB_MAX for c in srgb_255)
    norm_srgb = tuple(max(DELIGHTED_SRGB_MIN, min(DELIGHTED_SRGB_MAX, c)) / 255.0 for c in srgb_255)
    ok_l, ok_c, ok_h = srgb_to_oklch(norm_srgb)
    delta_h = float(hue_shift_deg) if hue_shift_deg is not None else (-12.0 if ok_h < 180.0 else 12.0)
    shade_oklch = (max(0.05, min(0.95, ok_l * 0.68)), min(0.37, ok_c * 1.15), (ok_h + delta_h) % 360.0)
    outline_oklch = (max(0.08, min(0.45, ok_l * 0.32)), min(0.37, ok_c * 0.90), shade_oklch[2])
    return {
        "delighted_range_ok": delighted_ok,
        "baseColorFactor": [round(c, 6) for c in norm_srgb] + [1.0],
        "shadeColorFactor": [round(c, 6) for c in oklch_to_srgb(shade_oklch)],
        "outlineColorFactor": [round(c, 6) for c in oklch_to_srgb(outline_oklch)],
        "oklch_dual_materials": {
            "pbr_albedo_oklch": [round(ok_l, 6), round(ok_c, 6), round(ok_h, 4)],
            "mtoon_lit_oklch": [round(ok_l, 6), round(ok_c, 6), round(ok_h, 4)],
            "mtoon_shade_oklch": [round(shade_oklch[0], 6), round(shade_oklch[1], 6), round(shade_oklch[2], 4)],
        },
        "outline_oklch": [round(outline_oklch[0], 6), round(outline_oklch[1], 6), round(outline_oklch[2], 4)],
    }


def generate_face_sdf_map(size: int = 64, out_path: Path | str | None = None) -> dict[str, Any]:
    if size < 16:
        raise ValueError(f"Face SDF map size must be >= 16, got {size}")
    buf = bytearray(size * size * 4)
    min_val, max_val = 255, 0
    for y in range(size):
        v = (y + 0.5) / size
        brow_band = math.exp(-((v - 0.28) / 0.08) ** 2)
        nose_band = math.exp(-((v - 0.50) / 0.14) ** 2)
        cheek_band = math.exp(-((v - 0.62) / 0.16) ** 2)
        chin_band = math.exp(-((v - 0.86) / 0.09) ** 2)
        for x in range(size):
            dx = ((x + 0.5) / size) - 0.5
            val = 0.5 + 0.88 * dx
            val += 0.065 * nose_band * math.tanh(dx * 16.0) * math.exp(-((dx / 0.18) ** 2))
            val -= 0.04 * brow_band * (1.0 - min(1.0, abs(dx) * 2.4))
            val += 0.035 * cheek_band * math.sin(dx * math.pi)
            val -= 0.05 * chin_band * math.exp(-((dx / 0.22) ** 2))
            b_val = int(round(max(0.0, min(1.0, val)) * 255.0))
            min_val, max_val = min(min_val, b_val), max(max_val, b_val)
            idx = (y * size + x) * 4
            buf[idx : idx + 4] = bytes((b_val, b_val, b_val, 255))
    png_bytes = encode_png(size, size, bytes(buf))
    written_path: str | None = None
    if out_path is not None:
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(png_bytes)
        written_path = str(target)
    return {"valid": True, "width": size, "height": size, "min_value": min_val, "max_value": max_val, "png_bytes": png_bytes, "path": written_path}


def bake_outline_channel_in_blender(obj: Any, *, uv_layer_name: str = "TEXCOORD_2", eps: float = 1e-6) -> dict[str, Any]:
    import bpy

    if uv_layer_name.upper() == FORBIDDEN_OUTLINE_CHANNEL:
        raise ValueError("COLOR_0 outline channel is forbidden; use TEXCOORD_2")
    if obj is None or getattr(obj, "type", None) != "MESH":
        raise ValueError("Expected a Blender MESH object")
    mesh = obj.data
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")
    mesh.calc_tangents()
    loop_verts = [(mesh.vertices[lp.vertex_index].co.x, mesh.vertices[lp.vertex_index].co.y, mesh.vertices[lp.vertex_index].co.z) for lp in mesh.loops]
    loop_normals = [(lp.normal.x, lp.normal.y, lp.normal.z) for lp in mesh.loops]
    loop_tangents = [(lp.tangent.x, lp.tangent.y, lp.tangent.z, lp.bitangent_sign) for lp in mesh.loops]
    loop_faces = [tuple(poly.loop_indices) for poly in mesh.polygons]
    baked = encode_texcoord2_octahedral_outlines(loop_verts, loop_faces, loop_normals, loop_tangents, eps=eps)
    uv_layer = mesh.uv_layers.get(uv_layer_name) or mesh.uv_layers.new(name=uv_layer_name)
    for lp_idx, uv in enumerate(baked["texcoord2"]):
        uv_layer.data[lp_idx].uv = uv
    mesh.free_tangents()
    mesh.update()
    if getattr(bpy.context, "view_layer", None) is not None:
        bpy.context.view_layer.update()
    return {**baked, "uv_layer_name": uv_layer_name}
