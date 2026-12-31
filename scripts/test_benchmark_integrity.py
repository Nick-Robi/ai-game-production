from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import studio_benchmark as sb


class BenchmarkIntegrityTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def evidence(self, probe_id):
        return next(p.evidence for p in sb.evaluate_d1(self.root).probes if p.id == probe_id)

    def test_duplicate_permissions_fail_closed(self):
        for key in ("read_only", "'read_only'", '"read_only"'):
            with self.subTest(key=key):
                doc = f"---\nread_only: false\n{key}: true\n---\n"
                self.assertIsNone(sb.parse_structured_frontmatter(doc))

    def test_quoted_lists_and_boolean_permission(self):
        for value, expected in (("True", True), ("false", False)):
            doc = (
                f"---\nread_only: {value} # permission\n"
                "tools: [read_file, 'O''Brien, #1', \"true\"] # end\n"
                "skills:\n  - 'two, names' # note\n---\nBody\n"
            )
            fields, body = sb.parse_structured_frontmatter(doc)
            self.assertEqual(fields["tools"], ["read_file", "O'Brien, #1", "true"])
            self.assertEqual(fields["skills"], ["two, names"])
            self.assertIs(fields["read_only"], expected)
            self.assertEqual(body, "Body\n")

    def reviewers(self, fields):
        profile = self.root / ".gemini/agents/qa_lead.md"
        profile.parent.mkdir(parents=True, exist_ok=True)
        profile.write_text(f"---\nname: qa_lead\n{fields}\n---\n", encoding="utf-8")
        return self.evidence("d1.structured_agent_frontmatter")

    def test_reviewers_need_valid_read_only_authority(self):
        for fields in (
            "tools: [read_file]\nwrite_globs: []",
            "read_only: maybe\ntools: [read_file]",
            "read_only: false\ntools: [read_file]",
            "read_only: false\ntools: [edit_file]\nwrite_globs: [studio/**]",
            "read_only: true\ntools: [read_file, ' WRITE_FILE ']",
            "read_only: true\ntools: [read_file]\nwrite_globs: [reports/**]",
            "read_only: true\ntools: read_file",
            "read_only: true\ntools: [read_file]\nallowed_tools: [apply_patch]",
            "read_only: true\nwrite_globs: []\nallowed_write_paths: [studio/**]",
            "read_only: true\nallowed_write_paths: []\nwrite_paths: [reports/**]",
        ):
            with self.subTest(fields=fields):
                self.assertEqual(self.reviewers(fields)["isolated_reviewers"], [])
        duplicate = self.reviewers("read_only: false\nread_only: true")
        self.assertEqual(duplicate["parse_errors"], ["qa_lead.md"])
        self.assertEqual(duplicate["isolated_reviewers"], [])

    def test_valid_reviewer_is_parsed_once(self):
        fields = "read_only: true\ntools: [read_file]\nallowed_tools: [read_file]\nwrite_globs: []"
        with patch.object(sb, "parse_structured_frontmatter", wraps=sb.parse_structured_frontmatter) as parse:
            self.assertEqual(self.reviewers(fields)["isolated_reviewers"], ["qa_lead"])
            self.assertEqual(parse.call_count, 1)

    def test_exact_path_and_trailer_evidence(self):
        script = self.root / "scripts/sample.py"
        script.parent.mkdir()
        script.write_text(
            "ordinary text\n/home/qa/build\n/Users/dev/file\n"
            "C:\\Work\\repo\nd:/Projects/demo\n"
            "dUo-WORKFLOW-definition DuO_WoRkFlOw\n"
            "co-AUTHORED-by: person DUo /home/qa\n"
            "x/home/qa /Users/alice/sample notduo_workflow\n"
            "PATTERN_RE = '/home/qa'\nre.compile('duo_workflow')\nr'/Users/test'\n",
            encoding="utf-8",
        )
        hits = self.evidence("d1.zero_leaks_and_trailers")
        self.assertEqual(hits["path_hits"], [
            "scripts/sample.py:2 (/home/qa/build)", "scripts/sample.py:3 (/Users/dev/file)",
            "scripts/sample.py:4 (C:\\Work\\repo)", "scripts/sample.py:5 (d:/Projects/demo)",
            "scripts/sample.py:7 (/home/qa)",
        ])
        self.assertEqual(hits["trailer_hits"], [
            "scripts/sample.py:6 (dUo-WORKFLOW-definition)", "scripts/sample.py:6 (DuO_WoRkFlOw)",
            "scripts/sample.py:7 (co-AUTHORED-by: person DUo)",
        ])

    def test_non_candidates_skip_regex_work(self):
        script = self.root / "scripts/sample.py"
        script.parent.mkdir()
        script.write_text("ordinary text\n" * 128 + "/home/qa\nduo_workflow\n", encoding="utf-8")
        with (
            patch.object(sb, "_TRAILER_RE", wraps=sb._TRAILER_RE) as trailer,
            patch.object(sb, "_PERSONAL_PATH_RE", wraps=sb._PERSONAL_PATH_RE) as path,
            patch.object(sb, "_REGEX_DEF_RE", wraps=sb._REGEX_DEF_RE) as definition,
        ):
            self.evidence("d1.zero_leaks_and_trailers")
            trailer.finditer.assert_called_once_with("duo_workflow")
            path.finditer.assert_called_once_with("/home/qa")
            self.assertEqual(definition.search.call_count, 2)
