from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import studio_curator as sc


def remote(*tags):
    refs = [f"{i:040x}\trefs/tags/{tag}" for i, tag in enumerate(tags, 1)]
    return sc.parse_ls_remote_output("\n".join(refs))


class ReleaseTags(TestCase):
    def test_repository_versions(self):
        for old, release in (("v0.12.1", "v0.12.1.1"), ("v2.7.2", "v.2.8.0"), ("v1.1.1", "v1.3")):
            with self.subTest(release=release):
                result = remote(old, release + "^{}", release)
                self.assertEqual(result["latest_tag"], release)
                self.assertEqual(result["latest_tag_sha"], f"{2:040x}")
                self.assertIsNone(sc.compare_semver_strings(old, release))
                self.assertEqual(sc._select_skill_remote_tag(result, "demo", old), (old, f"{1:040x}"))

    def test_numeric_order_and_stable_precedence(self):
        result = remote("v0.12.1.10", "v0.12.1.2", "v0.12.2-rc.1", "v0.12.1-rc.9")
        self.assertEqual(result["latest_tag"], "v0.12.1.10")
        self.assertEqual(result["latest_prerelease_tag"], "v0.12.2-rc.1")
        self.assertEqual(remote("v0.12.1.10", "v0.12.2")["latest_tag"], "v0.12.2")
        for alias in ("v1.3", "v.1.3.0", "v1.3.0.0"):
            for tags in ((alias, "v1.3.0"), ("v1.3.0", alias)):
                with self.subTest(tags=tags):
                    self.assertEqual(remote(*tags)["latest_tag"], "v1.3.0")

    def test_non_releases_and_calendar(self):
        ignored = ("v9", "archive/v9.1", "test-v.9.1.0", "legacy/v9.1.0.1", "v9.1.0.1.2", "v9.1.0.x")
        self.assertIsNone(remote(*ignored)["latest_tag"])
        self.assertEqual(remote("v2026.10", "v1.3.0")["latest_tag"], "v1.3.0")
        self.assertEqual(remote("v2026.10", "20261201")["latest_tag"], "20261201")

    def test_action_aliases_do_not_replace_releases(self):
        refs = remote("v1.1.1", "v1.3", "v2")
        with TemporaryDirectory() as directory, patch.object(sc, "query_git_remote", return_value=refs):
            root = Path(directory)
            workflow = root / ".github/workflows/ci.yml"
            workflow.parent.mkdir(parents=True)
            workflow.write_text("- uses: example/action@v1.0\n", encoding="utf-8")
            report = sc.audit_mcp_and_ci(root, online=True, include_mcp=False)
        (action,) = report["ci_actions"]
        self.assertEqual(action["latest_tag"], "v1.1.1")
        self.assertEqual(action["latest_tag_sha"], f"{1:040x}")
        self.assertEqual(report["updates_available"], 1)
        self.assertEqual(refs["latest_tag"], "v1.3")
