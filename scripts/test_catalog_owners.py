import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import routing_guards as rg, skill_routing as sr, studio_orchestrator as so
from scripts import vocab_guards as vg, vocab_translator as vt

ROOT = Path(__file__).resolve().parents[1]


class CatalogOwners(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agents = so.load_studio_agents(ROOT)
        cls.index = sr.load_skill_index(ROOT, cls.agents, so.load_toolkit_catalog(ROOT))
        cls.enterClassContext(patch.object(sr, "load_skill_index", return_value=cls.index))

    def resolve(self, query, **kwargs):
        return sr.resolve_skill_owners(ROOT, self.agents, so.schedule_wave, query=query, **kwargs)

    def test_every_canonical_owner(self):
        rows = json.loads((ROOT / "studio/vocabulary/vocab_index.json").read_text(encoding="utf-8"))["entries"]
        self.assertGreaterEqual(len(rows), 868)
        self.assertEqual(len(rows), vt.build_vocab_index(ROOT)["counts"]["total_unified"])
        self.assertEqual(len({vg.normalize(row["term"]) for row in rows}), len(rows))
        wrong_owners, wrong_skills = [], []
        for row in rows:
            term, owner = row["term"], row["roles"][0]
            result = self.resolve(term)
            if result["owning_roles"] != [owner]:
                wrong_owners.append((term, owner, result["owning_roles"]))
            skills = [(m["skill"], m["source"], m["match_reason"]) for m in result["matched_skills"]]
            if skills != [(owner.replace("_", "-"), "local_skill", "production_vocabulary")]:
                wrong_skills.append((term, skills))
        self.assertEqual(len(wrong_owners), 0, wrong_owners[:3])
        self.assertEqual(len(wrong_skills), 0, wrong_skills[:3])

    def test_normalization_and_production_signals(self):
        for query, owner in (
            ("  BaKeD--gi! ", "environment_artist"),
            ("input tape replay", "engine_harness_engineer"),
            ("Our gameplay test passes even when I remove the jump mechanic", "autonomous_qa_engineer"),
        ):
            with self.subTest(query=query):
                self.assertEqual(self.resolve(query)["owning_roles"], [owner])

    def test_other_groups_require_the_whole_name(self):
        for query in (
            "GI", "Omni light", "What is Baked GI?", "Can we tune Baked GI in the game?",
            "My fast bullets pass through thin walls", "Shadows indoors look pitch black and dead",
        ):
            with self.subTest(query=query):
                translation = vt.translate(query, root=ROOT)
                self.assertTrue(translation["detected_concepts"])
                self.assertEqual(rg.precise_production_skill(translation, self.index), "")

    def test_filter_and_explicit_skills_take_priority(self):
        translation = vt.translate("Baked GI", root=ROOT)
        self.assertEqual(rg.precise_production_skill({**translation, "non_game_filtered": True}, self.index), "")
        self.assertEqual(self.resolve("Baked GI", skills=["qa-lead"])["owning_roles"], ["qa_lead"])
        self.assertFalse(self.resolve("Baked GI", skills=["scenario-audio"])["dispatch_plans"])


if __name__ == "__main__":
    unittest.main()
