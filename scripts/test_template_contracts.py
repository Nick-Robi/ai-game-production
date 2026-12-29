import json
import subprocess
import sys
import tempfile
import unittest
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".agents/skills"
sys.path.insert(0, str(ROOT))
from scripts.engine_qa_pipeline import audit_playtest_report
from scripts.test_grading_rubric import _base_report
from scripts.test_modular_character_schemas import _make_modular_fixture, validate_schema

try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None


class TemplateContractTests(unittest.TestCase):
    def check_schema(self, schema, doc, valid):
        errors = validate_schema(doc, schema)
        self.assertEqual(not errors, valid, errors)
        if Draft202012Validator:
            self.assertEqual(Draft202012Validator(schema).is_valid(doc), valid)

    def test_session_and_panel_grading(self):
        path = SKILLS / "qa-lead/resources/playtest_report.schema.json"
        schema = json.loads(path.read_text(encoding="utf-8"))
        shared = dict(schema_version="1.0.0", commit_sha="abc0123", verdict="PASS",
                      genre_context="Action Platformer", reviewer_role_id="qa_lead",
                      open_items=["Hardware input checks pending"])
        session = dict(shared, persona_id="playtester_chaos_breaker", competency_tier="adversarial_exploiter",
                       information_stance="greybox_adversarial", mechanics_audited=["jump"], findings=[])
        panel = dict(shared, panel_id="panel-01", sessions=[session])
        grade = _base_report(
            commit_sha=shared["commit_sha"], raw_score=10.0, gaps_to_10=[], domain="engineering_code",
            artifact_paths=["game/build.exe"], author_role="game_programmer", reviewer_role="qa_lead",
            market_benchmark_parity_proof="All replay frames and input timings match the reference platformer run.",
        )
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "playtest.json"
            for variant in (session, panel):
                for doc, required, valid in (
                    (variant, False, True), (variant, True, False),
                    (dict(variant, grading_report=grade), True, True),
                    (dict(variant, grading_report={}), True, False),
                    (dict(variant, grading_report="pass"), True, False),
                    (dict(variant, extra=True), False, False),
                ):
                    with self.subTest(panel="sessions" in doc, required=required, grade=doc.get("grading_report")):
                        report.write_text(json.dumps(doc), encoding="utf-8")
                        result = audit_playtest_report(report, require_grading=required)
                        self.assertEqual(result["valid"], valid, result["errors"])
                        self.check_schema(schema, doc, valid or doc is variant)

    def test_texture_layout_requires_exactly_one_binding(self):
        path = SKILLS / "character-artist/resources/modular_character.schema.json"
        schema = json.loads(path.read_text(encoding="utf-8"))
        types = ("stylized_anime_vrm", "realistic_mhr")
        keys = ("atlas_quadrant", "texture_array_slice")
        bindings = [_make_modular_fixture(t)["texture_layout"][k] for t, k in zip(types, keys)]
        for archetype, atlas, array in product(types, (True, False), (True, False)):
            with self.subTest(archetype=archetype, atlas=atlas, array=array):
                doc = _make_modular_fixture(archetype)
                layout = doc["texture_layout"]
                for key, value, active in zip(keys, bindings, (atlas, array)):
                    layout.pop(key, None)
                    if active:
                        layout[key] = value
                self.check_schema(schema, doc, atlas != array)

    def test_lookup_uses_the_index_layout(self):
        script = SKILLS / "mm-terminology/scripts/lookup_term.py"
        studio = ".agents/skills/mm-terminology/references"
        bundle = "mm-terminology/references"
        with tempfile.TemporaryDirectory() as tmp:
            for prefix in (studio, bundle):
                root = Path(tmp) / ("studio" if prefix == studio else "bundle")
                refs = root / prefix
                refs.mkdir(parents=True)
                (refs / "pack.md").touch()
                index = refs / "vocab_index.json"
                paths = [f"{studio}/pack.md", f"{studio}/missing.md", ""]
                index.write_text(json.dumps({"entries": [{"reference_pack": p} for p in paths]}), encoding="utf-8")
                with self.subTest(layout=prefix):
                    result = subprocess.run(
                        [sys.executable, "-IB", str(script), "--index", str(index), "--format", "json"],
                        cwd=root, check=True, capture_output=True, encoding="utf-8",
                    )
                    packs = [e["reference_pack"] for e in json.loads(result.stdout)["entries"]]
                    self.assertEqual(packs, [f"{prefix}/pack.md", *paths[1:]])
                    self.assertTrue((root / packs[0]).is_file())
