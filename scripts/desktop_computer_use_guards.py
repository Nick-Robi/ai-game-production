#!/usr/bin/env python3
from __future__ import annotations

from datetime import datetime, timezone
import json, math, re, sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.desktop_computer_use_win32 import GuardrailViolation, WindowInfo, encode_utf16_code_units

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = "1.0.0"
DEFAULT_ALLOW_PROCESSES = ("blender.exe", "Unity.exe", "godot.exe")
DEFAULT_AUDIT_DIR = Path("scratch/computer_use_audit")
DEFAULT_MAX_ACTIONS = 200
DEFAULT_MIN_ACTION_INTERVAL_S = 0.05
ALLOWED_TOOLS: tuple[str, ...] = ("snapshot_window", "click", "type_text", "press_keys", "wait")
FORBIDDEN_TARGETS = frozenset({"desktop", "*", "all", "screen", "root", ""})
KILL_SWITCH_BOX_PX = 8
CURSOR_DELTA_ABORT_PX = 40.0
MAX_WAIT_SECONDS = 10.0
MAX_TEXT_LENGTH = 512
_TITLE_SENTINEL_A = "__qzxv_unmatched_probe_a7f3__"
_TITLE_SENTINEL_B = "OTHER_WINDOW_PROBE_91C2"

_KEY_ALIASES: dict[str, str] = {
    "menu": "alt", "lmenu": "alt", "rmenu": "alt", "lalt": "alt", "ralt": "alt",
    "control": "ctrl", "lcontrol": "ctrl", "rcontrol": "ctrl", "lctrl": "ctrl", "rctrl": "ctrl",
    "lshift": "shift", "rshift": "shift",
    "lwin": "win", "rwin": "win", "super": "win", "meta": "win", "cmd": "win", "windows": "win",
    "delete": "del", "escape": "esc",
}

_BLOCKED_SINGLE_KEYS = frozenset({"win"})
_BLOCKED_STANDALONE_KEYS = frozenset({"alt", "f10"})
_BLOCKED_CHORDS: tuple[frozenset[str], ...] = (
    frozenset({"alt", "tab"}), frozenset({"alt", "f4"}), frozenset({"alt", "esc"}),
    frozenset({"alt", "space"}), frozenset({"shift", "f10"}), frozenset({"ctrl", "f4"}),
    frozenset({"ctrl", "alt", "del"}), frozenset({"ctrl", "shift", "esc"}), frozenset({"ctrl", "esc"}),
)


def validate_allow_processes(allow_processes: list[str] | tuple[str, ...]) -> frozenset[str]:
    cleaned = tuple(p.strip().lower() for p in allow_processes if isinstance(p, str) and p.strip())
    if not cleaned:
        raise GuardrailViolation("G1", "--allow-process requires at least one process name")
    for proc in cleaned:
        if proc in FORBIDDEN_TARGETS or "*" in proc or "?" in proc:
            raise GuardrailViolation("G1", f"Unscoped process target forbidden: '{proc}'")
    return frozenset(cleaned)


def validate_title_regex(allow_title_regex: str) -> tuple[str, re.Pattern[str]]:
    if not isinstance(allow_title_regex, str) or not allow_title_regex.strip():
        raise GuardrailViolation("G1", "--allow-title-regex must be a non-empty regex")
    raw_rx = allow_title_regex.strip()
    if raw_rx.lower() in FORBIDDEN_TARGETS:
        raise GuardrailViolation("G1", f"Overly broad title regex forbidden: '{raw_rx}'")
    try:
        compiled = re.compile(raw_rx)
    except re.error as exc:
        raise GuardrailViolation("G1", f"Invalid --allow-title-regex: {exc}") from exc
    if compiled.search("") is not None:
        raise GuardrailViolation("G1", f"Title regex must not match empty titles: '{raw_rx}'")
    # WHY(invariant): Reject if either mixed-case sentinel (`_TITLE_SENTINEL_A` or `_TITLE_SENTINEL_B`) matches so `[A-Z]` or `[a-z]` cannot bypass G1.
    if compiled.search(_TITLE_SENTINEL_A) is not None or compiled.search(_TITLE_SENTINEL_B) is not None:
        raise GuardrailViolation("G1", f"Overly broad match-all title regex forbidden: '{raw_rx}'")
    return raw_rx, compiled


def reject_unscoped_target(target: str | None) -> None:
    if target is not None and target.strip().lower() in FORBIDDEN_TARGETS:
        raise GuardrailViolation("G1", f"Unscoped target '{target}' is forbidden")


def validate_rate_budget(max_actions: int, min_action_interval_s: float) -> tuple[int, float]:
    if isinstance(max_actions, bool) or not isinstance(max_actions, int) or max_actions < 1:
        raise GuardrailViolation("G5", f"max_actions must be an integer >= 1, got {max_actions!r}")
    if (
        isinstance(min_action_interval_s, bool)
        or not isinstance(min_action_interval_s, (int, float))
        or not math.isfinite(float(min_action_interval_s))
        or float(min_action_interval_s) < 0.0
    ):
        raise GuardrailViolation("G5", f"min_action_interval_s must be finite >= 0, got {min_action_interval_s!r}")
    return int(max_actions), float(min_action_interval_s)


def normalize_key_token(raw: str) -> str:
    if not isinstance(raw, str):
        raise GuardrailViolation("G4", "Key token must be a string")
    token = raw.strip().lower().replace(" ", "")
    if not token:
        raise GuardrailViolation("G4", "Empty key token is forbidden")
    return _KEY_ALIASES.get(token, token)


def validate_key_chord(keys: list[str] | tuple[str, ...]) -> list[str]:
    if not keys:
        raise GuardrailViolation("G4", "press_keys requires at least one key")
    normalized = [normalize_key_token(k) for k in keys]
    key_set = frozenset(normalized)
    blocked_single = sorted(key_set & _BLOCKED_SINGLE_KEYS)
    if blocked_single:
        raise GuardrailViolation("G4", f"Blocked escape key(s): {blocked_single}")
    if len(key_set) == 1 and key_set.issubset(_BLOCKED_STANDALONE_KEYS):
        raise GuardrailViolation("G4", f"Blocked standalone menu key: {sorted(key_set)}")
    for chord in _BLOCKED_CHORDS:
        if chord.issubset(key_set):
            raise GuardrailViolation("G4", f"Blocked escape hotkey chord: {'+'.join(sorted(chord))}")
    return normalized


def validate_text_input(text: str) -> str:
    if not isinstance(text, str) or not text or len(text) > MAX_TEXT_LENGTH:
        raise GuardrailViolation("G2", f"text must be 1..{MAX_TEXT_LENGTH} characters")
    for ch in text:
        cp = ord(ch)
        if cp < 32 and ch not in ("\t", "\n"):
            raise GuardrailViolation("G4", f"ASCII control character U+{cp:04X} is forbidden in type_text")
        if cp == 0x7F or (0x80 <= cp <= 0x9F):
            raise GuardrailViolation("G4", f"DEL/C1 control character U+{cp:04X} is forbidden in type_text")
        if 0xD800 <= cp <= 0xDFFF:
            raise GuardrailViolation("G4", f"Lone UTF-16 surrogate U+{cp:04X} is forbidden in type_text")
    encode_utf16_code_units(text)
    return text


def validate_wait_seconds(seconds: float) -> float:
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(float(seconds)):
        raise GuardrailViolation("G2", f"seconds must be finite, got {seconds!r}")
    sec = float(seconds)
    if sec < 0.0 or sec > MAX_WAIT_SECONDS:
        raise GuardrailViolation("G2", f"seconds={sec} outside [0.0, {MAX_WAIT_SECONDS}]")
    return sec


def check_cursor_safety(cursor: tuple[int, int], last_programmatic: tuple[int, int] | None) -> tuple[int, int]:
    cx, cy = cursor
    if 0 <= cx <= KILL_SWITCH_BOX_PX and 0 <= cy <= KILL_SWITCH_BOX_PX:
        raise GuardrailViolation("G5", f"Top-left corner kill-switch active at ({cx}, {cy})")
    if last_programmatic is None:
        return cx, cy
    lx, ly = last_programmatic
    dist = math.hypot(cx - lx, cy - ly)
    if dist > CURSOR_DELTA_ABORT_PX:
        raise GuardrailViolation("G5", f"Physical cursor moved {dist:.1f}px (> {CURSOR_DELTA_ABORT_PX:.1f}px) since last action")
    return cx, cy


def clamp_client_coords(win: WindowInfo, x: int, y: int) -> tuple[int, int]:
    if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, int) or not isinstance(y, int):
        raise GuardrailViolation("G2", "Client coordinates must be integers")
    if x < 0 or y < 0 or x >= win.client_width or y >= win.client_height:
        raise GuardrailViolation("G2", f"Client point ({x}, {y}) outside GetClientRect ({win.client_width}x{win.client_height})")
    return win.client_left + x, win.client_top + y


def validate_audit_path(path: Path | str, *, repo_root: Path = REPO_ROOT) -> Path:
    candidate = Path(path)
    resolved = candidate.resolve() if candidate.is_absolute() else (Path.cwd() / candidate).resolve()
    for base in (repo_root.resolve(), Path.cwd().resolve()):
        game_dir = (base / "game").resolve()
        if resolved == game_dir or resolved.is_relative_to(game_dir):
            raise GuardrailViolation("G6", f"Audit log path must stay outside game/: {candidate}")
    return candidate


class AuditLogger:
    def __init__(
        self,
        audit_dir: Path | str = DEFAULT_AUDIT_DIR,
        session_id: str | None = None,
        audit_log: Path | str | None = None,
        *,
        repo_root: Path = REPO_ROOT,
    ) -> None:
        if audit_log is not None:
            self.log_path = validate_audit_path(audit_log, repo_root=repo_root)
            self.audit_dir = self.log_path.parent
        else:
            self.audit_dir = validate_audit_path(audit_dir, repo_root=repo_root)
            stamp = session_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            self.log_path = self.audit_dir / f"computer_use_{stamp}.jsonl"

    def record(
        self,
        *,
        tool: str,
        args: dict[str, Any],
        verdict: str,
        reason: str = "",
        window: WindowInfo | None = None,
    ) -> dict[str, Any]:
        win_obj = (
            {"hwnd": window.hwnd, "pid": window.pid, "process_name": window.process_name, "title": window.title}
            if window is not None
            else None
        )
        entry = {
            "ts_utc": datetime.now(timezone.utc).isoformat(),
            "tool": tool, "args": args, "verdict": verdict, "reason": reason, "window": win_obj,
        }
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry


__all__ = [
    "ALLOWED_TOOLS", "AuditLogger", "CURSOR_DELTA_ABORT_PX", "DEFAULT_ALLOW_PROCESSES",
    "DEFAULT_AUDIT_DIR", "DEFAULT_MAX_ACTIONS", "DEFAULT_MIN_ACTION_INTERVAL_S",
    "FORBIDDEN_TARGETS", "KILL_SWITCH_BOX_PX", "MAX_TEXT_LENGTH", "MAX_WAIT_SECONDS",
    "REPO_ROOT", "SCHEMA_VERSION", "check_cursor_safety", "clamp_client_coords",
    "normalize_key_token", "reject_unscoped_target", "validate_allow_processes",
    "validate_audit_path", "validate_key_chord", "validate_rate_budget",
    "validate_text_input", "validate_title_regex", "validate_wait_seconds",
]
