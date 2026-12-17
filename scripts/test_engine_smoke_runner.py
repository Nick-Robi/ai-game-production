import io
import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import engine_smoke_runner as esr


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _run_cli(args: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = esr.main(args)
    return code, json.loads(buf.getvalue())


class EngineSmokeRunnerTests(TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.proj = self.tmp / "proj"
        self.proj.mkdir(parents=True, exist_ok=True)

    def test_doctor_structure_and_zero_personal_paths(self) -> None:
        fake_which = lambda name: r"C:\Users\alice\tools\blender.exe" if name == "blender" else None
        fake_proc = subprocess.CompletedProcess(["blender", "--version"], 0, "Blender 5.2.3 LTS\n\tbuild date: 2026-10-22\n", "")
        with patch.object(esr.shutil, "which", side_effect=fake_which), patch.object(esr.subprocess, "run", return_value=fake_proc):
            code, doc = _run_cli(["doctor", "--timeout", "10"])
        self.assertEqual(code, 0)
        self.assertEqual(doc["command"], "doctor")
        self.assertEqual(doc["timeout_s"], 5.0)
        self.assertEqual(set(doc["tools"].keys()), set(esr.DOCTOR_BINARIES))
        self.assertTrue(doc["tools"]["blender"]["available"])
        self.assertEqual(doc["tools"]["blender"]["version"], "Blender 5.2.3 LTS")
        self.assertFalse(doc["tools"]["godot"]["available"])
        raw = json.dumps(doc)
        self.assertNotIn("alice", raw)
        self.assertNotIn("C:\\Users", raw)
        self.assertNotIn("/Users/", raw)

        live_doc = esr.probe_doctor(timeout=2.0)
        self.assertTrue(live_doc["tools"]["python"]["available"])
        self.assertIsNotNone(live_doc["tools"]["python"]["version"])
        self.assertFalse(esr.PERSONAL_PATH_RE.search(json.dumps(live_doc)))

    def test_run_smoke_dry_run_all_engines(self) -> None:
        _write(self.proj / "Demo.uproject", "{}\n")
        _write(self.proj / "tests/smoke_test.mjs", "console.log('ok');\n")
        script_py = _write(self.proj / "tests/run.py", "print('ok')\n")

        expected_tokens = {"godot": "--headless", "unity": "-batchmode", "unreal": "-NullRHI", "web": "node", "custom": str(script_py)}
        for engine, token in expected_tokens.items():
            args = ["run-smoke", "--engine", engine, "--project-dir", str(self.proj), "--dry-run"]
            if engine == "custom":
                args.extend(["--script", str(script_py)])
            code, res = _run_cli(args)
            self.assertEqual(code, 0)
            self.assertTrue(res["passed"])
            self.assertTrue(res["dry_run"])
            self.assertIn(token, res["argv"])

        code_missing, res_missing = _run_cli(["run-smoke", "--engine", "custom", "--project-dir", str(self.proj), "--dry-run"])
        self.assertEqual(code_missing, 1)
        self.assertFalse(res_missing["passed"])

    def test_run_smoke_live_custom_pass_state_screenshot_and_report(self) -> None:
        stub = _write(
            self.tmp / "pass_stub.py",
            "import json, sys\nfrom pathlib import Path\n"
            "Path(sys.argv[1]).write_text(json.dumps({'fps': 60, 'boot_ok': True}), encoding='utf-8')\n"
            "Path(sys.argv[2]).write_bytes(b'PNG_STUB')\nprint('SMOKE_BOOT_OK')\n",
        )
        state_path = self.tmp / "out/state.json"
        state_path.parent.mkdir(parents=True, exist_ok=True)
        shot_path = self.tmp / "out/frame.png"
        report_path = self.tmp / "out/report.json"
        cmd = f'"{sys.executable}" "{stub}" "{state_path}" "{shot_path}"'

        code, res = _run_cli([
            "run-smoke", "--engine", "custom", "--project-dir", str(self.proj), "--cmd", cmd,
            "--state-out", str(state_path), "--screenshot-out", str(shot_path), "--out-report", str(report_path),
        ])
        self.assertEqual(code, 0)
        self.assertTrue(res["passed"])
        self.assertEqual(res["exit_code"], 0)
        self.assertEqual(res["state"], {"fps": 60, "boot_ok": True})
        self.assertTrue(res["screenshot_exists"])
        self.assertIn("SMOKE_BOOT_OK", res["stdout_tail"])
        self.assertGreaterEqual(res["duration_ms"], 0.0)
        self.assertTrue(report_path.is_file())
        self.assertEqual(json.loads(report_path.read_text(encoding="utf-8"))["passed"], True)

    def test_requested_evidence_must_be_fresh(self) -> None:
        stub = _write(self.tmp / "noop.py", "pass\n")
        for field in ("state_out", "screenshot_out"):
            output = self.tmp / field
            for existing in (False, True):
                with self.subTest(field=field, existing=existing):
                    if existing:
                        _write(output, '{"boot_ok":true}')
                    report = esr.run_smoke("custom", self.proj, script=stub, **{field: output})
                    self.assertEqual(report["exit_code"], 0)
                    self.assertFalse(report["passed"], "absent or stale evidence accepted")
                    self.assertIsNone(report["state"])
                    self.assertFalse(report["screenshot_exists"])
                    if existing:
                        self.assertEqual(output.read_text(), '{"boot_ok":true}')

    def test_reject_empty_frame_and_invalid_state(self) -> None:
        for field, data in (("screenshot_out", b""), ("state_out", b"\xff"), ("state_out", b"{bad"), ("state_out", b"null")):
            with self.subTest(field=field, data=data):
                output = self.tmp / field
                stub = _write(self.tmp / "write.py", f"from pathlib import Path\nPath({str(output)!r}).write_bytes({data!r})\n")
                report = esr.run_smoke("custom", self.proj, script=stub, **{field: output})
                self.assertFalse(report["passed"], "invalid evidence accepted")
                self.assertIsNone(report["state"])

    def test_run_smoke_live_failures_and_timeout(self) -> None:
        fail_stub = _write(self.tmp / "fail_stub.py", "import sys\nsys.stderr.write('CRASH_TRACE\\n')\nsys.exit(3)\n")
        code_fail, res_fail = _run_cli([
            "run-smoke", "--engine", "custom", "--project-dir", str(self.proj), "--cmd", f'"{sys.executable}" "{fail_stub}"',
        ])
        self.assertEqual(code_fail, 1)
        self.assertFalse(res_fail["passed"])
        self.assertEqual(res_fail["exit_code"], 3)
        self.assertIn("CRASH_TRACE", res_fail["stderr_tail"])
        self.assertTrue(res_fail["errors"])

        code_missing, res_missing = _run_cli([
            "run-smoke", "--engine", "custom", "--project-dir", str(self.proj), "--cmd", "nonexistent_smoke_binary_xyz_999",
        ])
        self.assertEqual(code_missing, 1)
        self.assertFalse(res_missing["passed"])
        self.assertIsNone(res_missing["exit_code"])

        bad_state = _write(self.tmp / "bad_state.json", "{not_json")
        ok_stub = _write(self.tmp / "ok_stub.py", "print('ok')\n")
        code_bad_json, res_bad_json = _run_cli([
            "run-smoke", "--engine", "custom", "--project-dir", str(self.proj),
            "--cmd", f'"{sys.executable}" "{ok_stub}"', "--state-out", str(bad_state),
        ])
        self.assertEqual(code_bad_json, 1)
        self.assertFalse(res_bad_json["passed"])
        self.assertIsNone(res_bad_json["state"])

        slow_stub = _write(self.tmp / "slow_stub.py", "import time\ntime.sleep(2.5)\n")
        code_to, res_to = _run_cli([
            "run-smoke", "--engine", "custom", "--project-dir", str(self.proj),
            "--cmd", f'"{sys.executable}" "{slow_stub}"', "--timeout", "0.2",
        ])
        self.assertEqual(code_to, 1)
        self.assertFalse(res_to["passed"])
        self.assertIsNone(res_to["exit_code"])
        self.assertIn("timed out", res_to["errors"][0].lower())

    def test_run_smoke_godot_script_and_parse_errors_fail_closed(self) -> None:
        se_stub = _write(self.tmp / "godot_se.py", "import sys\nprint(\"SCRIPT ERROR: Invalid get index 'hp'\")\nsys.exit(0)\n")
        code_se, res_se = _run_cli([
            "run-smoke", "--engine", "godot", "--project-dir", str(self.proj), "--cmd", f'"{sys.executable}" "{se_stub}"',
        ])
        self.assertEqual(code_se, 1)
        self.assertFalse(res_se["passed"])
        self.assertEqual(res_se["exit_code"], 0)
        self.assertTrue(any("SCRIPT ERROR:" in err for err in res_se["errors"]))

        pe_stub = _write(self.tmp / "godot_pe.py", "import sys\nsys.stderr.write('Parse Error: Unexpected token\\n')\nsys.exit(0)\n")
        code_pe, res_pe = _run_cli([
            "run-smoke", "--engine", "godot", "--project-dir", str(self.proj), "--cmd", f'"{sys.executable}" "{pe_stub}"',
        ])
        self.assertEqual(code_pe, 1)
        self.assertFalse(res_pe["passed"])
        self.assertTrue(any("Parse Error:" in err for err in res_pe["errors"]))

    def test_normalize_glb_guards_and_defaults(self) -> None:
        vrm_in = self.tmp / "avatar.vrm"
        glb_in = _write(self.tmp / "prop.glb", "glb_stub")
        glb_out = self.tmp / "out/prop.glb"

        code_vrm, res_vrm = _run_cli([
            "normalize-glb", "--input", str(vrm_in), "--output", str(glb_out), "--engine", "godot", "--dry-run",
        ])
        self.assertEqual(code_vrm, 1)
        self.assertFalse(res_vrm["passed"])
        self.assertEqual(res_vrm["guard_status"], "FAIL")
        self.assertTrue(any("GAME-001" in err for err in res_vrm["errors"]))

        for bad_flags in (["-cz"], ["-tw"], ["-ce khr"], ["-ce", "khr"]):
            cli_args = ["normalize-glb", "--input", str(glb_in), "--output", str(glb_out), "--engine", "unity", "--dry-run"]
            for fl in bad_flags:
                cli_args.extend(["--extra-flag", fl])
            code_bad, res_bad = _run_cli(cli_args)
            self.assertEqual(code_bad, 1)
            self.assertFalse(res_bad["passed"])
            self.assertTrue(any("GAME-002" in err for err in res_bad["errors"]))

        code_unity, res_unity = _run_cli([
            "normalize-glb", "--input", str(glb_in), "--output", str(glb_out), "--engine", "unity", "--dry-run",
        ])
        self.assertEqual(code_unity, 0)
        self.assertTrue(res_unity["passed"])
        for flag in ("-kn", "-km", "-ke"):
            self.assertIn(flag, res_unity["argv"])
        self.assertNotIn("-cc", res_unity["argv"])

        for engine in ("godot", "unreal", "web", "custom"):
            code_other, res_other = _run_cli([
                "normalize-glb", "--input", str(glb_in), "--output", str(glb_out), "--engine", engine, "--dry-run",
            ])
            self.assertEqual(code_other, 0)
            self.assertIn("-cc", res_other["argv"])

        def _fake_gltfpack(argv: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
            glb_out.parent.mkdir(parents=True, exist_ok=True)
            glb_out.write_bytes(b"glTF")
            return subprocess.CompletedProcess(args=argv, returncode=0, stdout="packed", stderr="")

        with patch.object(esr.shutil, "which", return_value="gltfpack"), patch.object(esr.subprocess, "run", side_effect=_fake_gltfpack):
            code_live, res_live = _run_cli(["normalize-glb", "--input", str(glb_in), "--output", str(glb_out), "--engine", "unity"])
        self.assertEqual(code_live, 0)
        self.assertTrue(res_live["passed"])
        self.assertTrue(glb_out.is_file())
