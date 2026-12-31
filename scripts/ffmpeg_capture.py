#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import shlex
import subprocess
import sys
from typing import Any

SCHEMA_VERSION = "1.0.0"
REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CAPTURE_DIR = Path("scratch/captures")
ALLOWED_OUTPUT_EXTENSIONS = frozenset({".mkv", ".mp4", ".mov", ".avi", ".nut"})
CAPTURE_MODES = ("lossless-rgb", "demo-nvenc", "window-print")
_WIN_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")
_SHELL_META_RE = re.compile(r"""[;&|`$<>!^*?\r\n\x00"']""")
_FORBIDDEN_PROTOCOLS = ("pipe:", "concat:", "subfile:", "file:", "fd:", "data:", "crypto:")


def _require_pos_int(val: Any, name: str, *, lo: int = 1, hi: int = 16384) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val < lo or val > hi:
        raise ValueError(f"{name} must be an integer in [{lo}, {hi}], got {val!r}")
    return val


def _require_pos_float(val: Any, name: str, *, lo: float = 0.1, hi: float = 3600.0) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
        raise ValueError(f"{name} must be a finite number, got {val!r}")
    fv = float(val)
    if fv < lo or fv > hi:
        raise ValueError(f"{name}={fv} outside [{lo}, {hi}]")
    return fv


def validate_ffmpeg_bin(ffmpeg_bin: str) -> str:
    if not isinstance(ffmpeg_bin, str):
        raise ValueError("ffmpeg_bin must be a string")
    raw = ffmpeg_bin.strip()
    if not raw or raw.startswith("-") or _SHELL_META_RE.search(raw):
        raise ValueError(f"Invalid ffmpeg binary path: {ffmpeg_bin!r}")
    if Path(raw).stem.lower() != "ffmpeg":
        raise ValueError(f"ffmpeg_bin executable stem must be 'ffmpeg', got {ffmpeg_bin!r}")
    return raw


def validate_output_path(output: Path | str, *, repo_root: Path = REPO_ROOT) -> Path:
    raw = str(output).strip()
    if not raw:
        raise ValueError("Output path must be non-empty")
    if raw.startswith("-"):
        raise ValueError(f"Output path must not start with '-': {raw!r}")
    if any(ord(ch) < 32 for ch in raw) or _SHELL_META_RE.search(raw):
        raise ValueError(f"Output path contains disallowed characters: {raw!r}")
    lower = raw.lower()
    if "://" in lower or lower.startswith(_FORBIDDEN_PROTOCOLS):
        raise ValueError(f"Protocol URI outputs are forbidden: {raw!r}")
    tail = raw[2:] if _WIN_DRIVE_RE.match(raw) else raw
    if ":" in tail:
        raise ValueError(f"Extra colon in output path is forbidden: {raw!r}")
    out_path = Path(raw)
    if out_path.as_posix().startswith("-") or out_path.name.startswith("-"):
        raise ValueError(f"Normalized output path must not start with '-': {out_path.as_posix()!r}")
    if out_path.suffix.lower() not in ALLOWED_OUTPUT_EXTENSIONS:
        raise ValueError(f"Unsupported capture extension '{out_path.suffix}'; allowed: {sorted(ALLOWED_OUTPUT_EXTENSIONS)}")
    resolved = out_path.resolve() if out_path.is_absolute() else (repo_root.resolve() / out_path).resolve()
    game_dir = (repo_root.resolve() / "game").resolve()
    try:
        resolved.relative_to(game_dir)
        in_game = True
    except ValueError:
        in_game = False
    if in_game:
        raise ValueError(f"Capture output must stay outside game/: {out_path}")
    return out_path


def _build_ddagrab_preamble(
    *,
    output: Path | str,
    width: int,
    height: int,
    offset_x: int,
    offset_y: int,
    fps: int,
    duration: float,
    output_idx: int,
    draw_mouse: bool,
    filter_tail: str,
    ffmpeg_bin: str,
    repo_root: Path,
) -> tuple[list[str], float, Path]:
    w, h = _require_pos_int(width, "width"), _require_pos_int(height, "height")
    ox, oy = _require_pos_int(offset_x, "offset_x", lo=0, hi=32768), _require_pos_int(offset_y, "offset_y", lo=0, hi=32768)
    rate, dur = _require_pos_int(fps, "fps", lo=1, hi=240), _require_pos_float(duration, "duration")
    idx = _require_pos_int(output_idx, "output_idx", lo=0, hi=16)
    bin_path = validate_ffmpeg_bin(ffmpeg_bin)
    out_p = validate_output_path(output, repo_root=repo_root)
    dm = 1 if draw_mouse else 0
    # WHY(platform): FFmpeg 9.0.2 ddagrab on Windows d3d11va requires -filter_hw_device gpu before hwdownload.
    flt = f"ddagrab=output_idx={idx}:offset_x={ox}:offset_y={oy}:video_size={w}x{h}:framerate={rate}:draw_mouse={dm}{filter_tail}"
    prefix = [bin_path, "-y", "-init_hw_device", "d3d11va=gpu:0", "-filter_hw_device", "gpu", "-filter_complex", flt]
    return prefix, dur, out_p


def build_lossless_rgb_command(
    *,
    output: Path | str,
    width: int = 1920,
    height: int = 1080,
    offset_x: int = 0,
    offset_y: int = 0,
    fps: int = 60,
    duration: float = 10.0,
    output_idx: int = 0,
    draw_mouse: bool = False,
    ffmpeg_bin: str = "ffmpeg",
    repo_root: Path = REPO_ROOT,
) -> list[str]:
    prefix, dur, out_p = _build_ddagrab_preamble(
        output=output, width=width, height=height, offset_x=offset_x, offset_y=offset_y,
        fps=fps, duration=duration, output_idx=output_idx, draw_mouse=draw_mouse,
        filter_tail=":output_fmt=bgra,hwdownload,format=bgra", ffmpeg_bin=ffmpeg_bin, repo_root=repo_root,
    )
    return prefix + ["-c:v", "libx264rgb", "-crf", "0", "-preset", "ultrafast", "-pix_fmt", "bgr24", "-t", f"{dur:g}", out_p.as_posix()]


def build_demo_nvenc_command(
    *,
    output: Path | str,
    width: int = 1920,
    height: int = 1080,
    offset_x: int = 0,
    offset_y: int = 0,
    fps: int = 60,
    duration: float = 15.0,
    output_idx: int = 0,
    draw_mouse: bool = True,
    qp: int = 14,
    ffmpeg_bin: str = "ffmpeg",
    repo_root: Path = REPO_ROOT,
) -> list[str]:
    qp_val = _require_pos_int(qp, "qp", lo=0, hi=51)
    prefix, dur, out_p = _build_ddagrab_preamble(
        output=output, width=width, height=height, offset_x=offset_x, offset_y=offset_y,
        fps=fps, duration=duration, output_idx=output_idx, draw_mouse=draw_mouse,
        filter_tail=":dup_frames=0", ffmpeg_bin=ffmpeg_bin, repo_root=repo_root,
    )
    return prefix + ["-c:v", "h264_nvenc", "-preset", "p4", "-tune", "hq", "-rc", "constqp", "-qp", str(qp_val), "-t", f"{dur:g}", out_p.as_posix()]


def build_window_print_command(
    *,
    output: Path | str,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    crf: int = 16,
    lossless: bool = False,
    ffmpeg_bin: str = "ffmpeg",
    repo_root: Path = REPO_ROOT,
) -> list[str]:
    w, h = _require_pos_int(width, "width"), _require_pos_int(height, "height")
    rate, crf_val = _require_pos_int(fps, "fps", lo=1, hi=240), _require_pos_int(crf, "crf", lo=0, hi=51)
    bin_path = validate_ffmpeg_bin(ffmpeg_bin)
    out_p = validate_output_path(output, repo_root=repo_root)
    base = [bin_path, "-y", "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{w}x{h}", "-framerate", str(rate), "-i", "pipe:0"]
    if lossless:
        return base + ["-c:v", "libx264rgb", "-crf", "0", "-preset", "ultrafast", "-pix_fmt", "bgr24", out_p.as_posix()]
    return base + ["-c:v", "libx264", "-crf", str(crf_val), "-pix_fmt", "yuv444p", out_p.as_posix()]


def build_capture_spec(
    mode: str,
    *,
    output: Path | str | None = None,
    width: int = 1920,
    height: int = 1080,
    offset_x: int = 0,
    offset_y: int = 0,
    fps: int = 60,
    duration: float = 10.0,
    output_idx: int = 0,
    draw_mouse: bool | None = None,
    qp: int = 14,
    crf: int = 16,
    lossless: bool = False,
    ffmpeg_bin: str = "ffmpeg",
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    if mode not in CAPTURE_MODES:
        raise ValueError(f"Unsupported capture mode: {mode!r}")
    if mode == "lossless-rgb":
        out = output or (DEFAULT_CAPTURE_DIR / "qa_lossless_rgb.mkv")
        cmd = build_lossless_rgb_command(output=out, width=width, height=height, offset_x=offset_x, offset_y=offset_y, fps=fps, duration=duration, output_idx=output_idx, draw_mouse=bool(draw_mouse) if draw_mouse is not None else False, ffmpeg_bin=ffmpeg_bin, repo_root=repo_root)
        qa_safe = True
    elif mode == "demo-nvenc":
        out = output or (DEFAULT_CAPTURE_DIR / "demo_nvenc_60fps.mp4")
        cmd = build_demo_nvenc_command(output=out, width=width, height=height, offset_x=offset_x, offset_y=offset_y, fps=fps, duration=duration, output_idx=output_idx, draw_mouse=True if draw_mouse is None else bool(draw_mouse), qp=qp, ffmpeg_bin=ffmpeg_bin, repo_root=repo_root)
        qa_safe = False
    else:
        out = output or (DEFAULT_CAPTURE_DIR / "window_print.mp4")
        cmd = build_window_print_command(output=out, width=width, height=height, fps=fps, crf=crf, lossless=bool(lossless), ffmpeg_bin=ffmpeg_bin, repo_root=repo_root)
        qa_safe = bool(lossless)
    out_p = validate_output_path(out, repo_root=repo_root)
    return {
        "schema_version": SCHEMA_VERSION, "mode": mode, "output": out_p.as_posix(),
        "qa_color_safe": qa_safe, "command": cmd, "shell_preview": shlex.join(cmd),
    }


def run_capture(
    spec: dict[str, Any],
    *,
    dry_run: bool = False,
    runner: Any = subprocess.run,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    out_p = validate_output_path(spec["output"], repo_root=repo_root)
    cmd = list(spec.get("command") or [])
    if not cmd:
        raise ValueError("Capture command must be non-empty")
    validate_ffmpeg_bin(cmd[0])
    payload = {**spec, "output": out_p.as_posix(), "dry_run": dry_run}
    if dry_run:
        payload["executed"] = False
        payload["returncode"] = 0
        return payload
    out_p.parent.mkdir(parents=True, exist_ok=True)
    proc = runner(cmd, check=False, capture_output=True, text=True)
    payload["executed"] = True
    payload["returncode"] = int(proc.returncode)
    if proc.returncode != 0:
        payload["stderr"] = (proc.stderr or "")[-2000:]
    return payload


def _add_capture_flags(p: argparse.ArgumentParser) -> None:
    p.add_argument("--mode", choices=CAPTURE_MODES, required=True)
    p.add_argument("--output", default=None)
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--offset-x", type=int, default=0)
    p.add_argument("--offset-y", type=int, default=0)
    p.add_argument("--output-idx", type=int, default=0)
    p.add_argument("--fps", type=int, default=60)
    p.add_argument("--duration", type=float, default=10.0)
    p.add_argument("--draw-mouse", action="store_true", default=None)
    p.add_argument("--no-mouse", action="store_true")
    p.add_argument("--qp", type=int, default=14)
    p.add_argument("--crf", type=int, default=16)
    p.add_argument("--lossless", action="store_true")
    p.add_argument("--ffmpeg-bin", default="ffmpeg")
    p.add_argument("--repo-root", type=Path, default=REPO_ROOT)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ffmpeg_capture.py",
        description="Hardened FFmpeg 9.0.2 lossless-rgb QA, demo-nvenc, and window-print capture CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    pb = sub.add_parser("build-cmd", help="Validate arguments and emit the hardened FFmpeg argv spec.")
    _add_capture_flags(pb)
    pc = sub.add_parser("capture", help="Validate and execute (or dry-run) an FFmpeg capture command.")
    _add_capture_flags(pc)
    pc.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    draw_mouse = False if args.no_mouse else (True if args.draw_mouse else None)
    try:
        spec = build_capture_spec(
            args.mode, output=args.output, width=args.width, height=args.height,
            offset_x=args.offset_x, offset_y=args.offset_y, fps=args.fps, duration=args.duration,
            output_idx=args.output_idx, draw_mouse=draw_mouse, qp=args.qp, crf=args.crf,
            lossless=bool(args.lossless), ffmpeg_bin=args.ffmpeg_bin, repo_root=args.repo_root,
        )
        result = spec if args.command == "build-cmd" else run_capture(spec, dry_run=bool(args.dry_run), repo_root=args.repo_root)
    except ValueError as exc:
        print(json.dumps({"schema_version": SCHEMA_VERSION, "valid": False, "error": str(exc)}, indent=2, ensure_ascii=False))
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(result.get("returncode", 0))


if __name__ == "__main__":
    raise SystemExit(main())
