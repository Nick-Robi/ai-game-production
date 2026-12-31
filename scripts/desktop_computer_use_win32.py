#!/usr/bin/env python3
from __future__ import annotations

import ctypes
from dataclasses import dataclass
from pathlib import Path
import struct
import sys
from typing import Any, Protocol

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
GA_ROOT = 2
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
EXPECTED_INPUT_SIZE = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28


class GuardrailViolation(PermissionError):
    def __init__(self, guardrail: str, message: str) -> None:
        super().__init__(f"[{guardrail}] {message}")
        self.guardrail = guardrail
        self.message = message


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    pid: int
    process_name: str
    title: str
    client_left: int
    client_top: int
    client_width: int
    client_height: int
    is_minimized: bool = False


class Win32Provider(Protocol):
    def get_foreground_window(self) -> WindowInfo | None: ...
    def get_cursor_pos(self) -> tuple[int, int]: ...
    def verify_point_belongs_to_window(self, hwnd: int, screen_x: int, screen_y: int) -> bool: ...
    def capture_window_png(self, hwnd: int, width: int, height: int) -> bytes: ...
    def send_click(self, screen_x: int, screen_y: int, button: str, clicks: int) -> None: ...
    def send_unicode_text(self, text: str) -> None: ...
    def send_key_down(self, key: str) -> None: ...
    def send_key_up(self, key: str) -> None: ...


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_int32),
        ("top", ctypes.c_int32),
        ("right", ctypes.c_int32),
        ("bottom", ctypes.c_int32),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", ctypes.c_int32),
        ("dy", ctypes.c_int32),
        ("mouseData", ctypes.c_uint32),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", ctypes.c_uint16),
        ("wScan", ctypes.c_uint16),
        ("dwFlags", ctypes.c_uint32),
        ("time", ctypes.c_uint32),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", ctypes.c_uint32),
        ("wParamL", ctypes.c_uint16),
        ("wParamH", ctypes.c_uint16),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    # WHY(platform): Windows `SendInput` requires `sizeof(INPUT)` to include `MOUSEINPUT` (`40` on x64, `28` on x86) or silently returns `0`.
    _fields_ = [("type", ctypes.c_uint32), ("u", INPUT_UNION)]


if ctypes.sizeof(INPUT) != EXPECTED_INPUT_SIZE:
    raise RuntimeError(f"Win32 INPUT struct size mismatch: {ctypes.sizeof(INPUT)} != {EXPECTED_INPUT_SIZE}")


def encode_utf16_code_units(text: str) -> tuple[int, ...]:
    for ch in text:
        cp = ord(ch)
        if 0xD800 <= cp <= 0xDFFF:
            raise GuardrailViolation("G4", f"Lone UTF-16 surrogate U+{cp:04X} is forbidden in type_text")
    raw = text.encode("utf-16-le")
    count = len(raw) // 2
    return struct.unpack(f"<{count}H", raw) if count else ()


class LiveWin32Provider:
    # WHY(platform): Windows ctypes bindings keep the jailed server stdlib-only on Windows and importable on Linux CI.
    def __init__(self, *, user32: Any = None, kernel32: Any = None) -> None:
        if user32 is None and sys.platform != "win32":
            raise RuntimeError("LiveWin32Provider requires Windows (win32)")
        self._user32 = user32 if user32 is not None else ctypes.windll.user32
        self._kernel32 = kernel32 if kernel32 is not None else ctypes.windll.kernel32
        if user32 is None:
            self._configure_abi()
        self._enable_per_monitor_dpi_v2()

    def _configure_abi(self) -> None:
        u32 = self._user32
        k32 = self._kernel32
        u32.GetForegroundWindow.argtypes = []
        u32.GetForegroundWindow.restype = ctypes.c_void_p
        u32.IsIconic.argtypes = [ctypes.c_void_p]
        u32.IsIconic.restype = ctypes.c_int
        u32.WindowFromPoint.argtypes = [POINT]
        u32.WindowFromPoint.restype = ctypes.c_void_p
        u32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        u32.GetAncestor.restype = ctypes.c_void_p
        u32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        u32.GetWindowThreadProcessId.restype = ctypes.c_uint32
        u32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
        u32.GetWindowTextLengthW.restype = ctypes.c_int
        u32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        u32.GetWindowTextW.restype = ctypes.c_int
        u32.GetClientRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(RECT)]
        u32.GetClientRect.restype = ctypes.c_int
        u32.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.POINTER(POINT)]
        u32.ClientToScreen.restype = ctypes.c_int
        u32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        u32.SetCursorPos.restype = ctypes.c_int
        u32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
        u32.GetCursorPos.restype = ctypes.c_int
        u32.SendInput.argtypes = [ctypes.c_uint32, ctypes.POINTER(INPUT), ctypes.c_int]
        u32.SendInput.restype = ctypes.c_uint32
        u32.mouse_event.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_size_t]
        u32.mouse_event.restype = None
        u32.keybd_event.argtypes = [ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint32, ctypes.c_size_t]
        u32.keybd_event.restype = None
        k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.QueryFullProcessImageNameW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_wchar_p,
            ctypes.POINTER(ctypes.c_uint32),
        ]
        k32.QueryFullProcessImageNameW.restype = ctypes.c_int
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.restype = ctypes.c_int

    def _enable_per_monitor_dpi_v2(self) -> None:
        # WHY(platform): Windows `SetProcessDpiAwarenessContext` must run before `GetClientRect` so `mss.mss()` cannot flip DPI mid-session.
        try:
            fn = self._user32.SetProcessDpiAwarenessContext
            if getattr(fn, "argtypes", None) is None and sys.platform == "win32" and hasattr(fn, "_flags_"):
                fn.argtypes = [ctypes.c_void_p]
                fn.restype = ctypes.c_int
            if fn(ctypes.c_void_p(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)):
                return
        except Exception:
            pass
        try:
            self._user32.SetProcessDPIAware()
        except Exception:
            pass

    def _process_name_for_pid(self, pid: int) -> str:
        process_query_limited = 0x1000
        handle = self._kernel32.OpenProcess(process_query_limited, False, pid)
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = ctypes.c_uint32(len(buf))
            if self._kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return Path(buf.value).name
            return ""
        finally:
            self._kernel32.CloseHandle(handle)

    def get_foreground_window(self) -> WindowInfo | None:
        hwnd = int(self._user32.GetForegroundWindow() or 0)
        if hwnd == 0:
            return None
        is_minimized = bool(self._user32.IsIconic(hwnd))
        pid = ctypes.c_uint32(0)
        self._user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        tlen = int(self._user32.GetWindowTextLengthW(hwnd))
        tbuf = ctypes.create_unicode_buffer(tlen + 1)
        self._user32.GetWindowTextW(hwnd, tbuf, tlen + 1)
        rect = RECT()
        if not self._user32.GetClientRect(hwnd, ctypes.byref(rect)):
            return None
        origin = POINT(0, 0)
        if not self._user32.ClientToScreen(hwnd, ctypes.byref(origin)):
            return None
        return WindowInfo(
            hwnd=hwnd,
            pid=int(pid.value),
            process_name=self._process_name_for_pid(int(pid.value)),
            title=tbuf.value,
            client_left=int(origin.x),
            client_top=int(origin.y),
            client_width=max(0, int(rect.right - rect.left)),
            client_height=max(0, int(rect.bottom - rect.top)),
            is_minimized=is_minimized,
        )

    def get_cursor_pos(self) -> tuple[int, int]:
        pt = POINT()
        if not self._user32.GetCursorPos(ctypes.byref(pt)):
            raise RuntimeError("GetCursorPos failed")
        return int(pt.x), int(pt.y)

    def verify_point_belongs_to_window(self, hwnd: int, screen_x: int, screen_y: int) -> bool:
        if self._user32.IsIconic(hwnd):
            return False
        hit = int(self._user32.WindowFromPoint(POINT(int(screen_x), int(screen_y))) or 0)
        if hit == 0:
            return False
        root = int(self._user32.GetAncestor(hit, GA_ROOT) or 0)
        return (root or hit) == int(hwnd)

    def capture_window_png(self, hwnd: int, width: int, height: int) -> bytes:
        import io
        import mss
        from PIL import Image

        rect = RECT()
        origin = POINT(0, 0)
        if not self._user32.GetClientRect(hwnd, ctypes.byref(rect)):
            raise RuntimeError("GetClientRect failed during capture")
        if not self._user32.ClientToScreen(hwnd, ctypes.byref(origin)):
            raise RuntimeError("ClientToScreen failed during capture")
        monitor = {
            "left": int(origin.x),
            "top": int(origin.y),
            "width": max(1, min(width, int(rect.right - rect.left))),
            "height": max(1, min(height, int(rect.bottom - rect.top))),
        }
        with mss.mss() as sct:
            shot = sct.grab(monitor)
            img = Image.frombytes("RGB", shot.size, shot.rgb)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def send_click(self, screen_x: int, screen_y: int, button: str, clicks: int) -> None:
        tx, ty = int(screen_x), int(screen_y)
        if not self._user32.SetCursorPos(tx, ty):
            raise RuntimeError(f"SetCursorPos({tx}, {ty}) failed")
        ax, ay = self.get_cursor_pos()
        if (ax, ay) != (tx, ty):
            raise RuntimeError(f"Cursor landed at ({ax}, {ay}), expected ({tx}, {ty})")
        flags_map = {
            "left": (0x0002, 0x0004),
            "right": (0x0008, 0x0010),
            "middle": (0x0020, 0x0040),
        }
        down_flag, up_flag = flags_map[button]
        for _ in range(clicks):
            self._user32.mouse_event(down_flag, 0, 0, 0, 0)
            self._user32.mouse_event(up_flag, 0, 0, 0, 0)

    def send_unicode_text(self, text: str) -> None:
        if ctypes.sizeof(INPUT) != EXPECTED_INPUT_SIZE:
            raise RuntimeError(f"Invalid Win32 INPUT struct size: {ctypes.sizeof(INPUT)}")
        units = encode_utf16_code_units(text)
        for code_unit in units:
            down = INPUT(type=INPUT_KEYBOARD, u=INPUT_UNION(ki=KEYBDINPUT(0, code_unit, KEYEVENTF_UNICODE, 0, 0)))
            up = INPUT(
                type=INPUT_KEYBOARD,
                u=INPUT_UNION(ki=KEYBDINPUT(0, code_unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)),
            )
            arr = (INPUT * 2)(down, up)
            sent = int(self._user32.SendInput(2, arr, ctypes.sizeof(INPUT)))
            if sent != 2:
                raise RuntimeError(f"SendInput failed for code unit 0x{code_unit:04X}: sent {sent}/2 events")

    def _vk_for(self, key: str) -> int:
        special = {
            "alt": 0x12, "ctrl": 0x11, "shift": 0x10, "tab": 0x09, "enter": 0x0D, "return": 0x0D,
            "esc": 0x1B, "space": 0x20, "backspace": 0x08, "del": 0x2E, "home": 0x24, "end": 0x23,
            "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
        }
        if key in special:
            return special[key]
        if len(key) == 1 and key.isalnum():
            return ord(key.upper())
        if key.startswith("f") and key[1:].isdigit():
            idx = int(key[1:])
            if 1 <= idx <= 12:
                return 0x6F + idx
        raise GuardrailViolation("G4", f"Unsupported key token: '{key}'")

    def send_key_down(self, key: str) -> None:
        self._user32.keybd_event(self._vk_for(key), 0, 0, 0)

    def send_key_up(self, key: str) -> None:
        self._user32.keybd_event(self._vk_for(key), 0, KEYEVENTF_KEYUP, 0)


__all__ = [
    "DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2",
    "EXPECTED_INPUT_SIZE",
    "GA_ROOT",
    "GuardrailViolation",
    "HARDWAREINPUT",
    "INPUT",
    "INPUT_UNION",
    "KEYBDINPUT",
    "LiveWin32Provider",
    "MOUSEINPUT",
    "POINT",
    "RECT",
    "Win32Provider",
    "WindowInfo",
    "encode_utf16_code_units",
]
