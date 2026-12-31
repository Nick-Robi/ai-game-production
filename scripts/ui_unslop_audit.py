#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import struct
import zlib
from collections import Counter
from pathlib import Path
from typing import Any, Sequence

SCHEMA_VERSION = "1.0.0"
DEFAULT_SRGB_MIN, DEFAULT_SRGB_MAX = 0.11, 0.95
DEFAULT_MIN_TOUCH_PT, DEFAULT_MIN_PRESS_SCALE = 44.0, 0.95
SCAN_EXTS = frozenset({".cs", ".uss", ".uxml", ".css", ".scss", ".gd", ".tscn", ".json", ".html", ".ts", ".tsx"})
SKIP_DIRS = frozenset({".git", "node_modules", "Library", "Temp", "obj", "build", "dist", "__pycache__", ".archive"})

_UNITY_OBJ_TYPES = (
    "UnityEngine\\.Object|GameObject|Component|MonoBehaviour|Transform|RectTransform|Canvas|CanvasGroup|"
    "Graphic|Image|RawImage|Button|Toggle|Slider|ScrollRect|Selectable|Mask|RectMask2D|Text|TMP_Text|"
    "TextMeshProUGUI|Material|Sprite|Texture|Texture2D|Shader|ScriptableObject|Camera|Animator|"
    "AudioSource|Collider|Collider2D|Rigidbody|Rigidbody2D"
)
_UNITY_VAR_DECL_RE = re.compile(rf"\b(?:{_UNITY_OBJ_TYPES})\s+([A-Za-z_][A-Za-z0-9_]*)\b")
_UNITY_DIRECT_NULL_COALESCE_RE = re.compile(
    r"(?:GetComponent(?:InChildren|InParent)?\s*<[^>]+>\s*\([^)]*\)|"
    r"Find(?:Any|First)?Object(?:s)?(?:Of|By)Type\s*<[^>]+>\s*\([^)]*\)|"
    r"\b(?:gameObject|transform|rectTransform|canvas|sprite|material|mainCamera|parent)\b)\s*\?\?=?"
)
_ADD_UI_VERTEX_QUAD_RE = re.compile(r"\bAddUIVertexQuad\s*\(")
_CS_COLOR_FLOAT_RE = re.compile(r"\bnew\s+Color\s*\(\s*([0-9]*\.?[0-9]+)f?\s*,\s*([0-9]*\.?[0-9]+)f?\s*,\s*([0-9]*\.?[0-9]+)f?(?:\s*,\s*[^)]+)?\)")
_CS_COLOR32_RE = re.compile(r"\bnew\s+Color32\s*\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)")
_CSS_HEX_COLOR_RE = re.compile(r"(?:color|background(?:-color)?|border(?:-[a-z]+)?-color|fill|stroke|tint|\"\$value\"|\"color\"|TryParseHtmlString)\s*[:=(]\s*['\"]?#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{3})(?![0-9A-Fa-f])")
_CSS_RGB_COLOR_RE = re.compile(r"\brgba?\s*\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})(?:\s*,\s*[^)]+)?\)")
_STRING_LITERAL_RE = re.compile(r'"([^"\\]*(?:\\.[^"\\]*)*)"|\'([^\'\\]*(?:\\.[^\'\\]*)*)\'')
_SHORTCUT_GLYPH_RE = re.compile(r"(?:\(\s*(?:[A-Z]|Tab|Esc|Enter|Space|Shift|Ctrl|Alt|F[1-9]|F1[0-2])\s*\)|\[\s*(?:[A-Z]|Tab|Esc|Enter|Space|F[1-9]|F1[0-2])\s*\])")
_DEV_TOKEN_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\[(?:OPEN|DONE|WIP|DEBUG|PLACEHOLDER)\]"), "dev_bracket_token"),
    (re.compile(r"\bCIELAB\b"), "dev_jargon_cielab"),
    (re.compile(r"\b(?:TODO|FIXME|LOREM\s+IPSUM)\b", re.IGNORECASE), "leaked_todo_or_placeholder"),
)
_CS_SIZE_DELTA_RE = re.compile(r"\b(?:sizeDelta|rectSize|hitSize|touchSize)\s*=\s*new\s+Vector2\s*\(\s*([0-9]*\.?[0-9]+)f?\s*,\s*([0-9]*\.?[0-9]+)f?\s*\)")
_CS_TOUCH_SCALAR_RE = re.compile(r"\b(?:minWidth|minHeight|preferredWidth|preferredHeight|[A-Za-z0-9_]*(?:TouchTarget|HitTarget|ButtonHeight|ButtonWidth|TapSize)[A-Za-z0-9_]*)\s*=\s*([0-9]*\.?[0-9]+)f?")
_CSS_SIZE_PROP_RE = re.compile(r"(?<![A-Za-z0-9_-])(min-width|min-height|width|height)\s*:\s*([0-9]*\.?[0-9]+)\s*(?:px|pt|dp)\b", re.IGNORECASE)
_JSON_TOUCH_KEY_RE = re.compile(r'"[^"]*(?:touch|tap|hit|button)[^"]*(?:size|width|height|target|min)[^"]*"\s*:\s*([0-9]*\.?[0-9]+)', re.IGNORECASE)
_CS_PRESS_SCALE_RE = re.compile(r"\b[A-Za-z0-9_]*(?:Press|Pressed|Active)[A-Za-z0-9_]*Scale[A-Za-z0-9_]*\s*=\s*([0-9]*\.?[0-9]+)f?", re.IGNORECASE)
_CSS_SCALE_FUNC_RE = re.compile(r"\bscale(?:3d|X|Y)?\s*\(\s*([0-9]*\.?[0-9]+)", re.IGNORECASE)
_CSS_SCALE_PROP_RE = re.compile(r"(?<![A-Za-z0-9_-])scale\s*:\s*([0-9]*\.?[0-9]+)\b", re.IGNORECASE)
_JSON_PRESS_SCALE_RE = re.compile(r'"[^"]*(?:press|active)[^"]*scale[^"]*"\s*:\s*([0-9]*\.?[0-9]+)', re.IGNORECASE)
_INTERACTIVE_SELECTOR_RE = re.compile(r"(?:button|\.btn|toggle|input|tab|chip|icon-btn|hit|touch|tap|interactive|selectable)", re.IGNORECASE)


def _add(findings: list[dict[str, Any]], severity: str, rule: str, file: str, line: int, detail: str) -> None:
    findings.append({"severity": severity, "rule": rule, "file": file, "line": line, "detail": detail[:160]})


def _hex_to_srgb(h: str) -> tuple[float, float, float]:
    h6 = "".join(c * 2 for c in h) if len(h) == 3 else h
    return (int(h6[0:2], 16) / 255.0, int(h6[2:4], 16) / 255.0, int(h6[4:6], 16) / 255.0)


def _check_srgb(rgb: tuple[float, float, float], lo: float, hi: float, findings: list[dict[str, Any]], rel: str, ln: int, raw: str) -> None:
    if any(ch < lo - 1e-4 or ch > hi + 1e-4 for ch in rgb):
        _add(findings, "error", "srgb_bounds", rel, ln, f"sRGB ({rgb[0]:.3f}, {rgb[1]:.3f}, {rgb[2]:.3f}) outside [{lo:.2f}, {hi:.2f}]: {raw}")


def _string_literals(line: str) -> list[str]:
    return [m.group(1) if m.group(1) is not None else m.group(2) for m in _STRING_LITERAL_RE.finditer(line)]


def _check_copy(lit: str, rel: str, ln: int, findings: list[dict[str, Any]]) -> None:
    if _SHORTCUT_GLYPH_RE.search(lit):
        _add(findings, "error", "hardcoded_shortcut_glyph", rel, ln, f"Hardcoded shortcut glyph in UI copy: {lit!r}")
    for pat, tag in _DEV_TOKEN_PATTERNS:
        if pat.search(lit):
            _add(findings, "error", "leaked_dev_token", rel, ln, f"Leaked dev token ({tag}) in UI copy: {lit!r}")


def _scan_csharp(rel: str, lines: Sequence[str], findings: list[dict[str, Any]], lo: float, hi: float, min_pt: float, min_scale: float) -> None:
    unity_vars = {m.group(1) for ln in lines for m in _UNITY_VAR_DECL_RE.finditer(ln)}
    var_coalesce_re = re.compile(r"\b(?:" + "|".join(re.escape(v) for v in sorted(unity_vars)) + r")\s*\?\?=?") if unity_vars else None
    for lineno, line in enumerate(lines, start=1):
        code = line.split("//", 1)[0]
        stripped = code.strip()
        if not stripped:
            continue
        if _ADD_UI_VERTEX_QUAD_RE.search(code):
            _add(findings, "error", "unity6_add_ui_vertex_quad", rel, lineno, "VertexHelper.AddUIVertexQuad drops UV2/UV3 in Unity 6; emit 4 explicit vertices.")
        if _UNITY_DIRECT_NULL_COALESCE_RE.search(code) or (var_coalesce_re is not None and var_coalesce_re.search(code)):
            _add(findings, "error", "unity_object_null_coalesce", rel, lineno, f"CLR '??' bypasses UnityEngine.Object fake-null equality: {stripped[:96]}")
        for m in _CS_COLOR_FLOAT_RE.finditer(code):
            _check_srgb((float(m.group(1)), float(m.group(2)), float(m.group(3))), lo, hi, findings, rel, lineno, m.group(0))
        for m in _CS_COLOR32_RE.finditer(code):
            _check_srgb((int(m.group(1)) / 255.0, int(m.group(2)) / 255.0, int(m.group(3)) / 255.0), lo, hi, findings, rel, lineno, m.group(0))
        for m in _CSS_HEX_COLOR_RE.finditer(code):
            _check_srgb(_hex_to_srgb(m.group(1)), lo, hi, findings, rel, lineno, m.group(0))
        for m in _CS_SIZE_DELTA_RE.finditer(code):
            w, h = float(m.group(1)), float(m.group(2))
            if min(w, h) < min_pt:
                _add(findings, "error", "touch_target_too_small", rel, lineno, f"Touch target {w:g}x{h:g} pt < {min_pt:g} pt minimum.")
        for m in _CS_TOUCH_SCALAR_RE.finditer(code):
            if float(m.group(1)) < min_pt:
                _add(findings, "error", "touch_target_too_small", rel, lineno, f"Touch dimension {float(m.group(1)):g} pt < {min_pt:g} pt: {m.group(0)}")
        for m in _CS_PRESS_SCALE_RE.finditer(code):
            if float(m.group(1)) < min_scale:
                _add(findings, "error", "press_scale_too_small", rel, lineno, f"Press scale {float(m.group(1)):.3f} < {min_scale:.2f} minimum.")
        for lit in _string_literals(code):
            _check_copy(lit, rel, lineno, findings)


def _scan_style_or_markup(rel: str, ext: str, lines: Sequence[str], findings: list[dict[str, Any]], lo: float, hi: float, min_pt: float, min_scale: float) -> None:
    in_active = in_interactive = False
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped:
            continue
        if "{" in stripped:
            sel = stripped.split("{", 1)[0]
            in_active = in_active or (":active" in sel.lower())
            in_interactive = in_interactive or bool(_INTERACTIVE_SELECTOR_RE.search(sel))
        for m in _CSS_HEX_COLOR_RE.finditer(line):
            _check_srgb(_hex_to_srgb(m.group(1)), lo, hi, findings, rel, lineno, m.group(0))
        for m in _CSS_RGB_COLOR_RE.finditer(line):
            _check_srgb((int(m.group(1)) / 255.0, int(m.group(2)) / 255.0, int(m.group(3)) / 255.0), lo, hi, findings, rel, lineno, m.group(0))
        if ext in (".uss", ".css", ".scss"):
            if in_interactive:
                for m in _CSS_SIZE_PROP_RE.finditer(line):
                    if float(m.group(2)) < min_pt:
                        _add(findings, "error", "touch_target_too_small", rel, lineno, f"Interactive control {m.group(1)}={float(m.group(2)):g} < {min_pt:g} pt.")
            if in_active or ":active" in line.lower():
                for pat in (_CSS_SCALE_FUNC_RE, _CSS_SCALE_PROP_RE):
                    for m in pat.finditer(line):
                        if float(m.group(1)) < min_scale:
                            _add(findings, "error", "press_scale_too_small", rel, lineno, f":active press scale {float(m.group(1)):.3f} < {min_scale:.2f} minimum.")
        if ext == ".json":
            for m in _JSON_TOUCH_KEY_RE.finditer(line):
                if float(m.group(1)) < min_pt:
                    _add(findings, "error", "touch_target_too_small", rel, lineno, f"Token touch target {float(m.group(1)):g} < {min_pt:g} pt.")
            for m in _JSON_PRESS_SCALE_RE.finditer(line):
                if float(m.group(1)) < min_scale:
                    _add(findings, "error", "press_scale_too_small", rel, lineno, f"Token press scale {float(m.group(1)):.3f} < {min_scale:.2f} minimum.")
        lits = _string_literals(line)
        for lit in lits:
            _check_copy(lit, rel, lineno, findings)
        if ext in (".uxml", ".html") and not lits:
            for pat, tag in _DEV_TOKEN_PATTERNS:
                if pat.search(stripped):
                    _add(findings, "error", "leaked_dev_token", rel, lineno, f"Leaked dev token ({tag}) in markup.")
        if "}" in stripped:
            in_active = in_interactive = False


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def _audit_png_srgb(path: Path, srgb_min: float, srgb_max: float) -> list[dict[str, Any]]:
    raw = path.read_bytes()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        return [{"severity": "warn", "rule": "png_parse_error", "file": path.name, "line": 0, "detail": "Not a PNG file"}]
    pos, w, h, ctype, idat = 8, 0, 0, 0, []
    while pos + 8 <= len(raw):
        ln, tag = struct.unpack(">I", raw[pos : pos + 4])[0], raw[pos + 4 : pos + 8]
        chunk, pos = raw[pos + 8 : pos + 8 + ln], pos + 12 + ln
        if tag == b"IHDR":
            w, h, bd, ctype, _, _, il = struct.unpack(">IIBBBBB", chunk)
            if bd != 8 or il != 0 or ctype not in (2, 6):
                return [{"severity": "warn", "rule": "png_parse_error", "file": path.name, "line": 0, "detail": "Unsupported PNG format"}]
        elif tag == b"IDAT":
            idat.append(chunk)
        elif tag == b"IEND":
            break
    bpp, buf = (4 if ctype == 6 else 3), zlib.decompress(b"".join(idat))
    stride, prev, low_px, high_px, total = w * bpp, bytearray(w * bpp), 0, 0, 0
    lo_b, hi_b = int(round(srgb_min * 255.0)), int(round(srgb_max * 255.0))
    for y in range(h):
        off = y * (stride + 1)
        ft, row = buf[off], bytearray(buf[off + 1 : off + 1 + stride])
        for i in range(stride):
            a = row[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if ft == 1: row[i] = (row[i] + a) & 0xFF
            elif ft == 2: row[i] = (row[i] + b) & 0xFF
            elif ft == 3: row[i] = (row[i] + ((a + b) >> 1)) & 0xFF
            elif ft == 4: row[i] = (row[i] + _paeth(a, b, c)) & 0xFF
        prev = row
        for x in range(0, w, max(1, w // 64)):
            r, g, b_val = row[x * bpp], row[x * bpp + 1], row[x * bpp + 2]
            total += 1
            low_px += int(r < lo_b or g < lo_b or b_val < lo_b)
            high_px += int(r > hi_b or g > hi_b or b_val > hi_b)
    if low_px / max(1, total) > 0.02 or high_px / max(1, total) > 0.02:
        return [{"severity": "warn", "rule": "srgb_clamp_pixel_outlier", "file": path.name, "line": 0, "detail": f"low={low_px / max(1, total):.3f} high={high_px / max(1, total):.3f}"}]
    return []


def collect_target_files(paths: Sequence[str | Path]) -> list[Path]:
    found: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_file() and p.suffix.lower() in SCAN_EXTS:
            found.append(p.resolve())
        elif p.is_dir():
            found.extend(c.resolve() for c in sorted(p.rglob("*")) if c.is_file() and c.suffix.lower() in SCAN_EXTS and not (SKIP_DIRS & set(c.parts)))
    return sorted(set(found))


def audit_ui(
    paths: Sequence[str | Path],
    *,
    captures_dir: str | Path | None = None,
    srgb_min: float = DEFAULT_SRGB_MIN,
    srgb_max: float = DEFAULT_SRGB_MAX,
    min_touch_pt: float = DEFAULT_MIN_TOUCH_PT,
    min_press_scale: float = DEFAULT_MIN_PRESS_SCALE,
) -> dict[str, Any]:
    files, findings = collect_target_files(paths), []
    for fp in files:
        lines, ext = fp.read_text(encoding="utf-8", errors="replace").splitlines(), fp.suffix.lower()
        if ext == ".cs":
            _scan_csharp(fp.name, lines, findings, srgb_min, srgb_max, min_touch_pt, min_press_scale)
        else:
            _scan_style_or_markup(fp.name, ext, lines, findings, srgb_min, srgb_max, min_touch_pt, min_press_scale)
    captures_scanned = 0
    if captures_dir:
        for png in sorted(Path(captures_dir).glob("*.png")) if Path(captures_dir).is_dir() else ():
            captures_scanned += 1
            findings.extend(_audit_png_srgb(png, srgb_min, srgb_max))
    error_count = sum(1 for f in findings if f["severity"] == "error")
    warn_count = sum(1 for f in findings if f["severity"] == "warn")
    return {
        "schema_version": SCHEMA_VERSION, "command": "audit", "valid": True, "verdict": "PASS" if error_count == 0 else "FAIL",
        "files_scanned": len(files), "captures_scanned": captures_scanned, "error_count": error_count, "warn_count": warn_count,
        "rule_counts": dict(sorted(Counter(f["rule"] for f in findings).items())), "findings": findings,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ui_unslop_audit.py", description="Engine-agnostic and Unity C#/USS/UI static unslop auditor.")
    sub = p.add_subparsers(dest="command", required=True)
    pa = sub.add_parser("audit", help="Audit UI source files, styles, tokens, and optional PNG captures.")
    pa.add_argument("paths", nargs="+")
    pa.add_argument("--captures", default=None)
    pa.add_argument("--srgb-min", type=float, default=DEFAULT_SRGB_MIN)
    pa.add_argument("--srgb-max", type=float, default=DEFAULT_SRGB_MAX)
    pa.add_argument("--min-touch-pt", type=float, default=DEFAULT_MIN_TOUCH_PT)
    pa.add_argument("--min-press-scale", type=float, default=DEFAULT_MIN_PRESS_SCALE)
    pa.add_argument("--fail-on", choices=("error", "warn", "none"), default="error")
    pa.add_argument("--out-json", default=None)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    rep = audit_ui(args.paths, captures_dir=args.captures, srgb_min=args.srgb_min, srgb_max=args.srgb_max, min_touch_pt=args.min_touch_pt, min_press_scale=args.min_press_scale)
    if args.out_json:
        out = Path(args.out_json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(rep, indent=2))
    if args.fail_on == "error" and rep["error_count"] > 0:
        return 1
    if args.fail_on == "warn" and (rep["error_count"] > 0 or rep["warn_count"] > 0):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
