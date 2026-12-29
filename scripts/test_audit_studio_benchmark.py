import sys
import unittest
from pathlib import Path
import argparse
import json
import subprocess
import tempfile
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import studio_benchmark as app


class Regression(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.scripts = self.root / "scripts"
        self.scripts.mkdir(parents=True)
        self.templates = self.root / ".agents/skills/telemetry-analyst/resources"
        self.parser = argparse.ArgumentParser()
        self.subs = self.parser.add_subparsers()
        self.mod = NS(build_parser=lambda: self.parser)
        self.ok = NS(returncode=0, stdout="{}", stderr="")
        self.enterContext(patch.object(app, "_load_module", return_value=self.mod))
        self.original_run = app._run_py
        self.run = self.enterContext(patch.object(app, "_run_py", return_value=self.ok))

    def test_bounded_cli(self):
        stub = self.scripts / "probe.py"
        stub.touch()
        self.mod.main = lambda argv: 0
        with patch.object(app.subprocess, "run", side_effect=subprocess.TimeoutExpired("probe", 0.01)) as run:
            with self.assertRaises(subprocess.TimeoutExpired):
                self.original_run(stub, [], timeout=0.01)
            self.assertEqual(run.call_args.kwargs["timeout"], 0.01)

    def test_parsed_content(self):
        (self.scripts / "check_repository.py").touch()
        fields = dict(tools=["read_file", "run_command"], write_globs=["game/tests/**"], mcp=["godot"])
        for data, valid in [((fields, "Body text."), True), ((fields, ""), False), ((dict(fields, mcp=[]), "Body text."), False), ({}, False)]:
            self.mod.parse_frontmatter = lambda text: data
            self.assertEqual(app.evaluate_d1(self.root).probes[0].evidence["yaml_list_frontmatter_ok"], valid)

    def profile(self, meta):
        path = self.root / ".gemini/agents/qa_lead.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(".agents/skills/qa-lead/SKILL.md")
        with patch.object(app, "parse_structured_frontmatter", return_value=(meta, "")):
            return app.evaluate_d1(self.root)

    def test_reviewer_scope(self):
        for fields, valid in [
            (dict(read_only=True), True), (dict(write_globs=["game/tests/**"]), True),
            (dict(read_only=False, tools=["write_file"]), False), (dict(write_paths=["tests/../src/**"]), False),
            (dict(write_globs=["reports/**"], write_paths=["game/**"]), False),
        ]:
            self.assertEqual(bool(self.profile(fields).probes[1].evidence["isolated_reviewers"]), valid)

    def test_roster_multiplicity(self):
        table = self.root / "studio/ROSTER.md"
        table.parent.mkdir(parents=True)
        skill = self.root / ".agents/skills/qa-lead/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.touch()
        row = "| [qa_lead](../.agents/skills/qa-lead/SKILL.md) |\n"
        table.write_text(row)
        self.assertTrue(self.profile({}).probes[3].passed)
        table.write_text(row * 2)
        self.assertFalse(self.profile({}).probes[3].passed)

    def governance(self, reviewers):
        (self.root / "GEMINI.md").write_text("single-writer and reviewer")
        d1 = NS(probes=[NS(id="d1.structured_agent_frontmatter", score=1.5, evidence=dict(isolated_reviewers=reviewers))])
        d3 = NS(probes=[NS(id="d3.engine_qa_pipeline", score=1, evidence=dict(default_fail_gate=dict(good_rc=0, bad_rc=1)))])
        d4 = NS(probes=[NS(id="d4.s8_qa_default_fail_gate", passed=True)])
        return next(p.evidence for p in app.evaluate_d5(self.root, d1, d3, d4).probes if "single_writer_globs" in p.evidence)

    def test_reviewer_evidence(self):
        self.assertTrue(self.governance(["qa_lead", "security_engineer", "policy_analyst"])["single_writer_globs"])
        self.assertFalse(self.governance(["qa_lead"] * 3)["single_writer_globs"])

    def test_grading_available(self):
        self.assertFalse(self.governance([])["default_fail_executed"])

    def envelopes(self):
        validator = NS(validate_event=lambda ev: [] if ev.get("platform") == "web" else ["missing platform"])
        return app._extract_template_envelope_keys_and_validate(self.root, validator)

    def test_web_platform(self):
        self.templates.mkdir(parents=True)
        file = self.templates / "web_telemetry_client.ts"
        file.write_text("const ev = {\nplatform: 'web',\n};")
        self.assertTrue(self.envelopes()["web_worker"]["envelope_valid"])
        file.write_text("const ev = {\nevent_name,\n};")
        self.assertFalse(self.envelopes()["web_worker"]["envelope_valid"])

    def test_batch_clock(self):
        self.templates.mkdir(parents=True)
        self.assertFalse(self.envelopes()["unity"]["no_hardcoded_batch_mono"])
        file = self.templates / "unity_telemetry_client.cs"
        file.write_text(r'.Append(",\"batch_sent_mono_ms\":").Append(batchMonoMs)')
        self.assertTrue(self.envelopes()["unity"]["no_hardcoded_batch_mono"])
        file.write_text(r'\"batch_sent_mono_ms\":{monoMs}')
        self.assertFalse(self.envelopes()["unity"]["no_hardcoded_batch_mono"])

    def test_separate_rejections(self):
        (self.scripts / "telemetry_pipeline.py").touch()
        def cli(script, args):
            if args[0] == "simulate":
                Path(args[2]).write_text('{"event_name": "test"}\n')
            if args[0] == "validate" and Path(args[1]).name != "sim.jsonl":
                events = Path(args[1]).read_text()
                error = "forbidden PII field" if "email" in events else reason
                return NS(returncode=int(bool(error)), stderr=error, stdout="")
            return self.ok
        self.run.side_effect = cli
        for reason, valid in [("requires source_trust == 's2s_ledger'", True), ("", False), ("Traceback", False)]:
            ev = app._probe_telemetry_pipeline(self.root, self.root).evidence
            self.assertEqual(ev["core_cli_pii_s2s_ok"], valid)

    def test_pseudo_values(self):
        (self.scripts / "narrative_l10n_pipeline.py").touch()
        pseudo = self.subs.add_parser("pseudo-l10n")
        pseudo.add_argument("source")
        pseudo.add_argument("--mode")
        with patch.object(app, "_run_discriminating_probe", return_value=(False, {})):
            for suffix, valid in [("", False), (" extra length", True)]:
                self.run.side_effect = [
                    NS(stdout=json.dumps({"dlg.ammo": "Found {$ammo} shells in depot" + suffix}), returncode=0),
                    NS(stdout=json.dumps({"dlg.ammo": "\u2068{$ammo}\u2069"}), returncode=0),
                ]
                result = app._probe_narrative_l10n_pipeline(self.root, self.root).evidence["pseudo_l10n"]
                self.assertEqual(result["en_xa_ok"], valid)
                self.assertTrue(result["ar_xb_bidi_ok"])

    def test_rig_reasons(self):
        (self.scripts / "rig_pipeline.py").touch()
        reasons = ["non-deform helper/leaf bones leaked (Pole_Knee_L)", "Split animation clip",
                   "EXT_meshopt_compression rejected by stock Godot"]
        for errors, valid in [(reasons, True), (["unknown"] * 3, False), (["Traceback"] * 3, False)]:
            self.run.side_effect = [
                NS(returncode=1, stdout=json.dumps(dict(valid=False, errors=[e])), stderr=e) for e in errors
            ] + [self.ok, self.ok]
            ev = app._probe_rig_pipeline(self.root, self.root).evidence
            for key in ("pole_knee_caught", "slotted_001_error", "meshopt_godot_blocked"):
                self.assertEqual(ev[key], valid)

    def test_model_denial(self):
        (self.scripts / "asset_pipeline.py").touch()
        ingest = self.subs.add_parser("ingest-local")
        for field in ("--ai-generated", "--seed", "--generator-model", "--c2pa"):
            ingest.add_argument(field)
        self.subs.add_parser("verify").add_argument("--mode")
        def cli(script, args):
            if "--ai-generated" in args:
                if "trellis-2-mit" in args:
                    manifest = Path(args[args.index("--project-root") + 1]) / "game/assets/manifest.spdx.json"
                    manifest.parent.mkdir(parents=True, exist_ok=True)
                    manifest.write_text('{"ai_generated": true, "generator_model": "trellis-2-mit"}')
                elif "--seed" not in args:
                    return NS(returncode=1, stderr="missing seed")
            if "verify" in args and "proj_bad_ai" in str(args):
                return NS(returncode=1, stderr=diagnosis if "--mode" in args else "missing mode")
            return self.ok
        self.run.side_effect = cli
        for diagnosis, valid in [("missing seed", False), ("blocked non-commercial/litigated AI generator 'FLUX.1 Kontext [dev]'", True)]:
            result = app._probe_asset_pipeline(self.root, self.root)
            self.assertEqual(result.evidence["ai_redlist_blocked"], valid)

    def test_single_fault_fixtures(self):
        for name in ("engine_qa", "narrative_l10n", "release_compliance"):
            (self.scripts / (name + "_pipeline.py")).touch()
        comparisons = {}
        def capture(*args, **opts):
            target = opts["bad_target"]
            if isinstance(target, Path) and target.name in ("pcg_disconnected.json", "catalog_bad.json", "steampipe_bad.json"):
                comparisons[target.name] = (json.loads(opts["good_target"].read_text()), json.loads(target.read_text()))
            return False, {}
        with patch.object(app, "_run_discriminating_probe", side_effect=capture):
            app._probe_engine_qa_pipeline(self.root, self.root)
            app._probe_narrative_l10n_pipeline(self.root, self.root)
            app._probe_release_compliance_pipeline(self.root, self.root)
        for file, key in [("pcg_disconnected.json", "grid"), ("steampipe_bad.json", "chunk_align_bytes")]:
            good, bad = comparisons[file]
            self.assertNotEqual(good.pop(key), bad.pop(key))
            self.assertEqual(good, bad)
        good, bad = comparisons["catalog_bad.json"]
        self.assertEqual(good["locales"]["ru-RU"]["dlg.score"], bad["locales"]["ru-RU"]["dlg.score"])
        self.assertNotEqual(good["locales"]["ru-RU"]["dlg.plural"], bad["locales"]["ru-RU"]["dlg.plural"])

    def test_slice_identity(self):
        for name in ("narrative_l10n", "voice_audio", "release_compliance", "asset", "rig"):
            (self.scripts / (name + "_pipeline.py")).touch()
        evidence = dict(ai_generated_provenance_ok=True, godot_import_nonfail=True)
        d3 = NS(probes=[NS(id="d3." + name + "_pipeline", passed=True, score=4, evidence=evidence)
                        for name in ("narrative_l10n", "voice_audio", "release_compliance", "asset")])
        def cli(script, args):
            if args[0] == "ingest-local" and "--ai-generated" in args:
                def option(name):
                    return args[args.index("--" + name) + 1]
                manifest = Path(option("project-root")) / "game/assets/manifest.spdx.json"
                manifest.parent.mkdir(parents=True, exist_ok=True)
                digest = app._sha256_file(Path(args[1]))
                entries.append(dict(asset_id=option("id"), generator_model=option("generator-model"),
                                    c2pa=option("c2pa"), seed=42, license_snapshot_sha256="e" * 64, ai_generated=True,
                                    derived_outputs=[dict(sha256="0" * 64 if case == "digest" else digest)]))
                manifest.write_text(json.dumps(dict(assets=entries)))
            if args[0] == "audit-compliance" and case == "ledger":
                Path(args[1]).write_text("{}")
            if args[0] == "validate-manifest" and case == "voice":
                Path(args[1]).write_text("{}")
            return self.ok
        self.run.side_effect = cli
        with patch.object(app, "_run_slice_stage_cli", return_value=(True, "")):
            for case in ("voice", "digest", "ledger", "clean"):
                entries = []
                folder = self.root / case
                result = app.evaluate_d4(self.root, folder, d3)
                voice = next(p for p in result.probes if p.id == "d4.s3_voice_viseme")
                self.assertEqual(voice.passed, case != "voice")
                file = folder / "micro_slice/s6_provenance_telemetry_contract.json"
                report = json.loads(file.read_text())
                self.assertEqual(report["asset_full_ai"], case in ("clean", "ledger"))
                self.assertEqual(report["ledger_linked"], case == "clean")


if __name__ == "__main__":
    unittest.main()
