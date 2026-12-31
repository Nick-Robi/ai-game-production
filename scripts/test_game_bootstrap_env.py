#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import game_bootstrap as gb


class GameBootstrapEnvTests(unittest.TestCase):
    def test_environment_ps1_scaffolds_space_free_off_c_redirects(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "demo"
            res = gb.init_game(
                proj, title="Star Harbor", mode="hybrid_ai", engine="unity",
                seed="Coastal clockwork", env_root=r"G:\StudioWork\StarHarbor", write_spannercg=True,
            )
            self.assertTrue(res["valid"])
            self.assertIn("Environment.ps1", res["written"])
            self.assertIn("spannercg.json", res["written"])

            env_text = (proj / "Environment.ps1").read_text(encoding="utf-8")
            for var_name in (
                "$env:TEMP", "$env:TMP", "$env:PYTHONPYCACHEPREFIX", "$env:DOTNET_CLI_HOME",
                "$env:NUGET_PACKAGES", "$env:ANDROID_HOME", "$env:ANDROID_SDK_ROOT",
                "$env:ANDROID_AVD_HOME", "$env:GRADLE_USER_HOME",
            ):
                self.assertIn(var_name, env_text)
            self.assertIn(r"G:\StudioWork\StarHarbor", env_text)
            self.assertNotIn("C:\\", env_text)

            scfg = json.loads((proj / "spannercg.json").read_text(encoding="utf-8"))
            for excl in ("TestResults/**", "Library/**", "Temp/**", "Logs/**", "locked/**"):
                self.assertIn(excl, scfg["exclude"])

    def test_environment_ps1_rejects_spaces_and_c_drive(self) -> None:
        with self.assertRaises(ValueError):
            gb.build_environment_ps1(r"G:\Program Files\My Game")
        with self.assertRaises(ValueError):
            gb.build_environment_ps1(r"C:\StudioWork")
        with self.assertRaises(ValueError):
            gb.build_environment_ps1("   ")

    def test_cli_init_game_env_root_and_spannercg_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = gb.main([
                    "init-game", "--project-root", td, "--title", "Dockside",
                    "--mode", "ai_first_autonomous", "--engine", "godot",
                    "--seed", "Tidal cranes", "--env-root", r"D:\Work\Dockside",
                    "--spannercg", "--dry-run",
                ])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertTrue(payload["valid"])
            self.assertIn("Environment.ps1", payload["planned_files"])
            self.assertIn("spannercg.json", payload["planned_files"])
            self.assertFalse((Path(td) / "Environment.ps1").exists())


if __name__ == "__main__":
    unittest.main()
