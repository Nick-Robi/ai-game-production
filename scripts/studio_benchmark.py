#!/usr/bin/env python3

from __future__ import annotations

import argparse
import contextlib
from dataclasses import asdict, dataclass, field
import hashlib
import importlib.util
import inspect
import io
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time
import traceback
from typing import Any, Callable
import wave
import zlib

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.option1_3d_guards import load_all_mcp_servers
from scripts.rig_pipeline import ARKIT_52_BLENDSHAPES, IDENTITY_MATRIX

SCHEMA_VERSION = "1.0.0"
BENCHMARK_VERSION = "1.2.1"

GLB_MAGIC = 0x46546C67
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942

LEAK_SCAN_EXCLUDED_RELPATHS = frozenset({
    "scripts/telemetry_pipeline.py",
    "scripts/test_telemetry_pipeline.py",
    "scripts/studio_benchmark.py",
    "scripts/test_studio_benchmark.py",
    ".agents/skills/telemetry-analyst/resources/cloudflare_worker.mjs",
})

_MODULE_CACHE: dict[tuple[str, int, int], Any] = {}


@dataclass
class ProbeResult:
    id: str
    name: str
    dimension: str
    score: float
    max_score: float
    status: str
    details: str
    evidence: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.status == "pass"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["score"] = round(self.score, 2)
        d["max_score"] = round(self.max_score, 2)
        d["passed"] = self.passed
        return d


@dataclass
class DimensionResult:
    id: str
    name: str
    max_score: float
    probes: list[ProbeResult] = field(default_factory=list)

    @property
    def score(self) -> float:
        return round(min(self.max_score, sum(p.score for p in self.probes)), 2)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "score": self.score,
            "max_score": round(self.max_score, 2),
            "probes": [p.to_dict() for p in self.probes],
        }


def _status_for(score: float, max_score: float, *, missing_script: bool = False) -> str:
    if missing_script:
        return "missing_script"
    if score >= max_score - 1e-6:
        return "pass"
    if score > 1e-6:
        return "partial"
    return "fail"


def _grade_for(score: float) -> str:
    if score >= 95.0:
        return "A+"
    if score >= 90.0:
        return "A"
    if score >= 80.0:
        return "B"
    if score >= 70.0:
        return "C"
    if score >= 55.0:
        return "D"
    return "F"


def parse_structured_frontmatter(text: str) -> tuple[dict[str, Any], str] | None:
    normalized = text.replace("\r\n", "\n")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", normalized, re.DOTALL)
    if not match:
        return None
    fields: dict[str, Any] = {}
    current_key: str | None = None
    for raw_line in match.group(1).splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if raw_line[0].isspace():
            if current_key is None:
                return None
            if stripped.startswith("- "):
                item = stripped[2:].strip().strip('"').strip("'")
                if not isinstance(fields.get(current_key), list):
                    fields[current_key] = []
                fields[current_key].append(item)
            elif ":" in stripped:
                sub_k, sub_v = stripped.split(":", 1)
                if not isinstance(fields.get(current_key), dict):
                    fields[current_key] = {}
                fields[current_key][sub_k.strip()] = _coerce_yaml_scalar(sub_v.strip())
            continue
        if ":" not in raw_line:
            return None
        key, val = raw_line.split(":", 1)
        key = key.strip()
        val = val.strip()
        current_key = key
        if not val:
            fields[key] = []
        elif val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            fields[key] = (
                [v.strip().strip('"').strip("'") for v in inner.split(",") if v.strip()]
                if inner
                else []
            )
        else:
            fields[key] = _coerce_yaml_scalar(val)
    return fields, match.group(2)


def _coerce_yaml_scalar(val: str) -> Any:
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        return val[1:-1]
    low = val.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if re.fullmatch(r"-?\d+", val):
        return int(val)
    return val


def _load_module(path: Path, unique_tag: str) -> Any | None:
    if not path.is_file():
        return None
    resolved = path.resolve()
    st = resolved.stat()
    cache_key = (str(resolved), st.st_mtime_ns, st.st_size)
    if cache_key in _MODULE_CACHE:
        return _MODULE_CACHE[cache_key]
    mod_name = f"_bench_{unique_tag}_{abs(hash(cache_key))}"
    spec = importlib.util.spec_from_file_location(mod_name, resolved)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    try:
        spec.loader.exec_module(mod)
        _MODULE_CACHE[cache_key] = mod
        return mod
    except Exception:
        sys.modules.pop(mod_name, None)
        return None


def _run_py(
    script_path: Path,
    args: list[str],
    *,
    cwd: Path | None = None,
    timeout: float = 8.0,
    force_subprocess: bool = False,
) -> subprocess.CompletedProcess[str]:
    if not force_subprocess and cwd is None and script_path.is_file():
        mod = _load_module(script_path, script_path.stem)
        main_fn = getattr(mod, "main", None) if mod is not None else None
        if callable(main_fn):
            try:
                sig = inspect.signature(main_fn)
                accepts_argv = len(sig.parameters) >= 1
            except (TypeError, ValueError):
                accepts_argv = False
            if accepts_argv:
                out_buf, err_buf = io.StringIO(), io.StringIO()
                rc = 0
                try:
                    with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                        ret = main_fn(list(args))
                    rc = int(ret) if isinstance(ret, int) else 0
                except SystemExit as exc:
                    if exc.code is None:
                        rc = 0
                    elif isinstance(exc.code, int):
                        rc = exc.code
                    else:
                        err_buf.write(str(exc.code) + "\n")
                        rc = 1
                except Exception:
                    err_buf.write(traceback.format_exc())
                    rc = 1
                return subprocess.CompletedProcess(
                    args=[sys.executable, str(script_path), *args],
                    returncode=rc,
                    stdout=out_buf.getvalue(),
                    stderr=err_buf.getvalue(),
                )
    return subprocess.run(
        [sys.executable, str(script_path), *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _git_head(root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except Exception:
        pass
    return "unknown"


def _read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _collect_text_corpus(root: Path, paths: list[str]) -> str:
    chunks: list[str] = []
    for rel in paths:
        p = root / rel
        if p.is_file():
            chunks.append(_read_text(p))
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and child.suffix in {".md", ".py", ".json", ".yml", ".yaml"}:
                    chunks.append(_read_text(child))
    return "\n".join(chunks)


def _pattern_coverage(
    text: str, patterns: list[tuple[str, str | list[str]]]
) -> tuple[float, list[str], list[str]]:
    matched: list[str] = []
    missing: list[str] = []
    for label, rule in patterns:
        if isinstance(rule, list):
            ok = all(re.search(pat, text, re.IGNORECASE | re.MULTILINE) for pat in rule)
        else:
            ok = bool(re.search(rule, text, re.IGNORECASE | re.MULTILINE))
        if ok:
            matched.append(label)
        else:
            missing.append(label)
    frac = len(matched) / len(patterns) if patterns else 1.0
    return frac, matched, missing


def _find_json_numbers(obj: Any, keys: set[str]) -> list[float]:
    found: list[float] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.lower() in keys and isinstance(v, (int, float)) and not isinstance(v, bool):
                found.append(float(v))
            found.extend(_find_json_numbers(v, keys))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_find_json_numbers(item, keys))
    return found


def _extract_json_from_stdout(stdout: str) -> Any | None:
    text = stdout.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                return None
    return None


def _exact_markov_expected_pulls(base_rate: float, soft_start: int, soft_step: float, hard_pity: int) -> float:
    surv = 1.0
    et = 0.0
    for k in range(1, hard_pity + 1):
        pk = 1.0 if k == hard_pity else min(1.0, base_rate + max(0, k - soft_start) * soft_step)
        et += k * surv * pk
        surv *= 1.0 - pk
    return et


def build_rigged_glb(
    *,
    bone_names: tuple[str, str] = ("root", "DEF-spine_01"),
    include_arkit52: bool = False,
    slotted_split_anim: bool = False,
    meshopt_ext: bool = False,
    meshopt_required: bool = False,
) -> bytes:
    bin_parts: list[bytes] = []
    buffer_views: list[dict[str, Any]] = []
    accessors: list[dict[str, Any]] = []

    def add_acc(raw: bytes, comp_type: int, count: int, acc_type: str) -> int:
        while len(raw) % 4 != 0:
            raw += b"\x00"
        offset = sum(len(p) for p in bin_parts)
        bin_parts.append(raw)
        bv_idx = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(raw)})
        acc_idx = len(accessors)
        accessors.append(
            {"bufferView": bv_idx, "componentType": comp_type, "count": count, "type": acc_type}
        )
        return acc_idx

    pos_acc = add_acc(struct.pack("<3f", 0.0, 1.0, 0.0), 5126, 1, "VEC3")
    j0_acc = add_acc(struct.pack("<4B", 0, 1, 0, 0), 5121, 1, "VEC4")
    w0_acc = add_acc(struct.pack("<4f", 0.75, 0.25, 0.0, 0.0), 5126, 1, "VEC4")
    ibm_acc = add_acc(struct.pack("<16f", *IDENTITY_MATRIX) * 2, 5126, 2, "MAT4")
    t_acc = add_acc(struct.pack("<2f", 0.0, 0.5), 5126, 2, "SCALAR")
    r_acc = add_acc(struct.pack("<8f", 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0), 5126, 2, "VEC4")

    mesh_def: dict[str, Any] = {
        "name": "HeroBody",
        "primitives": [{"attributes": {"POSITION": pos_acc, "JOINTS_0": j0_acc, "WEIGHTS_0": w0_acc}}],
    }
    if include_arkit52:
        mesh_def["extras"] = {"targetNames": list(ARKIT_52_BLENDSHAPES)}

    animations: list[dict[str, Any]] = [
        {
            "name": "Idle-loop",
            "samplers": [{"input": t_acc, "output": r_acc, "interpolation": "LINEAR"}],
            "channels": [{"sampler": 0, "target": {"node": 1, "path": "rotation"}}],
        }
    ]
    if slotted_split_anim:
        animations.append(
            {
                "name": "Idle-loop.001",
                "samplers": [{"input": t_acc, "output": r_acc, "interpolation": "LINEAR"}],
                "channels": [{"sampler": 0, "target": {"node": 1, "path": "rotation"}}],
            }
        )

    blob = b"".join(bin_parts)
    doc: dict[str, Any] = {
        "asset": {"version": "2.0"},
        "buffers": [{"byteLength": len(blob)}],
        "bufferViews": buffer_views,
        "accessors": accessors,
        "nodes": [
            {"name": bone_names[0], "children": [1]},
            {"name": bone_names[1]},
            {"name": "HeroMesh", "mesh": 0, "skin": 0},
        ],
        "meshes": [mesh_def],
        "skins": [{"name": "HeroRig", "joints": [0, 1], "skeleton": 0, "inverseBindMatrices": ibm_acc}],
        "animations": animations,
    }
    if meshopt_ext:
        doc["extensionsUsed"] = ["EXT_meshopt_compression"]
        if meshopt_required:
            doc["extensionsRequired"] = ["EXT_meshopt_compression"]
        doc["buffers"].append({"byteLength": 64})
        buffer_views[2]["extensions"] = {
            "EXT_meshopt_compression": {
                "buffer": 1,
                "byteOffset": 0,
                "byteLength": 16,
                "byteStride": 4,
                "count": 1,
                "mode": "ATTRIBUTES",
            }
        }

    json_raw = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    while len(json_raw) % 4 != 0:
        json_raw += b" "
    while len(blob) % 4 != 0:
        blob += b"\x00"
    total_len = 12 + 8 + len(json_raw) + 8 + len(blob)
    header = struct.pack("<III", GLB_MAGIC, 2, total_len)
    json_chunk = struct.pack("<II", len(json_raw), CHUNK_JSON) + json_raw
    bin_chunk = struct.pack("<II", len(blob), CHUNK_BIN) + blob
    return header + json_chunk + bin_chunk


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def build_solid_png(
    width: int,
    height: int,
    color: tuple[int, ...],
    *,
    secondary_band_color: tuple[int, ...] | None = None,
) -> bytes:
    is_rgba = len(color) == 4
    color_type = 6 if is_rgba else 2
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    row_a = b"\x00" + bytes(color) * width
    if secondary_band_color is None:
        raw = row_a * height
    else:
        row_b = b"\x00" + bytes(secondary_band_color) * width
        half = height // 2
        raw = (row_a * half) + (row_b * (height - half))
    idat = zlib.compress(raw, level=1)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def build_ppm(width: int, height: int, rgb: tuple[int, int, int]) -> bytes:
    header = f"P6\n{width} {height}\n255\n".encode("ascii")
    return header + bytes(rgb) * (width * height)


def build_wav_sine(
    path: Path,
    *,
    duration_s: float = 1.0,
    sample_rate: int = 48000,
    channels: int = 1,
    freq_hz: float = 1000.0,
    amplitude: float = 0.0966,
    antiphase: bool = False,
) -> Path:
    total_frames = int(round(duration_s * sample_rate))
    max_int16 = 32767
    if freq_hz == 1000.0 and sample_rate == 48000:
        period = 48
        one_cycle = bytearray()
        for i in range(period):
            s = math.sin(2.0 * math.pi * i / period) * amplitude
            v = max(-max_int16, min(max_int16, int(round(s * max_int16))))
            if channels == 1:
                one_cycle.extend(struct.pack("<h", v))
            else:
                v2 = -v if antiphase else v
                one_cycle.extend(struct.pack("<hh", v, v2))
        reps, rem = divmod(total_frames, period)
        frame_bytes = bytes(one_cycle) * reps + bytes(one_cycle[: rem * 2 * channels])
    else:
        buf = bytearray()
        two_pi_f = 2.0 * math.pi * freq_hz / sample_rate
        for i in range(total_frames):
            v = max(-max_int16, min(max_int16, int(round(math.sin(two_pi_f * i) * amplitude * max_int16))))
            if channels == 1:
                buf.extend(struct.pack("<h", v))
            else:
                buf.extend(struct.pack("<hh", v, -v if antiphase else v))
        frame_bytes = bytes(buf)

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(frame_bytes)
    return path


def build_elf64_so(p_align: int) -> bytes:
    e_ident = b"\x7fELF\x02\x01\x01" + b"\x00" * 9
    ehdr = struct.pack(
        "<HHIQQQIHHHHHH",
        3, 183, 1, 0, 64, 0, 0, 64, 56, 1, 0, 0, 0,
    )
    phdr = struct.pack("<IIQQQQQQ", 1, 5, 0, 0, 0, 120, 120, p_align)
    return e_ident + ehdr + phdr


def build_sfnt_name_font(name_records: dict[int, str]) -> bytes:
    items = sorted(name_records.items())
    count = len(items)
    string_offset = 6 + 12 * count
    rec_buf = bytearray()
    str_buf = bytearray()
    for name_id, text in items:
        encoded = text.encode("utf-16-be")
        rec_buf.extend(struct.pack(">HHHHHH", 3, 1, 0x0409, name_id, len(encoded), len(str_buf)))
        str_buf.extend(encoded)
    name_table = struct.pack(">HHH", 0, count, string_offset) + bytes(rec_buf) + bytes(str_buf)
    padded_table = name_table + b"\x00" * ((4 - len(name_table) % 4) % 4)
    offset_table = struct.pack(">IHHHH", 0x00010000, 1, 16, 0, 0)
    table_dir = struct.pack(">4sIII", b"name", 0, 28, len(name_table))
    return offset_table + table_dir + padded_table


def build_cube_lut(*, corrupt: bool = False) -> str:
    lines = ['TITLE "Studio_M0_Neutral"', "LUT_3D_SIZE 2", "DOMAIN_MIN 0.0 0.0 0.0", "DOMAIN_MAX 1.0 1.0 1.0"]
    entries = [
        "0.000000 0.000000 0.000000",
        "1.000000 0.000000 0.000000",
        "0.000000 1.000000 0.000000",
        "1.000000 1.000000 0.000000",
        "0.000000 0.000000 1.000000",
        "1.000000 0.000000 1.000000",
        "0.000000 1.000000 1.000000",
        "1.000000 1.000000 1.000000",
    ]
    if corrupt:
        entries = entries[:5] + ["NaN 1.000000 1.000000"]
    return "\n".join(lines + entries) + "\n"


def _discover_parser(mod: Any) -> argparse.ArgumentParser | None:
    if mod is None:
        return None
    for fname in ("build_parser", "_build_parser", "create_parser", "make_parser", "get_parser"):
        fn = getattr(mod, fname, None)
        if callable(fn):
            try:
                p = fn()
                if isinstance(p, argparse.ArgumentParser):
                    return p
            except Exception:
                continue
    return None


def _extract_subparsers(parser: argparse.ArgumentParser | None) -> dict[str, argparse.ArgumentParser]:
    if parser is None:
        return {}
    result: dict[str, argparse.ArgumentParser] = {}
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, subp in action.choices.items():
                result[name] = subp
    return result


def _match_subcommand(
    subparsers: dict[str, argparse.ArgumentParser], keywords: list[str]
) -> tuple[str, argparse.ArgumentParser] | None:
    best: tuple[int, str, argparse.ArgumentParser] | None = None
    for name, subp in subparsers.items():
        tokens = set(re.split(r"[-_]+", name.lower()))
        desc = (subp.description or "") + " " + (subp.format_usage() or "")
        score = 0
        for idx, kw in enumerate(keywords):
            k = kw.lower()
            prio = max(1, len(keywords) - idx)
            if k == name.lower():
                score += 20 + prio
            elif k in tokens:
                score += 10 + prio
            elif k in name.lower():
                score += 5 + prio
            elif k in desc.lower():
                score += 1
        if score > 0 and (best is None or score > best[0]):
            best = (score, name, subp)
    return (best[1], best[2]) if best else None


def _build_cli_args_for_subparser(
    subp: argparse.ArgumentParser,
    primary_target: Path | str | tuple[Path | str, Path | str],
    flag_hints: dict[str, Any] | None = None,
) -> list[str]:
    hints = dict(flag_hints or {})
    targets = list(primary_target) if isinstance(primary_target, tuple) else [primary_target]
    if len(targets) == 2:
        hints.setdefault("--ref", targets[0])
        hints.setdefault("--reference", targets[0])
        hints.setdefault("--candidate", targets[1])
        hints.setdefault("--cand", targets[1])
    args: list[str] = []
    pos_idx = 0
    target_opt_names = {
        "--input", "--file", "--path", "--target", "--manifest", "--shader",
        "--wav", "--audio", "--image", "--lut", "--svg", "--font", "--elf",
        "--sbom", "--graph", "--catalog", "--config", "--fixture", "--ledger",
    }

    for act in subp._actions:
        if isinstance(act, argparse._HelpAction):
            continue
        if not act.option_strings:
            if pos_idx < len(targets):
                if act.nargs in ("+", "*"):
                    args.extend(str(t) for t in targets[pos_idx:])
                    pos_idx = len(targets)
                else:
                    args.append(str(targets[pos_idx]))
                    pos_idx += 1
            continue
        matched_opt = next((opt for opt in act.option_strings if opt in hints), None)
        if matched_opt is not None:
            val = hints[matched_opt]
            if isinstance(act, (argparse._StoreTrueAction, argparse._StoreFalseAction)):
                if bool(val):
                    args.append(matched_opt)
            elif val is not None:
                args.extend([matched_opt, str(val)])
            continue
        if pos_idx < len(targets) and (set(act.option_strings) & target_opt_names) and act.required:
            args.extend([act.option_strings[0], str(targets[pos_idx])])
            pos_idx += 1

    if pos_idx == 0 and targets:
        for act in subp._actions:
            if act.option_strings and (set(act.option_strings) & target_opt_names):
                args.extend([act.option_strings[0], str(targets[0])])
                break
    return args


def _interpret_return_pass(val: Any) -> bool | None:
    if isinstance(val, bool):
        return val
    if isinstance(val, dict):
        for k in ("valid", "passed", "ok", "pass"):
            if k in val and isinstance(val[k], bool):
                return val[k]
        if "verdict" in val and isinstance(val["verdict"], str):
            v = val["verdict"].upper()
            if v in {"PASS", "PASSED", "PROMOTE", "OK", "CLEAR"}:
                return True
            if v in {"FAIL", "FAILED", "BLOCK", "BLOCKED", "HALT_ROLLBACK", "REJECT"}:
                return False
        if "errors" in val and isinstance(val["errors"], list):
            return len(val["errors"]) == 0
    if isinstance(val, list):
        return len(val) == 0
    if isinstance(val, tuple) and len(val) == 2 and isinstance(val[0], bool):
        return val[0]
    return None


def _run_discriminating_probe(
    script_path: Path,
    mod: Any,
    subparsers: dict[str, argparse.ArgumentParser],
    *,
    subcmd_keywords: list[str],
    fn_keywords: list[str],
    good_target: Path | str | tuple[Path, Path],
    bad_target: Path | str | tuple[Path, Path],
    good_flags: dict[str, Any] | None = None,
    bad_flags: dict[str, Any] | None = None,
    good_stdout_validator: Callable[[str], bool] | None = None,
    cwd: Path | None = None,
) -> tuple[bool, dict[str, Any]]:
    diag: dict[str, Any] = {"mode": "none"}

    matched = _match_subcommand(subparsers, subcmd_keywords)
    if matched:
        cmd_name, subp = matched
        good_argv = [cmd_name] + _build_cli_args_for_subparser(subp, good_target, good_flags)
        bad_argv = [cmd_name] + _build_cli_args_for_subparser(subp, bad_target, bad_flags)
        p_good = _run_py(script_path, good_argv, cwd=cwd)
        p_bad = _run_py(script_path, bad_argv, cwd=cwd)
        diag = {
            "mode": "cli",
            "subcommand": cmd_name,
            "good_rc": p_good.returncode,
            "bad_rc": p_bad.returncode,
        }
        good_crashed = "Traceback (most recent call last):" in p_good.stderr
        bad_crashed = "Traceback (most recent call last):" in p_bad.stderr
        if p_good.returncode != 2 and p_bad.returncode != 2 and not good_crashed and not bad_crashed:
            discriminated = (p_good.returncode == 0) and (p_bad.returncode != 0)
            if discriminated and good_stdout_validator is not None:
                val_ok = good_stdout_validator(p_good.stdout)
                diag["stdout_validator_ok"] = val_ok
                discriminated = val_ok
            if not discriminated:
                diag["good_stderr"] = p_good.stderr.strip()[:180]
                diag["bad_stderr"] = p_bad.stderr.strip()[:180]
            return discriminated, diag

    if mod is not None:
        candidates: list[tuple[int, str, Callable[..., Any]]] = []
        for fn_name, fn_obj in inspect.getmembers(mod, inspect.isfunction):
            if fn_name.startswith("_") or fn_name in {"main", "build_parser"}:
                continue
            low = fn_name.lower()
            score = sum(3 if kw.lower() in low else 0 for kw in fn_keywords)
            if score > 0:
                candidates.append((score, fn_name, fn_obj))
        candidates.sort(key=lambda item: (-item[0], item[1]))
        for _, fn_name, fn_obj in candidates[:4]:
            try:
                g_args = good_target if isinstance(good_target, tuple) else (good_target,)
                b_args = bad_target if isinstance(bad_target, tuple) else (bad_target,)
                g_res = fn_obj(*g_args)
                b_res = fn_obj(*b_args)
                g_pass = _interpret_return_pass(g_res)
                b_pass = _interpret_return_pass(b_res)
                if g_pass is not None and b_pass is not None:
                    ok = g_pass is True and b_pass is False
                    if ok and good_stdout_validator is not None:
                        ok = good_stdout_validator(json.dumps(g_res, default=str))
                    return ok, {
                        "mode": "function",
                        "function": fn_name,
                        "good_pass": g_pass,
                        "bad_pass": b_pass,
                    }
            except Exception as exc:
                diag["fn_error"] = f"{fn_name}: {type(exc).__name__}: {exc}"
                continue

    return False, diag


def evaluate_d1(root: Path) -> DimensionResult:
    dim = DimensionResult(id="D1", name="Harness & Profile Integrity", max_score=15.0)

    check_script = root / "scripts/check_repository.py"
    score_1 = 0.0
    ev_1: dict[str, Any] = {}
    if check_script.is_file():
        mod = _load_module(check_script, "check_repo")
        val_fn = getattr(mod, "validate", None) if mod is not None else None
        if callable(val_fn) and root.resolve() == Path(__file__).resolve().parents[1]:
            try:
                problems = val_fn(root)
                ev_1["check_repository_rc"] = 1 if problems else 0
                if problems:
                    ev_1["check_repository_err"] = "\n".join(problems).strip()[:240]
            except Exception as exc:
                ev_1["check_repository_rc"], ev_1["check_repository_err"] = 1, f"{type(exc).__name__}: {exc}"[:240]
        else:
            proc = _run_py(check_script, [], cwd=root, timeout=30.0, force_subprocess=True)
            ev_1["check_repository_rc"] = proc.returncode
            if proc.returncode != 0:
                ev_1["check_repository_err"] = (proc.stderr or proc.stdout).strip()[:240]
        if ev_1["check_repository_rc"] == 0:
            score_1 += 1.5
        if mod is not None and hasattr(mod, "parse_frontmatter"):
            sample_yaml_list = "---\nname: qa_lead\ndescription: Independent reviewer\nkind: local\nmodel: inherit\nread_only: true\ntools:\n  - read_file\n  - run_command\nwrite_globs:\n  - game/tests/**\nmcp:\n  - godot\n---\n\nBody text.\n"
            try:
                parsed = mod.parse_frontmatter(sample_yaml_list)
                ev_1["yaml_list_frontmatter_ok"] = parsed is not None
                if parsed is not None:
                    score_1 += 1.0
            except Exception as exc:
                ev_1["yaml_list_frontmatter_ok"] = False
                ev_1["yaml_list_error"] = str(exc)
    dim.probes.append(
        ProbeResult(
            id="d1.repo_validator",
            name="check_repository.py & YAML-List Frontmatter Parser",
            dimension="D1",
            score=score_1,
            max_score=2.5,
            status=_status_for(score_1, 2.5),
            details=(
                "check_repository.py green and supports YAML-list frontmatter"
                if score_1 >= 2.5
                else "check_repository.py failed or parse_frontmatter crashes on indented YAML lists"
            ),
            evidence=ev_1,
        )
    )

    profiles = sorted((root / ".gemini/agents").glob("*.md"))
    structured_count = 0
    parse_errors: list[str] = []
    reviewer_roles = ("qa_lead", "policy_analyst", "security_engineer")
    isolated_reviewers: list[str] = []
    for prof in profiles:
        parsed = parse_structured_frontmatter(_read_text(prof))
        if parsed is None:
            parse_errors.append(prof.name)
            continue
        meta, _ = parsed
        has_tools = any(k in meta for k in ("tools", "allowed_tools"))
        has_writes = any(k in meta for k in ("write_globs", "allowed_write_paths", "write_paths", "read_only"))
        has_mcp_or_role = any(k in meta for k in ("mcp", "mcp_servers", "mcps", "skills", "read_only", "role_type"))
        if has_tools and has_writes and has_mcp_or_role:
            structured_count += 1
        if prof.stem in reviewer_roles:
            ro = meta.get("read_only")
            wglobs = meta.get("write_globs") or meta.get("allowed_write_paths") or meta.get("write_paths") or []
            if isinstance(wglobs, str):
                wglobs = [wglobs]
            writes_src = any(
                "game/src" in str(g)
                or "game/assets" in str(g)
                or str(g) in {"*", "**", "**/*", "game/**", "game/*"}
                for g in wglobs
            )
            if ro is True or (has_writes and not writes_src):
                isolated_reviewers.append(prof.stem)

    score_2 = 0.0
    if profiles and not parse_errors:
        ratio = structured_count / len(profiles)
        score_2 += 1.5 if ratio >= 0.8 else round(1.5 * ratio, 2)
        score_2 += round(1.5 * (len(isolated_reviewers) / len(reviewer_roles)), 2)
    dim.probes.append(
        ProbeResult(
            id="d1.structured_agent_frontmatter",
            name="Structured Agent Frontmatter & Reviewer Isolation",
            dimension="D1",
            score=score_2,
            max_score=3.0,
            status=_status_for(score_2, 3.0),
            details=(
                f"{structured_count}/{len(profiles)} profiles carry structured tools/write-glob/MCP metadata; "
                f"{len(isolated_reviewers)}/{len(reviewer_roles)} reviewer roles enforce read-only isolation"
            ),
            evidence={
                "total_profiles": len(profiles),
                "structured_profiles": structured_count,
                "parse_errors": parse_errors,
                "isolated_reviewers": isolated_reviewers,
            },
        )
    )

    settings_path = root / ".gemini/settings.json"
    score_3 = 0.0
    ev_3: dict[str, Any] = {"exists": settings_path.is_file()}
    loaded_servers, parse_errs = load_all_mcp_servers(root)
    if any(src == ".gemini/settings.json" for src, _ in parse_errs):
        ev_3["json_error"] = next(err for src, err in parse_errs if src == ".gemini/settings.json")
    merged_servers = {k: v["config"] for k, v in loaded_servers.items()}
    if merged_servers:
        score_3 += 0.5
        keys_joined = {k.lower(): v for k, v in merged_servers.items()}
        wired = [
            engine_kw for engine_kw, pts in (("godot", 0.7), ("unity", 0.65), ("blender", 0.65))
            if any((engine_kw in k or engine_kw in json.dumps(v).lower()) and bool(v.get("command") or v.get("url") or v.get("httpUrl")) for k, v in keys_joined.items())
        ]
        score_3 += sum(pts for kw, pts in (("godot", 0.7), ("unity", 0.65), ("blender", 0.65)) if kw in wired)
        ev_3["wired_mcps"], ev_3["server_keys"] = wired, sorted(merged_servers.keys())
    dim.probes.append(
        ProbeResult(
            id="d1.mcp_settings_wiring",
            name=".gemini/settings.json MCP Bridge Wiring",
            dimension="D1",
            score=round(score_3, 2),
            max_score=2.5,
            status=_status_for(score_3, 2.5),
            details=(
                f"Wired MCP bridges: {ev_3.get('wired_mcps', [])}"
                if settings_path.is_file()
                else "Missing .gemini/settings.json (no Godot/Unity/Blender MCP bridge config)"
            ),
            evidence=ev_3,
        )
    )

    roster_text = _read_text(root / "studio/ROSTER.md")
    roster_pairs = re.findall(r"^\s*\|\s*\[([a-z0-9_]+)\]\(([^)]+)\)\s*\|", roster_text, re.MULTILINE)
    roster_ids = {r for r, _ in roster_pairs}
    profile_ids = {p.stem for p in profiles}
    skills_dir = root / ".agents/skills"
    skill_dirs = {d.name for d in skills_dir.iterdir() if d.is_dir()} if skills_dir.is_dir() else set()

    link_issues: list[str] = []
    if not roster_ids:
        link_issues.append("Empty ROSTER.md role table")
    for missing in sorted(roster_ids - profile_ids):
        link_issues.append(f"roster missing profile: {missing}")
    for extra in sorted(profile_ids - roster_ids):
        link_issues.append(f"profile missing from roster: {extra}")
    referenced_skills: set[str] = set()
    for role, link in roster_pairs:
        expected = f"../.agents/skills/{role.replace('_', '-')}/SKILL.md"
        if link.strip() != expected:
            link_issues.append(f"bad roster link for {role}: {link}")
    for prof in profiles:
        body = _read_text(prof)
        expected_skill = f".agents/skills/{prof.stem.replace('_', '-')}/SKILL.md"
        if expected_skill not in body:
            link_issues.append(f"{prof.name} missing skill route {expected_skill}")
        if not (root / expected_skill).is_file():
            link_issues.append(f"missing skill file {expected_skill}")
        referenced_skills.update(re.findall(r"\.agents/skills/([a-z0-9-]+)/SKILL\.md", body))
        parsed_prof = parse_structured_frontmatter(body)
        if parsed_prof is not None and isinstance(parsed_prof[0].get("skills"), list):
            for sk in parsed_prof[0]["skills"]:
                if isinstance(sk, str) and sk.strip():
                    referenced_skills.add(sk.strip())
    valid_skills = {r.replace("_", "-") for r in profile_ids} | referenced_skills
    for orphan in sorted(skill_dirs - valid_skills):
        link_issues.append(f"orphan skill dir: {orphan}")

    score_4 = 2.0 if not link_issues else max(0.0, round(2.0 - 0.5 * len(link_issues), 2))
    dim.probes.append(
        ProbeResult(
            id="d1.bidirectional_roster_links",
            name="Bidirectional ROSTER <-> Agents <-> Skills Integrity",
            dimension="D1",
            score=score_4,
            max_score=2.0,
            status=_status_for(score_4, 2.0),
            details=(
                f"1:1 verified across {len(profile_ids)} roles and {len(skill_dirs)} skills"
                if not link_issues
                else f"{len(link_issues)} link mismatches: {link_issues[:3]}"
            ),
            evidence={"roles": len(profile_ids), "skills": len(skill_dirs), "issues": link_issues[:10]},
        )
    )

    trailer_hits: list[str] = []
    path_hits: list[str] = []
    trailer_re = re.compile(r"Duo-Workflow-Definition|\bduo_workflow\b|Co-authored-by:.*Duo", re.IGNORECASE)
    personal_path_re = re.compile(
        r"(?:[A-Za-z]:[\\/](?:Users|Unreal|Work|Projects|Dev|Home)[\\/][^\s`\"'<>)]+|"
        r"(?<![A-Za-z0-9_])/(?:Users|home)/[A-Za-z0-9._-]+(?:/[^\s`\"'<>)]*)?)"
    )
    placeholder_tokens = ("<user>", "<name>", "<your", "example", "placeholder", "alice", "bob")
    regex_def_re = re.compile(r"re\.compile\s*\(|^\s*[A-Z0-9_]+_(?:RE|PAT|PATTERN|PATTERNS)\s*=")
    ignored_dirs = {".git", ".taste-skill", "node_modules", ".ruff_cache", "__pycache__", ".rehab-tmp", ".archive"}
    scan_files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        if rel_dir.startswith("tools/"):
            dirnames[:] = []
        else:
            dirnames[:] = sorted(d for d in dirnames if d not in ignored_dirs)
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            rel = p.relative_to(root).as_posix()
            if rel.startswith("tools/") and not rel.endswith("/manifest.json"):
                continue
            if rel in LEAK_SCAN_EXCLUDED_RELPATHS or rel.startswith("scripts/test_"):
                continue
            if p.suffix not in {".md", ".py", ".yml", ".yaml", ".json", ".gd", ".cs", ".h", ".ts", ".mjs"}:
                continue
            scan_files.append(p)
    for p in scan_files:
        rel = p.relative_to(root).as_posix()
        is_script = rel.startswith("scripts/") and p.suffix == ".py"
        for ln_no, line in enumerate(_read_text(p).splitlines(), start=1):
            if is_script and (regex_def_re.search(line) or re.search(r"r['\"].*?(?:Users|Duo-Workflow)", line)):
                continue
            for m in trailer_re.finditer(line):
                trailer_hits.append(f"{rel}:{ln_no} ({m.group(0)})")
            for m in personal_path_re.finditer(line):
                hit = m.group(0)
                if any(tok in hit.lower() for tok in placeholder_tokens):
                    continue
                path_hits.append(f"{rel}:{ln_no} ({hit})")

    score_5 = (1.0 if not trailer_hits else 0.0) + (1.0 if not path_hits else 0.0)
    dim.probes.append(
        ProbeResult(
            id="d1.zero_leaks_and_trailers",
            name="Zero Leaked Personal Paths & Proprietary Trailers",
            dimension="D1",
            score=score_5,
            max_score=2.0,
            status=_status_for(score_5, 2.0),
            details=(
                "Zero leaked workstation paths or proprietary trailers"
                if score_5 == 2.0
                else f"Leaks found — trailers={len(trailer_hits)}, paths={len(path_hits)}"
            ),
            evidence={"trailer_hits": trailer_hits[:10], "path_hits": path_hits[:10]},
        )
    )

    contradictions: list[str] = []
    has_img_gen_agent = (root / ".gemini/agents/image_generator.md").is_file() or (
        root / ".agents/skills/image-generator/SKILL.md"
    ).is_file()
    for skill_md in sorted((root / ".agents/skills").glob("*/SKILL.md")):
        txt = _read_text(skill_md)
        rel = skill_md.relative_to(root).as_posix()
        if re.search(r"\bimage-generator\b", txt) and not has_img_gen_agent:
            contradictions.append(f"{rel}: references nonexistent 'image-generator' subagent")
        if re.search(r"(?:never|not)\s+`?generate_image`?", txt, re.IGNORECASE):
            contradictions.append(f"{rel}: forbids 'generate_image' while gemini-frontend-design requires it")
    score_6 = 1.5 if not contradictions else 0.0
    dim.probes.append(
        ProbeResult(
            id="d1.cross_skill_tool_consistency",
            name="Zero Cross-Skill Tool Contradictions",
            dimension="D1",
            score=score_6,
            max_score=1.5,
            status=_status_for(score_6, 1.5),
            details=(
                "All skill tool/subagent references resolve consistently"
                if not contradictions
                else f"{len(contradictions)} contradictions detected"
            ),
            evidence={"contradictions": contradictions},
        )
    )

    gitlab_ci = _read_text(root / ".gitlab-ci.yml")
    gh_workflows = sorted((root / ".github/workflows").glob("*.y*ml")) if (root / ".github/workflows").is_dir() else []
    gh_text = "\n".join(_read_text(w) for w in gh_workflows)
    gl_ok = (
        bool(gitlab_ci)
        and "check_repository.py" in gitlab_ci
        and "unittest" in gitlab_ci
        and ":latest" not in gitlab_ci
        and "privileged: true" not in gitlab_ci
    )
    gh_unpinned_action = bool(re.search(r"uses:\s*[^\s]+@(?:main|master)\b", gh_text))
    gh_unsafe_perm = bool(re.search(r"permissions:\s*write-all", gh_text))
    gh_ok = (
        bool(gh_workflows)
        and "check_repository.py" in gh_text
        and "unittest" in gh_text
        and ":latest" not in gh_text
        and not gh_unpinned_action
        and not gh_unsafe_perm
    )
    has_cancel_and_priv = (
        ((not gitlab_ci) or ("auto_cancel" in gitlab_ci))
        and ("concurrency:" in gh_text)
        and bool(re.search(r"permissions:|id-token:", gh_text))
    )
    if gitlab_ci:
        score_7 = (0.5 if gl_ok else 0.0) + (0.5 if gh_ok else 0.0) + (0.5 if (gl_ok and gh_ok and has_cancel_and_priv) else 0.0)
    else:
        score_7 = (1.0 if gh_ok else 0.0) + (0.5 if (gh_ok and has_cancel_and_priv) else 0.0)
    dim.probes.append(
        ProbeResult(
            id="d1.multi_host_ci_parity",
            name="Multi-Host CI Parity (GitLab + GitHub Actions + Cancel + Least-Priv)",
            dimension="D1",
            score=round(score_7, 2),
            max_score=1.5,
            status=_status_for(score_7, 1.5),
            details=f"gitlab_ok={gl_ok}, github_ok={gh_ok}, cancel_and_least_priv={has_cancel_and_priv}",
            evidence={
                "gitlab_ok": gl_ok,
                "github_ok": gh_ok,
                "github_workflows": [w.name for w in gh_workflows],
                "cancel_and_least_priv": has_cancel_and_priv,
            },
        )
    )

    return dim


def evaluate_d2(root: Path) -> DimensionResult:
    dim = DimensionResult(id="D2", name="Full-Stack 100%-AI Coverage & Anti-Deadlock", max_score=15.0)

    buckets_a: list[tuple[str, list[str], list[tuple[str, str | list[str]]]]] = [
        (
            "direction_design",
            [
                ".agents/skills/game-director/SKILL.md",
                ".agents/skills/systems-designer/SKILL.md",
                ".agents/skills/level-designer/SKILL.md",
                ".agents/skills/economy-designer/SKILL.md",
                ".agents/skills/narrative-designer/SKILL.md",
            ],
            [
                ("stage_gates", r"M0.*M7|Stage-Gate"),
                ("3cs_timings", r"coyote|hitstop|buffer"),
                ("metric_gym", r"Metric Gym"),
                ("markov_mc", [r"\bMarkov\b", r"Monte Carlo"]),
                ("storylets_ruledb", r"Storylet|RuleDB"),
            ],
        ),
        (
            "2d_sprites_svg",
            [
                ".agents/skills/art-director/SKILL.md",
                ".agents/skills/ui-designer/SKILL.md",
                ".agents/skills/character-artist/SKILL.md",
                ".agents/skills/2d-art-animation-specialist/SKILL.md",
                ".agents/skills/ai-pipeline-artist/SKILL.md",
            ],
            [
                ("steam_2x_capsules", [r"920[×x]430", r"462[×x]174"]),
                ("pbr_srgb_bounds", r"30[–-]240\s*sRGB"),
                ("mixel_or_wang_tiles", r"mixel|Wang[\s-]tile|autotile|pixel[\s-]grid"),
                ("birefnet_matting", r"\bBiRefNet\b"),
                ("recraft_svg_cleanliness", r"\bRecraft\b|clean\s+SVG|\bviewBox\b"),
            ],
        ),
        (
            "3d_pbr_retopo",
            [
                ".agents/skills/3d-model-design/SKILL.md",
                ".agents/skills/character-artist/SKILL.md",
                ".agents/skills/environment-artist/SKILL.md",
                ".agents/skills/technical-artist/SKILL.md",
                ".agents/skills/ai-pipeline-artist/SKILL.md",
            ],
            [
                ("orm_linear", r"\bORM\b"),
                ("uv_pack_xatlas", r"\bxatlas\b|UV\s+pack(?:ing|er)"),
                ("trellis2_open_3d", r"\bTRELLIS\.?2\b|\bpixal3d\.cpp\b"),
                ("quad_retopo_gate", r"retopo|QRemeshify|QuadRemesher|Instant Meshes"),
                ("blender_52_bpy", r"Blender\s*5\.[23]|headless\s+`?bpy"),
            ],
        ),
        (
            "rig_anim_vfx_shaders",
            [
                ".agents/skills/3d-rigging-animation/SKILL.md",
                ".agents/skills/technical-animator/SKILL.md",
                ".agents/skills/gameplay-animator/SKILL.md",
                ".agents/skills/vfx-artist/SKILL.md",
                ".agents/skills/technical-artist/SKILL.md",
                ".agents/skills/ai-pipeline-artist/SKILL.md",
            ],
            [
                ("arkit52_rig", r"ARKit\s*52"),
                ("unirig_or_hymotion", r"\bUniRig\b|\bHY-Motion\b"),
                ("foot_slide_budget", [r"foot-?slide", r"1[–-]2\s*cm|<=?\s*1\s*cm"]),
                ("pse_bt1702", [r"BT\.1702", r"<=?\s*3\s*Hz"]),
                ("tbdr_discard_lint", [r"\bTBDR\b", r"\bdiscard\b"]),
            ],
        ),
    ]
    score_a = 0.0
    ev_a: dict[str, Any] = {}
    for bname, paths, pats in buckets_a:
        frac, _, missing = _pattern_coverage(_collect_text_corpus(root, paths), pats)
        score_a += 0.75 * frac
        ev_a[bname] = {"pct": round(frac * 100, 1), "missing": missing}
    dim.probes.append(
        ProbeResult(
            id="d2.disciplines_art_3d_anim",
            name="Disciplines: Design, 2D/Sprites, 3D/PBR/Retopo, Rig/VFX",
            dimension="D2",
            score=round(score_a, 2),
            max_score=3.0,
            status=_status_for(score_a, 3.0),
            details="; ".join(f"{k}={v['pct']}%" for k, v in ev_a.items()),
            evidence=ev_a,
        )
    )

    buckets_b: list[tuple[str, list[str], list[tuple[str, str | list[str]]]]] = [
        (
            "ai_voice_visemes",
            [".agents/skills/voice-director/SKILL.md", "studio/VOICE.md"],
            [
                ("elevenlabs_tags_sts", r"ElevenLabs.{0,60}(?:Audio Tags|STS|v3|v4)|Voice Design"),
                ("indextts2_or_local_open_tts", r"\bIndexTTS2\b|\bQwen3-TTS\b|\bCosyVoice\b|\bChatterbox\b|\bKokoro\b"),
                ("audio2face_rhubarb", [r"Audio2Face-3D", r"\bRhubarb\b"]),
                ("whisperx_qc", r"\bWhisperX\b|\bWER\b|speaker[\s-]sim"),
                ("bt1359_dub_sync", [r"BT\.1359-1", r"±10%"]),
            ],
        ),
        (
            "ai_audio_music",
            [".agents/skills/audio-director/SKILL.md"],
            [
                ("aswg_loudness", [r"ASWG-R001A", r"-24"]),
                ("acestep_or_eleven_music", r"\bACE-Step\b|ElevenLabs\s+Music"),
                ("bs_roformer_stems", r"BS-RoFormer|stem\s+separation"),
                ("bpm_bar_quant", [r"\bBPM\b", r"bar[\s-]?quant|integer\s+bar"]),
                ("godot_tres_or_waapi", r"AudioBusLayout|\.tres.{0,40}audio|\bWAAPI\b"),
            ],
        ),
        (
            "engine_netcode_pcg_cinematics",
            [
                ".agents/skills/game-programmer/SKILL.md",
                ".agents/skills/level-designer/SKILL.md",
                ".agents/skills/publishing-strategist/SKILL.md",
                ".agents/skills/engine-harness-engineer/SKILL.md",
                ".agents/skills/netcode-backend-engineer/SKILL.md",
                ".agents/skills/gameplay-ai-pcg-engineer/SKILL.md",
                ".agents/skills/cinematics-trailer-director/SKILL.md",
            ],
            [
                ("godot_unity_headless", r"Godot.{0,40}--headless|Unity.{0,40}-batchmode"),
                ("dgs_relay", r"\bAgones\b|\bEdgegap\b|Steam Datagram Relay"),
                ("tc_netem", r"tc\s+netem"),
                ("seeded_pcg_reachability", r"\bWFC\b|\bBSP\b|graph[\s-]grammar|PCG.{0,40}reachability"),
                ("headless_cinematics_trailer", r"--write-movie|Unity Recorder|Movie Render Queue|\bMRQ\b"),
            ],
        ),
        (
            "autonomous_qa_ux_l10n",
            [
                ".agents/skills/qa-lead/SKILL.md",
                ".agents/skills/ux-researcher/SKILL.md",
                ".agents/skills/localization-lead/SKILL.md",
                ".agents/skills/autonomous-qa-engineer/SKILL.md",
            ],
            [
                ("hybrid_ssim_vlm", r"\bSSIM\b|\bLPIPS\b"),
                ("buddy_titan_bots", r"\bBuddy\b|\bTITAN\b|LLM\+RL|dual-layer.{0,30}bot"),
                ("bfs_focus_and_blind_ftue", r"BFS.{0,40}focus|focus[\s-]graph.{0,40}(?:BFS|trap|SCC)|blind\s+VLM"),
                ("lavapipe_swiftshader", r"\bLavapipe\b|\bSwiftShader\b"),
                ("l10n_mf2_bidi_kinsoku", [r"\bMF2\b|\bICU\b", r"UAX\s*#14|kinsoku"]),
            ],
        ),
    ]
    score_b = 0.0
    ev_b: dict[str, Any] = {}
    for bname, paths, pats in buckets_b:
        frac, _, missing = _pattern_coverage(_collect_text_corpus(root, paths), pats)
        score_b += 0.75 * frac
        ev_b[bname] = {"pct": round(frac * 100, 1), "missing": missing}
    dim.probes.append(
        ProbeResult(
            id="d2.disciplines_voice_audio_engine_qa",
            name="Disciplines: AI Voice, Audio/Music, Engine/Netcode/PCG, Auto-QA/L10n",
            dimension="D2",
            score=round(score_b, 2),
            max_score=3.0,
            status=_status_for(score_b, 3.0),
            details="; ".join(f"{k}={v['pct']}%" for k, v in ev_b.items()),
            evidence=ev_b,
        )
    )

    buckets_c: list[tuple[str, list[str], list[tuple[str, str | list[str]]]]] = [
        (
            "ai_security_supply_chain",
            [".agents/skills/security-engineer/SKILL.md", "studio/SECURITY.md"],
            [
                ("safetensors_vs_pickle", r"safetensors|\.ckpt|\.pt.{0,40}pickle|\.pkl"),
                ("sha256_weight_pin", r"SHA-256.{0,40}weight|weight.{0,40}hash|model.{0,30}pin"),
                ("mcp_prompt_injection", r"prompt[\s-]injection.{0,50}(?:MCP|asset|metadata)|untrusted.{0,30}MCP"),
                ("zero_secret_in_ai_prompts", r"(?:secret|PII|credential).{0,50}(?:prompt|MCP\s+log|\bLLM\b|\bAI\b\s+API)"),
            ],
        ),
        (
            "policy_publishing_provenance",
            [
                ".agents/skills/policy-analyst/SKILL.md",
                ".agents/skills/publishing-strategist/SKILL.md",
                ".agents/skills/asset-scraper/SKILL.md",
                "studio/ASSETS.md",
            ],
            [
                ("steam_jan_2026", r"Jan(?:uary)?\s*16,?\s*2026|Steam.{0,40}Jan(?:uary)?\s*2026|adult-only\s+Live-Gen"),
                ("eu_ai_act_art50_2026", r"Art(?:icle)?\.?\s*50.{0,50}(?:Aug(?:ust)?\s*2,?\s*2026|50\(4\)|15M)"),
                ("usco_part2_thaler", r"Thaler|USCO\s*Part\s*2|human_authorship_ledger"),
                ("short_desc_300_tags", r"300\s*char|15[\s-]tag"),
            ],
        ),
        (
            "release_ci_ops",
            [
                ".agents/skills/release-engineer/SKILL.md",
                ".agents/skills/ci-expert/SKILL.md",
                "studio/DEVOPS.md",
            ],
            [
                ("android_16kb_elf", r"16\s*KB.{0,30}ELF|16384"),
                ("steampipe_1mb", r"SteamPipe.{0,30}1\s*MB|1,048,576"),
                ("lgpl_static_link", [r"\bLGPL\b", r"STATIC_LINK"]),
                ("github_and_gitlab_ci", r"GitHub Actions|\.github/workflows"),
            ],
        ),
    ]
    score_c = 0.0
    ev_c: dict[str, Any] = {}
    for bname, paths, pats in buckets_c:
        frac, _, missing = _pattern_coverage(_collect_text_corpus(root, paths), pats)
        score_c += 1.0 * frac
        ev_c[bname] = {"pct": round(frac * 100, 1), "missing": missing}
    dim.probes.append(
        ProbeResult(
            id="d2.disciplines_ops_security_compliance",
            name="Disciplines: AI Supply-Chain Security, Policy/Pub, Release/CI",
            dimension="D2",
            score=round(score_c, 2),
            max_score=3.0,
            status=_status_for(score_c, 3.0),
            details="; ".join(f"{k}={v['pct']}%" for k, v in ev_c.items()),
            evidence=ev_c,
        )
    )

    voice_corpus = _collect_text_corpus(root, ["studio/VOICE.md", ".agents/skills/voice-director/SKILL.md", "GEMINI.md"])
    blocks_scratch = bool(re.search(r"status[\"']?\s*[:=]\s*[\"']scratch[\"']", voice_corpus))
    has_prod_ai_voice = bool(
        re.search(
            r"approved_synthetic|production_ai|ai_master|ai_production|ai_approved|"
            r"100%\s*AI[\s-]voice|AI[\s-]Voice\s+Production\s+Mode",
            voice_corpus,
            re.IGNORECASE,
        )
    )
    score_vdl = 1.5 if (blocks_scratch and has_prod_ai_voice) else 0.0
    dim.probes.append(
        ProbeResult(
            id="d2.deadlock_voice_scratch",
            name="No 100%-AI Voice Deadlock (scratch blocked + approved_synthetic supported)",
            dimension="D2",
            score=score_vdl,
            max_score=1.5,
            status=_status_for(score_vdl, 1.5),
            details=(
                "Sanctioned approved_synthetic / production_ai voice tier defined alongside scratch block"
                if score_vdl > 0
                else "ACTIVE DEADLOCK: hard-blocks TTS/scratch without a sanctioned 100%-AI voice tier"
            ),
            evidence={"blocks_scratch": blocks_scratch, "has_sanctioned_ai_tier": has_prod_ai_voice},
        )
    )

    asset_src = _read_text(root / "scripts/asset_pipeline.py")
    has_ai_flag = bool(re.search(r"--ai-generated|--ai-provenance", asset_src))
    has_ai_prov_fields = all(re.search(pat, asset_src) for pat in (r"model", r"seed", r"c2pa"))
    score_adl = 1.5 if (has_ai_flag and has_ai_prov_fields) else 0.0
    dim.probes.append(
        ProbeResult(
            id="d2.deadlock_ai_asset_provenance",
            name="No AI-Asset Deadlock (--ai-generated provenance mode)",
            dimension="D2",
            score=score_adl,
            max_score=1.5,
            status=_status_for(score_adl, 1.5),
            details=(
                "asset_pipeline.py supports --ai-generated structured provenance (model/seed/c2pa)"
                if score_adl > 0
                else "ACTIVE DEADLOCK: asset_pipeline.py hardcodes ai_generated=False on local ingest and lacks AI provenance mode"
            ),
            evidence={"has_ai_flag": has_ai_flag, "has_model_seed_c2pa": has_ai_prov_fields},
        )
    )

    writing_corpus = _collect_text_corpus(
        root, ["GEMINI.md", "PRODUCTION.md", ".agents/skills/narrative-designer/SKILL.md"]
    )
    has_autonomous_writing_mode = bool(
        re.search(
            r"ai_first_autonomous|hybrid_ai|Creative\s+Seed|"
            r"autonomous(?:[\s_-]+(?:ai|creative|writing|studio))?[\s_-]*mode|"
            r"owner[\s-]delegated|100%\s*AI\s+(?:autonomous|mode)",
            writing_corpus,
            re.IGNORECASE,
        )
    )
    score_wdl = 1.5 if has_autonomous_writing_mode else 0.0
    dim.probes.append(
        ProbeResult(
            id="d2.deadlock_writing_brief",
            name="No Owner Writing-Brief Deadlock (ai_first_autonomous / Creative Seed)",
            dimension="D2",
            score=score_wdl,
            max_score=1.5,
            status=_status_for(score_wdl, 1.5),
            details=(
                "Supports explicit ai_first_autonomous / Creative Seed mode alongside owner-directed mode"
                if score_wdl > 0
                else "ACTIVE DEADLOCK: unconditional writing-brief stall blocks 100%-AI narrative/voice runs"
            ),
            evidence={"has_autonomous_writing_mode": has_autonomous_writing_mode},
        )
    )

    engine_corpus = _collect_text_corpus(
        root,
        [
            "PRODUCTION.md",
            ".agents/skills/game-programmer/SKILL.md",
            ".agents/skills/level-designer/SKILL.md",
            ".agents/skills/qa-lead/SKILL.md",
            ".agents/skills/3d-model-design/SKILL.md",
            ".agents/skills/engine-harness-engineer/SKILL.md",
            ".agents/skills/autonomous-qa-engineer/SKILL.md",
        ],
    )
    eng_frac, eng_hit, eng_miss = _pattern_coverage(
        engine_corpus,
        [
            ("godot47_cli_tscn", [r"Godot\s*4\.7|\.tscn", r"--headless"]),
            ("godot_lsp_or_gut", r"GDScript\s*LSP|--check-only|\bGUT\b"),
            ("unity6_batchmode", r"-batchmode.{0,40}-nographics|-runTests"),
            ("unity_roslyn_mcp", r"\bRoslyn\b|Unity\s*MCP"),
            ("lavapipe_swiftshader_caveat", r"\bLavapipe\b|\bSwiftShader\b"),
        ],
    )
    score_eng = round(1.5 * eng_frac, 2)
    dim.probes.append(
        ProbeResult(
            id="d2.deadlock_engine_first_class",
            name="Godot 4.7 & Unity 6 First-Class Paths + Software-Rasterizer Caveat",
            dimension="D2",
            score=score_eng,
            max_score=1.5,
            status=_status_for(score_eng, 1.5),
            details=f"Matched {len(eng_hit)}/5 engine readiness checks (missing: {eng_miss})",
            evidence={"matched": eng_hit, "missing": eng_miss},
        )
    )

    return dim


def _probe_rig_pipeline(root: Path, tmp: Path) -> ProbeResult:
    script = root / "scripts/rig_pipeline.py"
    if not script.is_file():
        return ProbeResult("d3.rig_pipeline", "rig_pipeline.py Functional Probes", "D3", 0.0, 4.0, "missing_script", "scripts/rig_pipeline.py not found")

    rdir = tmp / "rig_probes"
    rdir.mkdir(parents=True, exist_ok=True)
    score = 0.0
    ev: dict[str, Any] = {}

    pole_glb = rdir / "pole_leak.glb"
    pole_glb.write_bytes(build_rigged_glb(bone_names=("root", "Pole_Knee_L")))
    p_pole = _run_py(script, ["validate", str(pole_glb), "--deform-only"])
    pole_caught = p_pole.returncode != 0
    ev["pole_knee_caught"] = pole_caught
    if pole_caught:
        score += 1.0

    split_glb = rdir / "slotted_split.glb"
    split_glb.write_bytes(build_rigged_glb(slotted_split_anim=True))
    p_split = _run_py(script, ["validate", str(split_glb), "--engine", "godot"])
    split_error = p_split.returncode != 0
    ev["slotted_001_error"] = split_error
    if split_error:
        score += 1.0

    meshopt_glb = rdir / "meshopt.glb"
    meshopt_glb.write_bytes(build_rigged_glb(meshopt_ext=True, meshopt_required=True))
    p_mg = _run_py(script, ["validate", str(meshopt_glb), "--engine", "godot"])
    p_ma = _run_py(script, ["validate", str(meshopt_glb), "--engine", "unity"])
    godot_blocked = p_mg.returncode != 0
    transparent_skip = False
    try:
        rep_ma = json.loads(p_ma.stdout)
        unver = rep_ma.get("summary", {}).get("unverified_checks") or rep_ma.get("summary", {}).get("skipped_checks") or []
        has_warn = bool(rep_ma.get("warnings")) and any(
            "meshopt" in w.lower() or "skip" in w.lower() or "unverified" in w.lower()
            for w in rep_ma["warnings"]
        )
        if p_ma.returncode == 0:
            transparent_skip = has_warn or bool(unver)
        elif unver:
            rig_mod = _load_module(script, "rig_pipe")
            rig_subs = _extract_subparsers(_discover_parser(rig_mod))
            val_opts = {o for a in rig_subs["validate"]._actions for o in a.option_strings} if "validate" in rig_subs else set()
            if "--allow-unverified-meshopt" in val_opts:
                p_allow = _run_py(script, ["validate", str(meshopt_glb), "--engine", "unity", "--allow-unverified-meshopt"])
                rep_allow = json.loads(p_allow.stdout) if p_allow.stdout.strip() else {}
                allow_unver = rep_allow.get("summary", {}).get("unverified_checks") or []
                allow_warn = bool(rep_allow.get("warnings"))
                transparent_skip = (p_allow.returncode == 0) and bool(allow_unver) and allow_warn
    except Exception:
        transparent_skip = False
    ev["meshopt_godot_blocked"] = godot_blocked
    ev["meshopt_unity_rc"] = p_ma.returncode
    ev["meshopt_skip_transparent"] = transparent_skip
    if godot_blocked:
        score += 0.5
    if transparent_skip:
        score += 0.5

    clean_glb = rdir / "clean_arkit52.glb"
    clean_glb.write_bytes(build_rigged_glb(include_arkit52=True))
    p_clean = _run_py(
        script,
        ["validate", str(clean_glb), "--require-skin", "--check-arkit52", "--engine", "godot"],
    )
    clean_ok = p_clean.returncode == 0
    ev["clean_arkit52_pass"] = clean_ok
    if clean_ok:
        score += 1.0

    return ProbeResult(
        id="d3.rig_pipeline",
        name="rig_pipeline.py Functional Probes (Pole_*, .001, Meshopt, ARKit52)",
        dimension="D3",
        score=round(score, 2),
        max_score=4.0,
        status=_status_for(score, 4.0),
        details=(
            f"pole={pole_caught}, slotted_001={split_error}, "
            f"meshopt_godot={godot_blocked}, meshopt_transparent={transparent_skip}, clean_arkit52={clean_ok}"
        ),
        evidence=ev,
    )


def _probe_asset_pipeline(root: Path, tmp: Path) -> ProbeResult:
    script = root / "scripts/asset_pipeline.py"
    if not script.is_file():
        return ProbeResult("d3.asset_pipeline", "asset_pipeline.py Functional Probes", "D3", 0.0, 4.0, "missing_script", "scripts/asset_pipeline.py not found")

    adir = tmp / "asset_probes"
    adir.mkdir(parents=True, exist_ok=True)
    score = 0.0
    ev: dict[str, Any] = {}

    p_prof = _run_py(script, ["profiles"])
    unified_game = False
    if p_prof.returncode == 0:
        try:
            profs = json.loads(p_prof.stdout)
            roots = {k: str(profs.get(k, {}).get("assets_root", "")) for k in ("godot", "unity", "unreal")}
            ev["engine_assets_roots"] = roots
            unified_game = all(r.startswith("game/") for r in roots.values())
        except Exception:
            pass
    if unified_game:
        score += 1.0

    proj_spdx = adir / "proj_spdx"
    src_glb = adir / "crate.glb"
    src_glb.write_bytes(build_rigged_glb())
    p_cc0 = _run_py(
        script,
        [
            "ingest-local", str(src_glb), "--id", "kenney:crate_01", "--type", "model",
            "--license", "CC0-1.0", "--author", "Kenney", "--engine", "godot",
            "--project-root", str(proj_spdx),
        ],
    )
    p_mit = _run_py(
        script,
        [
            "ingest-local", str(src_glb), "--id", "studio:icon_mit", "--type", "sprite",
            "--license", "MIT", "--author", "Studio", "--engine", "godot",
            "--project-root", str(proj_spdx),
        ],
    )
    p_gpl = _run_py(
        script,
        [
            "ingest-local", str(src_glb), "--id", "bad:gpl", "--type", "model",
            "--license", "GPL-3.0-only", "--author", "Bad", "--engine", "godot",
            "--project-root", str(proj_spdx),
        ],
    )
    p_ccby_con = _run_py(
        script,
        [
            "ingest-local", str(src_glb), "--id", "bad:ccby_con", "--type", "model",
            "--license", "CC-BY-4.0", "--author", "Author", "--engine", "godot",
            "--console-safe", "--project-root", str(proj_spdx),
        ],
    )
    p_ver_ok = _run_py(script, ["verify", "--project-root", str(proj_spdx)])
    notices_txt = _read_text(proj_spdx / "game/THIRD_PARTY_NOTICES.txt")
    staged_crate = proj_spdx / "game/assets/models/crate_01/crate.glb"
    tamper_caught = False
    if staged_crate.is_file():
        orig = staged_crate.read_bytes()
        staged_crate.write_bytes(b"TAMPERED")
        p_tamper = _run_py(script, ["verify", "--project-root", str(proj_spdx)])
        tamper_caught = p_tamper.returncode != 0
        staged_crate.write_bytes(orig)

    spdx_ok = (
        p_cc0.returncode == 0
        and p_mit.returncode == 0
        and p_gpl.returncode != 0
        and p_ccby_con.returncode != 0
        and p_ver_ok.returncode == 0
        and "studio:icon_mit" in notices_txt
        and tamper_caught
    )
    ev["spdx_gate_ok"] = spdx_ok
    if spdx_ok:
        score += 1.0

    import_nonfail = False
    if p_ver_ok.returncode == 0 and staged_crate.is_file():
        imp = staged_crate.with_name(staged_crate.name + ".import")
        uid = staged_crate.with_name(staged_crate.name + ".uid")
        imp.write_text('[remap]\nimporter="scene"\n', encoding="utf-8")
        uid.write_text("uid://benchmark0001\n", encoding="utf-8")
        p_with_imp = _run_py(script, ["verify", "--project-root", str(proj_spdx)])
        rogue = proj_spdx / "game/assets/models/rogue_untracked.glb"
        rogue.write_bytes(b"rogue")
        p_with_rogue = _run_py(script, ["verify", "--project-root", str(proj_spdx)])
        rogue.unlink(missing_ok=True)
        imp.unlink(missing_ok=True)
        uid.unlink(missing_ok=True)
        import_nonfail = (p_with_imp.returncode == 0) and (p_with_rogue.returncode != 0)
    ev["godot_import_nonfail"] = import_nonfail
    if import_nonfail:
        score += 1.0

    ai_prov_ok = False
    ai_redlist_blocked = False
    mod = _load_module(script, "asset_pipe")
    subs = _extract_subparsers(_discover_parser(mod))
    loc_sub = subs.get("ingest-local")
    ver_sub = subs.get("verify")
    if loc_sub is not None:
        opts = {o for a in loc_sub._actions for o in a.option_strings}
        if "--ai-generated" in opts:
            proj_ai = adir / "proj_ai"
            base_argv = [
                "ingest-local", str(src_glb), "--id", "ai:hero_01", "--type", "model",
                "--license", "CC0-1.0", "--author", "Studio AI", "--engine", "godot",
                "--project-root", str(proj_ai), "--ai-generated",
            ]
            model_flag = next((f for f in ("--generator-model", "--ai-model", "--model") if f in opts), None)
            if model_flag:
                base_argv.extend([model_flag, "trellis-2-mit"])
            for flag, val in (
                ("--ai-seed", "42"),
                ("--seed", "42"),
                ("--c2pa", "urn:uuid:11111111-2222-4333-8444-555555555555"),
                ("--c2pa-manifest", "urn:uuid:11111111-2222-4333-8444-555555555555"),
                ("--c2pa-sha256", _sha256_bytes(b"c2pa")),
                ("--license-snapshot-sha256", _sha256_bytes(b"cc0")),
            ):
                if flag in opts:
                    base_argv.extend([flag, val])
            p_ai_in = _run_py(script, base_argv)
            ver_opts = {o for a in ver_sub._actions for o in a.option_strings} if ver_sub else set()
            ver_argv = ["verify", "--project-root", str(proj_ai)]
            if "--mode" in ver_opts:
                ver_argv.extend(["--mode", "ai_first_autonomous"])
            elif "--allow-ai" in ver_opts:
                ver_argv.append("--allow-ai")
            p_ai_ver = _run_py(script, ver_argv)
            manifest_text = _read_text(proj_ai / "game/assets/manifest.spdx.json")
            has_model_logged = "trellis-2-mit" in manifest_text.lower()
            ai_prov_ok = (
                p_ai_in.returncode == 0
                and p_ai_ver.returncode == 0
                and '"ai_generated": true' in manifest_text.lower()
                and (has_model_logged or not model_flag)
            )
            if model_flag:
                proj_bad_ai = adir / "proj_bad_ai"
                bad_argv = [
                    "ingest-local", str(src_glb), "--id", "ai:bad_nc", "--type", "model",
                    "--license", "CC0-1.0", "--author", "Bad", "--engine", "godot",
                    "--project-root", str(proj_bad_ai), "--ai-generated",
                    model_flag, "FLUX.1 Kontext [dev]",
                ]
                p_nc = _run_py(script, bad_argv)
                if p_nc.returncode == 0:
                    p_nc_ver = _run_py(script, ["verify", "--project-root", str(proj_bad_ai)] + (["--allow-ai"] if "--allow-ai" in ver_opts else []))
                    ai_redlist_blocked = p_nc_ver.returncode != 0
                else:
                    ai_redlist_blocked = True
    ev["ai_generated_provenance_ok"] = ai_prov_ok
    ev["ai_redlist_blocked"] = ai_redlist_blocked
    if ai_prov_ok and ai_redlist_blocked:
        score += 1.0
    elif ai_prov_ok:
        score += 0.6

    return ProbeResult(
        id="d3.asset_pipeline",
        name="asset_pipeline.py Functional Probes (game/, AI-Prov+NC, .import/.uid, SPDX)",
        dimension="D3",
        score=round(score, 2),
        max_score=4.0,
        status=_status_for(score, 4.0),
        details=(
            f"unified_game={unified_game}, ai_prov={ai_prov_ok}, ai_redlist={ai_redlist_blocked}, "
            f"godot_import={import_nonfail}, spdx_tamper={spdx_ok}"
        ),
        evidence=ev,
    )


def _extract_template_envelope_keys_and_validate(root: Path, tp_mod: Any) -> dict[str, dict[str, Any]]:
    res_dir = root / ".agents/skills/telemetry-analyst/resources"
    out: dict[str, dict[str, Any]] = {}

    sample_values: dict[str, Any] = {
        "schema_version": "1.0.0",
        "event_id": "11111111-2222-4333-8444-555555555555",
        "event_name": "ftue.step.complete",
        "session_id": "s_abcdef0123456789abcdef01",
        "player_hash": "anon_session:s_abcdef0123456789abcdef01",
        "event_seq": 0,
        "session_mono_ms": 120,
        "batch_sent_mono_ms": 200,
        "client_ts_ms": 1760000000000,
        "build_sha": "a1b2c3d4",
        "platform": "windows",
        "engine": "godot4",
        "ruleset_rev": "0.1.0",
        "consent_tier": "consented_analytics",
        "source_trust": "c2s_unattested",
        "priority": 1,
        "client_dropped_events_total": 0,
        "payload": {"step_id": "boot", "step_index": 0, "duration_ms": 500},
    }

    ue_txt = _read_text(res_dir / "unreal_telemetry_subsystem.h")
    ue_has_uclass = bool(re.search(r"\bUCLASS\s*\(", ue_txt)) and ("GENERATED_BODY()" in ue_txt)
    ue_envelope_errs: list[str] = ["template missing"]
    if ue_txt:
        m_emit_fn = re.search(r"void\s+EmitEvent\s*\(.*?(?=\n\s*void\s+|\nprivate:|\Z)", ue_txt, re.DOTALL)
        emit_body = m_emit_fn.group(0) if m_emit_fn else ue_txt
        m_printf = re.search(r"FString::Printf\s*\((.*?)\)\s*;", emit_body, re.DOTALL)
        if m_printf:
            lits = re.findall(r'TEXT\("((?:[^"\\]|\\.)*)"\)', m_printf.group(1))
            if not lits:
                lits = re.findall(r'"((?:[^"\\]|\\.)*)"', m_printf.group(1))
            fmt_str = "".join(lits).replace('\\"', '"').replace("\\n", "").strip()
            top_keys = re.findall(r'"([a-z0-9_]+)"\s*:', fmt_str)
            ev_ue = {k: sample_values.get(k, 0) for k in top_keys}
            ev_ue["engine"] = "unreal5"
            ue_envelope_errs = tp_mod.validate_event(ev_ue)
        else:
            ue_envelope_errs = ["could not parse EmitEvent JSON format"]
    out["unreal"] = {
        "uclass_macro": ue_has_uclass,
        "envelope_errors": ue_envelope_errs,
        "envelope_valid": len(ue_envelope_errs) == 0,
    }

    un_txt = _read_text(res_dir / "unity_telemetry_client.cs")
    un_session_auth = "/v1/telemetry/session" in un_txt
    un_bg_gzip = bool(re.search(r"BackgroundThreadAsync|Task\.Run|ThreadPool", un_txt))
    un_401_refresh = bool(re.search(r"(?:responseCode|statusCode|code)\s*==\s*401.{0,220}_bearerToken", un_txt, re.DOTALL))
    un_bad_batch_mono = bool(re.search(r'\\"batch_sent_mono_ms\\":\{monoMs\}', un_txt))
    un_envelope_errs: list[str] = ["template missing"]
    if un_txt:
        m_emit = re.search(r"EmitJsonPayload.*?_pendingLines\.Add", un_txt, re.DOTALL)
        if m_emit:
            top_keys = re.findall(r'\\"([a-z0-9_]+)\\"\s*:', m_emit.group(0))
            ev_un = {k: sample_values.get(k, 0) for k in top_keys}
            ev_un["engine"] = "unity6"
            un_envelope_errs = tp_mod.validate_event(ev_un)
        else:
            un_envelope_errs = ["could not parse EmitJsonPayload JSON"]
    out["unity"] = {
        "session_auth": un_session_auth,
        "bg_thread_gzip": un_bg_gzip,
        "refresh_401": un_401_refresh,
        "no_hardcoded_batch_mono": not un_bad_batch_mono,
        "envelope_errors": un_envelope_errs,
        "envelope_valid": len(un_envelope_errs) == 0,
    }

    gd_txt = _read_text(res_dir / "godot_telemetry_client.gd")
    gd_envelope_errs: list[str] = ["template missing"]
    if gd_txt:
        m_ev = re.search(r"var\s+ev\s*:=\s*\{(.*?)\}", gd_txt, re.DOTALL)
        if m_ev:
            top_keys = re.findall(r'"([a-z0-9_]+)"\s*:', m_ev.group(1))
            if "batch_sent_mono_ms" in gd_txt:
                top_keys.append("batch_sent_mono_ms")
            ev_gd = {k: sample_values.get(k, 0) for k in top_keys}
            ev_gd["engine"] = "godot4"
            gd_envelope_errs = tp_mod.validate_event(ev_gd)
        else:
            gd_envelope_errs = ["could not parse emit_event dict"]
    m_batch_cb = re.search(r"func\s+_on_batch_completed.*?(?=\nfunc\s+|\Z)", gd_txt, re.DOTALL)
    cb_body = m_batch_cb.group(0) if m_batch_cb else ""
    gd_5xx_spool = (
        bool(re.search(r"500|>= ?500|response_code\s*==\s*0|RESULT_SUCCESS", cb_body))
        and ("_write_spool" in cb_body or "spool" in cb_body.lower())
        and (not re.search(r"response_code\s*==\s*(?:400|413|422).*?_write_spool", cb_body))
    )
    gd_spool_replay = bool(re.search(r"replay|drain\w*spool|flush_spool|read_spool", gd_txt, re.IGNORECASE)) and (
        "get_file_as_bytes" in gd_txt or "FileAccess.READ" in gd_txt
    )
    out["godot"] = {
        "5xx_spool_preserve": gd_5xx_spool,
        "spool_replay": gd_spool_replay,
        "envelope_errors": gd_envelope_errs,
        "envelope_valid": len(gd_envelope_errs) == 0,
    }

    web_txt = _read_text(res_dir / "web_telemetry_client.ts")
    cf_txt = _read_text(res_dir / "cloudflare_worker.mjs")
    web_envelope_errs: list[str] = ["template missing"]
    if web_txt:
        m_wev = re.search(r"const\s+ev\s*=\s*\{(.*?)\};", web_txt, re.DOTALL)
        if m_wev:
            top_keys = re.findall(r"^\s*([a-z0-9_]+)\s*[:,]", m_wev.group(1), re.MULTILINE)
            ev_web = {k: sample_values.get(k, 0) for k in top_keys}
            ev_web["platform"] = "web"
            ev_web["engine"] = "web_ts"
            web_envelope_errs = tp_mod.validate_event(ev_web)
        else:
            web_envelope_errs = ["could not parse web emit object"]
    cf_cors = (
        ("OPTIONS" in cf_txt)
        and ("Access-Control-Allow-Origin" in cf_txt)
        and ("Access-Control-Allow-Headers" in cf_txt)
    )
    cf_min_bytes_ratio = bool(
        re.search(r"(?:total|uncompressed)\s*>=?\s*(?:65536|32768|16384|64\s*\*\s*1024)", cf_txt)
        or (
            re.search(r"(?:total|uncompressed)\s*>=?\s*(?:ZIP_RATIO_MIN_BYTES|MIN_[A-Z_]*RATIO[A-Z_]*|MIN_GZIP[A-Z_]*)", cf_txt)
            and re.search(r"(?:ZIP_RATIO_MIN_BYTES|MIN_[A-Z_]*RATIO[A-Z_]*|MIN_GZIP[A-Z_]*)\s*=\s*(?:65536|32768|16384|64\s*\*\s*1024)", cf_txt)
        )
    )
    cf_s2s_firewall = "economy.ledger.mutation" in cf_txt and "s2s_ledger" in cf_txt
    out["web_worker"] = {
        "envelope_errors": web_envelope_errs,
        "envelope_valid": len(web_envelope_errs) == 0,
        "worker_cors": cf_cors,
        "worker_gzip_min_bytes": cf_min_bytes_ratio,
        "worker_s2s_firewall": cf_s2s_firewall,
    }
    return out


def _probe_telemetry_pipeline(root: Path, tmp: Path) -> ProbeResult:
    script = root / "scripts/telemetry_pipeline.py"
    if not script.is_file():
        return ProbeResult("d3.telemetry_pipeline", "telemetry_pipeline.py & Cross-Engine Template Probes", "D3", 0.0, 5.0, "missing_script", "scripts/telemetry_pipeline.py not found")

    tdir = tmp / "telemetry_probes"
    tdir.mkdir(parents=True, exist_ok=True)
    score = 0.0
    ev: dict[str, Any] = {}

    sim_file = tdir / "sim.jsonl"
    p_sim = _run_py(script, ["simulate", "--output", str(sim_file), "--players", "40", "--seed", "7"])
    p_val = _run_py(script, ["validate", str(sim_file)])
    p_ana = _run_py(script, ["analyze", str(sim_file), "--enforce-guardrails"])
    bad_file = tdir / "bad.jsonl"
    first_ev = json.loads(sim_file.read_text(encoding="utf-8").splitlines()[0]) if sim_file.is_file() else {}
    pii_ev = dict(first_ev, payload={"email": "player@example.com"})
    c2s_econ = dict(
        first_ev,
        event_name="economy.ledger.mutation",
        source_trust="c2s_attested",
        payload={
            "currency_id": "gold", "flow_type": "faucet", "amount": 50,
            "balance_after": 50, "reason_code": "drop", "txn_uuid_v7": "11111111-2222-4333-8444-555555555555",
        },
    )
    bad_file.write_text(json.dumps(pii_ev) + "\n" + json.dumps(c2s_econ) + "\n", encoding="utf-8")
    p_bad = _run_py(script, ["validate", str(bad_file)])
    core_ok = p_sim.returncode == 0 and p_val.returncode == 0 and p_ana.returncode == 0 and p_bad.returncode != 0
    ev["core_cli_pii_s2s_ok"] = core_ok
    if core_ok:
        score += 1.0

    p_pq = _run_py(script, ["analyze", "events/dt=*/events_*.parquet", "--emit-duckdb-sql"])
    p_jl = _run_py(script, ["analyze", "events/dt=*/events_*.jsonl", "--emit-duckdb-sql"])
    pq_ok = p_pq.returncode == 0 and "read_parquet(" in p_pq.stdout and "read_json_auto(" not in p_pq.stdout
    jl_ok = p_jl.returncode == 0 and "read_json_auto(" in p_jl.stdout
    ev["duckdb_read_parquet_ok"] = pq_ok
    ev["duckdb_read_json_ok"] = jl_ok
    if pq_ok and jl_ok:
        score += 1.0
    elif pq_ok:
        score += 0.75

    tp_mod = _load_module(script, "telemetry_pipe")
    if tp_mod is not None and hasattr(tp_mod, "validate_event"):
        tpl = _extract_template_envelope_keys_and_validate(root, tp_mod)
        ev["templates"] = tpl
        ue = tpl["unreal"]
        if ue["envelope_valid"]:
            score += 0.4
        if ue["uclass_macro"]:
            score += 0.35
        un = tpl["unity"]
        if un["envelope_valid"]:
            score += 0.2
        if un["session_auth"]:
            score += 0.2
        if un["bg_thread_gzip"] and un["refresh_401"]:
            score += 0.2
        if un["no_hardcoded_batch_mono"]:
            score += 0.15
        gd = tpl["godot"]
        if gd["envelope_valid"]:
            score += 0.25
        if gd["5xx_spool_preserve"]:
            score += 0.25
        if gd["spool_replay"]:
            score += 0.25
        ww = tpl["web_worker"]
        if ww["envelope_valid"]:
            score += 0.25
        if ww["worker_cors"]:
            score += 0.2
        if ww["worker_gzip_min_bytes"]:
            score += 0.15
        if ww["worker_s2s_firewall"]:
            score += 0.15

    return ProbeResult(
        id="d3.telemetry_pipeline",
        name="telemetry_pipeline.py & Cross-Engine Template Validation",
        dimension="D3",
        score=round(score, 2),
        max_score=5.0,
        status=_status_for(score, 5.0),
        details=(
            f"core={core_ok}, duckdb_parquet={pq_ok}, "
            f"ue_valid={ev.get('templates', {}).get('unreal', {}).get('envelope_valid')}, "
            f"unity_auth={ev.get('templates', {}).get('unity', {}).get('session_auth')}, "
            f"godot_5xx={ev.get('templates', {}).get('godot', {}).get('5xx_spool_preserve')}, "
            f"worker_cors={ev.get('templates', {}).get('web_worker', {}).get('worker_cors')}"
        ),
        evidence=ev,
    )


def _probe_visual_pipeline(root: Path, tmp: Path) -> ProbeResult:
    script = root / "scripts/visual_pipeline.py"
    if not script.is_file():
        return ProbeResult("d3.visual_pipeline", "visual_pipeline.py (Steam 2x, PBR/Contrast, LUT, SVG/Sprite)", "D3", 0.0, 3.0, "missing_script", "scripts/visual_pipeline.py not present yet (graceful 0)")

    vdir = tmp / "visual_probes"
    vdir.mkdir(parents=True, exist_ok=True)
    mod = _load_module(script, "visual_pipe")
    subs = _extract_subparsers(_discover_parser(mod))
    score = 0.0
    ev: dict[str, Any] = {"subcommands": sorted(subs.keys())}

    cap_ok = vdir / "header_920x430.png"
    cap_bad = vdir / "header_460x215.png"
    cap_ok.write_bytes(build_solid_png(920, 430, (60, 120, 180)))
    cap_bad.write_bytes(build_solid_png(460, 215, (60, 120, 180)))
    ok1a, d1a = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["capsule", "audit-image", "image", "steam"], fn_keywords=["capsule", "image", "steam"],
        good_target=cap_ok, bad_target=cap_bad,
        good_flags={"--capsule-slot": "header", "--slot": "header", "--type": "header", "--kind": "header"},
        bad_flags={"--capsule-slot": "header", "--slot": "header", "--type": "header", "--kind": "header"},
    )
    logo_ok = vdir / "library_logo_1280x720.png"
    logo_bad = vdir / "library_logo_opaque_1280x720.png"
    logo_ok.write_bytes(build_solid_png(1280, 720, (200, 200, 200, 255), secondary_band_color=(0, 0, 0, 0)))
    logo_bad.write_bytes(build_solid_png(1280, 720, (200, 200, 200)))
    ok1b, d1b = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["capsule", "audit-image", "logo", "image", "steam"], fn_keywords=["capsule", "logo", "image", "steam"],
        good_target=logo_ok, bad_target=logo_bad,
        good_flags={"--capsule-slot": "logo", "--slot": "logo", "--type": "logo", "--kind": "library_logo"},
        bad_flags={"--capsule-slot": "logo", "--slot": "logo", "--type": "logo", "--kind": "library_logo"},
    )
    ev["capsule_header"] = d1a
    ev["capsule_logo_rgba"] = d1b
    if ok1a:
        score += 0.50
    if ok1b:
        score += 0.25

    pbr_ok = vdir / "pbr_ok.png"
    pbr_bad_srgb = vdir / "pbr_crushed.png"
    pbr_bad_contrast = vdir / "pbr_low_contrast.png"
    pbr_ok.write_bytes(build_solid_png(32, 32, (220, 220, 220), secondary_band_color=(60, 60, 60)))
    pbr_bad_srgb.write_bytes(build_solid_png(32, 32, (8, 8, 8), secondary_band_color=(253, 253, 253)))
    pbr_bad_contrast.write_bytes(build_solid_png(32, 32, (130, 130, 130), secondary_band_color=(110, 110, 110)))
    ok2a, d2a = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["pbr", "albedo", "audit-image", "image", "srgb"], fn_keywords=["pbr", "albedo", "image", "srgb"],
        good_target=pbr_ok, bad_target=pbr_bad_srgb,
        good_flags={"--check-pbr-albedo": True}, bad_flags={"--check-pbr-albedo": True},
    )
    ok2b, d2b = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["contrast", "luminance", "audit-image", "image", "pbr"], fn_keywords=["contrast", "luminance", "image", "pbr"],
        good_target=pbr_ok, bad_target=pbr_bad_contrast,
        good_flags={"--check-contrast": True}, bad_flags={"--check-contrast": True},
    )
    ev["pbr_srgb"] = d2a
    ev["pbr_contrast"] = d2b
    if ok2a:
        score += 0.40
    if ok2b:
        score += 0.35

    lut_ok = vdir / "neutral.cube"
    lut_bad = vdir / "corrupt.cube"
    lut_ok.write_text(build_cube_lut(corrupt=False), encoding="utf-8")
    lut_bad.write_text(build_cube_lut(corrupt=True), encoding="utf-8")
    ok3, d3 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["lut", "cube"], fn_keywords=["lut", "cube"],
        good_target=lut_ok, bad_target=lut_bad,
    )
    ev["lut"] = d3
    if ok3:
        score += 0.75

    svg_ok = vdir / "icon_clean.svg"
    svg_bad = vdir / "icon_fake_raster.svg"
    svg_ok.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M2 2h20v20H2z"/></svg>\n', encoding="utf-8")
    svg_bad.write_text('<svg xmlns="http://www.w3.org/2000/svg"><image href="data:image/png;base64,iVBORw0KGgo="/><script>alert(1)</script></svg>\n', encoding="utf-8")
    ok4a, d4a = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["svg", "vector"], fn_keywords=["svg", "vector"],
        good_target=svg_ok, bad_target=svg_bad,
    )
    px_ok = vdir / "sprite_clean.png"
    px_bad = vdir / "sprite_halo.png"
    px_ok.write_bytes(build_solid_png(16, 16, (100, 140, 180, 255), secondary_band_color=(0, 0, 0, 0)))
    px_bad.write_bytes(build_solid_png(16, 16, (100, 140, 180, 128)))
    ok4b, d4b = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["sprite", "pixel", "mixel", "halo"], fn_keywords=["sprite", "pixel", "mixel", "halo"],
        good_target=px_ok, bad_target=px_bad,
    )
    ev["svg"] = d4a
    ev["pixel_halo"] = d4b
    if ok4a:
        score += 0.40
    if ok4b:
        score += 0.35

    return ProbeResult(
        id="d3.visual_pipeline",
        name="visual_pipeline.py (Steam 2x+RGBA, PBR/Contrast, LUT, SVG/Pixel)",
        dimension="D3",
        score=round(score, 2),
        max_score=3.0,
        status=_status_for(score, 3.0),
        details=f"cap={ok1a}, logo={ok1b}, srgb={ok2a}, contrast={ok2b}, lut={ok3}, svg={ok4a}, pixel={ok4b}",
        evidence=ev,
    )


def _probe_voice_audio_pipeline(root: Path, tmp: Path) -> ProbeResult:
    script = root / "scripts/voice_audio_pipeline.py"
    if not script.is_file():
        return ProbeResult("d3.voice_audio_pipeline", "voice_audio_pipeline.py (-24 LKFS, Phase, AI-Voice, Viseme/BPM)", "D3", 0.0, 3.0, "missing_script", "scripts/voice_audio_pipeline.py not present yet (graceful 0)")

    audir = tmp / "audio_probes"
    audir.mkdir(parents=True, exist_ok=True)
    mod = _load_module(script, "voice_audio_pipe")
    subs = _extract_subparsers(_discover_parser(mod))
    score = 0.0
    ev: dict[str, Any] = {"subcommands": sorted(subs.keys())}

    wav_ok = build_wav_sine(audir / "vo_24lkfs.wav", duration_s=1.0, channels=1, amplitude=0.0966)
    wav_hot = build_wav_sine(audir / "vo_hot_clip.wav", duration_s=1.0, channels=1, amplitude=0.99)
    wav_loud_noclip = build_wav_sine(audir / "vo_loud_noclip.wav", duration_s=1.0, channels=1, amplitude=0.48)
    ok1_clip, d1_clip = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["loudness", "wav", "audio", "mix", "check"],
        fn_keywords=["loudness", "wav", "audio", "ebur", "lkfs"],
        good_target=wav_ok, bad_target=wav_hot,
    )
    ok1_noclip, d1_noclip = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["loudness", "wav", "audio", "mix", "check"],
        fn_keywords=["loudness", "wav", "audio", "ebur", "lkfs"],
        good_target=wav_ok, bad_target=wav_loud_noclip,
    )
    ev["loudness_clip"] = d1_clip
    ev["loudness_noclip_overloud"] = d1_noclip
    if ok1_clip and ok1_noclip:
        score += 0.75
    elif ok1_clip:
        score += 0.25

    st_ok = build_wav_sine(audir / "stereo_inphase.wav", duration_s=1.0, channels=2, amplitude=0.0683, antiphase=False)
    st_bad = build_wav_sine(audir / "stereo_antiphase.wav", duration_s=1.0, channels=2, amplitude=0.0683, antiphase=True)
    ok2, d2 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["phase", "stereo", "audio", "wav", "mix"],
        fn_keywords=["phase", "correlation", "audio", "wav"],
        good_target=st_ok, bad_target=st_bad,
    )
    ev["phase"] = d2
    if ok2:
        score += 0.75

    def _voice_manifest_doc(status_val: str) -> dict[str, Any]:
        return {
            "schema_version": "1.0.0",
            "lines": [
                {
                    "character_id": "npc_01",
                    "line_id": "dlg.intro.001",
                    "script_rev": "1",
                    "locale": "en-US",
                    "performer_id": "ai_parametric_01",
                    "take": 1,
                    "sync_mode": "strict_sync",
                    "rights_id": "rights_ai_parametric_01",
                    "transcript": "Systems online.",
                    "duration_ms": 1200,
                    "source_duration_ms": 1200,
                    "loudness_lkfs": -24.0,
                    "status": status_val,
                    "generator_model": "qwen3-tts",
                    "c2pa_signed": True,
                    "ai_provenance": {
                        "model": "qwen3-tts",
                        "rights_id": "rights_ai_parametric_01",
                        "c2pa": "urn:uuid:11111111-2222-4333-8444-555555555555",
                        "wer": 0.01,
                        "speaker_sim": 0.92,
                    },
                }
            ],
        }

    vm_bad = audir / "voice_manifest_scratch.json"
    vm_bad.write_text(json.dumps(_voice_manifest_doc("scratch"), indent=2), encoding="utf-8")
    ok3 = False
    d3: dict[str, Any] = {}
    for ok_status in ("approved_synthetic", "production_ai"):
        vm_ok = audir / f"voice_manifest_{ok_status}.json"
        vm_ok.write_text(json.dumps(_voice_manifest_doc(ok_status), indent=2), encoding="utf-8")
        ok3, d3 = _run_discriminating_probe(
            script, mod, subs,
            subcmd_keywords=["validate-manifest", "voice", "manifest", "dub"],
            fn_keywords=["voice", "manifest", "dub"],
            good_target=vm_ok, bad_target=vm_bad,
        )
        if ok3:
            d3["accepted_status"] = ok_status
            break
    ev["voice_manifest"] = d3
    if ok3:
        score += 0.75

    vis_ok = audir / "viseme_ok.json"
    vis_bad = audir / "viseme_lag.json"
    vis_ok.write_text(
        json.dumps({"line_id": "dlg.intro.001", "offset_ms": 15.0, "source_duration_ms": 1200, "dub_duration_ms": 1260, "frames": [{"time_ms": 0, "jawOpen": 0.1}, {"time_ms": 100, "jawOpen": 0.7}]}),
        encoding="utf-8",
    )
    vis_bad.write_text(
        json.dumps({"line_id": "dlg.intro.001", "offset_ms": -210.0, "source_duration_ms": 1200, "dub_duration_ms": 1560, "frames": [{"time_ms": 0, "jawOpen": 0.1}]}),
        encoding="utf-8",
    )
    ok4a, d4a = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["viseme", "lipsync", "sync", "dub"],
        fn_keywords=["viseme", "lipsync", "sync", "dub"],
        good_target=vis_ok, bad_target=vis_bad,
    )
    loop_ok = build_wav_sine(audir / "loop_120bpm_1bar.wav", duration_s=2.0, channels=2, amplitude=0.0683)
    loop_bad = build_wav_sine(audir / "loop_120bpm_drift.wav", duration_s=2.317, channels=2, amplitude=0.0683)
    ok4b, d4b = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["loop", "bpm", "music", "bar"],
        fn_keywords=["loop", "bpm", "music", "bar"],
        good_target=loop_ok, bad_target=loop_bad,
        good_flags={"--bpm": 120}, bad_flags={"--bpm": 120},
    )
    ev["viseme_dub"] = d4a
    ev["bpm_loop"] = d4b
    if ok4a:
        score += 0.40
    if ok4b:
        score += 0.35

    return ProbeResult(
        id="d3.voice_audio_pipeline",
        name="voice_audio_pipeline.py (-24 LKFS, Phase, AI-Voice, Viseme, BPM)",
        dimension="D3",
        score=round(score, 2),
        max_score=3.0,
        status=_status_for(score, 3.0),
        details=f"loud_clip={ok1_clip}, loud_noclip={ok1_noclip}, phase={ok2}, voice={ok3}, viseme={ok4a}, bpm={ok4b}",
        evidence=ev,
    )


def _probe_shader_vfx_pipeline(root: Path, tmp: Path) -> ProbeResult:
    script = root / "scripts/shader_vfx_pipeline.py"
    if not script.is_file():
        return ProbeResult("d3.shader_vfx_pipeline", "shader_vfx_pipeline.py (BT.1702-3 PSE + Isoluminant Red + TBDR)", "D3", 0.0, 2.5, "missing_script", "scripts/shader_vfx_pipeline.py not present yet (graceful 0)")

    sdir = tmp / "vfx_probes"
    sdir.mkdir(parents=True, exist_ok=True)
    mod = _load_module(script, "shader_vfx_pipe")
    subs = _extract_subparsers(_discover_parser(mod))
    score = 0.0
    ev: dict[str, Any] = {"subcommands": sorted(subs.keys())}

    fps = 60
    safe_2hz = [
        {
            "t_s": i / fps,
            "r": 200 if (i // 15) % 2 == 0 else 60,
            "g": 200 if (i // 15) % 2 == 0 else 60,
            "b": 200 if (i // 15) % 2 == 0 else 60,
            "area_frac": 0.5,
        }
        for i in range(60)
    ]
    lum_4hz = [
        {
            "t_s": i / fps,
            "r": 240 if (i // 7) % 2 == 0 else 20,
            "g": 240 if (i // 7) % 2 == 0 else 20,
            "b": 240 if (i // 7) % 2 == 0 else 20,
            "area_frac": 0.5,
        }
        for i in range(60)
    ]
    red_4hz_isolum = [
        {
            "t_s": i / fps,
            "r": 220 if (i // 7) % 2 == 0 else 109,
            "g": 10 if (i // 7) % 2 == 0 else 109,
            "b": 10 if (i // 7) % 2 == 0 else 109,
            "area_frac": 0.5,
        }
        for i in range(60)
    ]
    pse_ok = sdir / "pse_safe_2hz.json"
    pse_lum_bad = sdir / "pse_4hz_lum.json"
    pse_red_bad = sdir / "pse_4hz_isolum_red.json"
    pse_ok.write_text(json.dumps({"fps": fps, "frames": safe_2hz}), encoding="utf-8")
    pse_lum_bad.write_text(json.dumps({"fps": fps, "frames": lum_4hz}), encoding="utf-8")
    pse_red_bad.write_text(json.dumps({"fps": fps, "frames": red_4hz_isolum}), encoding="utf-8")

    ok1, d1 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["pse", "flash", "bt1702", "iris"],
        fn_keywords=["pse", "flash", "bt1702"],
        good_target=pse_ok, bad_target=pse_lum_bad,
    )
    ev["pse_luminance"] = d1
    if ok1:
        score += 1.0

    ok2, d2 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["pse", "flash", "bt1702", "iris"],
        fn_keywords=["pse", "flash", "bt1702"],
        good_target=pse_ok, bad_target=pse_red_bad,
    )
    ev["pse_isoluminant_red"] = d2
    if ok2:
        score += 0.5

    sh_ok = sdir / "clean_opaque.gdshader"
    sh_bad = sdir / "bad_tbdr_discard.gdshader"
    sh_ok.write_text("shader_type spatial;\nvoid fragment() { ALBEDO = vec3(0.5, 0.5, 0.5); }\n", encoding="utf-8")
    sh_bad.write_text("shader_type spatial;\nvoid fragment() { if (UV.x < 0.5) discard; ALBEDO = vec3(float(FRAME_COUNT)); }\n", encoding="utf-8")
    ok3, d3 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["shader", "tbdr", "lint"],
        fn_keywords=["shader", "tbdr", "lint"],
        good_target=sh_ok, bad_target=sh_bad,
    )
    ev["tbdr_shader_lint"] = d3
    if ok3:
        score += 1.0

    return ProbeResult(
        id="d3.shader_vfx_pipeline",
        name="shader_vfx_pipeline.py (BT.1702-3 PSE + Isoluminant Red + TBDR)",
        dimension="D3",
        score=round(score, 2),
        max_score=2.5,
        status=_status_for(score, 2.5),
        details=f"pse_lum={ok1}, pse_isolum_red={ok2}, tbdr_lint={ok3}",
        evidence=ev,
    )


def _probe_engine_qa_pipeline(root: Path, tmp: Path) -> ProbeResult:
    script = root / "scripts/engine_qa_pipeline.py"
    if not script.is_file():
        return ProbeResult("d3.engine_qa_pipeline", "engine_qa_pipeline.py (Gate, Focus, SSIM/Glitch, PCG/3Cs/Netcode)", "D3", 0.0, 3.0, "missing_script", "scripts/engine_qa_pipeline.py not present yet (graceful 0)")

    qdir = tmp / "qa_probes"
    qdir.mkdir(parents=True, exist_ok=True)
    mod = _load_module(script, "engine_qa_pipe")
    subs = _extract_subparsers(_discover_parser(mod))
    score = 0.0
    ev: dict[str, Any] = {"subcommands": sorted(subs.keys())}

    art_a = qdir / "rig_art.json"
    art_a.write_text('{"ok": true}\n', encoding="utf-8")
    gate_ok = qdir / "gate_verified.json"
    gate_bad = qdir / "gate_prose_only.json"
    gate_ok.write_text(
        json.dumps({
            "milestone": "M3",
            "commit_sha": "5f49ba1",
            "evidence_hashes": {"rig": _sha256_file(art_a)},
            "checks": [{"id": "rig", "passed": True, "exit_code": 0, "artifact_path": str(art_a), "sha256": _sha256_file(art_a)}],
            "metrics": {"fps_p95_ms": 14.2, "ssim": 0.98},
        }),
        encoding="utf-8",
    )
    gate_bad.write_text(json.dumps({"milestone": "M3", "summary": "Looks great to me!", "checks": []}), encoding="utf-8")
    ok1, d1 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-gate", "gate", "milestone", "verdict"],
        fn_keywords=["gate", "milestone", "verdict"],
        good_target=gate_ok, bad_target=gate_bad,
    )
    ev["default_fail_gate"] = d1
    if ok1:
        score += 0.75

    fg_ok = qdir / "focus_ok.json"
    fg_bad = qdir / "focus_trap.json"
    fg_ok.write_text(
        json.dumps({
            "entry": "btn_play",
            "exit_nodes": ["btn_back"],
            "nodes": {
                "btn_play": {"down": "btn_opts", "right": "btn_back"},
                "btn_opts": {"up": "btn_play", "down": "btn_back"},
                "btn_back": {"up": "btn_opts", "left": "btn_play"},
            },
        }),
        encoding="utf-8",
    )
    fg_bad.write_text(
        json.dumps({
            "entry": "btn_play",
            "exit_nodes": ["btn_back"],
            "nodes": {
                "btn_play": {"down": "trap_a"},
                "trap_a": {"down": "trap_b"},
                "trap_b": {"up": "trap_a"},
                "btn_back": {},
            },
        }),
        encoding="utf-8",
    )
    ok2, d2 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-focus-graph", "focus", "dpad", "nav", "ui"],
        fn_keywords=["focus", "dpad", "focus_graph"],
        good_target=fg_ok, bad_target=fg_bad,
    )
    ev["focus_graph"] = d2
    if ok2:
        score += 0.75

    frames_ok_dir = qdir / "frames_ok"
    frames_black_dir = qdir / "frames_black"
    frames_glitch_dir = qdir / "frames_glitch"
    frames_ok_dir.mkdir()
    frames_black_dir.mkdir()
    frames_glitch_dir.mkdir()
    for i in range(4):
        (frames_ok_dir / f"f{i:02d}.ppm").write_bytes(build_ppm(16, 16, (80 + i * 8, 100 + i * 4, 120)))
        (frames_black_dir / f"f{i:02d}.ppm").write_bytes(build_ppm(16, 16, (0, 0, 0)))
        rgb = (255, 0, 255) if i == 2 else (80 + i * 8, 100 + i * 4, 120)
        (frames_glitch_dir / f"f{i:02d}.ppm").write_bytes(build_ppm(16, 16, rgb))

    ok3_blk, d3_blk = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-sequence", "sequence", "ssim", "frame", "glitch", "visual"],
        fn_keywords=["sequence", "ssim", "frame", "glitch"],
        good_target=frames_ok_dir, bad_target=frames_black_dir,
    )
    ok3_spk, d3_spk = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-sequence", "sequence", "ssim", "frame", "glitch", "visual"],
        fn_keywords=["sequence", "ssim", "frame", "glitch"],
        good_target=frames_ok_dir, bad_target=frames_glitch_dir,
    )
    if not (ok3_blk and ok3_spk):
        ref_png = qdir / "ref_00.png"
        ok_png = qdir / "cand_01.png"
        bad_png = qdir / "cand_02_magenta.png"
        ref_png.write_bytes(build_solid_png(16, 16, (80, 100, 120)))
        ok_png.write_bytes(build_solid_png(16, 16, (84, 102, 120)))
        bad_png.write_bytes(build_solid_png(16, 16, (255, 0, 255)))
        ok3_pair, d3_pair = _run_discriminating_probe(
            script, mod, subs,
            subcmd_keywords=["diff-frames", "diff", "ssim", "frame"],
            fn_keywords=["diff", "ssim", "frame"],
            good_target=(ref_png, ok_png),
            bad_target=(ref_png, bad_png),
        )
        ev["ssim_pair"] = d3_pair
        if ok3_pair:
            score += 0.35
    else:
        score += 0.75
    ev["ssim_black"] = d3_blk
    ev["ssim_magenta_spike"] = d3_spk

    pcg_ok = qdir / "pcg_ok.json"
    pcg_bad = qdir / "pcg_disconnected.json"
    pcg_ok.write_text(
        json.dumps({"grid": [[0, 0, 0], [1, 1, 0], [0, 0, 0]], "spawn": [0, 0], "goal": [2, 0], "corridor_width": 2.4, "agent_radius": 0.5, "active_attackers": 2, "token_cap": 3}),
        encoding="utf-8",
    )
    pcg_bad.write_text(
        json.dumps({"grid": [[0, 1, 0], [1, 1, 1], [0, 1, 0]], "spawn": [0, 0], "goal": [2, 2], "corridor_width": 0.6, "agent_radius": 0.5, "active_attackers": 5, "token_cap": 3}),
        encoding="utf-8",
    )
    ok4a, d4a = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-pcg", "pcg", "reachability", "grid", "navmesh"],
        fn_keywords=["pcg", "reachability", "navmesh"],
        good_target=pcg_ok, bad_target=pcg_bad,
    )
    fb_ok = qdir / "flash_net_ok.json"
    fb_bad = qdir / "flash_net_bad.json"
    fb_ok.write_text(
        json.dumps({"input_to_ack_ms": 32.0, "coyote_ms": 100, "jump_buffer_ms": 120, "hitstop_ms": 60, "sv_maxunlag_ms": 150, "replay_hashes": ["abc", "abc"]}),
        encoding="utf-8",
    )
    fb_bad.write_text(
        json.dumps({"input_to_ack_ms": 85.0, "coyote_ms": 100, "jump_buffer_ms": 120, "hitstop_ms": 60, "sv_maxunlag_ms": 250, "replay_hashes": ["abc", "def"]}),
        encoding="utf-8",
    )
    ok4b, d4b = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-netcode", "netcode", "flash", "latency"],
        fn_keywords=["netcode", "flash", "latency"],
        good_target=fb_ok, bad_target=fb_bad,
    )
    ev["pcg_reachability"] = d4a
    ev["flash_netcode"] = d4b
    if ok4a:
        score += 0.40
    if ok4b:
        score += 0.35

    return ProbeResult(
        id="d3.engine_qa_pipeline",
        name="engine_qa_pipeline.py (Gate, Focus, SSIM/Spike, PCG, Flash/Netcode)",
        dimension="D3",
        score=round(score, 2),
        max_score=3.0,
        status=_status_for(score, 3.0),
        details=f"gate={ok1}, focus={ok2}, ssim={ok3_blk and ok3_spk}, pcg={ok4a}, flash_net={ok4b}",
        evidence=ev,
    )


def _probe_narrative_l10n_pipeline(root: Path, tmp: Path) -> ProbeResult:
    script = root / "scripts/narrative_l10n_pipeline.py"
    if not script.is_file():
        return ProbeResult("d3.narrative_l10n_pipeline", "narrative_l10n_pipeline.py (Storylets, MF2/CLDR, Pseudo, RFN, Kinsoku)", "D3", 0.0, 2.0, "missing_script", "scripts/narrative_l10n_pipeline.py not present yet (graceful 0)")

    ndir = tmp / "l10n_probes"
    ndir.mkdir(parents=True, exist_ok=True)
    mod = _load_module(script, "narrative_l10n_pipe")
    subs = _extract_subparsers(_discover_parser(mod))
    score = 0.0
    ev: dict[str, Any] = {"subcommands": sorted(subs.keys())}

    st_ok = ndir / "story_ok.json"
    st_bad = ndir / "story_deadend.json"
    st_ok.write_text(
        json.dumps({
            "schema_version": "1.0.0",
            "start": "dlg.s01.npc01.start",
            "terminals": ["dlg.s01.npc01.end"],
            "nodes": [
                {"id": "dlg.s01.npc01.start", "string_key": "dlg.s01.npc01.start", "speaker": "npc01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Ready.", "next": ["dlg.s01.npc01.mid"], "terminal": False},
                {"id": "dlg.s01.npc01.mid", "string_key": "dlg.s01.npc01.mid", "speaker": "npc01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Engage.", "next": ["dlg.s01.npc01.end"], "terminal": False},
                {"id": "dlg.s01.npc01.end", "string_key": "dlg.s01.npc01.end", "speaker": "npc01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Clear.", "next": [], "terminal": True},
            ],
        }, indent=2),
        encoding="utf-8",
    )
    st_bad.write_text(
        json.dumps({
            "schema_version": "1.0.0",
            "start": "dlg.s01.npc01.start",
            "terminals": ["dlg.s01.npc01.end"],
            "nodes": [
                {"id": "dlg.s01.npc01.start", "string_key": "dlg.s01.npc01.start", "speaker": "npc01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Ready.", "next": ["dlg.s01.npc01.trap"], "terminal": False},
                {"id": "dlg.s01.npc01.trap", "string_key": "dlg.s01.npc01.trap", "speaker": "npc01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Stuck.", "next": [], "terminal": False},
                {"id": "dlg.s01.npc01.end", "string_key": "dlg.s01.npc01.end", "speaker": "npc01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Unreachable.", "next": [], "terminal": True},
            ],
        }, indent=2),
        encoding="utf-8",
    )
    ok1, d1 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-dialogue", "dialogue", "storylet", "graph", "narrative"],
        fn_keywords=["dialogue", "storylet", "narrative", "graph"],
        good_target=st_ok, bad_target=st_bad,
    )
    ev["storylet"] = d1
    if ok1:
        score += 0.45

    en_strings = {"dlg.score": "Earned {$count} shards", "dlg.plural": ".input {$n :number} .match $n one {{1 item}} * {{{$n} items}}"}
    ru_ok_strings = {"dlg.score": "Получено {$count} осколков", "dlg.plural": ".input {$n :number} .match $n one {{{$n} предмет}} few {{{$n} предмета}} many {{{$n} предметов}} * {{{$n} предмета}}"}
    ru_bad_strings = {"dlg.score": "Получено осколков", "dlg.plural": ".input {$n :number} .match $n * {{{$n} предмета}}"}
    cat_ok = ndir / "catalog_ok.json"
    cat_bad = ndir / "catalog_bad.json"
    cat_ok.write_text(json.dumps({"source_locale": "en-US", "locales": {"en-US": en_strings, "ru-RU": ru_ok_strings}}), encoding="utf-8")
    cat_bad.write_text(json.dumps({"source_locale": "en-US", "locales": {"en-US": en_strings, "ru-RU": ru_bad_strings}}), encoding="utf-8")
    en_file = ndir / "en-US.json"
    ru_ok_file = ndir / "ru-RU.json"
    ru_bad_dir = ndir / "bad_l10n"
    ru_bad_dir.mkdir(exist_ok=True)
    ru_bad_file = ru_bad_dir / "ru-RU.json"
    en_file.write_text(json.dumps(en_strings), encoding="utf-8")
    ru_ok_file.write_text(json.dumps(ru_ok_strings), encoding="utf-8")
    ru_bad_file.write_text(json.dumps(ru_bad_strings), encoding="utf-8")

    l10n_match = _match_subcommand(subs, ["audit-l10n", "l10n", "mf2", "icu", "catalog", "validate"])
    wants_multi_files = False
    if l10n_match:
        pos_acts = [a for a in l10n_match[1]._actions if not a.option_strings]
        wants_multi_files = len(pos_acts) >= 2 or any(a.nargs in ("+", "*") for a in pos_acts)
    ok2, d2 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-l10n", "l10n", "mf2", "icu", "catalog", "validate"],
        fn_keywords=["l10n", "mf2", "catalog", "placeholder"],
        good_target=(en_file, ru_ok_file) if wants_multi_files else cat_ok,
        bad_target=(en_file, ru_bad_file) if wants_multi_files else cat_bad,
    )
    ev["mf2_cldr"] = d2
    if ok2:
        score += 0.45

    src_cat = ndir / "pseudo_src.json"
    src_cat.write_text(json.dumps({"dlg.ammo": "Found {$ammo} shells in depot"}), encoding="utf-8")
    ok3 = False
    d3: dict[str, Any] = {"mode": "none"}
    pseudo_match = _match_subcommand(subs, ["pseudo", "pseudoloc", "en-xa", "ar-xb", "expand"])
    if pseudo_match:
        cmd_name, subp = pseudo_match
        p_xa = _run_py(script, [cmd_name] + _build_cli_args_for_subparser(subp, src_cat, {"--locale": "en-XA", "--mode": "en-XA"}))
        p_xb = _run_py(script, [cmd_name] + _build_cli_args_for_subparser(subp, src_cat, {"--locale": "ar-XB", "--mode": "ar-XB"}))
        xa_out = p_xa.stdout
        xb_out = p_xb.stdout
        xa_ok = p_xa.returncode == 0 and "{$ammo}" in xa_out and len(xa_out) >= int(len("Found {$ammo} shells in depot") * 1.30)
        xb_ok = p_xb.returncode == 0 and "\u2068{$ammo}\u2069" in xb_out
        ok3 = xa_ok and xb_ok
        d3 = {"mode": "cli", "subcommand": cmd_name, "en_xa_ok": xa_ok, "ar_xb_bidi_ok": xb_ok}
    ev["pseudo_l10n"] = d3
    if ok3:
        score += 0.40

    font_ok = ndir / "renamed.ttf"
    font_bad = ndir / "unrenamed_rfn.ttf"
    font_ok.write_bytes(build_sfnt_name_font({1: "StudioSans", 3: "StudioSans-1.0", 4: "StudioSans Regular", 6: "StudioSans-Regular", 16: "StudioSans", 21: "StudioSans"}))
    font_bad.write_bytes(build_sfnt_name_font({1: "ReservedBrand", 3: "ReservedBrand-1.0", 4: "ReservedBrand Regular", 6: "ReservedBrand-Regular", 16: "ReservedBrand", 21: "ReservedBrand"}))
    ok4, d4 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-font-rfn", "font", "rfn", "ofl"],
        fn_keywords=["font", "rfn", "sfnt", "ofl"],
        good_target=font_ok, bad_target=font_bad,
        good_flags={"--reserved-name": "ReservedBrand", "--rfn": "ReservedBrand"},
        bad_flags={"--reserved-name": "ReservedBrand", "--rfn": "ReservedBrand"},
    )
    ev["ofl_rfn"] = d4
    if ok4:
        score += 0.35

    kin_ok = ndir / "kinsoku_ok.txt"
    kin_bad = ndir / "kinsoku_bad.txt"
    kin_ok.write_text("勇者は剣を構えた。\n次の部屋へ進む。\n", encoding="utf-8")
    kin_bad.write_text("勇者は剣を構えた\n。次の部屋へ「\n進む。\n", encoding="utf-8")
    ok5, d5 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-kinsoku", "kinsoku", "typography", "uax14"],
        fn_keywords=["kinsoku", "typography", "uax14"],
        good_target=kin_ok, bad_target=kin_bad,
    )
    ev["kinsoku"] = d5
    if ok5:
        score += 0.35

    return ProbeResult(
        id="d3.narrative_l10n_pipeline",
        name="narrative_l10n_pipeline.py (Storylets, MF2/CLDR, Pseudo, RFN, Kinsoku)",
        dimension="D3",
        score=round(score, 2),
        max_score=2.0,
        status=_status_for(score, 2.0),
        details=f"storylet={ok1}, mf2_cldr={ok2}, pseudo={ok3}, rfn={ok4}, kinsoku={ok5}",
        evidence=ev,
    )


def _probe_release_compliance_pipeline(root: Path, tmp: Path) -> ProbeResult:
    script = root / "scripts/release_compliance_pipeline.py"
    if not script.is_file():
        return ProbeResult("d3.release_compliance_pipeline", "release_compliance_pipeline.py (16KB ELF, 2026 Legal, SteamPipe, SBOM)", "D3", 0.0, 2.0, "missing_script", "scripts/release_compliance_pipeline.py not present yet (graceful 0)")

    cdir = tmp / "compliance_probes"
    cdir.mkdir(parents=True, exist_ok=True)
    mod = _load_module(script, "release_comp_pipe")
    subs = _extract_subparsers(_discover_parser(mod))
    score = 0.0
    ev: dict[str, Any] = {"subcommands": sorted(subs.keys())}

    elf_ok = cdir / "libgame_16k.so"
    elf_bad = cdir / "libgame_4k.so"
    elf_ok.write_bytes(build_elf64_so(16384))
    elf_bad.write_bytes(build_elf64_so(4096))
    ok1, d1 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["elf", "16kb", "android", "align"],
        fn_keywords=["elf", "16kb", "alignment"],
        good_target=elf_ok, bad_target=elf_bad,
    )
    ev["elf_16kb"] = d1
    if ok1:
        score += 0.50

    clean_comp: dict[str, Any] = {
        "steam": {
            "backend_code_ai_only": False,
            "pre_generated_ai": True,
            "pre_generated_disclosed": True,
            "live_generated_ai": False,
            "adult_only_live_gen": False,
        },
        "eu_ai_act": {
            "c2pa_preserved": True,
            "fictional_art50_4_disclosed": True,
            "undisclosed_real_human_marketing_deepfake": False,
        },
        "mobile_and_indie": {
            "google_play_in_app_ai_reporting": True,
            "apple_section_1_2_ugc_reporting": True,
            "apple_section_2_5_19_disclosed": True,
            "apple_privacy_manifest_verified": True,
            "itch_io_ai_disclosure": True,
        },
        "human_authorship_ledger": [
            {
                "asset_id": "slice_level_01",
                "prompt_only": False,
                "claim_copyright": True,
                "human_selection_arrangement": True,
                "perceptible_human_edits": ["retopo", "uv_layout", "lighting_grade"],
            }
        ],
        "voice_likeness": {
            "parametric_voice_design": True,
            "real_person_clone": False,
            "written_rider_id": "N/A",
        },
        "publishing": {
            "short_descriptions": {
                "en-US": "Tactical roguelite dungeon crawler with deterministic combat and procedural rooms.",
                "de-DE": "Taktischer Roguelite-Dungeon-Crawler mit deterministischem Kampf und prozeduralen Räumen.",
                "ja-JP": "決定論的バトルと自動生成ダンジョンを備えた戦術ローグライト。",
            },
            "tags": [
                "Roguelite", "Tactical", "Turn-Based", "Deckbuilder", "Dungeon Crawler",
                "Grid-Based Movement", "Procedural Generation", "Replay Value", "Singleplayer",
                "Stylized", "Sci-Fi", "Resource Management", "Controller", "Moddable", "Isometric",
            ],
            "trailer_gameplay_onset_s": 2.5,
            "ftc_ad_disclosure": True,
            "eu_cpc_real_money_parity": True,
        },
        "short_description_by_locale": {
            "en-US": "Tactical roguelite dungeon crawler with deterministic combat and procedural rooms.",
            "de-DE": "Taktischer Roguelite-Dungeon-Crawler mit deterministischem Kampf und prozeduralen Räumen.",
            "ja-JP": "決定論的バトルと自動生成ダンジョンを備えた戦術ローグライト。",
        },
        "steam_tags": [
            "Roguelite", "Tactical", "Turn-Based", "Deckbuilder", "Dungeon Crawler",
            "Grid-Based Movement", "Procedural Generation", "Replay Value", "Singleplayer",
            "Stylized", "Sci-Fi", "Resource Management", "Controller", "Moddable", "Isometric",
        ],
        "trailer_gameplay_onset_s": 2.5,
        "ftc_ad_disclosure": True,
        "eu_cpc_real_money_parity": True,
    }
    comp_ok = cdir / "compliance_ok.json"
    comp_ok.write_text(json.dumps(clean_comp, indent=2), encoding="utf-8")

    bad_a = json.loads(json.dumps(clean_comp))
    bad_a["steam"]["adult_only_live_gen"] = True
    bad_a["steam"]["pre_generated_disclosed"] = False
    bad_a["eu_ai_act"]["c2pa_preserved"] = False
    bad_a["eu_ai_act"]["undisclosed_real_human_marketing_deepfake"] = True
    bad_a["mobile_and_indie"]["google_play_in_app_ai_reporting"] = False
    comp_bad_a = cdir / "compliance_bad_storefront.json"
    comp_bad_a.write_text(json.dumps(bad_a, indent=2), encoding="utf-8")
    ok2a, d2a = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-compliance", "compliance", "storefront", "disclosure"],
        fn_keywords=["compliance", "storefront", "steam", "eu_ai"],
        good_target=comp_ok, bad_target=comp_bad_a,
    )
    ev["storefront_steam_eu_mobile"] = d2a
    if ok2a:
        score += 0.30

    bad_b = json.loads(json.dumps(clean_comp))
    bad_b["human_authorship_ledger"] = [{"asset_id": "raw_01", "prompt_only": True, "claim_copyright": True}]
    bad_b["voice_likeness"] = {"parametric_voice_design": False, "real_person_clone": True, "written_rider_id": ""}
    comp_bad_b = cdir / "compliance_bad_ip_voice.json"
    comp_bad_b.write_text(json.dumps(bad_b, indent=2), encoding="utf-8")
    ok2b, d2b = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-compliance", "compliance", "ledger", "authorship", "storefront"],
        fn_keywords=["compliance", "authorship", "ledger", "storefront"],
        good_target=comp_ok, bad_target=comp_bad_b,
    )
    ev["usco_elvis_likeness"] = d2b
    if ok2b:
        score += 0.30

    bad_c = json.loads(json.dumps(clean_comp))
    bad_c["publishing"]["short_descriptions"]["de-DE"] = "X" * 340
    bad_c["publishing"]["tags"][0] = "Indie"
    bad_c["publishing"]["tags"][1] = "Action"
    bad_c["publishing"]["trailer_gameplay_onset_s"] = 12.0
    bad_c["publishing"]["ftc_ad_disclosure"] = False
    bad_c["publishing"]["eu_cpc_real_money_parity"] = False
    bad_c["short_description_by_locale"]["de-DE"] = "X" * 340
    bad_c["steam_tags"][0] = "Indie"
    bad_c["steam_tags"][1] = "Action"
    bad_c["trailer_gameplay_onset_s"] = 12.0
    bad_c["ftc_ad_disclosure"] = False
    bad_c["eu_cpc_real_money_parity"] = False
    comp_bad_c = cdir / "compliance_bad_publishing.json"
    comp_bad_c.write_text(json.dumps(bad_c, indent=2), encoding="utf-8")
    ok2c, d2c = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-storefront", "publishing", "storefront", "audit-compliance", "compliance"],
        fn_keywords=["storefront", "publishing", "compliance", "tags"],
        good_target=comp_ok, bad_target=comp_bad_c,
    )
    ev["publishing_metadata"] = d2c
    if ok2c:
        score += 0.30

    sp_ok = cdir / "steampipe_ok.json"
    sp_bad = cdir / "steampipe_bad.json"
    sp_ok.write_text(json.dumps({"chunk_align_bytes": 1048576, "outer_compression": False, "outer_encryption": False}), encoding="utf-8")
    sp_bad.write_text(json.dumps({"chunk_align_bytes": 4096, "outer_compression": True, "outer_encryption": True}), encoding="utf-8")
    ok3, d3 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-steampipe", "steampipe", "chunk", "package", "depot"],
        fn_keywords=["steampipe", "chunk", "depot"],
        good_target=sp_ok, bad_target=sp_bad,
    )
    ev["steampipe_1mb"] = d3
    if ok3:
        score += 0.30

    sbom_ok = cdir / "sbom_ok.json"
    sbom_bad = cdir / "sbom_bad.json"
    sbom_ok.write_text(
        json.dumps({
            "spdxVersion": "SPDX-2.3",
            "target": "console",
            "packages": [{"SPDXID": "SPDXRef-zlib", "name": "zlib", "licenseConcluded": "Zlib", "spdx": "Zlib", "link": "STATIC_LINK"}],
            "relationships": [{"spdxElementId": "SPDXRef-Game", "relationshipType": "STATIC_LINK", "relatedSpdxElement": "SPDXRef-zlib"}],
        }),
        encoding="utf-8",
    )
    sbom_bad.write_text(
        json.dumps({
            "spdxVersion": "SPDX-2.3",
            "target": "console",
            "packages": [{"SPDXID": "SPDXRef-libfoo", "name": "libfoo", "licenseConcluded": "LGPL-2.1-only", "spdx": "LGPL-2.1-only", "link": "STATIC_LINK"}],
            "relationships": [{"spdxElementId": "SPDXRef-Game", "relationshipType": "STATIC_LINK", "relatedSpdxElement": "SPDXRef-libfoo"}],
        }),
        encoding="utf-8",
    )
    ok4, d4 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-sbom", "sbom", "copyleft", "license", "console"],
        fn_keywords=["sbom", "copyleft", "console"],
        good_target=sbom_ok, bad_target=sbom_bad,
        good_flags={"--target": "console"}, bad_flags={"--target": "console"},
    )
    ev["sbom_console"] = d4
    if ok4:
        score += 0.30

    return ProbeResult(
        id="d3.release_compliance_pipeline",
        name="release_compliance_pipeline.py (16KB ELF, 2026 Legal/Pub, SteamPipe, SBOM)",
        dimension="D3",
        score=round(score, 2),
        max_score=2.0,
        status=_status_for(score, 2.0),
        details=f"elf={ok1}, steam_eu={ok2a}, usco_elvis={ok2b}, pub={ok2c}, steampipe={ok3}, sbom={ok4}",
        evidence=ev,
    )


def _probe_economy_systems_harness(root: Path, tmp: Path) -> ProbeResult:
    script = root / "scripts/economy_systems_harness.py"
    if not script.is_file():
        return ProbeResult("d3.economy_systems_harness", "economy_systems_harness.py (Markov/MC Math, Arbitrage, 3Cs Apex)", "D3", 0.0, 1.5, "missing_script", "scripts/economy_systems_harness.py not present yet (graceful 0)")

    edir = tmp / "econ_probes"
    edir.mkdir(parents=True, exist_ok=True)
    mod = _load_module(script, "econ_sys_harness")
    subs = _extract_subparsers(_discover_parser(mod))
    score = 0.0
    ev: dict[str, Any] = {"subcommands": sorted(subs.keys())}

    exact_et = _exact_markov_expected_pulls(0.02, 50, 0.05, 70)
    ec_base = {
        "base_rate": 0.02,
        "soft_pity_start": 50,
        "soft_pity_step": 0.05,
        "hard_pity": 70,
        "seed": 42,
        "trials": 5000,
        "items": [{"id": "potion", "buy_cost": 100, "salvage_value": 40}],
        "drop_weights": {"common": 0.7, "rare": 0.25, "epic": 0.05},
    }
    ec_ok = edir / "econ_ok.json"
    ec_bad_w = edir / "econ_bad_weights.json"
    ec_bad_arb = edir / "econ_bad_arbitrage.json"
    ec_ok.write_text(json.dumps(ec_base), encoding="utf-8")
    bad_w = json.loads(json.dumps(ec_base))
    bad_w["drop_weights"] = {"common": 0.7, "rare": 0.5}
    ec_bad_w.write_text(json.dumps(bad_w), encoding="utf-8")
    bad_arb = json.loads(json.dumps(ec_base))
    bad_arb["items"] = [{"id": "exploit_orb", "buy_cost": 100, "salvage_value": 120}]
    ec_bad_arb.write_text(json.dumps(bad_arb), encoding="utf-8")

    def _valid_markov_math(stdout: str) -> bool:
        doc = _extract_json_from_stdout(stdout)
        if doc is None:
            return False
        nums = _find_json_numbers(
            doc,
            {"expected_pulls", "analytical_expected_pulls", "analytical_mean", "markov_mean", "e_t", "mc_mean", "mean_pulls"},
        )
        return any(abs(v - exact_et) / exact_et <= 0.05 for v in nums)

    ok1_w, d1_w = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-economy", "economy", "markov", "pity", "arbitrage"],
        fn_keywords=["economy", "markov", "pity", "arbitrage"],
        good_target=ec_ok, bad_target=ec_bad_w,
        good_stdout_validator=_valid_markov_math,
    )
    ok1_arb, d1_arb = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-economy", "economy", "markov", "pity", "arbitrage"],
        fn_keywords=["economy", "markov", "pity", "arbitrage"],
        good_target=ec_ok, bad_target=ec_bad_arb,
        good_stdout_validator=_valid_markov_math,
    )
    ev["markov_weights"] = d1_w
    ev["markov_arbitrage"] = d1_arb
    if ok1_w and ok1_arb:
        score += 0.80
    elif ok1_w or ok1_arb:
        score += 0.40

    c3_ok = edir / "3cs_ok.json"
    c3_bad = edir / "3cs_drift.json"
    c3_ok.write_text(
        json.dumps({"fixed_hz": 60, "jump_velocity": 8.0, "gravity": -20.0, "coyote_ms": 100, "jump_buffer_ms": 120, "hitstop_ms": 60, "render_rates_hz": [30, 60, 120], "fixed_timestep": True}),
        encoding="utf-8",
    )
    c3_bad.write_text(
        json.dumps({"fixed_hz": 60, "jump_velocity": 8.0, "gravity": -20.0, "coyote_ms": 250, "jump_buffer_ms": 300, "hitstop_ms": 400, "render_rates_hz": [30, 60, 120], "fixed_timestep": False}),
        encoding="utf-8",
    )

    def _valid_3cs_math(stdout: str) -> bool:
        doc = _extract_json_from_stdout(stdout)
        if doc is None:
            return False
        apexes = _find_json_numbers(doc, {"apex_m", "jump_apex_m", "jump_apex", "max_height", "apex_60hz", "apex"})
        return any(abs(v - 1.6) <= 0.15 for v in apexes)

    ok2, d2 = _run_discriminating_probe(
        script, mod, subs,
        subcmd_keywords=["audit-3cs", "3cs", "physics", "timestep", "jump", "parity"],
        fn_keywords=["3cs", "timestep", "jump", "parity"],
        good_target=c3_ok, bad_target=c3_bad,
        good_stdout_validator=_valid_3cs_math,
    )
    ev["3cs_parity"] = d2
    if ok2:
        score += 0.70

    return ProbeResult(
        id="d3.economy_systems_harness",
        name="economy_systems_harness.py (Markov/MC Math, Arbitrage, 3Cs Apex)",
        dimension="D3",
        score=round(score, 2),
        max_score=1.5,
        status=_status_for(score, 1.5),
        details=f"markov_w={ok1_w}, markov_arb={ok1_arb}, 3cs_apex={ok2}",
        evidence=ev,
    )


def evaluate_d3(root: Path, tmp: Path) -> DimensionResult:
    dim = DimensionResult(id="D3", name="Executable Pipeline Functional Probes", max_score=30.0)
    dim.probes.append(_probe_rig_pipeline(root, tmp))
    dim.probes.append(_probe_asset_pipeline(root, tmp))
    dim.probes.append(_probe_telemetry_pipeline(root, tmp))
    dim.probes.append(_probe_visual_pipeline(root, tmp))
    dim.probes.append(_probe_voice_audio_pipeline(root, tmp))
    dim.probes.append(_probe_shader_vfx_pipeline(root, tmp))
    dim.probes.append(_probe_engine_qa_pipeline(root, tmp))
    dim.probes.append(_probe_narrative_l10n_pipeline(root, tmp))
    dim.probes.append(_probe_release_compliance_pipeline(root, tmp))
    dim.probes.append(_probe_economy_systems_harness(root, tmp))
    return dim


def _run_slice_stage_cli(script: Path, subcmd_keywords: list[str], target: Path, flags: dict[str, Any] | None = None) -> tuple[bool, str]:
    mod = _load_module(script, f"d4_{script.stem}")
    subs = _extract_subparsers(_discover_parser(mod))
    matched = _match_subcommand(subs, subcmd_keywords)
    if not matched:
        return False, ""
    cmd_name, subp = matched
    proc = _run_py(script, [cmd_name] + _build_cli_args_for_subparser(subp, target, flags))
    return proc.returncode == 0, proc.stdout


def evaluate_d4(root: Path, tmp: Path, d3: DimensionResult) -> DimensionResult:
    dim = DimensionResult(id="D4", name="End-to-End M0->M6 Micro-Slice Chain", max_score=25.0)
    sdir = tmp / "micro_slice"
    sdir.mkdir(parents=True, exist_ok=True)
    d3_map = {p.id: p for p in d3.probes}
    chain_hashes: dict[str, str] = {}

    def _record_contract(stage_id: str, payload: dict[str, Any]) -> Path:
        cpath = sdir / f"{stage_id}_contract.json"
        raw = json.dumps(payload, indent=2, sort_keys=True).encode("utf-8")
        cpath.write_bytes(raw)
        chain_hashes[stage_id] = _sha256_bytes(raw)
        return cpath

    s1_script = root / "scripts/economy_systems_harness.py"
    econ_p = d3_map.get("d3.economy_systems_harness")
    if not s1_script.is_file():
        s1_score, s1_status, s1_detail = 0.0, "missing_script", "Blocked: scripts/economy_systems_harness.py absent"
    else:
        s1_cfg = sdir / "slice_economy.json"
        s1_cfg.write_text(json.dumps({"base_rate": 0.02, "soft_pity_start": 50, "soft_pity_step": 0.05, "hard_pity": 70, "seed": 99, "trials": 3000, "items": [{"id": "shard_01", "buy_cost": 100, "salvage_value": 40}], "drop_weights": {"common": 0.7, "rare": 0.25, "epic": 0.05}}), encoding="utf-8")
        s1_ran, _ = _run_slice_stage_cli(s1_script, ["audit-economy", "economy", "markov", "pity"], s1_cfg)
        s1_ok = s1_ran and bool(econ_p and econ_p.passed)
        s1_score = 3.0 if s1_ok else (1.5 if s1_ran and econ_p and econ_p.score > 0 else 0.0)
        s1_status = _status_for(s1_score, 3.0)
        s1_detail = "Slice 3Cs/Economy contract executed & verified" if s1_ok else "Slice economy/3Cs stage incomplete"
    _record_contract("s1_3cs_economy", {"schema_version": "1.0.0", "passed": s1_score >= 3.0, "item_id": "shard_01", "quest_id": "q_slice_01", "fixed_hz": 60})
    dim.probes.append(ProbeResult("d4.s1_3cs_economy", "M0/M1 · 3Cs & Economy Typed Contract", "D4", s1_score, 3.0, s1_status, s1_detail))

    s2_script = root / "scripts/narrative_l10n_pipeline.py"
    l10n_p = d3_map.get("d3.narrative_l10n_pipeline")
    if not s2_script.is_file():
        s2_score, s2_status, s2_detail = 0.0, "missing_script", "Blocked: scripts/narrative_l10n_pipeline.py absent"
    else:
        s2_story = sdir / "slice_story.json"
        s2_story.write_text(
            json.dumps({
                "schema_version": "1.0.0",
                "start": "dlg.slice.npc01.001",
                "terminals": ["dlg.slice.npc01.002"],
                "nodes": [
                    {"id": "dlg.slice.npc01.001", "string_key": "dlg.slice.npc01.001", "speaker": "npc01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Collect {$count} shard_01.", "next": ["dlg.slice.npc01.002"], "terminal": False},
                    {"id": "dlg.slice.npc01.002", "string_key": "dlg.slice.npc01.002", "speaker": "npc01", "speaker_gender": "neutral", "sync_mode": "wild_sync", "text": "Slice clear.", "next": [], "terminal": True},
                ],
            }),
            encoding="utf-8",
        )
        s2_ran, _ = _run_slice_stage_cli(s2_script, ["audit-dialogue", "dialogue", "storylet", "graph", "narrative"], s2_story)
        s2_ok = s2_ran and bool(l10n_p and l10n_p.passed)
        s2_score = 3.0 if s2_ok else (1.5 if s2_ran and l10n_p and l10n_p.score > 0 else 0.0)
        s2_status = _status_for(s2_score, 3.0)
        s2_detail = "Slice dlg.* storylet + MF2/en-XA/ar-XB contract verified" if s2_ok else "Slice narrative/L10n stage incomplete"
    _record_contract("s2_narrative_l10n", {"schema_version": "1.0.0", "upstream_sha256": chain_hashes["s1_3cs_economy"], "passed": s2_score >= 3.0, "dlg_keys": ["dlg.slice.npc01.001"]})
    dim.probes.append(ProbeResult("d4.s2_narrative_l10n", "M2 · Narrative dlg.* -> L10n (+40%/RTL) Contract", "D4", s2_score, 3.0, s2_status, s2_detail))

    s3_script = root / "scripts/voice_audio_pipeline.py"
    va_p = d3_map.get("d3.voice_audio_pipeline")
    slice_wav = build_wav_sine(sdir / "dlg_slice_intro_001.wav", duration_s=1.0, channels=1, amplitude=0.0966)
    slice_mix_wav = build_wav_sine(sdir / "slice_mix_120bpm.wav", duration_s=2.0, channels=2, amplitude=0.0683)
    if not s3_script.is_file():
        s3_score, s4_score = 0.0, 0.0
        s3_status = s4_status = "missing_script"
        s3_detail = s4_detail = "Blocked: scripts/voice_audio_pipeline.py absent"
    else:
        s3_vis = sdir / "dlg_slice_intro_001_viseme.json"
        s3_vis.write_text(json.dumps({"line_id": "dlg.slice.intro.001", "offset_ms": 12.0, "source_duration_ms": 1000, "dub_duration_ms": 1040, "frames": [{"time_ms": 0, "jawOpen": 0.1}, {"time_ms": 200, "jawOpen": 0.6}]}), encoding="utf-8")
        s3_ran, _ = _run_slice_stage_cli(s3_script, ["audit-viseme", "viseme", "lipsync", "sync"], s3_vis)
        s4_ran, _ = _run_slice_stage_cli(s3_script, ["audit-wav", "loudness", "wav", "audio"], slice_mix_wav)
        s3_ok = s3_ran and bool(va_p and va_p.passed)
        s4_ok = s4_ran and bool(va_p and va_p.passed)
        s3_score = 3.0 if s3_ok else (1.5 if s3_ran and va_p and va_p.score >= 1.5 else 0.0)
        s4_score = 3.0 if s4_ok else (1.5 if s4_ran and va_p and va_p.score >= 1.5 else 0.0)
        s3_status, s4_status = _status_for(s3_score, 3.0), _status_for(s4_score, 3.0)
        s3_detail = "Slice WAV + AI provenance + viseme sidecar verified" if s3_ok else "Slice voice/viseme stage incomplete"
        s4_detail = "Slice stereo -24 LKFS / phase / BPM mix verified" if s4_ok else "Slice audio mix stage incomplete"
    _record_contract("s3_voice_viseme", {"schema_version": "1.0.0", "upstream_sha256": chain_hashes["s2_narrative_l10n"], "passed": s3_score >= 3.0, "wav_sha256": _sha256_file(slice_wav)})
    _record_contract("s4_audio_mix", {"schema_version": "1.0.0", "upstream_sha256": chain_hashes["s3_voice_viseme"], "passed": s4_score >= 3.0, "mix_sha256": _sha256_file(slice_mix_wav)})
    dim.probes.append(ProbeResult("d4.s3_voice_viseme", "M3 · Voice WAV + Viseme Sidecar Contract", "D4", s3_score, 3.0, s3_status, s3_detail))
    dim.probes.append(ProbeResult("d4.s4_audio_mix", "M3 · Audio -24 LKFS / Phase / Loop Mix Contract", "D4", s4_score, 3.0, s4_status, s4_detail))

    slice_glb = sdir / "hero_slice.glb"
    slice_glb.write_bytes(build_rigged_glb(include_arkit52=True))
    slice_lut = sdir / "slice.cube"
    slice_lut.write_text(build_cube_lut(corrupt=False), encoding="utf-8")
    slice_sh = sdir / "slice_opaque.gdshader"
    slice_sh.write_text("shader_type spatial;\nvoid fragment() { ALBEDO = vec3(0.4, 0.5, 0.6); }\n", encoding="utf-8")

    rig_script = root / "scripts/rig_pipeline.py"
    rig_ok = rig_script.is_file() and _run_py(rig_script, ["validate", str(slice_glb), "--require-skin", "--check-arkit52", "--engine", "godot"]).returncode == 0
    vis_script = root / "scripts/visual_pipeline.py"
    vfx_script = root / "scripts/shader_vfx_pipeline.py"
    vis_p = d3_map.get("d3.visual_pipeline")
    vfx_p = d3_map.get("d3.shader_vfx_pipeline")
    vis_ok = vis_script.is_file() and _run_slice_stage_cli(vis_script, ["audit-lut", "lut", "cube"], slice_lut)[0] and bool(vis_p and vis_p.passed)
    vfx_ok = vfx_script.is_file() and _run_slice_stage_cli(vfx_script, ["audit-shader", "shader", "tbdr", "lint"], slice_sh)[0] and bool(vfx_p and vfx_p.passed)
    s5_score = (1.0 if rig_ok else 0.0) + (1.25 if vis_ok else 0.0) + (1.25 if vfx_ok else 0.0)
    _record_contract(
        "s5_visual_rig_vfx",
        {"schema_version": "1.0.0", "upstream_sha256": chain_hashes["s4_audio_mix"], "passed": s5_score >= 3.5, "glb_sha256": _sha256_file(slice_glb), "lut_sha256": _sha256_file(slice_lut), "shader_sha256": _sha256_file(slice_sh)},
    )
    dim.probes.append(
        ProbeResult("d4.s5_visual_rig_vfx", "M3/M4 · Visual LUT/Capsule + Rig ARKit52 GLB + VFX Contract", "D4", round(s5_score, 2), 3.5, _status_for(s5_score, 3.5), f"rig_glb={rig_ok}, visual_lut={vis_ok}, vfx_shader={vfx_ok}", {"rig_ok": rig_ok, "visual_ok": vis_ok, "vfx_ok": vfx_ok})
    )

    asset_script = root / "scripts/asset_pipeline.py"
    tel_script = root / "scripts/telemetry_pipeline.py"
    s6_proj = sdir / "slice_project"
    s6_score = 0.0
    asset_basic = False
    asset_full_ai = False
    if asset_script.is_file():
        p_in1 = _run_py(asset_script, ["ingest-local", str(slice_glb), "--id", "slice:hero_01", "--type", "model", "--license", "CC0-1.0", "--author", "Studio", "--engine", "godot", "--project-root", str(s6_proj)])
        p_in2 = _run_py(asset_script, ["ingest-local", str(slice_wav), "--id", "slice:vo_01", "--type", "audio", "--license", "CC0-1.0", "--author", "Studio", "--engine", "godot", "--project-root", str(s6_proj)])
        p_vf = _run_py(asset_script, ["verify", "--project-root", str(s6_proj)])
        asset_basic = p_in1.returncode == 0 and p_in2.returncode == 0 and p_vf.returncode == 0
        ap_probe = d3_map.get("d3.asset_pipeline")
        asset_full_ai = bool(asset_basic and ap_probe and ap_probe.evidence.get("ai_generated_provenance_ok") and ap_probe.evidence.get("godot_import_nonfail"))
        if asset_full_ai:
            s6_score += 1.5
        elif asset_basic:
            s6_score += 0.5

    tel_ok = False
    if tel_script.is_file():
        s6_sim = sdir / "slice_telemetry.jsonl"
        p1 = _run_py(tel_script, ["simulate", "--output", str(s6_sim), "--players", "30", "--seed", "11"])
        p2 = _run_py(tel_script, ["validate", str(s6_sim)])
        p3 = _run_py(tel_script, ["analyze", str(s6_sim), "--enforce-guardrails"])
        tel_ok = p1.returncode == 0 and p2.returncode == 0 and p3.returncode == 0
        if tel_ok:
            s6_score += 1.0

    rc_p = d3_map.get("d3.release_compliance_pipeline")
    ledger_linked = bool(asset_full_ai and rc_p and rc_p.passed)
    if ledger_linked:
        s6_score += 1.0

    _record_contract(
        "s6_provenance_telemetry",
        {"schema_version": "1.0.0", "upstream_sha256": chain_hashes["s5_visual_rig_vfx"], "passed": s6_score >= 3.5, "asset_basic": asset_basic, "asset_full_ai": asset_full_ai, "telemetry_ok": tel_ok, "ledger_linked": ledger_linked},
    )
    dim.probes.append(
        ProbeResult("d4.s6_provenance_telemetry", "M5 · Asset Provenance (GLB+WAV) + Telemetry + Authorship Ledger", "D4", round(s6_score, 2), 3.5, _status_for(s6_score, 3.5), f"asset_basic={asset_basic}, asset_ai_import={asset_full_ai}, telemetry={tel_ok}, ledger={ledger_linked}")
    )

    s7_script = root / "scripts/release_compliance_pipeline.py"
    if not s7_script.is_file():
        s7_score, s7_status, s7_detail = 0.0, "missing_script", "Blocked: scripts/release_compliance_pipeline.py absent"
    else:
        s7_elf = sdir / "libslice.so"
        s7_elf.write_bytes(build_elf64_so(16384))
        s7_ran, _ = _run_slice_stage_cli(s7_script, ["audit-elf", "elf", "16kb", "android"], s7_elf)
        s7_ok = s7_ran and bool(rc_p and rc_p.passed)
        s7_score = 3.0 if s7_ok else (1.5 if s7_ran and rc_p and rc_p.score > 0 else 0.0)
        s7_status = _status_for(s7_score, 3.0)
        s7_detail = "Slice release compliance & 16KB ELF gate verified" if s7_ok else "Slice release compliance stage incomplete"
    _record_contract("s7_release_compliance", {"schema_version": "1.0.0", "upstream_sha256": chain_hashes["s6_provenance_telemetry"], "passed": s7_score >= 3.0})
    dim.probes.append(ProbeResult("d4.s7_release_compliance", "M6 · Release Compliance & Binary Gate Contract", "D4", s7_score, 3.0, s7_status, s7_detail))

    s8_script = root / "scripts/engine_qa_pipeline.py"
    if not s8_script.is_file():
        s8_score, s8_status, s8_detail, s8_ev = 0.0, "missing_script", "Blocked: scripts/engine_qa_pipeline.py absent (no executable Default-FAIL gate)", {}
    else:
        mod = _load_module(s8_script, "d4_qa_gate")
        subs = _extract_subparsers(_discover_parser(mod))
        empty_gate = sdir / "m6_gate_empty.json"
        full_gate = sdir / "m6_gate_full.json"
        tampered_gate = sdir / "m6_gate_tampered.json"
        empty_gate.write_text(json.dumps({"milestone": "M6", "checks": []}), encoding="utf-8")
        full_gate.write_text(
            json.dumps({
                "milestone": "M6",
                "commit_sha": _git_head(root),
                "evidence_hashes": chain_hashes,
                "checks": [
                    {"id": k, "passed": True, "exit_code": 0, "artifact_path": str(sdir / f"{k}_contract.json"), "sha256": v}
                    for k, v in chain_hashes.items()
                ],
            }, indent=2),
            encoding="utf-8",
        )
        tampered_hashes = dict(chain_hashes)
        tampered_hashes["s5_visual_rig_vfx"] = "0" * 64
        tampered_gate.write_text(
            json.dumps({
                "milestone": "M6",
                "commit_sha": _git_head(root),
                "evidence_hashes": tampered_hashes,
                "checks": [
                    {
                        "id": k,
                        "passed": True,
                        "exit_code": 0,
                        "artifact_path": str(sdir / f"{k}_contract.json"),
                        "sha256": tampered_hashes[k],
                    }
                    for k in chain_hashes
                ],
            }, indent=2),
            encoding="utf-8",
        )
        ok_flip, d_flip = _run_discriminating_probe(
            s8_script, mod, subs,
            subcmd_keywords=["audit-gate", "gate", "milestone", "verdict"],
            fn_keywords=["gate", "milestone", "verdict"],
            good_target=full_gate, bad_target=empty_gate,
        )
        ok_tamper, d_tamper = _run_discriminating_probe(
            s8_script, mod, subs,
            subcmd_keywords=["audit-gate", "gate", "milestone", "verdict"],
            fn_keywords=["gate", "milestone", "verdict"],
            good_target=full_gate, bad_target=tampered_gate,
        )
        s8_score = (1.5 if ok_flip else 0.0) + (1.5 if ok_tamper else 0.0)
        s8_status = _status_for(s8_score, 3.0)
        s8_detail = f"default_fail_flip={ok_flip}, sha256_tamper_caught={ok_tamper}"
        s8_ev = {"flip": d_flip, "sha256_tamper": d_tamper}
    dim.probes.append(ProbeResult("d4.s8_qa_default_fail_gate", "M6 · QA Default-FAIL Gate (SHA-256 tamper proof)", "D4", s8_score, 3.0, s8_status, s8_detail, s8_ev))

    return dim


def evaluate_d5(root: Path, d1: DimensionResult, d3: DimensionResult, d4: DimensionResult) -> DimensionResult:
    dim = DimensionResult(id="D5", name="2026 Compliance, License-Trap & Anti-MAST Rigor", max_score=15.0)
    docs_corpus = _collect_text_corpus(root, [".agents/skills", "studio", "GEMINI.md", "PRODUCTION.md"])
    script_chunks: list[str] = []
    if (root / "scripts").is_dir():
        for sp in sorted((root / "scripts").glob("*.py")):
            if sp.name in {"studio_benchmark.py", "test_studio_benchmark.py"} or sp.name.startswith("test_"):
                continue
            script_chunks.append(_read_text(sp))
    scripts_corpus = "\n".join(script_chunks)

    trap_patterns: list[tuple[str, str | list[str]]] = [
        ("flux_kontext_nc", r"FLUX\.1[\s_-]*Kontext"),
        ("bria_rmbg2_nc", r"RMBG[\s_-]*2\.0"),
        ("partfield_partuv_nc", r"\bPartField\b|\bPartUV\b"),
        ("flux2_qwen21_nc", r"FLUX\.2[\s_-]*\[?klein\]?[\s_-]*9B|Qwen-Image[\s_-]*2\.1"),
        ("f5_tts_nc", r"\bF5-TTS\b"),
        ("fish_speech_nc", r"Fish[\s_-]*Speech"),
        ("mmaudio_nc", r"\bMMAudio\b"),
        ("deprecated_hume_tts1", [r"\bHume\b", r"\btts-1\b"]),
        ("litigated_suno_udio", [r"\bSuno\b", r"\bUdio\b"]),
        ("pickle_vs_safetensors", [r"safetensors", r"\.pkl|\.ckpt|pickle"]),
        ("clean_indemnified_vendors", r"(?:Adobe\s*)?Firefly|\bEdify\b|\bBria\b.{0,30}commercial"),
    ]
    doc_frac, doc_hit, doc_miss = _pattern_coverage(docs_corpus, trap_patterns)
    script_trap_count = len(trap_patterns) - 1
    scr_frac, scr_hit, scr_miss = _pattern_coverage(scripts_corpus, trap_patterns[:script_trap_count])
    score_1 = round(2.0 * doc_frac + 2.0 * scr_frac, 2)
    dim.probes.append(
        ProbeResult(
            id="d5.nc_and_deprecated_traps",
            name="2026 NC Weights, Deprecated TTS, Litigated Music & Pickle Guardrails",
            dimension="D5",
            score=score_1,
            max_score=4.0,
            status=_status_for(score_1, 4.0),
            details=f"docs={len(doc_hit)}/{len(trap_patterns)}, machine_checked={len(scr_hit)}/{script_trap_count}",
            evidence={"doc_missing": doc_miss, "script_missing": scr_miss},
        )
    )

    hw_pats: list[tuple[str, str | list[str]]] = [
        ("rtx5080_sm120_cuda128", [r"sm_120|RTX\s*5080", r"CUDA\s*12\.8"]),
        ("hymotion_24gb_vram", [r"HY-Motion", r"24\s*GB"]),
    ]
    hw_doc_frac, hw_hit, hw_miss = _pattern_coverage(docs_corpus, hw_pats)
    hw_scr_frac, _, hw_scr_miss = _pattern_coverage(scripts_corpus, hw_pats)
    score_2 = round(1.4 * hw_doc_frac + 0.6 * hw_scr_frac, 2)
    dim.probes.append(
        ProbeResult(
            id="d5.hardware_2026_guardrails",
            name="2026 Hardware Guardrails (RTX 5080 sm_120/CUDA 12.8+, HY-Motion 24GB)",
            dimension="D5",
            score=score_2,
            max_score=2.0,
            status=_status_for(score_2, 2.0),
            details=f"docs_matched={hw_hit}, doc_missing={hw_miss}, script_missing={hw_scr_miss}",
            evidence={"doc_missing": hw_miss, "script_missing": hw_scr_miss},
        )
    )

    statutes: list[tuple[str, str | list[str]]] = [
        ("eu_ai_act_art50_2026", [r"Art(?:icle)?\.?\s*50", r"Aug(?:ust)?\s*2,?\s*2026|50\(4\)|15M"]),
        ("usco_part2_thaler", r"Thaler\s+v\.?\s+Perlmutter|USCO\s*Part\s*2|human_authorship_ledger"),
        ("steam_jan16_2026", r"Jan(?:uary)?\s*16,?\s*2026|adult-only\s+Live-Gen|backend\s+code.{0,30}exempt"),
        ("voice_likeness_elvis_ab2602", r"ELVIS\s*Act|TN\s*ELVIS|NO\s*FAKES"),
    ]
    score_3 = 0.0
    ev_3: dict[str, Any] = {}
    for sname, pat in statutes:
        in_doc = _pattern_coverage(docs_corpus, [(sname, pat)])[0] >= 1.0
        in_scr = _pattern_coverage(scripts_corpus, [(sname, pat)])[0] >= 1.0
        score_3 += (0.5 if in_doc else 0.0) + (0.5 if in_scr else 0.0)
        ev_3[sname] = {"doc": in_doc, "script": in_scr}

    mobile_parts: list[tuple[str, str | list[str]]] = [
        ("google_play_ai_report", r"Google\s*Play.{0,60}in-app\s+\bAI\b\s+report|google_play_in_app_ai_reporting"),
        ("apple_2_5_19", r"(?:§\s*2\.5\.19|2\.5\.19|section_2_5_19)"),
        ("itch_anti_slop", r"itch\.io.{0,60}(?:anti-slop|\bAI\b\s+disclosure|generative\s+\bAI\b)|itch_io_ai_disclosure"),
    ]
    mob_doc_frac, _, mob_doc_miss = _pattern_coverage(docs_corpus, mobile_parts)
    mob_scr_frac, _, mob_scr_miss = _pattern_coverage(scripts_corpus, mobile_parts)
    score_3 += round(0.5 * mob_doc_frac + 0.5 * mob_scr_frac, 2)
    ev_3["mobile_itch_2026"] = {"doc_pct": round(mob_doc_frac * 100, 1), "script_pct": round(mob_scr_frac * 100, 1), "doc_missing": mob_doc_miss, "script_missing": mob_scr_miss}

    dim.probes.append(
        ProbeResult(
            id="d5.legal_2026_statutes",
            name="2026 Statutes (EU AI Act Art.50, USCO/Thaler, Steam Jan'26, ELVIS, Mobile/itch)",
            dimension="D5",
            score=round(score_3, 2),
            max_score=5.0,
            status=_status_for(score_3, 5.0),
            details="; ".join(
                f"{k}({int(v['doc'])}/{int(v['script'])})" if "doc" in v else f"{k}({v['doc_pct']}%/{v['script_pct']}%)"
                for k, v in ev_3.items()
            ),
            evidence=ev_3,
        )
    )

    d1_map = {p.id: p for p in d1.probes}
    d3_map = {p.id: p for p in d3.probes}
    d4_map = {p.id: p for p in d4.probes}
    frontmatter_p = d1_map.get("d1.structured_agent_frontmatter")
    qa_d3 = d3_map.get("d3.engine_qa_pipeline")
    qa_d4 = d4_map.get("d4.s8_qa_default_fail_gate")

    typed_contracts = bool(
        re.search(r"schema_version", scripts_corpus)
        and (
            (qa_d3 is not None and qa_d3.score > 0)
            or len(list((root / ".agents").rglob("*.schema.json"))) >= 2
        )
    )
    single_writer_distinct_reviewer = bool(
        re.search(r"one writer.*different reviewer|single-writer.*reviewer", docs_corpus, re.IGNORECASE)
        and frontmatter_p
        and frontmatter_p.score >= 1.5
    )
    grading_anti_inflation_verified: bool | None = None
    grading_script = root / "scripts/grading_rubric.py"
    if grading_script.is_file():
        grading_anti_inflation_verified = False
        try:
            spec = importlib.util.spec_from_file_location("_studio_bench_grading_rubric", grading_script)
            if spec is not None and spec.loader is not None:
                gr_mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(gr_mod)
                clamp_probe = gr_mod.evaluate_grading_report(
                    {
                        "schema_version": "1.0.0",
                        "grading_id": "bench-clamp-001",
                        "domain": "realistic_3d_humanoid",
                        "artifact_paths": ["hero.glb"],
                        "author_role": "character_artist",
                        "reviewer_role": "art_director",
                        "author_model": "gemini-4-neon",
                        "reviewer_model": "claude-opus-5-5",
                        "raw_score": 9.0,
                        "evidence": [{"type": "oracle", "ref": "qa_check_hero.json", "verified": True}],
                        "defect_flags": ["improper_texture_mapping"],
                        "gaps_to_10": ["Texture mapping broken across torso UV shell."],
                        "rationale": "Severe UV texture mapping defect detected by Blender QA oracle.",
                    }
                )
                self_rev_probe = gr_mod.evaluate_grading_report(
                    {
                        "schema_version": "1.0.0",
                        "grading_id": "bench-self-001",
                        "domain": "engineering_code",
                        "artifact_paths": ["scripts/grading_rubric.py"],
                        "author_role": "game_programmer",
                        "reviewer_role": "game_programmer",
                        "raw_score": 8.0,
                        "evidence": [{"type": "oracle", "ref": "tests.log", "verified": True}],
                        "defect_flags": [],
                        "gaps_to_10": ["Needs review."],
                        "rationale": "Self-review probe.",
                    }
                )
                grading_anti_inflation_verified = bool(
                    clamp_probe.get("valid") is True
                    and clamp_probe.get("final_score", 10.0) <= 2.9
                    and clamp_probe.get("action") == "DISCARD"
                    and clamp_probe.get("trigger_deep_research") is True
                    and self_rev_probe.get("valid") is False
                    and self_rev_probe.get("verdict") == "REJECT"
                )
        except Exception:
            grading_anti_inflation_verified = False

    default_fail_gate_executed = bool(
        qa_d3 is not None
        and qa_d3.evidence.get("default_fail_gate", {}).get("good_rc") == 0
        and qa_d3.evidence.get("default_fail_gate", {}).get("bad_rc", 0) != 0
        and qa_d4 is not None
        and qa_d4.passed
        and (grading_anti_inflation_verified is not False)
    )
    readonly_eval_guard = bool(
        frontmatter_p and len(frontmatter_p.evidence.get("isolated_reviewers", [])) >= 3
    )
    score_4 = (
        (1.0 if typed_contracts else 0.0)
        + (1.0 if single_writer_distinct_reviewer else 0.0)
        + (1.0 if default_fail_gate_executed else 0.0)
        + (1.0 if readonly_eval_guard else 0.0)
    )
    dim.probes.append(
        ProbeResult(
            id="d5.anti_mast_rigor",
            name="Anti-MAST Rigor (Typed Contracts, Single-Writer, Executed Default-FAIL & Grading Caps, Read-Only QA)",
            dimension="D5",
            score=score_4,
            max_score=4.0,
            status=_status_for(score_4, 4.0),
            details=(
                f"typed_contracts={typed_contracts}, single_writer_globs={single_writer_distinct_reviewer}, "
                f"default_fail_executed={default_fail_gate_executed}, grading_anti_inflation={grading_anti_inflation_verified}, "
                f"readonly_reviewers={readonly_eval_guard}"
            ),
            evidence={
                "typed_contracts": typed_contracts,
                "single_writer_globs": single_writer_distinct_reviewer,
                "default_fail_executed": default_fail_gate_executed,
                "grading_anti_inflation_verified": grading_anti_inflation_verified,
                "readonly_reviewers": readonly_eval_guard,
            },
        )
    )

    return dim


def run_benchmark(root: Path) -> dict[str, Any]:
    start = time.perf_counter()
    root = root.resolve()
    with tempfile.TemporaryDirectory(prefix="studio_bench_") as tmp_name:
        tmp = Path(tmp_name)
        d1 = evaluate_d1(root)
        d2 = evaluate_d2(root)
        d3 = evaluate_d3(root, tmp)
        d4 = evaluate_d4(root, tmp, d3)
        d5 = evaluate_d5(root, d1, d3, d4)

    dims = [d1, d2, d3, d4, d5]
    total_score = round(sum(d.score for d in dims), 2)
    max_score = round(sum(d.max_score for d in dims), 2)
    all_probes = [p for d in dims for p in d.probes]
    failing = [
        {
            "id": p.id,
            "dimension": p.dimension,
            "name": p.name,
            "score": round(p.score, 2),
            "max_score": round(p.max_score, 2),
            "status": p.status,
            "details": p.details,
        }
        for p in all_probes
        if not p.passed
    ]
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 1)

    return {
        "schema_version": SCHEMA_VERSION,
        "benchmark_version": BENCHMARK_VERSION,
        "repo_root": str(root),
        "git_head": _git_head(root),
        "elapsed_ms": elapsed_ms,
        "total_score": total_score,
        "max_score": max_score,
        "grade": _grade_for(total_score),
        "dimensions": [d.to_dict() for d in dims],
        "failing_probes": failing,
        "summary": {
            "total_probes": len(all_probes),
            "passed_probes": sum(1 for p in all_probes if p.status == "pass"),
            "partial_probes": sum(1 for p in all_probes if p.status == "partial"),
            "failed_probes": sum(1 for p in all_probes if p.status == "fail"),
            "missing_scripts": sum(1 for p in all_probes if p.status == "missing_script"),
        },
    }


def format_human_scorecard(report: dict[str, Any]) -> str:
    lines = [
        "=" * 78,
        f"AI GAME PRODUCTION STUDIO BENCHMARK v{report['benchmark_version']}  |  HEAD: {report['git_head']}  |  {report['elapsed_ms']} ms",
        f"TOTAL SCORE: {report['total_score']:.2f} / {report['max_score']:.2f}  (Grade {report['grade']})",
        "=" * 78,
        f"{'Dim':<5} {'Dimension Name':<46} {'Score':>12} {'Pct':>8}",
        "-" * 78,
    ]
    for dim in report["dimensions"]:
        pct = (dim["score"] / dim["max_score"] * 100.0) if dim["max_score"] else 0.0
        lines.append(f"{dim['id']:<5} {dim['name']:<46} {dim['score']:>5.2f}/{dim['max_score']:<6.2f} {pct:>7.1f}%")
    lines.append("-" * 78)
    s = report["summary"]
    lines.append(
        f"Probes: {s['passed_probes']} pass, {s['partial_probes']} partial, "
        f"{s['failed_probes']} fail, {s['missing_scripts']} missing_script (total {s['total_probes']})"
    )
    if report["failing_probes"]:
        lines.append("")
        lines.append("NON-PASSING PROBES:")
        for fp in report["failing_probes"]:
            lines.append(
                f"  [{fp['status'].upper():<14}] {fp['id']:<34} "
                f"{fp['score']:>4.2f}/{fp['max_score']:<4.2f}  {fp['details']}"
            )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="studio_benchmark.py",
        description="Deterministic, stdlib-only 0-100 benchmark for the AI Game Production Studio.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Repository root directory to benchmark (default: parent of scripts/)",
    )
    parser.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON scorecard to stdout")
    parser.add_argument("--output", type=Path, default=None, help="Write JSON scorecard to file path")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if any probe is non-passing or total_score < --min-score",
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=85.0,
        help="Minimum passing score under --strict (default: 85.0)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = run_benchmark(args.root)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if args.as_json:
        print(json.dumps(report, indent=2))
    else:
        print(format_human_scorecard(report))
    if args.strict and (report["failing_probes"] or report["total_score"] < args.min_score):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
