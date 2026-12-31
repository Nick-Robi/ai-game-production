from pathlib import Path
import unittest

from scripts import skill_routing as sr, studio_orchestrator as so

ROOT = Path(__file__).resolve().parents[1]


class PromptOwners(unittest.TestCase):
    def test_team_signals_only_activate_one_owner(self):
        for prompt, skill, owner, partner in (
            ("The last tile in our puzzle is stuck", "puzzle", "environment_artist", "game_programmer"),
            ("Prepare to ship the beta this week", "steam-publish", "publishing_strategist", "release_engineer"),
        ):
            with self.subTest(skill=skill):
                route = so.route_prompt(ROOT, prompt)
                team = {a["role_id"]: a for a in route["assignments"]}
                self.assertIn(partner, list(team))
                self.assertIn(f"skill:{skill}", team[partner]["matched_signals"])
                self.assertEqual([r for r, a in team.items() if skill in a["activated_skills"]], [owner])
                self.assertEqual(team[partner]["read_first"], [f".gemini/agents/{partner}.md"])

    def test_explicit_dispatch_selects_one_owner(self):
        for prompt, owner in (
            ("Inspect the puzzle", "environment_artist"),
            ("@game_programmer inspect the puzzle", "game_programmer"),
        ):
            with self.subTest(owner=owner):
                route = so.route_prompt(ROOT, prompt, skills=["puzzle"])
                self.assertEqual([a["role_id"] for a in route["assignments"]], [owner])
                result = sr.resolve_skill_owners(ROOT, so.load_studio_agents(ROOT), so.schedule_wave,
                                                 query=prompt, toolkit_catalog=so.load_toolkit_catalog(ROOT))
                self.assertEqual([plan["role_id"] for plan in result["dispatch_plans"]], [owner])

    def test_named_role_and_local_skill_do_not_expand_the_team(self):
        for prompt, owner in (("@game_programmer inspect the puzzle", "game_programmer"), ("Use deep-research", "studio_curator")):
            route = so.route_prompt(ROOT, prompt)
            self.assertEqual([a["role_id"] for a in route["assignments"]], [owner], prompt)

    def test_explicit_coordinator_skills_activate_once(self):
        for skill in ("planner", "production-orchestrator"):
            with self.subTest(skill=skill):
                route = so.route_prompt(ROOT, f"Use {skill}")
                self.assertEqual([a["role_id"] for a in route["assignments"]], ["production_orchestrator"])
                assignment, = route["assignments"]
                self.assertEqual(assignment["activated_skills"], [skill])
                self.assertEqual(assignment["read_first"], [
                    ".gemini/agents/production_orchestrator.md", f".agents/skills/{skill}/SKILL.md",
                ])

    def test_coordinator_stays_out_of_ordinary_work(self):
        for prompt in ("Delegate this work in a wave", "Use deep-research to delegate this work"):
            with self.subTest(prompt=prompt):
                route = so.route_prompt(ROOT, prompt)
                self.assertNotIn("production_orchestrator", [a["role_id"] for a in route["assignments"]])
        route = so.route_prompt(ROOT, "First-call multi-agent triage")
        match, = [m for m in route["matched_skills"] if m["skill"] == "production-orchestrator"]
        self.assertTrue(match["match_reason"].startswith("description_trigger:"))
        self.assertNotIn("production_orchestrator", [a["role_id"] for a in route["assignments"]])

    def test_shared_description_word_does_not_steal_a_quest(self):
        route = so.route_prompt(ROOT, "Write a quest description for the ruined lighthouse")
        self.assertEqual([a["role_id"] for a in route["assignments"]], ["narrative_designer"])
        self.assertEqual(route["matched_skills"], [])


if __name__ == "__main__":
    unittest.main()
