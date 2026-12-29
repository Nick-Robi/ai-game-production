import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import studio_curator as app


class Curator(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.catalog = self.root / "studio/model_catalog.json"
        self.catalog.parent.mkdir(parents=True)
        self.catalog.write_text("{}")
        self.url = "https://example.invalid/a/b"
        self.sha = "a" * 40
        self.start(patch.object(app.os, "environ", {"GOOGLE_API_KEY": "generic"}))
        self.start(patch.object(app, "validate_repository", return_value=[]))
        self.start(patch.object(app, "parse_available_models", return_value=None))
        self.start(patch.object(app, "sync_agents_from_catalog", return_value={}))
        self.start(patch.object(app, "build_token_report", return_value={}))
        pins = {"gemini-4-test": 1, "claude-test": 1, "inherit": 1}
        self.start(patch.object(app, "audit_model_efficiency", return_value={"gemini_model_distribution": pins}))
        self.fetch = self.start(patch.object(app, "fetch_gemini_models_live", return_value={"models": []}))
        self.git = self.start(patch.object(app.subprocess, "Popen", side_effect=AssertionError("git transport")))
        self.http = self.start(patch.object(app.urllib.request, "urlopen", side_effect=AssertionError("HTTP transport")))

    def start(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_dedicated_key(self):
        result = app.audit_agents(self.root, online=True)
        self.fetch.assert_not_called()
        self.assertFalse(result["live_gemini_sync"]["checked"])
        app.os.environ["GEMINI_API_KEY"] = "fixture"
        app.audit_agents(self.root, online=True)
        self.assertEqual(self.fetch.call_args.args[1], "fixture")

    def test_offline_fixtures(self):
        for query, arg, scope in ((app.query_git_remote, self.url, "git"), (app.query_npm_latest, "pkg", "npm"),
                                  (app.query_pypi_latest, "pkg", "pypi")):
            self.assertFalse(query(arg, mock_remotes={})["ok"])
            self.assertTrue(query(arg, mock_remotes={scope: {arg: {"version": "1.0.0"}}})["ok"])
        app.os.environ["GEMINI_API_KEY"] = "fixture"
        result = app.audit_agents(self.root, online=True, mock_remotes={})
        self.assertFalse(result["live_gemini_sync"]["ok"])
        self.assertIn("check_failed", [f["status"] for f in result["findings"]])
        self.fetch.assert_not_called()
        self.git.assert_not_called()
        self.http.assert_not_called()

    def test_model_family(self):
        result = app.audit_agents(self.root, online=True, mock_remotes={"gemini_api": {"models": []}})
        self.assertEqual(result["live_gemini_sync"]["unavailable_pinned_models"], ["gemini-4-test"])
        self.fetch.assert_not_called()

    def test_invalid_catalog(self):
        self.catalog.write_text("!")
        for status in ("invalid_catalog", "missing_catalog"):
            if status == "missing_catalog":
                with patch.object(Path, "is_file", return_value=False):
                    result = app.audit_agents(self.root)
            else:
                result = app.audit_agents(self.root)
            self.assertIn(status, [f["status"] for f in result["findings"]])
            self.assertEqual(result["agents_audited"], 0)

    def manifest(self, **fields):
        path = self.root / "tools/3d-pipeline/manifest.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = dict(id="fixture", commit=self.sha, upstream=self.url, clone_mode="git_submodule")
        entry.update(fields)
        path.write_text(json.dumps({"repositories": [entry]}))
        with patch.object(app, "_parse_gitmodules", return_value={"fixture": self.url}), \
                patch.object(app, "_read_gitlink_commits", return_value={"fixture": self.sha}):
            return [f["status"] for f in app.audit_linked_repos(self.root)["findings"]]

    def test_submodule_status(self):
        (self.root / "fixture/.git").mkdir(parents=True)
        head = SimpleNamespace(returncode=0, stdout=self.sha)
        failure = SimpleNamespace(returncode=128, stdout="")
        with patch.object(app.subprocess, "run", side_effect=[head, failure, head, failure, head,
                                                             SimpleNamespace(returncode=0, stdout="")]):
            status = app._check_local_submodule_working_tree(self.root, "fixture", self.sha)
            self.assertIsNone(status["dirty"])
            self.assertTrue(status["matches_manifest"])
            self.assertIn("submodule_status_failed", self.manifest(local_path="fixture"))
            self.assertIs(app._check_local_submodule_working_tree(self.root, "fixture", self.sha)["dirty"], False)

    def test_missing_submodule_path(self):
        self.assertIn("missing_submodule_path", self.manifest(local_path=" "))
        self.assertNotIn("missing_submodule_path", self.manifest(clone_mode="download"))

    def test_remote_port(self):
        bad = "https://example.invalid:bad/a/b"
        replies = app.query_git_remotes_parallel([bad, self.url], mock_remotes={"git": {self.url: {}}})
        self.assertFalse(replies[bad]["ok"])
        self.assertTrue(replies[self.url]["ok"])
        with self.assertRaises(ValueError):
            app.validate_https_repo_url(bad)

    def test_tag_family(self):
        data = {"latest_tag": "bar-v2.0.0", "latest_tag_sha": self.sha, "tag_scheme": "prefixed_semver",
                "prefixed_latest_tags": {"bar": {"tag": "bar-v2.0.0", "sha": self.sha}}}
        self.assertEqual(app._select_skill_remote_tag(data, "foo", "foo-v1.0.0"), (None, None))
        self.assertEqual(app._select_skill_remote_tag(data, "bar", "bar-v1.0.0")[0], "bar-v2.0.0")

        data.pop("prefixed_latest_tags")
        self.assertEqual(app._select_skill_remote_tag(data, "foo", "foo-v1.0.0"), (None, None))
        self.assertEqual(app._select_skill_remote_tag(data, "bar", "bar-v1.0.0")[0], "bar-v2.0.0")

    def test_quoted_commands(self):
        script = "scripts/check_repository.py"
        for quote in ("'", '"'):
            self.assertFalse(app._workflow_invokes_script(f"script: [{quote}echo test,python {script}{quote}]", script))
            self.assertTrue(app._workflow_invokes_script(f"script: [{quote}echo test{quote}, python {script}]", script))

    def test_line_offset(self):
        path = self.root / ".agents/skills/sample/SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text("---\nname: sample\ndescription: demonstration\n---\nUse gemini-2.5-pro for sketches\n")
        result = app.audit_skills(self.root)
        matches = [f["target"] for f in result["findings"] if f["status"] == "possible_deprecated_model_ref"]
        self.assertEqual(matches, [".agents/skills/sample/SKILL.md:5"])

    def test_action_version(self):
        path = self.root / ".github/workflows/example.yml"
        path.parent.mkdir(parents=True)
        for version, desired in (("v2.0.0-rc.1", "up_to_date"), ("v0.9.0", "update_available")):
            path.write_text(f"- uses: actions/checkout@{self.sha} # {version}")
            remote = {"latest_tag": "v1.0.0", "latest_tag_sha": "b" * 40, "tag_shas": {version: self.sha}}
            data = {"git": {"https://github.com/actions/checkout": remote}}
            result = app.audit_mcp_and_ci(self.root, online=True, include_mcp=False, mock_remotes=data)
            self.assertEqual(result["ci_actions"][0]["status"], desired)


if __name__ == "__main__":
    unittest.main()
