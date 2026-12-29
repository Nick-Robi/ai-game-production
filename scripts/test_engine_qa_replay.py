from contextlib import redirect_stderr, redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import engine_qa_pipeline as qa


class ReplayGateTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return path

    def cli(self, valid, *args):
        with redirect_stdout(StringIO()) as output:
            code = qa.main(list(map(str, args)))
        result = json.loads(output.getvalue())
        self.assertEqual(result["valid"], valid, result)
        self.assertEqual(code, 0 if valid else 1)
        self.assertEqual(bool(result["errors"]), not valid)
        return result

    def replay(self, valid, left, right):
        return self.cli(valid, "verify-replay", self.write("a.jsonl", left), self.write("b.jsonl", right))

    def test_empty_captures(self):
        tick = '{"tick":0,"state":1}'
        equal = self.replay(True, tick, "\n" + tick + "\n")
        self.assertEqual(equal["ticks_compared"], 1)
        for left, right in (("", ""), (" \n", "\t"), ("", tick), (tick, "")):
            with self.subTest(left=left, right=right):
                result = self.replay(False, left, right)
                self.assertEqual(result["ticks_compared"], 0)
                self.assertIsNone(result["first_desync"])

    def test_invalid_ticks(self):
        self.replay(True, {"state": 1}, {"state": 1})
        for row in ("null", "false", "1", "[]", "{}", '{"tick":null}', '{"tick":true}',
                    '{"tick":1.5}', '{"tick":-1}', '{"tick":', '{"time":NaN}'):
            with self.subTest(row=row):
                self.assertIsNone(self.replay(False, row, row)["first_desync"])
        self.replay(False, "null", {"tick": 0})
        self.replay(False, '{"tick":0}\nnull', '{"tick":0}\nnull')

    def test_ticks_compared(self):
        left = '{"tick":4}\n{"tick":5}'
        self.assertEqual(self.replay(True, left, left)["ticks_compared"], 2)
        result = self.replay(False, left, '{"tick":3}\n{"tick":5}')
        self.assertEqual(result["first_desync"], {"index": 0, "tick": 4, "run_a": {"tick": 4}, "run_b": {"tick": 3}})
        self.assertEqual(result["ticks_compared"], 1)
        short = self.replay(False, left, '{"tick":4}')
        self.assertEqual(short["ticks_compared"], 1)
        self.assertIn("length mismatch", short["errors"][0])

    def test_hashes(self):
        for bad in (None, "", "  ", False, 1, [], {}):
            with self.subTest(bad=bad):
                self.cli(False, "audit-netcode", self.write("net.json", {"replay_hashes": [bad, bad]}))
        self.cli(False, "audit-netcode", self.write("net.json", {"replay_hashes": ["abc", "def"]}))
        result = self.cli(True, "audit-netcode", self.write("net.json", {"replay_hashes": ["abc", "abc"]}))
        self.assertEqual(result["metrics"]["unique_replay_hashes"], 1)

    def test_timing(self):
        for sample in ([True] * 10, [12] * 9 + [True], None, 3, {"frametimes_ms": "1" * 10},
                       {"frametimes_ms": None}, '{"frametimes_ms":'):
            with self.subTest(sample=sample):
                self.cli(False, "audit-frametimes", self.write("timing.json", sample))
        for sample in ([12] * 10, {"frametimes_ms": ["12"] * 10}):
            report = self.cli(True, "audit-frametimes", self.write("timing.json", sample))
            self.assertEqual(report["metrics"]["p95_ms"], 12)
        csv = self.write("trace.csv", "MsBetweenPresents\nNA\n" + "12\n" * 10)
        self.assertEqual(self.cli(True, "audit-frametimes", csv)["metrics"]["samples"], 10)

    def test_finite_limits(self):
        parser = qa.build_parser()
        for command, flags in (
            (["diff-frames", "a", "b"], ["--min-psnr", "--min-ssim", "--max-changed-pct"]),
            (["audit-sequence", "frames"], ["--min-luma", "--min-ssim", "--max-chroma-jump"]),
            (["audit-frametimes", "trace"], ["--max-thermal-drift-pct"]),
            (["audit-gate", "gate"], ["--pass-threshold"]),
            (["audit-playtest", "report"], ["--pass-threshold"]),
        ):
            for flag in flags:
                parser.parse_args(command + [flag, "0.5"])
                for value in ("nan", "inf", "-inf"):
                    with self.subTest(command=command, flag=flag, value=value), redirect_stderr(StringIO()):
                        with self.assertRaises(SystemExit) as failure:
                            parser.parse_args(command + [f"{flag}={value}"])
                        self.assertEqual(failure.exception.code, 2)

    def test_size_recovery(self):
        for i, width in enumerate((1, 2, 1, 1)):
            data = f"P6\n{width} 1\n255\n".encode() + bytes([80 + i]) * (3 * width)
            (self.root / f"{i}.ppm").write_bytes(data)
        result = self.cli(False, "audit-sequence", self.root)
        self.assertEqual(result["errors"], ["1.ppm: resolution 2x1 != 1x1"])
        self.assertEqual(result["metrics"]["frames"], 4)
        self.assertGreater(result["metrics"]["min_consecutive_ssim"], 0.99)
        self.assertLess(result["metrics"]["min_consecutive_ssim"], 1.0)

    def test_ppm_range(self):
        frame = self.root / "one.ppm"
        for maximum, size in ((1, 1), (256, 2)):
            with self.subTest(maximum=maximum):
                header = f"P6\n1 1\n{maximum}\n".encode()
                frame.write_bytes(header + maximum.to_bytes(size, "big") * 3)
                self.assertEqual(qa.decode_frame(frame)["pixels"], [(255, 255, 255, 255)])
                frame.write_bytes(header + bytes(2 * size) + (maximum + 1).to_bytes(size, "big"))
                with self.assertRaises(ValueError):
                    qa.decode_frame(frame)
                self.assertIn("maxval", self.cli(False, "diff-frames", frame, frame)["errors"][0])

    def test_bounded_signature(self):
        payload = b"P6\n1 1\n255\nabc"
        header = BytesIO(payload)
        with patch.object(header, "read", wraps=header.read) as read:
            with patch.object(Path, "open", side_effect=[header, BytesIO(payload)]):
                self.assertEqual(qa.decode_frame(self.root / "frame.png")["pixels"], [(97, 98, 99, 255)])
        read.assert_called_once_with(8)

    def gate(self, valid, sha, **identity):
        check = {"exit_code": 0, "passed": True, **identity}
        doc = {"schema_version": "1.0.0", "verdict": "PASS", "commit_sha": sha, "checks": [check]}
        result = self.cli(valid, "audit-gate", self.write("gate.json", doc))
        self.assertEqual(result["verdict"], "PASS" if valid else "FAIL")
        return result

    def test_commit_pin(self):
        for sha in ("main", "a" * 6, "a" * 41, "abcdefg", "deadbeef\n", " deadbeef"):
            with self.subTest(sha=sha):
                self.assertIn("commit_sha", self.gate(False, sha, id="build")["errors"][0])
        for sha in ("012ABcd", "f" * 40):
            self.assertEqual(self.gate(True, sha, name="build")["metrics"]["commit_sha"], sha)

    def test_check_identity(self):
        self.gate(True, "deadbeef", id="build")
        self.gate(True, "deadbeef", name="build")
        for identity in ({}, {"id": 1}, {"name": {}}, {"name": " ", "id": ""}):
            with self.subTest(identity=identity):
                result = self.gate(False, "deadbeef", **identity)
                self.assertEqual(result["metrics"]["checks_passed"], 0)

    def test_engine_objects(self):
        self.write("ProjectSettings/ProjectSettings.asset", "")
        (self.root / "Assets").mkdir()
        self.write("Config/DefaultGame.ini", "ProjectVersion=1.0.0\n")
        self.write("Config/DefaultEngine.ini", "")
        for command, path, good in (
            ("verify-unity", "Packages/manifest.json", {"dependencies": {}}),
            ("verify-unreal", "demo.uproject", {"FileVersion": 3, "EngineAssociation": "5.5"}),
            ("verify-custom", "engine_manifest.json", {"engine_name": "test", "fixed_tick_hz": 60, "headless_test_cmd": "test"}),
        ):
            self.write(path, good)
            self.cli(True, command, self.root)
            for raw in ("null", "[]", "false", "{"):
                with self.subTest(command=command, raw=raw):
                    self.write(path, raw)
                    errors = self.cli(False, command, self.root)["errors"]
                    self.assertEqual(len(errors), 1)
                    self.assertIn("invalid JSON" if raw == "{" else "root", errors[0])

    def test_missing_assets_root(self):
        self.write("ProjectSettings/ProjectSettings.asset", "")
        self.write("Packages/manifest.json", {})
        self.assertIn("Assets", self.cli(False, "verify-unity", self.root)["errors"][0])
        (self.root / "Assets").mkdir()
        self.cli(True, "verify-unity", self.root)

    def test_pcg_integers(self):
        good = {"grid": [[0, 0]], "spawn": {"row": "0", "col": 0}, "goal": [0, "1"],
                "active_attackers": "2", "token_cap": 2}
        self.cli(True, "audit-pcg", self.write("pcg.json", good))
        for patch_data in ({"spawn": [-0.5, 0]}, {"spawn": {"r": 0.9, "c": 0}},
                           {"goal": {"y": None, "x": 1}}, {"spawn": {"row": None, "col": 0}},
                           {"goal": [False, 1]}, {"token_cap": 2.5}, {"active_attackers": 2.5},
                           {"active_attackers": True}, {"token_cap": "two"}):
            with self.subTest(patch_data=patch_data):
                self.cli(False, "audit-pcg", self.write("pcg.json", good | patch_data))

    def test_semver(self):
        for version, valid in (("1.0.0-a.2+03", True), ("1.0.0-0.1-beta", True), ("1.0.0-01", False),
                               ("1.0.0-a..b", False), ("1.0.0+..", False), ("1.0.0-a+1.", False)):
            with self.subTest(version=version):
                self.write("package.json", {"version": version, "scripts": {"build": "tsc"}})
                self.cli(valid, "verify-web", self.root)
                self.write("Cargo.toml", f'[package]\nversion = "{version}"\n')
                self.cli(valid, "verify-custom", self.root)
                self.write("demo.uproject", {"FileVersion": 3, "EngineAssociation": "5.5"})
                self.write("Config/DefaultEngine.ini", "")
                self.write("Config/DefaultGame.ini", f"ProjectVersion={version}\n")
                self.cli(valid, "verify-unreal", self.root)

    def test_solution_references(self):
        self.write("package.json", {"version": "1.0.0", "scripts": {"build": "tsc"}, "dependencies": {"typescript": "5"}})
        strict = {"compilerOptions": {"strict": True}}
        refs = [{"path": "./app.json"}]
        solution = {"files": [], "references": refs}
        self.write("tsconfig.json", solution | strict)
        self.cli(False, "verify-web", self.root)
        self.write("app.json", {"compilerOptions": {"strict": False}})
        self.cli(False, "verify-web", self.root)
        self.write("app.json", strict)
        self.cli(True, "verify-web", self.root)
        self.write("tsconfig.json", solution)
        self.cli(True, "verify-web", self.root)
        self.write("tsconfig.json", solution | {"references": refs + [{}]})
        self.cli(False, "verify-web", self.root)

    def panel(self):
        persona = "playtester_story_explorer"
        common = {"schema_version": "1.0.0", "verdict": "PASS", "genre_context": "puzzle", "commit_sha": "deadbeef"}
        session = common | qa.PLAYTESTER_PERSONAS[persona] | {
            "persona_id": persona, "mechanics_audited": ["jump"], "open_items": ["hardware timing"],
            "findings": [{"id": "F1", "title": "jump", "severity": "S3", "priority": "P3",
                          "evidence_type": "replay_trace", "repro_or_evidence": "row 1", "status": "verified_closed"}],
        }
        return common | {"panel_id": "trial", "reviewer_role_id": "qa_lead", "sessions": [session]}

    def test_playtest_enums(self):
        panel = self.panel()
        self.cli(True, "audit-playtest", self.write("play.json", panel))
        session = panel["sessions"][0]
        finding = session["findings"][0]
        for obj, key in ((panel, "verdict"), (session, "verdict"), (finding, "severity"), (finding, "priority"),
                         (finding, "evidence_type"), (finding, "status")):
            with self.subTest(key=key):
                original = obj[key]
                obj[key] = []
                result = self.cli(False, "audit-playtest", self.write("play.json", panel))
                self.assertIn(key, result["errors"][0])
                obj[key] = original

    def test_nested_grading(self):
        panel = self.panel()
        session = panel["sessions"][0]
        self.cli(True, "audit-playtest", self.write("panel.json", panel))
        session["grading_report"] = {}
        for doc in (session, panel):
            result = self.cli(False, "audit-playtest", self.write("panel.json", doc))
            self.assertIn("grading_report", result["errors"][0])
        grade = {
            "schema_version": "1.0.0", "grading_id": "pt-grade-001", "domain": "engineering_code",
            "commit_sha": panel["commit_sha"], "artifact_paths": ["game/build.exe"],
            "author_role": "game_programmer", "reviewer_role": "qa_lead",
            "author_model": "gemini-4-neon", "reviewer_model": "claude-opus-5-5", "raw_score": 9.5,
            "evidence": [{"type": "oracle", "ref": "playtest_panel.json", "verified": True}],
            "defect_flags": [], "gaps_to_10": ["Physical hardware testing remains open."],
            "rationale": "Replay and timing checks pass for the synthetic session.",
        }
        session["grading_report"] = grade
        report = self.write("panel.json", panel)
        self.assertIn("blocks PASS", self.cli(False, "audit-playtest", report)["errors"][0])
        self.cli(True, "audit-playtest", report, "--pass-threshold", "9.5")
        grade["commit_sha"] = "0123456"
        errors = self.cli(False, "audit-playtest", self.write("panel.json", panel))["errors"]
        self.assertIn("sessions[0].grading_report binding", errors[0])
        grade["commit_sha"] = panel["commit_sha"]
        grade["raw_score"] = 7.0
        errors = self.cli(False, "audit-playtest", self.write("panel.json", panel))["errors"]
        self.assertIn("sessions[0].grading_report blocks PASS", errors[0])
