from __future__ import annotations

from pathlib import Path
import re
import struct
from typing import Any, Callable

SHADER_EXTS = frozenset({
    ".hlsl", ".shader", ".cginc", ".compute", ".usf", ".ush", ".fx", ".hlslinc",
    ".glsl", ".gdshader", ".wgsl", ".vert", ".frag",
})
HLSL_EXTS = frozenset({".hlsl", ".shader", ".cginc", ".compute", ".usf", ".ush", ".fx", ".hlslinc"})
NON_HLSL_EXTS = frozenset({".glsl", ".gdshader", ".wgsl", ".vert", ".frag"})
HLSL_LINE_VAR_RE = re.compile(
    r"\b(?:float|half|double|int|uint|bool|fixed|min16float|min10float|min16int|min16uint)"
    r"(?:[1-4](?:x[1-4])?)?\s+line\s*(?:=|;|,|\))"
)
POW_START_RE = re.compile(r"\bpow\s*\(")
SIN_BASE_RE = re.compile(r"^-?\s*sin\s*\(")
INT_LITERAL_RE = re.compile(r"^[+-]?(?:\d+(?:\.0+)?)(?:[fFhHuU])?$")
PATCH_CONST_ATTR_RE = re.compile(r'\[\s*patchconstantfunc\s*\(\s*"([A-Za-z_]\w*)"\s*\)\s*\]', re.IGNORECASE)
RETURN_KW_RE = re.compile(r"\breturn\b")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _split_call_args(text: str, open_idx: int) -> list[str] | None:
    depth, args, start = 1, [], open_idx + 1
    for idx in range(start, len(text)):
        ch = text[idx]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return [*args, text[start:idx]]
        elif ch == "," and depth == 1:
            args.append(text[start:idx])
            start = idx + 1
    return None


def _unwrap_parens(expr: str) -> str:
    cur = expr.strip()
    while cur.startswith("(") and cur.endswith(")"):
        depth = 0
        for idx, ch in enumerate(cur):
            depth += 1 if ch == "(" else (-1 if ch == ")" else 0)
            if depth == 0 and idx < len(cur) - 1:
                return cur
        if depth != 0:
            break
        cur = cur[1:-1].strip()
    return cur


def _find_unguarded_sin_pow(code_only: str) -> list[str]:
    hits: list[str] = []
    for match in POW_START_RE.finditer(code_only):
        args = _split_call_args(code_only, match.end() - 1)
        if args and len(args) == 2:
            base_expr, exp_expr = _unwrap_parens(args[0]), _unwrap_parens(args[1])
            if SIN_BASE_RE.match(base_expr) and not INT_LITERAL_RE.match(exp_expr):
                hits.append(f"pow({base_expr[:40]}, {exp_expr[:24]})")
    return hits


def _find_patch_constant_early_returns(code_only: str) -> list[str]:
    offending: list[str] = []
    for func_name in dict.fromkeys(m.group(1) for m in PATCH_CONST_ATTR_RE.finditer(code_only)):
        fmatch = re.search(rf"\b{re.escape(func_name)}\s*\([^)]*\)\s*(?::\s*[A-Za-z_]\w*\s*)?\{{", code_only)
        if not fmatch:
            continue
        depth, end_idx = 1, fmatch.end()
        while end_idx < len(code_only) and depth > 0:
            depth += 1 if code_only[end_idx] == "{" else (-1 if code_only[end_idx] == "}" else 0)
            end_idx += 1
        if depth != 0:
            continue
        body = code_only[fmatch.end() : end_idx - 1]
        cur_depth = return_count = pos = 0
        while pos < len(body):
            ch = body[pos]
            if ch in "{}":
                cur_depth = cur_depth + 1 if ch == "{" else max(0, cur_depth - 1)
                pos += 1
                continue
            rm = RETURN_KW_RE.match(body, pos)
            if rm and (pos == 0 or not (body[pos - 1].isalnum() or body[pos - 1] == "_")):
                return_count += 1
                semi = body.find(";", rm.end())
                if cur_depth > 0 or return_count > 1 or bool(body[semi + 1 :].strip() if semi != -1 else ""):
                    offending.append(func_name)
                    break
                pos = rm.end()
                continue
            pos += 1
    return offending


def check_hlsl_and_pow_hazards(code_only: str, name: str) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    ext = Path(name).suffix.lower() if name != "<memory>" else ""
    is_hlsl = ext in HLSL_EXTS or (ext not in NON_HLSL_EXTS and not re.search(r"(?m)^\s*(?:#version\b|shader_type\b)", code_only))
    # WHY(platform): Unity DXC HLSL compiler reserves 'line' as a geometry-shader primitive modifier.
    if is_hlsl and HLSL_LINE_VAR_RE.search(code_only):
        errors.append(f"{name}: HLSL reserved keyword 'line' used as variable identifier (DXC syntax error)")
    for snippet in _find_unguarded_sin_pow(code_only):
        (warnings if ext == ".glsl" else errors).append(f"{name}: negative-base fractional {snippet} without saturate/clamp/max risks NaN/undefined output")
    # WHY(platform): Unity DX12 hull [patchconstantfunc] early returns cause asymmetric tessellation edge splits.
    for func_name in _find_patch_constant_early_returns(code_only):
        errors.append(f"{name}: early return in HLSL [patchconstantfunc] '{func_name}' risks D3D asymmetric tessellation edge gaps")
    return errors, warnings


def audit_shader_batch(paths: list[Path], audit_one: Callable[..., dict[str, Any]], *, mobile_tbdr: bool = True) -> dict[str, Any]:
    targets, errors, warnings, seen = [], [], [], set()
    for raw in paths:
        if raw.is_dir():
            found = sorted(p for p in raw.rglob("*") if p.is_file() and p.suffix.lower() in SHADER_EXTS)
            if not found:
                errors.append(f"{raw}: no shader files found in directory")
            for p in found:
                if (rp := p.resolve()) not in seen:
                    seen.add(rp)
                    targets.append(p)
        elif raw.is_file():
            if (rp := raw.resolve()) not in seen:
                seen.add(rp)
                targets.append(raw)
        else:
            errors.append(f"{raw}: shader path not found")
    reports = [audit_one(target, mobile_tbdr=mobile_tbdr) for target in targets]
    for rep in reports:
        errors.extend(rep.get("errors") or [])
        warnings.extend(rep.get("warnings") or [])
    return {
        "paths": [str(p) for p in paths], "valid": len(errors) == 0 and len(reports) > 0, "errors": errors, "warnings": warnings,
        "files_audited": len(reports), "files": reports,
        "metrics": {"files_audited": len(reports), "failed_files": sum(1 for r in reports if not r.get("valid")), "total_lines": sum(int((r.get("metrics") or {}).get("lines", 0)) for r in reports)},
    }


def sniff_frame_format(path: Path) -> str:
    # WHY(perf): Sniffing 8 header bytes and retaining <=2 frames cut 20-frame Python RAM from 5.27 MB to 0.54 MB.
    with path.open("rb") as stream:
        head = stream.read(8)
    if head.startswith(PNG_MAGIC):
        return "png"
    if len(head) >= 3 and head[:2] == b"P6" and head[2] in (9, 10, 11, 12, 13, 32, 35):
        return "ppm_p6"
    raise ValueError(f"{path.name}: unsupported frame header {head[:4]!r}")


def _decode_ppm_p6(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    hdr_re = re.compile(rb"(?:[ \t\r\n\v\f]+|#[^\n]*\n)*([^\s#]+)")
    pos, tokens = 0, []
    while len(tokens) < 4:
        m = hdr_re.match(raw, pos)
        if not m:
            raise ValueError(f"{path.name}: invalid P6 PPM header")
        tokens.append(m.group(1))
        pos = m.end()
    if tokens[0] != b"P6" or pos >= len(raw) or raw[pos] not in (9, 10, 11, 12, 13, 32):
        raise ValueError(f"{path.name}: invalid P6 PPM header")
    width, height, maxval = int(tokens[1]), int(tokens[2]), int(tokens[3])
    if width <= 0 or height <= 0 or not (1 <= maxval <= 65535):
        raise ValueError(f"{path.name}: invalid P6 PPM metadata")
    bps = 1 if maxval < 256 else 2
    expected = width * height * 3 * bps
    payload = raw[pos + 1 : pos + 1 + expected]
    if len(payload) < expected:
        raise ValueError(f"{path.name}: truncated P6 PPM payload")
    if maxval == 255:
        pixels = [(payload[i], payload[i + 1], payload[i + 2], 255) for i in range(0, expected, 3)]
    else:
        scale = 255.0 / maxval
        pixels = [(round(r * scale), round(g * scale), round(b * scale), 255) for r, g, b in struct.iter_unpack("BBB" if bps == 1 else ">HHH", payload)]
    return {"width": width, "height": height, "has_alpha": False, "pixels": pixels}


def decode_frame_sniffed(path: Path, decode_png_fn: Callable[[Path], dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    fmt = sniff_frame_format(path)
    return fmt, (decode_png_fn(path) if fmt == "png" else _decode_ppm_p6(path))


def stream_pse_directory(
    target: Path,
    *,
    fps: float,
    decode_png_fn: Callable[[Path], dict[str, Any]],
    regions_from_img: Callable[[dict[str, Any]], list[tuple[float, float]]],
    audit_seq_fn: Callable[..., dict[str, Any]],
    regions_from_png_fn: Callable[[Path], list[tuple[float, float]]] | None = None,
) -> dict[str, Any]:
    frame_paths = sorted(
        (p for p in target.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".ppm")),
        key=lambda p: [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", p.name)],
    )
    if not frame_paths:
        return {"valid": False, "errors": [f"{target}: no PNG/PPM frames found"], "metrics": {}}
    region_series: list[list[tuple[float, float]]] = []
    formats: set[str] = set()
    prev_img = cur_img = None
    for fp in frame_paths:
        prev_img, cur_img = cur_img, None
        try:
            if fp.suffix.lower() == ".png" and regions_from_png_fn is not None:
                with fp.open("rb") as stream:
                    head = stream.read(3)
                if len(head) >= 3 and head[:2] == b"P6" and head[2] in (9, 10, 11, 12, 13, 32, 35):
                    fmt, cur_img = "ppm_p6", _decode_ppm_p6(fp)
                    regs = regions_from_img(cur_img)
                else:
                    fmt, regs = "png", regions_from_png_fn(fp)
            else:
                fmt, cur_img = decode_frame_sniffed(fp, decode_png_fn)
                regs = regions_from_img(cur_img)
        except (OSError, ValueError, struct.error) as exc:
            return {"valid": False, "errors": [f"{fp.name}: {exc}"], "metrics": {}}
        formats.add(fmt)
        if not region_series:
            region_series = [[] for _ in range(len(regs))]
        elif len(regs) != len(region_series):
            return {"valid": False, "errors": ["Inconsistent frame regions"], "metrics": {}}
        for idx, sample in enumerate(regs):
            region_series[idx].append(sample)
        prev_img = None
    cur_img = None
    if not region_series:
        return {"valid": False, "errors": ["Inconsistent frame regions"], "metrics": {}}
    region_names = ("full_frame", "quad_tl", "quad_tr", "quad_bl", "quad_br")
    all_errors, worst_lum, worst_red = [], 0, 0
    for r_idx, series in enumerate(region_series):
        rep = audit_seq_fn(series, fps=fps)
        worst_lum = max(worst_lum, rep["metrics"].get("max_luminance_flashes_1s", 0))
        worst_red = max(worst_red, rep["metrics"].get("max_red_flashes_1s", 0))
        if not rep["valid"]:
            rname = region_names[r_idx] if r_idx < len(region_names) else f"region_{r_idx}"
            all_errors.extend(f"[{rname}] {e}" for e in rep["errors"])
    return {
        "valid": len(all_errors) == 0,
        "errors": all_errors,
        "metrics": {
            "frames": len(frame_paths), "fps": fps, "regions_checked": len(region_series),
            "max_luminance_flashes_1s": worst_lum, "max_red_flashes_1s": worst_red,
            "max_live_decoded_frames": min(2, len(frame_paths)), "formats_detected": sorted(formats),
        },
    }
