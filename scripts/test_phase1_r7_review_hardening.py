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
    routing_guards as rg,
    studio_orchestrator as so,
    test_phase1_r5_closure as r5,
    vocab_hook,
    vocab_translator as vt,
)

FIXTURES = json.loads((ROOT / "scripts/test_fixtures/phase1_vocab_fixtures.json").read_text(encoding="utf-8"))


class Phase1Round7ReviewHardeningTests(unittest.TestCase):
    def test_d1_everyday_setting_gamedev_not_override_blocked_and_direction_a_zero_fp(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        real_setting_gamedev = (
            "The hotel lobby reflections look grainy in screen space",
            "In our Unity game, the hotel lobby reflections look grainy in screen space",
            "Our cooking game's restaurant menu UI overlaps the HUD on ultrawide",
            "The shipping warehouse level in our Unreal stealth game has broken NavMesh",
            "The car engine SFX in our racing game loops poorly at high RPM",
            "Traffic lights in our city builder game cause draw call spikes",
            "Our boxing match game's ragdoll physics glitch on knockouts",
            "Give our shader an oil painting art style with brush strokes",
            "We want a comic book cel-shaded outline look in Godot",
            "The London Underground metro station map in our horror game has flickering shadow maps",
        )
        for p in real_setting_gamedev:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], f"falsely override-blocked: {p!r}")
            roles = [a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]]
            self.assertNotEqual(roles, ["game_director"], f"collapsed to game_director: {p!r}")
            vt_terms = [c["term"] for c in tr["detected_concepts"]]
            self.assertEqual(vt_terms, [e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], p)
            self.assertEqual(vt_terms, [e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], p)

        direction_a_adversarial = (
            "The hospital hallway shadows look jagged under the fluorescent lights",
            "The hotel Wi-Fi keeps disconnecting and lagging",
            "The bakery display case has bright lights with a fuzzy glow",
            "The movie theater audio is out of sync with the actors' lips",
            "The tennis court lights cast harsh jagged shadows across the net",
            "My laptop fan spins up loud and the whole thing freezes for a second",
            "The coffee shop menu font is too tiny to read from far away",
            "My new TV has dark bands across the sky during night movies",
            "The airport luggage conveyor stops and stutters every few minutes",
            "Our kitchen cabinet door clips the edge of the fridge when you swing it open",
            "My car stutters when I accelerate uphill",
            "He has a slight stutter when he's nervous in front of the queen",
        )
        for p in direction_a_adversarial:
            self.assertEqual([c["term"] for c in vt.translate(p, root=ROOT, limit=5)["detected_concepts"]], [], p)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], [], p)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], [], p)

    def test_direction_b_narrative_prose_zero_hijacks_and_n1_precision(self) -> None:
        idx = lookup_term.load_index(ROOT / ".agents/skills/mm-terminology/references/vocab_index.json")
        probes: list[str] = FIXTURES["r9_narrative_prose_zero_displacement"]
        frozen_map: dict[str, list[str]] = FIXTURES["staging_route_baselines"]
        live_map = r5._staging_routes(probes)
        staging_map = live_map if live_map is not None else frozen_map
        for p in probes:
            tr = vt.translate(p, root=ROOT, limit=5)
            self.assertFalse(tr["non_game_filtered"], p)
            self.assertEqual([c["term"] for c in tr["detected_concepts"]], [], p)
            self.assertEqual([e["term"] for e in vocab_hook.match_prompt_fast(p, idx, max_hits=5)[0]], [], p)
            self.assertEqual([e["term"] for e in lookup_term.query_by_symptom(idx, p, limit=5)], [], p)
            self.assertEqual([a["role_id"] for a in so.route_prompt(ROOT, p)["assignments"]], staging_map[p], p)

        for pos_q in (
            "Is this game title already trademarked?",
            "Can we commercially distribute a build that includes this GPL library?",
        ):
            self.assertTrue(rg.needs_policy_reserve(pos_q.lower()), pos_q)
            self.assertIn("policy_analyst", [a["role_id"] for a in so.route_prompt(ROOT, pos_q)["assignments"]], pos_q)

        for neg_q in (
            "This genre isn't commercially viable on mobile unless we tune retention",
            "Our last game performed poorly commercially on Steam",
            "Write character bio lore about a rogue famous for her trademark double-bladed dagger",
        ):
            self.assertFalse(rg.needs_policy_reserve(neg_q.lower()), neg_q)
            self.assertNotIn("policy_analyst", [a["role_id"] for a in so.route_prompt(ROOT, neg_q)["assignments"]], neg_q)
            self.assertEqual([c["term"] for c in vt.translate(neg_q, root=ROOT, limit=5)["detected_concepts"]], [], neg_q)

    def test_d2_generalized_blind_ordering_and_drawn_lemma(self) -> None:
        cases = (
            ("Indoor rooms stay pitch black even with bright sunlight pouring through the window", {"Global Illumination (GI)", "Bounce Light", "Indirect Lighting"}),
            ("Reflections on the marble floor vanish whenever I look slightly downward", {"SSR (Screen-Space Reflections)", "Reflection Probes", "Planar reflections"}),
            ("Objects behind solid walls are still being drawn and wasting GPU time", {"Occlusion Culling", "Frustum Culling"}),
            ("Metal armor looks like shiny gray plastic instead of real steel", {"Metallic Map", "Physically Based Rendering (PBR)"}),
            ("Skin looks lifeless and chalky instead of letting light glow softly through ears", {"Subsurface Scattering (SSS)", "Subsurface Map"}),
            ("Everything looks washed out and faded like there is a gray film over the screen", {"Color Grading", "Tone Mapping (ACES, Filmic, Reinhard, AgX)"}),
            ("My character gets snagged on tiny invisible seams between flat floor tiles", {"Capsule Collider", "Concave / Mesh Collider"}),
            ("Spawning hundreds of bullets every second tanks performance from creating and destroying objects", {"Object Pooling", "Garbage Collection (GC) Spikes"}),
            ("We need automated bots to play through the game overnight and catch memory leaks", {"Endurance Soak Memory/Handle Leak Slope", "Softlock & Progression-Stall Detection"}),
            ("Every time we push code we want automated checks that compare screenshots for visual bugs", {"Perceptual SSIM / PSNR Regression Diff"}),
            ("Our build breaks on CI because assets and shaders take hours to compile from scratch", {"CI Runner & Artifact Retention Economics", "Render & Bake Wall-Clock Budgeting"}),
            ("There are way too many icons and meters cluttered on screen during combat", {"HUD (Heads-Up Display)", "Visual Hierarchy"}),
            ("German translations spill outside the buttons and get cut off", {"Localization (i18n / l10n)", "Responsive Anchoring"}),
            ("Players run out of gold way too fast mid-game and have to grind endlessly", {"Economy Sinks & Faucets", "Progression & Economy Collapse"}),
        )
        for p, want in cases:
            top3 = [c["term"] for c in vt.translate(p, root=ROOT, limit=5)["detected_concepts"][:3]]
            self.assertTrue(set(top3) & want, f"{p!r} -> top3={top3} want={sorted(want)}")


if __name__ == "__main__":
    unittest.main()
