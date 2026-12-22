from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / ".agents/skills/mm-terminology/scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / ".agents/skills/mm-terminology/scripts"))

import lookup_term
from scripts import (
    routing_guards as rg,
    studio_orchestrator as so,
    sync_terminology,
    test_phase1_r5_closure as r5,
    vocab_hook,
    vocab_matcher as vm,
    vocab_translator as vt,
)

FIXTURES = json.loads((ROOT / "scripts/test_fixtures/phase1_vocab_fixtures.json").read_text(encoding="utf-8"))

OVERRIDE_IMMUNE_NONGAME: tuple[str, ...] = (
    "Federal HUD housing voucher application deadline",
    "Pick up AA batteries and paper towels on the way home",
    "Write a SQL query for my bakery inventory table",
    "Fix my checkout flow on the e-commerce website",
)

POLICY_RESERVE_CASES: tuple[str, ...] = (
    "Our trademark for the game name, is it safe to use commercially?",
    "trademark check for our game title",
    "Can we use this music commercially?",
    "Is this font copyright free for commercial release?",
    "Check copyright on these third-party sprites",
)

TRADEMARK_IDIOM_CONTROLS: tuple[str, ...] = (
    "Give the boss a trademark finishing move in phase three",
    "The hero's trademark weapon is a carved oak staff in our RPG",
    "She flashes her trademark grin before the boss fight",
)


class Phase1Round6AuditClosureTests(unittest.TestCase):
    def test_d1_everyday_noun_gamedev_not_filtered_and_preserves_staging_owners(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        gd_prompts: list[str] = FIXTURES["r8_everyday_gamedev_no_strict_override"]
        ng_prompts: list[str] = FIXTURES["r8_nongame_zero_fp"]
        story_prompts: list[str] = FIXTURES["r8_story_no_displacement"]
        all_prompts = list(dict.fromkeys(gd_prompts + ng_prompts + story_prompts))
        frozen_map: dict[str, list[str]] = FIXTURES["staging_route_baselines"]
        for p in all_prompts:
            self.assertIn(p, frozen_map, f"missing frozen staging baseline for {p!r}")

        live_map = r5._staging_routes(all_prompts)
        if live_map is not None:
            for p in all_prompts:
                self.assertEqual(live_map[p], frozen_map[p], f"staging baseline drift on {p!r}")
        staging_map = live_map if live_map is not None else frozen_map

        for p in gd_prompts:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], f"real game-dev prompt falsely non-game filtered: {p!r}")
            vt_terms = [c["term"] for c in tr["detected_concepts"]]
            hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]]
            lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)]
            self.assertEqual(vt_terms, hk_terms, p)
            self.assertEqual(vt_terms, lt_terms, p)
            head_roles = [a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]]
            if staging_map[p] != ["game_director"]:
                self.assertNotEqual(head_roles, ["game_director"], f"lost staging owner on {p!r}: staging={staging_map[p]}")

        for p in ng_prompts:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], p)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], [], p)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], [], p)
            head_roles = [a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]]
            if p in OVERRIDE_IMMUNE_NONGAME:
                self.assertTrue(tr["non_game_filtered"], p)
                self.assertEqual(head_roles, ["game_director"], p)
            elif head_roles != staging_map[p]:
                self.assertTrue(tr["non_game_filtered"] and head_roles == ["game_director"], f"{p!r}: head={head_roles} staging={staging_map[p]}")

        for p in story_prompts:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], p)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], [], p)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], [], p)
            self.assertEqual([a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]], staging_map[p], p)

    def test_d2_blind_78_plain_english_top3_recall_and_all_context_rules_disjoint(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        irreg = idx["irregular_lemmas"]
        for rule in idx["context_rules"]:
            grps = rule.get("any_of_groups") or []
            for i in range(len(grps)):
                li = vm._expand_lemmas(grps[i], irreg)
                for j in range(i + 1, len(grps)):
                    lj = vm._expand_lemmas(grps[j], irreg)
                    self.assertEqual(li & lj, set(), f"overlapping groups {i}&{j} in {rule['id']}: {sorted(li & lj)}")

        by_group: dict[str, list[list]] = FIXTURES["r8_blind_78_plain_english"]
        self.assertEqual(sorted(by_group), [f"G{i:02d}" for i in range(1, 14)])
        r5_prompts = {p for cases in FIXTURES["r5_per_group_regression_recall"].values() for p, _ in cases}
        r6_prompts = {p for cases in FIXTURES["r6_expanded_plain_english_regression"].values() for p, _ in cases}
        r8_prompts = {p for cases in by_group.values() for p, _ in cases}
        self.assertEqual(r8_prompts & (r5_prompts | r6_prompts), set())

        for gcode, cases in sorted(by_group.items()):
            self.assertEqual(len(cases), 6, gcode)
            misses: list[str] = []
            for prompt, want_list in cases:
                vt_terms = [c["term"] for c in vt.translate(prompt, root=ROOT, limit=5)["detected_concepts"]]
                hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(prompt, idx, max_hits=5)[0]]
                lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, prompt, limit=5)]
                self.assertEqual(vt_terms, hk_terms, prompt)
                self.assertEqual(vt_terms, lt_terms, prompt)
                if not (set(vt_terms[:3]) & set(want_list)):
                    misses.append(f"{prompt!r} -> top3={vt_terms[:3]} want={want_list}")
            self.assertEqual(misses, [], f"{gcode} top-3 misses:\n" + "\n".join(misses))

        smoke_terms = [c["term"] for c in vt.translate("See-through smoke layering slowing frames down", root=ROOT, limit=5)["detected_concepts"]]
        self.assertTrue(smoke_terms and smoke_terms[0] == "Overdraw", smoke_terms)

    def test_d3_band_mixer_no_banding_stem_and_n1_policy_reserve_triggers(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        self.assertNotIn("band", vm._word_lemmas("banding"))
        self.assertNotIn("band", vm._word_lemmas("bands"))
        self.assertIsNone(vm._verb_stem("banding"))
        self.assertNotIn("mixer", set(idx["game_context_tokens"]))

        band_q = "Our band's mixer hums when the lights are on"
        self.assertEqual([c["term"] for c in vt.translate(band_q, root=ROOT, limit=5)["detected_concepts"]], [])
        self.assertEqual([a["role_id"] for a in so.route_prompt(ROOT, band_q)["assignments"]], ["game_director"])

        banding_q = "The sunset sky gradient has ugly stepped banding"
        self.assertIn("Dithering", [c["term"] for c in vt.translate(banding_q, root=ROOT, limit=5)["detected_concepts"]])

        for legal_q in POLICY_RESERVE_CASES:
            self.assertTrue(rg.needs_policy_reserve(legal_q.lower()), legal_q)
            roles = [a["role_id"] for a in so.route_prompt(ROOT, legal_q)["assignments"]]
            self.assertIn("policy_analyst", roles, f"{legal_q!r}: roles={roles}")

        for idiom_q in TRADEMARK_IDIOM_CONTROLS:
            self.assertFalse(rg.needs_policy_reserve(idiom_q.lower()), idiom_q)
            roles = [a["role_id"] for a in so.route_prompt(ROOT, idiom_q)["assignments"]]
            self.assertNotIn("policy_analyst", roles, f"{idiom_q!r}: roles={roles}")

    def test_five_entrypoint_ordered_parity_isolated_bundle_and_hook_latency(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        probes = (
            "Bright lights have a huge fuzzy glow",
            "Shadows look jagged and stair-steppy",
            "Bullets pass straight through thin walls sometimes",
            "Memory keeps going up the longer I play until it crashes",
            "I shot him clearly but the hit didn't count",
            "Crashes in the wild and we have no idea why",
            "See-through smoke layering slowing frames down",
            "The fps drops hard on the beach map when the waves come in",
            "The conveyor belts in our factory builder don't sync between clients",
            "Our band's mixer hums when the lights are on",
        )
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            sync_terminology.export_bundle(ROOT, bdir)
            self.assertEqual(list(bdir.rglob("__pycache__")) + list(bdir.rglob("*.pyc")), [])
            for q in probes:
                vt_terms = [c["term"] for c in vt.translate(q, root=ROOT, limit=5)["detected_concepts"]]
                hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(q, idx, max_hits=5)[0]]
                lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, q, limit=5)]
                so_terms = [c["term"] for c in so.route_prompt(ROOT, q)["vocabulary_translation"]["detected_concepts"][:5]]
                proc = subprocess.run(
                    [sys.executable, "-B", "-I", str(bdir / "mm-terminology/scripts/lookup_term.py"), "--symptom", q, "--limit", "5", "--format", "json"],
                    cwd=str(bdir), env=env, capture_output=True, check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
                b_terms = [e["term"] for e in json.loads(proc.stdout.decode("utf-8"))["entries"]]
                self.assertEqual(vt_terms, hk_terms, q)
                self.assertEqual(vt_terms, lt_terms, q)
                self.assertEqual(vt_terms, so_terms, q)
                self.assertEqual(vt_terms, b_terms, q)
            self.assertEqual(list(bdir.rglob("*.pyc")), [])

        latencies: list[float] = []
        for _ in range(11):
            t0 = time.perf_counter()
            vocab_hook.build_hook_output("Bullets pass straight through thin walls sometimes", root=ROOT)
            latencies.append((time.perf_counter() - t0) * 1000.0)
        latencies.sort()
        self.assertLess(latencies[len(latencies) // 2], 150.0, latencies)


if __name__ == "__main__":
    unittest.main()
