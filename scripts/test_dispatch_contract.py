from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import check_repository as check, skill_routing as sr, studio_orchestrator as so, vocab_translator as vt

ROOT = Path(__file__).resolve().parents[1]


def cli(root: Path, *args: str) -> tuple[int, dict]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = so.main([*args, "--project-root", str(root), "--format", "json"])
    return code, json.loads(stdout.getvalue() or stderr.getvalue())


class DispatchContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agents = so.load_studio_agents(ROOT)
        cls.catalog = so.load_toolkit_catalog(ROOT)

    def resolve(self, **args):
        return sr.resolve_skill_owners(ROOT, self.agents, so.schedule_wave, toolkit_catalog=self.catalog, **args)

    def test_duplicate_permission(self):
        for key in ("read_only", "'read_only'", '"read_only"'):
            with self.subTest(key=key):
                self.assertIsNone(check.parse_frontmatter(f"---\nread_only: true\n{key}: false\n---\n"))

    def test_collection_shapes(self):
        for bad in (
            "metadata:\n  owner: me\n  owner: you", "tools: [read_file]\n  - write_file",
            "tools: [read_file #note, write_file]", "tools: read_file\n  - write_file", "tools:\n  - read_file\n  owner: you",
            "tools:\n  owner: you\n  - write_file", "tools: [read_file,,edit_file]",
            'read_only: "true" false', 'tools: ["bad]', "tools: [read_file, [edit_file]]",
            "tools:\n  - read_file\n    - edit_file", "tools:\n  - read_file: yes",
        ):
            with self.subTest(metadata=bad):
                self.assertIsNone(check.parse_frontmatter(f"---\n{bad}\n---"))
        valid = """---
description: >-
  A folded
  caf\u00e9 description.
metadata:
  author: 'O''Brien #1' # comment
tools: [read_file, "edit,file", "abc #def"] # [comment]
skills: # a list
  - "hello, world"
  - godot-export # example
---
Body"""
        fields, body = check.parse_frontmatter(valid.replace("\n", "\r\n"))
        self.assertEqual(fields["description"], "A folded caf\u00e9 description.")
        self.assertEqual(fields["metadata"], {"author": "O'Brien #1"})
        self.assertEqual(fields["tools"], ["read_file", "edit,file", "abc #def"])
        self.assertEqual(fields["skills"], ["hello, world", "godot-export"])
        self.assertEqual(body, "Body")

    def test_permissions_fail_before_dispatch(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "studio").mkdir()
            (root / "studio/model_catalog.json").write_bytes((ROOT / "studio/model_catalog.json").read_bytes())
            profile = root / ".gemini/agents/qa_lead.md"
            profile.parent.mkdir(parents=True)
            for bad in (
                "read_only: true\nread_only: false", "read_only: maybe", "skills: qa-lead",
                "tools:\n  kind: read", "mcp: server", "write_globs: game/**",
                "read_only: true\ntools: [read_file, write_file]", "read_only: true\nwrite_globs: [game/**]",
                "read_only: false\ntools: [edit_file]\nwrite_globs: []", "tools: [read_file]\nwrite_globs: [game/**]",
                "tools: [write_file]\nwrite_globs: [../outside]", "tools: [edit_file]\nwrite_globs: [game/../outside]",
                "tools: [edit_file]\nwrite_globs: [/tmp/**]", "tools: [edit_file]\nwrite_globs: [C:/test]",
                "tools: [edit_file]\nwrite_globs: [**]", "tools: [edit_file]\nwrite_globs: [.git/**]",
            ):
                with self.subTest(metadata=bad):
                    profile.write_text(f"---\nname: qa_lead\n{bad}\n---\n", encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "qa_lead"):
                        so.load_studio_agents(root)
            for args in (
                ("route", "--prompt", "review"), ("check-wave", "--roles", "qa_lead"),
                ("route-skill", "--skill", "qa-lead"), ("build-brief", "--role", "qa_lead", "--objective", "review"),
            ):
                code, result = cli(root, *args)
                self.assertEqual(code, 1)
                self.assertIn("qa_lead.md", result["error"])
            for valid in ("read_only: true\ntools: [read_file, run_command]", "read_only: false"):
                profile.write_text(f"---\nname: qa_lead\n{valid}\n---\n", encoding="utf-8")
                role = so.load_studio_agents(root)["qa_lead"]
                self.assertTrue(role.read_only)
                self.assertFalse(role.write_globs)
            profile.write_text("---\nname: qa_lead\nwrite_globs: [game/**]\n---", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "write tool"):
                so.schedule_wave(root, ["qa_lead"])
            profile.write_text("---\nname: other_role\n---", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "qa_lead"):
                so.load_studio_agents(root)

    def test_write_overlap(self):
        for left, right in (
            (".github/workflows/*.yml", r".\.github\workflows\build.yml"),
            ("game/e*/foo", "game/end/*"), ("game/**/test?.py", "game/test1.py"),
            ("game/**/a/*", "game/b/**/test"), ("game/**", "Game/Scripts/main.cs"),
        ):
            self.assertTrue(so.globs_overlap(left, right), (left, right))
            self.assertTrue(so.globs_overlap(right, left), (right, left))
        for left, right in (
            (".github/**", "github/workflows/build.yml"), (".gitlab-ci.yml", "gitlab-ci.yml"),
            ("game/*.gd", "game/src/file.gd"), ("game/*.py", "game/*.gd"),
        ):
            self.assertFalse(so.globs_overlap(left, right), (left, right))
        code, wave = cli(ROOT, "check-wave", "--roles", "ci_expert,studio_curator,qa_lead", "--fail-on-conflict")
        self.assertEqual(code, 1)
        self.assertEqual(len(wave["scheduled_waves"]), 3)
        self.assertEqual(wave["scheduled_waves"][-1]["roles"], ["qa_lead"])

    def test_minimal_dispatch(self):
        result = self.resolve(skills=["deep-research", "DEEP-RESEARCH"])
        self.assertEqual(len(result["dispatch_plans"]), 1)
        self.assertEqual(result["owning_roles"], ["studio_curator"])
        self.assertEqual(self.resolve(query="Use deep-research")["owning_roles"], result["owning_roles"])
        match = result["matched_skills"][0]
        self.assertIn("game_programmer", match["bound_roles"])
        self.assertEqual(match["primary_owner"], result["owning_roles"][0])
        plan = result["dispatch_plans"][0]
        self.assertEqual(plan["read_first"], [".gemini/agents/studio_curator.md", ".agents/skills/deep-research/SKILL.md"])
        self.assertIn("--reviewer " + plan["independent_reviewer"], plan["brief_command"])
        self.assertIn("Read first", sr.format_route_skill_markdown(result))
        selected = self.resolve(skills=["deep-research"], query="@game_programmer technical analysis")
        self.assertEqual(selected["owning_roles"], ["game_programmer"])
        self.assertIn(".agents/skills/deep-research/SKILL.md", plan["channels"]["gemini"])
        code, route = cli(ROOT, "route", "--skills", "deep-research", "--prompt", "Research")
        self.assertEqual(code, 0)
        self.assertEqual([a["role_id"] for a in route["assignments"]], ["studio_curator"])
        self.assertEqual(route["assignments"][0]["read_first"], plan["read_first"])
        code, brief = cli(ROOT, "build-brief", "--role", "game_programmer", "--objective", "Use godot-export",
                          "--skills", "deep-research", "--reviewer", "security_engineer")
        self.assertEqual(code, 0)
        self.assertEqual(brief["part_7_review_and_escalation"]["independent_reviewer"], "security_engineer")
        self.assertEqual(brief["part_1_role_and_load"]["read_first"], selected["dispatch_plans"][0]["read_first"])
        self.assertIn("Read first", so.format_brief_markdown(brief))
        self.assertEqual([i["skill"] for i in brief["part_1_role_and_load"]["activated_skills"]], ["deep-research"])

    def test_directional_audio_review(self):
        cues = so.route_prompt(ROOT, "I cannot tell the direction of enemy gunshots in a mono mix")
        self.assertIn("ux_researcher", {a["role_id"] for a in cues["assignments"]})
        for prompt in ("My bluetooth headphones crackle on a phone call", "I like the new footsteps"):
            self.assertNotIn("ux_researcher", {a["role_id"] for a in so.route_prompt(ROOT, prompt)["assignments"]})

    def test_reviewers_and_waves(self):
        result = self.resolve(skills=["ai-pipeline-artist", "art-director", "qa-lead"])
        self.assertTrue(result["wave_plan"]["has_writer_conflicts"])
        writers = {p["role_id"] for p in result["dispatch_plans"] if not p["read_only"]}
        for plan in result["dispatch_plans"]:
            self.assertIn(plan["independent_reviewer"], self.agents)
            self.assertNotEqual(plan["independent_reviewer"], plan["role_id"])
            if plan["read_only"]:
                self.assertEqual(plan["write_globs"], [])
            else:
                self.assertNotIn(plan["independent_reviewer"], writers)
                self.assertIn('workspace: "inherit"', plan["channels"]["swarm"])
        for reviewer in ("qa_lead", "unknown"):
            with self.assertRaises(ValueError):
                so.build_delegation_brief(ROOT, "qa_lead", "Review", reviewer=reviewer)

    def test_paid_advisory(self):
        for args in ({"skills": ["scenario-audio"]}, {"query": "Use scenario-audio via Scenario API"}):
            result = self.resolve(**args)
            self.assertEqual(result["dispatch_plans"], [])
            self.assertIn("paid_scenario_api_m0_required", {m["api_gate"] for m in result["matched_skills"]})
        code, route = cli(ROOT, "route", "--prompt", "Use Scenario API", "--skills", "scenario-audio")
        self.assertEqual(code, 0)
        self.assertFalse(route["assignments"])
        self.assertFalse(so.route_prompt(ROOT, "Use scenario-audio via Scenario API")["assignments"])
        with self.assertRaisesRegex(ValueError, "confirm-m0-paid-api"):
            so.build_delegation_brief(ROOT, "ai_pipeline_artist", "Scenario API", skills=["scenario-audio"])
        self.assertTrue(self.resolve(skills=["scenario-godot-expert"])["dispatch_plans"])

    def test_mount_and_catalog_precedence(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            local = root / ".agents/skills/deep-research/SKILL.md"
            local.parent.mkdir(parents=True)
            local.write_text("---\nname: deep-research\ndescription: Primary research\n---", encoding="utf-8")
            (root / ".agents/skills.json").write_text(json.dumps({"entries": [{"path": "extras"}] * 2}), encoding="utf-8")
            for slug in ("deep-research", "another-plugin"):
                path = root / f"extras/{slug}/SKILL.md"
                path.parent.mkdir(parents=True)
                path.write_text(f"---\nname: {slug}\ndescription: Untrusted longmounttoken\n---", encoding="utf-8")
            mounted = {"name": "another-plugin", "roles": ["qa_lead"]}
            paid = {**mounted, "api_gate": "paid_scenario_api_m0_required"}
            for order in ([mounted, paid], [paid, mounted]):
                catalog = {"upstream_skills": order}
                index = sr.load_skill_index(root, self.agents, catalog)
                self.assertEqual(index["deep-research"]["source"], "local_skill")
                self.assertEqual(index["deep-research"]["description"], "Primary research")
                self.assertEqual(index["another-plugin"]["api_gate"], paid["api_gate"])
                auto = sr.match_skills_for_prompt(root, "longmounttoken", self.agents, toolkit_catalog=catalog)
                self.assertFalse(auto["matched_skills"])
                result = sr.resolve_skill_owners(root, self.agents, so.schedule_wave, skills=["another-plugin"], toolkit_catalog=catalog)
                self.assertFalse(result["dispatch_plans"])
                self.assertEqual(result["matched_skills"][0]["relative_path"], "extras/another-plugin/SKILL.md")
            local.write_text("---\nname: deep-research\nname: other\ndescription: bad\n---", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "deep-research"):
                sr.load_skill_index(root, self.agents)

    def test_mounted_alias(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "extras/game_design/SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text("---\nname: game-design\ndescription: Game Design\n---", encoding="utf-8")
            (root / ".agents").mkdir()
            (root / ".agents/skills.json").write_text('{"entries":[{"path":"extras"}]}', encoding="utf-8")
            entry = {"name": "game-design", "relative_path": "extras/game_design/SKILL.md", "roles": ["game_director"]}
            catalog = {"upstream_skills": [entry]}
            for args in ({"skills": ["game-design", "game_design"]}, {"query": "Use game-design"}):
                result = sr.resolve_skill_owners(root, self.agents, so.schedule_wave, toolkit_catalog=catalog, **args)
                self.assertEqual(result["owning_roles"], ["game_director"])
                self.assertEqual(len(result["matched_skills"]), 1)
                self.assertEqual(result["dispatch_plans"][0]["read_first"][-1], entry["relative_path"])

    def test_index_once(self):
        for fn in (
            lambda: self.resolve(skills=["deep-research"]),
            lambda: self.resolve(query="Deterministic input tape replay"),
            lambda: so.build_delegation_brief(ROOT, "qa_lead", "Review testing"),
            lambda: so.route_prompt(ROOT, "Testing gameplay"),
        ):
            with patch.object(sr, "load_skill_index", wraps=sr.load_skill_index) as loads, \
                 patch.object(so, "load_studio_agents", wraps=so.load_studio_agents) as profiles, \
                 patch.object(so.me, "load_catalog", wraps=so.me.load_catalog) as catalogs, \
                 patch.object(vt, "translate", wraps=vt.translate) as translations:
                fn()
                self.assertEqual(loads.call_count, 1)
                self.assertLessEqual(profiles.call_count, 1)
                self.assertLessEqual(translations.call_count, 1)
                self.assertLessEqual(catalogs.call_count, 1)

    def test_g13_routing(self):
        index = sr.load_skill_index(ROOT, self.agents, self.catalog)
        terms = [row for row in vt.load_pack_entries(ROOT) if row["group"] == "G13"]
        self.assertGreaterEqual(len(terms), 228)
        with patch.object(sr, "load_skill_index", return_value=index):
            mismatches = []
            for row in terms:
                roles = self.resolve(query=row["term"])["owning_roles"]
                if roles != row["roles"][:1]:
                    mismatches.append((row["term"], roles))
            self.assertEqual(len(mismatches), 0, mismatches[:3])
            for query in ("A mutant enemy attacks the hero every tick", "Our preview trailer only shows the first level",
                          "Make checkout on my website easier"):
                self.assertNotIn("autonomous_qa_engineer", self.resolve(query=query)["owning_roles"])


if __name__ == "__main__":
    unittest.main()
