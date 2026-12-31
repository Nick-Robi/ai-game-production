import ast
from pathlib import Path
import re
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]


class WikiInventoryTests(TestCase):
    def test_python_public_definitions(self):
        wiki = (ROOT / "wiki/SCRIPTS_AND_FUNCTIONS.md").read_text(encoding="utf-8")
        summary = wiki.split("## Executive Summary\n", 1)[1].split("\n## ", 1)[0]
        seen = set()
        for line in summary.splitlines():
            if not line.startswith("|"):
                continue
            cells = [cell.strip() for cell in line.split("|")]
            self.assertEqual(len(cells), 8, line)
            if ".py" not in cells[1] and not cells[2].startswith("Python"):
                continue
            with self.subTest(script=cells[1]):
                link = re.fullmatch(r"\[`(scripts/[\w.-]+\.py)`\]\(\.\./\1\)", cells[1])
                self.assertIsNotNone(link)
                name = link[1]
                self.assertNotIn(name, seen)
                seen.add(name)
                body = ast.parse((ROOT / name).read_bytes(), filename=name).body
                counts = [
                    sum(isinstance(node, kind) and not node.name.startswith("_") for node in body)
                    for kind in (ast.ClassDef, (ast.FunctionDef, ast.AsyncFunctionDef))
                ]
                self.assertEqual(cells[4:6], list(map(str, counts)), name)
        self.assertTrue(seen, "Missing Python inventory")
