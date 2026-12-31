from contextlib import redirect_stdout
import io
from pathlib import Path
import shlex
import unittest

from scripts import skill_routing as sr, studio_orchestrator as so

ROOT = Path(__file__).resolve().parents[1]


class ScopedObjectives(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agents = so.load_studio_agents(ROOT)
        cls.catalog = so.load_toolkit_catalog(ROOT)

    def resolve(self, **args):
        return sr.resolve_skill_owners(ROOT, self.agents, so.schedule_wave, toolkit_catalog=self.catalog, **args)

    def check_command(self, plan, skills, objective, *, round_trip=False):
        args = shlex.split(plan["brief_command"])
        self.assertEqual([item["skill"] for item in plan["activated_skills"]], skills)
        self.assertEqual(args, [
            "python", "scripts/studio_orchestrator.py", "build-brief", "--role", plan["role_id"],
            "--reviewer", plan["independent_reviewer"], "--objective", objective, "--skills", ",".join(skills),
            "--format", "markdown",
        ])
        if round_trip:
            stdout = io.StringIO()
            with redirect_stdout(stdout):
                self.assertEqual(so.main(args[2:]), 0)
            self.assertIn(f"{objective} (pinned revision", stdout.getvalue())
            for path in plan["read_first"]:
                self.assertIn(path, stdout.getvalue())

    def test_paid_advice_never_reaches_worker_objectives(self):
        for args in (
            {"skills": ["scenario-audio", "deep-research"]},
            {"skills": ["deep-research"], "query": "Use scenario-audio"},
            {"query": "Use deep-research with scenario-audio"},
            {"query": "Use deep-research with Scenario API"},
            {"query": "Use deep-research with paid Scenario tools"},
        ):
            with self.subTest(args=args):
                result = self.resolve(**args)
                self.assertEqual(result["query"], args.get("query", ""))
                plan, = result["dispatch_plans"]
                self.check_command(plan, ["deep-research"], "Execute deep-research", round_trip=True)
                self.assertNotIn("scenario-audio", str(plan))
        self.assertEqual(self.resolve(skills=["scenario-audio"])["dispatch_plans"], [])
        self.assertEqual(self.resolve(query="Use scenario-audio")["dispatch_plans"], [])

    def test_distinct_workers_receive_distinct_objectives(self):
        for args in ({"skills": ["game-programmer", "qa-lead"]}, {"query": "Use game-programmer and qa-lead"}):
            with self.subTest(args=args):
                plans = self.resolve(**args)["dispatch_plans"]
                self.assertCountEqual([p["role_id"] for p in plans], ["game_programmer", "qa_lead"])
                for plan in plans:
                    skill = plan["role_id"].replace("_", "-")
                    self.check_command(plan, [skill], f"Execute {skill}", round_trip=True)

    def test_named_and_shared_owners(self):
        plan, = self.resolve(query="@game_programmer use deep-research")["dispatch_plans"]
        self.assertEqual(plan["role_id"], "game_programmer")
        self.check_command(plan, ["deep-research"], "Execute deep-research", round_trip=True)
        plan, = self.resolve(skills=["scenario-audio", "skill-scout", "deep-research"])["dispatch_plans"]
        self.assertEqual(plan["role_id"], "studio_curator")
        self.check_command(plan, ["deep-research", "skill-scout"], "Execute deep-research, skill-scout", round_trip=True)

    def test_single_plain_query_keeps_context(self):
        for query, skill in (("Use deep-research for enemy pathfinding", "deep-research"),
                             ("SharedArrayBuffer COOP/COEP export", "godot-export")):
            with self.subTest(query=query):
                plan, = self.resolve(query=query)["dispatch_plans"]
                self.check_command(plan, [skill], query, round_trip=True)

    def test_ambiguous_or_unsafe_input_stays_out_of_commands(self):
        for text in ("$value", "`command`", '"quote"', "\u201cquote\u201d", "%PATH%", "!value!", "\nline",
                     "\tindent", "& next", "| next", "; next", "and another task", "--reviewer qa_lead"):
            with self.subTest(text=text):
                query = f"Use deep-research for {text}"
                plan, = self.resolve(query=query)["dispatch_plans"]
                self.check_command(plan, ["deep-research"], "Execute deep-research")
        plan, = self.resolve(query="--option Use deep-research")["dispatch_plans"]
        self.check_command(plan, ["deep-research"], "Execute deep-research", round_trip=True)


if __name__ == "__main__":
    unittest.main()
