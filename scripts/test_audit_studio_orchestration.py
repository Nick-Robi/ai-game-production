import json
import sys
import tempfile
from unittest.mock import patch
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import studio_orchestrator as app


class Orchestration(unittest.TestCase):
    def test_glob_overlap(self):
        for a, b, expected in (
            ("product/*/foo.py", "product/bar/*.py", True),
            ("product/*.js", "product/*.py", False),
            ("product/*/foo.py", "product/foo.py", False),
            ("product/**/a?d.*", "product/abd.py", True),
            ("product/**/a?d.*", "product/a/b/abd.py", True),
            ("product/**/foo", "product/xfoo", False),
            ("product/*/foo", "product/a/b/foo", False),
            ("./.agents/**", ".agents/a", True),
            (".agents/**", "agents/a", False),
            ("a*x", "a*y", False),
            ("**/*.grade.json", "product/build/**", True),
            ("", "*", False),
        ):
            for left, right in ((a, b), (b, a)):
                self.assertEqual(app.globs_overlap(left, right), expected, (left, right))
                writers = {"a": SimpleNamespace(read_only=False, write_globs=[left]),
                           "b": SimpleNamespace(read_only=False, write_globs=[right])}
                self.assertEqual(bool(app.find_write_conflicts(writers, ["a", "b"])), expected)
                writers["a"].read_only = True
                self.assertFalse(app.find_write_conflicts(writers, ["a", "b"]))

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.writer = app.AgentRecord("sample", "role", "pod", "pod", "inherit", "balanced_workhorse",
                                      "", "medium", {}, False, (), (), ("sample/**",), (), ("owner",))
        self.agents = {"sample": self.writer, "technical_artist": self.writer}
        self.start(patch.object(app, "load_studio_agents", return_value=self.agents))
        self.start(patch.object(app.me, "load_catalog", return_value={"default_provider_policy": "gemini_first_adaptive"}))
        self.packet = dict(handoff_id="sample", from_role="sample", to_role="owner", commit_sha="a" * 40,
                           artifacts=["sample/test.py"], checks_run=[{"command": "check", "exit_code": 0}], verdict="PASS")
        self.start(patch.object(app.sr, "resolve_brief_skills", return_value=[]))
        self.start(patch.object(app, "load_toolkit_catalog", return_value={}))
        self.start(patch.object(app.rg, "build_brief_vocabulary_fields", return_value={}))
        self.start(patch.object(app.game_knowledge, "recommendations", return_value=[]))

    def start(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_empty_wave(self):
        self.assertFalse(app.schedule_wave(self.root, [" ", ""])["valid"])
        self.assertTrue(app.schedule_wave(self.root, ["sample"])["valid"])

    def test_placeholder(self):
        self.assertTrue(app.validate_handoff_payload(self.root, self.packet)["valid"])
        for placeholder in ("0000000", "0" * 40):
            self.packet["commit_sha"] = placeholder
            self.assertFalse(app.validate_handoff_payload(self.root, self.packet)["valid"])
            draft = dict(self.packet, verdict="FAIL")
            self.assertTrue(app.validate_handoff_payload(self.root, draft)["valid"])

    def brief(self, objective, role="sample", allow=False):
        return app.build_delegation_brief(self.root, role, objective, reviewer="owner", commit_sha="a" * 40,
                                          effort_tier="Tier 2", allow_any_model=allow)

    def test_brief_policy(self):
        for allow in (False, True):
            brief = self.brief("Gemini only", allow=allow)
            role = brief["part_1_role_and_load"]
            self.assertEqual(role["provider_policy"], "gemini_only")
            self.assertFalse(role["cross_family_review_recommended"])
            self.assertNotIn("autonomously choose cross-family", str(brief["part_3_write_scope_and_negative_boundaries"]))
        self.assertTrue(self.brief("general task")["part_1_role_and_load"]["cross_family_review_recommended"])

    def test_required_heads(self):
        self.agents.clear()
        result = app.audit_studio_roster(self.root)
        self.assertFalse(result["valid"])
        self.assertIn("production_orchestrator", str(result["errors"]))


if __name__ == "__main__":
    unittest.main()
