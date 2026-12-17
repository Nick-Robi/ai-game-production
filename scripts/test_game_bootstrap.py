import io
import json
import shutil
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import game_bootstrap as gb
from scripts import visual_pipeline as vp


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = gb.main(argv)
    return code, json.loads(buf.getvalue())


SAMPLE_PRODUCTION = (
    "# Game Production Plan\n\n"
    "## Project vision\n\n"
    "- **Title / working codename:** `<TBD>`\n"
    "- **Studio Autonomy & AI-Provenance Mode:** `<TBD — select one: ai_first_autonomous | hybrid_ai | human_only>`\n"
    "- **Owner Creative Seed / Writing Brief:** `<TBD — seed>`\n"
    "- **Genre, 30-second loop & experience model (`MDA + DDE`):** `<TBD — genre>`\n"
    "- **Design Razor:** `<TBD — razor>`\n"
    "- **Engine, fixed-tick rate & primary language:** `<TBD — engine>`\n"
)


class GameBootstrapTests(TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "proj"
        self.root.mkdir(parents=True, exist_ok=True)

    def test_init_game_dry_run_and_all_engines(self) -> None:
        _write(self.root / "PRODUCTION.md", SAMPLE_PRODUCTION)
        dry_code, dry_res = _run_cli([
            "init-game", "--project-root", str(self.root), "--title", "Sky Forge",
            "--mode", "ai_first_autonomous", "--engine", "godot", "--seed", "Clockwork archipelago",
            "--genre", "3D action roguelite", "--tick-hz", "60", "--dry-run",
        ])
        self.assertEqual(dry_code, 0)
        self.assertTrue(dry_res["dry_run"])
        self.assertIn("game/project.godot", dry_res["planned_files"])
        self.assertIn("PRODUCTION.md", dry_res["planned_files"])
        self.assertFalse((self.root / "game").exists())
        self.assertIn("`<TBD>`", (self.root / "PRODUCTION.md").read_text(encoding="utf-8"))

        expected_by_engine = {
            "godot": ("game/project.godot", "game/src/metric_gym.gd", "game/tests/smoke_test.gd"),
            "web": ("game/web/index.html", "game/web/main.js", "game/tests/smoke_test.mjs"),
            "unity": ("game/Assets/Scripts/MetricGymController.cs", "game/Assets/Tests/SmokeHarness.cs"),
            "custom": ("game/src/sim_tick.py", "game/tests/smoke_test.py"),
            "unreal": ("game/src/sim_tick.py", "game/tests/smoke_test.py"),
        }
        for eng, rels in expected_by_engine.items():
            eroot = self.root / f"eng_{eng}"
            _write(eroot / "PRODUCTION.md", SAMPLE_PRODUCTION)
            code, res = _run_cli([
                "init-game", "--project-root", str(eroot), "--title", f"Game {eng}",
                "--mode", "hybrid_ai", "--engine", eng, "--seed", "Seed story",
                "--genre", "Action", "--tick-hz", "120",
            ])
            self.assertEqual(code, 0, res)
            for d in gb.GAME_DIRS:
                self.assertTrue((eroot / d).is_dir())
            for rel in rels:
                self.assertTrue((eroot / rel).is_file(), f"{eng} missing {rel}")
            ledger = json.loads((eroot / "game/feature_ledger.json").read_text(encoding="utf-8"))
            self.assertEqual([f["id"] for f in ledger["features"]], ["F001_boot_metric_gym", "F002_core_30s_loop", "F003_atomic_save_reload"])
            self.assertTrue(all(f["passes"] is False for f in ledger["features"]))
            prod_text = (eroot / "PRODUCTION.md").read_text(encoding="utf-8")
            self.assertIn(f"`Game {eng}`", prod_text)
            self.assertIn("`hybrid_ai`", prod_text)
            self.assertIn("Seed story", prod_text)
            self.assertIn(f"`{eng}` (120 Hz fixed tick", prod_text)

        smoke_py = subprocess.run([sys.executable, str(self.root / "eng_custom/game/tests/smoke_test.py")], capture_output=True, text=True, check=False)
        self.assertEqual(smoke_py.returncode, 0, smoke_py.stderr)
        if shutil.which("node"):
            smoke_js = subprocess.run(["node", str(self.root / "eng_web/game/tests/smoke_test.mjs")], capture_output=True, text=True, check=False)
            self.assertEqual(smoke_js.returncode, 0, smoke_js.stderr)

    def test_init_game_no_overwrite_without_force_and_force_overwrite(self) -> None:
        _write(self.root / "game/feature_ledger.json", '{"custom": true}\n')
        _write(self.root / "PRODUCTION.md", SAMPLE_PRODUCTION)
        code, res = _run_cli([
            "init-game", "--project-root", str(self.root), "--title", "Keep Test",
            "--mode", "human_only", "--engine", "custom", "--seed", "Original seed",
        ])
        self.assertEqual(code, 0)
        self.assertIn("game/feature_ledger.json", res["skipped"])
        self.assertEqual((self.root / "game/feature_ledger.json").read_text(encoding="utf-8"), '{"custom": true}\n')
        self.assertTrue((self.root / "game/src/sim_tick.py").is_file())

        fcode, fres = _run_cli([
            "init-game", "--project-root", str(self.root), "--title", "Forced Title",
            "--mode", "ai_first_autonomous", "--engine", "custom", "--seed", "New seed", "--force",
        ])
        self.assertEqual(fcode, 0)
        self.assertIn("game/feature_ledger.json", fres["written"])
        ledger = json.loads((self.root / "game/feature_ledger.json").read_text(encoding="utf-8"))
        self.assertEqual(ledger["title"], "Forced Title")
        self.assertIn("`Forced Title`", (self.root / "PRODUCTION.md").read_text(encoding="utf-8"))

    def test_scaffold_evidence_default_fail_and_non_owner_grader(self) -> None:
        contract = {
            "schema_version": "1.0.0",
            "root": "product",
            "nodes": {
                "product": {"level": "product", "title": "Game", "owner": "game_director", "reviewer": "owner", "what_done_means": "Full shippable game on all locked platforms.", "criteria": [{"id": "n-p1", "type": "node", "ref": "P1", "describes": "P1 done"}]},
                "P1": {
                    "level": "card", "title": "Prototype", "owner": "game_programmer", "reviewer": "qa_lead",
                    "what_done_means": "Metric Gym builds and passes headless smoke.",
                    "criteria": [
                        {"id": "handoff", "type": "handoff", "path": "game/evidence/cards/P1.handoff.json", "describes": "Handoff P1"},
                        {"id": "grade", "type": "grade", "path": "game/evidence/cards/P1.grade.json", "describes": "Grade P1"},
                    ],
                },
                "QA1": {
                    "level": "card", "title": "QA Audit", "owner": "qa_lead", "reviewer": "production_orchestrator",
                    "what_done_means": "QA suite passes independent audit.",
                    "criteria": [
                        {"id": "handoff", "type": "handoff", "path": "game/evidence/cards/QA1.handoff.json", "describes": "Handoff QA1"},
                        {"id": "grade", "type": "grade", "path": "game/evidence/cards/QA1.grade.json", "describes": "Grade QA1"},
                    ],
                },
            },
        }
        _write(self.root / "studio/done_contract.json", json.dumps(contract))

        code, res = _run_cli(["scaffold-evidence", "--project-root", str(self.root), "--node", "P1"])
        self.assertEqual(code, 0)
        self.assertEqual(res["author_role"], "game_programmer")
        self.assertEqual(res["reviewer_role"], "qa_lead")
        self.assertEqual(res["commit_sha"], "0" * 40)
        handoff = json.loads((self.root / "game/evidence/cards/P1.handoff.json").read_text(encoding="utf-8"))
        grade = json.loads((self.root / "game/evidence/cards/P1.grade.json").read_text(encoding="utf-8"))
        self.assertEqual(handoff["verdict"], "FAIL")
        self.assertEqual(handoff["from_role"], "game_programmer")
        self.assertEqual(handoff["to_role"], "qa_lead")
        self.assertEqual(grade["verdict"], "FAIL")
        self.assertEqual(grade["author_role"], "game_programmer")
        self.assertEqual(grade["reviewer_role"], "qa_lead")

        qcode, qres = _run_cli(["scaffold-evidence", "--project-root", str(self.root), "--node", "QA1"])
        self.assertEqual(qcode, 0)
        self.assertEqual(qres["reviewer_role"], "production_orchestrator")

        skip_code, skip_res = _run_cli(["scaffold-evidence", "--project-root", str(self.root), "--node", "P1", "--reviewer", "production_orchestrator", "--commit-sha", "abc1234"])
        self.assertEqual(skip_code, 0)
        self.assertEqual(len(skip_res["skipped"]), 2)
        self.assertEqual(json.loads((self.root / "game/evidence/cards/P1.handoff.json").read_text(encoding="utf-8"))["to_role"], "qa_lead")

        ov_code, ov_res = _run_cli(["scaffold-evidence", "--project-root", str(self.root), "--node", "P1", "--reviewer", "production_orchestrator", "--commit-sha", "abc1234", "--overwrite"])
        self.assertEqual(ov_code, 0)
        self.assertEqual(len(ov_res["written"]), 2)
        ov_handoff = json.loads((self.root / "game/evidence/cards/P1.handoff.json").read_text(encoding="utf-8"))
        self.assertEqual(ov_handoff["to_role"], "production_orchestrator")
        self.assertEqual(ov_handoff["commit_sha"], "abc1234")

        bad_self, bad_res = _run_cli(["scaffold-evidence", "--project-root", str(self.root), "--node", "P1", "--reviewer", "game_programmer"])
        self.assertEqual(bad_self, 1)
        self.assertIn("Self-review forbidden", bad_res["errors"][0])

        bad_node, _ = _run_cli(["scaffold-evidence", "--project-root", str(self.root), "--node", "MISSING"])
        self.assertEqual(bad_node, 1)

    def test_merge_provenance_happy_chord_drift_and_dry_run(self) -> None:
        tex_a = _write(self.root / "game/assets/hero.png", "png-bytes-a")
        tex_b = _write(self.root / "game/assets/rock.png", "png-bytes-b")
        sha_a = vp.sha256_file(tex_a)
        sha_b = vp.sha256_file(tex_b)

        _write(self.root / "game/assets/provenance/character_artist/hero.provenance.json", json.dumps({
            "asset_id": "char:hero_01", "path": "game/assets/hero.png", "sha256": sha_a,
            "generator_model": "FLUX.1-schnell", "c2pa_signed": True,
            "human_authorship_actions": ["retopo", "uv_unwrap"], "recorded_at_utc": "2026-12-07T10:00:00+00:00",
        }))
        _write(self.root / "game/assets/provenance/environment_artist/env.provenance.json", json.dumps({
            "schema_version": "1.0.0",
            "records": [{
                "asset_id": "env:rock_01", "path": "game/assets/rock.png", "sha256": sha_b,
                "generator_model": "material-maker-cli", "c2pa_signed": True,
                "recorded_at_utc": "2026-12-07T10:01:00+00:00",
            }],
        }))

        dry_code, dry_res = _run_cli(["merge-provenance", "--project-root", str(self.root), "--require-c2pa", "--dry-run"])
        self.assertEqual(dry_code, 0, dry_res)
        self.assertTrue(dry_res["dry_run"])
        self.assertEqual(dry_res["record_count"], 2)
        self.assertFalse((self.root / "game/assets/visual_provenance.json").exists())
        self.assertFalse((self.root / "game/compliance/human_authorship_ledger.json").exists())

        ok_code, ok_res = _run_cli(["merge-provenance", "--project-root", str(self.root), "--require-c2pa"])
        self.assertEqual(ok_code, 0, ok_res)
        prov = json.loads((self.root / "game/assets/visual_provenance.json").read_text(encoding="utf-8"))
        ledger = json.loads((self.root / "game/compliance/human_authorship_ledger.json").read_text(encoding="utf-8"))
        self.assertEqual([r["asset_id"] for r in prov["records"]], ["char:hero_01", "env:rock_01"])
        self.assertTrue(ledger["entries"][0]["copyrightable_human_selection_or_edit"])
        self.assertFalse(ledger["entries"][1]["copyrightable_human_selection_or_edit"])
        self.assertEqual(vp.verify_visual_provenance(self.root, require_c2pa=True), [])

        ho_code, ho_res = _run_cli(["merge-provenance", "--project-root", str(self.root), "--mode", "human_only"])
        self.assertEqual(ho_code, 1)
        self.assertTrue(any("human_only" in e for e in ho_res["errors"]))

        tex_b.write_text("tampered-bytes", encoding="utf-8")
        drift_code, drift_res = _run_cli(["merge-provenance", "--project-root", str(self.root)])
        self.assertEqual(drift_code, 1)
        self.assertTrue(any("SHA-256 drift" in e for e in drift_res["errors"]))

        tex_b.unlink()
        miss_code, miss_res = _run_cli(["merge-provenance", "--project-root", str(self.root)])
        self.assertEqual(miss_code, 1)
        self.assertTrue(any("missing asset on disk" in e for e in miss_res["errors"]))

        _write(tex_b, "png-bytes-b")
        tex_c = _write(self.root / "game/assets/bad.png", "bad-png")
        bad_shard = _write(self.root / "game/assets/provenance/ai_pipeline_artist/bad.provenance.json", json.dumps({
            "asset_id": "mat:bad_01", "path": "game/assets/bad.png", "sha256": vp.sha256_file(tex_c),
            "generator_model": "CHORD", "c2pa_signed": True,
        }))
        chord_code, chord_res = _run_cli(["merge-provenance", "--project-root", str(self.root)])
        self.assertEqual(chord_code, 1)
        self.assertTrue(any("Ubisoft" in e or "Research-Only" in e or "mat:bad_01" in e for e in chord_res["errors"]))

        bad_shard.write_text(json.dumps({
            "asset_id": "mat:bad_01", "path": "game/assets/bad.png", "sha256": vp.sha256_file(tex_c),
            "generator_model": "FLUX.1-dev", "c2pa_signed": True,
        }), encoding="utf-8")
        flux_code, flux_res = _run_cli(["merge-provenance", "--project-root", str(self.root)])
        self.assertEqual(flux_code, 1)
        self.assertTrue(any("Non-commercial" in e for e in flux_res["errors"]))
        bad_shard.unlink()
        tex_d = _write(self.root / "game/assets/prop.png", "png-bytes-d")
        vp.record_visual_provenance(
            self.root, asset_id="prop:crate_01", asset_path=tex_d, generator_model="material-maker-cli",
            c2pa_signed=True, human_authorship_actions=["trim_adjust"], shard_role="environment_artist",
        )
        ok_code2, _ = _run_cli(["merge-provenance", "--project-root", str(self.root), "--require-c2pa"])
        self.assertEqual(ok_code2, 0)
        ledger2 = json.loads((self.root / "game/compliance/human_authorship_ledger.json").read_text(encoding="utf-8"))
        crate_ent = next(e for e in ledger2["entries"] if e["asset_id"] == "prop:crate_01")
        self.assertTrue(crate_ent["copyrightable_human_selection_or_edit"])
        self.assertEqual(crate_ent["human_authorship_actions"], ["trim_adjust"])

        prov_after = json.loads((self.root / "game/assets/visual_provenance.json").read_text(encoding="utf-8"))
        self.assertEqual(len(prov_after["records"]), 3)

    def test_standalone_cli_help(self) -> None:
        proc = subprocess.run([sys.executable, str(Path(gb.__file__).resolve()), "--help"], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("init-game", proc.stdout)
