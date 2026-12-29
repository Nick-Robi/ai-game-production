from __future__ import annotations

import argparse, json, math, re, struct, zlib
from pathlib import Path
from typing import Any

PNG_SIG = b"\x89PNG\r\n\x1a\n"
DIFF_TP_RGBA = (140, 140, 140, 255)
DIFF_FN_RGBA = (230, 50, 50, 255)
DIFF_FP_RGBA = (40, 210, 235, 255)
DIFF_TN_RGBA = (245, 245, 245, 255)
SQRT2 = math.sqrt(2.0)
DATUM_ORDER = ("sole", "ankle", "knee", "hip", "belt", "waist", "bust", "shoulder", "chin", "eye", "crown")
REQUIRED_VIEWS = tuple((f"{s}_{a}", s, a) for s in ("head", "body") for a in ("front", "left", "right", "back"))
VALID_AUTHORITY_RULES = ("full_body_proportions", "part_sheet_detail")
VALID_ARCHETYPES = ("stylized_anime_vrm", "realistic_mhr")
VALID_VIEW_IDS = {v[0] for v in REQUIRED_VIEWS}
SEMVER_RE, HEX_COLOR_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$"), re.compile(r"^#[0-9A-Fa-f]{6}$")


def _is_num(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _png_chunk(ctype: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)


def encode_png(width: int, height: int, rgba_bytes: bytes | bytearray) -> bytes:
    if width <= 0 or height <= 0:
        raise ValueError(f"Invalid PNG dimensions {width}x{height}")
    n_px, total = width * height, len(rgba_bytes)
    if total not in (n_px * 4, n_px * 3):
        raise ValueError(f"Expected {n_px * 4} RGBA or {n_px * 3} RGB bytes, got {total}")
    color_type, stride = (6, width * 4) if total == n_px * 4 else (2, width * 3)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    mv, raw = memoryview(rgba_bytes), bytearray(height * (1 + stride))
    for y in range(height):
        raw[y * (1 + stride) + 1 : (y + 1) * (1 + stride)] = mv[y * stride : (y + 1) * stride]
    return PNG_SIG + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(bytes(raw), level=6)) + _png_chunk(b"IEND", b"")


def decode_png_rgba(path: Path | str) -> dict[str, Any]:
    from scripts.visual_pipeline import decode_png
    img = decode_png(Path(path))
    rgba = bytearray(img["width"] * img["height"] * 4)
    for i, px in enumerate(img["pixels"]):
        rgba[i * 4 : i * 4 + 4] = bytes(px)
    return {**img, "rgba_bytes": bytes(rgba)}


def _extract_mask(img: dict[str, Any], *, mask_mode: str = "auto", alpha_threshold: int = 16, bg_tolerance: int = 24) -> list[bool]:
    from scripts.visual_pipeline import _extract_silhouette_mask
    return _extract_silhouette_mask(img, mask_mode=mask_mode, alpha_threshold=alpha_threshold, bg_tolerance=bg_tolerance)[0]


def emit_signed_diff_map(ref_mask: list[bool], ren_mask: list[bool], width: int, height: int, out_path: Path | str) -> dict[str, Any]:
    n = width * height
    if len(ref_mask) != n or len(ren_mask) != n:
        raise ValueError(f"Mask length mismatch for {width}x{height} image")
    buf, counts = bytearray(n * 4), [0, 0, 0, 0]
    lut = (bytes(DIFF_TN_RGBA), bytes(DIFF_FP_RGBA), bytes(DIFF_FN_RGBA), bytes(DIFF_TP_RGBA))
    for idx in range(n):
        code = (2 if ref_mask[idx] else 0) | (1 if ren_mask[idx] else 0)
        counts[code] += 1
        buf[idx * 4 : idx * 4 + 4] = lut[code]
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(encode_png(width, height, buf))
    return {"path": str(target), "width": width, "height": height, "tp": counts[3], "fn": counts[2], "fp": counts[1], "tn": counts[0]}


def compute_band_metrics(ref_mask: list[bool], ren_mask: list[bool], width: int, height: int, bands: int = 8) -> list[dict[str, Any]]:
    if bands <= 0 or width <= 0 or height <= 0:
        raise ValueError("width, height, and bands must be positive")
    out: list[dict[str, Any]] = []
    for b in range(bands):
        y0, y1 = (b * height) // bands, ((b + 1) * height) // bands
        ref_xs = [x for y in range(y0, y1) for x in range(width) if ref_mask[y * width + x]]
        ren_xs = [x for y in range(y0, y1) for x in range(width) if ren_mask[y * width + x]]
        tp = sum(1 for y in range(y0, y1) for x in range(width) if ref_mask[y * width + x] and ren_mask[y * width + x])
        fn, fp = len(ref_xs) - tp, len(ren_xs) - tp
        union = tp + fn + fp
        ref_w, ren_w = (max(ref_xs) - min(ref_xs) + 1) if ref_xs else 0, (max(ren_xs) - min(ren_xs) + 1) if ren_xs else 0
        cx_off = ((sum(ren_xs) / len(ren_xs)) - (sum(ref_xs) / len(ref_xs))) if (ref_xs and ren_xs) else 0.0
        out.append({
            "band_index": b, "y_start": y0, "y_end": y1, "iou": round((tp / union) if union > 0 else 1.0, 4),
            "tp_px": tp, "fn_px": fn, "fp_px": fp, "ref_width_px": ref_w, "ren_width_px": ren_w,
            "signed_width_delta_px": ren_w - ref_w, "centroid_x_offset_px": round(cx_off, 4),
        })
    return out


def _boundary_indices(mask: list[bool], width: int, height: int) -> list[int]:
    return [
        y * width + x for y in range(height) for x in range(width)
        if mask[y * width + x] and (
            x == 0 or x == width - 1 or y == 0 or y == height - 1
            or not (mask[y * width + x - 1] and mask[y * width + x + 1] and mask[(y - 1) * width + x] and mask[(y + 1) * width + x])
        )
    ]


def _chamfer_dt(seeds: list[int], width: int, height: int) -> list[float]:
    dist = [float(width + height) * 2.0] * (width * height)
    for idx in seeds:
        dist[idx] = 0.0
    for y in range(height):
        row, prev = y * width, (y - 1) * width
        for x in range(width):
            idx = row + x
            d = dist[idx]
            if d > 0.0:
                if x > 0:
                    d = min(d, dist[idx - 1] + 1.0)
                if y > 0:
                    d = min(d, dist[prev + x] + 1.0, dist[prev + x - 1] + SQRT2 if x > 0 else d, dist[prev + x + 1] + SQRT2 if x + 1 < width else d)
                dist[idx] = d
    for y in range(height - 1, -1, -1):
        row, nxt = y * width, (y + 1) * width
        for x in range(width - 1, -1, -1):
            idx = row + x
            d = min(dist[idx], dist[idx + 1] + 1.0) if x + 1 < width else dist[idx]
            if y + 1 < height:
                d = min(d, dist[nxt + x] + 1.0, dist[nxt + x + 1] + SQRT2 if x + 1 < width else d, dist[nxt + x - 1] + SQRT2 if x > 0 else d)
            dist[idx] = d
    return dist


def compute_chamfer_mm(ref_mask: list[bool], ren_mask: list[bool], width: int, height: int, mm_per_px: float) -> dict[str, Any]:
    if not _is_num(mm_per_px) or mm_per_px <= 0:
        raise ValueError(f"mm_per_px must be finite > 0, got {mm_per_px!r}")
    b_ref, b_ren = _boundary_indices(ref_mask, width, height), _boundary_indices(ren_mask, width, height)
    if not b_ref and not b_ren:
        return {"mean_mm": 0.0, "p95_mm": 0.0, "max_hausdorff_mm": 0.0, "ref_boundary_px": 0, "ren_boundary_px": 0, "mm_per_px": mm_per_px}
    if not b_ref or not b_ren:
        diag = round(math.hypot(width, height) * mm_per_px, 4)
        return {"mean_mm": diag, "p95_mm": diag, "max_hausdorff_mm": diag, "ref_boundary_px": len(b_ref), "ren_boundary_px": len(b_ren), "mm_per_px": mm_per_px}
    dt_ref, dt_ren = _chamfer_dt(b_ref, width, height), _chamfer_dt(b_ren, width, height)
    d_r2c, d_c2r = [dt_ren[i] for i in b_ref], [dt_ref[i] for i in b_ren]
    mean_px = 0.5 * ((sum(d_r2c) / len(d_r2c)) + (sum(d_c2r) / len(d_c2r)))
    comb = sorted(d_r2c + d_c2r)
    p95_px = comb[max(0, min(len(comb) - 1, math.ceil(0.95 * len(comb)) - 1))]
    return {"mean_mm": round(mean_px * mm_per_px, 4), "p95_mm": round(p95_px * mm_per_px, 4), "max_hausdorff_mm": round(comb[-1] * mm_per_px, 4), "ref_boundary_px": len(b_ref), "ren_boundary_px": len(b_ren), "mm_per_px": mm_per_px}


def _sobel_edge_indices(pixels: list[tuple[int, int, int, int]], roi: list[bool], width: int, height: int, threshold: int) -> list[int]:
    luma = [(77 * r + 150 * g + 29 * b) >> 8 for (r, g, b, _) in pixels]
    edges: list[int] = []
    for y in range(1, height - 1):
        row, up, dn = y * width, (y - 1) * width, (y + 1) * width
        for x in range(1, width - 1):
            idx = row + x
            if roi[idx]:
                gx = -luma[up + x - 1] + luma[up + x + 1] - 2 * luma[idx - 1] + 2 * luma[idx + 1] - luma[dn + x - 1] + luma[dn + x + 1]
                gy = -luma[up + x - 1] - 2 * luma[up + x] - luma[up + x + 1] + luma[dn + x - 1] + 2 * luma[dn + x] + luma[dn + x + 1]
                if abs(gx) + abs(gy) >= threshold:
                    edges.append(idx)
    return edges


def _compute_normal_error_deg(ref_px: list[tuple[int, int, int, int]], ren_px: list[tuple[int, int, int, int]], mask: list[bool]) -> tuple[float, float]:
    angles: list[float] = []
    for idx, active in enumerate(mask):
        if active:
            v1 = tuple(c / 127.5 - 1.0 for c in ref_px[idx][:3])
            v2 = tuple(c / 127.5 - 1.0 for c in ren_px[idx][:3])
            n1, n2 = math.sqrt(sum(c * c for c in v1)), math.sqrt(sum(c * c for c in v2))
            if n1 >= 1e-6 and n2 >= 1e-6:
                dot = sum(a * b for a, b in zip(v1, v2)) / (n1 * n2)
                angles.append(math.degrees(math.acos(max(-1.0, min(1.0, dot)))))
    if not angles:
        return 0.0, 0.0
    angles.sort()
    return round(sum(angles) / len(angles), 4), round(angles[max(0, min(len(angles) - 1, math.ceil(0.95 * len(angles)) - 1))], 4)


def _compute_ssi_depth_error(ref_px: list[tuple[int, int, int, int]], ren_px: list[tuple[int, int, int, int]], mask: list[bool]) -> dict[str, Any]:
    xs = [(0.299 * ren_px[i][0] + 0.587 * ren_px[i][1] + 0.114 * ren_px[i][2]) / 255.0 for i, a in enumerate(mask) if a]
    ys = [(0.299 * ref_px[i][0] + 0.587 * ref_px[i][1] + 0.114 * ref_px[i][2]) / 255.0 for i, a in enumerate(mask) if a]
    n = len(xs)
    if n == 0:
        return {"l1": 0.0, "l2": 0.0, "scale": 1.0, "shift": 0.0, "sample_count": 0}
    mx, my = sum(xs) / n, sum(ys) / n
    var_x = sum((x - mx) ** 2 for x in xs)
    s = max(0.0, sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / var_x) if var_x > 1e-12 else 0.0
    t = my - s * mx
    diffs = [s * x + t - y for x, y in zip(xs, ys)]
    return {"l1": round(sum(abs(d) for d in diffs) / n, 6), "l2": round(math.sqrt(sum(d * d for d in diffs) / n), 6), "scale": round(s, 6), "shift": round(t, 6), "sample_count": n}


def _load_pair_maps(ref_p: Path | None, ren_p: Path | None, w: int, h: int, label: str, errors: list[str]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    if (ref_p is None) != (ren_p is None):
        errors.append(f"Both ref and ren {label} maps must be provided together")
        return None
    if ref_p is None or ren_p is None:
        return None
    a, b = decode_png_rgba(ref_p), decode_png_rgba(ren_p)
    if (a["width"], a["height"]) != (w, h) or (b["width"], b["height"]) != (w, h):
        errors.append(f"{label.capitalize()} map dimensions must match reference image")
        return None
    return a, b


def audit_multimodal_diff(
    ref_path: Path, ren_path: Path, *, mm_per_px: float = 1.0, mask_mode: str = "auto", alpha_threshold: int = 16,
    bg_tolerance: int = 24, ref_normal_path: Path | None = None, ren_normal_path: Path | None = None,
    ref_depth_path: Path | None = None, ren_depth_path: Path | None = None,
    landmarks_ref_2d: list[list[float]] | None = None, landmarks_proj_2d: list[list[float]] | None = None,
    sobel_threshold: int = 80, max_weighted_loss: float = 0.35, max_normal_error_deg: float = 15.0,
    emit_diff_map: Path | None = None, vertical_bands: int = 8,
) -> dict[str, Any]:
    errors: list[str] = []
    for name, limit in (("max_weighted_loss", max_weighted_loss), ("max_normal_error_deg", max_normal_error_deg)):
        if not _is_num(limit) or limit < 0:
            errors.append(f"{name} must be finite and nonnegative")
    if errors:
        return {"format": "multimodal_diff", "valid": False, "errors": errors, "metrics": {}}
    ref_img, ren_img = decode_png_rgba(ref_path), decode_png_rgba(ren_path)
    w, h = ref_img["width"], ref_img["height"]
    if (ren_img["width"], ren_img["height"]) != (w, h):
        return {"format": "multimodal_diff", "valid": False, "errors": [f"Image size mismatch: ref {w}x{h} vs ren {ren_img['width']}x{ren_img['height']}"], "metrics": {}}
    ref_mask = _extract_mask(ref_img, mask_mode=mask_mode, alpha_threshold=alpha_threshold, bg_tolerance=bg_tolerance)
    ren_mask = _extract_mask(ren_img, mask_mode=mask_mode, alpha_threshold=alpha_threshold, bg_tolerance=bg_tolerance)
    tp, union = sum(1 for a, b in zip(ref_mask, ren_mask) if a and b), sum(1 for a, b in zip(ref_mask, ren_mask) if a or b)
    iou = (tp / union) if union > 0 else 0.0
    soft_iou_loss, chamfer = round(1.0 - iou, 6), compute_chamfer_mm(ref_mask, ren_mask, w, h, mm_per_px)
    roi, inter = [a or b for a, b in zip(ref_mask, ren_mask)], [a and b for a, b in zip(ref_mask, ren_mask)]
    active_mask = inter if any(inter) else roi
    e_ref, e_ren = _sobel_edge_indices(ref_img["pixels"], roi, w, h, sobel_threshold), _sobel_edge_indices(ren_img["pixels"], roi, w, h, sobel_threshold)
    if not e_ref and not e_ren:
        sobel_px = 0.0
    elif not e_ref or not e_ren:
        sobel_px = float(max(w, h))
    else:
        dt_er, dt_ec = _chamfer_dt(e_ref, w, h), _chamfer_dt(e_ren, w, h)
        sobel_px = 0.5 * ((sum(dt_ec[i] for i in e_ref) / len(e_ref)) + (sum(dt_er[i] for i in e_ren) / len(e_ren)))
    sobel_dist = {"mean_px": round(sobel_px, 4), "mean_mm": round(sobel_px * mm_per_px, 4), "ref_edge_px": len(e_ref), "ren_edge_px": len(e_ren)}
    terms: list[tuple[float, float]] = [(0.30, soft_iou_loss), (0.25, min(1.0, chamfer["mean_mm"] / 25.0)), (0.15, min(1.0, sobel_px / 25.0))]
    cos_normal_deg = cos_normal_p95 = ssi_depth = lm_reproj = None
    norm_pair = _load_pair_maps(ref_normal_path, ren_normal_path, w, h, "normal", errors)
    if norm_pair is not None:
        cos_normal_deg, cos_normal_p95 = _compute_normal_error_deg(norm_pair[0]["pixels"], norm_pair[1]["pixels"], active_mask)
        terms.append((0.15, min(1.0, cos_normal_deg / 180.0)))
        if cos_normal_deg > max_normal_error_deg:
            errors.append(f"Normal angular error {cos_normal_deg:.2f} deg exceeds limit {max_normal_error_deg:.2f} deg")
    depth_pair = _load_pair_maps(ref_depth_path, ren_depth_path, w, h, "depth", errors)
    if depth_pair is not None:
        ssi_depth = _compute_ssi_depth_error(depth_pair[0]["pixels"], depth_pair[1]["pixels"], active_mask)
        terms.append((0.10, min(1.0, ssi_depth["l1"])))
    if landmarks_ref_2d is not None or landmarks_proj_2d is not None:
        if not landmarks_ref_2d or not landmarks_proj_2d or len(landmarks_ref_2d) != len(landmarks_proj_2d):
            errors.append("Landmarks ref and projected lists must be non-empty and equal length")
        else:
            lm_errs = [math.hypot(p[0] - r[0], p[1] - r[1]) * mm_per_px for r, p in zip(landmarks_ref_2d, landmarks_proj_2d)]
            lm_mean = sum(lm_errs) / len(lm_errs)
            lm_reproj = {"mean_mm": round(lm_mean, 4), "max_mm": round(max(lm_errs), 4), "count": len(lm_errs)}
            terms.append((0.05, min(1.0, lm_mean / 25.0)))
    weighted_loss = sum(wt * val for wt, val in terms) / sum(wt for wt, _ in terms)
    if weighted_loss > max_weighted_loss:
        errors.append(f"Weighted multimodal loss {weighted_loss:.4f} exceeds max {max_weighted_loss:.4f}")
    metrics: dict[str, Any] = {
        "iou": round(iou, 4), "soft_iou_loss": soft_iou_loss, "chamfer_mm": chamfer, "sobel_edge_distance": sobel_dist,
        "cos_normal_error_deg": cos_normal_deg, "cos_normal_error_p95_deg": cos_normal_p95,
        "ssi_depth_error": ssi_depth, "landmark_reproj_mm": lm_reproj, "weighted_total_loss": round(weighted_loss, 6),
    }
    if vertical_bands > 0:
        metrics["vertical_bands"] = compute_band_metrics(ref_mask, ren_mask, w, h, bands=vertical_bands)
    if emit_diff_map is not None:
        metrics["diff_map"] = emit_signed_diff_map(ref_mask, ren_mask, w, h, emit_diff_map)
    return {"format": "multimodal_diff", "reference": str(ref_path), "rendered": str(ren_path), "valid": len(errors) == 0, "errors": errors, "metrics": metrics}


def calibrate_eight_views(spec_dict: dict[str, Any], *, strict_schema: bool = False) -> dict[str, Any]:
    if not isinstance(spec_dict, dict):
        return {"format": "eight_view_calibration", "valid": False, "errors": ["Calibration spec must be a JSON object"], "warnings": [], "metrics": {}}
    errors, warnings = [], []
    if strict_schema:
        req = ("schema_version", "archetype", "height_cm", "head_ratio", "head_height_mm", "ipd_mm", "max_eyeline_error_mm", "datum_heights_cm", "joints_54_or_55", "cross_sheet_discrepancies", "palette_oklch_srgb", "asymmetry_rules", "detail_crops", "views_8")
        errors.extend(f"Missing required schema key '{k}'" for k in req if k not in spec_dict)
    sv, archetype = spec_dict.get("schema_version", "1.0.0"), spec_dict.get("archetype", "stylized_anime_vrm")
    if not isinstance(sv, str) or not SEMVER_RE.match(sv):
        errors.append(f"Invalid schema_version {sv!r}")
    if archetype not in VALID_ARCHETYPES:
        errors.append(f"Invalid archetype {archetype!r}")
    h_cm, hr, hh_mm, eye_mm = spec_dict.get("height_cm"), spec_dict.get("head_ratio"), spec_dict.get("head_height_mm"), spec_dict.get("max_eyeline_error_mm")
    for name, val, lo, hi in (("height_cm", h_cm, 50.0, 260.0), ("head_ratio", hr, 4.0, 9.5), ("head_height_mm", hh_mm, 120.0, 320.0), ("max_eyeline_error_mm", eye_mm, 0.0, 2.1)):
        if not _is_num(val) or not (lo <= val <= hi):
            errors.append(f"{name} must be in [{lo}, {hi}], got {val!r}")
    if "ipd_mm" in spec_dict and (not _is_num(spec_dict["ipd_mm"]) or not (45.0 <= spec_dict["ipd_mm"] <= 85.0)):
        errors.append(f"ipd_mm must be in [45.0, 85.0], got {spec_dict['ipd_mm']!r}")
    computed_ratio = (float(h_cm) / (float(hh_mm) / 10.0)) if (_is_num(h_cm) and _is_num(hh_mm) and hh_mm > 0) else 0.0
    ratio_delta = abs(computed_ratio - float(hr)) if _is_num(hr) else 0.0
    if _is_num(h_cm) and _is_num(hh_mm) and _is_num(hr) and ratio_delta > 0.15:
        errors.append(f"head_ratio mismatch: height_cm/(head_height_mm/10)={computed_ratio:.3f} vs declared {hr:.3f}")
    datums = spec_dict.get("datum_heights_cm")
    if not isinstance(datums, dict) or any(d not in datums for d in DATUM_ORDER):
        errors.append("datum_heights_cm must contain all 11 elevation datums (sole..crown)")
    else:
        vals = [datums[d] for d in DATUM_ORDER]
        if not all(_is_num(v) and 0.0 <= v <= 260.0 for v in vals):
            errors.append("All 11 datum_heights_cm values must be finite numbers in [0.0, 260.0]")
        else:
            for i in range(len(DATUM_ORDER) - 1):
                a_k, b_k = DATUM_ORDER[i], DATUM_ORDER[i + 1]
                if (vals[i] > vals[i + 1]) if (a_k == "belt" and b_k == "waist") else (vals[i] >= vals[i + 1]):
                    errors.append(f"Datum ordering violation: {a_k} ({vals[i]}) vs {b_k} ({vals[i + 1]})")
            if _is_num(h_cm) and abs(vals[-1] - float(h_cm)) > 1.0:
                errors.append(f"Crown datum ({vals[-1]} cm) diverges from height_cm ({h_cm} cm) by > 1.0 cm")
    views = spec_dict.get("views_8")
    if not isinstance(views, list) or len(views) != 8:
        errors.append("views_8 must contain exactly 8 orthographic views (4 head + 4 body)")
    else:
        seen = set()
        for idx, v in enumerate(views):
            if not isinstance(v, dict):
                errors.append(f"views_8[{idx}] must be an object")
                continue
            if v.get("mirrored") is not False:
                errors.append(f"View '{v.get('view_id')}' forbids mirrored=true (mirrored must be false)")
            if not isinstance(v.get("image_path"), str) or not v["image_path"].strip():
                errors.append(f"View '{v.get('view_id')}' missing non-empty image_path")
            seen.add((str(v.get("view_id")), str(v.get("scope")), str(v.get("angle"))))
        if seen != set(REQUIRED_VIEWS):
            errors.append("views_8 must cover exact 4 head + 4 body canonical views")
    discrepancies, resolutions, max_disc_px = spec_dict.get("cross_sheet_discrepancies", []), [], 0.0
    if not isinstance(discrepancies, list):
        errors.append("cross_sheet_discrepancies must be a list")
    else:
        for idx, item in enumerate(discrepancies):
            feat, rule, off_px = (item.get("feature"), item.get("authority_rule"), item.get("offset_px")) if isinstance(item, dict) else (None, None, None)
            if not isinstance(feat, str) or not feat.strip() or rule not in VALID_AUTHORITY_RULES or not _is_num(off_px) or off_px < 0.0:
                errors.append(f"cross_sheet_discrepancies[{idx}] invalid entry (feature={feat!r}, rule={rule!r}, offset_px={off_px!r})")
            else:
                max_disc_px = max(max_disc_px, float(off_px))
                if off_px >= 43.0:
                    warnings.append(f"Cross-sheet discrepancy '{feat}' (+{off_px:g} px) resolved by authority '{rule}'")
                resolutions.append({"feature": feat, "authority_rule": rule, "offset_px": float(off_px)})
    if "joints_54_or_55" in spec_dict and (not isinstance(spec_dict["joints_54_or_55"], list) or len(spec_dict["joints_54_or_55"]) not in (54, 55)):
        errors.append("joints_54_or_55 must contain 54 or 55 joint landmarks")
    pal = spec_dict.get("palette_oklch_srgb")
    if "palette_oklch_srgb" in spec_dict and (not isinstance(pal, list) or len(pal) != 9 or any(not isinstance(s, dict) or not HEX_COLOR_RE.match(str(s.get("srgb_hex", ""))) for s in pal)):
        errors.append("palette_oklch_srgb must contain 9 swatches with valid #RRGGBB srgb_hex")
    crops = spec_dict.get("detail_crops")
    if "detail_crops" in spec_dict and (not isinstance(crops, list) or len(crops) != 5 or any(not isinstance(c, dict) or c.get("source_view") not in VALID_VIEW_IDS for c in crops)):
        errors.append("detail_crops must contain 5 crops referencing valid views_8 IDs")
    rules = spec_dict.get("asymmetry_rules", [])
    if not isinstance(rules, list) or any(not isinstance(ar, dict) or ar.get("never_mirror") is not True for ar in rules):
        errors.append("asymmetry_rules must enforce never_mirror=true")
    metrics = {"archetype": archetype, "height_cm": h_cm, "head_height_mm": hh_mm, "declared_head_ratio": hr, "computed_head_ratio": round(computed_ratio, 4), "head_ratio_delta": round(ratio_delta, 4), "max_eyeline_error_mm": eye_mm, "view_count": len(views) if isinstance(views, list) else 0, "datum_count": len(datums) if isinstance(datums, dict) else 0, "discrepancy_count": len(resolutions), "max_discrepancy_px": max_disc_px, "authority_resolutions": resolutions}
    return {"format": "eight_view_calibration", "valid": len(errors) == 0, "errors": errors, "warnings": warnings, "metrics": metrics, "calibration": dict(spec_dict)}


def enrich_silhouette_result(res: dict[str, Any], ref_mask: list[bool], cand_mask: list[bool], width: int, height: int, *, emit_diff_map: Path | None = None, vertical_bands: int = 0, contour_chamfer_mm: float | None = None) -> dict[str, Any]:
    metrics = res["metrics"]
    if emit_diff_map is not None:
        metrics["diff_map"] = emit_signed_diff_map(ref_mask, cand_mask, width, height, emit_diff_map)
    if vertical_bands > 0:
        metrics["vertical_bands"] = compute_band_metrics(ref_mask, cand_mask, width, height, bands=vertical_bands)
    elif vertical_bands < 0:
        res["errors"].append(f"Invalid --vertical-bands {vertical_bands} (expected >= 0)")
    if contour_chamfer_mm is not None:
        if not _is_num(contour_chamfer_mm) or contour_chamfer_mm <= 0:
            res["errors"].append(f"Invalid --contour-chamfer-mm {contour_chamfer_mm!r} (expected finite > 0)")
        else:
            metrics["contour_chamfer_mm"] = compute_chamfer_mm(ref_mask, cand_mask, width, height, float(contour_chamfer_mm))
    res["valid"] = len(res["errors"]) == 0
    return res


def register_oracle_subparsers(sub: Any) -> None:
    am = sub.add_parser("audit-multimodal-diff", help="Shading-invariant 5-term geometric diff oracle.")
    for name, kw in (("reference", {"type": Path}), ("rendered", {"type": Path}), ("--mm-per-px", {"type": float, "default": 1.0}), ("--mask-mode", {"choices": ("auto", "alpha", "bg", "luma"), "default": "auto"}), ("--alpha-threshold", {"type": int, "default": 16}), ("--bg-tolerance", {"type": int, "default": 24}), ("--ref-normal", {"type": Path, "default": None}), ("--ren-normal", {"type": Path, "default": None}), ("--ref-depth", {"type": Path, "default": None}), ("--ren-depth", {"type": Path, "default": None}), ("--landmarks-json", {"type": Path, "default": None}), ("--sobel-threshold", {"type": int, "default": 80}), ("--max-weighted-loss", {"type": float, "default": 0.35}), ("--max-normal-error-deg", {"type": float, "default": 15.0}), ("--emit-diff-map", {"type": Path, "default": None}), ("--vertical-bands", {"type": int, "default": 8})):
        am.add_argument(name, **kw)
    cv = sub.add_parser("calibrate-views", help="Validate 8-view orthographic calibration JSON.")
    for name, kw in (("spec_json", {"type": Path}), ("--strict-schema", {"action": "store_true"}), ("--out", {"type": Path, "default": None})):
        cv.add_argument(name, **kw)


def run_oracle_command(args: argparse.Namespace) -> int | None:
    if args.command == "audit-multimodal-diff":
        lm_ref = lm_proj = None
        if args.landmarks_json is not None:
            lm_doc = json.loads(args.landmarks_json.read_text(encoding="utf-8"))
            lm_ref, lm_proj = ([p["ref_xy"] for p in lm_doc], [p["proj_xy"] for p in lm_doc]) if isinstance(lm_doc, list) else (lm_doc.get("landmarks_ref_2d"), lm_doc.get("landmarks_proj_2d"))
        res = audit_multimodal_diff(args.reference, args.rendered, mm_per_px=args.mm_per_px, mask_mode=args.mask_mode, alpha_threshold=args.alpha_threshold, bg_tolerance=args.bg_tolerance, ref_normal_path=args.ref_normal, ren_normal_path=args.ren_normal, ref_depth_path=args.ref_depth, ren_depth_path=args.ren_depth, landmarks_ref_2d=lm_ref, landmarks_proj_2d=lm_proj, sobel_threshold=args.sobel_threshold, max_weighted_loss=args.max_weighted_loss, max_normal_error_deg=args.max_normal_error_deg, emit_diff_map=args.emit_diff_map, vertical_bands=args.vertical_bands)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "calibrate-views":
        res = calibrate_eight_views(json.loads(args.spec_json.read_text(encoding="utf-8")), strict_schema=args.strict_schema)
        if args.out is not None:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    return None
