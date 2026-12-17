from __future__ import annotations

import hashlib
import unittest
from dataclasses import replace
from unittest.mock import patch

from scripts import game_knowledge as knowledge
from scripts import studio_orchestrator as studio

ROOT = studio.REPO_ROOT
JUMPS = "My jumps feel unfair when I press just before landing or just after running off a platform"
TIMING = {"Coyote time", "Jump buffering"}
IK = "Inverse kinematics (IK) / foot planting"
NETWORK = {"Client-side prediction", "Entity interpolation", "Jitter buffer"}
PROMPTS = (
    (JUMPS, "game_programmer", TIMING),
    ("Make a playable 3D fox courier for my game", "character_artist", {"Skinning / blend shapes"}),
    ("My character?s feet slide on stairs", "technical_animator", {IK}),
    ("Make the online game feel smooth over shaky Wi-Fi", "netcode_backend_engineer", NETWORK),
    ("make the platformer feel snappy and forgiving", "game_programmer", TIMING | {"Acceleration curves"}),
)


def terms(prompt: str) -> set[str]:
    return {match["term"] for match in knowledge.recommendations(prompt)}


class KnowledgeTests(unittest.TestCase):
    def test_source(self) -> None:
        labels = [entry["term"] for entry in knowledge.catalogue()]
        self.assertEqual(len(set(labels)), 309)
        self.assertEqual(hashlib.sha256("\n".join(labels).encode()).hexdigest(),
                         "e3a2d2c268ee9c3b504f131c99f3b4b2118ff507c2abf1176b35b88dd0ea5157")

    def test_owners_and_content(self) -> None:
        agents = studio.load_studio_agents(ROOT)
        for item in knowledge.catalogue():
            with self.subTest(term=item["term"]):
                for field in ("category", "aliases", "genres", "roles", "symptoms", "guidance", "tradeoff", "test"):
                    self.assertTrue(item[field])
                for role, skill in zip(item["roles"], item["skills"], strict=True):
                    self.assertIn(role, agents.keys())
                    self.assertTrue((ROOT / ".agents/skills" / skill / "SKILL.md").is_file())
                self.assertEqual(knowledge.recommendations(item["term"])[0]["term"], item["term"])
                for signal in item["aliases"] + item["symptoms"]:
                    self.assertIn(item["term"], terms(signal), signal)

    def test_prompts(self) -> None:
        for prompt, owner, expected in PROMPTS:
            with self.subTest(prompt=prompt):
                result = studio.route_prompt(ROOT, prompt)
                roles = [item["role_id"] for item in result["assignments"]]
                self.assertEqual(roles[0], owner)
                self.assertNotIn("narrative_designer", roles)
                self.assertTrue(expected <= {item["term"] for item in result["game_knowledge"]})
                if owner == "character_artist":
                    self.assertTrue({"technical_animator", "gameplay_animator", "game_programmer"} <= set(roles))

    def test_parity(self) -> None:
        for prompt, owner, _ in PROMPTS:
            route = studio.route_prompt(ROOT, prompt)
            brief = studio.build_delegation_brief(ROOT, owner, prompt)
            self.assertEqual(route["game_knowledge"], brief["part_4_acceptance_and_oracles"]["game_knowledge"])
            for output in (studio.format_route_markdown(route), studio.format_brief_markdown(brief)):
                for match in route["game_knowledge"]:
                    for field in ("term", "guidance", "tradeoff", "test"):
                        self.assertIn(match[field], output)

    def test_fallback(self) -> None:
        for prompt in ("after", "after running errands", "please make this better"):
            result = studio.route_prompt(ROOT, prompt)
            self.assertEqual(result["game_knowledge"], [])
            self.assertEqual([a["role_id"] for a in result["assignments"]], ["game_director"])
        result = studio.route_prompt(ROOT, "Write dialogue after the quest")
        self.assertEqual(result["assignments"][0]["role_id"], "narrative_designer")

    def test_ambiguous_aliases(self) -> None:
        for prompt in ("Explain mortgage amortization", "Help me with bank reconciliation", "Plan employee onboarding"):
            self.assertEqual(terms(prompt), set(), prompt)
        for prompt, expected in (
            ("amortization", "Time slicing / amortization"),
            ("server reconciliation for multiplayer", "Server reconciliation"),
            ("onboarding for new players", "Onboarding / first-time user experience (FTUE)"),
            ("amortization across game frames", "Time slicing / amortization"),
        ):
            self.assertIn(expected, terms(prompt))

    def test_context(self) -> None:
        self.assertEqual(terms("rubber-banding in multiplayer"), {"Rubber-banding (network)"})
        self.assertEqual(terms("rubber banding in racing"), {"Rubber-banding (difficulty)"})
        self.assertEqual(terms("My boots keep sliding down steps"), {IK})
        self.assertEqual(terms("unstable online multiplayer"), NETWORK)
        self.assertEqual(terms("jump just before landing"), {"Jump buffering"})
        self.assertEqual(terms("late jump"), {"Coyote time"})
        self.assertFalse(terms("flight crew before landing"))
        self.assertFalse(terms("make the checkout flow better"))
        self.assertFalse(terms("platformer"))
        self.assertLessEqual(len(knowledge.recommendations(" ".join(i["term"] for i in knowledge.catalogue()))), 5)

    def test_description_mutation(self) -> None:
        agents = studio.load_studio_agents(ROOT)
        agents["narrative_designer"] = replace(agents["narrative_designer"], description="after landing jumps platform")
        with patch.object(studio, "load_studio_agents", return_value=agents):
            result = studio.route_prompt(ROOT, JUMPS)
            self.assertNotIn("narrative_designer", [item["role_id"] for item in result["assignments"]])

    def test_missing_knowledge_breaks_routing(self) -> None:
        with patch.object(knowledge, "recommendations", return_value=[]):
            result = studio.route_prompt(ROOT, JUMPS)
            self.assertNotEqual(result["assignments"][0]["role_id"], "game_programmer")
        self.assertEqual(studio.route_prompt(ROOT, JUMPS)["assignments"][0]["role_id"], "game_programmer")
