#!/usr/bin/env python3
from __future__ import annotations

import argparse, base64, json, sys, time
from pathlib import Path
from typing import Any, Callable

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.desktop_computer_use_guards import (
    ALLOWED_TOOLS, AuditLogger, DEFAULT_ALLOW_PROCESSES, DEFAULT_AUDIT_DIR,
    DEFAULT_MAX_ACTIONS, DEFAULT_MIN_ACTION_INTERVAL_S, SCHEMA_VERSION,
    check_cursor_safety, clamp_client_coords, normalize_key_token,
    reject_unscoped_target, validate_allow_processes, validate_audit_path,
    validate_key_chord, validate_rate_budget, validate_text_input,
    validate_title_regex, validate_wait_seconds,
)
from scripts.desktop_computer_use_win32 import (
    EXPECTED_INPUT_SIZE, GuardrailViolation, INPUT, LiveWin32Provider,
    Win32Provider, WindowInfo, encode_utf16_code_units,
)


class JailedComputerUseServer:
    def __init__(
        self,
        *,
        allow_processes: list[str] | tuple[str, ...],
        allow_title_regex: str,
        provider: Win32Provider,
        audit_dir: Path | str = DEFAULT_AUDIT_DIR,
        audit_log: Path | str | None = None,
        session_id: str | None = None,
        max_actions: int = DEFAULT_MAX_ACTIONS,
        min_action_interval_s: float = DEFAULT_MIN_ACTION_INTERVAL_S,
        sleep_fn: Callable[[float], Any] = time.sleep,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        self.allow_processes = validate_allow_processes(allow_processes)
        raw_rx, compiled = validate_title_regex(allow_title_regex)
        self.max_actions, self.min_action_interval_s = validate_rate_budget(max_actions, min_action_interval_s)
        self.allow_title_regex_raw = raw_rx
        self.allow_title_regex = compiled
        self.provider = provider
        self.audit = AuditLogger(audit_dir=audit_dir, session_id=session_id, audit_log=audit_log)
        self._sleep_fn = sleep_fn
        self._clock_fn = clock_fn
        self._action_count = 0
        self._last_input_ts: float | None = None
        self._last_programmatic_cursor: tuple[int, int] | None = None

    def list_tools(self) -> tuple[str, ...]:
        return ALLOWED_TOOLS

    def call_tool(self, name: str, **kwargs: Any) -> dict[str, Any]:
        if name not in ALLOWED_TOOLS:
            self.audit.record(tool=name, args=kwargs, verdict="DENY", reason="G3_UNKNOWN_TOOL")
            raise GuardrailViolation("G3", f"Tool '{name}' is outside the 5-tool jailed surface")
        return getattr(self, name)(**kwargs)

    def _enforce_action_cap(self) -> None:
        if self._action_count >= self.max_actions:
            raise GuardrailViolation("G5", f"Session action cap reached ({self.max_actions})")

    def _enforce_input_rate_limit(self) -> None:
        if self.min_action_interval_s <= 0.0 or self._last_input_ts is None:
            return
        elapsed = float(self._clock_fn()) - self._last_input_ts
        if elapsed < self.min_action_interval_s:
            self._sleep_fn(self.min_action_interval_s - elapsed)

    def _verify_foreground_window(self) -> WindowInfo:
        win = self.provider.get_foreground_window()
        if win is None:
            raise GuardrailViolation("G2", "No active foreground window")
        if getattr(win, "is_minimized", False):
            raise GuardrailViolation("G2", f"Foreground window hwnd={win.hwnd} is minimized")
        if win.process_name.strip().lower() not in self.allow_processes:
            raise GuardrailViolation("G2", f"Foreground process '{win.process_name}' (pid={win.pid}) not in {sorted(self.allow_processes)}")
        if not self.allow_title_regex.search(win.title or ""):
            raise GuardrailViolation("G2", f"Foreground title '{win.title}' does not match '{self.allow_title_regex_raw}'")
        if win.client_width <= 0 or win.client_height <= 0:
            raise GuardrailViolation("G2", "Foreground window has empty client rect")
        return win

    def _verify_physical_cursor_safety(self) -> tuple[int, int]:
        pos = check_cursor_safety(self.provider.get_cursor_pos(), self._last_programmatic_cursor)
        if self._last_programmatic_cursor is None:
            self._last_programmatic_cursor = pos
        return pos

    def snapshot_window(self, *, target: str | None = None) -> dict[str, Any]:
        win: WindowInfo | None = None
        try:
            reject_unscoped_target(target)
            self._enforce_action_cap()
            win = self._verify_foreground_window()
            png_bytes = self.provider.capture_window_png(win.hwnd, win.client_width, win.client_height)
            self._action_count += 1
            self.audit.record(tool="snapshot_window", args={"target": target}, verdict="ALLOW", window=win)
            return {
                "schema_version": SCHEMA_VERSION, "tool": "snapshot_window",
                "hwnd": win.hwnd, "pid": win.pid, "process_name": win.process_name, "title": win.title,
                "width": win.client_width, "height": win.client_height,
                "png_base64": base64.b64encode(png_bytes).decode("ascii"),
            }
        except GuardrailViolation as exc:
            self.audit.record(tool="snapshot_window", args={"target": target}, verdict="DENY", reason=str(exc), window=win)
            raise

    def click(self, *, x: int, y: int, button: str = "left", clicks: int = 1, target: str | None = None) -> dict[str, Any]:
        win: WindowInfo | None = None
        args = {"x": x, "y": y, "button": button, "clicks": clicks, "target": target}
        try:
            reject_unscoped_target(target)
            self._enforce_action_cap()
            if button not in ("left", "right", "middle"):
                raise GuardrailViolation("G2", f"Unsupported mouse button: '{button}'")
            if isinstance(clicks, bool) or not isinstance(clicks, int) or clicks not in (1, 2):
                raise GuardrailViolation("G2", f"clicks must be 1 or 2, got {clicks!r}")
            self._enforce_input_rate_limit()
            self._verify_physical_cursor_safety()
            win = self._verify_foreground_window()
            sx, sy = clamp_client_coords(win, x, y)
            if not self.provider.verify_point_belongs_to_window(win.hwnd, sx, sy):
                raise GuardrailViolation("G2", f"Screen point ({sx}, {sy}) is occluded or outside foreground window hwnd={win.hwnd}")
            try:
                self.provider.send_click(sx, sy, button, clicks)
            except RuntimeError as exc:
                raise GuardrailViolation("G2", str(exc)) from exc
            self._last_programmatic_cursor = (sx, sy)
            self._last_input_ts = float(self._clock_fn())
            self._action_count += 1
            self.audit.record(tool="click", args=args, verdict="ALLOW", window=win)
            return {
                "schema_version": SCHEMA_VERSION, "tool": "click",
                "client_xy": [x, y], "screen_xy": [sx, sy], "button": button, "clicks": clicks,
            }
        except GuardrailViolation as exc:
            self.audit.record(tool="click", args=args, verdict="DENY", reason=str(exc), window=win)
            raise

    def type_text(self, *, text: str, target: str | None = None) -> dict[str, Any]:
        win: WindowInfo | None = None
        args = {"length": len(text) if isinstance(text, str) else -1, "target": target}
        try:
            reject_unscoped_target(target)
            self._enforce_action_cap()
            checked = validate_text_input(text)
            self._enforce_input_rate_limit()
            self._verify_physical_cursor_safety()
            win = self._verify_foreground_window()
            self.provider.send_unicode_text(checked)
            self._last_input_ts = float(self._clock_fn())
            self._action_count += 1
            self.audit.record(tool="type_text", args=args, verdict="ALLOW", window=win)
            return {"schema_version": SCHEMA_VERSION, "tool": "type_text", "chars_sent": len(checked)}
        except GuardrailViolation as exc:
            self.audit.record(tool="type_text", args=args, verdict="DENY", reason=str(exc), window=win)
            raise

    def press_keys(self, *, keys: list[str], target: str | None = None) -> dict[str, Any]:
        win: WindowInfo | None = None
        args = {"keys": list(keys) if isinstance(keys, (list, tuple)) else keys, "target": target}
        pressed: list[str] = []
        try:
            reject_unscoped_target(target)
            self._enforce_action_cap()
            if not isinstance(keys, (list, tuple)):
                raise GuardrailViolation("G4", "keys must be a list of key strings")
            normalized = validate_key_chord(keys)
            self._enforce_input_rate_limit()
            self._verify_physical_cursor_safety()
            win = self._verify_foreground_window()
            try:
                for key in normalized:
                    self.provider.send_key_down(key)
                    pressed.append(key)
            finally:
                for key in reversed(pressed):
                    try:
                        self.provider.send_key_up(key)
                    except Exception:
                        pass
            self._last_input_ts = float(self._clock_fn())
            self._action_count += 1
            self.audit.record(tool="press_keys", args={"keys": normalized}, verdict="ALLOW", window=win)
            return {"schema_version": SCHEMA_VERSION, "tool": "press_keys", "keys": normalized}
        except GuardrailViolation as exc:
            self.audit.record(tool="press_keys", args=args, verdict="DENY", reason=str(exc), window=win)
            raise

    def wait(self, *, seconds: float) -> dict[str, Any]:
        args = {"seconds": seconds}
        try:
            self._enforce_action_cap()
            sec = validate_wait_seconds(seconds)
            self._sleep_fn(sec)
            self._action_count += 1
            self.audit.record(tool="wait", args={"seconds": sec}, verdict="ALLOW")
            return {"schema_version": SCHEMA_VERSION, "tool": "wait", "slept_s": sec}
        except GuardrailViolation as exc:
            self.audit.record(tool="wait", args=args, verdict="DENY", reason=str(exc))
            raise


class _NoopProvider:
    def get_foreground_window(self) -> WindowInfo | None: return None
    def get_cursor_pos(self) -> tuple[int, int]: return (100, 100)
    def verify_point_belongs_to_window(self, hwnd: int, screen_x: int, screen_y: int) -> bool: return False
    def capture_window_png(self, hwnd: int, width: int, height: int) -> bytes: return b""
    def send_click(self, screen_x: int, screen_y: int, button: str, clicks: int) -> None: return None
    def send_unicode_text(self, text: str) -> None: return None
    def send_key_down(self, key: str) -> None: return None
    def send_key_up(self, key: str) -> None: return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="desktop_computer_use_mcp.py",
        description="Window-jailed Win32 desktop computer-use MCP server enforcing guardrails G1-G6.",
    )
    parser.add_argument("--allow-process", default=",".join(DEFAULT_ALLOW_PROCESSES), help="Comma-separated process allowlist (G1).")
    parser.add_argument("--allow-title-regex", required=True, help="Required regex matching allowed foreground titles (G1).")
    parser.add_argument("--audit-dir", default=str(DEFAULT_AUDIT_DIR), help="Append-only JSONL audit directory outside game/ (G6).")
    parser.add_argument("--audit-log", default=None, help="Explicit append-only JSONL audit file outside game/ (overrides --audit-dir, G6).")
    parser.add_argument("--max-actions", type=int, default=DEFAULT_MAX_ACTIONS, help="Maximum total actions per session (G5).")
    parser.add_argument("--min-action-interval-s", type=float, default=DEFAULT_MIN_ACTION_INTERVAL_S, help="Min interval seconds between inputs (G5).")
    parser.add_argument("--list-tools", action="store_true", help="Validate G1/G5/G6 flags, print the 5 jailed tools, and exit.")
    return parser


def _serve_mcp(controller: JailedComputerUseServer) -> int:
    from mcp.server.fastmcp import FastMCP

    app = FastMCP("desktop_computer_use")

    @app.tool()
    def snapshot_window(target: str | None = None) -> dict[str, Any]:
        return controller.snapshot_window(target=target)

    @app.tool()
    def click(x: int, y: int, button: str = "left", clicks: int = 1, target: str | None = None) -> dict[str, Any]:
        return controller.click(x=x, y=y, button=button, clicks=clicks, target=target)

    @app.tool()
    def type_text(text: str, target: str | None = None) -> dict[str, Any]:
        return controller.type_text(text=text, target=target)

    @app.tool()
    def press_keys(keys: list[str], target: str | None = None) -> dict[str, Any]:
        return controller.press_keys(keys=keys, target=target)

    @app.tool()
    def wait(seconds: float) -> dict[str, Any]:
        return controller.wait(seconds=seconds)

    app.run(transport="stdio")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    procs = [p.strip() for p in str(args.allow_process).split(",") if p.strip()]
    try:
        # WHY(invariant): Validate G1/G5/G6 flags in `JailedComputerUseServer` even under `--list-tools` so plugin profiles fail closed.
        provider: Win32Provider = _NoopProvider() if args.list_tools else LiveWin32Provider()
        ctrl = JailedComputerUseServer(
            allow_processes=procs, allow_title_regex=args.allow_title_regex, provider=provider,
            audit_dir=args.audit_dir, audit_log=args.audit_log,
            max_actions=args.max_actions, min_action_interval_s=args.min_action_interval_s,
        )
    except GuardrailViolation as exc:
        print(json.dumps({"schema_version": SCHEMA_VERSION, "valid": False, "guardrail": exc.guardrail, "error": exc.message}, indent=2), file=sys.stderr)
        return 1
    if args.list_tools:
        print(json.dumps({
            "schema_version": SCHEMA_VERSION, "tools": list(ctrl.list_tools()),
            "allow_processes": sorted(ctrl.allow_processes), "allow_title_regex": ctrl.allow_title_regex_raw,
            "max_actions": ctrl.max_actions, "min_action_interval_s": ctrl.min_action_interval_s,
            "audit_log": str(ctrl.audit.log_path),
        }, indent=2))
        return 0
    return _serve_mcp(ctrl)


__all__ = [
    "ALLOWED_TOOLS", "AuditLogger", "EXPECTED_INPUT_SIZE", "GuardrailViolation", "INPUT",
    "JailedComputerUseServer", "LiveWin32Provider", "SCHEMA_VERSION", "Win32Provider",
    "WindowInfo", "build_parser", "encode_utf16_code_units", "main", "normalize_key_token",
    "validate_allow_processes", "validate_audit_path", "validate_key_chord",
    "validate_text_input", "validate_title_regex",
]

if __name__ == "__main__":
    raise SystemExit(main())
