#!/usr/bin/env python3

from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any
import unicodedata
from urllib.parse import unquote

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.visual_pipeline import decode_png, relative_luminance

DEFAULT_TOOLKIT_ROOT = Path(__file__).resolve().parents[1] / ".agents" / "skills" / "glsl-shader-toolkit"
TOOLKIT_ALLOWED_EXTS = frozenset({".glsl", ".md", ".json"})
TOOLKIT_ALLOWED_EXTENSIONLESS = frozenset({"LICENSE"})
TROJAN_BIDI_RE = re.compile(
    r"[\u034f\u061c\u180e\u200b-\u200f\u2028-\u202f\u2060-\u206f\ufeff\U000e0000-\U000e007f]"
)
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u0080-\u009f]")
DEFINE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
GLSL_NUM_PAT = r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
TIME_SYM_PAT = r"(?<![A-Za-z0-9_])(?:TIME|_Time\.y|View\.GameTime|u_time|uTime)(?![A-Za-z0-9_])"
TIME_STROBE_TERM_RE = re.compile(
    rf"(?:{TIME_SYM_PAT}\s*\*\s*({GLSL_NUM_PAT})|({GLSL_NUM_PAT})\s*\*\s*{TIME_SYM_PAT})"
)
TRIG_CALL_START_RE = re.compile(r"\b(?:sin|cos)\s*\(")
ARRAY_DECL_RE = re.compile(
    r"\b(?:float|int|uint|bool|vec[234]|ivec[234]|uvec[234]|bvec[234]|mat[234](?:x[234])?)"
    r"\s*(?:\[\s*(\d+)\s*\]\s+[A-Za-z_]\w*|[A-Za-z_]\w*\s*\[\s*(\d+)\s*\])"
)
CONST_UNIFORM_PREFIX_RE = re.compile(
    r"^(?:(?:static|readonly|highp|mediump|lowp)\s+)*(?:const|uniform)\b"
)
NEG_POW_RE = re.compile(r"\bpow\s*\(\s*-\s*[0-9.]")
EXPERIMENT_CHECK_STUDIES = frozenset({22, 23, 25, 29, 32, 33, 36})
MD_EXTERNAL_SCHEMES = ("http://", "https://", "mailto:")
MD_URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
MD_BLOCKQUOTE_PREFIX_RE = re.compile(r"^((?:[ ]{0,3}>[ ]?)*)")
MD_FENCE_OPEN_RE = re.compile(r"^((?:[ ]{0,3}>[ ]?)*)[ ]{0,3}(`{3,}|~{3,})(.*)$")
MD_FENCE_CLOSE_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})[ \t]*$")
MD_LIST_ITEM_RE = re.compile(r"^[ ]{0,3}(?:[-+*]|\d{1,9}[.)])(?:[ \t]+|$)")
MD_REF_DEF_HEAD_RE = re.compile(r"^((?:[ ]{0,3}>[ ]?)*)[ ]{0,3}\[(?:\\.|[^\]\\\n])+\]:[ \t]*(.*)$")
MD_ATX_HEADING_RE = re.compile(r"^[ ]{0,3}#{1,6}[ \t]+(.+?)(?:[ \t]+#+[ \t]*)?$")
MD_SETEXT_UNDERLINE_RE = re.compile(r"^[ ]{0,3}(?:=+|-+)[ \t]*$")
MD_THEMATIC_BREAK_RE = re.compile(r"^[ ]{0,3}(?:(?:-[ \t]*){3,}|(?:\*[ \t]*){3,}|(?:_[ \t]*){3,})$")
MD_TABLE_SEP_RE = re.compile(r"^[ ]{0,3}\|?[ \t]*:?-{1,}:?[ \t]*(?:\|[ \t]*:?-{1,}:?[ \t]*)+\|?[ \t]*$")
MD_HTML_TAG_RE = re.compile(r"""<([A-Za-z][A-Za-z0-9:-]*)(?:[ \t\n]((?:[^<>"']|"[^"]*"|'[^']*')*))?>""")
MD_HTML_ANCHOR_ATTR_RE = re.compile(
    r"""(?<![A-Za-z0-9_-])(?:id|name)\s*=\s*(?:"([^"]+)"|'([^']+)'|([^\s"'=<>`]+))""",
    re.IGNORECASE,
)
MD_HTML_LINK_TAGS = frozenset({"a", "area", "audio", "embed", "iframe", "img", "link", "source", "track", "video"})
MD_HTML_LINK_ATTR_RE = re.compile(
    r"""(?<![A-Za-z0-9_-])(?:href|src)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))""",
    re.IGNORECASE,
)
MD_AUTOLINK_RE = re.compile(r"<([A-Za-z][A-Za-z0-9+.-]{1,31}:[^\s<>]*)>")
MD_LINE_ANCHOR_RE = re.compile(r"^L(\d+)(?:-L(\d+))?$")

DISALLOWED_SHADER_LICENSES = (
    ("shadertoy.com", "Shadertoy default CC-BY-NC-SA-3.0 code is hard-blocked unless explicit MIT/CC0 header is present"),
    ("gnu general public license", "GPL copyleft shader code is hard-blocked in closed-source commercial games"),
    ("gpl-3.0", "GPL-3.0 shader code is hard-blocked in closed-source commercial games"),
    ("gpl-2.0", "GPL-2.0 shader code is hard-blocked in closed-source commercial games"),
    ("agpl-3.0", "AGPL-3.0 shader code is hard-blocked in closed-source commercial games"),
    ("lgpl-", "LGPL copyleft shader code is hard-blocked in closed-source commercial games"),
    ("cc-by-nc", "Non-commercial CC-BY-NC shader code is hard-blocked"),
)


def _strip_c_comments(text: str) -> str:
    no_block = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    return re.sub(r"//[^\n]*", "", no_block)


def _find_time_strobes(code_only: str) -> list[tuple[float, float]]:
    seen_spans: set[tuple[int, int]] = set()
    hits: list[tuple[float, float]] = []
    n = len(code_only)
    for tm in TRIG_CALL_START_RE.finditer(code_only):
        start = tm.end()
        depth = 1
        idx = start
        while idx < n and depth > 0:
            ch = code_only[idx]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            idx += 1
        if depth != 0:
            continue
        arg_text = code_only[start : idx - 1]
        for m in TIME_STROBE_TERM_RE.finditer(arg_text):
            span = (start + m.start(), start + m.end())
            if span in seen_spans:
                continue
            seen_spans.add(span)
            freq_rad = float(m.group(1) or m.group(2))
            hz = freq_rad / (2.0 * 3.14159265)
            if hz > 3.0:
                hits.append((freq_rad, hz))
    return hits


def _find_large_non_const_arrays(code_only: str) -> list[int]:
    no_preproc = re.sub(r"^[ \t]*#(?:[^\n\\]|\\.)*$", "", code_only, flags=re.MULTILINE)
    sizes: list[int] = []
    for stmt in re.split(r"[;{}]", no_preproc):
        st = stmt.strip()
        if not st or CONST_UNIFORM_PREFIX_RE.match(st):
            continue
        for m in ARRAY_DECL_RE.finditer(st):
            sz = int(m.group(1) or m.group(2))
            if sz >= 32:
                sizes.append(sz)
    return sizes


def audit_shader_text(text: str, *, name: str = "<memory>", mobile_tbdr: bool = True) -> dict[str, Any]:
    lower = text.lower()
    code_only = _strip_c_comments(text)
    code_lower = code_only.lower()
    errors: list[str] = []
    warnings: list[str] = []

    has_permissive_override = any(tok in lower for tok in ("mit license", "cc0-1.0", "public domain", "apache-2.0"))
    for marker, reason in DISALLOWED_SHADER_LICENSES:
        if marker in lower and not (marker == "shadertoy.com" and has_permissive_override):
            errors.append(f"{name}: {reason}")

    is_opaque_hint = (
        "blend_mix" not in code_lower
        and "blend_add" not in code_lower
        and "blend_premul_alpha" not in code_lower
        and "alpha_scissor" not in code_lower
        and "transparent" not in lower
    )
    if mobile_tbdr and is_opaque_hint and re.search(r"\b(?:discard\s*;|clip\s*\()", code_only):
        errors.append(
            f"{name}: fragment discard/clip() in opaque shader disables mobile TBDR Early-Z / HSR"
        )

    if re.search(r"\bwhile\s*\(", code_only):
        errors.append(f"{name}: unbounded while() loop risks GPU TDR hang; use bounded constant for() loop")

    # WHY(spec): ITU-R BT.1702-3 flags flashing above 3 Hz, i.e. time multipliers with omega > 2*pi*3 ~= 18.85 rad/s.
    detected_strobes_hz: list[float] = []
    if "reduced_flash" not in code_lower and "u_vfx_flash_scale" not in code_lower:
        for freq_rad, hz in _find_time_strobes(code_only):
            detected_strobes_hz.append(round(hz, 2))
            errors.append(
                f"{name}: unclamped time strobe * {freq_rad} (~{hz:.1f} Hz > 3.0 Hz ITU-R BT.1702 PSE ceiling) without reduced_flash guard"
            )

    frame_strobe_match = re.search(r"\b(FRAME_COUNT|frame_index|gl_FrameID)\b", code_only)
    if frame_strobe_match:
        sym = frame_strobe_match.group(1)
        errors.append(
            f"{name}: FPS-coupled {sym} strobe scales directly with monitor refresh rate (violates fixed-time ITU-R BT.1702-3 PSE ceiling); use clamped TIME with reduced_flash guard"
        )

    # WHY(spec): GLSL ES 3.00 / WebGL2: pow(x, y) is undefined for x < 0, even with integer exponents.
    if NEG_POW_RE.search(code_only):
        warnings.append(
            f"{name}: pow() with negative literal base is undefined/NaN in GLSL ES 3.00 / WebGL2; use x*x or pow(max(x, 1e-6), y)"
        )

    large_arrays = _find_large_non_const_arrays(code_only)
    if large_arrays:
        warnings.append(
            f"{name}: {len(large_arrays)} large non-const array(s) (max len {max(large_arrays)}) risk GPU VGPR register spill; prefer top-K scalars or hash recomputation"
        )

    tex_taps = len(re.findall(r"\b(?:texture|textureLod|tex2D|SAMPLE_TEXTURE2D|textureSample)\s*\(", code_only))
    if mobile_tbdr and tex_taps > 8:
        warnings.append(f"{name}: {tex_taps} texture samples (> 8 mobile TBDR bandwidth recommendation)")

    return {
        "path": name,
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "texture_samples": tex_taps,
            "lines": len(text.splitlines()),
            "strobe_hz": detected_strobes_hz,
        },
    }


def audit_shader(path: Path, *, mobile_tbdr: bool = True) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    res = audit_shader_text(text, name=path.name, mobile_tbdr=mobile_tbdr)
    res["path"] = str(path)
    return res


def _saturated_red_metric(r: int, g: int, b: int) -> float:
    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    total = rf + gf + bf
    if total <= 1e-6 or (rf / total) < 0.8:
        return 0.0
    return max(0.0, (rf - gf - bf) * 320.0)


def _frame_regions_from_png(path: Path) -> list[tuple[float, float]]:
    img = decode_png(path)
    w, h = img["width"], img["height"]
    pixels = img["pixels"]
    n = max(1, len(pixels))
    lums = [relative_luminance(r, g, b) for (r, g, b, _a) in pixels]
    reds = [_saturated_red_metric(r, g, b) for (r, g, b, _a) in pixels]
    regions: list[tuple[float, float]] = [(sum(lums) / n, sum(reds) / n)]
    if w >= 2 and h >= 2:
        hw, hh = w // 2, h // 2
        for qy0, qy1 in ((0, hh), (hh, h)):
            for qx0, qx1 in ((0, hw), (hw, w)):
                ql = qr = 0.0
                qn = 0
                for yy in range(qy0, qy1):
                    row = yy * w
                    for xx in range(qx0, qx1):
                        idx = row + xx
                        ql += lums[idx]
                        qr += reds[idx]
                        qn += 1
                if qn > 0:
                    regions.append((ql / qn, qr / qn))
    return regions


def _check_extended_flashing(
    transitions: list[int],
    total_frames: int,
    fps: float,
    *,
    extended_duration_s: float = 5.0,
    extended_min_hz: float = 2.0,
) -> tuple[bool, float, float, int | None]:
    # WHY(spec): ITU-R BT.1702-3 extended flashing: sustained >= 2 Hz flashing lasting >= 5.0 s fails.
    if len(transitions) < 4 or fps <= 0:
        return False, 0.0, 0.0, None
    max_gap_frames = 0.60 * fps
    best_dur = 0.0
    best_hz = 0.0
    worst_start: int | None = None
    hit = False
    hit_dur = 0.0
    hit_hz = 0.0
    hit_start: int | None = None

    runs: list[list[int]] = []
    cur_run: list[int] = [transitions[0]]
    for t in transitions[1:]:
        if t - cur_run[-1] > max_gap_frames:
            runs.append(cur_run)
            cur_run = [t]
        else:
            cur_run.append(t)
    runs.append(cur_run)

    for run in runs:
        rlen = len(run)
        if rlen < 4:
            continue
        for i in range(rlen - 3):
            for j in range(rlen - 1, i + 2, -1):
                span = run[j] - run[i]
                if span <= 0:
                    continue
                avg_step = span / float(j - i)
                hz = fps / (2.0 * avg_step)
                if hz < extended_min_hz - 1e-6:
                    continue
                eff_start = 0.0 if (i == 0 and run[0] <= avg_step + 1.0) else float(run[i])
                eff_end = (
                    float(total_frames)
                    if (j == rlen - 1 and (total_frames - run[j]) <= avg_step + 1.0)
                    else min(float(total_frames), float(run[j]) + avg_step)
                )
                dur_s = (eff_end - eff_start) / fps
                if dur_s > best_dur:
                    best_dur = dur_s
                    best_hz = hz
                    worst_start = run[i]
                if dur_s >= extended_duration_s - 1e-6 and dur_s > hit_dur:
                    hit = True
                    hit_dur = dur_s
                    hit_hz = hz
                    hit_start = run[i]
                break
    if hit:
        return True, round(hit_dur, 2), round(hit_hz, 2), hit_start
    return False, round(best_dur, 2), round(best_hz, 2), worst_start


def audit_pse_sequence(
    frames: list[tuple[float, float]],
    *,
    fps: float = 60.0,
    max_flashes_per_sec: int = 3,
    min_lum_delta: float = 0.10,
    min_red_delta: float = 20.0,
    extended_duration_s: float = 5.0,
    extended_min_hz: float = 2.0,
) -> dict[str, Any]:
    if len(frames) < 2 or fps <= 0:
        return {"valid": True, "errors": [], "metrics": {"frames": len(frames), "max_flashes_1s": 0}}

    lum_transitions: list[int] = []
    red_transitions: list[int] = []

    lum_dir = 0
    lum_anchor = frames[0][0]
    red_dir = 0
    red_anchor = frames[0][1]

    for idx in range(1, len(frames)):
        lum, red = frames[idx]
        d_lum = lum - lum_anchor
        if abs(d_lum) >= min_lum_delta and min(lum, lum_anchor) < 0.80:
            new_dir = 1 if d_lum > 0 else -1
            if new_dir != lum_dir:
                lum_transitions.append(idx)
                lum_dir = new_dir
            lum_anchor = lum
        elif (lum_dir == 1 and lum > lum_anchor) or (lum_dir == -1 and lum < lum_anchor):
            lum_anchor = lum

        d_red = red - red_anchor
        if abs(d_red) >= min_red_delta:
            new_rdir = 1 if d_red > 0 else -1
            if new_rdir != red_dir:
                red_transitions.append(idx)
                red_dir = new_rdir
            red_anchor = red
        elif (red_dir == 1 and red > red_anchor) or (red_dir == -1 and red < red_anchor):
            red_anchor = red

    win_frames = max(1, int(round(fps)))
    max_lum_flashes = 0
    worst_lum_frame: int | None = None
    for i, f_start in enumerate(lum_transitions):
        count = sum(1 for f in lum_transitions[i:] if f - f_start < win_frames)
        flashes = count // 2
        if flashes > max_lum_flashes:
            max_lum_flashes = flashes
            worst_lum_frame = f_start

    max_red_flashes = 0
    worst_red_frame: int | None = None
    for i, f_start in enumerate(red_transitions):
        count = sum(1 for f in red_transitions[i:] if f - f_start < win_frames)
        flashes = count // 2
        if flashes > max_red_flashes:
            max_red_flashes = flashes
            worst_red_frame = f_start

    ext_lum_hit, ext_lum_dur, ext_lum_hz, ext_lum_start = _check_extended_flashing(
        lum_transitions,
        len(frames),
        fps,
        extended_duration_s=extended_duration_s,
        extended_min_hz=extended_min_hz,
    )
    ext_red_hit, ext_red_dur, ext_red_hz, ext_red_start = _check_extended_flashing(
        red_transitions,
        len(frames),
        fps,
        extended_duration_s=extended_duration_s,
        extended_min_hz=extended_min_hz,
    )

    errors: list[str] = []
    if max_lum_flashes > max_flashes_per_sec:
        errors.append(
            f"PSE luminance flash violation: {max_lum_flashes} flashes/s (> {max_flashes_per_sec} Hz ITU-R BT.1702 limit) starting at frame {worst_lum_frame}"
        )
    if max_red_flashes > max_flashes_per_sec:
        errors.append(
            f"PSE saturated-red flash violation: {max_red_flashes} red flashes/s (> {max_flashes_per_sec} Hz limit) starting at frame {worst_red_frame}"
        )
    if ext_lum_hit:
        errors.append(
            f"PSE ITU-R BT.1702-3 extended flashing violation: sustained ~{ext_lum_hz} Hz luminance flashing for {ext_lum_dur} s (>= {extended_duration_s:g} s ceiling) starting at frame {ext_lum_start}"
        )
    if ext_red_hit:
        errors.append(
            f"PSE ITU-R BT.1702-3 extended red flashing violation: sustained ~{ext_red_hz} Hz saturated-red flashing for {ext_red_dur} s (>= {extended_duration_s:g} s ceiling) starting at frame {ext_red_start}"
        )

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "metrics": {
            "frames": len(frames),
            "fps": fps,
            "luminance_transitions": len(lum_transitions),
            "max_luminance_flashes_1s": max_lum_flashes,
            "red_transitions": len(red_transitions),
            "max_red_flashes_1s": max_red_flashes,
            "extended_luminance_violation": ext_lum_hit,
            "extended_luminance_duration_s": ext_lum_dur,
            "extended_luminance_hz": ext_lum_hz,
            "extended_red_violation": ext_red_hit,
            "extended_red_duration_s": ext_red_dur,
            "extended_red_hz": ext_red_hz,
        },
    }


def audit_pse_input(target: Path, *, fps: float = 60.0) -> dict[str, Any]:
    if target.is_dir():
        pngs = sorted(target.glob("*.png"))
        if not pngs:
            return {"valid": False, "errors": [f"{target}: no PNG frames found"], "metrics": {}}
        per_frame_regions = [_frame_regions_from_png(p) for p in pngs]
        num_regions = min(len(r) for r in per_frame_regions)
        region_names = ("full_frame", "quad_tl", "quad_tr", "quad_bl", "quad_br")
        all_errors: list[str] = []
        worst_lum = 0
        worst_red = 0
        for r_idx in range(num_regions):
            series = [fr[r_idx] for fr in per_frame_regions]
            rep = audit_pse_sequence(series, fps=fps)
            worst_lum = max(worst_lum, rep["metrics"].get("max_luminance_flashes_1s", 0))
            worst_red = max(worst_red, rep["metrics"].get("max_red_flashes_1s", 0))
            if not rep["valid"]:
                rname = region_names[r_idx] if r_idx < len(region_names) else f"region_{r_idx}"
                for e in rep["errors"]:
                    all_errors.append(f"[{rname}] {e}")
        return {
            "valid": len(all_errors) == 0,
            "errors": all_errors,
            "metrics": {
                "frames": len(pngs),
                "fps": fps,
                "regions_checked": num_regions,
                "max_luminance_flashes_1s": worst_lum,
                "max_red_flashes_1s": worst_red,
            },
        }
    doc = json.loads(target.read_text(encoding="utf-8"))
    seq_fps = float(doc.get("fps", fps)) if isinstance(doc, dict) else fps
    raw = doc.get("frames", []) if isinstance(doc, dict) else doc
    frames_parsed: list[tuple[float, float]] = []
    for item in raw:
        if isinstance(item, dict) and "r" in item:
            r, g, b = int(item["r"]), int(item["g"]), int(item["b"])
            frames_parsed.append((relative_luminance(r, g, b), _saturated_red_metric(r, g, b)))
        elif isinstance(item, dict):
            frames_parsed.append((float(item.get("luminance", 0.0)), float(item.get("red", 0.0))))
        else:
            frames_parsed.append((float(item), 0.0))
    return audit_pse_sequence(frames_parsed, fps=seq_fps)


def audit_vfx_budget(config_path: Path) -> dict[str, Any]:
    doc = json.loads(config_path.read_text(encoding="utf-8"))
    emitters = doc.get("emitters", [])
    if not isinstance(emitters, list) or not emitters:
        return {"valid": False, "errors": ["VFX budget config contains zero emitters"], "summary": {"emitters": 0, "total_max_particles": 0}}
    errors: list[str] = []
    total_particles = 0
    for em in emitters:
        name = str(em.get("name", "unnamed"))
        max_p = int(em.get("max_particles", 0))
        total_particles += max_p
        if max_p <= 0 or max_p > 5000:
            errors.append(f"emitter '{name}': max_particles={max_p} outside bounded [1, 5000]")
        if float(em.get("overdraw_avg", 0.0)) > 4.0:
            errors.append(f"emitter '{name}': quad overdraw {em['overdraw_avg']}x exceeds <= 4.0x budget")
        if float(em.get("near_plane_fade_m", 0.0)) < 0.5:
            errors.append(f"emitter '{name}': near_plane_fade_m < 0.5 m risks point-blank full-screen overdraw")
        if em.get("supports_reduced_flash") is not True:
            errors.append(f"emitter '{name}': missing XAG 115 reduced-flash toggle hook")
        if em.get("hitbox_visual_match_ratio") is not None:
            ratio = float(em["hitbox_visual_match_ratio"])
            if not (0.95 <= ratio <= 1.05):
                errors.append(f"emitter '{name}': hitbox_visual_match_ratio={ratio} deviates from 1:1 physics bounds")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "summary": {"emitters": len(emitters), "total_max_particles": total_particles},
    }


def _resolve_toolkit_root(toolkit_root: Path | None) -> Path:
    return (toolkit_root if toolkit_root is not None else DEFAULT_TOOLKIT_ROOT).resolve()


def _safe_toolkit_file(library_root: Path, rel_path: str) -> Path:
    norm = rel_path.replace("\\", "/").strip()
    if not norm or norm.startswith("/") or ":" in norm:
        raise ValueError(f"Unsafe relative toolkit path: {rel_path!r}")
    parts = norm.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"Path traversal rejected in toolkit path: {rel_path!r}")
    cur = library_root
    for part in parts:
        cur = cur / part
        if cur.is_symlink():
            raise ValueError(f"Symlink rejected in toolkit path: {rel_path!r}")
    resolved = cur.resolve()
    resolved.relative_to(library_root.resolve())
    if not resolved.is_file():
        raise FileNotFoundError(f"Missing toolkit shader file: {rel_path}")
    return resolved


def _load_toolkit_catalog(toolkit_root: Path) -> dict[str, Any]:
    cat_path = toolkit_root / "catalog.json"
    if cat_path.is_symlink() or not cat_path.is_file():
        raise FileNotFoundError(f"Missing glsl-shader-toolkit catalog: {cat_path}")
    doc = json.loads(cat_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or not isinstance(doc.get("entries"), list):
        raise ValueError("Invalid glsl-shader-toolkit catalog.json format")
    return doc


def _resolve_study_entry(entries: list[dict[str, Any]], ref: str) -> tuple[dict[str, Any] | None, str | None]:
    raw = ref.strip().replace("\\", "/")
    if not raw or raw.startswith("/") or ".." in raw.split("/") or ":" in raw:
        return None, f"Invalid study reference: {ref!r}"
    norm = raw
    if norm.startswith("library/"):
        norm = norm[len("library/"):]
    if norm.endswith(".glsl"):
        norm = norm[:-5]
    norm_low = norm.lower()

    for e in entries:
        eid = str(e["id"]).lower()
        epath_no_ext = str(e["path"])[:-5].lower()
        if norm_low in (eid, epath_no_ext):
            return e, None

    if "/" in norm_low:
        col_part, num_part = norm_low.split("/", 1)
        if num_part.isdigit():
            padded = f"{int(num_part):02d}_"
            cands = [
                e for e in entries
                if str(e["collection"]).lower() == col_part
                and Path(str(e["path"])).stem.lower().startswith(padded)
            ]
            if len(cands) == 1:
                return cands[0], None
            if len(cands) > 1:
                return None, f"Ambiguous reference {ref!r}; candidates: {[c['id'] for c in cands]}"

    stem_cands = [e for e in entries if Path(str(e["path"])).stem.lower() == norm_low]
    if len(stem_cands) == 1:
        return stem_cands[0], None
    if len(stem_cands) > 1:
        return None, f"Ambiguous stem {ref!r}; candidates: {[c['id'] for c in stem_cands]}"

    return None, f"Study {ref!r} not found in glsl-shader-toolkit catalog"


def _parse_defines(defines: list[str] | None) -> list[tuple[str, str]]:
    parsed: list[tuple[str, str]] = []
    for item in defines or []:
        if "\n" in item or "\r" in item or CONTROL_CHAR_RE.search(item):
            raise ValueError(f"Control or newline character not allowed in --define: {item!r}")
        if TROJAN_BIDI_RE.search(item):
            raise ValueError(f"Invisible/bidirectional Unicode character not allowed in --define: {item!r}")
        if "=" in item:
            k, v = item.split("=", 1)
        else:
            k, v = item, "1"
        k = k.strip()
        v = v.strip()
        if not DEFINE_NAME_RE.match(k):
            raise ValueError(f"Invalid GLSL macro identifier in --define: {k!r}")
        if v.endswith("\\"):
            raise ValueError(f"Trailing line-continuation backslash not allowed in --define value: {item!r}")
        if "/*" in re.sub(r"/\*.*?\*/", "", v):
            raise ValueError(f"Unclosed block comment not allowed in --define value: {item!r}")
        parsed.append((k, v))
    return parsed


def toolkit_search(
    query: str = "",
    *,
    collection: str | None = None,
    kind: str | None = None,
    limit: int = 25,
    toolkit_root: Path | None = None,
) -> dict[str, Any]:
    root = _resolve_toolkit_root(toolkit_root)
    try:
        catalog = _load_toolkit_catalog(root)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"valid": False, "errors": [str(exc)], "matches": []}

    entries: list[dict[str, Any]] = catalog["entries"]
    valid_collections = sorted(catalog.get("collections", {}).keys())
    valid_kinds = ("standalone", "module", "common", "operator", "example", "check")

    if collection and collection.lower() not in {c.lower() for c in valid_collections}:
        return {
            "valid": False,
            "errors": [f"Unknown collection {collection!r}; valid collections: {', '.join(valid_collections)}"],
            "matches": [],
        }
    if kind and kind.lower() not in valid_kinds:
        return {
            "valid": False,
            "errors": [f"Unknown kind {kind!r}; valid kinds: {', '.join(valid_kinds)}"],
            "matches": [],
        }

    tokens = [t for t in re.split(r"[\s/_-]+", query.strip().lower()) if t]
    scored: list[tuple[int, dict[str, Any]]] = []
    for e in entries:
        if collection and str(e["collection"]).lower() != collection.lower():
            continue
        if kind and str(e["kind"]).lower() != kind.lower():
            continue
        haystack = " ".join([
            str(e.get("id", "")),
            str(e.get("title", "")),
            str(e.get("collection", "")),
            str(e.get("path", "")),
            " ".join(e.get("uniforms", [])),
            " ".join(e.get("structs", [])),
            " ".join(e.get("functions", [])),
        ]).lower()
        if tokens and not all(tok in haystack for tok in tokens):
            continue
        score = 0
        id_low = str(e["id"]).lower()
        title_low = str(e["title"]).lower()
        for tok in tokens:
            if tok in id_low:
                score += 3
            if tok in title_low:
                score += 2
        scored.append((score, e))

    scored.sort(key=lambda pair: (-pair[0], str(pair[1]["id"])))
    cap = max(1, int(limit))
    matches = [
        {
            "id": e["id"],
            "title": e["title"],
            "collection": e["collection"],
            "kind": e["kind"],
            "path": f"library/{e['path']}",
            "lines": e["lines"],
            "uniforms": e.get("uniforms", []),
            "assembly_prepend": e.get("assembly_prepend", []),
            **({"assembly_append": e["assembly_append"]} if e.get("assembly_append") else {}),
            **({"default_example": e["default_example"]} if e.get("default_example") else {}),
            **({"pse_strobe_advisory_hz": e["pse_strobe_advisory_hz"]} if e.get("pse_strobe_advisory_hz") else {}),
        }
        for _, e in scored[:cap]
    ]
    return {
        "valid": True,
        "errors": [],
        "query": query,
        "total_matches": len(scored),
        "returned": len(matches),
        "matches": matches,
    }


def toolkit_assemble(
    study_ref: str,
    *,
    with_example: bool = False,
    check: str | None = None,
    render_pass: str = "camera",
    defines: list[str] | None = None,
    glslang_compat: bool = False,
    strip_version: bool = False,
    output: Path | None = None,
    compile_check: bool = False,
    toolkit_root: Path | None = None,
) -> dict[str, Any]:
    root = _resolve_toolkit_root(toolkit_root)
    library_root = root / "library"
    try:
        catalog = _load_toolkit_catalog(root)
        parsed_defines = _parse_defines(defines)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return {"valid": False, "errors": [str(exc)]}

    if render_pass not in ("camera", "caustic-vert", "caustic-frag"):
        return {"valid": False, "errors": [f"Invalid render_pass {render_pass!r}; expected camera|caustic-vert|caustic-frag"]}
    if check is not None and (with_example or render_pass != "camera"):
        return {"valid": False, "errors": ["--check cannot be combined with --with-example or non-camera --pass"]}
    if render_pass != "camera" and with_example:
        return {"valid": False, "errors": ["--pass caustic-vert/caustic-frag cannot be combined with --with-example"]}

    entries: list[dict[str, Any]] = catalog["entries"]
    entry, err = _resolve_study_entry(entries, study_ref)
    if err or entry is None:
        return {"valid": False, "errors": [err or f"Unknown study {study_ref!r}"]}

    col = str(entry["collection"])
    kind = str(entry["kind"])
    rel = str(entry["path"])
    stem = Path(rel).stem
    num_match = re.match(r"^(\d+)_", stem)
    study_num = int(num_match.group(1)) if num_match else None

    stage = "vert" if rel.endswith(".vert.glsl") else "frag"
    target_id = str(entry["id"])
    ordered_sources: list[str] = []
    rename_render_main = False

    def _resolve_experiment_study_from_defines() -> tuple[int | None, str | None, str | None]:
        defined = [v for k, v in parsed_defines if k == "STUDY"]
        if not defined:
            return None, None, (
                f"volumes/checks/experiments requires a study in {sorted(EXPERIMENT_CHECK_STUDIES)} "
                "(use 'toolkit-assemble volumes/<N> --check experiments' or '--define STUDY=<N>')"
            )
        raw_val = defined[-1]
        if not raw_val.isdigit() or int(raw_val) not in EXPERIMENT_CHECK_STUDIES:
            return None, None, (
                f"Invalid STUDY={raw_val!r} for volumes/checks/experiments; expected one of {sorted(EXPERIMENT_CHECK_STUDIES)}"
            )
        s_num = int(raw_val)
        padded = f"{s_num:02d}_"
        matches = [
            e for e in entries
            if e["collection"] == "volumes"
            and e["kind"] == "module"
            and Path(str(e["path"])).stem.startswith(padded)
        ]
        if len(matches) != 1:
            return None, None, f"Could not resolve volumes study {s_num} for experiments check"
        return s_num, str(matches[0]["path"]), None

    if check is not None:
        chk = check.strip().lower()
        if chk == "geometry":
            if col != "common" and rel not in ("sculpt/lib/23_profile_engrave.glsl", "sculpt/operators/cylinder_coating.glsl"):
                return {
                    "valid": False,
                    "errors": [
                        f"--check geometry tests common/wind + sculpt/23 + cylinder_coating (got unrelated target {entry['id']})"
                    ],
                }
            target_id = "common/checks/geometry"
            ordered_sources = [
                "common/wind.glsl",
                "sculpt/lib/23_profile_engrave.glsl",
                "sculpt/operators/cylinder_coating.glsl",
                "common/checks/geometry.glsl",
            ]
        elif chk in ("slab", "emission"):
            if col != "volumes":
                return {
                    "valid": False,
                    "errors": [f"--check {chk} requires a 'volumes' target (got {entry['id']})"],
                }
            target_id = f"volumes/checks/{chk}"
            ordered_sources = ["volumes/lib/00_common.glsl", f"volumes/checks/{chk}.glsl"]
        elif chk == "experiments":
            if rel == "volumes/checks/experiments.glsl":
                s_num, scene_rel, exp_err = _resolve_experiment_study_from_defines()
                if exp_err or scene_rel is None or s_num is None:
                    return {"valid": False, "errors": [exp_err or "Invalid experiments study"]}
                target_id = f"volumes/checks/experiments#STUDY={s_num}"
                ordered_sources = [
                    "volumes/lib/00_common.glsl",
                    "volumes/examples/experiment_common.glsl",
                    scene_rel,
                    "volumes/checks/experiments.glsl",
                ]
            elif col == "volumes" and study_num in EXPERIMENT_CHECK_STUDIES:
                if not any(k == "STUDY" for k, _ in parsed_defines):
                    parsed_defines.append(("STUDY", str(study_num)))
                ordered_sources = [
                    "volumes/lib/00_common.glsl",
                    "volumes/examples/experiment_common.glsl",
                    rel,
                    "volumes/checks/experiments.glsl",
                ]
            else:
                return {
                    "valid": False,
                    "errors": [
                        f"--check experiments requires a volumes study in {sorted(EXPERIMENT_CHECK_STUDIES)} (got {entry['id']})"
                    ],
                }
        elif chk in ("tumbler", "reflection"):
            if rel not in (
                "interfaces/lib/01_half_filled_tumbler.glsl",
                "interfaces/checks/tumbler.glsl",
                "interfaces/checks/reflection.glsl",
            ):
                return {
                    "valid": False,
                    "errors": [
                        f"--check {chk} specifically verifies interfaces/01_half_filled_tumbler (got {entry['id']})"
                    ],
                }
            target_id = f"interfaces/checks/{chk}"
            if chk == "tumbler":
                ordered_sources = [
                    "interfaces/lib/00_common.glsl",
                    "interfaces/lib/01_half_filled_tumbler.glsl",
                    "interfaces/examples/transport.glsl",
                    "interfaces/checks/tumbler.glsl",
                ]
            else:
                ordered_sources = [
                    "interfaces/lib/00_common.glsl",
                    "interfaces/lib/01_half_filled_tumbler.glsl",
                    "interfaces/examples/transport.glsl",
                    "interfaces/examples/render.glsl",
                    "interfaces/checks/reflection.glsl",
                ]
                rename_render_main = True
        else:
            return {
                "valid": False,
                "errors": [f"Unknown --check {check!r}; expected geometry|slab|emission|experiments|tumbler|reflection"],
            }
    elif render_pass == "caustic-frag":
        if col != "interfaces":
            return {"valid": False, "errors": ["--pass caustic-frag is only valid for the 'interfaces' collection"]}
        stage = "frag"
        ordered_sources = ["interfaces/examples/receiver.frag.glsl"]
    elif render_pass == "caustic-vert":
        if col != "interfaces" or kind != "module":
            return {"valid": False, "errors": ["--pass caustic-vert requires a numbered 'interfaces' scene module"]}
        stage = "vert"
        ordered_sources = [
            "interfaces/lib/00_common.glsl",
            rel,
            "interfaces/examples/transport.glsl",
            "interfaces/examples/receiver.vert.glsl",
        ]
    elif kind == "standalone":
        ordered_sources = [rel]
    elif rel == "interfaces/checks/reflection.glsl":
        ordered_sources = list(entry.get("assembly_prepend", [])) + [rel]
        rename_render_main = True
    elif rel == "volumes/checks/experiments.glsl":
        s_num, scene_rel, exp_err = _resolve_experiment_study_from_defines()
        if exp_err or scene_rel is None or s_num is None:
            return {"valid": False, "errors": [exp_err or "Invalid experiments study"]}
        target_id = f"volumes/checks/experiments#STUDY={s_num}"
        ordered_sources = [
            "volumes/lib/00_common.glsl",
            "volumes/examples/experiment_common.glsl",
            scene_rel,
            "volumes/checks/experiments.glsl",
        ]
    elif rel == "sculpt/examples/tool_studies.glsl":
        defined_ts = [v for k, v in parsed_defines if k == "TOOL_STUDY"]
        if not defined_ts:
            parsed_defines.append(("TOOL_STUDY", "21"))
        else:
            raw_ts = defined_ts[-1]
            if not raw_ts.isdigit() or not (21 <= int(raw_ts) <= 28):
                return {"valid": False, "errors": [f"Invalid TOOL_STUDY={raw_ts!r}; expected integer 21..28"]}
        tool_modules = [
            e["path"]
            for e in entries
            if e["collection"] == "sculpt"
            and e["kind"] == "module"
            and re.match(r"^2[1-8]_", Path(str(e["path"])).stem)
        ]
        ordered_sources = ["sculpt/lib/00_common.glsl", "sculpt/lib/16_damgroove.glsl"] + sorted(tool_modules) + [
            "sculpt/examples/tool_studies.glsl"
        ]
    elif col == "sculpt" and kind == "module" and with_example and study_num is not None and 21 <= study_num <= 28:
        if not any(k == "TOOL_STUDY" for k, _ in parsed_defines):
            parsed_defines.append(("TOOL_STUDY", str(study_num)))
        tool_modules = [
            e["path"]
            for e in entries
            if e["collection"] == "sculpt"
            and e["kind"] == "module"
            and re.match(r"^2[1-8]_", Path(str(e["path"])).stem)
        ]
        ordered_sources = ["sculpt/lib/00_common.glsl", "sculpt/lib/16_damgroove.glsl"] + sorted(tool_modules) + [
            "sculpt/examples/tool_studies.glsl"
        ]
    else:
        ordered_sources = list(entry.get("assembly_prepend", [])) + [rel] + list(entry.get("assembly_append", []))
        if with_example:
            default_ex = entry.get("default_example")
            if not default_ex:
                return {
                    "valid": False,
                    "errors": [f"Study {entry['id']!r} has no bundled example renderer (supply your own host main())"],
                }
            ordered_sources.append(str(default_ex))

    if glslang_compat and any(src.endswith("11_claystrips.glsl") for src in ordered_sources):
        if not any(k == "CLAY_STRIPS_LENGTH_FIELD" for k, _ in parsed_defines):
            parsed_defines.append(("CLAY_STRIPS_LENGTH_FIELD", "stripLength"))

    dedup_sources: list[str] = []
    for src_rel in ordered_sources:
        if src_rel not in dedup_sources:
            dedup_sources.append(src_rel)

    out_resolved: Path | None = None
    if output is not None:
        out_resolved = output.resolve()
        try:
            out_resolved.relative_to(root)
            return {
                "valid": False,
                "errors": [f"Refusing to overwrite inside vendored toolkit directory: {output}"],
            }
        except ValueError:
            pass
        if out_resolved.is_dir():
            return {
                "valid": False,
                "errors": [f"Output path is a directory, expected a file path: {output}"],
            }

    chunks: list[tuple[str, str]] = []
    try:
        for src_rel in dedup_sources:
            fpath = _safe_toolkit_file(library_root, src_rel)
            txt = fpath.read_text(encoding="utf-8")
            if rename_render_main and src_rel == "interfaces/examples/render.glsl":
                txt, n_sub = re.subn(r"\bvoid\s+main\s*\(\s*\)", "void cameraMain()", txt, count=1)
                if n_sub != 1:
                    return {"valid": False, "errors": ["Failed to rename void main() to cameraMain() in interfaces/examples/render.glsl"]}
            chunks.append((src_rel, txt))
    except (OSError, ValueError) as exc:
        return {"valid": False, "errors": [str(exc)]}

    define_lines = [f"#define {k} {v}".rstrip() for k, v in parsed_defines]

    if len(chunks) == 1 and kind == "standalone" and check is None:
        raw_src = chunks[0][1].lstrip("\ufeff")
        lines = raw_src.splitlines()
        if lines and lines[0].strip().startswith("#version"):
            ver_line = lines[0]
            rest = lines[1:]
            out_lines: list[str] = []
            if not strip_version:
                out_lines.append(ver_line)
            out_lines.extend(define_lines)
            out_lines.extend(rest)
            assembled = "\n".join(out_lines) + "\n"
        else:
            out_lines = ([] if strip_version else ["#version 300 es"]) + define_lines + lines
            assembled = "\n".join(out_lines) + "\n"
    else:
        header: list[str] = []
        if not strip_version:
            header.extend(["#version 300 es", "precision highp float;", "precision highp int;"])
        header.extend(define_lines)
        body_parts = ["\n".join(header)] if header else []
        for src_rel, txt in chunks:
            body_parts.append(f"// === glsl-shader-toolkit: {src_rel} ===\n{txt.lstrip(chr(0xfeff)).rstrip()}")
        assembled = "\n\n".join(body_parts) + "\n"

    audit_rep = audit_shader_text(assembled, name=f"{target_id}.glsl", mobile_tbdr=True)
    has_main = bool(re.search(r"\bvoid\s+main\s*\(", _strip_c_comments(assembled)))

    glslang_checked = False
    glslang_errors: list[str] = []
    if compile_check:
        exe = shutil.which("glslangValidator")
        if not exe:
            return {
                "valid": False,
                "errors": ["glslangValidator not found on PATH (--compile requested)"],
                "id": target_id,
                "stage": stage,
                "sources": dedup_sources,
                "output_path": None,
                "glslang_checked": False,
            }
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp_shader = Path(tmpdir) / f"assembled.{stage}"
                tmp_shader.write_text(assembled, encoding="utf-8", newline="\n")
                proc = subprocess.run(
                    [exe, "-S", stage, str(tmp_shader)],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=30,
                )
                glslang_checked = True
                if proc.returncode != 0:
                    msg = (proc.stdout + "\n" + proc.stderr).strip()
                    glslang_errors.append(msg or f"glslangValidator exited with code {proc.returncode}")
        except (OSError, subprocess.SubprocessError) as exc:
            glslang_errors.append(f"glslangValidator invocation failed: {exc}")

    output_written: str | None = None
    if output is not None and out_resolved is not None and not glslang_errors:
        try:
            out_resolved.parent.mkdir(parents=True, exist_ok=True)
            out_resolved.write_text(assembled, encoding="utf-8", newline="\n")
            output_written = str(output)
        except OSError as exc:
            return {
                "valid": False,
                "errors": [f"Failed to write assembled shader to {output}: {exc}"],
                "id": target_id,
                "stage": stage,
                "sources": dedup_sources,
                "output_path": None,
                "glslang_checked": glslang_checked,
            }

    return {
        "valid": len(glslang_errors) == 0,
        "errors": glslang_errors,
        "id": target_id,
        "title": entry["title"],
        "stage": stage,
        "has_main": has_main,
        "sources": dedup_sources,
        "defines": [f"{k}={v}" for k, v in parsed_defines],
        "lines": len(assembled.splitlines()),
        "output_path": output_written,
        "glslang_checked": glslang_checked,
        "audit": audit_rep,
        "source": assembled,
    }


def _strip_md_frontmatter_and_fences(text: str) -> str:
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    if norm.startswith("---\n"):
        fm_match = re.match(r"^---\n(?:.*?\n)?---(?:\n|$)", norm, flags=re.DOTALL)
        if fm_match:
            norm = norm[fm_match.end():]
    out: list[str] = []
    fence_char: str | None = None
    fence_len = 0
    fence_bq_depth = 0
    prev_blank = True
    in_indented_code = False
    in_list = False
    for line in norm.splitlines():
        if fence_char is not None:
            bq_m = MD_BLOCKQUOTE_PREFIX_RE.match(line)
            bq_depth = bq_m.group(1).count(">") if bq_m else 0
            if fence_bq_depth > 0 and bq_depth < fence_bq_depth:
                fence_char, fence_len, fence_bq_depth = None, 0, 0
            else:
                after_bq = line[bq_m.end():] if bq_m else line
                cm = MD_FENCE_CLOSE_RE.match(after_bq)
                if (
                    bq_depth == fence_bq_depth
                    and cm is not None
                    and cm.group(1)[0] == fence_char
                    and len(cm.group(1)) >= fence_len
                ):
                    fence_char, fence_len, fence_bq_depth = None, 0, 0
                    prev_blank = True
                    out.append("")
                    continue
                out.append("")
                continue

        if not line.strip():
            out.append("")
            prev_blank = True
            in_indented_code = False
            continue

        if not in_list and (prev_blank or in_indented_code) and line.startswith(("    ", "\t")):
            out.append("")
            in_indented_code = True
            prev_blank = False
            continue

        fm = MD_FENCE_OPEN_RE.match(line)
        if fm:
            bq_prefix, marker, rest = fm.group(1), fm.group(2), fm.group(3)
            if not (marker[0] == "`" and "`" in rest):
                fence_char, fence_len, fence_bq_depth = marker[0], len(marker), bq_prefix.count(">")
                in_indented_code = False
                prev_blank = False
                out.append("")
                continue

        if MD_LIST_ITEM_RE.match(line):
            in_list = True
        elif not line.startswith(("  ", "\t")):
            in_list = False
        in_indented_code = False
        prev_blank = False
        out.append(line)
    return "\n".join(out)


def _is_escaped(text: str, idx: int) -> bool:
    bs = 0
    j = idx - 1
    while j >= 0 and text[j] == "\\":
        bs += 1
        j -= 1
    return (bs % 2) == 1


def _find_closing_backticks(text: str, start: int, tick_len: int) -> int:
    n = len(text)
    k = start
    while k < n:
        if text[k] == "`":
            m = k
            while m < n and text[m] == "`":
                m += 1
            if m - k == tick_len:
                return k
            k = m
        else:
            k += 1
    return -1


def _mask_inline_code_spans(line: str) -> str:
    if "`" not in line:
        return line
    chars = list(line)
    n = len(line)
    unmatched_lens: set[int] = set()
    i = 0
    while i < n:
        if line[i] == "`" and not _is_escaped(line, i):
            j = i
            while j < n and line[j] == "`":
                j += 1
            tick_len = j - i
            if tick_len not in unmatched_lens:
                close_start = _find_closing_backticks(line, j, tick_len)
                if close_start != -1:
                    for pos in range(j, close_start):
                        chars[pos] = " "
                    i = close_start + tick_len
                    continue
                unmatched_lens.add(tick_len)
            i = j
            continue
        i += 1
    return "".join(chars)


def _unescape_md_dest(dest: str) -> str:
    if "\\" not in dest:
        return dest
    out: list[str] = []
    i = 0
    n = len(dest)
    while i < n:
        if dest[i] == "\\" and i + 1 < n:
            nxt = dest[i + 1]
            if nxt in ("(", ")", "<", ">"):
                out.append(nxt)
                i += 2
                continue
            if nxt == "\\":
                out.append("\\\\")
                i += 2
                continue
        out.append(dest[i])
        i += 1
    return "".join(out)


def _parse_md_link_dest(raw: str) -> str:
    s = raw.strip()
    if not s:
        return ""
    if s.startswith("<"):
        i = 1
        while i < len(s):
            if s[i] == ">" and not _is_escaped(s, i):
                return _unescape_md_dest(s[1:i].strip())
            i += 1
        return _unescape_md_dest(s[1:].strip())
    stripped = re.sub(
        r"""\s+(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\((?:\\.|[^)\\])*\))\s*$""",
        "",
        s,
    ).strip()
    return _unescape_md_dest(stripped)


def _parse_ref_def_dest(raw_rest: str) -> str | None:
    s = raw_rest.strip()
    if not s:
        return None
    if s.startswith("<"):
        i = 1
        while i < len(s):
            if s[i] == ">" and not _is_escaped(s, i):
                tail = s[i + 1 :].strip()
                if not tail or re.fullmatch(
                    r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\((?:\\.|[^)\\])*\))""",
                    tail,
                ):
                    return _unescape_md_dest(s[1:i].strip())
                return None
            i += 1
        return None
    parsed = _parse_md_link_dest(s)
    if parsed and not any(c.isspace() for c in parsed):
        return parsed
    return None


def _matched_close_bracket_indices(text: str) -> set[int]:
    matched: set[int] = set()
    open_depth = 0
    for idx, ch in enumerate(text):
        if ch == "[" and not _is_escaped(text, idx):
            open_depth += 1
        elif ch == "]" and not _is_escaped(text, idx) and open_depth > 0:
            open_depth -= 1
            matched.add(idx)
    return matched


def _scan_inline_link_dest(text: str, open_paren_idx: int) -> tuple[str | None, int]:
    n = len(text)
    i = open_paren_idx + 1
    while i < n and text[i] in (" ", "\t", "\n"):
        i += 1
    if i < n and text[i] == "<":
        i += 1
        while i < n and text[i] != "\n" and not (text[i] == ">" and not _is_escaped(text, i)):
            i += 1
        if i >= n or text[i] != ">":
            return None, open_paren_idx + 1
        i += 1
    depth = 1
    quote: str | None = None
    while i < n and depth > 0:
        ch = text[i]
        if quote is not None:
            if ch == quote and not _is_escaped(text, i):
                quote = None
        else:
            if (
                ch in ('"', "'")
                and i > open_paren_idx + 1
                and text[i - 1] in (" ", "\t", "\n")
                and not _is_escaped(text, i)
            ):
                quote = ch
            elif ch == "(" and not _is_escaped(text, i):
                depth += 1
                if depth > 33:
                    return None, open_paren_idx + 1
            elif ch == ")" and not _is_escaped(text, i):
                depth -= 1
                if depth == 0:
                    return text[open_paren_idx + 1 : i], i + 1
        i += 1
    return None, open_paren_idx + 1


def _strip_html_comments_preserving_code(text: str) -> str:
    if "<!--" not in text:
        return text
    out: list[str] = []
    n = len(text)
    unmatched_lens: set[int] = set()
    i = 0
    while i < n:
        if text[i] == "`" and not _is_escaped(text, i):
            j = i
            while j < n and text[j] == "`":
                j += 1
            tick_len = j - i
            if tick_len not in unmatched_lens:
                close_start = _find_closing_backticks(text, j, tick_len)
                if close_start != -1:
                    close_end = close_start + tick_len
                    out.append(text[i:close_end])
                    i = close_end
                    continue
                unmatched_lens.add(tick_len)
            out.append(text[i:j])
            i = j
            continue
        if text.startswith("<!--", i):
            end = text.find("-->", i + 4)
            if end != -1:
                out.append("\n" * text[i : end + 3].count("\n"))
                i = end + 3
                continue
        out.append(text[i])
        i += 1
    return "".join(out)


def _extract_markdown_link_targets(non_fenced_text: str) -> list[str]:
    targets: list[str] = []
    body_lines: list[str] = []
    lines = non_fenced_text.splitlines()
    idx = 0
    num_lines = len(lines)
    while idx < num_lines:
        line = lines[idx]
        ref_m = MD_REF_DEF_HEAD_RE.match(line)
        if ref_m:
            bq_depth = ref_m.group(1).count(">")
            rest = ref_m.group(2).strip()
            if rest:
                parsed_ref = _parse_ref_def_dest(rest)
                if parsed_ref is not None:
                    targets.append(parsed_ref)
                    body_lines.append("")
                    idx += 1
                    continue
            elif idx + 1 < num_lines:
                nxt_line = lines[idx + 1]
                nxt_bq = MD_BLOCKQUOTE_PREFIX_RE.match(nxt_line)
                nxt_depth = nxt_bq.group(1).count(">") if nxt_bq else 0
                if nxt_depth == bq_depth:
                    nxt_rest = nxt_line[nxt_bq.end():].strip() if nxt_bq else nxt_line.strip()
                    if nxt_rest and not MD_REF_DEF_HEAD_RE.match(nxt_line):
                        parsed_ref = _parse_ref_def_dest(nxt_rest)
                        if parsed_ref is not None:
                            targets.append(parsed_ref)
                            body_lines.extend(["", ""])
                            idx += 2
                            continue
        body_lines.append(line)
        idx += 1

    for para in re.split(r"\n[ \t]*\n", "\n".join(body_lines)):
        if "](" not in para and "<" not in para:
            continue
        masked = _mask_inline_code_spans(para)
        if "](" in masked:
            matched_close = _matched_close_bracket_indices(masked)
            last_close_paren = masked.rfind(")")
            n = len(masked)
            i = 0
            while i < n - 1 and i + 1 < last_close_paren:
                if i in matched_close and masked[i + 1] == "(":
                    raw_dest, next_i = _scan_inline_link_dest(masked, i + 1)
                    if raw_dest is not None:
                        targets.append(_parse_md_link_dest(raw_dest))
                        i = next_i
                        continue
                i += 1
        if "<" in masked:
            for tm in MD_HTML_TAG_RE.finditer(masked):
                tag = tm.group(1).lower()
                attrs = tm.group(2)
                if tag in MD_HTML_LINK_TAGS and attrs:
                    clean_attrs = re.sub(r"\s+/\s*$", "", attrs)
                    for am in MD_HTML_LINK_ATTR_RE.finditer(clean_attrs):
                        val = (
                            am.group(1)
                            if am.group(1) is not None
                            else (am.group(2) if am.group(2) is not None else (am.group(3) or ""))
                        )
                        targets.append(html.unescape(val.strip()))
            if ":" in masked:
                for alm in MD_AUTOLINK_RE.finditer(masked):
                    targets.append(html.unescape(alm.group(1).strip()))
    return targets


def _strip_emphasis_outside_code(text: str) -> str:
    parts: list[tuple[bool, str]] = []
    n = len(text)
    unmatched_lens: set[int] = set()
    i = 0
    buf: list[str] = []
    while i < n:
        if text[i] == "`" and not _is_escaped(text, i):
            j = i
            while j < n and text[j] == "`":
                j += 1
            tick_len = j - i
            if tick_len not in unmatched_lens:
                close_start = _find_closing_backticks(text, j, tick_len)
                if close_start != -1:
                    if buf:
                        parts.append((False, "".join(buf)))
                        buf.clear()
                    parts.append((True, text[j:close_start]))
                    i = close_start + tick_len
                    continue
                unmatched_lens.add(tick_len)
            buf.append(text[i:j])
            i = j
            continue
        buf.append(text[i])
        i += 1
    if buf:
        parts.append((False, "".join(buf)))

    nonce = 0
    while f"XCS{nonce}X" in text:
        nonce += 1
    prefix = f"XCS{nonce}X"
    code_chunks: list[str] = []
    joined: list[str] = []
    for is_code, chunk in parts:
        if is_code:
            joined.append(f"{prefix}{len(code_chunks)}X")
            code_chunks.append(chunk)
        else:
            joined.append(chunk)
    s = "".join(joined)
    s = re.sub(r"(?<!\w)(?<!\\)__(.+?)(?<!\\)__(?!\w)", r"\1", s)
    s = re.sub(r"(?<!\w)(?<!\\)_(.+?)(?<!\\)_(?!\w)", r"\1", s)
    if code_chunks:
        s = re.sub(rf"{prefix}(\d+)X", lambda m: code_chunks[int(m.group(1))], s)
    return s


def _slugify_gfm_heading(heading: str) -> str:
    s = re.sub(r"!\[([^\]\n]*)\]\([^)\n]+\)", r"\1", heading)
    s = re.sub(r"\[([^\]\n]+)\]\([^)\n]+\)", r"\1", s)
    s = re.sub(r"!\[([^\]\n]*)\]\[[^\]\n]*\]", r"\1", s)
    s = re.sub(r"\[([^\]\n]+)\]\[[^\]\n]*\]", r"\1", s)
    s = _strip_emphasis_outside_code(s)
    s = re.sub(r"</?[A-Za-z][^>]*>", "", s)
    s = html.unescape(s)
    s = re.sub(r"""\\([!"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~])""", r"\1", s)
    s = unicodedata.normalize("NFC", s).strip().lower()
    kept = [
        ch
        for ch in s
        if ch.isalnum() or unicodedata.category(ch) in ("Mn", "Mc") or ch in ("_", "-", " ")
    ]
    return "".join(kept).replace(" ", "-")


def _extract_markdown_anchors(non_fenced_text: str) -> set[str]:
    lines = non_fenced_text.splitlines()
    used: set[str] = set()
    anchors: set[str] = set()

    def _register(heading_text: str) -> None:
        base = _slugify_gfm_heading(heading_text)
        if not base:
            return
        cand = base
        dup_idx = 1
        while cand in used:
            cand = f"{base}-{dup_idx}"
            dup_idx += 1
        used.add(cand)
        anchors.add(cand)

    in_table = False
    for idx, line in enumerate(lines):
        atx = MD_ATX_HEADING_RE.match(line)
        if atx:
            _register(atx.group(1))
            in_table = False
            continue

        if idx > 0 and MD_SETEXT_UNDERLINE_RE.match(line):
            prev = lines[idx - 1]
            prev_is_multiline_ref = (
                idx >= 2
                and bool(MD_REF_DEF_HEAD_RE.match(lines[idx - 2]))
                and not MD_REF_DEF_HEAD_RE.match(lines[idx - 2]).group(2).strip()
            )
            if (
                prev.strip()
                and not in_table
                and not prev.startswith(("    ", "\t"))
                and not prev.lstrip().startswith(("#", "-", "*", "+", ">", "|", "<"))
                and not MD_LIST_ITEM_RE.match(prev)
                and not MD_THEMATIC_BREAK_RE.match(prev)
                and not MD_SETEXT_UNDERLINE_RE.match(prev)
                and not MD_REF_DEF_HEAD_RE.match(prev)
                and not prev_is_multiline_ref
            ):
                _register(prev)

        if not line.strip():
            in_table = False
        elif MD_TABLE_SEP_RE.match(line) and idx > 0 and "|" in lines[idx - 1]:
            in_table = True
        elif in_table and "|" not in line:
            in_table = False

    for para in re.split(r"\n[ \t]*\n", non_fenced_text):
        if "<" not in para:
            continue
        masked = _mask_inline_code_spans(para)
        for tm in MD_HTML_TAG_RE.finditer(masked):
            attrs = tm.group(2)
            if not attrs:
                continue
            clean_attrs = re.sub(r"\s+/\s*$", "", attrs)
            for am in MD_HTML_ANCHOR_ATTR_RE.finditer(clean_attrs):
                raw_val = am.group(1) or am.group(2) or am.group(3) or ""
                val = unicodedata.normalize("NFC", html.unescape(raw_val.strip())).lower()
                if val:
                    anchors.add(val)
    return anchors


def _resolve_toolkit_md_target(
    root: Path,
    md_path: Path,
    raw_path: str,
    dir_cache: dict[Path, set[str]],
) -> tuple[Path | None, str | None]:
    resolved_root = root.resolve()
    if "\\" in raw_path:
        return None, f"non-portable backslash in relative markdown link '{raw_path}'"
    if raw_path.startswith("/"):
        return None, f"absolute or drive-qualified markdown link prohibited: '{raw_path}'"
    if "//" in raw_path:
        return None, f"malformed empty path segment in relative markdown link '{raw_path}'"

    has_trailing_slash = raw_path.endswith("/")
    trimmed = raw_path[:-1] if has_trailing_slash else raw_path
    raw_segments = trimmed.split("/") if trimmed else []
    cur = md_path.parent
    for raw_seg in raw_segments:
        seg = unquote(raw_seg)
        if "\\" in seg:
            return None, f"non-portable backslash in relative markdown link '{raw_path}'"
        if "/" in seg:
            return None, f"percent-encoded path separator prohibited in relative markdown link '{raw_path}'"
        if "\x00" in seg or ":" in seg:
            return None, f"absolute or drive-qualified markdown link prohibited: '{raw_path}'"
        if seg != raw_seg and seg in (".", ".."):
            return None, f"percent-encoded dot traversal segment prohibited in relative markdown link '{raw_path}'"
        if not cur.is_dir():
            return None, f"cannot traverse non-directory segment in relative markdown link '{raw_path}'"
        if seg == ".":
            continue
        if seg == "..":
            nxt = cur.parent
            try:
                nxt.relative_to(resolved_root)
            except ValueError:
                return None, f"relative markdown link escapes toolkit root: '{raw_path}'"
            if nxt.is_symlink():
                return None, f"relative markdown link traverses symlink: '{raw_path}'"
            cur = nxt
            continue
        if cur not in dir_cache:
            try:
                dir_cache[cur] = {entry.name for entry in cur.iterdir()} if cur.is_dir() else set()
            except OSError:
                dir_cache[cur] = set()
        if seg not in dir_cache[cur]:
            return None, f"broken relative markdown link target '{raw_path}'"
        nxt = cur / seg
        if nxt.is_symlink():
            return None, f"relative markdown link targets symlink: '{raw_path}'"
        cur = nxt

    resolved = cur.resolve()
    try:
        resolved.relative_to(resolved_root)
    except ValueError:
        return None, f"relative markdown link escapes toolkit root: '{raw_path}'"
    if not resolved.exists():
        return None, f"broken relative markdown link target '{raw_path}'"
    if has_trailing_slash and not resolved.is_dir():
        return None, f"trailing slash on non-directory markdown link '{raw_path}'"
    return resolved, None


def _audit_toolkit_markdown_links(root: Path, md_texts: dict[str, str]) -> tuple[list[str], int]:
    resolved_root = root.resolve()
    errors: list[str] = []
    rel_links_checked = 0
    non_fenced_by_path: dict[Path, str] = {}
    for rel_md, raw_text in md_texts.items():
        cleaned = _strip_html_comments_preserving_code(_strip_md_frontmatter_and_fences(raw_text))
        non_fenced_by_path[(resolved_root / rel_md).resolve()] = cleaned

    anchors_cache: dict[Path, set[str]] = {}
    dir_cache: dict[Path, set[str]] = {}
    line_count_cache: dict[Path, int] = {}

    def _anchors_for(target: Path) -> set[str]:
        if target not in anchors_cache:
            nf = non_fenced_by_path.get(target)
            if nf is None:
                try:
                    nf = _strip_html_comments_preserving_code(
                        _strip_md_frontmatter_and_fences(target.read_text(encoding="utf-8"))
                    )
                except (OSError, UnicodeDecodeError):
                    nf = ""
            anchors_cache[target] = _extract_markdown_anchors(nf)
        return anchors_cache[target]

    def _line_count_for(target: Path) -> int:
        if target not in line_count_cache:
            try:
                line_count_cache[target] = len(target.read_text(encoding="utf-8").splitlines())
            except (OSError, UnicodeDecodeError):
                line_count_cache[target] = 0
        return line_count_cache[target]

    def _record_error(rel_md: str, reported: set[str], key: str, msg: str) -> None:
        if key not in reported:
            reported.add(key)
            errors.append(f"{rel_md}: {msg}")

    for rel_md in sorted(md_texts.keys()):
        md_path = (resolved_root / rel_md).resolve()
        non_fenced = non_fenced_by_path[md_path]
        reported: set[str] = set()

        for raw_dest in _extract_markdown_link_targets(non_fenced):
            dest = raw_dest.strip()
            if not dest:
                _record_error(rel_md, reported, "<empty>", "empty markdown link target")
                continue
            dest_low = dest.lower()
            if dest_low.startswith(MD_EXTERNAL_SCHEMES):
                continue
            if MD_URI_SCHEME_RE.match(dest):
                _record_error(rel_md, reported, dest, f"disallowed URI scheme in markdown link '{dest}'")
                continue

            rel_links_checked += 1
            has_hash = "#" in dest
            path_and_query, raw_frag = dest.split("#", 1) if has_hash else (dest, "")
            has_query = "?" in path_and_query
            raw_path = path_and_query.split("?", 1)[0]
            frag = unicodedata.normalize("NFC", unquote(raw_frag))

            if not raw_path:
                if not has_hash or has_query:
                    _record_error(rel_md, reported, dest, f"missing file path in relative markdown link '{dest}'")
                    continue
                target = md_path
            else:
                target, path_err = _resolve_toolkit_md_target(resolved_root, md_path, raw_path, dir_cache)
                if path_err or target is None:
                    _record_error(rel_md, reported, dest, f"{path_err} (link '{dest}')")
                    continue

            if has_hash:
                if not frag:
                    _record_error(rel_md, reported, dest, f"empty anchor fragment in markdown link '{dest}'")
                elif target.is_dir():
                    _record_error(rel_md, reported, dest, f"anchor fragment '#{frag}' cannot target directory '{dest}'")
                elif target.suffix.lower() == ".md":
                    if frag.lower() not in _anchors_for(target):
                        _record_error(rel_md, reported, dest, f"broken markdown anchor '#{frag}' in link '{dest}'")
                else:
                    lm = MD_LINE_ANCHOR_RE.match(frag)
                    if not lm:
                        _record_error(
                            rel_md,
                            reported,
                            dest,
                            f"unsupported anchor fragment '#{frag}' on non-markdown target '{dest}'",
                        )
                    else:
                        start_line = int(lm.group(1))
                        end_line = int(lm.group(2)) if lm.group(2) is not None else start_line
                        total_lines = _line_count_for(target)
                        if start_line < 1 or end_line < start_line or end_line > total_lines:
                            _record_error(
                                rel_md,
                                reported,
                                dest,
                                f"out-of-range line anchor '#{frag}' (file has {total_lines} lines) in link '{dest}'",
                            )

    return errors, rel_links_checked


def toolkit_audit(*, toolkit_root: Path | None = None) -> dict[str, Any]:
    root = _resolve_toolkit_root(toolkit_root)
    errors: list[str] = []
    advisories: list[dict[str, Any]] = []

    required_root_files = ("SKILL.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "credit.md", "catalog.json", "references/prompt.md")
    for req in required_root_files:
        p = root / req
        if p.is_symlink() or not p.is_file():
            errors.append(f"Missing required toolkit file: {req}")

    library_root = root / "library"
    if library_root.is_symlink() or not library_root.is_dir():
        errors.append("Missing required toolkit directory: library/")
        return {"valid": False, "errors": errors, "pse_porting_advisories": [], "summary": {}}

    total_files = 0
    glsl_on_disk: set[str] = set()
    md_texts: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dpath = Path(dirpath)
        for dn in list(dirnames):
            cand_dir = dpath / dn
            if cand_dir.is_symlink():
                errors.append(f"Symlink directory prohibited in toolkit: {cand_dir.relative_to(root).as_posix()}")
                dirnames.remove(dn)
        for fn in sorted(filenames):
            fpath = dpath / fn
            rel = fpath.relative_to(root).as_posix()
            total_files += 1
            if fpath.is_symlink():
                errors.append(f"Symlink file prohibited in toolkit: {rel}")
                continue
            ext = fpath.suffix.lower()
            if ext not in TOOLKIT_ALLOWED_EXTS and not (fpath.parent == root and fn in TOOLKIT_ALLOWED_EXTENSIONLESS):
                errors.append(f"Disallowed file type in toolkit: {rel}")
                continue
            if ext == ".glsl" and not rel.startswith("library/"):
                errors.append(f"Unindexed GLSL file outside library/ prohibited in toolkit: {rel}")
                continue
            raw = fpath.read_bytes()
            if b"\x00" in raw:
                errors.append(f"Binary null byte detected in text file: {rel}")
                continue
            if raw.startswith(b"\xef\xbb\xbf"):
                errors.append(f"UTF-8 BOM prohibited in toolkit text file (breaks GLSL #version line 1): {rel}")
                continue
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                errors.append(f"Invalid UTF-8 encoding in toolkit file: {rel}")
                continue
            if TROJAN_BIDI_RE.search(text):
                errors.append(f"Suspicious invisible/bidirectional Unicode (Trojan Source) in toolkit file: {rel}")
            if CONTROL_CHAR_RE.search(text):
                errors.append(f"Disallowed control character detected in toolkit file: {rel}")
            if ext == ".glsl":
                glsl_on_disk.add(rel[len("library/"):])
            elif ext == ".md":
                md_texts[rel] = text

    catalog_entries: list[dict[str, Any]] = []
    catalog_by_path: dict[str, dict[str, Any]] = {}
    if (root / "catalog.json").is_file() and not (root / "catalog.json").is_symlink():
        try:
            catalog = _load_toolkit_catalog(root)
            catalog_entries = catalog["entries"]
            for e in catalog_entries:
                ep = str(e.get("path", ""))
                if ep in catalog_by_path:
                    errors.append(f"Duplicate catalog entry path: {ep}")
                catalog_by_path[ep] = e
                for dep in list(e.get("assembly_prepend", [])) + list(e.get("assembly_append", [])):
                    try:
                        _safe_toolkit_file(library_root, str(dep))
                    except (OSError, ValueError) as exc:
                        errors.append(f"Broken assembly dependency in {e.get('id')}: {exc}")
                if e.get("default_example"):
                    try:
                        _safe_toolkit_file(library_root, str(e["default_example"]))
                    except (OSError, ValueError) as exc:
                        errors.append(f"Broken default_example in {e.get('id')}: {exc}")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            errors.append(f"Failed to parse catalog.json: {exc}")

    indexed_paths = set(catalog_by_path.keys())
    for missing_in_cat in sorted(glsl_on_disk - indexed_paths):
        errors.append(f"Unindexed GLSL file missing from catalog.json: library/{missing_in_cat}")
    for missing_on_disk in sorted(indexed_paths - glsl_on_disk):
        errors.append(f"Stale catalog.json entry missing on disk: library/{missing_on_disk}")

    warn_files = 0
    for rel_glsl in sorted(glsl_on_disk):
        gf = library_root / rel_glsl
        rep = audit_shader(gf, mobile_tbdr=True)
        if rep["warnings"]:
            warn_files += 1
        entry = catalog_by_path.get(rel_glsl, {})
        raw_cat_pse = entry.get("pse_strobe_advisory_hz")
        cataloged_hz: list[float] = []
        if raw_cat_pse is not None:
            if not isinstance(raw_cat_pse, list) or not all(isinstance(v, (int, float)) for v in raw_cat_pse):
                errors.append(f"library/{rel_glsl}: invalid pse_strobe_advisory_hz list in catalog.json")
            else:
                cataloged_hz = sorted(float(v) for v in raw_cat_pse)

        detected_hz = sorted({round(float(v), 2) for v in rep["metrics"].get("strobe_hz", [])})
        unique_cat_hz = sorted({round(float(v), 2) for v in cataloged_hz})
        strobe_matches_catalog = (
            len(detected_hz) > 0
            and len(detected_hz) == len(unique_cat_hz)
            and all(abs(d - c) <= 0.15 for d, c in zip(detected_hz, unique_cat_hz))
        )
        if cataloged_hz and not detected_hz:
            errors.append(
                f"library/{rel_glsl}: stale pse_strobe_advisory_hz {cataloged_hz} in catalog.json (no >3.0 Hz strobe detected)"
            )

        for err in rep["errors"]:
            if "unclamped time strobe" in err and strobe_matches_catalog:
                advisories.append({
                    "id": entry.get("id", rel_glsl),
                    "path": f"library/{rel_glsl}",
                    "advisory": err,
                    "required_on_port": "Gate flash amplitude/frequency with reduced_flash / u_vfx_flash_scale and verify <= 3 Hz via audit-pse",
                })
            else:
                errors.append(f"library/{rel_glsl}: {err}")

    md_link_errors, rel_links_checked = _audit_toolkit_markdown_links(root, md_texts)
    errors.extend(md_link_errors)

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "pse_porting_advisories": advisories,
        "summary": {
            "toolkit_root": str(root),
            "total_files_audited": total_files,
            "glsl_files_audited": len(glsl_on_disk),
            "catalog_entries": len(catalog_entries),
            "markdown_files_audited": len(md_texts),
            "markdown_relative_links_checked": rel_links_checked,
            "shader_warning_files": warn_files,
            "pse_porting_advisory_hits": len(advisories),
        },
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="shader_vfx_pipeline.py", description="Shader linter, GLSL toolkit CLI, PSE analyzer & VFX budget CLI.")
    sub = p.add_subparsers(dest="command", required=True)

    sh = sub.add_parser("audit-shader", help="Lint .gdshader / .glsl / .hlsl / .wgsl for TBDR, license, strobe & GLSL ES 3.00 hazards.")
    sh.add_argument("shader_path", type=Path)
    sh.add_argument("--desktop-only", action="store_true")

    ps = sub.add_parser("audit-pse", help="Audit PNG directory or JSON trace against ITU-R BT.1702-3 <= 3 Hz PSE.")
    ps.add_argument("target", type=Path)
    ps.add_argument("--fps", type=float, default=60.0)

    vb = sub.add_parser("audit-vfx-budget", help="Audit VFX emitter budget & XAG 115 config JSON.")
    vb.add_argument("config_path", type=Path)

    ts = sub.add_parser("toolkit-search", help="Search the vendored glsl-shader-toolkit catalog (454 procedural GLSL studies).")
    ts.add_argument("query", nargs="*", default=[])
    ts.add_argument("--collection", default=None)
    ts.add_argument("--kind", default=None)
    ts.add_argument("--limit", type=int, default=25)
    ts.add_argument("--toolkit-root", type=Path, default=None)

    ta = sub.add_parser("toolkit-assemble", help="Assemble a modular or standalone GLSL study with dependencies, renderer, or GPU check.")
    ta.add_argument("study_ref")
    ta.add_argument("--with-example", action="store_true")
    ta.add_argument("--check", default=None, choices=("geometry", "slab", "emission", "experiments", "tumbler", "reflection"))
    ta.add_argument("--pass", dest="render_pass", default="camera", choices=("camera", "caustic-vert", "caustic-frag"))
    ta.add_argument("--define", action="append", default=[])
    ta.add_argument("--glslang-compat", action="store_true")
    ta.add_argument("--strip-version", action="store_true")
    ta.add_argument("--output", type=Path, default=None)
    ta.add_argument("--compile", dest="compile_check", action="store_true")
    ta.add_argument("--print-source", action="store_true")
    ta.add_argument("--toolkit-root", type=Path, default=None)

    tu = sub.add_parser("toolkit-audit", help="Run full security, symlink/Trojan-Source, license, markdown link/anchor, and catalog-parity audit on glsl-shader-toolkit.")
    tu.add_argument("--toolkit-root", type=Path, default=None)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "audit-shader":
        res = audit_shader(args.shader_path, mobile_tbdr=not args.desktop_only)
    elif args.command == "audit-pse":
        res = audit_pse_input(args.target, fps=args.fps)
    elif args.command == "audit-vfx-budget":
        res = audit_vfx_budget(args.config_path)
    elif args.command == "toolkit-search":
        res = toolkit_search(
            " ".join(args.query),
            collection=args.collection,
            kind=args.kind,
            limit=args.limit,
            toolkit_root=args.toolkit_root,
        )
    elif args.command == "toolkit-assemble":
        res = toolkit_assemble(
            args.study_ref,
            with_example=args.with_example,
            check=args.check,
            render_pass=args.render_pass,
            defines=args.define,
            glslang_compat=args.glslang_compat,
            strip_version=args.strip_version,
            output=args.output,
            compile_check=args.compile_check,
            toolkit_root=args.toolkit_root,
        )
        if args.print_source and res.get("valid"):
            sys.stdout.write(str(res["source"]))
            return 0
        res_out = {k: v for k, v in res.items() if k != "source"}
        print(json.dumps(res_out, indent=2))
        return 0 if res["valid"] else 1
    elif args.command == "toolkit-audit":
        res = toolkit_audit(toolkit_root=args.toolkit_root)
    else:
        return 2
    print(json.dumps(res, indent=2))
    return 0 if res["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
