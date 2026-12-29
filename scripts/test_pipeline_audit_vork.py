from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import vork_pipeline as api


class CaptureAudit(unittest.TestCase):
    def test_license_markdown(self):
        payload = {"verdict": "FAIL", "prohibited_use_cases": ["unsafe-use"], "unknown_use_cases": ["undefined-use"]}
        text = api._format_markdown(payload, "License")
        self.assertIn("unsafe-use", text)
        self.assertIn("undefined-use", text)

    def test_nested(self):
        payload = {"verdict": "FAIL", "audit": {"failures": ["dropped effect"], "warnings": ["warning"]}}
        text = api._format_markdown(payload, "Iteration")
        self.assertIn("dropped effect", text)
        self.assertIn("warning", text)

    def test_cli(self):
        with self.assertRaises(SystemExit) as exc, contextlib.redirect_stderr(io.StringIO()):
            api.main(["not-a-command"])
        self.assertEqual(exc.exception.code, 2)
    def test_answers(self):
        from types import SimpleNamespace
        pair = [[0, 0, 0], [1, 1, 1]]
        proc = SimpleNamespace(returncode=0)
        with patch.object(api, "inspect_scene_static", return_value=dict(errors=[], subject_nodes=["item"])), \
                patch.object(api, "resolve_vork_executable", return_value=dict(found=True, executable="fake")), \
                patch.object(api.subprocess, "run", return_value=proc):
            for answers in ([], [pair, []], [pair, {"inside": "nan"}], [pair, {"inside": 1.0}]):
                proc.stdout = json.dumps(answers)
                result = api.ask_scene_bounds(Path("synthetic"), at_times=[0, 1])
                self.assertEqual(result["verdict"], "FAIL")
            proc.stdout = json.dumps([[pair, pair], [{"inside": 1}, {"inside": 0.96}]])
            self.assertEqual(api.ask_scene_bounds(Path("synthetic"), at_times=[0, 1])["verdict"], "PASS")

    def meta(self, row, mean=0.5, **kwargs):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.json"
            path.write_text(json.dumps(dict(version=3, warnings=[], frames=[row], exposure=dict(mean=mean))))
            return api.audit_render_meta(path, **kwargs)["verdict"]

    def test_counters(self):
        for row in (None, {}, {"invalid_pixel_count": 0.2}, {"dropped_light_samples": -1}):
            self.assertEqual(self.meta(row), "FAIL")
        self.assertEqual(self.meta({"invalid_pixel_count": 0}), "PASS")

    def test_exposure(self):
        for val in ("NaN", float("inf"), None):
            self.assertEqual(self.meta({"index": 0}, val), "FAIL")
        self.assertEqual(self.meta({"index": 0}, min_mean=float("nan")), "FAIL")

    def test_spaces(self):
        import shlex
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "My Shot"
            api.scaffold_project(root)
            commands = json.loads((root / "vork_shot_plan.json").read_text())["commands"]
            for command in commands.values():
                self.assertIn((root / "scene.json").as_posix(), shlex.split(command))

    def test_setup(self):
        fields = api._parse_setup_output("GPU: old\nGPU: new\nCache: H:/cache\nVideo")
        self.assertEqual((fields["gpu"], fields["cache_dir"], fields["video_encoder"]), ("new", "H:/cache", None))
