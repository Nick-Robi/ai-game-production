from pathlib import Path
import shlex
import unittest

from scripts import skill_routing as sr, studio_orchestrator as so

ROOT = Path(__file__).resolve().parents[1]


class BriefContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agents = so.load_studio_agents(ROOT)
        cls.catalog = so.load_toolkit_catalog(ROOT)

    def check_objective(self, query, expected, *, agents=None):
        result = sr.resolve_skill_owners(ROOT, agents or self.agents, so.schedule_wave, query=query, toolkit_catalog=self.catalog)
        self.assertEqual(result["query"], query)
        plan, = result["dispatch_plans"]
        self.assertEqual(plan["role_id"], "game_programmer")
        args = shlex.split(plan["brief_command"])
        self.assertEqual(args[args.index("--objective") + 1], expected)
        self.assertEqual(args[args.index("--skills") + 1], "game-programmer")

    def test_second_task_stays_with_coordinator(self):
        for suffix in (". QA lead must verify the build.", ". Verify the build.", ".Verify the build",
                       " while checking the build", " / verify the build", " and run tests"):
            with self.subTest(suffix=suffix):
                self.check_objective("Use game-programmer" + suffix, "Execute game-programmer")

    def test_unassigned_names_are_independent_of_matching_scores(self):
        for name in ("QA lead", "qA    LEad", "QA/lead", "QA.lead", "AI-pipeline   artist", "Deep   Research",
                     "deep/research", "scenario 3D", "paid tools", "QA_lead", "$command"):
            with self.subTest(name=name):
                self.check_objective("Use game-programmer with " + name, "Execute game-programmer")

    def test_role_without_matching_skill(self):
        agents = dict(self.agents, build_checker=self.agents["qa_lead"])
        self.check_objective("Use game-programmer with Build-Checker", "Execute game-programmer", agents=agents)

    def test_plain_task_retains_its_details(self):
        for query in ("Use game-programmer for the camera.", "Use game-programmer for Godot 4.7 input",
                      "Use game-programmer to fix pathfinding", "Use game-programmer for leaderboards"):
            with self.subTest(query=query):
                self.check_objective(query, query)


if __name__ == "__main__":
    unittest.main()
