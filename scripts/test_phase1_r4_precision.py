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
    studio_orchestrator as so,
    sync_terminology,
    vocab_hook,
    vocab_matcher as vm,
    vocab_translator as vt,
)

NARRATIVE_CONTEXT_RULE_NO_HIJACK: tuple[tuple[str, set[str]], ...] = (
    ("The hero walks across a wooden bridge to enter the village", {"gameplay_animator", "technical_animator", "game_programmer"}),
    ("Build a mechanical spider boss that walks along walls", {"gameplay_animator", "technical_animator"}),
    ("The player walks to the closed door and tries the brass key", {"game_programmer", "engine_harness_engineer"}),
    ("NPCs walk past the solid oak doors in the castle", {"game_programmer", "engine_harness_engineer"}),
    ("The hero is teleported back to town after defeating the boss", {"netcode_backend_engineer", "game_programmer"}),
    ("Add a grappling hook that pulls the player back to safety", {"netcode_backend_engineer"}),
    ("A dragon guards a giant gold hoard inside the cavern", {"economy_designer", "systems_designer"}),
    ("The cursed coins in the pirate chest are worthless props", {"economy_designer"}),
    ("Add a cyberpunk hacking minigame to unlock security doors around the map", {"netcode_backend_engineer"}),
    ("The ninja can dash through magical barriers during combat", {"game_programmer", "engine_harness_engineer"}),
    ("Fire an arrow through the open door in our game", {"game_programmer", "engine_harness_engineer"}),
    ("Add a double jump before falling into the lava pit", {"systems_designer", "game_programmer"}),
    ("The hero can jump across the moon crater", {"systems_designer", "game_programmer"}),
    ("A boss jump attack with a huge arc", {"systems_designer", "game_programmer"}),
    ("Fire a spike trap every 3 seconds down the dungeon hallway", {"game_programmer", "release_engineer", "technical_artist"}),
    ("Add a 2 second pause before the boss spawns minions", {"game_programmer", "release_engineer", "technical_artist"}),
    ("Enemies spawn every 10 seconds after the ice freeze spell", {"game_programmer", "release_engineer", "technical_artist"}),
    ("Put a golden frame around the low-level portrait card", {"game_programmer", "release_engineer", "technical_artist"}),
    ("Slow down the animation frames by half during the finisher move", {"game_programmer", "release_engineer", "technical_artist"}),
    ("Spiders crawl along the border of the cavern walls", {"technical_artist", "art_director"}),
    ("Add a sparkling border around legendary loot cards", {"technical_artist", "art_director"}),
    ("A shimmering magic line leads to the boss", {"technical_artist", "art_director"}),
    ("Guards crawl along the fence in the stealth mission", {"technical_artist", "art_director"}),
    ("The flickering torch on the edge of the bridge in our game", {"technical_artist", "art_director"}),
    ("She gave the goblin a cold glare in our game", {"art_director"}),
    ("The hero walks into a dark cave to rescue the captive", {"technical_artist", "art_director"}),
    ("Footsteps crunch on dry leaves inside the ruined cathedral hall", {"audio_director", "game_programmer"}),
    ("The NPC whispers in a quiet voice over the gentle forest ambience", {"audio_director"}),
    ("The hero hears voices behind the secret door in the quest", {"audio_director", "game_programmer"}),
    ("Add ambient music in the throne room that sounds clear and grand", {"game_programmer"}),
    ("A floating ghost hovers above the dungeon floor", {"technical_artist", "environment_artist"}),
    ("Distant floating islands appear on the horizon at sunrise", {"technical_artist", "environment_artist", "game_programmer"}),
    ("Make the castle walls wider to block the giant ogre", {"game_programmer", "systems_designer"}),
    ("Press E near the hidden wall to peek into the secret room", {"game_programmer", "technical_artist"}),
    ("A dark angel with a glowing halo of bright light", {"technical_artist", "environment_artist"}),
    ("A giant mole enemy tunnels beneath the arena floor", {"game_programmer", "engine_harness_engineer"}),
    ("Flocks of crows circle above the haunted graveyard", {"gameplay_ai_pcg_engineer", "systems_designer"}),
)

NON_GAME_FILTER_BYPASS_PROBES: tuple[str, ...] = (
    "The music on Netflix is way too loud over the dialogue",
    "My car engine keeps lagging and stuttering on the highway",
    "The camera depth of field in this wedding portrait is blurry",
)

REAL_WORLD_NON_GAME_ZERO_FP: tuple[str, ...] = (
    "Deploy a hotfix to our web billing service",
    "The doctor inserted a foley catheter",
    "John Singleton directed the movie",
    "Stop dithering about where to eat dinner",
    "Halftone printing in vintage comic books",
    "Lunar eclipse penumbra and umbra diagram",
    "Swimming pool caustics in photography",
    "We need to fix audio desync in this podcast recording",
    "He was telegraphing his right hook in the boxing match",
    "Stock market prices skyrocket due to inflation",
    "Gold coins became worthless during Roman hyperinflation",
    "My voice is too quiet compared to the loud music on this podcast",
    "The spider crawls along the window border",
    "Her hair goes through her shoulders in this oil painting",
    "I walked across the wooden floor in my apartment",
    "The ball bounced wildly against the wall in gym class",
    "The picture frame drops off the wall",
    "My phone battery drains fast when watching videos",
    "The sky gradient has weird rings in my Lightroom photo",
    "Sunbeams through the trees in Yosemite National Park",
    "The distant mountains look hazy and washed out on my hike",
    "This button is too tiny to tap on my phone browser",
    "The translated German text overflows the button in our React dashboard",
    "The headlights glare on the wet highway",
    "The actor gave him a cold glare on stage",
    "My headphones make footsteps behind the apartment wall sound muffled",
    "The hallway sounds really dry with no echo when I clap",
    "My knees hurt when bending after running a marathon",
    "The glass vase refracts sunlight on the dining table",
    "My new ultrawide monitor stretched the spreadsheet columns",
    "Birds are flocking over the harbor at sunset",
    "He wore polarized sunglasses to reduce glare on the fishing boat",
)

GENERALIZED_SYMPTOM_PROBES: tuple[tuple[str, set[str]], ...] = (
    ("players keep walking straight through closed doors", {"Collision Layers & Masks", "Rigid Body", "Capsule Collider"}),
    ("jumping feels like I am on the moon with low gravity", {"Apex Gravity Modifier / Hang Time", "Variable Jump Height", "Fast fall"}),
    ("all the monsters swing at me simultaneously", {"Token / Slot System (Attack Tokens so enemies don't attack simultaneously)"}),
    ("the character feet look like they are on ice while jogging", {"Foot IK", "Inverse Kinematics (IK)"}),
    ("dialogue is drowned out whenever bombs go off", {"Sidechain Compression / Ducking", "Audio Buses / Mixers"}),
    ("thin metal fences flicker and shimmer as I turn the camera", {"Anti-Aliasing (AA)", "TAA (Temporal Anti-Aliasing)", "Specular aliasing"}),
    ("the cape freezes stiff like a wooden plank when running", {"Secondary Motion (Cloth, Hair, Jiggle/Spring Bones)", "Skinning / Weight Painting"}),
    ("my character snaps from crouching to standing with zero blend", {"Blend Tree / Blend Space", "Inertialization Blend Transitions"}),
    ("trees look flat like cardboard cutouts up close", {"Impostors / Billboards", "Level of Detail (LOD)"}),
    ("the grass turns into an ugly repeating grid from above", {"Texture bombing / anti-tiling", "Detail Map", "Splat Map (Terrain Blending)"}),
    ("my character keeps getting caught on tiny stair corners when jumping", {"Corner Correction (Edge Nudging)", "Corner correction"}),
    ("the pause screen is impossible to use with a dpad", {"Focus states / controller navigation"}),
    ("the whole screen blurs too much when I whip the mouse around", {"Motion Blur (Per-Object & Camera)", "TAA (Temporal Anti-Aliasing)"}),
    ("colors look super dull and washed out across the whole world", {"Tone Mapping (ACES, Filmic, Reinhard, AgX)", "Global Illumination (GI)", "LUT (Look-Up Table)"}),
    ("when my sword strikes a shield there is zero visual or audio punch", {"Juice", "Hitstop / Impact Freeze", "Screen Shake / Trauma-Based Camera Shake"}),
    ("the screen splits horizontally when spinning the camera fast", {"V-Sync", "G-Sync / FreeSync", "Frame Pacing"}),
    ("crashing mid-save wiped out my entire campaign file", {"Serialization / Deserialization (JSON, Binary, Protobuf)"}),
    ("the UI gets cropped off on my living room TV screen", {"Safe Area / Overscan", "Responsive Anchoring"}),
    ("Spanish dialogue text gets cut off inside the menu button", {"Localization (i18n / l10n)", "Nine-Slice (9-Slice) Scaling"}),
    ("my laptop gets super hot and throttles framerate after 10 minutes", {"Thermal throttling", "Frame Time Budget (e.g., 16.6ms for 60 FPS)"}),
)


class Phase1Round4PrecisionTests(unittest.TestCase):
    def test_narrative_and_gameplay_design_zero_context_rule_hijacks(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        for prompt, forbidden_roles in NARRATIVE_CONTEXT_RULE_NO_HIJACK:
            vt_terms = [c["term"] for c in vt.translate(prompt, root=ROOT, limit=5)["detected_concepts"]]
            hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(prompt, idx, max_hits=5)[0]]
            lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, prompt, limit=5)]
            self.assertEqual(vt_terms, [], f"narrative concept hijack on {prompt!r}: {vt_terms}")
            self.assertEqual(hk_terms, [], f"hook narrative hijack on {prompt!r}: {hk_terms}")
            self.assertEqual(lt_terms, [], f"lookup narrative hijack on {prompt!r}: {lt_terms}")
            routed = {a["role_id"] for a in so.route_prompt(ROOT, prompt)["assignments"]}
            self.assertFalse(routed & forbidden_roles, f"{prompt!r}: got={sorted(routed)} forbidden={sorted(routed & forbidden_roles)}")

    def test_strong_game_context_blocks_non_game_filter_bypass_and_zero_fp(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        for bypass_q in NON_GAME_FILTER_BYPASS_PROBES:
            tr = vt.translate(bypass_q, root=ROOT, limit=5)
            self.assertTrue(tr["non_game_filtered"], f"bypassed non-game filter: {bypass_q!r}")
            self.assertEqual(tr["detected_concepts"], [], bypass_q)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(bypass_q, idx, max_hits=5)[0]], [], bypass_q)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, bypass_q, limit=5)], [], bypass_q)
            self.assertEqual([a["role_id"] for a in so.route_prompt(ROOT, bypass_q)["assignments"]], ["game_director"], bypass_q)

        for ok_q in ("Please make this better, the combat feels sluggish", "Fix my checkout flow in the cosmetic store"):
            self.assertFalse(vt.translate(ok_q, root=ROOT, limit=5)["non_game_filtered"], ok_q)

        for neg in REAL_WORLD_NON_GAME_ZERO_FP:
            vt_terms = [c["term"] for c in vt.translate(neg, root=ROOT, limit=5)["detected_concepts"]]
            hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(neg, idx, max_hits=5)[0]]
            lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, neg, limit=5)]
            self.assertEqual(vt_terms, [], f"non-game FP on {neg!r}: {vt_terms}")
            self.assertEqual(hk_terms, [], f"hook non-game FP on {neg!r}: {hk_terms}")
            self.assertEqual(lt_terms, [], f"lookup non-game FP on {neg!r}: {lt_terms}")

    def test_all_846_definitional_what_is_queries_resolve_first(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        self.assertEqual(len(idx["entries"]), 846)
        misses: list[str] = []
        for entry in idx["entries"]:
            term = entry["term"]
            got = [e["term"] for e in vm.match_prompt(f"what is {term}?", idx, limit=8)["entries"]]
            if not got or got[0] != term:
                misses.append(f"{term!r} -> {got[:3]}")
        self.assertEqual(misses, [], "\n".join(misses[:15]))

    def test_authored_symptom_regression_probes_and_3_engine_parity(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        for prompt, want_any in GENERALIZED_SYMPTOM_PROBES:
            vt_terms = [c["term"] for c in vt.translate(prompt, root=ROOT, limit=8)["detected_concepts"]]
            hk_terms = [e["term"] for e in vocab_hook.match_prompt_fast(prompt, idx, max_hits=8)[0]]
            lt_terms = [e["term"] for e in lookup_term.query_by_symptom(idx, prompt, limit=8)]
            self.assertEqual(vt_terms, hk_terms, prompt)
            self.assertEqual(vt_terms, lt_terms, prompt)
            self.assertTrue(set(vt_terms) & want_any, f"{prompt!r}: got={vt_terms} want_any={sorted(want_any)}")

    def test_exported_bundle_skill_prose_clean_and_grammatical(self) -> None:
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONUTF8", "PYTHONIOENCODING")}
        with tempfile.TemporaryDirectory() as td:
            bdir = Path(td) / "bundle"
            sync_terminology.export_bundle(ROOT, bdir)
            skill_text = (bdir / "mm-terminology/SKILL.md").read_text(encoding="utf-8")
            self.assertNotIn("immutable core the precompiled", skill_text)
            self.assertNotIn("mutate `vocabulary/vocab_index.json`", skill_text)
            self.assertNotIn("studio/game_knowledge.tsv", skill_text)
            self.assertIn("the precompiled 309-term immutable core inside `mm-terminology/references/vocab_index.json`", skill_text)
            self.assertIn("Never guess vague intent silently or hand-edit generated `mm-terminology/references/vocab_index.json`.", skill_text)
            proc = subprocess.run(
                [sys.executable, "-B", "-I", str(bdir / "mm-terminology/scripts/lookup_term.py"), "--symptom", "what is Bloom?", "--format", "json"],
                cwd=str(bdir), env=env, capture_output=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
            data = json.loads(proc.stdout.decode("utf-8"))
            self.assertGreaterEqual(data["count"], 1)
            self.assertEqual(data["entries"][0]["term"], "Bloom")


if __name__ == "__main__":
    unittest.main()
