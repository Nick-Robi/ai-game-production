from __future__ import annotations

import json
import os
import shutil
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
    test_phase1_r10_adversarial as r10a,
    test_phase1_r10_closure as r10c,
    test_phase1_r8_closure as r8c,
    test_phase1_r9_closure as r9c,
    vocab_guards as vg,
    vocab_hook,
    vocab_matcher as vm,
    vocab_retrieval as vr,
    vocab_translator as vt,
)

R10_BM25_HALLUCINATION_TRAPS: tuple[tuple[str, set[str]], ...] = (
    ("The breakable cracked wall shatters too late after a heavy swing", {"Perlin Noise", "Simplex Noise"}),
    ("Loading tip text overlaps the decorative corner frame on 4:3 screens", {"Health/Resource Bar Fill-Ratio Oracle"}),
    ("Browser cursor lags behind mouse movement on the companion web portal", {"Lag Compensation (Hitbox Rewind)"}),
    ("Button remapping menu resets custom keys after restarting the client", {"I-Frames (Invincibility Frames)"}),
    ("The sled falls straight through thin ice across the frozen harbor", {"Foot Skating / Sliding Threshold (<= 1 cm)"}),
    ("Sliding the wax stamp prop across the parchment desk feels awkward", {"Foot Skating / Sliding Threshold (<= 1 cm)"}),
    ("A flickering shadow dances across the tavern signpost at dusk", {"Jump Buffering"}),
    ("Display the commit hash and build ID in the corner of beta screenshots", {"Dual-Run Nondeterminism Flake Separation"}),
    ("The CCTV security camera monitor in our stealth game flickers", {"Fixed-Angle", "Scanlines", "Camera Damping / Smooth Follow"}),
    ("Our hero's eyebrows clip when the breakable cracked wall shatters", {"Perlin Noise", "Foot Skating / Sliding Threshold (<= 1 cm)"}),
    ("The campfire embers disappear too abruptly against the night sky", {"Sky Atmosphere / Rayleigh & Mie Scattering", "Dynamic GI", "HDRI Skybox"}),
    ("The castle drawbridge chains rattle out of sync with the winch", {"Desync"}),
    ("The submarine sonar ping feels too quiet inside the flooded hull", {"Ping / RTT (Round-Trip Time)"}),
    ("Dwarves tunneling underground in our cave mining game have weird dirt clipping", {"Tunneling"}),
    ("The moles tunneling beneath the garden have buggy collider placement", {"Tunneling"}),
)

FICTIONAL_AND_INTERNAL_LICENSING_NEGS: tuple[str, ...] = (
    "Can we use the Ember Spire theme in act three?",
    "Can we use the Glimmerfall logo we designed on the loading screen",
    "Can we put the Ironhold crest on shields in chapter four?",
    "Can we use the Valoria anthem on our title screen?",
    "Can we reuse the Moonveil Castle soundtrack we composed in-house?",
    "Can we sample a synth riff we recorded in-house?",
    "Can we sample our own drum loop for the main menu?",
    "Can we sample our studio's synth riff for the lobby?",
    "Can we sample a drum loop from our own soundbank?",
    "Can we use our artist's concept art on the title screen?",
    "Can we use our composer's boss theme in the trailer?",
    "Can we use our in-house composer's theme in the sequel?",
    "Can we use our character artist's model on the store page?",
    "Can we use the Ice Queen track we composed for act three?",
    "Can we use pixel-style tiles in our 2D RPG?",
    "Can we use anime-style character portraits in our tactics game?",
    "Can we use retro-style SFX for our arcade mode?",
    "Can we use chibi-style avatars in our cozy sim?",
    "Can we put our own studio emblem on the tavern banners?",
    "Can we reuse the Shadowblade boss theme in act four?",
    "Can we keep the Sunspire font we drew for chapter headings?",
)

EXPLICIT_THIRD_PARTY_PROVENANCE_POS: tuple[str, ...] = (
    "can we use a free-font from a font site in our paid game?",
    "can we use a free font in our commercial release?",
    "can we use a sound from a stock site in our trailer?",
    "can we use a sound effect we modified from a stock pack?",
    "can we use a font we found online in our commercial game?",
    "can we use a riff we sampled from an old rock track?",
    "can we sample a guitar riff from a classic rock song?",
    "can we sample a jazz riff from an indie album for our own title screen?",
    "can we sample a jazz riff from a vinyl record for the boss theme we composed?",
    "can we cover a pop song for our own credits?",
    "can we use a singer's voice in the cutscene we made?",
    "can we use an artist's painting on the wall we built?",
    "can we use our favorite band's song in our launch trailer?",
    "can we use freesound clips in our commercial steam release?",
    "can we use mixamo animations in our commercial game?",
    "can we use textures from google images in our game?",
    "can we ship a lora trained on anime stills?",
    "can we put a real-world brand logo on billboards in our racing game?",
    "can we use photos of a real stadium in our sports game?",
    "is this asset store licence valid for a paid console release?",
    "can we ship a cc-by-nc texture inside the castle we designed?",
    "can we use a gpl physics library in our closed-source build?",
    "can we name our title without trademark trouble or copyright issues?",
)

STORY_FRAME_EVERYDAY_PROMPTS: tuple[str, ...] = (
    "The hotel lobby in our ghost story flickers when the elevator opens",
    "The hotel lobby in our story flickers when the elevator opens",
    "The laundromat in the detective story has a washing machine you can walk through",
    "The bakery in our cozy story has flickering ceiling lights",
    "The cafe in our noir narrative has dark shadows in the corner",
    "The hotel lobby in this gothic story drops frames near the elevator",
    "The kitchen in my pirate story clips through the floor",
)

REAL_WORLD_STORY_AND_SMART_HOME_TRAPS: tuple[str, ...] = (
    "The doorbell camera audio crackles when someone speaks",
    "My doorbell camera audio crackled during the whole episode",
    "Our video doorbell speaker distorts at night when guests talk",
    "The baby monitor audio cuts out upstairs whenever the Wi-Fi dips",
    "My baby monitor audio crackled throughout the episode",
    "Our smart speaker crackles when reading weather alerts",
    "Our smart TV flickers when switching HDMI inputs",
    "The porch camera feed lags on my phone",
    "The podcast episode audio crackles in headphones",
    "My podcast player buffers on Wi-Fi during the latest episode",
    "My media player audio is out of sync with the video",
    "My music player app crashes on Bluetooth headphones",
    "My record player crackles when spinning old vinyl",
    "The Spotify episode audio crackles in my headphones",
    "Our church mission trip video stutters in Chrome",
    "Our Kickstarter campaign video stutters in Chrome",
    "My Substack story header image looks blurry",
    "The HOA chapter meeting audio cuts out",
    "The first story of my house has flickering ceiling lights",
    "My Kindle novel text looks blurry at small font sizes",
    "My Audible audiobook chapter skips on Bluetooth headphones",
    "The documentary episode looks washed out on my television",
    "Our marketing campaign landing page lags in Chrome",
    "My Instagram story video looks blurry after uploading",
    "The Netflix episode buffers whenever Wi-Fi drops",
    "The news story webpage freezes on Safari",
)


class Phase1Round11HighPrecisionTests(unittest.TestCase):
    def test_d2_high_precision_zero_bm25_and_full_846_reachability(self) -> None:
        self.assertFalse(hasattr(vr, "score_entries"))
        self.assertFalse(hasattr(vr, "has_retrieval_intent"))
        self.assertFalse(hasattr(vr, "_domain_coherent"))
        self.assertTrue(callable(vr.rerank_context_hits))
        self.assertTrue(callable(vr.compile_symptom_prefilters))

        for q, forbidden in R10_BM25_HALLUCINATION_TRAPS:
            tr = vt.translate(q, root=ROOT, limit=5)
            bm = [c["term"] for c in tr["detected_concepts"] if c["matched"] == "retrieval:bm25"]
            self.assertEqual(bm, [], f"BM25 fired on {q!r}: {bm}")
            got = {c["term"] for c in tr["detected_concepts"]}
            self.assertFalse(got & forbidden, f"hallucination {got & forbidden} on {q!r}: {got}")

        corpora = (
            ("r8", r8c.FIXTURES["r10_blind_78_plain_english"]),
            ("r9", r9c.FIXTURES["r12_blind_78_bm25_generalization"]),
            ("r10c", r10c.R10_BLIND_78),
            ("r10a", r10a.INDEPENDENT_BLIND_78),
        )
        non_empty = ok_non_empty = 0
        for cname, by_g in corpora:
            for gcode, cases in sorted(by_g.items()):
                for q, want in cases:
                    tr = vt.translate(q, root=ROOT, limit=5)
                    bm = [c["term"] for c in tr["detected_concepts"] if c["matched"] == "retrieval:bm25"]
                    self.assertEqual(bm, [], f"{cname}/{gcode} BM25 leak on {q!r}")
                    top3 = [c["term"] for c in tr["detected_concepts"][:3]]
                    if top3:
                        non_empty += 1
                        if set(top3) & set(want):
                            ok_non_empty += 1
        self.assertGreaterEqual(non_empty, 270)
        self.assertGreaterEqual(ok_non_empty / non_empty, 0.95, f"precision {ok_non_empty}/{non_empty} < 95%")

        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        entries = idx["entries"]
        self.assertEqual(len(entries), 846)
        for entry in entries:
            term = entry["term"]
            exact_terms = [c["term"] for c in vt.translate(term, root=ROOT, limit=3)["detected_concepts"]]
            self.assertIn(term, exact_terms, f"exact term unreachable: {term!r}")
            def_terms = [c["term"] for c in vt.translate(f"What is {term}?", root=ROOT, limit=3)["detected_concepts"]]
            self.assertIn(term, def_terms, f"definitional query unreachable: {term!r}")

    def test_d3_high_precision_licensing_zero_fictional_entity_fps(self) -> None:
        self.assertFalse(hasattr(vg, "_has_proper_noun_ip"))
        sp = json.loads((ROOT / "studio/vocabulary/symptom_patterns.json").read_text(encoding="utf-8"))
        lg = sp["guard_config"]["licensing_guards"]
        self.assertNotIn("proper_noun_ip_pattern", lg)
        self.assertNotIn("proper_noun_ignore_tokens", lg)

        for q in FICTIONAL_AND_INTERNAL_LICENSING_NEGS:
            self.assertFalse(rg.needs_policy_reserve(q.lower(), prompt_raw=q), f"FP reserve: {q!r}")
            res = so.route_prompt(ROOT, q)
            roles = [a["role_id"] for a in res["assignments"]]
            self.assertNotIn("policy_analyst", roles, f"FP policy_analyst on {q!r}: {roles}")
            terms = [c["term"] for c in res["vocabulary_translation"]["detected_concepts"]]
            self.assertNotIn("Full-Chain Transitive Licensing Audit", terms, q)

        for q in EXPLICIT_THIRD_PARTY_PROVENANCE_POS:
            self.assertTrue(rg.needs_policy_reserve(q.lower(), prompt_raw=q), f"FN reserve: {q!r}")
            res = so.route_prompt(ROOT, q)
            roles = [a["role_id"] for a in res["assignments"]]
            self.assertIn("policy_analyst", roles, f"missing policy_analyst on {q!r}: {roles}")

    def test_d4_generalized_story_frame_and_d5_doorbell_consumer_filter(self) -> None:
        for q in STORY_FRAME_EVERYDAY_PROMPTS:
            res = so.route_prompt(ROOT, q)
            self.assertFalse(res["vocabulary_translation"]["non_game_filtered"], f"falsely filtered: {q!r}")
            roles = [a["role_id"] for a in res["assignments"]]
            self.assertIn("narrative_designer", roles, f"lost narrative_designer on {q!r}: {roles}")
        for q in (
            "The bakery in our cozy adventure has flickering ceiling lights",
            "The kitchen in my winter tale clips through the floor",
            "The hotel lobby in this mystery campaign drops frames near the elevator",
            "The hospital hallway in our sci-fi chapter has broken shadows",
            "The grocery store in this survival episode has flickering lights",
            "The library in our gothic novel has misaligned floor decals",
        ):
            self.assertFalse(vt.translate(q, root=ROOT, limit=5)["non_game_filtered"], f"falsely filtered: {q!r}")

        for q in REAL_WORLD_STORY_AND_SMART_HOME_TRAPS:
            res = so.route_prompt(ROOT, q)
            tr = res["vocabulary_translation"]
            self.assertTrue(tr["non_game_filtered"], f"consumer/media trap leaked: {q!r}")
            self.assertEqual(tr["detected_concepts"], [], f"concept leaked on {q!r}")
            self.assertEqual([a["role_id"] for a in res["assignments"]], ["game_director"], q)

        cctv = so.route_prompt(ROOT, "The CCTV security camera monitor in our stealth game flickers")
        self.assertFalse(cctv["vocabulary_translation"]["non_game_filtered"])
        self.assertIn("security_engineer", [a["role_id"] for a in cctv["assignments"]])
        self.assertFalse(vt.translate("The merchant's eyebrows twitch weirdly during barter negotiations", root=ROOT)["non_game_filtered"])
        self.assertFalse(vt.translate("Our game's audio player freezes on Safari", root=ROOT)["non_game_filtered"])
        self.assertFalse(vt.translate("Looping rain ambience makes an audible click when restarting", root=ROOT)["non_game_filtered"])

    def test_d5_zero_unread_keys_single_word_re_concise_rules_docs_and_parity(self) -> None:
        sp = json.loads((ROOT / "studio/vocabulary/symptom_patterns.json").read_text(encoding="utf-8"))
        self.assertNotIn("route_on_negative", sp["disambiguation_guards"]["bloom"])

        vocab_paths = [
            ROOT / "scripts/vocab_guards.py", ROOT / "scripts/vocab_matcher.py", ROOT / "scripts/vocab_retrieval.py",
            ROOT / "scripts/vocab_translator.py", ROOT / "scripts/vocab_hook.py", ROOT / "scripts/routing_guards.py",
            ROOT / "scripts/sync_terminology.py", ROOT / "scripts/studio_orchestrator.py",
            ROOT / ".agents/skills/mm-terminology/scripts/lookup_term.py",
        ]
        src = "\n".join(p.read_text(encoding="utf-8") for p in vocab_paths)
        skip_maps = {
            "group_pack_files", "core_category_to_group", "irregular_lemmas",
            "signal_context_guards", "stem_overrides", "role_keyword_deltas", "contextual_verb_stems",
        }
        unread: list[str] = []

        def _walk(obj: object, prefix: str = "") -> None:
            if isinstance(obj, dict):
                for k, v in obj.items():
                    full = f"{prefix}.{k}" if prefix else k
                    if not (f'"{k}"' in src or f"'{k}'" in src):
                        unread.append(full)
                    if k not in skip_maps:
                        _walk(v, full)
            elif isinstance(obj, list):
                for item in obj:
                    if isinstance(item, dict):
                        _walk(item, f"{prefix}[]")

        _walk(sp)
        self.assertEqual(sorted(set(unread)), [], f"unread config keys: {sorted(set(unread))}")
        idx_check = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        self.assertTrue(all("subgroup" not in e for e in idx_check["entries"]))
        drs = [c["term"] for c in vt.translate("Can the game drop its internal pixel count during chaotic explosions so framerate stays locked at 60", root=ROOT, limit=3)["detected_concepts"]]
        self.assertTrue(set(drs) & {"DLSS / FSR / XeSS (Temporal Upscaling)", "Variable rate shading (VRS)", "Bandwidth-bound / fill-rate-bound"}, drs)

        self.assertIs(vr.WORD_RE, vg.WORD_RE)
        word_re_files = [
            p.name for p in sorted((ROOT / "scripts").glob("vocab_*.py"))
            if 're.compile(r"[a-z0-9]+")' in p.read_text(encoding="utf-8")
        ]
        self.assertEqual(word_re_files, ["vocab_guards.py"])

        g01_nc = vt.translate("Shadows look blocky and jagged across the castle courtyard", root=ROOT, audience="non_coder")
        self.assertEqual(g01_nc["owner_audience_mode"], "cannot_read_code")
        self.assertEqual(g01_nc["visual_decision_board"]["bind_host"], "127.0.0.1")
        self.assertEqual(g01_nc["visual_decision_board"]["port"], 5090)
        g01_tech = vt.translate("Shadows look blocky and jagged across the castle courtyard", root=ROOT, audience="technical")
        self.assertNotIn("visual_decision_board", g01_tech)
        g06_nc = vt.translate("Jumping right after stepping off a cliff edge drops my input", root=ROOT, audience="non_coder")
        self.assertIn("Coyote Time", g06_nc["live_tuning_panel"]["example_controls"])
        self.assertIn("!SHIPPING", g06_nc["live_tuning_panel"]["build_guard"])

        for q, want in (
            ("Impossible to locate which direction enemy footsteps are coming from", "Spatial / 3D Audio"),
            ("Sound effects feel flat and mono during indoor gunfights", "Spatial / 3D Audio"),
            ("My headshots fail to register on the server after enemies duck", "Lag Compensation (Hitbox Rewind)"),
        ):
            terms = [c["term"] for c in vt.translate(q, root=ROOT, limit=5)["detected_concepts"]]
            self.assertIn(want, terms, f"{q!r} -> {terms}")

        skill_lines = (ROOT / ".agents/skills/mm-terminology/SKILL.md").read_text(encoding="utf-8").splitlines()
        rule_lines = (ROOT / ".agents/rules/non-coder-translation.md").read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(skill_lines), 160)
        self.assertLessEqual(len(rule_lines), 35)
        self.assertTrue(sync_terminology.sync_all(ROOT, check_only=True)["in_sync"])

        with tempfile.TemporaryDirectory() as td:
            tmp_repo = Path(td) / "repo"
            shutil.copytree(ROOT / "studio/vocabulary", tmp_repo / "studio/vocabulary")
            shutil.copytree(ROOT / ".agents/skills/mm-terminology", tmp_repo / ".agents/skills/mm-terminology")
            (tmp_repo / ".agents/rules").mkdir(parents=True)
            shutil.copy2(ROOT / ".agents/rules/non-coder-translation.md", tmp_repo / ".agents/rules/non-coder-translation.md")
            broken_rule = tmp_repo / ".agents/rules/non-coder-translation.md"
            broken_rule.write_text("# Drifted rule without expected marker\n", encoding="utf-8")
            self.assertFalse(sync_terminology.sync_all(tmp_repo, check_only=True)["in_sync"])
            self.assertFalse(sync_terminology.sync_all(tmp_repo, check_only=False)["in_sync"])

        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        probes = (
            "The hotel lobby in our ghost story flickers when the elevator opens",
            "The doorbell camera audio crackles when someone speaks",
            "Can we use the Ember Spire theme in act three?",
            "can we use a free-font from a font site in our paid game?",
            "Every streetlamp we add to the night city makes the game run slower",
            "Underwater ruins lack those bright shimmering caustic patterns dancing on the sand",
        )
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            sync_terminology.export_bundle(ROOT, bdir)
            self.assertEqual(list(bdir.rglob("*.pyc")), [])
            for q in probes:
                vt_t = [c["term"] for c in vt.translate(q, root=ROOT, limit=5)["detected_concepts"]]
                hk_t = [e["term"] for e in vocab_hook.match_prompt_fast(q, idx, max_hits=5)[0]]
                lt_t = [e["term"] for e in lookup_term.query_by_symptom(idx, q, limit=5)]
                so_t = [c["term"] for c in so.route_prompt(ROOT, q)["vocabulary_translation"]["detected_concepts"][:5]]
                proc = subprocess.run(
                    [sys.executable, "-B", "-I", str(bdir / "mm-terminology/scripts/lookup_term.py"), "--symptom", q, "--limit", "5", "--format", "json"],
                    cwd=str(bdir), env=env, capture_output=True, check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
                b_t = [e["term"] for e in json.loads(proc.stdout.decode("utf-8"))["entries"]]
                self.assertEqual(vt_t, hk_t, q)
                self.assertEqual(vt_t, lt_t, q)
                self.assertEqual(vt_t, so_t, q)
                self.assertEqual(vt_t, b_t, q)
            self.assertEqual(list(bdir.rglob("*.pyc")), [])

        prompt = "Every streetlamp we add to the night city makes the game run slower"
        cpu0 = time.process_time()
        for _ in range(11):
            hits, _ = vocab_hook.match_prompt_fast(prompt, idx)
            self.assertIn("Deferred Rendering", [h["term"] for h in hits])
        self.assertLess((time.process_time() - cpu0) * 1000.0 / 11, 30.0)
        build_ms: list[float] = []
        cpu0 = time.process_time()
        for _ in range(11):
            t0 = time.perf_counter()
            out = vocab_hook.build_hook_output(prompt, root=ROOT)
            build_ms.append((time.perf_counter() - t0) * 1000.0)
            self.assertIn("Deferred Rendering", out["hookSpecificOutput"]["additionalContext"])
        self.assertLess((time.process_time() - cpu0) * 1000.0 / 11, 75.0)
        self.assertLess(sorted(build_ms)[len(build_ms) // 2], 150.0, sorted(build_ms))
        latencies: list[float] = []
        payload = json.dumps({"prompt": prompt})
        for _ in range(11):
            t0 = time.perf_counter()
            proc = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/vocab_hook.py")],
                input=payload, text=True, cwd=str(ROOT), capture_output=True, check=True,
            )
            latencies.append((time.perf_counter() - t0) * 1000.0)
            self.assertIn("Deferred Rendering", proc.stdout)
        latencies.sort()
        # WHY(platform): Windows CreateProcess and Defender scans spike cold Python subprocess spawns under CI load.
        sub_limit = 450.0 if sys.platform == "win32" else 150.0
        self.assertLess(latencies[len(latencies) // 2], sub_limit, latencies)


if __name__ == "__main__":
    unittest.main()
