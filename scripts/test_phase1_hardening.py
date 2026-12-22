from __future__ import annotations

import ast
import csv
import inspect
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / ".agents/skills/mm-terminology/scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / ".agents/skills/mm-terminology/scripts"))

import lookup_term
from scripts import (
    engine_qa_pipeline as eqp,
    research_tracker as rt,
    routing_guards as rg,
    studio_orchestrator as so,
    sync_terminology,
    ue_version_guards as uvg,
    vocab_hook,
    vocab_translator as vt,
)

POSITIVE_HARDENING_CASES: tuple[tuple[str, set[str] | None], ...] = (
    ("Fix our GI and UV seams on the indoor room", {"Global Illumination (GI)", "UV Seams"}),
    ("Check IK foot placement on stairs", {"Inverse Kinematics (IK)", "Foot IK"}),
    ("Fix FK chain on the robot arm", {"Forward Kinematics (FK)"}),
    ("Fix AA shimmering on thin wires", {"Anti-Aliasing (AA)"}),
    ("Check AO darkness in room corners", {"Ambient Occlusion (AO) Map"}),
    ("Fix HUD health bar scaling on ultrawide", {"HUD (Heads-Up Display)"}),
    ("Please make this better, the combat feels sluggish", {"Input-to-photon latency", "Input Buffering"}),
    ("Fix my checkout flow in the cosmetic store", None),
    ("game keeps lagging and dropping frames", {"Frame Time Budget (e.g., 16.6ms for 60 FPS)", "Frame Pacing", "Micro-stutter"}),
    ("my character clips through the floor", {"Capsule Collider", "Tunneling"}),
    ("audio keeps crackling and popping", {"Audio Buses / Mixers", "Voice Limiting / Stealing"}),
    ("text is too tiny to read on TV", {"Accessibility (Colorblind modes, Subtitles, Remapping, Screen Reader)", "Visual Hierarchy"}),
    ("loading screens take forever", {"Async / Threaded Asset Loading"}),
    ("controls feel laggy on gamepad", {"Input-to-photon latency", "Input Buffering"}),
    ("water looks flat and fake", {"Fresnel Effect", "SSR (Screen-Space Reflections)"}),
    ("skin looks like wax or plastic", {"Subsurface Scattering (SSS)", "Roughness Map"}),
    ("nighttime is pitch black and I cannot see", {"Ambient Light", "Global Illumination (GI)"}),
)

NEGATIVE_ACRONYM_AND_NON_GAME_CONTROLS: tuple[str, ...] = (
    "Order AA batteries for the TV remote",
    "Apply UV sunscreen before the beach",
    "Doctor checked the GI tract scan",
    "Federal HUD housing voucher office",
    "Fix my checkout flow on the e-commerce website",
    "Please make this better",
    "Reconcile office payroll and mortgage tax forms",
)


def _clean_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
    return env


def _make_uproject(root: Path, *, assoc: str, plugins: list[str], de_ini: str) -> Path:
    (root / "Config").mkdir(parents=True, exist_ok=True)
    (root / "Content").mkdir(parents=True, exist_ok=True)
    (root / "Source/Demo").mkdir(parents=True, exist_ok=True)
    uproj = {
        "FileVersion": 3,
        "EngineAssociation": assoc,
        "Modules": [{"Name": "Demo", "Type": "Runtime", "LoadingPhase": "Default"}],
        "Plugins": [{"Name": p, "Enabled": True} for p in plugins],
    }
    (root / "Demo.uproject").write_text(json.dumps(uproj, indent=2), encoding="utf-8")
    (root / "Config/DefaultEngine.ini").write_text(de_ini, encoding="utf-8")
    (root / "Config/DefaultGame.ini").write_text("[/Script/EngineSettings.GeneralProjectSettings]\nProjectName=Demo\n", encoding="utf-8")
    (root / "Config/DefaultInput.ini").write_text("[/Script/Engine.InputSettings]\nDefaultPlayerInputClass=/Script/EnhancedInput.EnhancedPlayerInput\n", encoding="utf-8")
    (root / "Source/Demo/Demo.Build.cs").write_text('PublicDependencyModuleNames.AddRange(new string[] { "Core", "EnhancedInput" });', encoding="utf-8")
    return root


class Phase1HardeningTests(unittest.TestCase):
    def test_ue_acp_underscore_digit_tokens_and_bind_address_hardening(self) -> None:
        for plugin in ("ACP", "ACPBridge", "UnrealACP", "ACP_Bridge", "Unreal_ACP_Plugin", "ACP2", "UnrealACP2", "acp_bridge", "my_acp_plugin"):
            self.assertTrue(uvg._is_acp_plugin(plugin), plugin)
        for benign in ("MacPlatform", "BackPack", "ExactPath", "BlackCap", "Capcom"):
            self.assertFalse(uvg._is_acp_plugin(benign), benign)

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            for plugin in ("ACP_Bridge", "Unreal_ACP_Plugin", "ACP2", "UnrealACP2"):
                p58 = _make_uproject(
                    base / f"p58_{plugin}",
                    assoc="5.8",
                    plugins=["ModelContextProtocol", "EditorToolset", plugin, "EnhancedInput"],
                    de_ini="[ModelContextProtocol]\nDefaultBindAddress=127.0.0.1\n",
                )
                res = eqp.verify_unreal_project(p58)
                self.assertFalse(res["valid"], f"should block {plugin} on UE 5.8")
                self.assertTrue(any("UE 5.9+" in e for e in res["errors"]), res["errors"])

            for ok_ini in (
                'DefaultBindAddress="127.0.0.1"',
                'DefaultBindAddress="127.0.0.1" ; loopback',
                'DefaultBindAddress="127.0.0.1" // loopback',
                "DefaultBindAddress=127.0.0.1:8080",
                'DefaultBindAddress="[::1]:8080"',
                'DefaultBindAddress="[::1]"',
            ):
                p_ok = _make_uproject(
                    base / f"ok_{abs(hash(ok_ini))}",
                    assoc="5.9",
                    plugins=["ModelContextProtocol", "EditorToolset", "EnhancedInput"],
                    de_ini=f"[ModelContextProtocol]\n{ok_ini}\n",
                )
                res = eqp.verify_unreal_project(p_ok)
                self.assertTrue(res["valid"], f"failed for {ok_ini}: {res}")

            for bad_ini in (
                'DefaultBindAddress=""',
                'DefaultBindAddress="127.0.0.1',
                "DefaultBindAddress=0.0.0.0",
                "DefaultBindAddress=0.0.0.0:8080",
                'DefaultBindAddress="192.168.1.50:8080"',
            ):
                p_bad = _make_uproject(
                    base / f"bad_{abs(hash(bad_ini))}",
                    assoc="5.9",
                    plugins=["ModelContextProtocol", "EditorToolset", "EnhancedInput"],
                    de_ini=f"[ModelContextProtocol]\n{bad_ini}\n",
                )
                res = eqp.verify_unreal_project(p_bad)
                self.assertFalse(res["valid"], f"should reject {bad_ini}")
                self.assertTrue(any("DefaultBindAddress" in e for e in res["errors"]), res["errors"])

    def test_export_bundle_vocab_hook_lookup_and_shallow_path_safe(self) -> None:
        src = (ROOT / ".agents/skills/mm-terminology/scripts/lookup_term.py").read_text(encoding="utf-8")
        self.assertNotIn(".parents[2]", src)
        tree = ast.parse(src)
        self.assertTrue(any(isinstance(n, ast.Slice) for n in ast.walk(tree)))

        env = _clean_env()
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            sync_terminology.export_bundle(ROOT, bdir)
            p_lookup = subprocess.run(
                [sys.executable, "-B", str(bdir / "mm-terminology/scripts/lookup_term.py"), "--symptom", "fast bullets pass through thin walls", "--format", "json"],
                cwd=td, env=env, capture_output=True, check=False,
            )
            self.assertEqual(p_lookup.returncode, 0, p_lookup.stderr.decode("utf-8", "replace"))
            payload = json.loads(p_lookup.stdout.decode("utf-8"))
            self.assertGreaterEqual(payload["count"], 2)

            p_hook = subprocess.run(
                [sys.executable, "-B", str(bdir / "scripts/vocab_hook.py")],
                input=json.dumps({"prompt": "fast bullets pass through thin walls"}).encode("utf-8"),
                cwd=str(bdir), env=env, capture_output=True, check=False,
            )
            self.assertEqual(p_hook.returncode, 0, p_hook.stderr.decode("utf-8", "replace"))
            hook_doc = json.loads(p_hook.stdout.decode("utf-8"))
            self.assertIn("Continuous Collision Detection", hook_doc["hookSpecificOutput"]["additionalContext"])

    def test_cli_utf8_stdout_without_pythonutf8_env(self) -> None:
        env = _clean_env()
        for label, cmd, is_json in (
            ("lookup_json", [sys.executable, "-B", ".agents/skills/mm-terminology/scripts/lookup_term.py", "--symptom", "fast bullets pass through thin walls", "--format", "json"], True),
            ("lookup_md", [sys.executable, "-B", ".agents/skills/mm-terminology/scripts/lookup_term.py", "--group", "1", "--format", "markdown"], False),
            ("translate_json", [sys.executable, "-B", "scripts/studio_orchestrator.py", "translate", "--prompt", "Global Illumination GI", "--audience", "technical", "--format", "json"], True),
            ("translate_md", [sys.executable, "-B", "scripts/studio_orchestrator.py", "translate", "--prompt", "Global Illumination GI", "--audience", "technical", "--format", "markdown"], False),
        ):
            proc = subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, check=False)
            self.assertEqual(proc.returncode, 0, f"{label}: {proc.stderr.decode('utf-8', 'replace')}")
            text = proc.stdout.decode("utf-8")
            if is_json:
                json.loads(text)
            else:
                self.assertTrue(text.strip(), label)

    def test_tsv_zero_mechanical_or_corrupted_cells_and_distinct_pe_tests(self) -> None:
        with (ROOT / "studio/vocabulary/core_gamedev_ext.tsv").open(encoding="utf-8", newline="") as f:
            ext = list(csv.DictReader(f, delimiter="\t"))
        with (ROOT / "studio/vocabulary/production_engineering.tsv").open(encoding="utf-8", newline="") as f:
            pe = list(csv.DictReader(f, delimiter="\t"))

        for row in ext:
            term = row["term"]
            test = row["test"]
            ep = row["example_prompt"]
            self.assertFalse(test.startswith("Verify ") and " in-engine " in test, term)
            self.assertFalse(re.match(r"^Verify .+?: ", test), term)
            self.assertNotIn("against target quality and performance budget", test, term)
            self.assertFalse(test.rstrip(".").endswith(f"({term})"), term)
            self.assertNotIn("...", test, term)
            self.assertNotIn("[CPU/GPU]", test, term)
            self.assertFalse(re.search(r"\bI\s+(?:kept|thickened|smoothed|eliminated|wired|added|paired|switched|built|tuned|want|left)\b", test), term)
            self.assertFalse(re.match(r"^Configure .+?: ", ep), term)
            self.assertFalse(re.search(r"<[a-z][a-z ]*>", ep), term)
            self.assertFalse(re.search(r"\bI\s+(?:paired|kept|wired|added|switched|built|tuned|want|left|baked|delivered)\b", ep), term)
            self.assertFalse(re.match(r"^[a-z]{1,3}:\s", row["tradeoff"]), term)
            self.assertNotIn("  ", row["guidance"], term)
            if len(row["guidance"]) >= 40:
                self.assertNotIn(row["guidance"][:40], test, term)

        self.assertEqual(len({r["test"] for r in pe}), len(pe))
        for row in pe:
            self.assertFalse(row["test"].startswith(f"Verify {row['term']}:"), row["term"])
            self.assertNotIn(row["guidance"].rstrip(". "), row["test"], row["term"])

        patterns = vt.load_symptom_patterns(ROOT / "studio/vocabulary/symptom_patterns.json")
        for gname, guard in (patterns.get("disambiguation_guards") or {}).items():
            for key, vals in guard.items():
                if key.endswith("_tokens") and isinstance(vals, list):
                    self.assertFalse(any(" " in v for v in vals), f"{gname}.{key}")

    def test_acronym_context_recall_non_game_controls_and_routing_hardening(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        for q, expected_any in POSITIVE_HARDENING_CASES:
            tr = vt.translate(q, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], q)
            vt_terms = [c["term"] for c in tr["detected_concepts"]]
            hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(q, idx, max_hits=5)[0]]
            lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, q, limit=5)]
            self.assertEqual(vt_terms, hk_terms, q)
            self.assertEqual(vt_terms, lt_terms, q)
            if expected_any is not None:
                self.assertTrue(set(vt_terms) & expected_any, f"{q!r}: got={vt_terms} want_any={expected_any}")

        for neg in NEGATIVE_ACRONYM_AND_NON_GAME_CONTROLS:
            vt_terms = [c["term"] for c in vt.translate(neg, root=ROOT, limit=5)["detected_concepts"]]
            hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(neg, idx, max_hits=5)[0]]
            lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, neg, limit=5)]
            self.assertEqual(vt_terms, [], neg)
            self.assertEqual(hk_terms, [], neg)
            self.assertEqual(lt_terms, [], neg)

        swords = so.route_prompt(ROOT, "Enemies are scraping their swords along the stone wall")
        self.assertNotIn("external_or_ai_asset_legal_gate", {t["trigger"] for t in swords["tripwires"]})
        suno = so.route_prompt(ROOT, "Audit Udio and Suno tracks before adding them to our game")
        self.assertIn("policy_analyst", {a["role_id"] for a in suno["assignments"]})
        self.assertIn("external_or_ai_asset_legal_gate", {t["trigger"] for t in suno["tripwires"]})

        self.assertNotIn("core_hits", inspect.signature(vt.translate).parameters)
        self.assertNotIn("core_hits", inspect.signature(rg.build_brief_vocabulary_fields).parameters)

    def test_research_tracker_rejects_invalid_calendar_dates_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fr = Path(td)
            (fr / "studio").mkdir()
            bad = {
                "schema_version": "1.0.0",
                "research_window": {"start_date": "2026-11-20", "end_date": "2026-02-31"},
                "entries": [{
                    "id": "bad-date",
                    "adoption_status": "RESEARCH_ONLY",
                    "published_date": "2026-02-30",
                    "primary_url": "https://example.org/paper",
                }],
            }
            (fr / "studio/research_ledger.json").write_text(json.dumps(bad), encoding="utf-8")
            rep = rt.audit_research_ledger(fr)
            self.assertFalse(rep["valid"])
            self.assertEqual(len(rep["errors"]), 2)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = rt.main(["audit", "--project-root", str(ROOT), "--today", "2026-02-31", "--format", "json"])
            self.assertEqual(rc, 1)
            self.assertIn("Invalid --today ISO date", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
