#!/usr/bin/env python3
from __future__ import annotations

import argparse, ast, importlib.util, json, math, struct, zlib
from collections import Counter, deque
from pathlib import Path
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = "1.0.0"
DEFAULT_NORMAL_TOL_DEG, DEFAULT_DEPTH_TOL_MM, DEFAULT_MAX_ASYM_PX = 4.5, 0.35, 4.0
DEFAULT_PART_LABELS: dict[int, str] = {1: "head_skull", 2: "face_front", 3: "eyes_brow", 4: "nose_mouth", 5: "jaw_chin", 6: "neck", 7: "torso", 8: "hair", 9: "garment", 10: "limbs"}
_NPY_FMT: dict[str, tuple[str, int]] = {"<f4": ("<f", 4), ">f4": (">f", 4), "<f8": ("<d", 8), ">f8": (">d", 8), "<i4": ("<i", 4), "<u2": ("<H", 2), "|u1": ("B", 1)}

def _is_finite(val: Any) -> bool: return not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(float(val))
def _req_float(val: Any, name: str, *, lo: float | None = None, hi: float | None = None) -> float:
    if not _is_finite(val): raise ValueError(f"{name} must be finite, got {val!r}")
    fv = float(val)
    if (lo is not None and fv < lo) or (hi is not None and fv > hi): raise ValueError(f"{name}={fv} out of bounds [{lo}, {hi}]")
    return fv
def _pct(sorted_vals: Sequence[float], pct: float) -> float:
    return sorted_vals[min(len(sorted_vals) - 1, int(math.floor((pct / 100.0) * (len(sorted_vals) - 1))))]


def resolve_cv_backend(preferred: str = "auto") -> str:
    pref = preferred.strip().lower()
    if pref not in ("auto", "cv2", "numpy", "stdlib"): raise ValueError(f"Unsupported backend {preferred!r}")
    if pref != "auto":
        if pref in ("cv2", "numpy") and importlib.util.find_spec(pref) is None: raise RuntimeError(f"Requested CV backend {pref!r} is not installed")
        return pref
    if importlib.util.find_spec("cv2") is not None and importlib.util.find_spec("numpy") is not None: return "cv2"
    return "numpy" if importlib.util.find_spec("numpy") is not None else "stdlib"


def _write_npy_bytes(shape: tuple[int, ...], flat: Sequence[float]) -> bytes:
    s_str = f"({shape[0]},)" if len(shape) == 1 else str(shape)
    hdr = f"{{'descr': '<f4', 'fortran_order': False, 'shape': {s_str}, }}".encode("latin1")
    hdr = hdr + (b" " * ((16 - ((10 + len(hdr) + 1) % 16)) % 16)) + b"\n"
    return b"\x93NUMPY\x01\x00" + struct.pack("<H", len(hdr)) + hdr + struct.pack(f"<{len(flat)}f", *(float(v) for v in flat))


def save_depth_npy(path: Path | str, rows: Sequence[Sequence[float]]) -> Path:
    if not rows or not rows[0] or any(len(r) != len(rows[0]) for r in rows): raise ValueError("Depth grid must be a non-empty rectangular 2D list")
    out = Path(path); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(_write_npy_bytes((len(rows), len(rows[0])), [float(v) for row in rows for v in row]))
    return out


def save_normal_npy(path: Path | str, grid: Sequence[Sequence[Sequence[float]]]) -> Path:
    if not grid or not grid[0] or any(len(r) != len(grid[0]) for r in grid): raise ValueError("Normal grid must be non-empty 3D (H, W, 3)")
    flat = [float(c) for row in grid for vec in row for c in (vec if len(vec) == 3 else ())]
    if len(flat) != len(grid) * len(grid[0]) * 3: raise ValueError("Each normal entry must have 3 components")
    out = Path(path); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(_write_npy_bytes((len(grid), len(grid[0]), 3), flat))
    return out


def _load_npy_stdlib(p: Path, expected_ndim: int | None) -> Any:
    raw = p.read_bytes()
    if len(raw) < 10 or raw[:6] != b"\x93NUMPY": raise ValueError(f"Invalid .npy magic header: {p}")
    major = raw[6]
    if major == 1: hlen, off = struct.unpack_from("<H", raw, 8)[0], 10
    elif major in (2, 3): hlen, off = struct.unpack_from("<I", raw, 8)[0], 12
    else: raise ValueError(f"Unsupported .npy version {major}: {p}")
    meta = ast.literal_eval(raw[off : off + hlen].decode("utf-8" if major == 3 else "latin1").strip())
    descr, fortran, shape = str(meta.get("descr", "")), bool(meta.get("fortran_order", False)), meta.get("shape")
    if descr.endswith("O") or descr.endswith("b1") or descr not in _NPY_FMT or fortran: raise ValueError(f"Unsupported or unsafe .npy dtype/layout {descr!r} in {p}")
    if not isinstance(shape, tuple) or not shape or any(not isinstance(d, int) or d <= 0 for d in shape): raise ValueError(f"Array {p} must have non-empty positive shape, got {shape}")
    if expected_ndim is not None and len(shape) != expected_ndim: raise ValueError(f"Array {p} expected {expected_ndim}D, got shape={shape}")
    fmt, esize = _NPY_FMT[descr]
    total, data = math.prod(shape), raw[off + hlen :]
    if len(data) < total * esize: raise ValueError(f"Truncated .npy payload in {p}")
    vals = struct.unpack_from(f"{fmt[0]}{total}{fmt[1]}" if len(fmt) == 2 else f"{total}{fmt}", data, 0)
    if len(shape) == 2: return [[float(vals[r * shape[1] + c]) for c in range(shape[1])] for r in range(shape[0])]
    if len(shape) == 3: return [[[float(vals[(r * shape[1] + c) * shape[2] + k]) for k in range(shape[2])] for c in range(shape[1])] for r in range(shape[0])]
    raise ValueError(f"Unsupported array ndim={len(shape)} in {p}")


def load_npy(path: Path | str, *, expected_ndim: int | None = None, backend: str = "auto") -> Any:
    p = Path(path)
    if not p.is_file(): raise FileNotFoundError(f"Missing .npy file: {p}")
    be = resolve_cv_backend(backend)
    if be in ("cv2", "numpy"):
        import numpy as np
        # WHY(invariant): `GEMINI.md` zero-pickle policy requires `allow_pickle=False` on every `.npy` load.
        arr = np.load(str(p), allow_pickle=False)
        if not isinstance(arr, np.ndarray) or arr.size == 0 or arr.dtype == np.bool_ or not np.issubdtype(arr.dtype, np.number):
            raise ValueError(f"Array {p} must be non-empty numeric, got dtype={getattr(arr, 'dtype', None)}")
        if expected_ndim is not None and arr.ndim != expected_ndim: raise ValueError(f"Array {p} expected {expected_ndim}D, got shape={arr.shape}")
        return arr.astype(np.float32, copy=False).tolist()
    return _load_npy_stdlib(p, expected_ndim)


def load_depth_npy(path: Path | str, *, backend: str = "auto") -> list[list[float]]: return load_npy(path, expected_ndim=2, backend=backend)


def _read_png_normals_stdlib(path: Path) -> tuple[list[list[list[float]]], list[list[bool]]]:
    blob = path.read_bytes()
    if blob[:8] != b"\x89PNG\r\n\x1a\n": raise ValueError(f"Not a PNG file: {path}")
    cursor, width, height, color_type, chunks = 8, 0, 0, 0, []
    while cursor + 8 <= len(blob):
        size = struct.unpack_from(">I", blob, cursor)[0]
        kind, payload, cursor = blob[cursor + 4 : cursor + 8], blob[cursor + 8 : cursor + 8 + size], cursor + 12 + size
        if kind == b"IHDR":
            width, height, depth, color_type, _, _, inter = struct.unpack(">IIBBBBB", payload)
            if depth != 8 or inter != 0 or color_type not in (2, 6): raise ValueError(f"Unsupported PNG format in {path}")
        elif kind == b"IDAT": chunks.append(payload)
        elif kind == b"IEND": break
    ch, decompressed = (4 if color_type == 6 else 3), zlib.decompress(b"".join(chunks))
    row_bytes, above, vecs, masks = width * ch, bytearray(width * ch), [], []
    for r in range(height):
        start = r * (row_bytes + 1)
        mode, cur = decompressed[start], bytearray(decompressed[start + 1 : start + 1 + row_bytes])
        if mode:
            for j in range(row_bytes):
                left, up, diag = (cur[j - ch] if j >= ch else 0), above[j], (above[j - ch] if j >= ch else 0)
                if mode == 1: delta = left
                elif mode == 2: delta = up
                elif mode == 3: delta = (left + up) >> 1
                else:
                    est = left + up - diag
                    dl, du, dd = abs(est - left), abs(est - up), abs(est - diag)
                    delta = left if dl <= du and dl <= dd else (up if du <= dd else diag)
                cur[j] = (cur[j] + delta) & 0xFF
        above = cur
        vecs.append([[(cur[x * ch] / 127.5) - 1.0, (cur[x * ch + 1] / 127.5) - 1.0, (cur[x * ch + 2] / 127.5) - 1.0] for x in range(width)])
        masks.append([(cur[x * ch + 3] > 127) if ch == 4 else True for x in range(width)])
    return vecs, masks


def load_normal_grid(path: Path | str, *, backend: str = "auto") -> tuple[list[list[list[float]]], list[list[bool]]]:
    p = Path(path)
    if p.suffix.lower() == ".png": return _read_png_normals_stdlib(p)
    grid = load_npy(p, expected_ndim=3, backend=backend)
    if len(grid[0][0]) != 3: raise ValueError(f"Normal array {p} must have 3 channels, got {len(grid[0][0])}")
    mask = [[all(math.isfinite(v) for v in px) and math.sqrt(px[0] ** 2 + px[1] ** 2 + px[2] ** 2) > 1e-6 for px in row] for row in grid]
    return grid, mask


def _load_mask_grid(mask_path: Path | str | None, shape: tuple[int, int], backend: str) -> list[list[bool]] | None:
    if mask_path is None: return None
    p = Path(mask_path)
    if p.suffix.lower() == ".png":
        rgb, amask = _read_png_normals_stdlib(p)
        mask = [[amask[r][c] and (rgb[r][c][0] > 0.0) for c in range(len(rgb[0]))] for r in range(len(rgb))]
    else:
        mask = [[math.isfinite(v) and v > 0.0 for v in row] for row in load_depth_npy(p, backend=backend)]
    if (len(mask), len(mask[0])) != shape: raise ValueError(f"Mask shape {(len(mask), len(mask[0]))} != expected {shape}")
    return mask


def evaluate_depth_residual(
    curr_npy: Path | str, target_npy: Path | str, *, mask_path: Path | str | None = None,
    depth_tol_mm: float = DEFAULT_DEPTH_TOL_MM, unit_scale_mm: float = 1000.0, min_coverage: float = 0.95, backend: str = "auto",
) -> dict[str, Any]:
    tol, scale, min_cov, be = _req_float(depth_tol_mm, "depth_tol_mm", lo=0.0), _req_float(unit_scale_mm, "unit_scale_mm", lo=1e-6), _req_float(min_coverage, "min_coverage", lo=1e-6, hi=1.0), resolve_cv_backend(backend)
    curr, tgt = load_depth_npy(curr_npy, backend=be), load_depth_npy(target_npy, backend=be)
    h, w = len(curr), len(curr[0])
    if (len(tgt), len(tgt[0])) != (h, w): raise ValueError(f"Depth shape mismatch: {(h, w)} vs {(len(tgt), len(tgt[0]))}")
    mask = _load_mask_grid(mask_path, (h, w), be)
    reasons, abs_dz, signed_sum, sq_sum, ref_fg, hot_abs, hot_xy, hot_dz = [], [], 0.0, 0.0, 0, -1.0, [0, 0], None
    for r in range(h):
        for c in range(w):
            vc, vt = curr[r][c], tgt[r][c]
            if math.isinf(vc) or math.isinf(vt): reasons.append("Depth map contains non-finite Inf values."); break
            c_pos, t_pos, in_m = math.isfinite(vc) and vc > 0.0, math.isfinite(vt) and vt > 0.0, (True if mask is None else mask[r][c])
            if (math.isnan(vc) or math.isnan(vt)) and (c_pos or t_pos or (mask is not None and in_m)): reasons.append("Foreground depth region contains NaN values."); break
            if (mask is not None and in_m) or (mask is None and t_pos):
                ref_fg += 1
                if c_pos and t_pos:
                    dz = (vc - vt) * scale; ad = abs(dz); abs_dz.append(ad); signed_sum += dz; sq_sum += dz * dz
                    if ad > hot_abs: hot_abs, hot_xy, hot_dz = ad, [c, r], dz
        if reasons: break
    valid_px, cov = len(abs_dz), len(abs_dz) / max(1, ref_fg)
    if ref_fg == 0: reasons.append("Reference foreground contains zero valid depth pixels.")
    elif valid_px == 0: reasons.append("Zero valid overlapping finite depth pixels.")
    elif cov < min_cov: reasons.append(f"Foreground depth coverage {cov:.4f} < {min_cov:.4f}.")
    ok = not reasons and valid_px > 0
    if ok:
        abs_dz.sort()
        p50, p95, max_mm, rmse, mean_s, passed = _pct(abs_dz, 50.0), _pct(abs_dz, 95.0), abs_dz[-1], math.sqrt(sq_sum / valid_px), signed_sum / valid_px, _pct(abs_dz, 95.0) <= tol
    else: p50 = p95 = max_mm = rmse = mean_s = hot_dz = None; passed = False
    return {"schema_version": SCHEMA_VERSION, "command": "compare-depth", "backend": be, "valid": ok, "passed": passed, "invalid_reasons": reasons, "valid_pixels": valid_px, "ref_fg_pixels": ref_fg, "coverage_ratio": round(cov, 6), "depth_tol_mm": tol, "depth_rmse_mm": round(rmse, 6) if rmse is not None else None, "depth_p50_mm": round(p50, 6) if p50 is not None else None, "depth_p95_mm": round(p95, 6) if p95 is not None else None, "depth_max_mm": round(max_mm, 6) if max_mm is not None else None, "depth_mean_signed_mm": round(mean_s, 6) if mean_s is not None else None, "hotspot_xy": hot_xy, "hotspot_delta_z_mm": round(hot_dz, 6) if hot_dz is not None else None}


def evaluate_normal_residual(
    curr_path: Path | str, target_path: Path | str, *, mask_path: Path | str | None = None,
    normal_tol_deg: float = DEFAULT_NORMAL_TOL_DEG, min_coverage: float = 0.95, backend: str = "auto",
) -> dict[str, Any]:
    tol, min_cov, be = _req_float(normal_tol_deg, "normal_tol_deg", lo=0.0), _req_float(min_coverage, "min_coverage", lo=1e-6, hi=1.0), resolve_cv_backend(backend)
    curr, cmask = load_normal_grid(curr_path, backend=be)
    tgt, tmask = load_normal_grid(target_path, backend=be)
    h, w = len(curr), len(curr[0])
    if (len(tgt), len(tgt[0])) != (h, w): raise ValueError(f"Normal shape mismatch: {(h, w)} vs {(len(tgt), len(tgt[0]))}")
    mask = _load_mask_grid(mask_path, (h, w), be)
    reasons, angs, ref_fg, hot_ang, hot_xy = [], [], 0, -1.0, [0, 0]
    for r in range(h):
        for c in range(w):
            nc, nt = curr[r][c], tgt[r][c]
            if any(math.isinf(v) for v in nc) or any(math.isinf(v) for v in nt): reasons.append("Normal map contains non-finite Inf values."); break
            in_ref = mask[r][c] if mask is not None else tmask[r][c]
            if (any(math.isnan(v) for v in nc) or any(math.isnan(v) for v in nt)) and (in_ref or cmask[r][c]): reasons.append("Foreground normal region contains NaN values."); break
            if in_ref:
                ref_fg += 1
                if cmask[r][c] and tmask[r][c]:
                    ang = math.degrees(math.acos(max(-1.0, min(1.0, (nc[0] * nt[0] + nc[1] * nt[1] + nc[2] * nt[2]) / (math.sqrt(nc[0] ** 2 + nc[1] ** 2 + nc[2] ** 2) * math.sqrt(nt[0] ** 2 + nt[1] ** 2 + nt[2] ** 2))))))
                    angs.append(ang)
                    if ang > hot_ang: hot_ang, hot_xy = ang, [c, r]
        if reasons: break
    valid_px, cov = len(angs), len(angs) / max(1, ref_fg)
    if ref_fg == 0: reasons.append("Reference normal map contains zero valid pixels.")
    elif valid_px == 0: reasons.append("Zero overlapping valid normal pixels.")
    elif cov < min_cov: reasons.append(f"Normal coverage {cov:.4f} < {min_cov:.4f}.")
    ok = not reasons and valid_px > 0
    if ok:
        angs.sort()
        p50, p95, max_d, mean_d, passed = _pct(angs, 50.0), _pct(angs, 95.0), angs[-1], sum(angs) / valid_px, _pct(angs, 95.0) <= tol
    else: p50 = p95 = max_d = mean_d = None; passed = False
    return {"schema_version": SCHEMA_VERSION, "command": "compare-normals", "backend": be, "valid": ok, "passed": passed, "invalid_reasons": reasons, "valid_pixels": valid_px, "ref_fg_pixels": ref_fg, "coverage_ratio": round(cov, 6), "normal_tol_deg": tol, "normal_mean_deg": round(mean_d, 6) if mean_d is not None else None, "normal_p50_deg": round(p50, 6) if p50 is not None else None, "normal_p95_deg": round(p95, 6) if p95 is not None else None, "normal_max_deg": round(max_d, 6) if max_d is not None else None, "hotspot_xy": hot_xy}


def evaluate_symmetry_dent(
    mask: Sequence[Sequence[bool]], *, max_asym_px: float = DEFAULT_MAX_ASYM_PX, roi_y_min: float = 0.0, roi_y_max: float = 1.0, midline_x: float | None = None,
) -> dict[str, Any]:
    lim = _req_float(max_asym_px, "max_asym_px", lo=0.0)
    rows_lr = [(y, float(xs[0]), float(xs[-1])) for y, row in enumerate(mask) if (xs := [x for x, v in enumerate(row) if v])]
    if len(rows_lr) < 2: return {"valid": False, "passed": False, "dent_detected": False, "dent_side": "none", "max_asym_px": 0.0, "mean_asym_px": 0.0, "dent_xy": [0, 0]}
    y0, span = rows_lr[0][0], max(1, rows_lr[-1][0] - rows_lr[0][0])
    mids = sorted(0.5 * (xl + xr) for _, xl, xr in rows_lr)
    mid = float(midline_x) if midline_x is not None else mids[len(mids) // 2]
    roi = [item for item in rows_lr if y0 + roi_y_min * span <= item[0] <= y0 + roi_y_max * span] or rows_lr
    worst_asym, sum_asym, dent_side, dent_xy = 0.0, 0.0, "none", [int(round(mid)), y0]
    for y, xl, xr in roi:
        rl, rr = mid - xl, xr - mid; asym = abs(rl - rr); sum_asym += asym
        if asym > worst_asym: worst_asym, dent_side, dent_xy = asym, ("left" if rl < rr else "right"), [int(round(xl if rl < rr else xr)), y]
    detected = worst_asym > lim
    return {"valid": True, "passed": not detected, "dent_detected": detected, "dent_side": dent_side if detected else "none", "midline_x": round(mid, 3), "max_asym_px": round(worst_asym, 4), "mean_asym_px": round(sum_asym / len(roi), 4), "max_asym_tol_px": lim, "dent_xy": dent_xy}


def _connected_components(active: Sequence[Sequence[bool]]) -> list[list[tuple[int, int]]]:
    h, w, comps = len(active), len(active[0]), []
    seen = [[False] * w for _ in range(h)]
    for r in range(h):
        for c in range(w):
            if active[r][c] and not seen[r][c]:
                q, comp = deque([(r, c)]), []; seen[r][c] = True
                while q:
                    cr, cc = q.popleft(); comp.append((cr, cc))
                    for nr, nc in ((cr - 1, cc), (cr + 1, cc), (cr, cc - 1), (cr, cc + 1)):
                        if 0 <= nr < h and 0 <= nc < w and active[nr][nc] and not seen[nr][nc]: seen[nr][nc] = True; q.append((nr, nc))
                comps.append(comp)
    return comps


def emit_edit_directives(
    *, curr_depth_npy: Path | str | None = None, target_depth_npy: Path | str | None = None,
    curr_normal: Path | str | None = None, target_normal: Path | str | None = None,
    part_id_map: Path | str | None = None, part_labels: Mapping[int, str] | None = None,
    depth_tol_mm: float = DEFAULT_DEPTH_TOL_MM, normal_tol_deg: float = DEFAULT_NORMAL_TOL_DEG,
    max_asym_px: float = DEFAULT_MAX_ASYM_PX, unit_scale_mm: float = 1000.0, top_k: int = 5, min_area_px: int = 2, backend: str = "auto",
) -> dict[str, Any]:
    be = resolve_cv_backend(backend)
    if (curr_depth_npy is None or target_depth_npy is None) and (curr_normal is None or target_normal is None): raise ValueError("Supply curr/target depth or curr/target normal inputs")
    depth_sum = evaluate_depth_residual(curr_depth_npy, target_depth_npy, depth_tol_mm=depth_tol_mm, unit_scale_mm=unit_scale_mm, min_coverage=1e-6, backend=be) if (curr_depth_npy and target_depth_npy) else None
    norm_sum = evaluate_normal_residual(curr_normal, target_normal, normal_tol_deg=normal_tol_deg, min_coverage=1e-6, backend=be) if (curr_normal and target_normal) else None
    if (depth_sum is not None and not depth_sum["valid"]) or (norm_sum is not None and not norm_sum["valid"]):
        return {"schema_version": SCHEMA_VERSION, "command": "emit-directives", "backend": be, "valid": False, "passed": False, "depth_summary": depth_sum, "normal_summary": norm_sum, "symmetry": None, "directive_count": 0, "edit_directives": []}
    d_curr = load_depth_npy(curr_depth_npy, backend=be) if (curr_depth_npy and target_depth_npy) else None
    d_tgt = load_depth_npy(target_depth_npy, backend=be) if (curr_depth_npy and target_depth_npy) else None
    n_curr, nc_m = load_normal_grid(curr_normal, backend=be) if (curr_normal and target_normal) else (None, None)
    n_tgt, nt_m = load_normal_grid(target_normal, backend=be) if (curr_normal and target_normal) else (None, None)
    h, w = (len(d_curr), len(d_curr[0])) if d_curr is not None else (len(n_curr or []), len((n_curr or [[]])[0]))
    m_curr = [[math.isfinite(d_curr[r][c]) and d_curr[r][c] > 0.0 for c in range(w)] for r in range(h)] if d_curr is not None else (nc_m or [])
    m_tgt = [[math.isfinite(d_tgt[r][c]) and d_tgt[r][c] > 0.0 for c in range(w)] for r in range(h)] if d_tgt is not None else (nt_m or [])
    part_grid = load_depth_npy(part_id_map, backend=be) if part_id_map else None
    labels_map = {**DEFAULT_PART_LABELS, **({int(k): str(v) for k, v in part_labels.items()} if part_labels else {})}

    active = [[False] * w for _ in range(h)]
    sil_e, dep_e, nrm_e, dz_grid = ([[0.0] * w for _ in range(h)] for _ in range(4))
    for r in range(h):
        for c in range(w):
            if m_curr[r][c] != m_tgt[r][c]: sil_e[r][c] = 1.0
            if d_curr is not None and d_tgt is not None and m_curr[r][c] and m_tgt[r][c]:
                dz = (d_curr[r][c] - d_tgt[r][c]) * unit_scale_mm
                dz_grid[r][c], dep_e[r][c] = dz, min(6.0, abs(dz) / max(1e-6, depth_tol_mm))
            if n_curr is not None and n_tgt is not None and nc_m and nt_m and nc_m[r][c] and nt_m[r][c]:
                a, b = n_curr[r][c], n_tgt[r][c]
                ang = math.degrees(math.acos(max(-1.0, min(1.0, (a[0] * b[0] + a[1] * b[1] + a[2] * b[2]) / (math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2) * math.sqrt(b[0] ** 2 + b[1] ** 2 + b[2] ** 2))))))
                nrm_e[r][c] = min(6.0, ang / max(1e-6, normal_tol_deg))
            active[r][c] = sil_e[r][c] >= 1.0 or dep_e[r][c] >= 1.0 or nrm_e[r][c] >= 1.0

    candidates: list[dict[str, Any]] = []
    for comp in _connected_components(active):
        if len(comp) < min_area_px: continue
        cx, cy = sum(c for _, c in comp) / len(comp), sum(r for r, _ in comp) / len(comp)
        e_s, e_d, e_n = sum(sil_e[r][c] for r, c in comp), sum(dep_e[r][c] for r, c in comp), sum(nrm_e[r][c] for r, c in comp)
        dom = "depth_residual" if e_d >= e_s and e_d >= e_n and e_d > 0.0 else ("normal_residual" if e_n >= e_s and e_n > 0.0 else "silhouette_xor")
        signed = (sum(dz_grid[r][c] for r, c in comp) / len(comp)) if dom != "silhouette_xor" else (sum((-1.0 if m_curr[r][c] and not m_tgt[r][c] else 1.0) for r, c in comp) / len(comp))
        region = f"{'upper_head' if cy / max(1, h) < 0.33 else ('mid_face' if cy / max(1, h) < 0.66 else 'lower_jaw')}_{'left' if cx / max(1, w) < 0.42 else ('right' if cx / max(1, w) > 0.58 else 'center')}"
        if part_grid is not None:
            pids = [int(round(part_grid[r][c])) for r, c in comp if int(round(part_grid[r][c])) > 0]
            if pids: region = labels_map.get(Counter(pids).most_common(1)[0][0], f"part_{Counter(pids).most_common(1)[0][0]}")
        op = "sculpt_smooth_normals" if dom == "normal_residual" else (("sculpt_inflate_region" if signed > 0.0 else "sculpt_deflate_region") if dom == "depth_residual" else ("silhouette_pull_in" if signed < 0.0 else "silhouette_push_out"))
        candidates.append({"region_id": region, "dominant_signal": dom, "recommended_bpy_op": op, "signed_offset_mm": round(signed, 4), "area_px": len(comp), "severity_score": round(e_s + e_d + e_n, 4), "centroid_xy": [int(round(cx)), int(round(cy))]})

    sym = evaluate_symmetry_dent(m_curr, max_asym_px=max_asym_px)
    if sym["dent_detected"]:
        candidates.append({"region_id": f"symmetry_{sym['dent_side']}", "dominant_signal": "symmetry_dent", "recommended_bpy_op": "sculpt_symmetrize_jaw_cheek", "signed_offset_mm": round(-float(sym["max_asym_px"]), 4), "area_px": max(min_area_px, int(round(float(sym["max_asym_px"])))), "severity_score": round(float(sym["max_asym_px"]) * 4.0, 4), "centroid_xy": list(sym["dent_xy"])})
    candidates.sort(key=lambda d: (-float(d["severity_score"]), -int(d["area_px"]), d["region_id"]))
    directives = candidates[:top_k]
    passed = (depth_sum is None or depth_sum["passed"]) and (norm_sum is None or norm_sum["passed"]) and sym["passed"] and not directives
    return {"schema_version": SCHEMA_VERSION, "command": "emit-directives", "backend": be, "valid": True, "passed": passed, "depth_summary": depth_sum, "normal_summary": norm_sum, "symmetry": sym, "directive_count": len(directives), "edit_directives": directives}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cv_depth_oracle.py", description="Multi-view float32 .npy depth/normal residual and regional sculpt directive oracle.")
    sub = p.add_subparsers(dest="command", required=True)
    pd = sub.add_parser("compare-depth", help="Compute float32 .npy depth residual (RMSE, p95 <= 0.35 mm).")
    pd.add_argument("current_npy"); pd.add_argument("target_npy"); pd.add_argument("--mask", default=None)
    pd.add_argument("--depth-tol-mm", type=float, default=DEFAULT_DEPTH_TOL_MM); pd.add_argument("--unit-scale-mm", type=float, default=1000.0)
    pd.add_argument("--min-coverage", type=float, default=0.95); pd.add_argument("--backend", choices=("auto", "cv2", "numpy", "stdlib"), default="auto"); pd.add_argument("--out-json", default=None)
    pn = sub.add_parser("compare-normals", help="Compute angular normal residual (p95 <= 4.5 deg).")
    pn.add_argument("current_normals"); pn.add_argument("target_normals"); pn.add_argument("--mask", default=None)
    pn.add_argument("--normal-tol-deg", type=float, default=DEFAULT_NORMAL_TOL_DEG); pn.add_argument("--min-coverage", type=float, default=0.95)
    pn.add_argument("--backend", choices=("auto", "cv2", "numpy", "stdlib"), default="auto"); pn.add_argument("--out-json", default=None)
    pe = sub.add_parser("emit-directives", help="Fuse depth, normal, silhouette, and symmetry residuals into ranked edit directives.")
    for fl in ("--curr-depth-npy", "--target-depth-npy", "--curr-normal", "--target-normal", "--part-id-map", "--part-labels", "--out-json"): pe.add_argument(fl, default=None)
    pe.add_argument("--depth-tol-mm", type=float, default=DEFAULT_DEPTH_TOL_MM); pe.add_argument("--normal-tol-deg", type=float, default=DEFAULT_NORMAL_TOL_DEG)
    pe.add_argument("--max-asym-px", type=float, default=DEFAULT_MAX_ASYM_PX); pe.add_argument("--unit-scale-mm", type=float, default=1000.0)
    pe.add_argument("--top-k", type=int, default=5); pe.add_argument("--min-area-px", type=int, default=2); pe.add_argument("--backend", choices=("auto", "cv2", "numpy", "stdlib"), default="auto")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    if args.command == "compare-depth":
        res = evaluate_depth_residual(args.current_npy, args.target_npy, mask_path=args.mask, depth_tol_mm=args.depth_tol_mm, unit_scale_mm=args.unit_scale_mm, min_coverage=args.min_coverage, backend=args.backend)
    elif args.command == "compare-normals":
        res = evaluate_normal_residual(args.current_normals, args.target_normals, mask_path=args.mask, normal_tol_deg=args.normal_tol_deg, min_coverage=args.min_coverage, backend=args.backend)
    else:
        lbl = {int(k): str(v) for k, v in json.loads(Path(args.part_labels).read_text(encoding="utf-8")).items()} if args.part_labels else None
        res = emit_edit_directives(curr_depth_npy=args.curr_depth_npy, target_depth_npy=args.target_depth_npy, curr_normal=args.curr_normal, target_normal=args.target_normal, part_id_map=args.part_id_map, part_labels=lbl, depth_tol_mm=args.depth_tol_mm, normal_tol_deg=args.normal_tol_deg, max_asym_px=args.max_asym_px, unit_scale_mm=args.unit_scale_mm, top_k=args.top_k, min_area_px=args.min_area_px, backend=args.backend)
    if args.out_json:
        out = Path(args.out_json); out.parent.mkdir(parents=True, exist_ok=True); out.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0 if (res["valid"] and res["passed"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
