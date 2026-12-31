import re
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = re.compile(
    r"(?<![\w.])\d+\s+(?:"
    r"(?:(?:local|studio|reusable|empirical|discipline|&|craft)\s+)*(?:skills|playbooks)"
    r"|(?:zero-dependency\s+)?Python(?:\s+3(?:\.\d+)?\+?)?\s+(?:(?:script\s+)?modules|scripts)"
    r"|Python\s+(?:[+&]|and)\s+\d+\s+Node"
    r"|(?:Python|Node)\s+(?:unit\s+|automated\s+)?test suites"
    r")\b",
    re.IGNORECASE,
)


def inventory_counts(line: str) -> list[str]:
    return INVENTORY.findall(line.replace("*", "").replace("`", ""))


class StudioInventory(TestCase):
    def test_overviews_use_catalogs(self):
        counts = []
        for name, prefix in (("README.md", "wiki/"), ("wiki/README.md", ""), ("studio/ROSTER.md", "../wiki/")):
            page = ROOT / name
            text = page.read_text(encoding="utf-8")
            for number, line in enumerate(text.splitlines(), 1):
                counts.extend((name, number, count) for count in inventory_counts(line))
            links = re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text)
            for catalog in ("SKILLS.md", "SCRIPTS_AND_FUNCTIONS.md"):
                with self.subTest(page=name, catalog=catalog):
                    self.assertIn(prefix + catalog, links)
                    self.assertTrue((page.parent / prefix / catalog).is_file())
        self.assertEqual(counts, [], "Link to the catalogs instead of repeating inventory totals")

    def test_fixed_totals(self):
        for example in (
            "81 local skills", "**82** reusable discipline & craft playbooks", "84 Python 3 script modules",
            "`85` zero-dependency Python 3 modules", "**86 Python** & **8 Node**", "87 Python + 8 Node",
            "88 Python test suites", "8 Node unit test suites",
        ):
            with self.subTest(example=example):
                self.assertEqual(len(inventory_counts(example)), 1)

    def test_unrelated_numbers(self):
        self.assertEqual(inventory_counts("43 roles, 9 plugins, 69 pinned tools, 78 flags and 70 frames"), [])
        self.assertEqual(inventory_counts("Python 3.12+ scripts, Node 24 test suites and Godot 4.7 skills"), [])
