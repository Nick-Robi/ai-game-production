from __future__ import annotations

from array import array
import json
import math
from pathlib import Path
import re
import statistics
from typing import Any
import zipfile

SCHEMA_VERSION = "1.0.0"
MAX_HEADER_BYTES = 4096
MAX_SOAK_ROWS = 250_000
SEVERE_GPU_STALL_NS = 2_000_000_000
DEFAULT_SCENE_LOAD_MAX_MS = 2500.0
DEFAULT_THIN_SHELL_MAX_MB = 2048.0

SOFTWARE_GL_MARKERS: tuple[str, ...] = (
    "swiftshader", "llvmpipe", "softpipe", "lavapipe",
    "swrast", "pixelflinger", "software rasterizer", "microsoft basic render",
)
DISALLOWED_THERMAL_STATES = frozenset({"critical", "emergency", "shutdown"})
PLATFORM_THERMAL_STATES: dict[str, frozenset[str]] = {
    "ios": frozenset({"nominal", "fair", "serious", "critical"}),
    "android": frozenset({"none", "light", "moderate", "severe", "critical", "emergency", "shutdown"}),
}
SYNTHETIC_LABEL_RE = re.compile(r"(?:synthetic|simulator|emulator|fixture|unknown|placeholder|^(?:n/a|none|tbd|null)$)", re.I)
PII_KEY_RE = re.compile(r"(?:^|_)(?:serial|serial_number|device_serial|imei|udid|idfa|idfv|android_id|mac_address|email|phone)(?:$|_)", re.I)
GIT_SHA40_RE = re.compile(r"^[a-f0-9]{40}$")
ROW_RE = re.compile(rb"([0-9]+),([0-9]+),([0-9]+),([0-9]+),([a-z]+),([0-9]+),([0-9]+)\r?\n?")
JNI_ONCREATE_RE = re.compile(rb"\x00Java_\w+_MainActivity_n_1onCreate\x00")
SO_ABI_PATH_RE = re.compile(r"(?:^|/)lib/([^/]+)/[^/]+\.so$", re.I)


def _unique_object_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("duplicate JSON key in soak header")
    return out


def classify_gpu_renderer(
    renderer: str, vendor: str = "", *, command_issue_ns: int | None = None, gpu_ns: int | None = None,
) -> dict[str, Any]:
    matched: list[str] = []
    for raw in (renderer, vendor):
        if not isinstance(raw, str) or not raw.strip():
            continue
        low = raw.lower()
        matched.extend(m for m in SOFTWARE_GL_MARKERS if m in low and m not in matched)
    stall_issues: list[str] = []
    for label, val in (("command_issue_ns", command_issue_ns), ("gpu_ns", gpu_ns)):
        if val is None or isinstance(val, bool):
            continue
        if not isinstance(val, int):
            stall_issues.append(f"invalid {label}: expected integer nanoseconds")
        elif val > 0 and val >= SEVERE_GPU_STALL_NS:
            stall_issues.append(f"severe GPU stall: {label}={val} ns >= {SEVERE_GPU_STALL_NS} ns")
    is_sw = bool(matched)
    severe_stall = any(s.startswith("severe GPU stall:") for s in stall_issues)
    errors = ([f"software GL renderer/vendor detected: {matched}"] if is_sw else []) + stall_issues
    return {
        "schema_version": SCHEMA_VERSION, "valid": not errors, "is_software_renderer": is_sw,
        "matched_markers": matched, "severe_gpu_stall": severe_stall,
        "renderer": renderer, "vendor": vendor, "errors": errors,
    }


def check_android_jni_entry(
    artifact_path: Path, *, required_abis: tuple[str, ...] = ("arm64-v8a", "x86_64"),
) -> dict[str, Any]:
    if not artifact_path.exists():
        return {"schema_version": SCHEMA_VERSION, "valid": False, "abis_verified": [], "missing_abis": list(required_abis), "errors": [f"Android artifact not found: {artifact_path}"]}
    found_abis: dict[str, list[str]] = {}
    errors: list[str] = []
    if artifact_path.is_file():
        try:
            with zipfile.ZipFile(artifact_path, "r") as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    fname = info.filename.replace("\\", "/")
                    if (m := SO_ABI_PATH_RE.search(fname)) and m.group(1) in required_abis:
                        if JNI_ONCREATE_RE.search(zf.read(info.filename)):
                            found_abis.setdefault(m.group(1), []).append(fname)
        except (OSError, zipfile.BadZipFile) as exc:
            return {"schema_version": SCHEMA_VERSION, "valid": False, "abis_verified": [], "missing_abis": list(required_abis), "errors": [f"{artifact_path}: invalid APK/AAB archive ({exc})"]}
    elif artifact_path.is_dir():
        for fpath in sorted(p for p in artifact_path.rglob("*.so") if p.is_file()):
            rel = fpath.relative_to(artifact_path).as_posix()
            if (m := SO_ABI_PATH_RE.search(rel)) and m.group(1) in required_abis:
                if JNI_ONCREATE_RE.search(fpath.read_bytes()):
                    found_abis.setdefault(m.group(1), []).append(rel)
    else:
        errors.append(f"Unsupported artifact path type: {artifact_path}")
    missing = [abi for abi in required_abis if abi not in found_abis]
    errors.extend(f"Missing JNI MainActivity_n_1onCreate export in lib/{abi}/*.so" for abi in missing)
    return {
        "schema_version": SCHEMA_VERSION, "valid": not errors, "abis_verified": sorted(found_abis.keys()),
        "matched_entries": found_abis, "missing_abis": missing, "errors": errors,
    }


def _validate_header(raw_line: bytes, scene_load_max_ms: float, thin_shell_max_mb: float) -> tuple[dict[str, Any], list[str]]:
    if not raw_line:
        raise ValueError("empty soak trace")
    if len(raw_line) > MAX_HEADER_BYTES:
        raise ValueError(f"soak header exceeds {MAX_HEADER_BYTES} bytes")
    meta = json.loads(raw_line.decode("utf-8"), object_pairs_hook=_unique_object_pairs)
    if not isinstance(meta, dict):
        raise ValueError("soak header must be a JSON object")
    errors = [f"PII or hardware serial key forbidden in soak header: '{k}'" for k in meta if PII_KEY_RE.search(str(k))]
    platform = str(meta.get("platform") or "").strip().lower()
    if platform not in PLATFORM_THERMAL_STATES:
        errors.append(f"invalid platform '{meta.get('platform')}' (expected 'ios' or 'android')")
    req_str = ["source", "platform", "commit", "build_id", "model", "os", "driver", "soc"] + (["gpu"] if platform == "android" else [])
    for key in req_str:
        val = meta.get(key)
        if not isinstance(val, str) or not val.strip() or not val.isprintable():
            errors.append(f"missing or invalid identity field '{key}'")
        elif SYNTHETIC_LABEL_RE.search(val.strip()):
            errors.append(f"disallowed synthetic/placeholder identity '{key}': '{val}'")
    if str(meta.get("source") or "").strip().lower() != "physical":
        errors.append(f"source must be 'physical' (got {meta.get('source')!r})")
    commit = str(meta.get("commit") or "").strip()
    if not GIT_SHA40_RE.fullmatch(commit) or not int(commit, 16):
        errors.append(f"commit must be a non-zero 40-char lowercase Git SHA (got {meta.get('commit')!r})")
    ram_gb = meta.get("ram_gb")
    if isinstance(ram_gb, bool) or not isinstance(ram_gb, int) or ram_gb <= 0:
        errors.append(f"ram_gb must be a positive integer (got {ram_gb!r})")
    gpu_chk = classify_gpu_renderer(
        str(meta.get("renderer") or meta.get("gpu") or meta.get("driver") or ""),
        str(meta.get("vendor") or ""),
        command_issue_ns=meta.get("command_issue_ns"),
        gpu_ns=meta.get("gpu_ns"),
    )
    errors.extend(gpu_chk["errors"])
    if "scene_loads_ms" in meta:
        raw_loads = meta["scene_loads_ms"]
        pairs = list(raw_loads.items()) if isinstance(raw_loads, dict) else ([(f"scene_{i}", v) for i, v in enumerate(raw_loads)] if isinstance(raw_loads, list) else None)
        if pairs is None:
            errors.append("scene_loads_ms must be a dict or list of finite numbers")
        else:
            for sname, ms in pairs:
                if isinstance(ms, bool) or not isinstance(ms, (int, float)) or not math.isfinite(ms) or ms < 0:
                    errors.append(f"invalid scene load duration for '{sname}': {ms!r}")
                elif float(ms) > scene_load_max_ms:
                    errors.append(f"scene load '{sname}'={float(ms):.1f} ms exceeds {scene_load_max_ms:.1f} ms budget")
    if "thin_shell_mb" in meta:
        ts_mb = meta["thin_shell_mb"]
        if isinstance(ts_mb, bool) or not isinstance(ts_mb, (int, float)) or not math.isfinite(ts_mb) or ts_mb <= 0:
            errors.append(f"invalid thin_shell_mb: {ts_mb!r}")
        elif float(ts_mb) > thin_shell_max_mb:
            errors.append(f"thin_shell_mb={float(ts_mb):.1f} MB exceeds {thin_shell_max_mb:.1f} MB budget")
    return meta, errors


def _series_metrics(samples: array, p95_ceiling: float, max_drift_pct: float, p99_ceiling: float | None, label: str, errors: list[str]) -> dict[str, float]:
    ordered = sorted(samples)
    size = len(samples)
    fifth = max(1, size // 5)
    init_med, final_med = statistics.median(samples[:fifth]), statistics.median(samples[-fifth:])
    drift_pct = ((final_med - init_med) * 100.0 / init_med) if init_med > 0 else 0.0
    p95_ms = ordered[(95 * size - 1) // 100] / 1000.0
    p99_ms = ordered[(99 * size - 1) // 100] / 1000.0
    if p95_ms > p95_ceiling:
        errors.append(f"{label} p95={p95_ms:.3f} ms exceeds {p95_ceiling:.3f} ms ceiling")
    if p99_ceiling is not None and p99_ms > p99_ceiling:
        errors.append(f"{label} p99={p99_ms:.3f} ms exceeds {p99_ceiling:.3f} ms ceiling")
    if drift_pct > max_drift_pct:
        errors.append(f"{label} 1st-vs-5th fifth drift {drift_pct:.2f}% exceeds {max_drift_pct:.2f}% ceiling")
    return {"p95_ms": round(p95_ms, 3), "p99_ms": round(p99_ms, 3), "drift_pct": round(drift_pct, 2)}


def _audit_single_device_trace(
    trace_path: Path, *, target_fps: int, min_minutes: float, max_thermal_drift_pct: float,
    max_p95_ms: float, max_p99_ms: float, max_work_p95_ms: float, min_1pct_low_fps: float,
    max_ram_mb: float, scene_load_max_ms: float, thin_shell_max_mb: float,
) -> dict[str, Any]:
    if not trace_path.is_file():
        return {"valid": False, "errors": [f"Device soak trace not found: {trace_path}"], "identity": {}, "metrics": {}}
    try:
        with trace_path.open("rb") as fh:
            meta, errors = _validate_header(fh.readline(MAX_HEADER_BYTES + 1), scene_load_max_ms, thin_shell_max_mb)
            platform = str(meta.get("platform") or "").strip().lower()
            allowed_states = PLATFORM_THERMAL_STATES.get(platform, frozenset()) - DISALLOWED_THERMAL_STATES
            frames, work, peak_ram = array("I"), array("I"), 0
            while raw_row := fh.readline(129):
                m = ROW_RE.fullmatch(raw_row)
                if not m or len(raw_row) > 128 or len(frames) >= MAX_SOAK_ROWS:
                    errors.append(f"invalid or excessive CSV row at index {len(frames) + 1}")
                    break
                idx_v, f_us, w_us, ram_v = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
                st_str, drops, stalls = m.group(5).decode("ascii"), int(m.group(6)), int(m.group(7))
                if idx_v != len(frames) + 1:
                    errors.append(f"non-sequential row index {idx_v} (expected {len(frames) + 1})")
                    break
                if drops > 0 or stalls > 0:
                    errors.append(f"frame drop ({drops}) or PSO stall ({stalls}) at frame {idx_v}")
                    break
                if st_str not in allowed_states:
                    errors.append(f"disallowed thermal state '{st_str}' at frame {idx_v}")
                    break
                if ram_v <= 0 or (max_ram_mb > 0 and ram_v > max_ram_mb):
                    errors.append(f"RAM {ram_v} MB outside (0, {max_ram_mb}] at frame {idx_v}")
                    break
                if f_us <= 0 or w_us <= 0 or f_us > 33000 or w_us > 33000:
                    errors.append(f"timing/hitch >33ms or <=0 at frame {idx_v} (frame_us={f_us}, work_us={w_us})")
                    break
                peak_ram = max(peak_ram, ram_v)
                frames.append(f_us)
                work.append(w_us)
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError) as exc:
        return {"valid": False, "errors": [f"{trace_path.name}: {exc}"], "identity": {}, "metrics": {}}
    if len(frames) < 5:
        errors.append(f"insufficient frames ({len(frames)} < 5)")
        return {"valid": False, "errors": errors, "identity": meta, "metrics": {}}
    elapsed_us = sum(frames)
    duration_min = elapsed_us / 60_000_000.0
    if duration_min < min_minutes:
        errors.append(f"soak duration {duration_min:.2f} min < required {min_minutes:.2f} min")
    if elapsed_us > len(frames) * (1_000_000.0 / float(target_fps) + 0.5):
        errors.append(f"average FPS {len(frames) * 1e6 / elapsed_us:.2f} below target {target_fps}")
    frame_m = _series_metrics(frames, max_p95_ms, max_thermal_drift_pct, max_p99_ms, "frame_us", errors)
    work_m = _series_metrics(work, max_work_p95_ms, max_thermal_drift_pct, None, "work_us", errors)
    fps_1pct_low = round(1000.0 / frame_m["p99_ms"], 3) if frame_m["p99_ms"] > 0 else 0.0
    if fps_1pct_low < min_1pct_low_fps:
        errors.append(f"1% low FPS {fps_1pct_low:.2f} below floor {min_1pct_low_fps:.2f}")
    return {
        "valid": not errors, "errors": errors, "identity": meta,
        "metrics": {
            "samples": len(frames), "duration_minutes": round(duration_min, 3),
            "fps": round(len(frames) * 1e6 / elapsed_us, 3), "fps_1pct_low": fps_1pct_low,
            "peak_ram_mb": peak_ram, "frame": frame_m, "work": work_m,
        },
    }


def audit_device_soak(
    trace_paths: list[Path], *, target_fps: int = 60, min_minutes: float = 15.0,
    max_thermal_drift_pct: float = 15.0, max_p95_ms: float | None = None,
    max_p99_ms: float | None = None, max_work_p95_ms: float | None = None,
    min_1pct_low_fps: float | None = None, max_ram_mb: float = 2048.0,
    scene_load_max_ms: float = DEFAULT_SCENE_LOAD_MAX_MS, thin_shell_max_mb: float = DEFAULT_THIN_SHELL_MAX_MB,
) -> dict[str, Any]:
    if not trace_paths:
        return {"schema_version": SCHEMA_VERSION, "valid": False, "origin_verified": False, "errors": ["At least one device soak trace path is required"], "traces": {}}
    raw_budget = 1000.0 / float(max(1, target_fps))
    eff_p95 = raw_budget * 1.05 if max_p95_ms is None else float(max_p95_ms)
    eff_p99 = raw_budget * 1.25 if max_p99_ms is None else float(max_p99_ms)
    eff_work = raw_budget * 0.65 if max_work_p95_ms is None else float(max_work_p95_ms)
    eff_low = float(target_fps) * 0.80 if min_1pct_low_fps is None else float(min_1pct_low_fps)
    errors: list[str] = []
    traces: dict[str, Any] = {}
    commits: set[str] = set()
    for p in trace_paths:
        rep = _audit_single_device_trace(
            Path(p), target_fps=target_fps, min_minutes=min_minutes,
            max_thermal_drift_pct=max_thermal_drift_pct, max_p95_ms=eff_p95,
            max_p99_ms=eff_p99, max_work_p95_ms=eff_work, min_1pct_low_fps=eff_low,
            max_ram_mb=max_ram_mb, scene_load_max_ms=scene_load_max_ms, thin_shell_max_mb=thin_shell_max_mb,
        )
        key = str(rep["identity"].get("platform") or Path(p).name)
        key = Path(p).name if key in traces else key
        traces[key] = rep
        errors.extend(f"{key}: {err}" for err in rep["errors"])
        c = str(rep["identity"].get("commit") or "")
        if GIT_SHA40_RE.fullmatch(c):
            commits.add(c)
    if len(trace_paths) >= 2 and len(commits) != 1:
        errors.append(f"cross-platform commit SHA mismatch across soak traces: {sorted(commits)}")
    return {
        "schema_version": SCHEMA_VERSION, "valid": not errors,
        # WHY(invariant): Mechanical soak validation cannot certify physical hardware provenance (`audit_device_soak`).
        "origin_verified": False, "errors": errors, "traces": traces,
    }
