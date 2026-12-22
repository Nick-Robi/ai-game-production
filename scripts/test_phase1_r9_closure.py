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
    vocab_retrieval as vr,
    vocab_translator as vt,
    wiki_sync,
)

FIXTURES = json.loads((ROOT / "scripts/test_fixtures/phase1_vocab_fixtures.json").read_text(encoding="utf-8"))

D4_LICENSING_POSITIVE: tuple[str, ...] = (
    "Can we sell the game with this font we found online",
    "Is it okay to use a Metallica song in our trailer",
    "Are we allowed to sell copies with a Pokemon-style creature in the box art",
    "Can I monetize the soundtrack I sampled from a Beatles record",
    "Is the Unreal marketplace asset licence okay for a paid Steam release",
    "Could we get sued for putting a knockoff lightsaber on our store page",
    "Is a CC-BY-NC texture pack allowed for a commercial game launch",
    "Can we ship a free typeface we downloaded online in our paid build",
    "Are the third-party soundbank licences valid for console distribution",
    "Is it legal to use a Mario-style mascot in our promotional trailer",
)

D4_LICENSING_NEGATIVE: tuple[str, ...] = (
    "This genre isn't commercially viable on mobile unless we tune retention",
    "Our last game performed poorly commercially on Steam",
    "Write character bio lore about a rogue famous for her trademark double-bladed dagger",
    "Give the boss a trademark finishing move in phase three",
    "The hero's trademark weapon is a carved oak staff in our RPG",
    "She flashes her trademark grin before the boss fight",
    "Can we use normal maps in our mobile game?",
    "Can we use a mesh collider for the player character?",
)

BANNED_FIXTURE_LITERALS: tuple[str, ...] = (
    "colorblind electrician",
    "high school physics",
    "old vhs video",
    "retina laptop",
    "signature pad",
    "react dashboard",
    "canvas chart",
    "phone browser",
    "bakery inventory table",
)


class Phase1Round9ClosureTests(unittest.TestCase):
    def test_d1_browser_react_everyday_product_frames_and_low_conf_fallback(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        prompts: list[str] = FIXTURES["r12_d1_browser_and_everyday_game"]
        frozen_map: dict[str, list[str]] = FIXTURES["staging_route_baselines"]
        for p in prompts:
            self.assertIn(p, frozen_map, f"missing frozen staging baseline for {p!r}")
        live_map = r5._staging_routes(prompts)
        if live_map is not None:
            for p in prompts:
                self.assertEqual(live_map[p], frozen_map[p], f"staging drift on {p!r}")
        staging_map = live_map if live_map is not None else frozen_map

        for p in prompts:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], f"falsely non-game filtered: {p!r}")
            vt_terms = [c["term"] for c in tr["detected_concepts"]]
            self.assertEqual(vt_terms, [e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], p)
            self.assertEqual(vt_terms, [e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], p)
            head_roles = [a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]]
            lost = [r for r in staging_map[p] if r != "game_director" and r not in head_roles]
            self.assertEqual(lost, [], f"lost staging owner on {p!r}: head={head_roles} staging={staging_map[p]}")

        agents = so.load_studio_agents(ROOT)
        low_roles = ["audio_director"]
        low_rat = {"audio_director": ["music"]}
        collapsed_low = rg.apply_non_game_role_fallback(
            low_roles, low_rat, agents,
            prompt_lower="the printer room plays the wrong music",
            is_studio_meta=False,
            translation={"non_game_filtered": True, "non_game_confidence": "low"},
        )
        self.assertFalse(collapsed_low)
        self.assertEqual(low_roles, ["audio_director"])

        high_roles = ["audio_director"]
        high_rat = {"audio_director": ["music"]}
        collapsed_high = rg.apply_non_game_role_fallback(
            high_roles, high_rat, agents,
            prompt_lower="chrome audio cuts out on youtube",
            is_studio_meta=False,
            translation={"non_game_filtered": True, "non_game_confidence": "high"},
        )
        self.assertTrue(collapsed_high)
        self.assertEqual(high_roles, ["game_director"])

    def test_d2_vocab_wide_bm25_generalization_and_cross_domain_precision(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        self.assertIn("retrieval_idf", idx)
        self.assertIn("retrieval_config", idx)
        self.assertTrue(all("ret" in e for e in idx["entries"]))

        by_group: dict[str, list[list]] = FIXTURES["r12_blind_78_bm25_generalization"]
        self.assertEqual(sorted(by_group), [f"G{i:02d}" for i in range(1, 14)])
        prior = {
            p
            for key in (
                "r5_per_group_regression_recall",
                "r6_expanded_plain_english_regression",
                "r8_blind_78_plain_english",
                "r10_blind_78_plain_english",
                "r11_unseen_39_generalization",
            )
            for cases in FIXTURES[key].values()
            for p, _ in cases
        }
        cur = {p for cases in by_group.values() for p, _ in cases}
        self.assertEqual(prior & cur, set())

        non_empty = ok_non_empty = total_hits = 0
        for gcode, cases in sorted(by_group.items()):
            self.assertEqual(len(cases), 6, gcode)
            for p, want in cases:
                tr = vt.translate(p, root=ROOT, limit=5)
                self.assertEqual([c["term"] for c in tr["detected_concepts"] if c["matched"] == "retrieval:bm25"], [], p)
                vt_terms = [c["term"] for c in tr["detected_concepts"]]
                self.assertEqual(vt_terms, [e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], p)
                self.assertEqual(vt_terms, [e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], p)
                if vt_terms:
                    non_empty += 1
                    if set(vt_terms[:3]) & set(want):
                        ok_non_empty += 1
                        total_hits += 1
        self.assertGreaterEqual(total_hits, 55)
        self.assertGreaterEqual(ok_non_empty / max(1, non_empty), 0.95, f"precision {ok_non_empty}/{non_empty} < 95%")

        car_terms = [c["term"] for c in vt.translate("The car flips over on its own when it touches the curb at low speed", root=ROOT, limit=5)["detected_concepts"]]
        self.assertTrue(car_terms, "car curb flip returned empty")
        self.assertNotIn("Doppler Effect", car_terms)
        self.assertNotIn("Spatial / 3D Audio", car_terms)

        bake_terms = [c["term"] for c in vt.translate("After the lighting bake the floor tiles have ugly seams", root=ROOT, limit=5)["detected_concepts"]]
        self.assertTrue(set(bake_terms[:3]) & {"Lightmaps", "Baked GI", "Lightmap UV"}, bake_terms)
        self.assertNotIn("Texture bombing / anti-tiling", bake_terms)

        shad_terms = [c["term"] for c in vt.translate("The tree shadow has a weird stair-step jagged edge", root=ROOT, limit=5)["detected_concepts"]]
        self.assertTrue(set(shad_terms[:3]) & {"Shadow Mapping", "Cascaded Shadow Maps (CSM)", "Percentage-Closer Filtering (PCF)"}, shad_terms)
        self.assertNotIn("Dithering", shad_terms)
        self.assertNotIn("Posterization", shad_terms)

        react_terms = [c["term"] for c in vt.translate("Guards don't react when I sprint right behind them", root=ROOT, limit=5)["detected_concepts"]]
        self.assertIn("Hearing Radius / Spatial Noise Emitter", react_terms[:3])

    def test_d3_verbless_lore_openers_and_d5_consumer_browser_precision(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        lore_prompts: list[str] = FIXTURES["r12_d3_verbless_lore_openers"]
        ng_browser: list[str] = FIXTURES["r12_d5_consumer_browser_nongame"]
        frozen_map: dict[str, list[str]] = FIXTURES["staging_route_baselines"]
        for p in lore_prompts + ng_browser:
            self.assertIn(p, frozen_map, f"missing frozen staging baseline for {p!r}")
        live_map = r5._staging_routes(lore_prompts)
        staging_map = live_map if live_map is not None else frozen_map

        for p in lore_prompts:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], p)
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], p)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], [], p)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], [], p)
            self.assertEqual([a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]], staging_map[p], p)

        for bug_q in (
            "Tooltip text clips off screen on ultrawide",
            "Fix item description tooltip overflow on ultrawide",
            "Tooltip popup text overlaps the inventory border on 16:10 screens",
            "Item description tooltip gets cut off when hovering near the right edge",
        ):
            terms = [c["term"] for c in vt.translate(bug_q, root=ROOT, limit=5)["detected_concepts"]]
            self.assertIn("Tooltips", terms, f"real tooltip bug missed: {bug_q!r} -> {terms}")

        for p in ng_browser:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertTrue(tr["non_game_filtered"], f"consumer browser leaked: {p!r}")
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], p)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], [], p)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], [], p)
            self.assertEqual([a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]], ["game_director"], p)

    def test_d4_broad_commercial_licensing_and_british_licence_reservation(self) -> None:
        for pos_q in D4_LICENSING_POSITIVE:
            self.assertTrue(rg.needs_policy_reserve(pos_q.lower()), pos_q)
            roles = [a["role_id"] for a in so.route_prompt(ROOT, pos_q)["assignments"]]
            self.assertIn("policy_analyst", roles, f"missing policy_analyst on {pos_q!r}: {roles}")

        for neg_q in D4_LICENSING_NEGATIVE:
            self.assertFalse(rg.needs_policy_reserve(neg_q.lower()), neg_q)
            roles = [a["role_id"] for a in so.route_prompt(ROOT, neg_q)["assignments"]]
            self.assertNotIn("policy_analyst", roles, f"false policy_analyst on {neg_q!r}: {roles}")

    def test_n1_clean_data_driven_guards_isolated_bundle_and_hook_latency(self) -> None:
        for rel in ("scripts/vocab_guards.py", "studio/vocabulary/symptom_patterns.json"):
            raw = (ROOT / rel).read_text(encoding="utf-8").lower()
            for banned in BANNED_FIXTURE_LITERALS:
                self.assertNotIn(banned, raw, f"fixture-copied literal {banned!r} remained in {rel}")

        for rel, max_lines, max_len in (
            ("scripts/vocab_guards.py", 350, 120),
            ("scripts/vocab_retrieval.py", 400, 120),
            ("scripts/vocab_matcher.py", 400, 120),
            ("scripts/vocab_translator.py", 400, 200),
            ("scripts/routing_guards.py", 400, 200),
        ):
            lines = (ROOT / rel).read_text(encoding="utf-8").splitlines()
            self.assertLessEqual(len(lines), max_lines, f"{rel} line count {len(lines)} > {max_lines}")
            longest = max(len(ln) for ln in lines)
            self.assertLessEqual(longest, max_len, f"{rel} max line len {longest} > {max_len}")

        self.assertIn("vocab_retrieval", game_catalog.MODULES)
        self.assertEqual(game_guard.VOCAB_RETRIEVAL, "scripts/vocab_retrieval.py")
        self.assertIn("vocab_retrieval.py", wiki_sync.LIBRARY_MODULES)
        self.assertFalse(hasattr(vr, "score_entries"))
        self.assertTrue(callable(vr.rerank_context_hits))
        self.assertTrue(callable(vr.compile_symptom_prefilters))
        self.assertTrue(callable(vg.non_game_confidence))

        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        parity_probes = (
            "The tree shadow has a weird stair-step jagged edge",
            "After the lighting bake the floor tiles have ugly seams",
            "The car flips over on its own when it touches the curb at low speed",
            "Give our horror game subtle moving cinema speckle so dark corridors don't look sterile",
            "Chrome stutters when I scroll through Gmail",
            "Item description: an amulet whose glow fades when its wearer lies.",
            "Chrome users say our falling-blocks puzzle rotates pieces the wrong way",
        )
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            sync_terminology.export_bundle(ROOT, bdir)
            self.assertTrue((bdir / "scripts/vocab_retrieval.py").is_file())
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

        prompt = "Give our horror game subtle moving cinema speckle so dark corridors don't look sterile"
        cpu0 = time.process_time()
        for _ in range(11):
            hits, _ = vocab_hook.match_prompt_fast(prompt, idx)
            self.assertIn("Film Grain", [h["term"] for h in hits])
        self.assertLess((time.process_time() - cpu0) * 1000.0 / 11, 30.0)
        build_ms: list[float] = []
        cpu0 = time.process_time()
        for _ in range(11):
            t0 = time.perf_counter()
            out = vocab_hook.build_hook_output(prompt, root=ROOT)
            build_ms.append((time.perf_counter() - t0) * 1000.0)
            self.assertIn("Film Grain", out["hookSpecificOutput"]["additionalContext"])
        self.assertLess((time.process_time() - cpu0) * 1000.0 / 11, 75.0)
        self.assertLess(sorted(build_ms)[len(build_ms) // 2], 150.0, sorted(build_ms))
        latencies: list[float] = []
        payload = json.dumps({"prompt": prompt})
        for _ in range(9):
            t0 = time.perf_counter()
            proc = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/vocab_hook.py")],
                input=payload, text=True, cwd=str(ROOT), capture_output=True, check=True,
            )
            latencies.append((time.perf_counter() - t0) * 1000.0)
            self.assertIn("Film Grain", proc.stdout)
        latencies.sort()
        # WHY(platform): Windows CreateProcess and Defender scans spike cold Python subprocess spawns under CI load.
        sub_limit = 450.0 if sys.platform == "win32" else 150.0
        self.assertLess(latencies[len(latencies) // 2], sub_limit, latencies)


if __name__ == "__main__":
    unittest.main()
