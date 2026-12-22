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
    game_catalog,
    game_guard,
    routing_guards as rg,
    studio_orchestrator as so,
    sync_terminology,
    test_phase1_r5_closure as r5,
    vocab_guards as vg,
    vocab_hook,
    vocab_matcher as vm,
    vocab_translator as vt,
    wiki_sync,
)

FIXTURES = json.loads((ROOT / "scripts/test_fixtures/phase1_vocab_fixtures.json").read_text(encoding="utf-8"))


class Phase1Round8ClosureTests(unittest.TestCase):
    def test_d1_web_platform_and_everyday_map_stage_zero_displacement_and_fallback_defense(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        web_map_prompts: list[str] = FIXTURES["r10_web_and_everyday_map_stage"]
        ng_prompts: list[str] = FIXTURES["r10_nongame_clean_30"]
        frozen_map: dict[str, list[str]] = FIXTURES["staging_route_baselines"]
        all_prompts = list(dict.fromkeys(web_map_prompts + ng_prompts))
        for p in all_prompts:
            self.assertIn(p, frozen_map, f"missing frozen staging baseline for {p!r}")

        live_map = r5._staging_routes(all_prompts)
        if live_map is not None:
            for p in all_prompts:
                self.assertEqual(live_map[p], frozen_map[p], f"staging baseline drift on {p!r}")
        staging_map = live_map if live_map is not None else frozen_map

        for p in web_map_prompts:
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
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], p)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], [], p)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], [], p)

        agents = so.load_studio_agents(ROOT)
        roles = ["level_designer", "ui_designer"]
        rationale = {"level_designer": ["map"], "ui_designer": ["react"]}
        collapsed = rg.apply_non_game_role_fallback(
            roles, rationale, agents,
            prompt_lower="our react-based web version drops to 20 frames per second on the city map",
            is_studio_meta=False, translation={"non_game_filtered": True},
        )
        self.assertFalse(collapsed)
        self.assertEqual(roles, ["level_designer", "ui_designer"])

        ng_roles = ["audio_director", "narrative_designer"]
        ng_rat = {"audio_director": ["music"], "narrative_designer": ["dialogue"]}
        collapsed_ng = rg.apply_non_game_role_fallback(
            ng_roles, ng_rat, agents,
            prompt_lower="the music on netflix is way too loud over the dialogue",
            is_studio_meta=False, translation={"non_game_filtered": True},
        )
        self.assertTrue(collapsed_ng)
        self.assertEqual(ng_roles, ["game_director"])

    def test_d2_fresh_78_blind_recall_all_13_groups_and_precision_guards(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        by_group: dict[str, list[list]] = FIXTURES["r10_blind_78_plain_english"]
        self.assertEqual(sorted(by_group), [f"G{i:02d}" for i in range(1, 14)])
        prior = {
            p
            for key in ("r5_per_group_regression_recall", "r6_expanded_plain_english_regression", "r8_blind_78_plain_english")
            for cases in FIXTURES[key].values()
            for p, _ in cases
        }
        cur = {p for cases in by_group.values() for p, _ in cases}
        self.assertEqual(prior & cur, set())

        for gcode, cases in sorted(by_group.items()):
            self.assertEqual(len(cases), 6, gcode)
            hits = 0
            misses: list[str] = []
            for p, want_list in cases:
                vt_terms = [c["term"] for c in vt.translate(p, root=ROOT, limit=5)["detected_concepts"]]
                self.assertEqual(vt_terms, [e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], p)
                self.assertEqual(vt_terms, [e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], p)
                if set(vt_terms[:3]) & set(want_list):
                    hits += 1
                else:
                    misses.append(f"{p!r} -> top3={vt_terms[:3]} want={want_list}")
            self.assertEqual(misses, [], f"{gcode} ({hits}/6):\n" + "\n".join(misses))

        self.assertNotIn("right", vm._word_lemmas("rights"))
        dist_terms = [c["term"] for c in vt.translate("Explosions on the far side of the map sound just as loud as ones right next to me", root=ROOT, limit=5)["detected_concepts"]]
        self.assertIn("Distance Attenuation", dist_terms[:3])
        self.assertNotIn("Full-Chain Transitive Licensing Audit", dist_terms)

        save_terms = [c["term"] for c in vt.translate("Crashing while saving wipes out the player's entire save file", root=ROOT, limit=5)["detected_concepts"]]
        self.assertNotIn("Flocking (Boids: Separation, Alignment, Cohesion)", save_terms)

        tunnel_terms = [c["term"] for c in vt.translate("Walking into a huge stone tunnel sounds identical to standing outside", root=ROOT, limit=5)["detected_concepts"]]
        self.assertIn("Reverb Zones", tunnel_terms[:3])
        self.assertNotIn("Auto-Exposure (Eye Adaptation)", tunnel_terms)

        rim_terms = [c["term"] for c in vt.translate("A soft bright edge highlight on the character would help them stand out from dark backgrounds", root=ROOT, limit=5)["detected_concepts"]]
        self.assertIn("Rim Lighting", rim_terms[:3])
        self.assertNotIn("Depth of Field (DoF)", rim_terms)

        hear_terms = [c["term"] for c in vt.translate("Guards completely ignore loud footsteps and gunshots right behind them", root=ROOT, limit=5)["detected_concepts"]]
        self.assertIn("Hearing Radius / Spatial Noise Emitter", hear_terms[:3])

    def test_d3_item_descriptions_and_bare_sensory_prose_zero_displacement(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        probes: list[str] = FIXTURES["r10_story_desc_and_bare_prose"]
        frozen_map: dict[str, list[str]] = FIXTURES["staging_route_baselines"]
        for p in probes:
            self.assertIn(p, frozen_map, f"missing frozen staging baseline for {p!r}")
        live_map = r5._staging_routes(probes)
        if live_map is not None:
            for p in probes:
                self.assertEqual(live_map[p], frozen_map[p], f"staging baseline drift on {p!r}")
        staging_map = live_map if live_map is not None else frozen_map

        for p in probes:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], p)
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], p)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], [], p)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], [], p)
            self.assertEqual([a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]], staging_map[p], p)

        tech_desc = vt.translate("Fix item description tooltip overflow on ultrawide", root=ROOT, limit=5)
        self.assertTrue(tech_desc["detected_concepts"])
        tech_cave = vt.translate("Her footsteps sounded dry with no echo in the cave", root=ROOT, limit=5)
        self.assertIn("Reverb Zones", [c["term"] for c in tech_cave["detected_concepts"]])

    def test_n1_class_level_rules_unpacked_modules_and_isolated_bundle_parity(self) -> None:
        raw_sp = (ROOT / "studio/vocabulary/symptom_patterns.json").read_text(encoding="utf-8")
        for literal_patch in (
            r"\\bhud\\s+housing\\b",
            r"\\baa\\s+batteries\\b",
            '"beach map"',
            '"hospital level"',
            '"kitchen level"',
            '"warehouse level"',
            '"factory builder"',
            '"reef map"',
            '"heist stage"',
            '"library level"',
        ):
            self.assertNotIn(literal_patch, raw_sp, f"literal Round 6 patch remained: {literal_patch}")

        self.assertLessEqual(len((ROOT / "scripts/vocab_guards.py").read_text(encoding="utf-8").splitlines()), 355)
        self.assertLessEqual(len((ROOT / "scripts/vocab_matcher.py").read_text(encoding="utf-8").splitlines()), 400)
        self.assertLessEqual(len((ROOT / "scripts/routing_guards.py").read_text(encoding="utf-8").splitlines()), 400)
        self.assertIn("vocab_guards", game_catalog.MODULES)
        self.assertEqual(game_guard.VOCAB_GUARDS, "scripts/vocab_guards.py")
        self.assertIn("vocab_guards.py", wiki_sync.LIBRARY_MODULES)
        self.assertTrue(vg.has_game_container_or_web_signal("the browser build stutters on the castle map", {"browser", "build", "stutters", "castle", "map"}))

        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        parity_probes = (
            "The browser build stutters on the castle map",
            "The golf course map draws trees behind the hills even though you can't see them",
            "The wedding chapel map has light leaking through the pews",
            "Write an item description for a blade that glows when enemies are near",
            "Her voice echoed across the canyon, and the echo answered with a different name.",
            "Our Git repo ballooned to 120 GB because giant 3D art binaries are checked in directly",
            "Character run speed and jump height change depending on your FPS",
        )
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            sync_terminology.export_bundle(ROOT, bdir)
            self.assertTrue((bdir / "scripts/vocab_guards.py").is_file())
            self.assertEqual(list(bdir.rglob("__pycache__")) + list(bdir.rglob("*.pyc")), [])
            for q in parity_probes:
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
        for _ in range(15):
            t0 = time.perf_counter()
            vocab_hook.build_hook_output("The golf course map draws trees behind the hills even though you can't see them", root=ROOT)
            latencies.append((time.perf_counter() - t0) * 1000.0)
        latencies.sort()
        self.assertLess(latencies[int(len(latencies) * 0.95)], 150.0, latencies)


if __name__ == "__main__":
    unittest.main()
