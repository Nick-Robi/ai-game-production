#!/usr/bin/env python3

from __future__ import annotations

import argparse, hashlib, json, math, re, struct, sys, zlib
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.calibration_diff_oracle import enrich_silhouette_result, register_oracle_subparsers, run_oracle_command
from scripts.option1_3d_guards import OPTION1_BLOCKED_MODELS, OPTION1_COMMERCIAL_MODELS, STAGE0_CANONICAL_WORKFLOW_BUILDER
from scripts.reference_image_audit import audit_reference_impl, extract_reference_grading_flags
from scripts.ue58_guards import TRIPO_BLOCKED_MODELS, TRIPO_FREE_MODEL

SCHEMA_VERSION = "1.0.0"

CAPSULE_SPECS: dict[str, dict[str, Any]] = {
    "header": {"width": 920, "height": 430, "require_alpha": False},
    "small": {"width": 462, "height": 174, "require_alpha": False},
    "main": {"width": 1232, "height": 706, "require_alpha": False},
    "vertical": {"width": 748, "height": 896, "require_alpha": False},
    "library": {"width": 600, "height": 900, "require_alpha": False},
    "hero": {"width": 3840, "height": 1240, "require_alpha": False},
    "logo": {"width": 1280, "height": 720, "require_alpha": True},
    "keyart": {"width": 3840, "height": 2160, "require_alpha": False},
}

STUDIO_DEFAULT_VRAM_GB = 16
STUDIO_LOCAL_GPU = "RTX 5080 sm_120, CUDA 12.8+"

ALLOWED_VISUAL_MODELS: dict[str, dict[str, Any]] = {
    "birefnet": {"runtime": "local_rtx5080", "license": "MIT", "domain": "alpha_matting", "min_vram_gb": 4},
    "material-maker-cli": {"runtime": "local_rtx5080", "license": "MIT", "domain": "pbr_material", "min_vram_gb": 0},
    "forma": {"runtime": "local_cpu", "license": "GPL-tool-unrestricted-output", "domain": "3d_hardsurface_parametric", "min_vram_gb": 0},
    "manifold3d": {"runtime": "local_cpu", "license": "Apache-2.0", "domain": "3d_csg_mesh", "min_vram_gb": 0},
    "matfuse": {"runtime": "local_rtx5080", "license": "MIT", "domain": "pbr_material", "min_vram_gb": 8},
    "xatlas": {"runtime": "local_rtx5080", "license": "MIT", "domain": "3d_uv_unwrap", "min_vram_gb": 0},
    "unirig": {"runtime": "local_rtx5080", "license": "MIT", "domain": "auto_rigging", "min_vram_gb": 8, "recommended_vram_gb": 14},
    "flux.1-schnell": {"runtime": "local_rtx5080", "license": "Apache-2.0", "domain": "2d_concept_fp8", "min_vram_gb": 12},
    "sdxl": {"runtime": "local_rtx5080", "license": "OpenRAIL++", "domain": "2d_concept_texture", "min_vram_gb": 8},
    "sd-3.5-medium": {"runtime": "local_rtx5080", "license": "Stability-Community-Commercial", "domain": "2d_concept", "min_vram_gb": 8},
    "comfyui-fp8-gguf": {"runtime": "local_rtx5080", "license": "GPL-tool-unrestricted-output", "domain": "workflow_runner", "min_vram_gb": 8},
    "embergen-cli": {"runtime": "local_rtx5080", "license": "Commercial-Seat", "domain": "vfx_flipbook", "min_vram_gb": 8},
    "liquigen": {"runtime": "local_rtx5080", "license": "Commercial-Seat", "domain": "vfx_fluid", "min_vram_gb": 8},
    "blender-5.2-bpy": {"runtime": "local_rtx5080", "license": "GPL-tool-unrestricted-output", "domain": "3d_dcc", "min_vram_gb": 4},
    "recraft-v3": {"runtime": "commercial_api", "license": "Commercial-API-Clean", "domain": "vector_svg_raster", "min_vram_gb": 0},
    "recraft-v4": {"runtime": "commercial_api", "license": "Commercial-API-Clean", "domain": "vector_svg_raster", "min_vram_gb": 0},
    "pixellab": {"runtime": "commercial_api", "license": "Commercial-API", "domain": "2d_pixel_sprites", "min_vram_gb": 0},
    "retro-diffusion": {"runtime": "commercial_api", "license": "Commercial-API", "domain": "2d_pixel_sprites", "min_vram_gb": 0},
    "rodin-gen2": {"runtime": "commercial_api", "license": "Commercial-API", "domain": "3d_quad_mesh", "min_vram_gb": 0},
    "tripo-free": TRIPO_FREE_MODEL,
    "blockade-labs-skybox": {"runtime": "commercial_api", "license": "Commercial-API", "domain": "hdri_skybox", "min_vram_gb": 0},
    "gemini-generate-image": {"runtime": "commercial_api", "license": "Commercial-API", "domain": "2d_concept_keyart", "min_vram_gb": 0},
    "adobe-firefly": {"runtime": "commercial_api", "license": "Commercial-API-Clean-Indemnified", "domain": "2d_concept_texture_indemnified", "min_vram_gb": 0},
    "nvidia-edify": {"runtime": "commercial_api", "license": "Commercial-API-Clean-Indemnified", "domain": "3d_hdri_pbr_indemnified", "min_vram_gb": 0},
    "bria-commercial": {"runtime": "commercial_api", "license": "Commercial-API-Clean-Indemnified", "domain": "2d_alpha_texture_indemnified", "min_vram_gb": 0},
    **OPTION1_COMMERCIAL_MODELS,
}

BLOCKED_VISUAL_MODELS: dict[str, str] = {
    "flux.1-dev": "Non-commercial weights license without enterprise agreement; use Apache-2.0 flux.2-klein-4b or flux.1-schnell.",
    "flux1-dev": "Non-commercial weights license without enterprise agreement; use Apache-2.0 flux.2-klein-4b or flux.1-schnell.",
    "bria-rmbg-2.0": "Non-commercial open-weights trap; use BiRefNet (MIT) or Bria commercial API instead.",
    "chord": "Ubisoft Machine Learning License (Research-Only - Copyleft) prohibits commercial use; use Material Maker CLI (MIT) or MatFuse (MIT) instead.",
    "ubisoft-laforge-chord": "Ubisoft Machine Learning License (Research-Only - Copyleft) prohibits commercial use; use Material Maker CLI (MIT) or MatFuse (MIT) instead.",
    **OPTION1_BLOCKED_MODELS,
    **TRIPO_BLOCKED_MODELS,
}

UNSAFE_CHECKPOINT_SUFFIXES = (".pkl", ".pickle", ".ckpt", ".pt", ".pth", ".bin")


def canonical_model_id(raw: str) -> str:
    return re.sub(r"[\s_\[\]()-]+", "-", raw.strip().lower()).strip("-")


@dataclass(frozen=True)
class ModelCheckResult:
    model: str
    allowed: bool
    runtime: str
    license: str
    reason: str
    min_vram_gb: int = 0
    fits_local_vram: bool = True
    cloud_offload_required: bool = False


def check_visual_model(
    model_name: str,
    *,
    weight_file: str = "",
    local_vram_gb: float | None = None,
) -> ModelCheckResult:
    raw = model_name.strip()
    norm = canonical_model_id(raw)
    if local_vram_gb is not None and (
        isinstance(local_vram_gb, bool)
        or not isinstance(local_vram_gb, (int, float))
        or not math.isfinite(local_vram_gb)
        or local_vram_gb <= 0
    ):
        return ModelCheckResult(raw, False, "invalid", "INVALID_PREFLIGHT", f"Invalid --local-vram-gb value {local_vram_gb!r} (must be finite > 0).", 0, False, False)
    if weight_file and weight_file.strip().lower().endswith(UNSAFE_CHECKPOINT_SUFFIXES):
        return ModelCheckResult(
            raw, False, "blocked", "UNSAFE_PICKLE",
            f"Unsafe pickle/unverified checkpoint '{weight_file}'; convert to .safetensors or .gguf (studio/SECURITY.md).",
            0, False, False,
        )
    for blocked_key, reason in BLOCKED_VISUAL_MODELS.items():
        if norm == blocked_key or re.search(r"(?:^|[^a-z0-9])" + re.escape(blocked_key) + r"(?:$|[^a-z0-9])", norm):
            return ModelCheckResult(raw, False, "blocked", "NON_COMMERCIAL_BLOCKED", reason, 0, False, False)
    if norm in ALLOWED_VISUAL_MODELS:
        info = ALLOWED_VISUAL_MODELS[norm]
        min_vram = int(info.get("min_vram_gb", 0))
        runtime = str(info["runtime"])
        target_vram = float(STUDIO_DEFAULT_VRAM_GB if local_vram_gb is None else local_vram_gb)
        fits_local = min_vram <= target_vram
        is_cloud_runtime = runtime in ("commercial_api", "commercial_api_cloud")
        cloud_offload = is_cloud_runtime or (not fits_local)

        if local_vram_gb is not None and not fits_local and not is_cloud_runtime:
            return ModelCheckResult(
                raw, False, runtime, str(info["license"]),
                f"Model '{raw}' requires >= {min_vram} GB VRAM (exceeds local {local_vram_gb:g} GB GPU; cannot run locally).",
                min_vram, False, True,
            )

        if not fits_local and runtime == "commercial_api_cloud":
            suffix = f", studio {STUDIO_LOCAL_GPU})." if local_vram_gb is None else ")."
            reason = f"Approved 2026 commercial-safe visual model ({info['domain']}); Requires >= {min_vram} GB VRAM (cloud offload required on {target_vram:g} GB local GPU{suffix}"
        elif "note" in info:
            reason = f"Approved 2026 commercial-safe visual model ({info['domain']}); {info['note']}."
        elif "recommended_vram_gb" in info:
            reason = f"Approved 2026 commercial-safe visual model ({info['domain']}); local VRAM {min_vram}-{info['recommended_vram_gb']} GB."
        else:
            reason = f"Approved 2026 commercial-safe visual model ({info['domain']})."

        return ModelCheckResult(raw, True, runtime, str(info["license"]), reason, min_vram, fits_local, cloud_offload)
    return ModelCheckResult(
        raw, False, "unknown", "UNVERIFIED",
        f"Model '{raw}' is not on the verified commercial-safe allowlist; escalate to policy_analyst.",
        0, False, False,
    )


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


PNG_SIG = b"\x89PNG\r\n\x1a\n"


def _paeth_predictor(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def decode_png(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    if len(raw) < 24 or raw[:8] != PNG_SIG:
        raise ValueError(f"{path.name}: invalid PNG signature")

    offset = 8
    width = height = bit_depth = color_type = interlace = 0
    idat_parts: list[bytes] = []
    palette: list[tuple[int, int, int]] = []
    trns_bytes: bytes | None = None

    while offset + 8 <= len(raw):
        chunk_len, chunk_type = struct.unpack_from(">I4s", raw, offset)
        offset += 8
        if offset + chunk_len + 4 > len(raw):
            raise ValueError(f"{path.name}: truncated PNG chunk {chunk_type!r}")
        payload = raw[offset : offset + chunk_len]
        offset += chunk_len + 4
        if chunk_type == b"IHDR":
            width, height, bit_depth, color_type, _comp, _filt, interlace = struct.unpack(">IIBBBBB", payload)
        elif chunk_type == b"PLTE":
            palette = [(payload[i], payload[i + 1], payload[i + 2]) for i in range(0, len(payload) - 2, 3)]
        elif chunk_type == b"tRNS":
            trns_bytes = payload
        elif chunk_type == b"IDAT":
            idat_parts.append(payload)
        elif chunk_type == b"IEND":
            break

    if width <= 0 or height <= 0:
        raise ValueError(f"{path.name}: missing or invalid IHDR")
    if bit_depth not in (8, 16) or interlace != 0:
        raise ValueError(f"{path.name}: unsupported PNG bit_depth={bit_depth} or interlace={interlace} (expected 8/16-bit non-interlaced)")
    if color_type == 3 and bit_depth != 8:
        raise ValueError(f"{path.name}: indexed palette PNG must be 8-bit (got {bit_depth}-bit)")

    ch_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    if color_type not in ch_map:
        raise ValueError(f"{path.name}: unsupported PNG color_type={color_type}")
    bytes_per_sample = bit_depth // 8
    bpp = ch_map[color_type] * bytes_per_sample
    stride = width * bpp

    decompressed = zlib.decompress(b"".join(idat_parts))
    expected_len = height * (1 + stride)
    if len(decompressed) < expected_len:
        raise ValueError(f"{path.name}: decompressed IDAT shorter than expected ({len(decompressed)} < {expected_len})")

    trns_gray: int | None = None
    trns_rgb: tuple[int, int, int] | None = None
    if trns_bytes:
        if color_type == 0 and len(trns_bytes) >= 2:
            val16 = struct.unpack_from(">H", trns_bytes, 0)[0]
            trns_gray = (val16 >> 8) if bit_depth == 16 else (val16 & 0xFF)
        elif color_type == 2 and len(trns_bytes) >= 6:
            r16, g16, b16 = struct.unpack_from(">HHH", trns_bytes, 0)
            trns_rgb = ((r16 >> 8, g16 >> 8, b16 >> 8) if bit_depth == 16 else (r16 & 0xFF, g16 & 0xFF, b16 & 0xFF))

    prev_row = bytearray(stride)
    rgba_pixels: list[tuple[int, int, int, int]] = []
    pos = 0
    for _ in range(height):
        filt = decompressed[pos]
        pos += 1
        cur = bytearray(decompressed[pos : pos + stride])
        pos += stride
        if filt == 1:
            for i in range(bpp, stride):
                cur[i] = (cur[i] + cur[i - bpp]) & 0xFF
        elif filt == 2:
            for i in range(stride):
                cur[i] = (cur[i] + prev_row[i]) & 0xFF
        elif filt == 3:
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                cur[i] = (cur[i] + ((left + prev_row[i]) >> 1)) & 0xFF
        elif filt == 4:
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                up = prev_row[i]
                ul = prev_row[i - bpp] if i >= bpp else 0
                cur[i] = (cur[i] + _paeth_predictor(left, up, ul)) & 0xFF
        elif filt != 0:
            raise ValueError(f"{path.name}: unknown PNG filter {filt}")
        prev_row = cur

        row8 = cur[::2] if bit_depth == 16 else cur
        if color_type == 6:
            for i in range(0, len(row8), 4):
                rgba_pixels.append((row8[i], row8[i + 1], row8[i + 2], row8[i + 3]))
        elif color_type == 2:
            for i in range(0, len(row8), 3):
                rgb = (row8[i], row8[i + 1], row8[i + 2])
                alpha = 0 if (trns_rgb is not None and rgb == trns_rgb) else 255
                rgba_pixels.append((rgb[0], rgb[1], rgb[2], alpha))
        elif color_type == 4:
            for i in range(0, len(row8), 2):
                g = row8[i]
                rgba_pixels.append((g, g, g, row8[i + 1]))
        elif color_type == 0:
            for g in row8:
                alpha = 0 if (trns_gray is not None and g == trns_gray) else 255
                rgba_pixels.append((g, g, g, alpha))
        elif color_type == 3:
            for idx in row8:
                r, g, b = palette[idx] if idx < len(palette) else (0, 0, 0)
                alpha = trns_bytes[idx] if (trns_bytes is not None and idx < len(trns_bytes)) else 255
                rgba_pixels.append((r, g, b, alpha))

    has_alpha = color_type in (4, 6) or (trns_bytes is not None and len(trns_bytes) > 0)
    return {
        "width": width,
        "height": height,
        "bit_depth": bit_depth,
        "color_type": color_type,
        "has_alpha": has_alpha,
        "pixels": rgba_pixels,
    }


def _srgb_to_linear(channel_255: int) -> float:
    c = channel_255 / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(r: int, g: int, b: int) -> float:
    return 0.2126 * _srgb_to_linear(r) + 0.7152 * _srgb_to_linear(g) + 0.0722 * _srgb_to_linear(b)


def wcag_contrast_ratio(rgb_a: tuple[int, int, int], rgb_b: tuple[int, int, int]) -> float:
    la = relative_luminance(*rgb_a)
    lb = relative_luminance(*rgb_b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def apca_lc(text_rgb: tuple[int, int, int], bg_rgb: tuple[int, int, int]) -> float:
    def y_apca(rgb: tuple[int, int, int]) -> float:
        y = 0.2126729 * ((rgb[0] / 255.0) ** 2.4) + 0.7151522 * ((rgb[1] / 255.0) ** 2.4) + 0.0721750 * ((rgb[2] / 255.0) ** 2.4)
        return y if y >= 0.022 else y + (0.022 - y) ** 1.414

    yt = y_apca(text_rgb)
    yb = y_apca(bg_rgb)
    if abs(yb - yt) < 0.0005:
        return 0.0
    if yb > yt:
        sapc = (yb**0.56 - yt**0.57) * 1.14
        return 0.0 if sapc < 0.1 else round((sapc - 0.027) * 100.0, 2)
    sapc = (yb**0.65 - yt**0.62) * 1.14
    return 0.0 if sapc > -0.1 else round((sapc + 0.027) * 100.0, 2)


def audit_svg(path: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        text = path.read_text(encoding="utf-8")
        root = ET.fromstring(text)
    except (OSError, UnicodeDecodeError, ET.ParseError) as exc:
        return {"path": str(path), "format": "svg", "valid": False, "errors": [f"Invalid SVG XML: {exc}"], "warnings": [], "metrics": {}}

    tag_local = root.tag.split("}")[-1].lower()
    if tag_local != "svg":
        errors.append(f"Root element must be <svg>, got <{tag_local}>")
    if "viewBox" not in root.attrib:
        errors.append("SVG missing required viewBox attribute for crisp DPI scaling")

    has_raster = False
    has_script = False
    elem_count = 0
    for elem in root.iter():
        elem_count += 1
        local = elem.tag.split("}")[-1].lower()
        if local == "script":
            has_script = True
        if local == "image":
            has_raster = True
        for attr_k, val in elem.attrib.items():
            attr_local = attr_k.split("}")[-1].lower()
            val_low = val.strip().lower()
            if attr_local.startswith("on") or val_low.startswith("javascript:"):
                has_script = True
            if "data:image/" in val_low:
                has_raster = True

    if has_script:
        errors.append("SVG contains prohibited <script> tag (security hazard)")
    if has_raster:
        errors.append("SVG embeds raster <image>/data:image payload instead of pure vector paths")

    return {
        "path": str(path),
        "format": "svg",
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": {"viewBox": root.attrib.get("viewBox"), "element_count": elem_count},
    }


def audit_image(
    path: Path,
    *,
    capsule_slot: str | None = None,
    check_pbr_albedo: bool = False,
    check_pot: bool = False,
    check_contrast: bool = False,
    check_alpha_coverage: bool = False,
    min_alpha_coverage: float = 0.25,
) -> dict[str, Any]:
    if path.suffix.lower() == ".svg":
        return audit_svg(path)

    errors: list[str] = []
    warnings: list[str] = []
    try:
        img = decode_png(path)
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        return {"path": str(path), "format": "png", "valid": False, "errors": [str(exc)], "warnings": [], "metrics": {}}

    w, h = img["width"], img["height"]
    pixels: list[tuple[int, int, int, int]] = img["pixels"]
    has_alpha: bool = img["has_alpha"]

    if capsule_slot:
        spec = CAPSULE_SPECS.get(capsule_slot)
        if spec is None:
            errors.append(f"Unknown capsule_slot '{capsule_slot}'")
        else:
            if w != spec["width"] or h != spec["height"]:
                errors.append(
                    f"Capsule '{capsule_slot}' requires exact {spec['width']}x{spec['height']} px (got {w}x{h})"
                )
            if spec["require_alpha"] and not has_alpha:
                errors.append(f"Capsule '{capsule_slot}' requires RGBA transparency channel")

    if check_pot and ((w & (w - 1)) != 0 or (h & (h - 1)) != 0):
        errors.append(f"Non-power-of-two texture dimensions ({w}x{h}) break GPU mip/BCn/ASTC alignment")

    opaque_pixels = [(r, g, b) for (r, g, b, a) in pixels if a >= 16]
    opaque_ratio = len(opaque_pixels) / max(1, len(pixels))

    crushed_pct = 0.0
    clipped_pct = 0.0
    if check_pbr_albedo and opaque_pixels:
        crushed = sum(1 for (r, g, b) in opaque_pixels if max(r, g, b) < 30)
        clipped = sum(1 for (r, g, b) in opaque_pixels if min(r, g, b) > 240)
        crushed_pct = round(100.0 * crushed / len(opaque_pixels), 2)
        clipped_pct = round(100.0 * clipped / len(opaque_pixels), 2)
        if crushed_pct > 2.0:
            errors.append(f"PBR albedo black-crush violation: {crushed_pct}% of pixels < 30 sRGB")
        if clipped_pct > 2.0:
            errors.append(f"PBR albedo white-clip violation: {clipped_pct}% of pixels > 240 sRGB")

    contrast_ratio: float | None = None
    if check_contrast and opaque_pixels:
        lums = sorted(relative_luminance(r, g, b) for (r, g, b) in opaque_pixels)
        n = len(lums)
        lo_lum = lums[max(0, int(n * 0.10))]
        hi_lum = lums[min(n - 1, int(n * 0.90))]
        contrast_ratio = round((hi_lum + 0.05) / (lo_lum + 0.05), 3)
        if contrast_ratio < 3.0:
            errors.append(
                f"3-tier grayscale focal contrast ratio {contrast_ratio}:1 is below >= 3.0:1 readability floor"
            )

    if check_alpha_coverage:
        if not has_alpha:
            warnings.append("Image has no alpha channel; alpha coverage check skipped")
        elif opaque_ratio < min_alpha_coverage:
            errors.append(
                f"Excessive transparent quad overdraw: opaque coverage {opaque_ratio:.2%} < {min_alpha_coverage:.0%} minimum (tight-trim sprite/foliage card)"
            )

    return {
        "path": str(path),
        "format": "png",
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "width": w,
            "height": h,
            "has_alpha": has_alpha,
            "opaque_coverage": round(opaque_ratio, 4),
            "pbr_crushed_pct": crushed_pct,
            "pbr_clipped_pct": clipped_pct,
            "p90_p10_luminance_contrast": contrast_ratio,
        },
    }


def _canon_pixel(px: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    return (0, 0, 0, 0) if px[3] == 0 else px


def _norm_edge_key(raw: str) -> str | None:
    mapping = {
        "n": "N", "north": "N", "top": "N", "up": "N",
        "e": "E", "east": "E", "right": "E",
        "s": "S", "south": "S", "bottom": "S", "down": "S",
        "w": "W", "west": "W", "left": "W",
    }
    return mapping.get(raw.strip().lower())


def _resolve_tile_coords(spec: Any, cols: int, rows: int) -> tuple[int, int] | None:
    if isinstance(spec, dict):
        if "col" in spec and "row" in spec:
            c, r = int(spec["col"]), int(spec["row"])
            return (c, r) if (0 <= c < cols and 0 <= r < rows) else None
        if "x" in spec and "y" in spec:
            c, r = int(spec["x"]), int(spec["y"])
            return (c, r) if (0 <= c < cols and 0 <= r < rows) else None
        idx_raw = spec.get("index", spec.get("id"))
        if idx_raw is not None:
            spec = idx_raw
        else:
            return None
    if isinstance(spec, int):
        if 0 <= spec < cols * rows:
            return (spec % cols, spec // cols)
        return None
    if isinstance(spec, str):
        s = spec.strip()
        if "," in s:
            parts = [p.strip() for p in s.split(",", 1)]
            if len(parts) == 2 and parts[0].lstrip("-").isdigit() and parts[1].lstrip("-").isdigit():
                c, r = int(parts[0]), int(parts[1])
                return (c, r) if (0 <= c < cols and 0 <= r < rows) else None
        if s.isdigit():
            idx = int(s)
            if 0 <= idx < cols * rows:
                return (idx % cols, idx // cols)
    return None


def _extract_edge_map(obj: dict[str, Any]) -> dict[str, Any]:
    src = obj.get("edges") if isinstance(obj.get("edges"), dict) else obj
    out: dict[str, Any] = {}
    for k, v in src.items():
        ek = _norm_edge_key(str(k))
        if ek is not None and v is not None:
            out[ek] = v
    return out


def audit_sprite(
    path: Path,
    *,
    allow_soft_alpha: bool = False,
    max_colors: int | None = None,
    pixel_scale: int | None = None,
    tile_size: int | None = None,
    wang_edges: dict[str, Any] | Path | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    try:
        img = decode_png(path)
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        return {"path": str(path), "format": "png_sprite", "valid": False, "errors": [str(exc)], "warnings": [], "metrics": {}}

    w, h = img["width"], img["height"]
    pixels: list[tuple[int, int, int, int]] = img["pixels"]

    semi_transparent = sum(1 for (_r, _g, _b, a) in pixels if 1 <= a <= 254)
    if not allow_soft_alpha and semi_transparent > 0:
        errors.append(
            f"Semi-transparent anti-aliased fringe detected: {semi_transparent} pixels with alpha in [1..254] (pass --allow-soft-alpha for painted sprites)"
        )

    visible_colors = {(r, g, b) for (r, g, b, a) in pixels if a > 0}
    color_count = len(visible_colors)
    if max_colors is not None:
        if max_colors <= 0:
            errors.append(f"Invalid max_colors={max_colors} (must be >= 1)")
        elif color_count > max_colors:
            errors.append(f"Palette cap exceeded: {color_count} unique visible colors > --max-colors {max_colors}")

    mixel_blocks = 0
    if pixel_scale is not None:
        if pixel_scale < 1:
            errors.append(f"Invalid pixel_scale={pixel_scale} (must be >= 1)")
        elif pixel_scale > 1:
            if w % pixel_scale != 0 or h % pixel_scale != 0:
                errors.append(
                    f"Sprite dimensions ({w}x{h}) are not divisible by pixel_scale={pixel_scale} (mixel misalignment)"
                )
            else:
                for by in range(0, h, pixel_scale):
                    for bx in range(0, w, pixel_scale):
                        ref = _canon_pixel(pixels[by * w + bx])
                        uniform = True
                        for dy in range(pixel_scale):
                            row_off = (by + dy) * w + bx
                            for dx in range(pixel_scale):
                                if _canon_pixel(pixels[row_off + dx]) != ref:
                                    uniform = False
                                    break
                            if not uniform:
                                break
                        if not uniform:
                            mixel_blocks += 1
                if mixel_blocks > 0:
                    errors.append(
                        f"Mixel contamination detected: {mixel_blocks} non-uniform {pixel_scale}x{pixel_scale} pixel blocks"
                    )

    wang_doc: dict[str, Any] | None = None
    if isinstance(wang_edges, Path):
        try:
            loaded_wang = json.loads(wang_edges.read_text(encoding="utf-8"))
            if isinstance(loaded_wang, list):
                wang_doc = {"tiles": loaded_wang}
            elif isinstance(loaded_wang, dict):
                wang_doc = loaded_wang
            else:
                errors.append(f"wang_edges JSON '{wang_edges}' must be an object or array")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(f"Failed to parse wang_edges JSON '{wang_edges}': {exc}")
    elif isinstance(wang_edges, dict):
        wang_doc = wang_edges
    elif isinstance(wang_edges, list):
        wang_doc = {"tiles": wang_edges}

    eff_tile_size = tile_size
    if eff_tile_size is None and isinstance(wang_doc, dict) and wang_doc.get("tile_size") is not None:
        try:
            eff_tile_size = int(wang_doc["tile_size"])
        except (TypeError, ValueError):
            errors.append(f"Invalid tile_size in wang_edges JSON: {wang_doc.get('tile_size')!r}")

    grid_cols: int | None = None
    grid_rows: int | None = None
    if eff_tile_size is not None:
        if eff_tile_size <= 0:
            errors.append(f"Invalid tile_size={eff_tile_size} (must be >= 1)")
        elif w % eff_tile_size != 0 or h % eff_tile_size != 0:
            errors.append(
                f"Tilesheet dimensions ({w}x{h}) are not divisible by tile_size={eff_tile_size}"
            )
        else:
            grid_cols = w // eff_tile_size
            grid_rows = h // eff_tile_size

    wang_seams_checked = 0
    wang_seam_mismatches = 0
    if wang_doc is not None:
        if grid_cols is None or grid_rows is None or eff_tile_size is None:
            if eff_tile_size is None:
                errors.append("Wang edge border-parity check requires --tile-size or 'tile_size' in wang_edges JSON")
        else:
            ts = eff_tile_size
            max_delta = int(wang_doc.get("max_channel_delta", 0))

            def edge_strip(col: int, row: int, side: str) -> list[tuple[int, int, int, int]]:
                x0, y0 = col * ts, row * ts
                if side == "N":
                    return [_canon_pixel(pixels[y0 * w + (x0 + i)]) for i in range(ts)]
                if side == "S":
                    return [_canon_pixel(pixels[(y0 + ts - 1) * w + (x0 + i)]) for i in range(ts)]
                if side == "W":
                    return [_canon_pixel(pixels[(y0 + i) * w + x0]) for i in range(ts)]
                return [_canon_pixel(pixels[(y0 + i) * w + (x0 + ts - 1)]) for i in range(ts)]

            def strips_match(a: list[tuple[int, int, int, int]], b: list[tuple[int, int, int, int]]) -> int:
                mismatches = 0
                for pa, pb in zip(a, b):
                    if max(abs(pa[c] - pb[c]) for c in range(4)) > max_delta:
                        mismatches += 1
                return mismatches

            tile_entries: list[tuple[str, tuple[int, int], dict[str, Any]]] = []
            tiles_raw = wang_doc.get("tiles")
            if isinstance(tiles_raw, list):
                for idx, item in enumerate(tiles_raw):
                    if not isinstance(item, dict):
                        errors.append(f"wang_edges.tiles[{idx}] must be an object")
                        continue
                    coords = _resolve_tile_coords(item if any(k in item for k in ("col", "row", "x", "y", "index", "id")) else idx, grid_cols, grid_rows)
                    if coords is None:
                        errors.append(f"wang_edges.tiles[{idx}] references out-of-bounds tile in {grid_cols}x{grid_rows} grid")
                        continue
                    label = str(item.get("id", item.get("index", f"{coords[0]},{coords[1]}")))
                    tile_entries.append((label, coords, _extract_edge_map(item)))
            elif isinstance(tiles_raw, dict):
                for key, val in tiles_raw.items():
                    if not isinstance(val, dict):
                        errors.append(f"wang_edges.tiles['{key}'] must be an object")
                        continue
                    coords = _resolve_tile_coords(key, grid_cols, grid_rows)
                    if coords is None:
                        errors.append(f"wang_edges.tiles['{key}'] references out-of-bounds tile in {grid_cols}x{grid_rows} grid")
                        continue
                    tile_entries.append((str(key), coords, _extract_edge_map(val)))
            elif any(_norm_edge_key(str(k)) is not None for k in wang_doc):
                tile_entries.append(("0", (0, 0), _extract_edge_map(wang_doc)))
            elif "pairs" not in wang_doc and "adjacencies" not in wang_doc:
                for key, val in wang_doc.items():
                    if key in ("tile_size", "max_channel_delta"):
                        continue
                    if isinstance(val, dict):
                        coords = _resolve_tile_coords(key, grid_cols, grid_rows)
                        if coords is not None:
                            tile_entries.append((str(key), coords, _extract_edge_map(val)))

            for label_a, coords_a, edges_a in tile_entries:
                for label_b, coords_b, edges_b in tile_entries:
                    if "E" in edges_a and "W" in edges_b and edges_a["E"] == edges_b["W"]:
                        wang_seams_checked += 1
                        bad_px = strips_match(edge_strip(coords_a[0], coords_a[1], "E"), edge_strip(coords_b[0], coords_b[1], "W"))
                        if bad_px > 0:
                            wang_seam_mismatches += 1
                            errors.append(
                                f"Wang border-parity mismatch: tile '{label_a}' E (label={edges_a['E']}) vs tile '{label_b}' W ({bad_px}/{ts} border pixels differ)"
                            )
                    if "S" in edges_a and "N" in edges_b and edges_a["S"] == edges_b["N"]:
                        wang_seams_checked += 1
                        bad_px = strips_match(edge_strip(coords_a[0], coords_a[1], "S"), edge_strip(coords_b[0], coords_b[1], "N"))
                        if bad_px > 0:
                            wang_seam_mismatches += 1
                            errors.append(
                                f"Wang border-parity mismatch: tile '{label_a}' S (label={edges_a['S']}) vs tile '{label_b}' N ({bad_px}/{ts} border pixels differ)"
                            )

            for pair in wang_doc.get("pairs", wang_doc.get("adjacencies", [])):
                if not isinstance(pair, dict):
                    continue
                ca = _resolve_tile_coords(pair.get("tile_a", pair.get("a")), grid_cols, grid_rows)
                cb = _resolve_tile_coords(pair.get("tile_b", pair.get("b")), grid_cols, grid_rows)
                ea = _norm_edge_key(str(pair.get("edge_a", "")))
                eb = _norm_edge_key(str(pair.get("edge_b", "")))
                if ca is None or cb is None or ea is None or eb is None:
                    errors.append(f"Invalid Wang adjacency pair spec: {pair}")
                    continue
                wang_seams_checked += 1
                bad_px = strips_match(edge_strip(ca[0], ca[1], ea), edge_strip(cb[0], cb[1], eb))
                if bad_px > 0:
                    wang_seam_mismatches += 1
                    errors.append(
                        f"Wang border-parity mismatch: tile {ca} {ea} vs tile {cb} {eb} ({bad_px}/{ts} border pixels differ)"
                    )

            if wang_seams_checked == 0 and not errors:
                errors.append(
                    "wang_edges specification produced zero checkable tile seams (check tile indices and matching N/S or E/W edge labels)"
                )

    return {
        "path": str(path),
        "format": "png_sprite",
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "width": w,
            "height": h,
            "semi_transparent_pixels": semi_transparent,
            "unique_visible_colors": color_count,
            "mixel_blocks": mixel_blocks,
            "tile_size": eff_tile_size,
            "grid_cols": grid_cols,
            "grid_rows": grid_rows,
            "wang_seams_checked": wang_seams_checked,
            "wang_seam_mismatches": wang_seam_mismatches,
        },
    }


def _extract_silhouette_mask(
    img: dict[str, Any],
    *,
    mask_mode: str,
    alpha_threshold: int,
    bg_tolerance: int,
) -> tuple[list[bool], str]:
    w, h = img["width"], img["height"]
    pixels: list[tuple[int, int, int, int]] = img["pixels"]
    has_alpha = bool(img["has_alpha"])

    effective_mode = mask_mode
    if mask_mode == "auto":
        if has_alpha:
            has_trans = any(p[3] < alpha_threshold for p in pixels)
            effective_mode = "alpha" if has_trans else "bg"
        else:
            effective_mode = "bg"

    if effective_mode == "alpha":
        return [p[3] >= alpha_threshold for p in pixels], "alpha"

    corners = [
        pixels[0],
        pixels[w - 1],
        pixels[(h - 1) * w],
        pixels[(h - 1) * w + (w - 1)],
    ]

    def _median4(vals: list[int]) -> float:
        s = sorted(vals)
        return (s[1] + s[2]) / 2.0

    bg_r = _median4([c[0] for c in corners])
    bg_g = _median4([c[1] for c in corners])
    bg_b = _median4([c[2] for c in corners])

    if effective_mode == "luma":
        bg_luma = 0.2126 * bg_r + 0.7152 * bg_g + 0.0722 * bg_b
        dark_bg = bg_luma < 128.0
        mask: list[bool] = []
        for r, g, b, a in pixels:
            if a < alpha_threshold:
                mask.append(False)
                continue
            luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
            mask.append(luma >= 128.0 if dark_bg else luma < 128.0)
        return mask, "luma"

    mask = []
    for r, g, b, a in pixels:
        if a < alpha_threshold:
            mask.append(False)
            continue
        dist = max(abs(r - bg_r), abs(g - bg_g), abs(b - bg_b))
        mask.append(dist > bg_tolerance)
    return mask, "bg"


def _fill_silhouette_holes(mask: list[bool], w: int, h: int) -> list[bool]:
    if w <= 2 or h <= 2:
        return list(mask)
    exterior = bytearray(w * h)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        for y in (0, h - 1):
            idx = y * w + x
            if not mask[idx] and not exterior[idx]:
                exterior[idx] = 1
                q.append((x, y))
    for y in range(1, h - 1):
        for x in (0, w - 1):
            idx = y * w + x
            if not mask[idx] and not exterior[idx]:
                exterior[idx] = 1
                q.append((x, y))
    while q:
        x, y = q.popleft()
        if x > 0:
            nidx = y * w + (x - 1)
            if not mask[nidx] and not exterior[nidx]:
                exterior[nidx] = 1
                q.append((x - 1, y))
        if x + 1 < w:
            nidx = y * w + (x + 1)
            if not mask[nidx] and not exterior[nidx]:
                exterior[nidx] = 1
                q.append((x + 1, y))
        if y > 0:
            nidx = (y - 1) * w + x
            if not mask[nidx] and not exterior[nidx]:
                exterior[nidx] = 1
                q.append((x, y - 1))
        if y + 1 < h:
            nidx = (y + 1) * w + x
            if not mask[nidx] and not exterior[nidx]:
                exterior[nidx] = 1
                q.append((x, y + 1))
    return [not exterior[i] for i in range(w * h)]


def _mask_geometry_stats(mask: list[bool], w: int, h: int) -> tuple[int, list[int] | None, tuple[float, float] | None]:
    min_x, min_y = w, h
    max_x, max_y = -1, -1
    count = 0
    sum_x = 0
    sum_y = 0
    for idx, fg in enumerate(mask):
        if fg:
            y, x = divmod(idx, w)
            count += 1
            sum_x += x
            sum_y += y
            min_x = min(min_x, x)
            max_x = max(max_x, x)
            min_y = min(min_y, y)
            max_y = max(max_y, y)
    if count == 0:
        return 0, None, None
    return count, [min_x, min_y, max_x, max_y], ((sum_x / count + 0.5) / w, (sum_y / count + 0.5) / h)


def _compute_resample_axis_spans(
    origin: int,
    length: int,
    side: float,
    pad: float,
    step: float,
    grid_size: int,
) -> list[tuple[int, int] | None]:
    spans: list[tuple[int, int] | None] = []
    for g in range(grid_size):
        f0 = (g / grid_size) * side - pad
        f1 = ((g + 1) / grid_size) * side - pad
        i0 = max(0.0, f0)
        i1 = min(float(length), f1)
        if i1 <= i0:
            spans.append(None)
        elif step <= 1.0:
            s = origin + min(length - 1, max(0, int((i0 + i1) * 0.5)))
            spans.append((s, s + 1))
        else:
            s0 = origin + max(0, math.floor(i0))
            s1 = origin + min(length, max(s0 - origin + 1, math.ceil(i1)))
            spans.append((s0, s1))
    return spans


def _resample_mask_region_aspect(
    mask: list[bool],
    w: int,
    region: tuple[int, int, int, int],
    grid_size: int,
) -> list[bool]:
    x0, y0, x1, y1 = region
    rw = x1 - x0 + 1
    rh = y1 - y0 + 1
    side = float(max(rw, rh))
    pad_x = (side - rw) / 2.0
    pad_y = (side - rh) / 2.0
    step = side / grid_size

    x_spans = _compute_resample_axis_spans(x0, rw, side, pad_x, step, grid_size)
    y_spans = _compute_resample_axis_spans(y0, rh, side, pad_y, step, grid_size)

    out = [False] * (grid_size * grid_size)
    for gy, y_span in enumerate(y_spans):
        if y_span is None:
            continue
        sy0, sy1 = y_span
        out_off = gy * grid_size
        if sy1 - sy0 == 1:
            row_off = sy0 * w
            for gx, x_span in enumerate(x_spans):
                if x_span is None:
                    continue
                sx0, sx1 = x_span
                if sx1 - sx0 == 1:
                    out[out_off + gx] = mask[row_off + sx0]
                else:
                    fg = sum(1 for sx in range(sx0, sx1) if mask[row_off + sx])
                    out[out_off + gx] = fg * 2 >= (sx1 - sx0)
        else:
            y_len = sy1 - sy0
            for gx, x_span in enumerate(x_spans):
                if x_span is None:
                    continue
                sx0, sx1 = x_span
                total = y_len * (sx1 - sx0)
                fg = 0
                for sy in range(sy0, sy1):
                    row_off = sy * w
                    for sx in range(sx0, sx1):
                        if mask[row_off + sx]:
                            fg += 1
                out[out_off + gx] = fg * 2 >= total
    return out


def audit_silhouette(
    candidate_path: Path,
    reference_path: Path,
    *,
    min_iou: float = 0.85,
    mask_mode: str = "auto",
    alpha_threshold: int = 16,
    bg_tolerance: int = 24,
    align_bbox: bool = False,
    fill_holes: bool = False,
    grid_size: int = 128,
    emit_diff_map: Path | None = None, vertical_bands: int = 0, contour_chamfer_mm: float | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if (
        isinstance(min_iou, bool)
        or not isinstance(min_iou, (int, float))
        or not math.isfinite(min_iou)
        or not (0.0 <= min_iou <= 1.0)
    ):
        errors.append(f"Invalid --min-iou {min_iou!r} (must be finite float in [0.0, 1.0])")
    if mask_mode not in ("auto", "alpha", "bg", "luma"):
        errors.append(f"Invalid --mask-mode {mask_mode!r} (expected auto|alpha|bg|luma)")
    if isinstance(alpha_threshold, bool) or not isinstance(alpha_threshold, int) or not (1 <= alpha_threshold <= 255):
        errors.append(f"Invalid --alpha-threshold {alpha_threshold!r} (expected int in 1..255)")
    if isinstance(bg_tolerance, bool) or not isinstance(bg_tolerance, int) or not (0 <= bg_tolerance <= 255):
        errors.append(f"Invalid --bg-tolerance {bg_tolerance!r} (expected int in 0..255)")
    if isinstance(grid_size, bool) or not isinstance(grid_size, int) or not (8 <= grid_size <= 2048):
        errors.append(f"Invalid --grid-size {grid_size!r} (expected int in 8..2048)")

    def _fail(errs: list[str], metrics: dict[str, Any] | None = None) -> dict[str, Any]:
        return {
            "candidate": str(candidate_path),
            "reference": str(reference_path),
            "format": "silhouette_iou",
            "valid": False,
            "errors": errs,
            "warnings": warnings,
            "metrics": metrics or {},
        }

    if errors:
        return _fail(errors)

    for label, p in (("candidate", candidate_path), ("reference", reference_path)):
        if not p.is_file():
            errors.append(f"{label} PNG not found: {p}")
    if errors:
        return _fail(errors)

    try:
        cand_img = decode_png(candidate_path)
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        return _fail([f"Failed to decode candidate PNG: {exc}"])
    try:
        ref_img = decode_png(reference_path)
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        return _fail([f"Failed to decode reference PNG: {exc}"])

    cand_mask, cand_eff_mode = _extract_silhouette_mask(
        cand_img, mask_mode=mask_mode, alpha_threshold=alpha_threshold, bg_tolerance=bg_tolerance
    )
    ref_mask, ref_eff_mode = _extract_silhouette_mask(
        ref_img, mask_mode=mask_mode, alpha_threshold=alpha_threshold, bg_tolerance=bg_tolerance
    )

    cw, ch = cand_img["width"], cand_img["height"]
    rw, rh = ref_img["width"], ref_img["height"]
    if fill_holes:
        cand_mask = _fill_silhouette_holes(cand_mask, cw, ch)
        ref_mask = _fill_silhouette_holes(ref_mask, rw, rh)
    cand_fg, cand_bbox, cand_centroid = _mask_geometry_stats(cand_mask, cw, ch)
    ref_fg, ref_bbox, ref_centroid = _mask_geometry_stats(ref_mask, rw, rh)

    if cand_fg == 0:
        errors.append(f"Candidate image produced empty foreground silhouette (mode={cand_eff_mode})")
    if ref_fg == 0:
        errors.append(f"Reference image produced empty foreground silhouette (mode={ref_eff_mode})")

    if errors or cand_bbox is None or ref_bbox is None or cand_centroid is None or ref_centroid is None:
        return _fail(
            errors,
            {
                "candidate_size": [cw, ch],
                "reference_size": [rw, rh],
                "candidate_mask_mode": cand_eff_mode,
                "reference_mask_mode": ref_eff_mode,
                "candidate_coverage": round(cand_fg / max(1, cw * ch), 4),
                "reference_coverage": round(ref_fg / max(1, rw * rh), 4),
                "candidate_bbox": cand_bbox,
                "reference_bbox": ref_bbox,
                "align_bbox": align_bbox,
                "fill_holes": fill_holes,
                "min_iou": round(float(min_iou), 4),
            },
        )

    if align_bbox:
        cmp_cand = _resample_mask_region_aspect(
            cand_mask, cw, (cand_bbox[0], cand_bbox[1], cand_bbox[2], cand_bbox[3]), grid_size
        )
        cmp_ref = _resample_mask_region_aspect(
            ref_mask, rw, (ref_bbox[0], ref_bbox[1], ref_bbox[2], ref_bbox[3]), grid_size
        )
        comparison_grid = [grid_size, grid_size]
    elif (cw, ch) == (rw, rh):
        cmp_cand = cand_mask
        cmp_ref = ref_mask
        comparison_grid = [cw, ch]
    else:
        warnings.append(
            f"Candidate ({cw}x{ch}) and reference ({rw}x{rh}) dimensions differ; aspect-preserving resampled both onto {grid_size}x{grid_size} grid"
        )
        cmp_cand = _resample_mask_region_aspect(cand_mask, cw, (0, 0, cw - 1, ch - 1), grid_size)
        cmp_ref = _resample_mask_region_aspect(ref_mask, rw, (0, 0, rw - 1, rh - 1), grid_size)
        comparison_grid = [grid_size, grid_size]

    intersection = 0
    union = 0
    cmp_cand_fg = 0
    cmp_ref_fg = 0
    for c_bit, r_bit in zip(cmp_cand, cmp_ref):
        if c_bit:
            cmp_cand_fg += 1
        if r_bit:
            cmp_ref_fg += 1
        if c_bit and r_bit:
            intersection += 1
            union += 1
        elif c_bit or r_bit:
            union += 1

    iou = (intersection / union) if union > 0 else 0.0
    dice = (2.0 * intersection / (cmp_cand_fg + cmp_ref_fg)) if (cmp_cand_fg + cmp_ref_fg) > 0 else 0.0
    precision = (intersection / cmp_cand_fg) if cmp_cand_fg > 0 else 0.0
    recall = (intersection / cmp_ref_fg) if cmp_ref_fg > 0 else 0.0

    cand_ar = (cand_bbox[2] - cand_bbox[0] + 1) / (cand_bbox[3] - cand_bbox[1] + 1)
    ref_ar = (ref_bbox[2] - ref_bbox[0] + 1) / (ref_bbox[3] - ref_bbox[1] + 1)
    aspect_ratio_delta = abs(cand_ar - ref_ar) / max(cand_ar, ref_ar)
    centroid_offset_norm = math.hypot(cand_centroid[0] - ref_centroid[0], cand_centroid[1] - ref_centroid[1])

    if aspect_ratio_delta > 0.15:
        warnings.append(
            f"Bounding-box aspect ratio differs by {aspect_ratio_delta:.1%} (candidate={cand_ar:.3f} vs reference={ref_ar:.3f})"
        )
    if not align_bbox and centroid_offset_norm > 0.10:
        warnings.append(f"Silhouette centroid shifted by {centroid_offset_norm:.3f} of frame diagonal/axis")
    if iou < min_iou:
        errors.append(f"Silhouette IoU {iou:.4f} below minimum threshold {min_iou:.4f}")

    res = {
        "candidate": str(candidate_path),
        "reference": str(reference_path),
        "format": "silhouette_iou",
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "iou": round(iou, 4),
            "dice": round(dice, 4),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "candidate_size": [cw, ch],
            "reference_size": [rw, rh],
            "comparison_grid": comparison_grid,
            "candidate_mask_mode": cand_eff_mode,
            "reference_mask_mode": ref_eff_mode,
            "candidate_coverage": round(cand_fg / (cw * ch), 4),
            "reference_coverage": round(ref_fg / (rw * rh), 4),
            "candidate_bbox": cand_bbox,
            "reference_bbox": ref_bbox,
            "aspect_ratio_delta": round(aspect_ratio_delta, 4),
            "centroid_offset_norm": round(centroid_offset_norm, 4),
            "align_bbox": align_bbox,
            "fill_holes": fill_holes,
            "min_iou": round(float(min_iou), 4),
        },
    }
    return enrich_silhouette_result(res, cmp_ref, cmp_cand, comparison_grid[0], comparison_grid[1], emit_diff_map=emit_diff_map, vertical_bands=vertical_bands, contour_chamfer_mm=contour_chamfer_mm)


def audit_cube_lut(path: Path) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not path.is_file():
        return {"path": str(path), "format": "cube_lut", "valid": False, "errors": [f"LUT file not found: {path}"], "warnings": [], "metrics": {}}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        return {"path": str(path), "format": "cube_lut", "valid": False, "errors": [f"Failed to read LUT file: {exc}"], "warnings": [], "metrics": {}}

    title: str | None = None
    lut_size: int | None = None
    domain_min: list[float] = [0.0, 0.0, 0.0]
    domain_max: list[float] = [1.0, 1.0, 1.0]
    triplets: list[tuple[float, float, float]] = []
    bad_value_lines = 0
    out_of_domain_count = 0

    for line_no, raw_line in enumerate(lines, start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        upper = line.upper()
        if upper.startswith("TITLE"):
            title = line[5:].strip().strip('"')
            continue
        if upper.startswith("LUT_1D_SIZE"):
            errors.append(f"Line {line_no}: LUT_1D_SIZE is unsupported; require 3D LUT (LUT_3D_SIZE 2..65)")
            continue
        if upper.startswith("LUT_3D_SIZE"):
            if lut_size is not None:
                errors.append(f"Line {line_no}: duplicate LUT_3D_SIZE directive")
                continue
            parts = line.split()
            if len(parts) != 2:
                errors.append(f"Line {line_no}: malformed LUT_3D_SIZE directive '{line}'")
                continue
            try:
                lut_size = int(parts[1])
            except ValueError:
                errors.append(f"Line {line_no}: non-integer LUT_3D_SIZE '{parts[1]}'")
                continue
            if not (2 <= lut_size <= 65):
                errors.append(f"Line {line_no}: LUT_3D_SIZE={lut_size} outside valid range [2..65]")
            continue
        if upper.startswith(("DOMAIN_MIN", "DOMAIN_MAX")):
            keyword = "DOMAIN_MIN" if upper.startswith("DOMAIN_MIN") else "DOMAIN_MAX"
            parts = line.split()
            if len(parts) != 4:
                errors.append(f"Line {line_no}: {keyword} requires exactly 3 floats (got '{line}')")
                continue
            try:
                vals = [float(p) for p in parts[1:4]]
            except ValueError:
                errors.append(f"Line {line_no}: non-numeric {keyword} values in '{line}'")
                continue
            if not all(math.isfinite(v) for v in vals):
                errors.append(f"Line {line_no}: non-finite {keyword} value in '{line}'")
                continue
            if keyword == "DOMAIN_MIN":
                domain_min = vals
            else:
                domain_max = vals
            continue

        parts = line.split()
        if len(parts) != 3:
            bad_value_lines += 1
            if bad_value_lines <= 5:
                errors.append(f"Line {line_no}: expected 3 RGB floats, got '{line}'")
            continue
        try:
            r, g, b = float(parts[0]), float(parts[1]), float(parts[2])
        except ValueError:
            bad_value_lines += 1
            if bad_value_lines <= 5:
                errors.append(f"Line {line_no}: invalid float token in '{line}'")
            continue
        if not (math.isfinite(r) and math.isfinite(g) and math.isfinite(b)):
            bad_value_lines += 1
            if bad_value_lines <= 5:
                errors.append(f"Line {line_no}: non-finite NaN/Inf RGB triplet '{line}'")
            continue
        triplets.append((r, g, b))

    if bad_value_lines > 5:
        errors.append(f"... plus {bad_value_lines - 5} additional malformed/non-finite LUT data lines")

    for ch_idx, ch_name in enumerate(("R", "G", "B")):
        if domain_min[ch_idx] >= domain_max[ch_idx]:
            errors.append(
                f"Invalid LUT domain on {ch_name}: DOMAIN_MIN ({domain_min[ch_idx]}) >= DOMAIN_MAX ({domain_max[ch_idx]})"
            )

    if not any("Invalid LUT domain" in e for e in errors):
        for r, g, b in triplets:
            if (
                r < domain_min[0] or r > domain_max[0]
                or g < domain_min[1] or g > domain_max[1]
                or b < domain_min[2] or b > domain_max[2]
            ):
                out_of_domain_count += 1
        if out_of_domain_count > 0:
            errors.append(
                f"{out_of_domain_count} LUT RGB triplets fall outside DOMAIN_MIN {domain_min} .. DOMAIN_MAX {domain_max}"
            )

    expected_entries: int | None = None
    if lut_size is None:
        errors.append("Missing required LUT_3D_SIZE directive")
    elif 2 <= lut_size <= 65:
        expected_entries = lut_size ** 3
        if len(triplets) != expected_entries:
            errors.append(
                f"LUT entry count mismatch: expected {expected_entries} ({lut_size}^3) triplets, got {len(triplets)}"
            )

    return {
        "path": str(path),
        "format": "cube_lut",
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "title": title,
            "lut_3d_size": lut_size,
            "expected_entries": expected_entries,
            "actual_entries": len(triplets),
            "out_of_domain_entries": out_of_domain_count,
            "domain_min": domain_min,
            "domain_max": domain_max,
        },
    }


def _parse_hex_rgb(hex_str: str) -> tuple[int, int, int]:
    cleaned = hex_str.strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(c * 2 for c in cleaned)
    if len(cleaned) != 6 or not re.match(r"^[0-9a-fA-F]{6}$", cleaned):
        raise ValueError(f"Invalid hex color: {hex_str!r}")
    return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)


def audit_palette(palette_doc: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    pair_results: list[dict[str, Any]] = []

    for pair in palette_doc.get("contrast_pairs", []):
        name = str(pair.get("name", "unnamed"))
        fg = _parse_hex_rgb(str(pair["fg"]))
        bg = _parse_hex_rgb(str(pair["bg"]))
        kind = str(pair.get("kind", "text"))
        ratio = round(wcag_contrast_ratio(fg, bg), 3)
        lc = apca_lc(fg, bg)
        min_wcag = 4.5 if kind == "text" else 3.0
        min_lc = 60.0 if kind == "text" else 45.0
        ok = ratio >= min_wcag and abs(lc) >= min_lc
        if not ok:
            errors.append(
                f"Contrast pair '{name}' ({kind}): WCAG {ratio}:1 (need >= {min_wcag}:1) / APCA Lc {lc} (need |Lc| >= {min_lc})"
            )
        pair_results.append({"name": name, "kind": kind, "wcag_ratio": ratio, "apca_lc": lc, "pass": ok})

    for sw_name, hex_val in (palette_doc.get("pbr_dielectric_swatches") or {}).items():
        r, g, b = _parse_hex_rgb(str(hex_val))
        if max(r, g, b) < 30 or min(r, g, b) > 240:
            errors.append(
                f"Dielectric swatch '{sw_name}' ({hex_val}) violates PBR [30-240 sRGB] energy conservation"
            )

    return {"valid": len(errors) == 0, "errors": errors, "pairs": pair_results}


def audit_reference(path: Path, **kwargs: Any) -> dict[str, Any]:
    return audit_reference_impl(
        path,
        decode_png=decode_png,
        extract_silhouette_mask=_extract_silhouette_mask,
        fill_silhouette_holes=_fill_silhouette_holes,
        mask_geometry_stats=_mask_geometry_stats,
        **kwargs,
    )


def emit_comfy_workflow(preset: str, *, prompt: str, seed: int = 42, width: int = 1024, height: int = 1024) -> dict[str, Any]:
    if preset not in ("concept", "pbr_tile", "sprite", "stage0_canonical"):
        raise ValueError(f"Unsupported ComfyUI preset '{preset}'")
    if preset in ("sprite", "stage0_canonical"):
        return STAGE0_CANONICAL_WORKFLOW_BUILDER(preset, prompt=prompt, seed=seed, width=width, height=height, schema_version=SCHEMA_VERSION)
    nodes: dict[str, Any] = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux1-schnell-fp8.safetensors", "weight_dtype": "fp8_e4m3fn"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "t5xxl_fp8_e4m3fn.safetensors", "clip_name2": "clip_l.safetensors", "type": "flux"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": "", "clip": ["2", 0]}},
        "6": {"class_type": "EmptySD3LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
    }
    model_ref: list[Any] = ["1", 0]
    if preset == "pbr_tile":
        nodes["7"] = {"class_type": "SeamlessTile", "inputs": {"model": ["1", 0], "tiling": "enable"}}
        model_ref = ["7", 0]
    nodes["8"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": model_ref, "positive": ["4", 0], "negative": ["5", 0], "latent_image": ["6", 0],
            "seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0,
        },
    }
    nodes["9"] = {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}}
    nodes["11"] = {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": f"studio_{preset}_{seed}"}}
    return {
        "schema_version": SCHEMA_VERSION,
        "hardware_profile": "RTX_5080_16GB_SM120_FP8",
        "preset": preset,
        "generator_model": "FLUX.1-schnell",
        "model_license": "Apache-2.0",
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "seed": seed,
        "nodes": nodes,
    }


def _safe_shard_token(raw: str, *, fallback: str = "") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", raw.strip()).strip("_-")
    if cleaned:
        return cleaned
    if fallback:
        return fallback
    raise ValueError(f"Invalid shard identifier {raw!r}")


def record_visual_provenance(
    project_root: Path,
    *,
    asset_id: str,
    asset_path: Path,
    generator_model: str,
    prompt_text: str = "",
    seed: int = 0,
    c2pa_signed: bool = False,
    human_authorship_actions: list[str] | None = None,
    weight_file: str = "",
    studio_mode: str = "ai_first_autonomous",
    shard_role: str = "",
) -> dict[str, Any]:
    if studio_mode == "human_only":
        raise ValueError(f"AI visual asset '{asset_id}' is blocked under studio_mode='human_only' (GEMINI.md).")
    check = check_visual_model(generator_model, weight_file=weight_file)
    if not check.allowed:
        raise ValueError(f"Model gate failed for '{generator_model}': {check.reason}")
    if not asset_path.is_file():
        raise FileNotFoundError(f"Visual asset not found: {asset_path}")

    rel_path = asset_path.resolve().relative_to(project_root.resolve()).as_posix()
    file_sha = sha256_file(asset_path)
    prompt_sha = hashlib.sha256(prompt_text.encode("utf-8")).hexdigest() if prompt_text else ""
    now_iso = datetime.now(UTC).isoformat()
    actions = human_authorship_actions or []
    record = {
        "asset_id": asset_id,
        "path": rel_path,
        "sha256": file_sha,
        "generator_model": generator_model,
        "model_license": check.license,
        "runtime": check.runtime,
        "weight_file": weight_file,
        "prompt_sha256": prompt_sha,
        "seed": seed,
        "c2pa_signed": bool(c2pa_signed),
        "recorded_at_utc": now_iso,
    }
    ledger_entry = {
        "asset_id": asset_id,
        "path": rel_path,
        "sha256": file_sha,
        "ai_assisted": True,
        "generator_model": generator_model,
        "human_authorship_actions": actions,
        "copyrightable_human_selection_or_edit": len(actions) > 0,
        "recorded_at_utc": now_iso,
    }

    role_clean = shard_role.strip()
    if role_clean:
        safe_role = _safe_shard_token(role_clean)
        safe_id = _safe_shard_token(asset_id, fallback=hashlib.sha256(asset_id.encode("utf-8")).hexdigest()[:12])
        prov_root = project_root / "game/assets/provenance"
        shard_file = prov_root / safe_role / f"{safe_id}.provenance.json"
        shard_file.parent.mkdir(parents=True, exist_ok=True)
        shard_doc = {
            "schema_version": SCHEMA_VERSION,
            "shard_role": safe_role,
            "records": [record],
            "ledger_entries": [ledger_entry],
        }
        shard_file.write_text(json.dumps(shard_doc, indent=2) + "\n", encoding="utf-8")
        return record

    prov_file = project_root / "game/assets/visual_provenance.json"
    prov_file.parent.mkdir(parents=True, exist_ok=True)
    prov = json.loads(prov_file.read_text(encoding="utf-8")) if prov_file.is_file() else {"schema_version": SCHEMA_VERSION, "records": []}
    prov["records"] = [r for r in prov["records"] if r.get("asset_id") != asset_id] + [record]
    prov_file.write_text(json.dumps(prov, indent=2) + "\n", encoding="utf-8")

    ledger_file = project_root / "game/compliance/human_authorship_ledger.json"
    ledger_file.parent.mkdir(parents=True, exist_ok=True)
    ledger = json.loads(ledger_file.read_text(encoding="utf-8")) if ledger_file.is_file() else {"schema_version": SCHEMA_VERSION, "entries": []}
    ledger["entries"] = [e for e in ledger["entries"] if e.get("asset_id") != asset_id] + [ledger_entry]
    ledger_file.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
    return record


def _load_provenance_records(path: Path, *, allow_single: bool) -> tuple[list[dict[str, Any]], list[str]]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [], [f"{path.name}: failed to parse provenance JSON: {exc}"]
    if isinstance(doc, dict):
        if isinstance(doc.get("records"), list):
            recs = [r for r in doc["records"] if isinstance(r, dict)]
            errs = [] if len(recs) == len(doc["records"]) else [f"{path.name}: provenance records must be objects"]
            return recs, errs
        if allow_single and "asset_id" in doc:
            return [doc], []
    elif allow_single and isinstance(doc, list):
        recs = [r for r in doc if isinstance(r, dict)]
        errs = [] if len(recs) == len(doc) else [f"{path.name}: provenance records must be objects"]
        return recs, errs
    return [], [f"{path.name}: invalid provenance JSON structure"]


def verify_visual_provenance(
    project_root: Path,
    *,
    require_c2pa: bool = False,
    studio_mode: str = "ai_first_autonomous",
) -> list[str]:
    prov_file = project_root / "game/assets/visual_provenance.json"
    shard_dir = project_root / "game/assets/provenance"
    shard_files = sorted(shard_dir.rglob("*.provenance.json")) if shard_dir.is_dir() else []
    if not prov_file.is_file() and not shard_files:
        return [] if studio_mode == "human_only" else [f"Missing visual provenance manifest: {prov_file}"]

    errors: list[str] = []
    records: list[dict[str, Any]] = []
    if prov_file.is_file():
        recs, parse_errs = _load_provenance_records(prov_file, allow_single=False)
        records.extend(recs)
        errors.extend(parse_errs)
    for sf in shard_files:
        recs, parse_errs = _load_provenance_records(sf, allow_single=True)
        records.extend(recs)
        errors.extend(parse_errs)

    root_res = project_root.resolve()
    seen: set[tuple[str, str, str, str, str, bool]] = set()
    for rec in records:
        aid = str(rec.get("asset_id", "unknown"))
        rel = str(rec.get("path", ""))
        sha = str(rec.get("sha256", ""))
        model = str(rec.get("generator_model", ""))
        weight = str(rec.get("weight_file", ""))
        c2pa = bool(rec.get("c2pa_signed"))
        dedupe_key = (aid, rel, sha, model, weight, c2pa)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        if studio_mode == "human_only":
            errors.append(f"{aid}: AI visual asset prohibited under studio_mode='human_only'")
            continue
        check = check_visual_model(model, weight_file=weight)
        if not check.allowed:
            errors.append(f"{aid}: {check.reason}")
        fpath = (project_root / rel).resolve() if rel else None
        if fpath is None or not fpath.is_relative_to(root_res) or not fpath.is_file():
            errors.append(f"{aid}: missing asset on disk: {rel}")
        elif sha256_file(fpath) != sha:
            errors.append(f"{aid}: SHA-256 drift on {rel}")
        if require_c2pa and not c2pa:
            errors.append(f"{aid}: missing EU AI Act Art. 50 C2PA provenance signature")
    return errors


def extract_grading_defect_flags(audit_result: dict[str, Any]) -> list[str]:
    flags: set[str] = set()
    if not isinstance(audit_result, dict):
        return ["critical_contract_violation"]
    fmt = str(audit_result.get("format", "")).strip()
    metrics = audit_result.get("metrics") if isinstance(audit_result.get("metrics"), dict) else {}
    errors = audit_result.get("errors") if isinstance(audit_result.get("errors"), list) else []
    error_text = " ".join(str(e).lower() for e in errors)

    if fmt == "png":
        crushed = float(metrics.get("pbr_crushed_pct") or 0.0)
        clipped = float(metrics.get("pbr_clipped_pct") or 0.0)
        if crushed > 2.0 or clipped > 2.0 or "pbr albedo" in error_text:
            flags.add("baked_lighting_in_albedo")
    elif fmt == "reference_image":
        flags |= extract_reference_grading_flags(metrics, error_text)
    elif fmt == "silhouette_iou":
        iou = metrics.get("iou")
        if isinstance(iou, (int, float)) and float(iou) < 0.70:
            flags.add("silhouette_mismatch")
        elif not audit_result.get("valid", True) and "silhouette iou" in error_text:
            if isinstance(iou, (int, float)) and float(iou) < 0.70:
                flags.add("silhouette_mismatch")
    return sorted(flags)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="visual_pipeline.py", description="2026 visual AI model gate, PNG/SVG/palette auditor & provenance CLI.")
    sub = p.add_subparsers(dest="command", required=True)

    cm = sub.add_parser("check-model", help="Verify commercial license safety & VRAM preflight of a visual AI model.")
    cm.add_argument("model_name")
    cm.add_argument("--weight-file", default="")
    cm.add_argument("--local-vram-gb", type=float, default=None)

    ai = sub.add_parser("audit-image", help="Audit PNG or SVG for capsules, PBR albedo, POT, contrast, or overdraw.")
    ai.add_argument("path", type=Path)
    ai.add_argument("--capsule-slot", choices=sorted(CAPSULE_SPECS.keys()), default=None)
    ai.add_argument("--check-pbr-albedo", action="store_true")
    ai.add_argument("--check-pot", action="store_true")
    ai.add_argument("--check-contrast", action="store_true")
    ai.add_argument("--check-alpha-coverage", action="store_true")
    ai.add_argument("--min-alpha-coverage", type=float, default=0.25)
    ai.add_argument("--emit-grading-flags", action="store_true")

    asp = sub.add_parser("audit-sprite", help="Audit 2D PNG sprite/tileset for alpha fringe, palette cap, mixels, and Wang edges.")
    asp.add_argument("path", type=Path)
    asp.add_argument("--allow-soft-alpha", action="store_true")
    asp.add_argument("--max-colors", type=int, default=None)
    asp.add_argument("--pixel-scale", type=int, default=None)
    asp.add_argument("--tile-size", type=int, default=None)
    asp.add_argument("--wang-edges", type=Path, default=None)

    asil = sub.add_parser(
        "audit-silhouette",
        help="Compare a 3D orthographic render mask PNG against a reference concept view PNG via silhouette IoU.",
    )
    asil.add_argument("candidate", type=Path)
    asil.add_argument("reference", type=Path)
    asil.add_argument("--min-iou", type=float, default=0.85)
    asil.add_argument("--mask-mode", choices=("auto", "alpha", "bg", "luma"), default="auto")
    asil.add_argument("--alpha-threshold", type=int, default=16)
    asil.add_argument("--bg-tolerance", type=int, default=24)
    asil.add_argument("--align-bbox", action="store_true")
    asil.add_argument("--fill-holes", action="store_true")
    asil.add_argument("--grid-size", type=int, default=128)
    asil.add_argument("--emit-diff-map", type=Path, default=None)
    asil.add_argument("--vertical-bands", type=int, default=0)
    asil.add_argument("--contour-chamfer-mm", nargs="?", const=1.0, type=float, default=None)
    asil.add_argument("--emit-grading-flags", action="store_true")

    ar = sub.add_parser(
        "audit-reference",
        help="Audit a Stage 0 3D reference PNG (foreground-masked [30-240 sRGB], uniform BG/alpha, margins, framing, holes).",
    )
    ar.add_argument("path", type=Path)
    ar.add_argument(
        "--generator",
        choices=("pixal3d-sv", "pixal3d-mv", "trellis2", "hi3d", "meshy", "hy3d36", "generic"),
        default="pixal3d-sv",
    )
    ar.add_argument("--require-alpha", action="store_true")
    ar.add_argument("--min-res", type=int, default=1024)
    ar.add_argument("--min-margin-pct", type=float, default=6.0)
    ar.add_argument("--max-bg-stddev", type=float, default=10.0)
    ar.add_argument("--max-fg-crushed-pct", type=float, default=2.0)
    ar.add_argument("--max-fg-clipped-pct", type=float, default=2.0)
    ar.add_argument("--min-fg-coverage", type=float, default=0.15)
    ar.add_argument("--max-fg-coverage", type=float, default=0.78)
    ar.add_argument("--max-interior-hole-pct", type=float, default=0.5)
    ar.add_argument("--emit-grading-flags", action="store_true")

    al = sub.add_parser("audit-lut", help="Audit Adobe/Iridas .cube 3D LUT file (LUT_3D_SIZE 2..65, domain, exact N^3 triplets).")
    al.add_argument("path", type=Path)

    ap = sub.add_parser("audit-palette", help="Audit palette/token JSON for WCAG 2.2 AA, APCA Lc, and PBR bounds.")
    ap.add_argument("palette_json", type=Path)

    cw = sub.add_parser("emit-comfy-workflow", help="Emit RTX 5080 FP8 safetensors ComfyUI API workflow JSON.")
    cw.add_argument("--preset", choices=("concept", "pbr_tile", "sprite", "stage0_canonical"), required=True)
    cw.add_argument("--prompt", required=True)
    cw.add_argument("--seed", type=int, default=42)
    cw.add_argument("--width", type=int, default=1024)
    cw.add_argument("--height", type=int, default=1024)

    rp = sub.add_parser("record-provenance", help="Record AI visual asset provenance and USCO authorship ledger.")
    rp.add_argument("--project-root", type=Path, default=Path("."))
    rp.add_argument("--asset-id", required=True)
    rp.add_argument("--asset-path", type=Path, required=True)
    rp.add_argument("--generator-model", required=True)
    rp.add_argument("--prompt", default="")
    rp.add_argument("--seed", type=int, default=0)
    rp.add_argument("--c2pa-signed", action="store_true")
    rp.add_argument("--human-action", action="append", default=[])
    rp.add_argument("--weight-file", default="")
    rp.add_argument("--mode", choices=("ai_first_autonomous", "hybrid_ai", "human_only"), default="ai_first_autonomous")
    rp.add_argument("--shard-role", default="")

    vf = sub.add_parser("verify", help="Verify visual_provenance.json and provenance shards against red-list, Autonomy Mode, and SHA-256 hashes.")
    vf.add_argument("--project-root", type=Path, default=Path("."))
    vf.add_argument("--require-c2pa", action="store_true")
    vf.add_argument("--mode", choices=("ai_first_autonomous", "hybrid_ai", "human_only"), default="ai_first_autonomous")
    register_oracle_subparsers(sub)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "check-model":
        res = check_visual_model(args.model_name, weight_file=args.weight_file, local_vram_gb=args.local_vram_gb)
        print(json.dumps(asdict(res), indent=2))
        return 0 if res.allowed else 1
    if args.command == "audit-image":
        res = audit_image(
            args.path, capsule_slot=args.capsule_slot, check_pbr_albedo=args.check_pbr_albedo,
            check_pot=args.check_pot, check_contrast=args.check_contrast,
            check_alpha_coverage=args.check_alpha_coverage, min_alpha_coverage=args.min_alpha_coverage,
        )
        if args.emit_grading_flags:
            res["grading_defect_flags"] = extract_grading_defect_flags(res)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-sprite":
        res = audit_sprite(args.path, allow_soft_alpha=args.allow_soft_alpha, max_colors=args.max_colors, pixel_scale=args.pixel_scale, tile_size=args.tile_size, wang_edges=args.wang_edges)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-silhouette":
        res = audit_silhouette(args.candidate, args.reference, min_iou=args.min_iou, mask_mode=args.mask_mode, alpha_threshold=args.alpha_threshold, bg_tolerance=args.bg_tolerance, align_bbox=args.align_bbox, fill_holes=args.fill_holes, grid_size=args.grid_size, emit_diff_map=args.emit_diff_map, vertical_bands=args.vertical_bands, contour_chamfer_mm=args.contour_chamfer_mm)
        if args.emit_grading_flags:
            res["grading_defect_flags"] = extract_grading_defect_flags(res)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-reference":
        res = audit_reference(
            args.path, generator=args.generator, require_alpha=args.require_alpha, min_res=args.min_res,
            min_margin_pct=args.min_margin_pct, max_bg_stddev=args.max_bg_stddev,
            max_fg_crushed_pct=args.max_fg_crushed_pct, max_fg_clipped_pct=args.max_fg_clipped_pct,
            min_fg_coverage=args.min_fg_coverage, max_fg_coverage=args.max_fg_coverage,
            max_interior_hole_pct=args.max_interior_hole_pct,
        )
        if args.emit_grading_flags:
            res["grading_defect_flags"] = extract_grading_defect_flags(res)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-lut":
        res = audit_cube_lut(args.path)
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "audit-palette":
        res = audit_palette(json.loads(args.palette_json.read_text(encoding="utf-8")))
        print(json.dumps(res, indent=2))
        return 0 if res["valid"] else 1
    if args.command == "emit-comfy-workflow":
        wf = emit_comfy_workflow(args.preset, prompt=args.prompt, seed=args.seed, width=args.width, height=args.height)
        print(json.dumps(wf, indent=2))
        return 0
    if args.command == "record-provenance":
        rec = record_visual_provenance(
            args.project_root, asset_id=args.asset_id, asset_path=args.asset_path,
            generator_model=args.generator_model, prompt_text=args.prompt, seed=args.seed,
            c2pa_signed=args.c2pa_signed, human_authorship_actions=args.human_action,
            weight_file=args.weight_file, studio_mode=args.mode, shard_role=args.shard_role,
        )
        print(json.dumps(rec, indent=2))
        return 0
    if args.command == "verify":
        errs = verify_visual_provenance(args.project_root, require_c2pa=args.require_c2pa, studio_mode=args.mode)
        if errs:
            for e in errs:
                print(f"ERROR: {e}", file=sys.stderr)
            return 1
        print("OK: visual_provenance.json verified.")
        return 0
    oracle_rc = run_oracle_command(args)
    return 2 if oracle_rc is None else oracle_rc


if __name__ == "__main__":
    raise SystemExit(main())
