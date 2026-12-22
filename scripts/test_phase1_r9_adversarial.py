from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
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
    vocab_hook,
    vocab_translator as vt,
)

LICENSING_TECHNICAL_NEG: tuple[str, ...] = (
    "Is it okay to use a larger font size in the subtitle menu?",
    "Is it okay to use a quieter song during the pause menu?",
    "Is it okay to use a different soundtrack for the boss phase?",
    "Is it okay to use linear sampling for pixel art textures?",
    "Is it okay to use our own logo on the splash screen?",
    "Is it safe to use a smaller font for mobile tooltips?",
    "Is it fine to use a looping song on the title screen?",
    "Is it okay to use a darker logo on the loading screen?",
    "Can we monetize cosmetic hats in our free-to-play game?",
    "Can we sell extra health potions at the tavern shop?",
    "Is it okay to use a shorter trailer for Next Fest?",
)

LICENSING_IP_POS: tuple[str, ...] = (
    "Can we put a Disney-inspired castle on our Steam capsule art?",
    "Are we okay to use free sound effects from Freesound in a commercial indie title?",
    "Do we need permission to cover a Queen song for our launch trailer?",
    "Can I ship an MIT-licensed physics engine inside our closed-source paid game?",
    "Is GPL code safe to statically link into our commercial build?",
    "Can we train a LoRA on Studio Ghibli stills and sell the resulting sprites?",
    "Can we use real-world gun brand names and logos in our military shooter?",
    "Are we allowed to include the Eiffel Tower night illumination in our paid game?",
    "Is this Sketchfab model CC-BY-SA licence fine for a commercial Steam release?",
    "Would using a celebrity voice clone in our DLC get us into legal trouble?",
    "Can we legally release a game using fan-made Star Wars assets?",
    "Does the Unity Asset Store licence cover console ports?",
    "Can we reuse an artist DeviantArt concept painting on our itch.io page?",
    "Is it fine to use a Creative Commons song if we charge 15 dollars for the game?",
)

GAME_WEB_VIDEO_UNFILTERED: tuple[str, ...] = (
    "Our VHS horror filter looks way too noisy",
    "The CCTV security camera monitor in our stealth game flickers",
    "Our game intro video stutters on Chrome",
    "The tutorial video in our puzzle title has muffled audio",
    "Our Twitch drops integration drops frames in the lobby",
    "Edge browser drops frames in our WebGPU dungeon crawler",
    "Microsoft Edge freezes our HTML5 platformer when entering fullscreen",
    "Firefox makes our Vue card game animations hitch",
    "Safari clips the UI buttons on our Svelte rhythm game",
    "Our Next.js companion launcher WebGL character viewer drops frames",
)

CONSUMER_WEB_SAAS_NONGAME: tuple[str, ...] = (
    "Firefox lags badly when I open Figma with a huge design canvas",
    "Safari freezes when rendering a large Apple Maps view",
    "Chrome audio goes silent when I switch away from SoundCloud",
    "Firefox audio mutes when I unfocus the Vimeo tab",
    "Safari video lags on Prime Video",
    "Chrome freezes when I scroll through GitHub PR diffs",
    "Firefox blurs fonts on Wikipedia",
    "Edge browser crashes when opening PDF files",
    "Chrome renders blurry text on Notion pages",
    "Our React SaaS app flickers when resizing the browser viewport",
    "Our Vue admin panel stutters when scrolling through records",
    "Our Svelte web app modal clips off the viewport",
    "Our Next.js blog looks blurry on high DPI displays",
    "Miro whiteboard canvas stutters when zooming in Chrome",
    "Excalidraw canvas renders blurry shapes in Safari",
    "Interactive D3 map on our analytics portal lags badly",
    "Canva editor canvas freezes when exporting a poster in Chrome",
    "Twitch chat freezes my Chrome browser during livestreams",
)

EVERYDAY_APPLIANCE_NONGAME: tuple[str, ...] = (
    "My new headphones sound muffled and tinny whenever I plug them into the stereo",
    "My old bicycle chain keeps slipping and jumping gears whenever I pedal uphill",
    "The projector in the conference room shows jagged edges and washed out colors",
    "The office air conditioner makes a weird buzzing noise that drowns out phone calls",
    "The front door hinge squeaks and gets stuck halfway when closing in humid weather",
    "The backyard floodlight casts harsh shadows across the patio and blinds our neighbors",
    "My Bluetooth earbuds go out of sync with the speaker during long conference calls",
    "My smartwatch heart rate monitor lags behind when I sprint up steep hills",
    "The restaurant digital menu board clips the prices on the right side of the monitor",
    "My espresso machine takes forever to heat up and leaks steam around the gasket",
)

VERBLESS_LORE_HEADERS: tuple[str, ...] = (
    "Item tooltip: restores 50 health and briefly blurs enemy vision.",
    "Weapon tooltip: deals frost damage and leaves a shimmering ice trail.",
    "Skill tooltip for Frost Nova: freezes enemies solid and shatters thin shields.",
    "Flavor text - Rusty Dagger: a jagged blade that drinks the moonlight.",
    "Flavor text (Rusty Dagger): a jagged blade that drinks the moonlight.",
    "Lore: the shadow spreads across the valley and echoes through the ruins.",
    "Bestiary: a hollow hound whose footsteps never echo across stone floors.",
    "Codex: the ancient portal flickers with pale blue glow at midnight.",
    "Loading tip: always listen for muffled footsteps behind locked doors.",
    "Quest log: the harbor bridge collapsed during the violent storm.",
)


class Phase1Round9AdversarialTests(unittest.TestCase):
    def test_licensing_zero_fp_on_design_and_broad_ip_recall(self) -> None:
        for q in LICENSING_TECHNICAL_NEG:
            self.assertFalse(rg.needs_policy_reserve(q.lower()), q)
            roles = [a["role_id"] for a in so.route_prompt(ROOT, q)["assignments"]]
            self.assertNotIn("policy_analyst", roles, f"FP policy_analyst on {q!r}: {roles}")
        for q in LICENSING_IP_POS:
            self.assertTrue(rg.needs_policy_reserve(q.lower()), q)
            roles = [a["role_id"] for a in so.route_prompt(ROOT, q)["assignments"]]
            self.assertIn("policy_analyst", roles, f"missed policy_analyst on {q!r}: {roles}")

    def test_web_video_game_vs_consumer_web_saas_and_appliances(self) -> None:
        for q in GAME_WEB_VIDEO_UNFILTERED:
            tr = vt.translate(q, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], f"falsely filtered: {q!r}")
        for q in CONSUMER_WEB_SAAS_NONGAME:
            tr = vt.translate(q, root=ROOT, limit=5)
            self.assertTrue(tr["non_game_filtered"], f"web/SaaS leaked: {q!r}")
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], q)
            self.assertEqual([a["role_id"] for a in so.route_prompt(ROOT, q)["assignments"]], ["game_director"], q)
        for q in EVERYDAY_APPLIANCE_NONGAME:
            tr = vt.translate(q, root=ROOT, limit=5)
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], f"appliance leaked: {q!r}")

    def test_verbless_lore_headers_and_ui_bug_overrides(self) -> None:
        for q in VERBLESS_LORE_HEADERS:
            tr = vt.translate(q, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], q)
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], q)
        for q in (
            "Item description: clips off the right side of the screen on ultrawide",
            "Tooltip lore text overflows the container box in German",
            "Item tooltip gets cut off near the edge of the inventory screen",
        ):
            terms = [c["term"] for c in vt.translate(q, root=ROOT, limit=5)["detected_concepts"]]
            self.assertTrue(terms, f"real UI bug blocked: {q!r}")

    def test_bm25_precision_clean_config_and_bundle_parity(self) -> None:
        sp = json.loads((ROOT / "studio/vocabulary/symptom_patterns.json").read_text(encoding="utf-8"))
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        self.assertNotIn("determiner_or_prep", sp["guard_config"])
        self.assertNotIn("retrieval_anchors", sp["retrieval_config"])
        self.assertNotIn("determiner_or_prep", idx["guard_config"])
        self.assertNotIn("retrieval_anchors", idx["retrieval_config"])

        expectations = (
            ("Looking near the bright sun should add subtle optical rings across the lens", {"Lens Flare"}),
            ("Standing underwater in the lagoon there are no shimmering bright light webs dancing on the sand", {"Caustics"}),
            ("Wet asphalt looks chalky instead of mirroring streetlights", {"Roughness Map", "Smoothness / Glossiness Map", "SSR (Screen-Space Reflections)"}),
            ("When my movement feels sluggish online because I have to wait for server confirmation before walking", {"Client-Side Prediction"}),
            ("Playing twenty footsteps at the same time distorts and crackles horribly", {"Voice Limiting / Stealing"}),
            ("Feet slide over the stone like walking on ice", {"Foot Skating / Sliding Threshold (<= 1 cm)", "Foot IK"}),
            ("Red enemy markers and green ally markers on the minimap are indistinguishable for some players", {"Accessibility (Colorblind modes, Subtitles, Remapping, Screen Reader)"}),
            ("Replaying the exact same recorded inputs on two machines produces different physics outcomes", {"Deterministic Input Tape Replay"}),
        )
        hits = non_empty = ok_non_empty = 0
        for q, want in expectations:
            tr = vt.translate(q, root=ROOT, limit=5)
            self.assertEqual([c["term"] for c in tr["detected_concepts"] if c["matched"] == "retrieval:bm25"], [], q)
            terms = [c["term"] for c in tr["detected_concepts"]]
            if terms:
                non_empty += 1
                self.assertTrue(set(terms[:3]) & want, f"{q!r} -> {terms[:3]} want {want}")
                ok_non_empty += 1
                hits += 1
        self.assertGreaterEqual(hits, 7)
        self.assertEqual(ok_non_empty, non_empty)

        curb_terms = [c["term"] for c in vt.translate("Cars flip upside down from lightly grazing a curb", root=ROOT, limit=5)["detected_concepts"]]
        self.assertNotIn("Rect Light", curb_terms)
        webgpu_terms = [c["term"] for c in vt.translate("Edge browser drops frames in our WebGPU dungeon crawler", root=ROOT, limit=5)["detected_concepts"]]
        self.assertNotIn("WebRTC", webgpu_terms)

        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        probes = (
            "Looking near the bright sun should add subtle optical rings across the lens",
            "My espresso machine takes forever to heat up and leaks steam around the gasket",
            "Our React SaaS app flickers when resizing the browser viewport",
            "Item tooltip: restores 50 health and briefly blurs enemy vision.",
            "Our VHS horror filter looks way too noisy",
        )
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            sync_terminology.export_bundle(ROOT, bdir)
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


if __name__ == "__main__":
    unittest.main()
