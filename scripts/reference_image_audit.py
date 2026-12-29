from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path
from typing import Any, Callable


def extract_reference_grading_flags(metrics: dict[str, Any], error_text: str) -> set[str]:
    fg_crushed = float(metrics.get("fg_crushed_pct") or 0.0)
    fg_clipped = float(metrics.get("fg_clipped_pct") or 0.0)
    if fg_crushed > 2.0 or fg_clipped > 2.0 or "shadow/black-crush" in error_text or "highlight/white-clip" in error_text:
        return {"baked_lighting_in_albedo"}
    return set()


def audit_reference_impl(
    path: Path,
    *,
    decode_png: Callable[[Path], dict[str, Any]],
    extract_silhouette_mask: Callable[..., tuple[list[bool], str]],
    fill_silhouette_holes: Callable[[list[bool], int, int], list[bool]],
    mask_geometry_stats: Callable[[list[bool], int, int], tuple[int, list[int] | None, Any]],
    generator: str = "pixal3d-sv",
    require_alpha: bool = False,
    min_res: int = 1024,
    min_margin_pct: float = 6.0,
    max_bg_stddev: float = 10.0,
    max_fg_crushed_pct: float = 2.0,
    max_fg_clipped_pct: float = 2.0,
    min_fg_coverage: float = 0.15,
    max_fg_coverage: float = 0.78,
    max_interior_hole_pct: float = 0.5,
    alpha_threshold: int = 16,
    bg_tolerance: int = 24,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not path.is_file():
        return {
            "path": str(path),
            "format": "reference_image",
            "generator": generator,
            "valid": False,
            "errors": [f"Reference PNG not found: {path}"],
            "warnings": [],
            "metrics": {},
        }
    try:
        img = decode_png(path)
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        return {
            "path": str(path),
            "format": "reference_image",
            "generator": generator,
            "valid": False,
            "errors": [f"Failed to decode reference PNG: {exc}"],
            "warnings": [],
            "metrics": {},
        }

    w, h = img["width"], img["height"]
    pixels: list[tuple[int, int, int, int]] = img["pixels"]
    has_alpha = bool(img["has_alpha"])
    needs_alpha = require_alpha or generator in ("pixal3d-sv", "pixal3d-mv")

    if min(w, h) < min_res:
        errors.append(f"Reference resolution {w}x{h} is below minimum {min_res}px short side for Stage 0")

    trans_count = sum(1 for (_, _, _, a) in pixels if a < alpha_threshold) if has_alpha else 0
    trans_ratio = trans_count / max(1, len(pixels))
    if needs_alpha and (not has_alpha or trans_ratio < 0.10):
        errors.append(
            f"Generator '{generator}' requires pre-matted RGBA alpha transparency (transparent background ratio {trans_ratio:.2%} < 10%)"
        )

    mask_raw, mask_mode = extract_silhouette_mask(
        img, mask_mode="auto", alpha_threshold=alpha_threshold, bg_tolerance=bg_tolerance
    )
    mask_filled = fill_silhouette_holes(mask_raw, w, h)
    raw_count, _, _ = mask_geometry_stats(mask_raw, w, h)
    fg_count, bbox, _ = mask_geometry_stats(mask_filled, w, h)
    fg_coverage = fg_count / max(1, w * h)

    interior_hole_pct = 100.0 * max(0, fg_count - raw_count) / max(1, fg_count) if fg_count > 0 else 0.0
    if interior_hole_pct > max_interior_hole_pct:
        errors.append(
            f"Interior alpha/matte hole violation: {interior_hole_pct:.2f}% > {max_interior_hole_pct:.2f}% max (repair enclosed eye/highlight holes before 3D gen)"
        )

    border_ring: list[tuple[int, int, int]] = []
    edge_touch_pixels = 0
    for x in range(w):
        for y in (0, h - 1):
            idx = y * w + x
            if mask_filled[idx]:
                edge_touch_pixels += 1
            else:
                r, g, b, _ = pixels[idx]
                border_ring.append((r, g, b))
    for y in range(1, h - 1):
        for x in (0, w - 1):
            idx = y * w + x
            if mask_filled[idx]:
                edge_touch_pixels += 1
            else:
                r, g, b, _ = pixels[idx]
                border_ring.append((r, g, b))

    bg_rgb_stddev = 0.0
    if mask_mode != "alpha" and border_ring:
        n_b = len(border_ring)
        stds = []
        for ch in range(3):
            mean = sum(px[ch] for px in border_ring) / n_b
            var = sum((px[ch] - mean) ** 2 for px in border_ring) / n_b
            stds.append(math.sqrt(var))
        bg_rgb_stddev = max(stds)
        if bg_rgb_stddev > max_bg_stddev:
            errors.append(
                f"Cluttered/non-uniform reference background: border RGB stddev {bg_rgb_stddev:.2f} > {max_bg_stddev:.2f} max (run BiRefNet onto uniform #E6E6E6 or RGBA)"
            )

    margins_pct: dict[str, float] = {"left": 0.0, "right": 0.0, "top": 0.0, "bottom": 0.0}
    if bbox is None or fg_count == 0:
        errors.append("No foreground subject detected in reference image")
    else:
        x0, y0, x1, y1 = bbox
        margins_pct = {
            "left": 100.0 * x0 / max(1, w),
            "right": 100.0 * (w - 1 - x1) / max(1, w),
            "top": 100.0 * y0 / max(1, h),
            "bottom": 100.0 * (h - 1 - y1) / max(1, h),
        }
        if edge_touch_pixels > 0:
            errors.append(f"Cropped foreground touches image border ({edge_touch_pixels} edge pixels); outpaint >= {min_margin_pct:.0f}% margin")
        min_edge = min(margins_pct.values())
        if min_edge < min_margin_pct:
            errors.append(f"Tight framing margin {min_edge:.2f}% < {min_margin_pct:.2f}% minimum (margins={margins_pct})")
        if fg_coverage < min_fg_coverage or fg_coverage > max_fg_coverage:
            errors.append(
                f"Foreground coverage {fg_coverage:.2%} outside [{min_fg_coverage:.0%}, {max_fg_coverage:.0%}] framing envelope"
            )

    fg_pixels = [(r, g, b) for idx, (r, g, b, _) in enumerate(pixels) if mask_raw[idx]]
    fg_crushed_pct = 0.0
    fg_clipped_pct = 0.0
    flat_cel_risk = False
    if fg_pixels:
        crushed = sum(1 for (r, g, b) in fg_pixels if max(r, g, b) < 30)
        clipped = sum(1 for (r, g, b) in fg_pixels if min(r, g, b) > 240)
        fg_crushed_pct = 100.0 * crushed / len(fg_pixels)
        fg_clipped_pct = 100.0 * clipped / len(fg_pixels)
        if fg_crushed_pct > max_fg_crushed_pct:
            errors.append(
                f"Foreground harsh shadow/black-crush violation: {fg_crushed_pct:.2f}% < 30 sRGB (delight/relight before 3D gen)"
            )
        if fg_clipped_pct > max_fg_clipped_pct:
            errors.append(
                f"Foreground blown highlight/white-clip violation: {fg_clipped_pct:.2f}% > 240 sRGB (delight/relight before 3D gen)"
            )
        hist: dict[int, int] = {}
        for r, g, b in fg_pixels:
            bin_id = int((0.2126 * r + 0.7152 * g + 0.0722 * b) // 8)
            hist[bin_id] = hist.get(bin_id, 0) + 1
        top_bins = sorted(hist.values(), reverse=True)[:4]
        if len(hist) <= 8 or (sum(top_bins) / len(fg_pixels)) > 0.88:
            flat_cel_risk = True
            if generator == "trellis2":
                warnings.append(
                    "Flat 2D/cel histogram detected; convert to softly shaded 3D maquette render before TRELLIS.2 to avoid color drift"
                )

    return {
        "path": str(path),
        "format": "reference_image",
        "generator": generator,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "width": w,
            "height": h,
            "has_alpha": has_alpha,
            "mask_mode": mask_mode,
            "fg_coverage": round(fg_coverage, 4),
            "fg_bbox": bbox,
            "border_margins_pct": {side: round(value, 2) for side, value in margins_pct.items()},
            "edge_touch_pixels": edge_touch_pixels,
            "bg_rgb_stddev": round(bg_rgb_stddev, 3),
            "fg_crushed_pct": round(fg_crushed_pct, 2),
            "fg_clipped_pct": round(fg_clipped_pct, 2),
            "interior_hole_pct": round(interior_hole_pct, 3),
            "flat_cel_risk": flat_cel_risk,
        },
    }
