#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import ffmpeg_capture as fc


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = fc.main(argv)
    return rc, buf.getvalue()


class FfmpegCaptureTests(unittest.TestCase):
    def test_lossless_rgb_demo_nvenc_and_window_print_specs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rgb = fc.build_capture_spec("lossless-rgb", output="scratch/qa.mkv", width=1280, height=720, fps=60, duration=5.0, repo_root=root)
            self.assertTrue(rgb["qa_color_safe"])
            cmd = rgb["command"]
            self.assertEqual(cmd[0], "ffmpeg")
            self.assertIn("-filter_hw_device", cmd)
            self.assertEqual(cmd[cmd.index("-filter_hw_device") + 1], "gpu")
            flt = cmd[cmd.index("-filter_complex") + 1]
            self.assertIn("ddagrab=", flt)
            self.assertIn("hwdownload", flt)
            self.assertIn("libx264rgb", cmd)
            self.assertEqual(cmd[cmd.index("-crf") + 1], "0")

            nv = fc.build_capture_spec("demo-nvenc", output="scratch/demo.mp4", repo_root=root)
            self.assertFalse(nv["qa_color_safe"])
            self.assertIn("h264_nvenc", nv["command"])

            wp = fc.build_capture_spec("window-print", output="scratch/win.mp4", repo_root=root)
            self.assertFalse(wp["qa_color_safe"])
            self.assertIn("rawvideo", wp["command"])
            self.assertIn("pipe:0", wp["command"])

            wp_lossless = fc.build_capture_spec("window-print", output="scratch/win_rgb.mkv", lossless=True, repo_root=root)
            self.assertTrue(wp_lossless["qa_color_safe"])
            self.assertIn("libx264rgb", wp_lossless["command"])

    def test_security_guards_block_flags_uris_colons_game_dir_and_bad_bins(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "game").mkdir()
            bad_outputs = [
                "-flag.mkv",
                "./-hidden.mkv",
                "scratch/-nested.mkv",
                "pipe:1.mkv",
                "concat:a.mkv|b.mkv",
                "file:out.mkv",
                "http://127.0.0.1/out.mkv",
                "scratch/bad:stream.mkv",
                "game/capture.mkv",
                "game/sub/capture.mp4",
                "scratch/out.exe",
                "scratch/bad;rm.mkv",
                "scratch/bad\nline.mkv",
            ]
            for bad in bad_outputs:
                with self.subTest(output=bad), self.assertRaises(ValueError):
                    fc.validate_output_path(bad, repo_root=root)

            good_abs = (root / "captures/ok.mkv").resolve()
            self.assertEqual(fc.validate_output_path(str(good_abs), repo_root=root), good_abs)

            for bad_bin in ("", "-ffmpeg", "python", "cmd.exe", "ffmpeg;whoami", "ffmpeg|cat", "/usr/bin/ffprobe"):
                with self.subTest(ffmpeg_bin=bad_bin), self.assertRaises(ValueError):
                    fc.validate_ffmpeg_bin(bad_bin)
            self.assertEqual(fc.validate_ffmpeg_bin("C:/Tools/bin/ffmpeg.exe"), "C:/Tools/bin/ffmpeg.exe")

    def test_capture_dry_run_and_runner_invocation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out_file = root / "out/clip.mkv"
            spec = fc.build_capture_spec("lossless-rgb", output=str(out_file), repo_root=root)
            dry = fc.run_capture(spec, dry_run=True, repo_root=root)
            self.assertFalse(dry["executed"])
            self.assertEqual(dry["returncode"], 0)
            self.assertFalse(out_file.parent.exists())

            seen: list[list[str]] = []

            class _FakeProc:
                returncode = 0
                stderr = ""

            def _fake_run(cmd: list[str], **kwargs: object) -> _FakeProc:
                seen.append(cmd)
                self.assertNotIn("shell", kwargs)
                return _FakeProc()

            live = fc.run_capture(spec, dry_run=False, runner=_fake_run, repo_root=root)
            self.assertTrue(live["executed"])
            self.assertEqual(live["returncode"], 0)
            self.assertEqual(len(seen), 1)
            self.assertTrue(out_file.parent.is_dir())

    def test_cli_build_cmd_and_capture(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            rc_b, out_b = _run_cli(["build-cmd", "--mode", "lossless-rgb", "--output", "scratch/a.mkv", "--repo-root", str(root)])
            self.assertEqual(rc_b, 0)
            self.assertTrue(json.loads(out_b)["qa_color_safe"])

            rc_c, out_c = _run_cli(["capture", "--mode", "demo-nvenc", "--output", "scratch/b.mp4", "--repo-root", str(root), "--dry-run"])
            self.assertEqual(rc_c, 0)
            data = json.loads(out_c)
            self.assertFalse(data["qa_color_safe"])
            self.assertTrue(data["dry_run"])

            rc_bad, out_bad = _run_cli(["build-cmd", "--mode", "lossless-rgb", "--output", "game/bad.mkv", "--repo-root", str(root)])
            self.assertEqual(rc_bad, 1)
            self.assertFalse(json.loads(out_bad)["valid"])


if __name__ == "__main__":
    unittest.main()
