import io
import json
import subprocess
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import wiki_sync as ws

PROJECT = "https://gitlab.example/team/studio"


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _git(args: list[str], cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


class WikiSyncTests(TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = self.tmp / "studio"
        r = self.root
        _write(r / ".gemini/agents/studio_curator.md", "---\nname: studio_curator\ndescription: Keeps the studio current.\nmodel: gemini-4-neon\nread_only: false\nskills:\n  - studio-curator\n  - skill-scout\n---\nBody\n")
        _write(r / ".gemini/agents/qa_lead.md", "---\nname: qa_lead\ndescription: Independent QA.\nmodel: gemini-3.8-flash\nread_only: true\nskills:\n  - qa-lead\n---\nBody\n")
        _write(r / ".gemini/commands/skill-scout.toml", 'description = "Find external skills."\nprompt = """\nAct as `studio_curator` by loading `.agents/skills/skill-scout/SKILL.md`.\n"""\n')
        _write(r / ".agents/skills/studio-curator/SKILL.md", "---\nname: studio-curator\ndescription: Curate the studio.\n---\n")
        _write(r / ".agents/skills/qa-lead/SKILL.md", "---\nname: qa-lead\ndescription: Run QA. Use for verification.\n---\n")
        _write(r / ".agents/skills/skill-scout/SKILL.md", "---\nname: skill-scout\ndescription: Vet external GitHub skills.\n---\n")
        _write(r / ".agents/skills/mcp-builder/SKILL.md", "---\nname: mcp-builder\ndescription: Build MCP servers.\n---\n")
        _write(r / ".gitlab-ci.yml", "stages:\n  - validate\n\nvalidate_repository:\n  stage: validate\n  rules:\n    - if: '$PIPELINE_MODE == \"model-efficiency\"'\n      when: never\n  script:\n    - python scripts/check_repository.py\n")
        _write(r / ".github/workflows/ci.yml", "name: Studio CI\non:\n  push:\n  workflow_dispatch:\njobs: {}\n")
        _write(r / "scripts/check_repository.py", "")
        _write(r / "docs/guide.txt", "x")
        _write(r / "wiki/README.md", "# Wiki\n\n| Page | About |\n|---|---|\n| [**Commands Index**](COMMANDS_AND_SKILL_CALLS.md) | All calls |\n| [**Skills**](SKILLS.md) | Skills |\n\nSee [guide](../docs/guide.txt#top), [docs](../docs/), [site](https://example.com), and [skills](SKILLS.md#core).\n\n```text\n[not a link](../docs/guide.txt)\n```\n")
        _write(r / "wiki/SKILLS.md", "# Skills Catalog\n\nBack to [home](README.md).\n")
        _write(r / "wiki/EXTRA.md", "# Extra Page\n")
        _write(r / "wiki/COMMANDS_AND_SKILL_CALLS.md", "# Index\n\n<!-- BEGIN GENERATED:counts -->\nold\n<!-- END GENERATED:counts -->\n\n<!-- BEGIN GENERATED:slash-commands -->\n<!-- END GENERATED:slash-commands -->\n\n<!-- BEGIN GENERATED:agent-calls -->\n<!-- END GENERATED:agent-calls -->\n\n<!-- BEGIN GENERATED:skill-calls -->\n<!-- END GENERATED:skill-calls -->\n\n<!-- BEGIN GENERATED:cli-commands -->\n<!-- END GENERATED:cli-commands -->\n\n<!-- BEGIN GENERATED:ci-entry-points -->\n<!-- END GENERATED:ci-entry-points -->\n")

    def test_summarize_trims_at_sentence_boundary(self) -> None:
        text = "First sentence is long enough to keep around for the reader. " * 6
        out = ws.summarize(text, limit=120)
        self.assertTrue(out.endswith("."))
        self.assertLessEqual(len(out), 120)
        self.assertEqual(ws.summarize("Pseudo +40%% expansion"), "Pseudo +40% expansion")

    def test_index_blocks_cover_commands_agents_skills_and_ci(self) -> None:
        blocks = ws.build_index_blocks(self.root)
        self.assertIn("**1** slash commands", blocks["counts"])
        self.assertIn("**2** agent calls", blocks["counts"])
        self.assertIn("**4** skills", blocks["counts"])
        self.assertIn("[`/skill-scout`](../.gemini/commands/skill-scout.toml) | `@studio_curator` | `skill-scout`", blocks["slash-commands"])
        self.assertIn("| read-only | `qa-lead` |", blocks["agent-calls"])
        self.assertIn("#### Role Discipline Playbooks (2)", blocks["skill-calls"])
        self.assertIn("| [`skill-scout`](../.agents/skills/skill-scout/SKILL.md) | `/skill-scout` · `@studio_curator` | `studio_curator` |", blocks["skill-calls"])
        self.assertIn("#### Vendored Third-Party Skills (1)", blocks["skill-calls"])
        self.assertIn("`python scripts/check_repository.py`", blocks["cli-commands"])
        self.assertIn("| GitLab CI | `validate_repository` | stage `validate`; skipped when `PIPELINE_MODE=model-efficiency` |", blocks["ci-entry-points"])
        self.assertIn("| GitHub Actions | `Studio CI` | push, workflow_dispatch |", blocks["ci-entry-points"])

    def test_update_index_writes_then_reports_clean(self) -> None:
        first = ws.update_index(self.root, write=False)
        self.assertTrue(first["stale"])
        ws.update_index(self.root, write=True)
        page = (self.root / "wiki/COMMANDS_AND_SKILL_CALLS.md").read_text(encoding="utf-8")
        self.assertNotIn("\nold\n", page)
        self.assertIn("<!-- END GENERATED:counts -->", page)
        self.assertFalse(ws.update_index(self.root, write=False)["stale"])

    def test_index_check_reports_missing_block(self) -> None:
        _write(self.root / "wiki/COMMANDS_AND_SKILL_CALLS.md", "# Index\n")
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = ws.main(["index", "--check", "--root", str(self.root)])
        self.assertEqual(code, 1)
        self.assertIn("slash-commands", json.loads(buf.getvalue())["missing_blocks"])

    def test_agent_catalog_generation_and_missing_block(self) -> None:
        _write(self.root / "wiki/AGENT_CATALOG.md", "# Agent Catalog\n\n<!-- BEGIN GENERATED:agent-catalog -->\n<!-- END GENERATED:agent-catalog -->\n")
        ws.update_index(self.root, write=True)
        catalog_text = (self.root / "wiki/AGENT_CATALOG.md").read_text(encoding="utf-8")
        self.assertIn("[`studio_curator`](../.gemini/agents/studio_curator.md)", catalog_text)
        self.assertIn("[`qa_lead`](../.gemini/agents/qa_lead.md)", catalog_text)
        self.assertFalse(ws.update_index(self.root, write=False)["stale"])
        _write(self.root / "wiki/AGENT_CATALOG.md", "# Broken Catalog\n")
        res = ws.update_index(self.root, write=False)
        self.assertIn("agent-catalog", res["missing_blocks"])

    def test_rewrite_links_for_gitlab(self) -> None:
        pages = ws.render_gitlab_pages(self.root, PROJECT + "/", "main", "abc123def4567890")
        home = pages["home.md"]
        self.assertIn("[**Commands Index**](COMMANDS_AND_SKILL_CALLS)", home)
        self.assertIn(f"[guide]({PROJECT}/-/blob/main/docs/guide.txt#top)", home)
        self.assertIn(f"[docs]({PROJECT}/-/tree/main/docs)", home)
        self.assertIn("[site](https://example.com)", home)
        self.assertIn("[skills](SKILLS#core)", home)
        self.assertIn("[not a link](../docs/guide.txt)", home)
        self.assertIn("at `abc123def456`", home)
        self.assertIn("[home](home)", pages["SKILLS.md"])

    def test_sidebar_follows_navigation_then_remaining_pages(self) -> None:
        sidebar = ws.build_sidebar(self.root)
        lines = [line for line in sidebar.splitlines() if line.startswith("- ")]
        self.assertEqual(lines, [
            "- [Home](home)",
            "- [Commands Index](COMMANDS_AND_SKILL_CALLS)",
            "- [Skills](SKILLS)",
            "- [Extra Page](EXTRA)",
        ])

    def test_normalize_project_url(self) -> None:
        self.assertEqual(ws.normalize_project_url("git@gitlab.com:team/studio.git"), "https://gitlab.com/team/studio")
        self.assertEqual(ws.normalize_project_url("https://user:tok@gitlab.com/team/studio.git\n"), "https://gitlab.com/team/studio")
        self.assertEqual(ws.normalize_project_url("https://gitlab.com/team/studio"), "https://gitlab.com/team/studio")

    def test_commit_label_marks_uncommitted_sources(self) -> None:
        self.assertEqual(ws.commit_label("a" * 40), "a" * 12)
        self.assertEqual(ws.commit_label("b" * 40 + ws.DIRTY_SUFFIX), "uncommitted changes on top of " + "b" * 12)

    def test_detect_project_url_prefers_ci_env(self) -> None:
        with patch.dict("os.environ", {"CI_PROJECT_URL": "https://gitlab.com/ci/project/"}):
            self.assertEqual(ws.detect_project_url(self.root), "https://gitlab.com/ci/project")

    def test_build_gitlab_writes_pages(self) -> None:
        out = self.tmp / "out"
        with redirect_stdout(io.StringIO()):
            code = ws.main(["build-gitlab", "--out", str(out), "--project-url", PROJECT, "--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertTrue((out / "home.md").is_file())
        self.assertTrue((out / "_sidebar.md").is_file())
        self.assertFalse((out / "README.md").exists())

    def test_render_and_build_github_pages(self) -> None:
        gh_url = "https://github.com/example/studio"
        pages = ws.render_github_pages(self.root, gh_url + "/", "main", "abc123def4567890")
        home = pages["Home.md"]
        self.assertIn("[**Commands Index**](COMMANDS_AND_SKILL_CALLS)", home)
        self.assertIn(f"[guide]({gh_url}/blob/main/docs/guide.txt#top)", home)
        self.assertIn(f"[docs]({gh_url}/tree/main/docs)", home)
        self.assertIn("[home](Home)", pages["SKILLS.md"])
        self.assertIn("- [Home](Home)", pages["_Sidebar.md"])
        out = self.tmp / "out-gh"
        with redirect_stdout(io.StringIO()):
            code = ws.main(["build-github", "--out", str(out), "--project-url", gh_url, "--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertTrue((out / "Home.md").is_file())
        self.assertTrue((out / "_Sidebar.md").is_file())
        bare = self._bare_wiki()
        with patch.object(ws, "detect_commit", return_value="e" * 40):
            pushed = ws.publish_github(self.root, project_url=gh_url, wiki_url=str(bare), push=True, prune=True)
        self.assertTrue(pushed["pushed"])
        self.assertIn("Home.md", pushed["pages"])
        self.assertIn("_Sidebar.md", pushed["pages"])

    def _bare_wiki(self) -> Path:
        bare = self.tmp / "wiki.git"
        _git(["init", "-q", "--bare", str(bare)], self.tmp)
        seed = self.tmp / "seed"
        _git(["clone", "-q", str(bare), str(seed)], self.tmp)
        _write(seed / "OLD_PAGE.md", "# Old\n")
        _git(["add", "-A"], seed)
        _git(["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "seed"], seed)
        _git(["push", "-q", "origin", "HEAD"], seed)
        return bare

    def test_publish_dry_run_push_and_prune(self) -> None:
        bare = self._bare_wiki()
        with patch.object(ws, "detect_commit", return_value="f" * 40):
            dry = ws.publish_gitlab(self.root, project_url=PROJECT, wiki_url=str(bare))
            self.assertFalse(dry["pushed"])
            self.assertIn("home.md", dry["changed"])
            self.assertEqual(dry["unmanaged_pages"], ["OLD_PAGE.md"])
            pushed = ws.publish_gitlab(self.root, project_url=PROJECT, wiki_url=str(bare), push=True)
            self.assertTrue(pushed["pushed"])
            again = ws.publish_gitlab(self.root, project_url=PROJECT, wiki_url=str(bare), push=True)
            self.assertEqual(again["changed"], [])
            self.assertFalse(again["pushed"])
            pruned = ws.publish_gitlab(self.root, project_url=PROJECT, wiki_url=str(bare), push=True, prune=True)
        self.assertEqual(pruned["removed"], ["OLD_PAGE.md"])
        files = _git(["ls-tree", "--name-only", "HEAD"], bare).split()
        self.assertIn("_sidebar.md", files)
        self.assertIn("home.md", files)
        self.assertNotIn("OLD_PAGE.md", files)
        self.assertIn("Sync studio wiki from repository wiki/ @ ffffffffffff", _git(["log", "-1", "--format=%s", "HEAD~1"], bare))

    def test_repository_index_is_current(self) -> None:
        self.assertFalse(ws.update_index(ws.REPO_ROOT, write=False)["stale"], "run: python scripts/wiki_sync.py index")
