from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / ".agents/skills/mm-terminology/scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / ".agents/skills/mm-terminology/scripts"))

import lookup_term
from scripts import (
    studio_orchestrator as so,
    test_phase1_r5_closure as r5,
    vocab_hook,
    vocab_matcher as vm,
    vocab_translator as vt,
)

FIXTURES = json.loads((ROOT / "scripts/test_fixtures/phase1_vocab_fixtures.json").read_text(encoding="utf-8"))


class Phase1Round8AdversarialTests(unittest.TestCase):
    def test_d1_adversarial_web_runtime_props_and_clean_nongame_boundaries(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        game_prompts: list[str] = FIXTURES["r11_adversarial_d1_game"]
        ng_prompts: list[str] = FIXTURES["r11_adversarial_d1_nongame"]
        frozen_map: dict[str, list[str]] = FIXTURES["staging_route_baselines"]
        all_prompts = list(dict.fromkeys(game_prompts + ng_prompts))
        for p in all_prompts:
            self.assertIn(p, frozen_map, f"missing frozen staging baseline for {p!r}")

        live_map = r5._staging_routes(all_prompts)
        if live_map is not None:
            for p in all_prompts:
                self.assertEqual(live_map[p], frozen_map[p], f"staging drift on {p!r}")
        staging_map = live_map if live_map is not None else frozen_map

        for p in game_prompts:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], f"falsely non-game filtered: {p!r}")
            vt_terms = [c["term"] for c in tr["detected_concepts"]]
            self.assertEqual(vt_terms, [e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], p)
            self.assertEqual(vt_terms, [e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], p)
            head_roles = [a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]]
            lost = [r for r in staging_map[p] if r != "game_director" and r not in head_roles]
            self.assertEqual(lost, [], f"lost staging owner on {p!r}: head={head_roles} staging={staging_map[p]}")

        for p in ng_prompts:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertTrue(tr["non_game_filtered"], f"non-game prompt bypassed filter: {p!r}")
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], p)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], [], p)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], [], p)
            self.assertEqual([a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]], ["game_director"], p)

    def test_d2_precision_disambiguation_and_unseen_39_generalization(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        irreg = idx["irregular_lemmas"]
        for rule in idx["context_rules"]:
            grps = rule.get("any_of_groups") or []
            for i in range(len(grps)):
                li = vm._expand_lemmas(grps[i], irreg)
                for j in range(i + 1, len(grps)):
                    lj = vm._expand_lemmas(grps[j], irreg)
                    self.assertEqual(li & lj, set(), f"overlapping groups in {rule['id']}: {sorted(li & lj)}")

        precision_checks = (
            ("My grandmother character model has broken shoulder skinning weights", "Skinning / Weight Painting", "Safe Weight Format Enforcement (.safetensors/GGUF Only)"),
            ("Distant tiled bricks turn blurry and swampy when viewed from a low angle", "Anisotropic Filtering", "Motion Blur (Per-Object & Camera)"),
            ("High-speed arrows zip right through thin wooden shields without registering a hit", "Swept Collision / Continuous Collision Detection (CCD)", "Lag Compensation (Hitbox Rewind)"),
            ("Shadows suddenly vanish once you walk twenty meters away from the trees", "Cascaded Shadow Maps (CSM)", "Level of Detail (LOD)"),
            ("The monster always uses the exact same boring attack pattern instead of adapting to my health", "Utility AI", "Token / Slot System (Attack Tokens so enemies don't attack simultaneously)"),
            ("Loud battle music covers up character dialogue lines whenever someone talks", "Sidechain Compression / Ducking", "UV Seams"),
            ("Dark shadow stripes ripple across the smooth plaster wall", "Shadow Acne", "Dithering"),
        )
        for p, must_have, must_not in precision_checks:
            terms = [c["term"] for c in vt.translate(p, root=ROOT, limit=5)["detected_concepts"]]
            self.assertIn(must_have, terms[:3], f"{p!r} -> {terms}")
            self.assertNotIn(must_not, terms[:3], f"{p!r} -> {terms}")

        unseen: dict[str, list[list]] = FIXTURES["r11_unseen_39_generalization"]
        self.assertEqual(sorted(unseen), [f"G{i:02d}" for i in range(1, 14)])
        for gcode, cases in sorted(unseen.items()):
            self.assertEqual(len(cases), 3, gcode)
            for p, want in cases:
                vt_terms = [c["term"] for c in vt.translate(p, root=ROOT, limit=5)["detected_concepts"]]
                self.assertEqual(vt_terms, [e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], p)
                self.assertEqual(vt_terms, [e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], p)
                self.assertTrue(set(vt_terms[:3]) & set(want), f"{gcode}: {p!r} -> {vt_terms[:3]} want={want}")

    def test_d3_present_and_past_bare_prose_vs_real_past_tense_bugs(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        prose: list[str] = FIXTURES["r11_adversarial_d3_prose"]
        frozen_map: dict[str, list[str]] = FIXTURES["staging_route_baselines"]
        for p in prose:
            self.assertIn(p, frozen_map, f"missing frozen staging baseline for {p!r}")
        live_map = r5._staging_routes(prose)
        if live_map is not None:
            for p in prose:
                self.assertEqual(live_map[p], frozen_map[p], f"staging drift on {p!r}")
        staging_map = live_map if live_map is not None else frozen_map

        for p in prose:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], p)
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], p)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], [], p)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], [], p)
            self.assertEqual([a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]], staging_map[p], p)

        real_bugs = (
            ("Her voice echoed forever after leaving the cavern", "Reverb Zones"),
            ("Bright lights bled through the solid cellar ceiling", "Global Illumination (GI)"),
            ("The camera snapped inside the wall when I entered the doorway", "Camera Collision / Spring Arm"),
            ("He ran straight through the locked iron door", "Collision Layers & Masks"),
            ("Fast arrows flew right through the wooden wall without hitting it", "Swept Collision / Continuous Collision Detection (CCD)"),
        )
        for p, must_have in real_bugs:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], p)
            terms = [c["term"] for c in tr["detected_concepts"]]
            self.assertIn(must_have, terms[:3], f"real bug blocked or missed: {p!r} -> {terms}")

        self.assertLessEqual(len((ROOT / "scripts/vocab_guards.py").read_text(encoding="utf-8").splitlines()), 350)
        self.assertLessEqual(len((ROOT / "scripts/vocab_matcher.py").read_text(encoding="utf-8").splitlines()), 400)
        self.assertLessEqual(len((ROOT / "scripts/routing_guards.py").read_text(encoding="utf-8").splitlines()), 400)


if __name__ == "__main__":
    unittest.main()
