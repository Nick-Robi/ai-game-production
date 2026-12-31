from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import engine_ci_helpers as ci


class EngineCiHelpersTests(unittest.TestCase):
    def test_route_unity_failsafe_editmode_selective_and_skip(self) -> None:
        empty = ci.route_unity_tests([])
        self.assertEqual(empty["mode"], "both")
        self.assertEqual(empty["reason"], "empty_diff_failsafe")

        docs = ci.route_unity_tests(["README.md", "docs/design_notes.md"])
        self.assertEqual(docs["mode"], "skip")

        schema = ci.route_unity_tests(["game/data/schemas/save_v2.schema.json"])
        self.assertEqual(schema["mode"], "editmode")

        ui_cfg = {"fixture_namespace": "Game.Tests.PlayMode", "smoke_fixture": "TitleSmokeTests"}
        sel = ci.route_unity_tests(["game/Assets/Scripts/Runtime/UI/HudView.cs"], config=ui_cfg)
        self.assertEqual(sel["mode"], "both")
        self.assertEqual(sel["filter"], "Game.Tests.PlayMode.TitleSmokeTests;Game.Tests.PlayMode.UiPlayModeTests")

        unknown = ci.route_unity_tests(["game/Assets/MysteryFolder/Thing.prefab"])
        self.assertEqual(unknown["mode"], "both")
        self.assertEqual(unknown["filter"], "")
        self.assertIn("unknown_asset_failsafe", unknown["reason"])

        asmdef = ci.route_unity_tests(["game/Assets/Scripts/Runtime/UI/Ui.asmdef"])
        self.assertEqual(asmdef["mode"], "both")
        self.assertEqual(asmdef["filter"], "")

        nul_paths = ci.parse_changed_paths_bytes(b"game/data/schemas/a.schema.json\x00game/Assets/Tests/EditMode/A.cs\x00")
        self.assertEqual(ci.route_unity_tests(nul_paths)["mode"], "editmode")

    def test_find_blender_precedence_and_cross_os_roots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            b52 = root / "Blender 5.2" / "blender.exe"
            b53 = root / "Blender 5.3" / "blender.exe"
            b41 = root / "Blender 4.1" / "blender.exe"
            for p in (b52, b53, b41):
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"exe")

            res_root = ci.find_blender(
                host_os="windows", env={}, search_roots=[root], which_fn=lambda _n: None, min_version="5.2"
            )
            self.assertTrue(res_root["found"])
            self.assertEqual(Path(res_root["executable"]), b53)
            self.assertEqual(res_root["version"], "5.3")
            self.assertEqual(res_root["source"], "os_install_root")

            res_env = ci.find_blender(
                host_os="windows", env={"BLENDER_PATH": str(b52)}, search_roots=[root], which_fn=lambda _n: None
            )
            self.assertEqual(Path(res_env["executable"]), b52)
            self.assertEqual(res_env["source"], "env:BLENDER_PATH")

            res_old = ci.find_blender(
                host_os="windows", env={}, search_roots=[root], which_fn=lambda _n: None, min_version="6.0"
            )
            self.assertFalse(res_old["found"])

            mac_root = root / "Apps"
            mac_exe = mac_root / "Blender 5.3.app" / "Contents" / "MacOS" / "Blender"
            mac_exe.parent.mkdir(parents=True)
            mac_exe.write_bytes(b"bin")
            res_mac = ci.find_blender(host_os="macos", env={}, search_roots=[mac_root], which_fn=lambda _n: None)
            self.assertTrue(res_mac["found"])
            self.assertEqual(Path(res_mac["executable"]), mac_exe)

    def test_build_roslyn_cmd_discovers_unity_csc_and_writes_runtimeconfig(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csc = root / "6000.3.29f1" / "Editor" / "Data" / "DotNetSdkRoslyn" / "csc.dll"
            csc.parent.mkdir(parents=True)
            csc.write_bytes(b"csc")
            rt = root / "netcore"
            rt.mkdir()
            (rt / "System.Private.CoreLib.dll").write_bytes(b"dll")
            (rt / "System.Runtime.dll").write_bytes(b"dll")
            src_cs = root / "Sim.cs"
            src_cs.write_text("public class Sim {}\n", encoding="utf-8")
            out_dll = root / "out" / "SimTests.dll"

            res = ci.build_roslyn_command(
                [src_cs],
                out_dll,
                runtime_dir=rt,
                runtime_version="8.0.10",
                host_os="windows",
                env={},
                search_roots=[root],
                write_runtimeconfig=True,
            )
            self.assertTrue(res["valid"], res)
            self.assertIn("-langversion:9.0", res["argv"])
            self.assertIn("-warnaserror", res["argv"])
            self.assertIn("-deterministic", res["argv"])
            self.assertIn("-optimize+", res["argv"])
            self.assertEqual(res["ref_count"], 2)
            cfg = json.loads(Path(res["runtimeconfig_path"]).read_text(encoding="utf-8"))
            self.assertEqual(cfg["runtimeOptions"]["tfm"], "net8.0")

            missing = ci.build_roslyn_command([src_cs], out_dll, host_os="linux", env={}, search_roots=[root / "none"])
            self.assertFalse(missing["valid"])

    def test_audit_unity_args_blocks_nographics_quit_and_workspace_logfile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "workspace"
            ext = Path(tmp) / "temp_logs"
            ws.mkdir()
            ext.mkdir()
            clean_argv = [
                "Unity.exe", "-batchmode", "-projectPath", str(ws / "game"),
                "-runTests", "-testPlatform", "PlayMode",
                "-testResults", str(ext / "playmode.xml"),
                "-logFile", str(ext / "unity.log"),
            ]
            ok = ci.audit_unity_args(clean_argv, workspace_root=ws)
            self.assertEqual(ok["verdict"], "PASS", ok["findings"])

            bad_argv = [
                "Unity.exe", "-batchmode", "-nographics", "-quit",
                "-projectPath", str(ws / "game"), "-runTests", "-testPlatform", "PlayMode",
                "-logFile", str(ws / "Logs" / "unity.log"),
            ]
            fail = ci.audit_unity_args(bad_argv, workspace_root=ws)
            self.assertEqual(fail["verdict"], "FAIL")
            rules = {f["rule"] for f in fail["findings"]}
            self.assertIn("forbidden_nographics", rules)
            self.assertIn("forbidden_quit_with_run_tests", rules)
            self.assertIn("logfile_inside_workspace", rules)
            self.assertIn("missing_test_results", rules)

            pipe_log = ci.audit_unity_args(["Unity.exe", "-batchmode", "-logFile", "-"], workspace_root=ws)
            self.assertEqual(pipe_log["verdict"], "FAIL")
            self.assertIn("logfile_pipe_or_missing", {f["rule"] for f in pipe_log["findings"]})

    def test_cli_entrypoints_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ws, ext = root / "ws", root / "ext"
            ws.mkdir()
            ext.mkdir()
            cmd_p = root / "cmd.json"
            cmd_p.write_text(
                json.dumps(["Unity.exe", "-batchmode", "-runTests", "-testResults", str(ext / "r.xml"), "-logFile", str(ext / "u.log")]),
                encoding="utf-8",
            )
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(ci.main(["route-unity", "--paths", "README.md"]), 0)
                self.assertEqual(ci.main(["audit-unity-args", "--cmd-json", str(cmd_p), "--workspace-root", str(ws)]), 0)
                self.assertEqual(ci.main(["audit-unity-args", "--args", "Unity.exe", "-batchmode", "-nographics", "-logFile", "-"]), 1)


if __name__ == "__main__":
    unittest.main()
