from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import grading_rubric as gr
from scripts import done_contract as dc
from scripts import studio_orchestrator as so


def _grade(score: float = 9.25) -> dict:
    return {
        "schema_version": gr.SCHEMA_VERSION, "grading_id": "core-grade", "domain": "engineering_code",
        "artifact_paths": ["src/core.py"], "commit_sha": "a" * 40,
        "author_role": "developer", "reviewer_role": "qa_lead",
        "author_model": "gemini-test", "reviewer_model": "claude-test",
        "raw_score": score, "gaps_to_10": [] if score >= 10 else ["Cover interrupted writes on restart"],
        "rationale": "Tests cover data recovery and verify the file format.",
        "market_benchmark_parity_proof": "All recovery scenarios preserve each original file and its timestamps.",
        "evidence": [
            {"type": "oracle", "ref": "test_recovery.py", "verified": True},
            {"type": "code_review", "ref": "review/core.diff", "verified": True},
        ],
    }


class GradingBoundaryTests(unittest.TestCase):
    def test_unrounded_decisions(self) -> None:
        for score, bar, action in (
            (4.999, 8.5, "DISCARD"), (8.499, 8.5, "ITERATE"), (8.5, 8.5, "ACCEPT"),
            (8.999, 9, "ITERATE"), (9, 9.001, "ITERATE"), (9.999, 10, "ITERATE"), (10, 10, "ACCEPT"),
        ):
            with self.subTest(score=score, bar=bar):
                result = gr.evaluate_grading_report(_grade(score), pass_threshold=bar)
                self.assertEqual((result["action"], result["final_score"]), (action, score))
        for score, prev, bar in ((10.004, None, 9), (-0.001, None, 9), (9, 10.001, 9),
                                 (9, None, 8.499), (9, None, 10.001), (10**400, None, 9)):
            with self.subTest(score=score, prev=prev, bar=bar):
                result = gr.evaluate_grading_report(dict(_grade(score), previous_score=prev), pass_threshold=bar)
                self.assertEqual(result["action"], "REJECT")
        for score, valid in ((8.199, True), (8.2, False)):
            result = gr.evaluate_grading_report(dict(_grade(score), previous_score=5.2))
            self.assertEqual(result["valid"], valid)

    def test_cap_preserves_precision(self) -> None:
        for cap, action in ((4.999, "DISCARD"), (9.999, "ITERATE"), (10, "ACCEPT")):
            with self.subTest(cap=cap):
                qa = {"ok": True, "pass": True, "full_qa_verified": True, "hard_cap_defects": [], "max_market_score_cap": cap}
                audit = gr.audit_blender_qa_payload(qa)
                self.assertEqual((audit["action"], audit["max_allowed_score"]), (action, cap))

    def test_qa_errors_and_skipped_checks(self) -> None:
        for legacy in (True, False):
            qa = {"ok": True, "pass": True}
            if not legacy:
                qa.update(full_qa_verified=True, hard_cap_defects=[])
            self.assertEqual(gr.audit_blender_qa_payload(qa, legacy=legacy)["action"], "ACCEPT")
            for bad in ("missing texture", {}, None):
                with self.subTest(legacy=legacy, errors=bad):
                    report = dict(qa, errors=bad)
                    result = gr.audit_blender_qa_payload(report, legacy=legacy)
                    self.assertEqual(result["action"], "REJECT")
                    self.assertIn("errors", str(result["errors"]))
                    self.assertIn("unverified_evidence", gr.map_blender_qa_to_defect_flags(report, legacy=legacy))
            for fields in ({"skipped_checks": ["uv"]}, {"errors": ["missing texture"]}, {"floating": [1]}, {"zfighting": [1]}):
                self.assertEqual(gr.audit_blender_qa_payload({**qa, **fields}, legacy=legacy)["action"], "DISCARD")

    def test_malformed_severity_rejected(self) -> None:
        for severity in ([], {}, "undefined"):
            with self.subTest(severity=severity):
                result = gr.evaluate_grading_report(dict(_grade(), defects=[{"severity": severity}]))
                self.assertEqual(result["action"], "REJECT")
                self.assertIn("severity", str(result["errors"]))
        self.assertTrue(gr.evaluate_grading_report(dict(_grade(), defects=[{}]))["valid"])
        defect = {"severity": "critical", "flag": "dead_or_redundant_code"}
        self.assertEqual(gr.evaluate_grading_report(dict(_grade(), defects=[defect]))["final_score"], 2.9)


class DoneGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(dc, "_commit_pin_error", return_value=None))
        self.enterContext(mock.patch.object(dc, "_git_out", return_value=None))
        self.argv = ["--project-root", str(self.root)]
        self.grade = dc.EVIDENCE_PREFIX + "tasks/core.grade.json"
        self.write(self.grade, _grade())
        self.write(".gemini/agents/developer.md", "---\nname: developer\n---\n")
        self.nodes = {}
        for nid, level, child in (("root", "product", "M"), ("M", "milestone", "core"), ("core", "card", None)):
            criterion = {"type": "node", "ref": child} if child else {"type": "grade", "path": self.grade}
            self.nodes[nid] = {
                "level": level, "title": nid, "what_done_means": "Independent review confirms the recovery path.",
                "owner": "developer", "reviewer": "qa_lead",
                "criteria": [dict(criterion, id="check", describes="Verify every recovery case")],
            }
        self.contract = {"schema_version": dc.SCHEMA_VERSION, "root": "root", "nodes": self.nodes}
        self.approve()
        self.write(dc.CONTRACT_RELPATH, self.contract)
        for rel, view in dc.DOC_VIEWS.items():
            block = f"<!-- done-contract:begin view={view} -->\n{dc.render_view(self.contract, view)}<!-- done-contract:end -->"
            self.write(rel, f"## What Done Means\n\n| core Active | developer |\n{block}\n")
        self.assertEqual(dc.validate_contract(self.root, self.contract), [])

    def write(self, rel: str, data: object) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
        return path

    def approve(self) -> None:
        self.contract["owner_approval"] = {"definition_sha256": dc.definition_sha256(self.contract), "approved_by": "owner"}

    def cli(self, *args: str) -> tuple[int, str]:
        with mock.patch("builtins.print") as output:
            status = dc.main([*self.argv, *args])
        return status, output.call_args.args[0]

    def test_definition_and_owner_decision(self) -> None:
        dc.deliver(self.root, self.contract, "root", by="qa_lead")
        dc.owner_review(self.root, "root", accept=True, note="Approved initial scope")
        saved = (self.root / dc.deliverable_relpath("root")).read_bytes()
        self.assertTrue(dc.evaluate_contract(self.root, self.contract)["latched"])
        self.contract["owner_approval"]["approved_by"] = "developer"
        self.assertNotEqual(dc.evaluate_contract(self.root, self.contract)["action"], "DONE")
        self.contract.pop("owner_approval")
        self.assertNotEqual(dc.evaluate_contract(self.root, self.contract)["action"], "DONE")
        self.approve()
        self.nodes["M"]["what_done_means"] += " Include offline recovery."
        stale = dc.evaluate_contract(self.root, self.contract)
        self.assertFalse(stale["latched"])
        self.assertIn("re-approve", str(stale["gaps_to_done"]))
        self.approve()
        self.write(self.grade, _grade(8.999))
        self.assertEqual(dc.evaluate_contract(self.root, self.contract)["action"], "ITERATE")
        self.assertEqual((self.root / dc.deliverable_relpath("root")).read_bytes(), saved)
        self.write(self.grade, _grade(9))
        self.assertEqual(dc.deliver(self.root, self.contract, "root", by="qa_lead")["status"], "awaiting_owner_review")

    def test_card_latch_and_invalid_reports(self) -> None:
        record = dc.deliver(self.root, self.contract, "core", by="qa_lead")
        updated = dc.add_task(self.root, self.contract, parent="core", node_id="extra", title="Edge cases",
                              what_done_means="Extend tests to include recovery on cancel.", owner="developer",
                              reviewer="qa_lead", grade_paths=[], handoff_paths=[], artifact_paths=[], commands=[], by="qa_lead")
        self.assertTrue(dc.evaluate_node(self.root, updated, "core")["latched"])
        self.assertEqual(dc.check_deliveries(self.root, updated), [])
        self.assertEqual(self.cli("report")[0], 0)
        self.write(self.grade, _grade(4))
        oversized = {"done_score": 11, "progress_score": 11, "criteria": [dict(record["criteria"][0], score=11)]}
        for change in (oversized, {"done_score": 11}, {"progress_score": "bad"}, {"criteria": []}, {"tracked_files": [{}]},
                       {"status": "owner_accepted"}, {"delivered_by": "developer"}, {"title": None}, {"status": []}):
            with self.subTest(change=change):
                self.write(dc.deliverable_relpath("core"), {**record, **change})
                self.assertTrue(dc.check_deliveries(self.root, updated))
                self.assertFalse(dc.evaluate_node(self.root, updated, "core")["latched"])
                self.assertEqual(self.cli("report", "--node", "core")[0], 1)
        self.write(self.grade, _grade())
        invalid = self.write(dc.deliverable_relpath("core"), dict(record, done_score=11))
        saved = invalid.read_bytes()
        with self.assertRaises(ValueError):
            dc.deliver(self.root, self.contract, "core", by="qa_lead")
        self.assertEqual(invalid.read_bytes(), saved)
        self.write(self.grade, _grade(4))
        self.write(dc.deliverable_relpath("core"), record)
        dc.owner_review(self.root, "core", accept=False, note="Data lost on restart")
        self.assertFalse(dc.evaluate_node(self.root, self.contract, "core")["latched"])

    def test_corrupt_delivery_counts_and_paths(self) -> None:
        dc.deliver(self.root, self.contract, "core", by="qa_lead")
        self.assertTrue(dc.ci_check(self.root, self.contract)["valid"])
        for nid, bad in (("bad", b"["), ("list", b"[]"), ("encoding", b"\xff")):
            (self.root / dc.deliverable_relpath(nid)).write_bytes(bad)
        result = dc.ci_check(self.root, self.contract)
        self.assertFalse(result["valid"])
        self.assertEqual(result["deliverables_total"], 4)
        self.assertEqual(self.cli("report")[0], 1)
        self.assertEqual(self.cli("report", "--node", "core")[0], 0)
        for nid in ("bad", "list", "encoding"):
            self.assertIn(dc.deliverable_relpath(nid), str(result["errors"]))

    def test_override_is_validated(self) -> None:
        invalid = dict(self.nodes["root"], reviewer=[], level=[], criteria=1)
        for data in ({"nodes": {}}, [], None, {"nodes": 1}, {"root": "x", "nodes": {"x": invalid}}):
            with self.subTest(data=data):
                path = self.write("other.json", data)
                code, output = self.cli("--contract", str(path), "ci-check")
                self.assertEqual(code, 1)
                self.assertTrue(json.loads(output)["errors"])
        valid = self.write("other.json", self.contract)
        self.write(dc.CONTRACT_RELPATH, {"nodes": {}})
        self.assertEqual(self.cli("--contract", str(valid), "ci-check")[0], 0)

    def test_detached_task_cycle(self) -> None:
        for nid, child in (("a", "b"), ("b", "a")):
            edge = {"id": "next", "type": "node", "ref": child, "describes": "Validate dependent tasks"}
            self.nodes[nid] = dict(self.nodes["core"], level="task", criteria=[edge])
        self.assertIn("unreachable", str(dc.validate_contract(self.root, self.contract)))
        self.assertEqual(dc.evaluate_contract(self.root, self.contract)["action"], "REJECT")

    def test_grade_path_resolves_inside_evidence(self) -> None:
        self.assertEqual(dc.evaluate_contract(self.root, self.contract)["action"], "DONE")
        for rel in ("../draft.grade.json", "tasks/../../draft.grade.json"):
            self.nodes["core"]["criteria"][0]["path"] = dc.EVIDENCE_PREFIX + rel
            self.assertIn("grader-owned", str(dc.validate_contract(self.root, self.contract)))

    def test_artifact_requires_every_nonempty_file(self) -> None:
        self.write("renders/check.txt", "evidence")
        self.write("renders/empty.txt", "")
        crit = {"type": "artifact", "paths": ["renders/check.txt"], "id": "render", "describes": "Inspect output image"}
        self.nodes["core"]["criteria"].append(crit)
        self.assertEqual(dc.evaluate_contract(self.root, self.contract)["action"], "DONE")
        for other in ("renders", "renders/empty.txt", "missing", None, ""):
            with self.subTest(other=other):
                crit["paths"] = ["renders/check.txt", other]
                self.assertEqual(dc._score_artifact(self.root, crit)[0], 0)
                self.assertNotEqual(dc.evaluate_contract(self.root, self.contract)["action"], "DONE")

    def test_handoff_status_independent_of_grade(self) -> None:
        self.write("handoff.json", {"commit_sha": "a" * 40, "grading_report": _grade()})
        self.nodes["core"]["criteria"] = [
            {"type": "handoff", "path": "handoff.json", "id": "signoff", "describes": "Independent signoff"}
        ]
        for valid, verdict, expected in ((True, "PASS", 9.25), (False, "PASS", 0), (True, "FAIL", 0)):
            result = {"valid": valid, "verdict": verdict, "grading_evaluation": {"final_score": 9.25}}
            with self.subTest(valid=valid, verdict=verdict), mock.patch.object(so, "validate_handoff_payload", return_value=result):
                evaluation = dc.evaluate_contract(self.root, self.contract, "core")
                self.assertEqual(evaluation["done_score"], expected)
                if not expected:
                    self.assertIn("handoff not PASS", str(evaluation["gaps_to_done"]))

    def test_milestone_updates_docs_only_for_default(self) -> None:
        args = ["add-task", "--parent", "root", "--id", "M2", "--title", "Ship", "--what",
                "Recovery covers offline interrupted sessions.", "--owner", "developer", "--reviewer", "qa_lead", "--by", "qa_lead"]
        original = (self.root / "PRODUCTION.md").read_bytes()
        path = self.write("other.json", self.contract)
        self.assertEqual(self.cli("--contract", str(path), *args)[0], 0)
        self.assertEqual(self.cli(*args, "--dry-run")[0], 0)
        self.assertEqual((self.root / "PRODUCTION.md").read_bytes(), original)
        self.assertEqual(self.cli(*args)[0], 0)
        self.assertEqual(dc.sync_docs(self.root, dc.load_contract(self.root), write=False), [])
        self.write("PRODUCTION.md", "Missing generated block")
        args[4] = "M3"
        self.assertEqual(self.cli(*args)[0], 1)
        self.assertNotIn("M3", dc.load_contract(self.root)["nodes"])

    def test_command_delivery_needs_consent_and_preserves_arguments(self) -> None:
        self.write("QA scripts/check.py", "from pathlib import Path\nPath('executed').touch()\n")
        updated = dc.add_task(self.root, self.contract, parent="core", node_id="cmd", title="Oracle",
                              what_done_means="Run the independent recovery oracle.", owner="developer", reviewer="qa_lead",
                              grade_paths=[self.grade], handoff_paths=[], artifact_paths=[],
                              commands=['python -IB "QA scripts/check.py"'], by="qa_lead")
        dc.write_contract(self.root, updated)
        args = ["deliver", "--node", "cmd", "--by", "qa_lead"]
        self.assertEqual(self.cli(*args)[0], 1)
        self.assertFalse((self.root / "executed").exists())
        self.write("QA scripts/check.py", "raise SystemExit(1)\n")
        self.assertEqual(self.cli(*args, "--run-commands")[0], 1)
        self.write("QA scripts/check.py", "from pathlib import Path\nPath('executed').touch()\n")
        self.assertEqual(self.cli(*args, "--run-commands")[0], 0)
        self.assertTrue((self.root / "executed").exists())
        self.assertTrue(dc.evaluate_node(self.root, updated, "cmd")["latched"])

    def test_workboard_requires_exact_manual_row(self) -> None:
        rel = next(name for name, view in dc.DOC_VIEWS.items() if view == "cards")
        for text in ("Discuss core here.", "| core-next | core |", "| core.x | developer |", "| core_2 | developer |"):
            with self.subTest(text=text):
                self.write(rel, text)
                self.assertTrue(dc.check_workboard_cards(self.root, self.contract))
        self.write(rel, "| core Active | developer |")
        self.assertFalse(dc.check_workboard_cards(self.root, self.contract))


if __name__ == "__main__":
    unittest.main()
