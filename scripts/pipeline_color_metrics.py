from __future__ import annotations

import json
import math
from pathlib import Path
import re
from typing import Any, Callable


def _srgb_chan_to_linear(c255: int) -> float:
    c = c255 / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def srgb_to_lab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    # WHY(spec): IEC 61966-2-1 sRGB to CIE D65 XYZ to L*a*b* conversion for exact CIEDE2000 delta-E.
    r, g, b = _srgb_chan_to_linear(rgb[0]), _srgb_chan_to_linear(rgb[1]), _srgb_chan_to_linear(rgb[2])
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883
    eps, kappa = 216.0 / 24389.0, 24389.0 / 27.0
    fx = math.cbrt(x) if x > eps else (kappa * x + 16.0) / 116.0
    fy = math.cbrt(y) if y > eps else (kappa * y + 16.0) / 116.0
    fz = math.cbrt(z) if z > eps else (kappa * z + 16.0) / 116.0
    return 116.0 * fy - 16.0, 500.0 * (fx - fy), 200.0 * (fy - fz)


def _hue_deg(ap: float, bp: float) -> float:
    if ap == 0.0 and bp == 0.0:
        return 0.0
    ang = math.degrees(math.atan2(bp, ap))
    return ang + 360.0 if ang < 0.0 else ang


def ciede2000_lab(lab1: tuple[float, float, float], lab2: tuple[float, float, float]) -> float:
    # WHY(spec): Exact Sharma, Wu, Dalal (2005) CIEDE2000 formula with unit parametric weights (kL=kC=kH=1).
    l1, a1, b1 = lab1
    l2, a2, b2 = lab2
    c_bar7 = (0.5 * (math.hypot(a1, b1) + math.hypot(a2, b2))) ** 7
    g_fac = 0.5 * (1.0 - math.sqrt(c_bar7 / (c_bar7 + 25.0 ** 7)))
    a1p, a2p = (1.0 + g_fac) * a1, (1.0 + g_fac) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p, h2p = _hue_deg(a1p, b1), _hue_deg(a2p, b2)
    dl_p, dc_p = l2 - l1, c2p - c1p
    if c1p * c2p == 0.0:
        dh_p, h_bar_p = 0.0, h1p + h2p
    else:
        diff, hsum = h2p - h1p, h1p + h2p
        dh_p = diff if abs(diff) <= 180.0 else (diff - 360.0 if diff > 180.0 else diff + 360.0)
        h_bar_p = 0.5 * hsum if abs(h1p - h2p) <= 180.0 else (0.5 * (hsum + 360.0) if hsum < 360.0 else 0.5 * (hsum - 360.0))
    d_big_h = 2.0 * math.sqrt(c1p * c2p) * math.sin(math.radians(0.5 * dh_p))
    l_bar_p, c_bar_p = 0.5 * (l1 + l2), 0.5 * (c1p + c2p)
    t_val = (
        1.0
        - 0.17 * math.cos(math.radians(h_bar_p - 30.0))
        + 0.24 * math.cos(math.radians(2.0 * h_bar_p))
        + 0.32 * math.cos(math.radians(3.0 * h_bar_p + 6.0))
        - 0.20 * math.cos(math.radians(4.0 * h_bar_p - 63.0))
    )
    d_theta = 30.0 * math.exp(-(((h_bar_p - 275.0) / 25.0) ** 2))
    c_bar_p7 = c_bar_p ** 7
    r_c = 2.0 * math.sqrt(c_bar_p7 / (c_bar_p7 + 25.0 ** 7))
    l_term = (l_bar_p - 50.0) ** 2
    s_l = 1.0 + (0.015 * l_term) / math.sqrt(20.0 + l_term)
    s_c = 1.0 + 0.045 * c_bar_p
    s_h = 1.0 + 0.015 * c_bar_p * t_val
    r_t = -math.sin(math.radians(2.0 * d_theta)) * r_c
    dl_s, dc_s, dh_s = dl_p / s_l, dc_p / s_c, d_big_h / s_h
    return math.sqrt(max(0.0, dl_s * dl_s + dc_s * dc_s + dh_s * dh_s + r_t * dc_s * dh_s))


def ciede2000_rgb(rgb1: tuple[int, int, int], rgb2: tuple[int, int, int]) -> float:
    return ciede2000_lab(srgb_to_lab(rgb1), srgb_to_lab(rgb2))


def _build_integral(width: int, height: int, values: list[float]) -> list[float]:
    stride = width + 1
    sat = [0.0] * ((height + 1) * stride)
    for y in range(height):
        row_sum, src_row, dst_row, prev_row = 0.0, y * width, (y + 1) * stride, y * stride
        for x in range(width):
            row_sum += values[src_row + x]
            sat[dst_row + x + 1] = sat[prev_row + x + 1] + row_sum
    return sat


def _box_sum(sat: list[float], stride: int, x0: int, y0: int, x1: int, y1: int) -> float:
    return sat[y1 * stride + x1] - sat[y0 * stride + x1] - sat[y1 * stride + x0] + sat[y0 * stride + x0]


def integral_windowed_ssim(
    width: int,
    height: int,
    luma_a: list[float],
    luma_b: list[float],
    *,
    window: int = 7,
) -> dict[str, float]:
    if width <= 0 or height <= 0 or len(luma_a) != width * height or len(luma_b) != width * height:
        raise ValueError("Invalid dimensions or luminance buffer length for integral_windowed_ssim")
    win, stride = max(1, min(int(window), width, height)), width + 1
    sat_a = _build_integral(width, height, luma_a)
    sat_b = _build_integral(width, height, luma_b)
    sat_a2 = _build_integral(width, height, [v * v for v in luma_a])
    sat_b2 = _build_integral(width, height, [v * v for v in luma_b])
    sat_ab = _build_integral(width, height, [a * b for a, b in zip(luma_a, luma_b)])
    c1, c2, inv_n = (0.01 * 255.0) ** 2, (0.03 * 255.0) ** 2, 1.0 / float(win * win)
    scores: list[float] = []
    for y0 in range(height - win + 1):
        y1 = y0 + win
        for x0 in range(width - win + 1):
            x1 = x0 + win
            mu_a = _box_sum(sat_a, stride, x0, y0, x1, y1) * inv_n
            mu_b = _box_sum(sat_b, stride, x0, y0, x1, y1) * inv_n
            var_a = max(0.0, _box_sum(sat_a2, stride, x0, y0, x1, y1) * inv_n - mu_a * mu_a)
            var_b = max(0.0, _box_sum(sat_b2, stride, x0, y0, x1, y1) * inv_n - mu_b * mu_b)
            cov = _box_sum(sat_ab, stride, x0, y0, x1, y1) * inv_n - mu_a * mu_b
            ssim = ((2.0 * mu_a * mu_b + c1) * (2.0 * cov + c2)) / ((mu_a * mu_a + mu_b * mu_b + c1) * (var_a + var_b + c2))
            scores.append(max(-1.0, min(1.0, ssim)))
    scores.sort()
    return {
        "mean_ssim": round(sum(scores) / len(scores), 5),
        "min_ssim": round(scores[0], 5),
        "p10_ssim": round(scores[int(0.10 * (len(scores) - 1))], 5),
        "window": win,
        "windows_evaluated": len(scores),
    }


def audit_integral_ssim(
    candidate: Path,
    reference: Path,
    decode_png_fn: Callable[[Path], dict[str, Any]],
    *,
    min_ssim: float = 0.92,
    min_window_ssim: float | None = None,
    window: int = 7,
) -> dict[str, Any]:
    errors: list[str] = []
    try:
        cand_img, ref_img = decode_png_fn(candidate), decode_png_fn(reference)
    except (OSError, ValueError) as exc:
        return {"valid": False, "errors": [f"PNG decode failed: {exc}"], "metrics": {}}
    if cand_img["width"] != ref_img["width"] or cand_img["height"] != ref_img["height"]:
        return {"valid": False, "errors": [f"Dimension mismatch: {cand_img['width']}x{cand_img['height']} != {ref_img['width']}x{ref_img['height']}"], "metrics": {}}
    luma_c = [0.2126 * r + 0.7152 * g + 0.0722 * b for (r, g, b, _a) in cand_img["pixels"]]
    luma_r = [0.2126 * r + 0.7152 * g + 0.0722 * b for (r, g, b, _a) in ref_img["pixels"]]
    stats = integral_windowed_ssim(cand_img["width"], cand_img["height"], luma_c, luma_r, window=window)
    if stats["mean_ssim"] < min_ssim:
        errors.append(f"Integral {stats['window']}x{stats['window']} mean SSIM {stats['mean_ssim']:.4f} < {min_ssim:.4f}")
    if min_window_ssim is not None and stats["min_ssim"] < min_window_ssim:
        errors.append(f"Localized blur/drift: min {stats['window']}x{stats['window']} window SSIM {stats['min_ssim']:.4f} < {min_window_ssim:.4f}")
    return {"valid": len(errors) == 0, "errors": errors, "metrics": stats}


def _parse_rgb_val(raw: Any) -> tuple[int, int, int]:
    if isinstance(raw, (list, tuple)) and len(raw) == 3 and all(isinstance(v, int) and 0 <= v <= 255 for v in raw):
        return int(raw[0]), int(raw[1]), int(raw[2])
    cleaned = str(raw).strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(c * 2 for c in cleaned)
    if len(cleaned) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", cleaned):
        raise ValueError(f"Invalid RGB color: {raw!r}")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def audit_complexion_contrast_parity(
    pairs: list[dict[str, Any]],
    *,
    mode: str = "closeup",
    min_closeup_de00: float = 6.0,
    min_world_de00: float = 3.5,
    require_both_complexions: bool = True,
) -> dict[str, Any]:
    if mode not in ("closeup", "world"):
        return {"valid": False, "errors": [f"Unsupported parity mode '{mode}' (expected closeup or world)"], "pairs": []}
    if not pairs:
        return {"valid": False, "errors": ["Complexion parity check requires at least one pale and one deep subject pair"], "pairs": []}
    errors, results, seen_tones = [], [], set()
    floor = min_closeup_de00 if mode == "closeup" else min_world_de00
    for idx, entry in enumerate(pairs):
        name = str(entry.get("name", f"pair_{idx}"))
        tone = str(entry.get("complexion", "")).strip().lower()
        if tone in ("pale", "deep"):
            seen_tones.add(tone)
        try:
            de00 = round(ciede2000_rgb(_parse_rgb_val(entry["bare"]), _parse_rgb_val(entry["applied"])), 4)
        except (KeyError, ValueError) as exc:
            errors.append(f"Pair '{name}': invalid bare/applied color ({exc})")
            continue
        pair_mode = str(entry.get("mode", mode)).strip().lower()
        req = min_closeup_de00 if pair_mode == "closeup" else min_world_de00
        ok = de00 >= req
        if not ok:
            errors.append(f"Complexion contrast '{name}' ({tone or 'unspecified'}, {pair_mode}): dE00 {de00:.2f} < {req:.1f} floor")
        results.append({"name": name, "complexion": tone, "mode": pair_mode, "delta_e00": de00, "floor": req, "pass": ok})
    if require_both_complexions and not {"pale", "deep"} <= seen_tones:
        missing = sorted({"pale", "deep"} - seen_tones)
        errors.append(f"Complexion contrast parity requires both pale and deep subjects (missing: {', '.join(missing)})")
    return {"valid": len(errors) == 0, "errors": errors, "mode": mode, "floor_de00": floor, "pairs": results}


def register_color_metrics_subparsers(sub: Any) -> None:
    ac = sub.add_parser("audit-color-parity", help="Audit pale-vs-deep complexion contrast parity via exact CIEDE2000.")
    ac.add_argument("spec_json", type=Path)
    ac.add_argument("--mode", choices=("closeup", "world"), default=None)
    ac.add_argument("--min-closeup-de00", type=float, default=6.0)
    ac.add_argument("--min-world-de00", type=float, default=3.5)

    ai = sub.add_parser("audit-integral-ssim", help="Audit localized blur via 7x7 integral-image windowed SSIM.")
    ai.add_argument("candidate", type=Path)
    ai.add_argument("reference", type=Path)
    ai.add_argument("--window", type=int, default=7)
    ai.add_argument("--min-ssim", type=float, default=0.92)
    ai.add_argument("--min-window-ssim", type=float, default=None)


def run_color_metrics_command(args: Any, decode_png_fn: Callable[[Path], dict[str, Any]]) -> int | None:
    if args.command == "audit-color-parity":
        doc = json.loads(args.spec_json.read_text(encoding="utf-8"))
        pairs = doc.get("complexion_parity_pairs", doc.get("pairs", [])) if isinstance(doc, dict) else doc
        mode = args.mode or (doc.get("mode", "closeup") if isinstance(doc, dict) else "closeup")
        res = audit_complexion_contrast_parity(pairs, mode=mode, min_closeup_de00=args.min_closeup_de00, min_world_de00=args.min_world_de00)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-integral-ssim":
        res = audit_integral_ssim(args.candidate, args.reference, decode_png_fn, min_ssim=args.min_ssim, min_window_ssim=args.min_window_ssim, window=args.window)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    return None
