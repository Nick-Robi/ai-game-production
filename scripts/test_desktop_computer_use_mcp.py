#!/usr/bin/env python3
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import ctypes, io, json, sys, unittest
from pathlib import Path
from tempfile import TemporaryDirectory

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import desktop_computer_use_guards as guards
from scripts import desktop_computer_use_mcp as dcu
from scripts import desktop_computer_use_win32 as win32_mod


class FakeWin32Provider:
    def __init__(self, window: dcu.WindowInfo | None = None, cursor: tuple[int, int] = (200, 200)) -> None:
        self.window = window or dcu.WindowInfo(
            hwnd=1001, pid=4242, process_name="blender.exe", title="Blender 5.3 - hero_asset.blend",
            client_left=100, client_top=80, client_width=1280, client_height=720,
        )
        self.cursor = cursor
        self.occluded_points: set[tuple[int, int]] = set()
        self.clicks: list[tuple[int, int, str, int]] = []
        self.typed: list[str] = []
        self.key_events: list[tuple[str, str]] = []
        self.fail_on_key_down: str | None = None
        self.fail_click_message: str | None = None

    def get_foreground_window(self) -> dcu.WindowInfo | None: return self.window
    def get_cursor_pos(self) -> tuple[int, int]: return self.cursor

    def verify_point_belongs_to_window(self, hwnd: int, screen_x: int, screen_y: int) -> bool:
        if self.window is None or self.window.hwnd != hwnd or self.window.is_minimized:
            return False
        return (screen_x, screen_y) not in self.occluded_points

    def capture_window_png(self, hwnd: int, width: int, height: int) -> bytes: return b"\x89PNG\r\n\x1a\nFAKEPNG"

    def send_click(self, screen_x: int, screen_y: int, button: str, clicks: int) -> None:
        if self.fail_click_message is not None:
            raise RuntimeError(self.fail_click_message)
        self.clicks.append((screen_x, screen_y, button, clicks))
        self.cursor = (screen_x, screen_y)

    def send_unicode_text(self, text: str) -> None: self.typed.append(text)

    def send_key_down(self, key: str) -> None:
        if self.fail_on_key_down == key:
            raise RuntimeError("injected key_down failure")
        self.key_events.append(("down", key))

    def send_key_up(self, key: str) -> None: self.key_events.append(("up", key))


class FakeUser32:
    def __init__(self, *, send_input_rc: int = 2, cursor_after_set: tuple[int, int] | None = None, iconic: int = 0) -> None:
        self.dpi_v2_calls, self.dpi_legacy_calls = 0, 0
        self.send_input_calls: list[tuple[int, int, int, int]] = []
        self.mouse_events: list[int] = []
        self.send_input_rc, self.cursor_after_set, self.cursor = send_input_rc, cursor_after_set, (0, 0)
        self.iconic, self.window_at_point, self.ancestor_hwnd = iconic, 1001, 1001

    def SetProcessDpiAwarenessContext(self, ctx: ctypes.c_void_p) -> int:
        self.dpi_v2_calls += 1
        return 1

    def SetProcessDPIAware(self) -> int:
        self.dpi_legacy_calls += 1
        return 1

    def IsIconic(self, hwnd: int) -> int: return self.iconic
    def WindowFromPoint(self, pt: win32_mod.POINT) -> int: return self.window_at_point
    def GetAncestor(self, hwnd: int, flags: int) -> int: return self.ancestor_hwnd

    def SetCursorPos(self, x: int, y: int) -> int:
        self.cursor = self.cursor_after_set if self.cursor_after_set is not None else (x, y)
        return 1

    def GetCursorPos(self, pt_ref: object) -> int:
        pt = pt_ref._obj
        pt.x, pt.y = self.cursor
        return 1

    def mouse_event(self, flags: int, dx: int, dy: int, data: int, extra: int) -> None: self.mouse_events.append(flags)

    def SendInput(self, count: int, arr: object, cb_size: int) -> int:
        self.send_input_calls.append((count, cb_size, int(arr[0].u.ki.wScan), int(arr[1].u.ki.wScan)))
        return self.send_input_rc


class DesktopComputerUseMCPTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.audit_dir = Path(self._tmp.name) / "audit"
        self.provider = FakeWin32Provider()
        self.sleeps: list[float] = []
        self.now = 100.0
        self.server = dcu.JailedComputerUseServer(
            allow_processes=["blender.exe", "Unity.exe", "godot.exe"],
            allow_title_regex=r"^(Blender|Unity|Godot).*",
            provider=self.provider, audit_dir=self.audit_dir, session_id="test_session",
            sleep_fn=self._fake_sleep, clock_fn=lambda: self.now,
        )

    def _fake_sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def _read_audit_rows(self, log_path: Path | None = None) -> list[dict]:
        path = log_path or self.server.audit.log_path
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def test_g1_rejects_unscoped_processes_mixed_case_or_regex_bypass_and_desktop_target(self) -> None:
        for bad_procs in ([], ["desktop"], ["*"], ["blender*.exe"], ["all"]):
            with self.assertRaises(dcu.GuardrailViolation, msg=f"expected G1 block for {bad_procs!r}") as ctx:
                dcu.JailedComputerUseServer(allow_processes=bad_procs, allow_title_regex=r"^Blender", provider=self.provider, audit_dir=self.audit_dir)
            self.assertEqual(ctx.exception.guardrail, "G1")

        broad_patterns = ("", "desktop", ".*", "^", "$", ".", "(.*)", r"[\s\S]*", r"[\s\S]+", "a?", "[A-Z]", "[a-z]", "[0-9]", "__", "OTHER_WINDOW")
        for broad_rx in broad_patterns:
            with self.assertRaises(dcu.GuardrailViolation, msg=f"expected G1 block for {broad_rx!r}") as ctx:
                dcu.JailedComputerUseServer(allow_processes=["blender.exe"], allow_title_regex=broad_rx, provider=self.provider, audit_dir=self.audit_dir)
            self.assertEqual(ctx.exception.guardrail, "G1")

        raw_rx, compiled = guards.validate_title_regex(r"^(Blender|Unity|Godot).*")
        self.assertEqual(raw_rx, r"^(Blender|Unity|Godot).*")
        self.assertIsNotNone(compiled.search("Godot Engine - Project"))

        with self.assertRaises(dcu.GuardrailViolation) as target_ctx:
            self.server.snapshot_window(target="desktop")
        self.assertEqual(target_ctx.exception.guardrail, "G1")

    def test_g2_foreground_pid_title_client_rect_minimized_and_occlusion(self) -> None:
        snap = self.server.snapshot_window()
        self.assertEqual(snap["process_name"], "blender.exe")
        self.assertEqual(snap["width"], 1280)

        res = self.server.click(x=50, y=40, button="left", clicks=1)
        self.assertEqual(res["screen_xy"], [150, 120])
        self.assertEqual(self.provider.clicks[-1], (150, 120, "left", 1))

        self.provider.occluded_points.add((160, 120))
        with self.assertRaises(dcu.GuardrailViolation) as occ:
            self.server.click(x=60, y=40)
        self.assertEqual(occ.exception.guardrail, "G2")

        self.provider.window = dcu.WindowInfo(
            hwnd=1001, pid=4242, process_name="blender.exe", title="Blender 5.3",
            client_left=100, client_top=80, client_width=1280, client_height=720, is_minimized=True,
        )
        with self.assertRaises(dcu.GuardrailViolation) as mini:
            self.server.click(x=50, y=40)
        self.assertEqual(mini.exception.guardrail, "G2")

        self.provider.window = dcu.WindowInfo(
            hwnd=1001, pid=4242, process_name="blender.exe", title="Blender 5.3",
            client_left=100, client_top=80, client_width=1280, client_height=720,
        )
        with self.assertRaises(dcu.GuardrailViolation) as oob:
            self.server.click(x=1280, y=40)
        self.assertEqual(oob.exception.guardrail, "G2")

        self.provider.window = dcu.WindowInfo(
            hwnd=2002, pid=9999, process_name="powershell.exe", title="Blender spoof",
            client_left=0, client_top=0, client_width=800, client_height=600,
        )
        with self.assertRaises(dcu.GuardrailViolation) as bad_proc:
            self.server.click(x=10, y=10)
        self.assertEqual(bad_proc.exception.guardrail, "G2")

        self.provider.window = dcu.WindowInfo(
            hwnd=2003, pid=4242, process_name="godot.exe", title="Unrelated Browser Window",
            client_left=0, client_top=0, client_width=800, client_height=600,
        )
        with self.assertRaises(dcu.GuardrailViolation) as bad_title:
            self.server.type_text(text="hello")
        self.assertEqual(bad_title.exception.guardrail, "G2")

    def test_win32_input_struct_size_utf16_surrogates_and_control_char_rejection(self) -> None:
        expected = 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28
        self.assertEqual(ctypes.sizeof(win32_mod.INPUT), expected)
        self.assertEqual(win32_mod.EXPECTED_INPUT_SIZE, expected)

        units = win32_mod.encode_utf16_code_units("\U0001001b")
        self.assertEqual(units, (0xD800, 0xDC1B))
        self.assertNotIn(0x001B, units)

        fake_u32 = FakeUser32(send_input_rc=2)
        live = win32_mod.LiveWin32Provider(user32=fake_u32, kernel32=object())
        self.assertEqual(fake_u32.dpi_v2_calls, 1)
        live.send_unicode_text("\U0001001b")
        self.assertEqual(fake_u32.send_input_calls, [(2, expected, 0xD800, 0xD800), (2, expected, 0xDC1B, 0xDC1B)])

        live_fail = win32_mod.LiveWin32Provider(user32=FakeUser32(send_input_rc=0), kernel32=object())
        with self.assertRaises(RuntimeError):
            live_fail.send_unicode_text("A")

        for bad_text in ("\x1b", "\x7f", "\x80", "\x9b", "\ud800", "\udfff", "ok\x00bad"):
            with self.assertRaises(dcu.GuardrailViolation, msg=f"expected G4 block for {bad_text!r}") as ctx:
                self.server.type_text(text=bad_text)
            self.assertEqual(ctx.exception.guardrail, "G4")

        self.assertEqual(self.server.type_text(text="Hi\U0001001b\t\n")["chars_sent"], 5)

    def test_live_win32_occlusion_and_cursor_clamp_verification(self) -> None:
        u32 = FakeUser32(cursor_after_set=(100, 100))
        live = win32_mod.LiveWin32Provider(user32=u32, kernel32=object())
        self.assertTrue(live.verify_point_belongs_to_window(1001, 200, 200))
        u32.ancestor_hwnd = 9999
        self.assertFalse(live.verify_point_belongs_to_window(1001, 200, 200))
        u32.ancestor_hwnd, u32.iconic = 1001, 1
        self.assertFalse(live.verify_point_belongs_to_window(1001, 200, 200))
        with self.assertRaises(RuntimeError):
            live.send_click(500, 500, "left", 1)
        self.assertEqual(u32.mouse_events, [])

    def test_g3_strict_five_tool_surface(self) -> None:
        self.assertEqual(self.server.list_tools(), ("snapshot_window", "click", "type_text", "press_keys", "wait"))
        for forbidden in ("run_shell", "powershell", "read_file", "write_file", "clipboard_get", "registry_read"):
            with self.assertRaises(dcu.GuardrailViolation) as ctx:
                self.server.call_tool(forbidden)
            self.assertEqual(ctx.exception.guardrail, "G3")

    def test_g4_blocks_escape_and_menu_hotkeys_and_flushes_keyup_on_failure(self) -> None:
        for blocked in (
            ["alt", "tab"], ["Alt", "F4"], ["alt", "esc"], ["alt", "space"], ["shift", "f10"],
            ["ctrl", "f4"], ["alt"], ["lmenu"], ["f10"], ["lwin"], ["rwin", "r"], ["win", "e"],
            ["ctrl", "alt", "del"], ["ctrl", "shift", "esc"], ["ctrl", "esc"], ["lmenu", "tab"],
        ):
            with self.assertRaises(dcu.GuardrailViolation, msg=f"expected G4 block for {blocked}") as ctx:
                self.server.press_keys(keys=blocked)
            self.assertEqual(ctx.exception.guardrail, "G4")

        self.assertEqual(self.server.press_keys(keys=["ctrl", "z"])["keys"], ["ctrl", "z"])
        self.assertEqual(self.provider.key_events, [("down", "ctrl"), ("down", "z"), ("up", "z"), ("up", "ctrl")])

        self.provider.key_events.clear()
        self.provider.fail_on_key_down = "s"
        with self.assertRaises(RuntimeError):
            self.server.press_keys(keys=["ctrl", "shift", "s"])
        self.assertEqual(self.provider.key_events, [("down", "ctrl"), ("down", "shift"), ("up", "shift"), ("up", "ctrl")])

    def test_g5_corner_kill_switch_cursor_hijack_rate_limit_and_action_cap(self) -> None:
        self.provider.cursor = (4, 6)
        with self.assertRaises(dcu.GuardrailViolation) as corner:
            self.server.click(x=20, y=20)
        self.assertEqual(corner.exception.guardrail, "G5")

        self.provider.cursor = (200, 200)
        self.server.type_text(text="a")
        self.provider.cursor = (260, 200)
        with self.assertRaises(dcu.GuardrailViolation) as hijack:
            self.server.press_keys(keys=["enter"])
        self.assertEqual(hijack.exception.guardrail, "G5")

        capped = dcu.JailedComputerUseServer(
            allow_processes=["blender.exe"], allow_title_regex=r"^Blender",
            provider=FakeWin32Provider(cursor=(200, 200)), audit_dir=self.audit_dir,
            session_id="cap_session", max_actions=2, min_action_interval_s=0.1,
            sleep_fn=self._fake_sleep, clock_fn=lambda: self.now,
        )
        self.sleeps.clear()
        capped.type_text(text="1")
        capped.type_text(text="2")
        self.assertEqual(self.sleeps, [0.1])
        with self.assertRaises(dcu.GuardrailViolation) as cap_hit:
            capped.type_text(text="3")
        self.assertEqual(cap_hit.exception.guardrail, "G5")

        with self.assertRaises(dcu.GuardrailViolation):
            dcu.JailedComputerUseServer(
                allow_processes=["blender.exe"], allow_title_regex=r"^Blender",
                provider=self.provider, audit_dir=self.audit_dir, min_action_interval_s=float("nan"),
            )

    def test_g6_append_only_jsonl_audit_log_game_guard_and_cli_list_tools(self) -> None:
        self.server.wait(seconds=0.25)
        self.assertEqual(self.sleeps, [0.25])
        self.server.type_text(text="Cube")
        with self.assertRaises(dcu.GuardrailViolation):
            self.server.press_keys(keys=["alt", "tab"])
        rows = self._read_audit_rows()
        self.assertEqual([r["verdict"] for r in rows], ["ALLOW", "ALLOW", "DENY"])
        self.assertEqual(rows[2]["tool"], "press_keys")
        self.assertIn("[G4]", rows[2]["reason"])

        with self.assertRaises(dcu.GuardrailViolation) as game_ctx:
            guards.validate_audit_path(REPO_ROOT / "game" / "audit.jsonl")
        self.assertEqual(game_ctx.exception.guardrail, "G6")

        explicit_log = Path(self._tmp.name) / "explicit" / "session.jsonl"
        buf, err_buf = io.StringIO(), io.StringIO()
        with redirect_stdout(buf):
            rc = dcu.main([
                "--allow-process", "blender.exe,Unity.exe,godot.exe",
                "--allow-title-regex", r"^(Blender|Unity|Godot).*",
                "--audit-log", str(explicit_log), "--max-actions", "50",
                "--min-action-interval-s", "0.1", "--list-tools",
            ])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertEqual(payload["tools"], list(dcu.ALLOWED_TOOLS))
        self.assertEqual(payload["max_actions"], 50)
        self.assertEqual(Path(payload["audit_log"]), explicit_log)
        self.assertFalse(explicit_log.parent.exists())

        with redirect_stderr(err_buf):
            bad_rc = dcu.main(["--allow-process", "blender.exe", "--allow-title-regex", "[A-Z]", "--audit-dir", str(self.audit_dir), "--list-tools"])
        self.assertEqual(bad_rc, 1)
        self.assertEqual(json.loads(err_buf.getvalue())["guardrail"], "G1")


if __name__ == "__main__":
    unittest.main()
