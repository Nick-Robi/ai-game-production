from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import done_contract as dc


class ContractSelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.default = self.root / dc.CONTRACT_RELPATH
        self.default.parent.mkdir(parents=True)
        agent = self.root / ".gemini/agents/developer.md"
        agent.parent.mkdir(parents=True)
        agent.write_text("---\nname: developer\n---\n", encoding="utf-8")
        product = {
            "level": "product", "title": "Recovery", "owner": "developer", "reviewer": "qa_lead",
            "what_done_means": "Restarting restores every saved file.",
            "criteria": [{"id": "check", "type": "grade", "path": dc.EVIDENCE_PREFIX + "recovery.grade.json",
                          "describes": "Review recovery results"}],
        }
        self.contract = {"schema_version": dc.SCHEMA_VERSION, "root": "root", "nodes": {"root": product}}
        dc.write_contract(self.root, self.contract)
        for rel, view in dc.DOC_VIEWS.items():
            block = f"<!-- done-contract:begin view={view} -->\n{dc.render_view(self.contract, view)}<!-- done-contract:end -->"
            (self.root / rel).write_text(f"## What Done Means\n\n{block}\n", encoding="utf-8")
        self.production = self.root / "PRODUCTION.md"

    def cli(self, *args: str) -> tuple[int, dict]:
        with redirect_stdout(StringIO()) as output:
            status = dc.main(["--project-root", str(self.root), *args])
        return status, json.loads(output.getvalue())

    def test_default_aliases_check_stale_docs(self) -> None:
        self.assertEqual(self.cli("--contract", str(self.default), "ci-check")[0], 0)
        doc = self.production.read_text(encoding="utf-8")
        self.production.write_text(doc.replace("Restarting", "Reopening"), encoding="utf-8")
        alias = self.default.parent / ".." / self.default.parent.name / self.default.name
        for command in ("ci-check", "validate"):
            for selection in ([], ["--contract", str(self.default)], ["--contract", str(alias)]):
                with self.subTest(command=command, selection=selection):
                    status, result = self.cli(*selection, command)
                    self.assertEqual(status, 1)
                    self.assertIn("PRODUCTION.md: done-contract block is stale", str(result["errors"]))
        other = self.root / self.default.name
        dc.write_contract(self.root, self.contract, other)
        self.assertEqual(self.cli("--contract", str(other), "ci-check")[0], 0)
        self.assertEqual(self.cli("--contract", str(alias), "sync-docs")[0], 0)
        self.assertEqual(self.cli("ci-check")[0], 0)

    def test_explicit_default_syncs_only_its_own_milestone(self) -> None:
        args = ["add-task", "--parent", "root", "--id", "M2", "--title", "Release", "--what",
                "Restart after an interrupted file transfer.", "--owner", "developer", "--reviewer", "qa_lead", "--by", "qa_lead"]
        other = self.root / self.default.name
        dc.write_contract(self.root, self.contract, other)
        before = self.production.read_bytes()
        self.assertEqual(self.cli("--contract", str(other), *args)[0], 0)
        self.assertIn("M2", dc.load_contract(self.root, other)["nodes"])
        self.assertEqual(dc.load_contract(self.root), self.contract)
        self.assertEqual(self.production.read_bytes(), before)
        self.assertEqual(self.cli("--contract", str(self.default), *args)[0], 0)
        self.assertIn("M2", dc.load_contract(self.root)["nodes"])
        self.assertIn("M2", self.production.read_text(encoding="utf-8"))
        self.assertEqual(self.cli("ci-check")[0], 0)


if __name__ == "__main__":
    unittest.main()
