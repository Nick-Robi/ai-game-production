#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

SCHEMA_VERSION = "1.0.0"

ENGINES = ("godot", "unity", "unreal", "web", "custom")
DOCTOR_BINARIES = (
    "godot", "godot4", "blender", "rust-blender-mcp", "gltfpack", "vork",
    "colab", "sculta", "sculta-mcp", "forma", "forma-mcp", "material_maker", "node", "npx", "python",
)
GODOT_ERROR_RE = re.compile(r"(?:SCRIPT ERROR:|Parse Error:)")
PERSONAL_PATH_RE = re.compile(
    r"(?:[A-Za-z]:[\\/](?:Users|Unreal|Work|Projects|Dev|Home)[\\/][^\s`\"'<>)]+|"
    r"(?<![A-Za-z0-9_])/(?:Users|home)/[A-Za-z0-9._-]+(?:/[^\s`\"'<>)]*)?)"
)


def redact_personal_paths(text: str) -> str:
    return PERSONAL_PATH_RE.sub("<REDACTED_PATH>", text)


def _tail(text: str, max_lines: int = 40, max_chars: int = 4000) -> str:
    if not text:
        return ""
    return "\n".join(text.splitlines()[-max_lines:])[-max_chars:]


def _split_cmd(cmd: str) -> list[str]:
    text = cmd.strip()
    if not text:
        return []
    tokens = shlex.split(text, posix=(os.name != "nt"))
    if os.name != "nt":
        return tokens
    return [t[1:-1] if len(t) >= 2 and t[0] == t[-1] and t[0] in ('"', "'") else t for t in tokens]


def _probe_binary(bin_name: str, timeout: float) -> dict[str, Any]:
    resolved = shutil.which(bin_name)
    # WHY(compat): `sculta-mcp` ignores --version and starts reading stdio without a file root.
    if resolved is None or bin_name in ("sculta-mcp", "forma-mcp"):
        return {"available": resolved is not None, "version": None}
    flag_sets = [["--version"], ["-v"]] if bin_name == "gltfpack" else [["--version"]]
    last_rc: int | None = None
    last_line: str | None = None
    for flags in flag_sets:
        try:
            proc = subprocess.run([resolved, *flags], capture_output=True, text=True, timeout=timeout, errors="replace")
        except subprocess.TimeoutExpired:
            return {"available": True, "version": None, "probe_error": "TimeoutExpired"}
        except OSError as exc:
            return {"available": True, "version": None, "probe_error": type(exc).__name__}
        last_rc = proc.returncode
        lines = [ln.strip() for ln in f"{proc.stdout or ''}\n{proc.stderr or ''}".splitlines() if ln.strip()]
        last_line = redact_personal_paths(lines[0])[:160] if lines else None
        if proc.returncode == 0 and last_line:
            return {"available": True, "version": last_line}
    out: dict[str, Any] = {"available": True, "version": last_line}
    if last_rc not in (None, 0):
        out["probe_returncode"] = last_rc
    return out


def probe_doctor(timeout: float = 5.0) -> dict[str, Any]:
    bounded_timeout = min(max(0.5, float(timeout)), 5.0)
    tools = {name: _probe_binary(name, bounded_timeout) for name in DOCTOR_BINARIES}
    return {
        "schema_version": SCHEMA_VERSION,
        "command": "doctor",
        "timeout_s": bounded_timeout,
        "tools": tools,
        "available_tools": [k for k, v in tools.items() if v["available"]],
        "missing_tools": [k for k, v in tools.items() if not v["available"]],
    }


def build_smoke_argv(engine: str, project_dir: Path, *, script: Path | None = None, cmd: str | None = None) -> list[str]:
    if engine not in ENGINES:
        raise ValueError(f"Unsupported engine {engine!r}; expected one of {ENGINES}")
    if cmd is not None:
        parsed = _split_cmd(cmd)
        if not parsed:
            raise ValueError("--cmd must not be empty")
        return parsed
    if engine == "godot":
        exe = "godot4" if shutil.which("godot4") and not shutil.which("godot") else "godot"
        tail = ["--script", str(script)] if script is not None else ["--quit-after", "300"]
        return [exe, "--headless", "--path", str(project_dir), *tail]
    if engine == "unity":
        exe = "Unity" if shutil.which("Unity") and not shutil.which("unity") else "unity"
        tail = ["-executeMethod", str(script)] if script is not None else ["-runTests"]
        return [exe, "-batchmode", "-nographics", "-quit", "-projectPath", str(project_dir), *tail]
    if engine == "unreal":
        uproj = next(iter(sorted(project_dir.glob("*.uproject"))), project_dir) if project_dir.is_dir() else project_dir
        tail = ["-run=pythonscript", f"-script={script}"] if script is not None else ["-ExecCmds=Automation RunTests Project;Quit"]
        return ["UnrealEditor-Cmd", str(uproj), "-unattended", "-nop4", "-nosplash", "-NullRHI", *tail]
    if engine == "web":
        target = script
        if target is None:
            cand_tests, cand_root = project_dir / "tests/smoke_test.mjs", project_dir / "smoke_test.mjs"
            target = cand_root if (cand_root.is_file() and not cand_tests.is_file()) else cand_tests
        runner = sys.executable if target.suffix.lower() == ".py" else "node"
        return [runner, str(target)]
    if script is None:
        raise ValueError("custom engine requires --cmd or --script")
    suf = script.suffix.lower()
    if suf == ".py":
        return [sys.executable, str(script)]
    if suf in (".mjs", ".js"):
        return ["node", str(script)]
    return [str(script)]


def _exec_subprocess(argv: list[str], timeout: float) -> tuple[int | None, str, str, list[str], float]:
    t0 = time.monotonic()
    errors: list[str] = []
    exit_code: int | None = None
    stdout_text = ""
    stderr_text = ""
    resolved = shutil.which(argv[0])
    exec_argv = [resolved, *argv[1:]] if resolved else list(argv)
    try:
        proc = subprocess.run(exec_argv, capture_output=True, text=True, timeout=timeout, errors="replace")
        exit_code = proc.returncode
        stdout_text, stderr_text = proc.stdout or "", proc.stderr or ""
        if proc.returncode != 0:
            errors.append(f"Process exited with non-zero code {proc.returncode}")
    except subprocess.TimeoutExpired as exc:
        stdout_text = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr_text = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        errors.append(f"Process timed out after {timeout}s")
    except FileNotFoundError:
        errors.append(f"Executable not found: {argv[0]}")
    except OSError as exc:
        errors.append(f"Failed to execute {argv[0]}: {type(exc).__name__}")
    return exit_code, stdout_text, stderr_text, errors, round((time.monotonic() - t0) * 1000.0, 2)


def _report_payload(command: str, engine: str, **fields: Any) -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "command": command, "engine": engine, **fields}


def _artifact_stamp(path: Path | None) -> tuple[int, int, int] | None:
    if path is None or path.is_symlink() or not path.is_file():
        return None
    info = path.stat()
    return info.st_ino, info.st_mtime_ns, info.st_size


def run_smoke(
    engine: str,
    project_dir: Path,
    *,
    script: Path | None = None,
    cmd: str | None = None,
    state_out: Path | None = None,
    screenshot_out: Path | None = None,
    timeout: float = 60.0,
    out_report: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    argv: list[str] = []
    try:
        argv = build_smoke_argv(engine, project_dir, script=script, cmd=cmd)
    except ValueError as exc:
        errors.append(str(exc))
    if timeout <= 0.0:
        errors.append(f"timeout must be > 0 (got {timeout})")

    outputs = [path for path in (state_out, screenshot_out, out_report) if path is not None]
    try:
        for index, path in enumerate(outputs):
            for other in outputs[:index]:
                if path.resolve() == other.resolve() or (path.exists() and other.exists() and path.samefile(other)):
                    raise ValueError("Smoke state, screenshot and report paths must be distinct")
    except (OSError, RuntimeError, ValueError) as exc:
        errors.append(str(exc))
        out_report = None

    shot_exists = bool(screenshot_out is not None and screenshot_out.is_file())
    if dry_run:
        ok = len(errors) == 0
        return _report_payload(
            "run-smoke", engine, dry_run=True, passed=ok, exit_code=0 if ok else 1, duration_ms=0.0,
            argv=argv, errors=errors, state=None, screenshot_exists=shot_exists, stdout_tail="", stderr_tail="",
        )

    exit_code: int | None = None
    duration_ms, stdout_text, stderr_text, state = 0.0, "", "", None
    if not errors and not project_dir.is_dir():
        errors.append(f"Project directory not found: {project_dir}")
    requested = {"state_out": state_out, "screenshot_out": screenshot_out}
    fresh = set()
    try:
        before = {name: _artifact_stamp(path) for name, path in requested.items()}
    except OSError as exc:
        errors.append(f"Cannot inspect smoke outputs: {exc}")
    if not errors:
        exit_code, stdout_text, stderr_text, exec_errors, duration_ms = _exec_subprocess(argv, timeout)
        errors.extend(exec_errors)
        for name, path in requested.items():
            if path is None:
                continue
            try:
                stamp = _artifact_stamp(path)
                if not stamp or stamp == before[name] or stamp[2] == 0:
                    errors.append(f"Missing, empty or stale {name}: {path}")
                else:
                    fresh.add(name)
            except OSError as exc:
                errors.append(f"Cannot inspect {name}: {exc}")
        if engine == "godot":
            match = GODOT_ERROR_RE.search(stdout_text + "\n" + stderr_text)
            if match:
                errors.append(f"Godot error token detected in output: {match.group(0)}")

    if state_out is not None and "state_out" in fresh:
        try:
            state = json.loads(state_out.read_text(encoding="utf-8"))
            if state is None:
                errors.append("Expected non-null state_out JSON")
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            errors.append(f"Invalid state_out JSON ({state_out}): {exc}")

    report = _report_payload(
        "run-smoke", engine, dry_run=False, passed=len(errors) == 0, exit_code=exit_code, duration_ms=duration_ms,
        argv=argv, errors=errors, state=state,
        screenshot_exists="screenshot_out" in fresh,
        stdout_tail=_tail(stdout_text), stderr_tail=_tail(stderr_text),
    )
    if out_report is not None:
        out_report.parent.mkdir(parents=True, exist_ok=True)
        out_report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def normalize_glb(
    input_path: Path,
    output_path: Path,
    engine: str,
    *,
    extra_flags: list[str] | None = None,
    timeout: float = 60.0,
    dry_run: bool = False,
) -> dict[str, Any]:
    if engine not in ENGINES:
        raise ValueError(f"Unsupported engine {engine!r}; expected one of {ENGINES}")
    parsed_extra = [tok for raw in (extra_flags or []) for tok in _split_cmd(raw)]
    errors: list[str] = []
    if input_path.suffix.lower() == ".vrm":
        errors.append("GAME-001: VRM avatars are excluded from gltfpack pipelines")
    if engine == "unity":
        if any(t == "-cz" or t.startswith("-cz=") for t in parsed_extra):
            errors.append("GAME-002: Unity glTFast 6.2 forbids -cz")
        if any(t == "-tw" or t.startswith("-tw=") for t in parsed_extra):
            errors.append("GAME-002: Unity glTFast 6.2 forbids -tw")
        has_ce_khr = any(t.lower() in {"-ce=khr", "-cekhr"} for t in parsed_extra) or any(
            parsed_extra[i] == "-ce" and parsed_extra[i + 1].lower() == "khr" for i in range(len(parsed_extra) - 1)
        )
        if has_ce_khr:
            errors.append("GAME-002: Unity glTFast 6.2 forbids -ce khr")
    if errors:
        return _report_payload(
            "normalize-glb", engine, dry_run=dry_run, passed=False, guard_status="FAIL",
            exit_code=1, duration_ms=0.0, argv=[], errors=errors, stdout_tail="", stderr_tail="",
        )

    default_flags = ["-kn", "-km", "-ke"] if engine == "unity" else ["-cc"]
    argv = ["gltfpack", "-i", str(input_path), "-o", str(output_path), *default_flags, *parsed_extra]
    if dry_run:
        return _report_payload(
            "normalize-glb", engine, dry_run=True, passed=True, guard_status="PASS",
            exit_code=0, duration_ms=0.0, argv=argv, errors=[], stdout_tail="", stderr_tail="",
        )
    if not input_path.is_file():
        return _report_payload(
            "normalize-glb", engine, dry_run=False, passed=False, guard_status="PASS", exit_code=1,
            duration_ms=0.0, argv=argv, errors=[f"Input asset not found: {input_path}"], stdout_tail="", stderr_tail="",
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        before = _artifact_stamp(output_path)
    except OSError as exc:
        return _report_payload(
            "normalize-glb", engine, dry_run=False, passed=False, guard_status="PASS", exit_code=1,
            duration_ms=0.0, argv=argv, errors=[f"Cannot inspect output GLB: {exc}"], stdout_tail="", stderr_tail="",
        )
    exit_code, stdout_text, stderr_text, exec_errors, duration_ms = _exec_subprocess(argv, timeout)
    if not exec_errors:
        try:
            after = _artifact_stamp(output_path)
            if not after or after == before or not after[2]:
                exec_errors.append(f"Expected output GLB missing, empty or stale after gltfpack: {output_path}")
        except OSError as exc:
            exec_errors.append(f"Cannot inspect output GLB: {exc}")
    return _report_payload(
        "normalize-glb", engine, dry_run=False, passed=len(exec_errors) == 0, guard_status="PASS",
        exit_code=exit_code, duration_ms=duration_ms, argv=argv, errors=exec_errors,
        stdout_tail=_tail(stdout_text), stderr_tail=_tail(stderr_text),
    )


def _preprocess_extra_flag_argv(argv: list[str]) -> list[str]:
    # WHY(compat): `argparse` rejects dash-prefixed values like `--extra-flag -cz` unless joined with `=`.
    out: list[str] = []
    i = 0
    while i < len(argv):
        if argv[i] == "--extra-flag" and i + 1 < len(argv):
            out.append(f"--extra-flag={argv[i + 1]}")
            i += 2
        else:
            out.append(argv[i])
            i += 1
    return out


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="engine_smoke_runner.py", description="Headless engine smoke runner, doctor, and gltfpack wrapper.")
    sub = p.add_subparsers(dest="command", required=True)

    doc = sub.add_parser("doctor", help="Probe local engine/3D toolchain binary availability and versions.")
    doc.add_argument("--timeout", type=float, default=5.0)

    rs = sub.add_parser("run-smoke", help="Run or dry-run a headless engine smoke harness.")
    rs.add_argument("--engine", choices=ENGINES, required=True)
    rs.add_argument("--project-dir", type=Path, required=True)
    rs.add_argument("--script", type=Path, default=None)
    rs.add_argument("--cmd", type=str, default=None)
    rs.add_argument("--state-out", type=Path, default=None)
    rs.add_argument("--screenshot-out", type=Path, default=None)
    rs.add_argument("--timeout", type=float, default=60.0)
    rs.add_argument("--out-report", type=Path, default=None)
    rs.add_argument("--dry-run", action="store_true")

    ng = sub.add_parser("normalize-glb", help="Fail-closed gltfpack wrapper enforcing GAME-001 and GAME-002.")
    ng.add_argument("--input", type=Path, required=True)
    ng.add_argument("--output", type=Path, required=True)
    ng.add_argument("--engine", choices=ENGINES, required=True)
    ng.add_argument("--extra-flag", action="append", default=[], dest="extra_flags")
    ng.add_argument("--timeout", type=float, default=60.0)
    ng.add_argument("--dry-run", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(_preprocess_extra_flag_argv(raw_argv))
    if args.command == "doctor":
        res = probe_doctor(timeout=args.timeout)
        print(json.dumps(res, indent=2))
        return 0
    if args.command == "run-smoke":
        res = run_smoke(
            engine=args.engine, project_dir=args.project_dir, script=args.script, cmd=args.cmd,
            state_out=args.state_out, screenshot_out=args.screenshot_out, timeout=args.timeout,
            out_report=args.out_report, dry_run=args.dry_run,
        )
    elif args.command == "normalize-glb":
        res = normalize_glb(
            input_path=args.input, output_path=args.output, engine=args.engine,
            extra_flags=args.extra_flags, timeout=args.timeout, dry_run=args.dry_run,
        )
    else:
        return 2
    print(json.dumps(res, indent=2))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
