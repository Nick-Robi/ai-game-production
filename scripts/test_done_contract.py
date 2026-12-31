#!/usr/bin/env python3
from __future__ import annotations

import copy, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import done_contract as dc
from scripts import studio_orchestrator as so

ROLES = ("game_director", "qa_lead", "production_orchestrator", "game_programmer", "systems_designer")
ARTIFACT = "game/src/core.py"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


def _grade(sha: str, score: float = 10.0, **overrides: object) -> dict:
    rep: dict = {
        "schema_version": "1.0.0",
        "grading_id": "grade-core-001",
        "domain": "engineering_code",
        "artifact_paths": [ARTIFACT],
        "author_role": "systems_designer",
        "reviewer_role": "qa_lead",
        "author_model": "gemini-4-neon",
        "reviewer_model": "claude-opus-5-5",
        "commit_sha": sha,
        "raw_score": score,
        "previous_score": None,
        "evidence": [
            {"type": "oracle", "ref": "python -m unittest game/tests -> 42 passed, exit 0", "verified": True, "summary": "Full deterministic unit suite passes"},
            {"type": "code_review", "ref": f"diff review of {ARTIFACT} at {sha}", "verified": True, "summary": "Independent line-by-line review found zero defects"},
        ],
        "defect_flags": [], "defects": [],
        "gaps_to_10": [] if score >= 10.0 else ["Edge-case coverage for save corruption paths is still missing"],
        "market_benchmark_parity_proof": "Matches staff-engineer bar: real tests, minimal diff, zero dead code, hardened inputs." if score >= 10.0 else "",
        "rationale": "Independent review found no defects; tests are real and cover edge cases against the production bar.",
    }
    rep.update(overrides)
    return rep


def _contract() -> dict:
    return {
        "schema_version": "1.0.0", "root": "product",
        "nodes": {
            "product": {"level": "product", "title": "Shippable game", "what_done_means": "The game ships on every locked platform with all milestones done.", "owner": "game_director", "reviewer": "owner", "criteria": [{"id": "node-M0", "type": "node", "ref": "M0", "describes": "Milestone M0 is done"}]},
            "M0": {"level": "milestone", "title": "Discovery", "what_done_means": "Discovery contracts are locked and independently reviewed.", "owner": "game_director", "reviewer": "qa_lead", "criteria": [{"id": "node-D1", "type": "node", "ref": "D1", "describes": "Card D1 is done"}]},
            "D1": {"level": "card", "title": "Core loop", "what_done_means": "The core loop code is written, tested, and graded >= 9/10 independently.", "owner": "systems_designer", "reviewer": "qa_lead", "criteria": [{"id": "grade", "type": "grade", "path": "game/evidence/D1.grade.json", "describes": "Independent grade of the core loop"}]},
        },
    }


class DoneContractRepoTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / ".gemini/agents").mkdir(parents=True)
        for role in ROLES:
            (self.root / f".gemini/agents/{role}.md").write_text(f"---\nname: {role}\n---\n", encoding="utf-8")
        (self.root / "game/src").mkdir(parents=True)
        (self.root / ARTIFACT).write_text("def tick(state):\n    return state + 1\n", encoding="utf-8")
        _git(self.root, "init", "-q")
        _git(self.root, "config", "user.email", "test@example.invalid")
        _git(self.root, "config", "user.name", "test")
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-qm", "seed")
        self.sha = _git(self.root, "rev-parse", "HEAD")
        (self.root / "game/evidence").mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write_grade(self, rep: dict) -> None:
        (self.root / "game/evidence/D1.grade.json").write_text(json.dumps(rep), encoding="utf-8")

    def _approved(self, contract: dict) -> dict:
        out = copy.deepcopy(contract)
        out["owner_approval"] = {"definition_sha256": dc.definition_sha256(out), "approved_by": "owner"}
        return out

    def test_valid_contract_has_no_errors(self) -> None:
        self.assertEqual(dc.validate_contract(self.root, _contract()), [])

    def test_ten_out_of_ten_everywhere_is_done(self) -> None:
        self._write_grade(_grade(self.sha))
        res = dc.evaluate_contract(self.root, self._approved(_contract()))
        self.assertEqual((res["action"], res["verdict"], res["done_score"]), ("DONE", "PASS", 10.0))

    def test_done_if_and_only_if_at_or_above_bar(self) -> None:
        for score in (10.0, 9.5, 9.0, 8.99, 8.5, 6.0, 4.0):
            with self.subTest(score=score):
                self._write_grade(_grade(self.sha, score))
                res = dc.evaluate_contract(self.root, self._approved(_contract()))
                self.assertEqual(res["action"] == "DONE", res["done_score"] >= dc.DONE_BAR)
                self.assertEqual(res["action"] == "DONE", score >= 9.0)

    def test_weakest_child_caps_every_ancestor(self) -> None:
        self._write_grade(_grade(self.sha, 4.0))
        res = dc.evaluate_contract(self.root, self._approved(_contract()))
        self.assertEqual((res["done_score"], res["action"], res["trigger_deep_research"], res["children"][0]["done_score"]), (4.0, "DISCARD", True, 4.0))

    def test_missing_owner_approval_blocks_root(self) -> None:
        self._write_grade(_grade(self.sha))
        res = dc.evaluate_contract(self.root, _contract())
        self.assertNotEqual(res["action"], "DONE")
        self.assertLess(res["done_score"], dc.DONE_BAR)
        self.assertEqual(res["children"][0]["action"], "DONE")

    def test_editing_definition_after_approval_revokes_it(self) -> None:
        self._write_grade(_grade(self.sha))
        approved = self._approved(_contract())
        approved["nodes"]["M0"]["what_done_means"] = "Discovery is done when anything at all has been written down."
        res = dc.evaluate_contract(self.root, approved)
        self.assertNotEqual(res["action"], "DONE")

    def test_adding_tasks_under_cards_keeps_approval(self) -> None:
        approved = self._approved(_contract())
        updated = dc.add_task(
            self.root, approved, parent="D1", node_id="D1.1", title="Tick", what_done_means="Tick function is graded 10/10 by an independent reviewer.",
            owner="game_programmer", reviewer="qa_lead", grade_paths=["game/evidence/D1.grade.json"], handoff_paths=[], artifact_paths=[], commands=[], by="qa_lead",
        )
        ok, _ = dc.owner_approval_status(updated)
        self.assertTrue(ok)

    def test_later_file_edits_do_not_unset_done(self) -> None:
        self._write_grade(_grade(self.sha))
        (self.root / ARTIFACT).write_text("def tick(state):\n    return state + 2\n", encoding="utf-8")
        self.assertEqual(dc.evaluate_contract(self.root, self._approved(_contract()), "D1")["action"], "DONE")

    def test_grade_without_commit_sha_scores_zero(self) -> None:
        rep = _grade(self.sha)
        del rep["commit_sha"]
        self._write_grade(rep)
        res = dc.evaluate_contract(self.root, _contract(), "D1")
        self.assertEqual(res["done_score"], 0.0)

    def test_node_owner_cannot_grade_own_node(self) -> None:
        self._write_grade(_grade(self.sha, reviewer_role="systems_designer"))
        res = dc.evaluate_contract(self.root, _contract(), "D1")
        self.assertEqual(res["done_score"], 0.0)

    def test_only_graders_or_their_subagents_count(self) -> None:
        cases = {
            "qa_lead": ({"reviewer_role": "qa_lead"}, 10.0),
            "orchestrator": ({"reviewer_role": "production_orchestrator"}, 10.0),
            "qa subagent": ({"reviewer_role": "grader_d1", "grader_spawned_by": "qa_lead"}, 10.0),
            "non-grader role": ({"reviewer_role": "game_director"}, 0.0),
            "unspawned subagent": ({"reviewer_role": "grader_d1"}, 0.0),
            "subagent spawned by owner": ({"reviewer_role": "grader_d1", "grader_spawned_by": "systems_designer"}, 0.0),
            "studio role posing as subagent": ({"reviewer_role": "game_programmer", "grader_spawned_by": "qa_lead"}, 0.0),
            "author is not the owner": ({"author_role": "game_programmer"}, 0.0),
        }
        for name, (overrides, expected) in cases.items():
            with self.subTest(name):
                self._write_grade(_grade(self.sha, **overrides))
                self.assertEqual(dc.evaluate_contract(self.root, _contract(), "D1")["done_score"], expected)

    def test_grader_owned_node_needs_the_other_grader(self) -> None:
        c = _contract()
        c["nodes"]["D1"]["owner"] = "qa_lead"
        c["nodes"]["D1"]["reviewer"] = "production_orchestrator"
        self._write_grade(_grade(self.sha, author_role="qa_lead", reviewer_role="qa_lead"))
        self.assertEqual(dc.evaluate_contract(self.root, c, "D1")["done_score"], 0.0)
        self._write_grade(_grade(self.sha, author_role="qa_lead", reviewer_role="grader_x", grader_spawned_by="qa_lead"))
        self.assertEqual(dc.evaluate_contract(self.root, c, "D1")["done_score"], 0.0)
        self._write_grade(_grade(self.sha, author_role="qa_lead", reviewer_role="production_orchestrator"))
        self.assertEqual(dc.evaluate_contract(self.root, c, "D1")["done_score"], 10.0)

    def test_invalid_grade_scores_zero(self) -> None:
        self._write_grade(_grade(self.sha, gaps_to_10=["still missing something important here"]))
        res = dc.evaluate_contract(self.root, _contract(), "D1")
        self.assertEqual(res["done_score"], 0.0)

    def test_missing_evidence_is_not_started(self) -> None:
        res = dc.evaluate_contract(self.root, _contract())
        self.assertEqual(res["action"], "NOT_STARTED")
        self.assertFalse(res["trigger_deep_research"])

    def test_non_graded_gates_cannot_make_a_leaf(self) -> None:
        c = _contract()
        c["nodes"]["D1"]["criteria"] = [{"id": "files", "type": "artifact", "paths": [ARTIFACT], "describes": "Core loop source exists"}]
        self.assertTrue(any("independently graded" in e for e in dc.validate_contract(self.root, c)))

    def test_gate_can_only_lower_the_score(self) -> None:
        self._write_grade(_grade(self.sha))
        c = _contract()
        c["nodes"]["D1"]["criteria"].append({"id": "build", "type": "command", "argv": ["python", "-c", "import sys; sys.exit(3)"], "describes": "Build oracle exits 0"})
        res = dc.evaluate_contract(self.root, self._approved(c), "D1", run_commands=True)
        self.assertEqual(res["done_score"], 0.0)
        self.assertGreater(res["progress_score"], 0.0)

    def test_commands_not_run_never_count_as_done(self) -> None:
        self._write_grade(_grade(self.sha))
        c = _contract()
        c["nodes"]["D1"]["criteria"].append({"id": "build", "type": "command", "argv": ["python", "-c", "pass"], "describes": "Build oracle exits 0"})
        self.assertNotEqual(dc.evaluate_contract(self.root, c, "D1")["action"], "DONE")
        self.assertEqual(dc.evaluate_contract(self.root, c, "D1", run_commands=True)["action"], "DONE")

    def test_threshold_and_blocking_overrides_are_forbidden(self) -> None:
        c = _contract()
        c["nodes"]["D1"]["pass_threshold"] = 8.5
        c["nodes"]["M0"]["criteria"][0]["blocking"] = False
        errors = dc.validate_contract(self.root, c)
        self.assertTrue(any("'pass_threshold' is forbidden" in e for e in errors))
        self.assertTrue(any("'blocking' is forbidden" in e for e in errors))

    def test_tree_shape_rules(self) -> None:
        orphan = _contract()
        orphan["nodes"]["M0"]["criteria"] = [{"id": "g", "type": "grade", "path": "game/evidence/x.json", "describes": "Some independent grade"}]
        self.assertTrue(any("orphaned" in e for e in dc.validate_contract(self.root, orphan)))
        twice = _contract()
        twice["nodes"]["product"]["criteria"].append({"id": "node-D1", "type": "node", "ref": "D1", "describes": "Card D1 is done again"})
        self.assertTrue(any("multiple parents" in e for e in dc.validate_contract(self.root, twice)))
        upward = _contract()
        upward["nodes"]["D1"]["criteria"].append({"id": "up", "type": "node", "ref": "M0", "describes": "Points back at milestone"})
        self.assertTrue(any("must sit below" in e for e in dc.validate_contract(self.root, upward)))

    def test_self_review_and_unknown_roles_rejected(self) -> None:
        c = _contract()
        c["nodes"]["D1"]["reviewer"] = "systems_designer"
        c["nodes"]["M0"]["owner"] = "made_up_role"
        c["nodes"]["M0"]["reviewer"] = "game_programmer"
        errors = dc.validate_contract(self.root, c)
        self.assertTrue(any("self-review forbidden" in e for e in errors))
        self.assertTrue(any("not a registered studio role" in e for e in errors))
        self.assertTrue(any("node 'M0': reviewer must be one of" in e for e in errors))

    def test_grade_paths_are_grader_owned(self) -> None:
        c = _contract()
        c["nodes"]["D1"]["criteria"][0]["path"] = "game/src/D1.grade.json"
        self.assertTrue(any("grader-owned" in e for e in dc.validate_contract(self.root, c)))

    def test_paths_must_stay_inside_root(self) -> None:
        c = _contract()
        c["nodes"]["D1"]["criteria"][0]["path"] = "../outside.json"
        self.assertTrue(any("inside the project root" in e for e in dc.validate_contract(self.root, c)))

    def test_add_task_mirrors_formula_and_links_parent(self) -> None:
        updated = dc.add_task(
            self.root, _contract(), parent="D1", node_id="D1.1", title="Tick", what_done_means="Tick function is graded >= 9/10 by an independent grader.",
            owner="game_programmer", reviewer="qa_lead", grade_paths=["game/evidence/D1.grade.json"], handoff_paths=[], artifact_paths=[], commands=["python -m unittest"], by="production_orchestrator",
        )
        self.assertEqual(updated["nodes"]["D1.1"]["level"], "task")
        self.assertEqual(updated["nodes"]["D1.1"]["created_by"], "production_orchestrator")
        self.assertIn("D1.1", dc._child_refs(updated["nodes"]["D1"]))
        self.assertEqual([a["node_id"] for a in dc.ancestry(updated, "D1.1")], ["D1", "M0", "product"])
        self._write_grade(_grade(self.sha))
        res = dc.evaluate_contract(self.root, updated, "D1")
        self.assertEqual(res["done_score"], 0.0)

    def test_add_task_defaults_a_grader_owned_grade(self) -> None:
        updated = dc.add_task(
            self.root, _contract(), parent="D1", node_id="D1.2", title="Docs", what_done_means="Docs exist for the tick function and are linked.",
            owner="game_programmer", reviewer="qa_lead", grade_paths=[], handoff_paths=[], artifact_paths=[ARTIFACT], commands=[], by="qa_lead",
        )
        self.assertEqual(updated["nodes"]["D1.2"]["criteria"][0]["path"], "game/evidence/tasks/D1.2.grade.json")

    def test_add_task_is_grader_only(self) -> None:
        for by in ("game_programmer", ""):
            with self.subTest(by=by), self.assertRaises(ValueError):
                dc.add_task(
                    self.root, _contract(), parent="D1", node_id="D1.3", title="Docs", what_done_means="Docs exist for the tick function and are linked.",
                    owner="game_programmer", reviewer="qa_lead", grade_paths=[], handoff_paths=[], artifact_paths=[], commands=[], by=by,
                )

    def test_handoff_requires_graded_pass_from_a_grader(self) -> None:
        c = _contract()
        c["nodes"]["D1"]["criteria"] = [{"id": "handoff", "type": "handoff", "path": "game/evidence/D1.handoff.json", "describes": "Graded Default-FAIL handoff"}]
        handoff = {"commit_sha": self.sha, "artifacts": [ARTIFACT], "grading_report": _grade(self.sha)}
        (self.root / "game/evidence/D1.handoff.json").write_text(json.dumps(handoff), encoding="utf-8")
        passing = {"valid": True, "verdict": "PASS", "errors": [], "grading_evaluation": {"final_score": 9.5}}
        with mock.patch.object(so, "validate_handoff_payload", return_value=passing) as patched:
            self.assertEqual(dc.evaluate_contract(self.root, c, "D1")["done_score"], 9.5)
            self.assertTrue(patched.call_args.kwargs["require_grading"])
            self.assertEqual(patched.call_args.kwargs["pass_threshold"], dc.DONE_BAR)
            handoff["grading_report"] = _grade(self.sha, reviewer_role="game_director")
            (self.root / "game/evidence/D1.handoff.json").write_text(json.dumps(handoff), encoding="utf-8")
            self.assertEqual(dc.evaluate_contract(self.root, c, "D1")["done_score"], 0.0)
        with mock.patch.object(so, "validate_handoff_payload", return_value={"valid": False, "verdict": "FAIL", "errors": ["exit 1"]}):
            self.assertEqual(dc.evaluate_contract(self.root, c, "D1")["done_score"], 0.0)

    def test_deliver_latches_done_until_owner_rejects(self) -> None:
        c = self._approved(_contract())
        self._write_grade(_grade(self.sha, 9.5))
        record = dc.deliver(self.root, c, "D1", by="qa_lead")
        self.assertEqual(record["status"], "awaiting_owner_review")
        self._write_grade(_grade(self.sha, 4.0))
        latched = dc.evaluate_contract(self.root, c, "D1")
        self.assertEqual((latched["action"], latched["done_score"], latched["latched"]), ("DONE", 9.5, True))
        self.assertEqual(dc.evaluate_contract(self.root, c)["children"][0]["done_score"], 9.5)
        with self.assertRaises(ValueError):
            dc.deliver(self.root, c, "D1", by="qa_lead")
        with self.assertRaises(ValueError):
            dc.owner_review(self.root, "D1", accept=False, note="")
        dc.owner_review(self.root, "D1", accept=False, note="Tick overflows past 2^31")
        reopened = dc.evaluate_contract(self.root, c, "D1")
        self.assertEqual((reopened["action"], reopened["latched"]), ("DISCARD", False))
        self.assertIn("Tick overflows", reopened["next_step"])

    def test_owner_accept_keeps_latch_and_definition_edit_reopens(self) -> None:
        c = self._approved(_contract())
        self._write_grade(_grade(self.sha))
        dc.deliver(self.root, c, "D1", by="production_orchestrator")
        self.assertEqual(dc.owner_review(self.root, "D1", accept=True, note="")["status"], "owner_accepted")
        self.assertTrue(dc.evaluate_contract(self.root, c, "D1")["latched"])
        c["nodes"]["D1"]["what_done_means"] = "The core loop also persists state across sessions, graded >= 9/10."
        self.assertFalse(dc.evaluate_contract(self.root, c, "D1")["latched"])

    def test_adding_subtask_under_delivered_node_keeps_latch(self) -> None:
        c = self._approved(_contract())
        self._write_grade(_grade(self.sha))
        dc.deliver(self.root, c, "D1", by="qa_lead")
        updated = dc.add_task(
            self.root, c, parent="D1", node_id="D1.1", title="Sub-tick",
            what_done_means="Sub-tick helper is written, tested, and graded >= 9/10.",
            owner="game_programmer", reviewer="qa_lead",
            grade_paths=[], handoff_paths=[], artifact_paths=[], commands=[], by="production_orchestrator",
        )
        res = dc.evaluate_contract(self.root, updated, "D1")
        self.assertTrue(res["latched"])
        self.assertEqual(res["action"], "DONE")
        sub = dc.evaluate_contract(self.root, updated, "D1.1")
        self.assertEqual(sub["action"], "NOT_STARTED")

    def test_ci_check_verifies_committed_grades_and_skips_missing(self) -> None:
        c = _contract()
        checked, errors = dc.check_committed_grades(self.root, c)
        self.assertEqual((checked, errors), (0, []))
        self._write_grade(_grade(self.sha, 9.5))
        checked, errors = dc.check_committed_grades(self.root, c)
        self.assertEqual((checked, errors), (1, []))
        self._write_grade(_grade(self.sha, 9.5, reviewer_role="game_director"))
        checked, errors = dc.check_committed_grades(self.root, c)
        self.assertEqual(checked, 1)
        self.assertTrue(any("rejected" in e for e in errors))

    def test_deliver_is_grader_only_and_needs_done(self) -> None:
        c = self._approved(_contract())
        self._write_grade(_grade(self.sha, 8.0))
        with self.assertRaises(ValueError):
            dc.deliver(self.root, c, "D1", by="qa_lead")
        self._write_grade(_grade(self.sha))
        with self.assertRaises(ValueError):
            dc.deliver(self.root, c, "D1", by="systems_designer")

    def test_deliverable_tracks_files_from_evidence_and_trailer_commits(self) -> None:
        (self.root / "game/src/loop.py").write_text("LOOP = 1\n", encoding="utf-8")
        (self.root / "game/src/other.py").write_text("OTHER = 1\n", encoding="utf-8")
        _git(self.root, "add", "game/src/loop.py")
        _git(self.root, "commit", "-qm", "Add loop\n\nDone-Node: D1")
        _git(self.root, "add", "game/src/other.py")
        _git(self.root, "commit", "-qm", "Unrelated\n\nDone-Node: D10")
        self._write_grade(_grade(self.sha))
        record = dc.deliver(self.root, self._approved(_contract()), "D1", by="qa_lead")
        paths = {f["path"]: f["sources"] for f in record["tracked_files"]}
        self.assertIn("graded:grade", paths[ARTIFACT])
        self.assertIn("grade:grade", paths["game/evidence/D1.grade.json"])
        self.assertTrue(any(src.startswith("commit:") for src in paths["game/src/loop.py"]))
        self.assertNotIn("game/src/other.py", paths)
        self.assertIn("game/src/loop.py", dc.format_deliverable_markdown(record))

    def test_profiles_outside_graders_cannot_write_grade_setup(self) -> None:
        (self.root / ".gemini/agents/game_programmer.md").write_text(
            "---\nname: game_programmer\ndescription: Writes code.\nread_only: false\nwrite_globs:\n  - game/**\n---\n", encoding="utf-8"
        )
        errors = dc.check_grade_setup_writers(self.root)
        self.assertTrue(any("game_programmer" in e and "grade.json" in e for e in errors))

    def test_evaluation_is_deterministic(self) -> None:
        self._write_grade(_grade(self.sha, 9.0))
        c = self._approved(_contract())
        first = json.dumps(dc.evaluate_contract(self.root, c), sort_keys=True)
        second = json.dumps(dc.evaluate_contract(self.root, c), sort_keys=True)
        self.assertEqual(first, second)

    def test_cli_approve_requires_owner_flag(self) -> None:
        path = self.root / "contract.json"
        path.write_text(json.dumps(_contract()), encoding="utf-8")
        base = ["--project-root", str(self.root), "--contract", str(path)]
        with mock.patch("builtins.print"):
            self.assertEqual(dc.main([*base, "approve"]), 1)
            self.assertEqual(dc.main([*base, "approve", "--confirm-owner"]), 0)
        self.assertTrue(dc.owner_approval_status(json.loads(path.read_text(encoding="utf-8")))[0])

    def test_cli_deliver_report_review(self) -> None:
        path = self.root / "contract.json"
        path.write_text(json.dumps(self._approved(_contract())), encoding="utf-8")
        base = ["--project-root", str(self.root), "--contract", str(path)]
        self._write_grade(_grade(self.sha))
        with mock.patch("builtins.print") as printed:
            self.assertEqual(dc.main([*base, "deliver", "--node", "D1", "--by", "qa_lead"]), 0)
            self.assertEqual(dc.main([*base, "report"]), 0)
            self.assertIn("Deliverable: `D1`", printed.call_args.args[0])
            self.assertEqual(dc.main([*base, "review", "--node", "D1", "--accept"]), 1)
            self.assertEqual(dc.main([*base, "review", "--node", "D1", "--accept", "--confirm-owner"]), 0)
            self.assertEqual(dc.main([*base, "report"]), 0)
            self.assertEqual(printed.call_args.args[0], "No deliverables awaiting owner review.")

    def test_commit_pin_diagnostics_regular_files_and_dual_metrics(self) -> None:
        self.assertIn("7-40 hex", dc._commit_pin_error(self.root, "not-a-hex-sha!") or "")
        cache: dict[tuple[str, ...], int] = {}
        with mock.patch("scripts.done_delivery_gates.subprocess.run", side_effect=[
            subprocess.CompletedProcess(["git"], 1, "", ""),
            subprocess.CompletedProcess(["git"], 128, "", "fatal: bad object"),
            subprocess.TimeoutExpired(["git"], 60),
            subprocess.CompletedProcess(["git"], 0, "", ""),
        ]):
            self.assertIn("not an ancestor", dc._commit_pin_error(self.root, self.sha, git_cache=cache) or "")
            self.assertEqual(cache, {})
            self.assertIn("exit 128", dc._commit_pin_error(self.root, self.sha, git_cache=cache) or "")
            self.assertEqual(cache, {})
            self.assertIn("timed out", dc._commit_pin_error(self.root, self.sha, git_cache=cache) or "")
            self.assertEqual(cache, {})
            self.assertIsNone(dc._commit_pin_error(self.root, self.sha, git_cache=cache))
            self.assertEqual(len(cache), 1)
        (self.root / "game/src/empty_dir").mkdir(parents=True, exist_ok=True)
        self.assertFalse(dc.is_regular_nonempty_in_root(self.root, "game/src/empty_dir"))
        c = _contract()
        c["nodes"]["D1"]["title"] = "Core loop — α"
        c["nodes"]["D1"]["hero_proof_paths"] = ["game/src/empty_dir"]
        self._write_grade(_grade(self.sha, 9.5))
        res = dc.evaluate_contract(self.root, c)
        dm = res["dual_metrics"]
        self.assertEqual((dm["strict_done_count"], dm["total_nodes"]), (0, 3))
        self.assertGreater(dm["rubric_mean"], 0.0)
        self.assertGreaterEqual(dm["external_blocker_count"], 2)
        self.assertIn("Dual-Metric Progress", dc.format_evaluation_markdown(res))
        self.assertIn("— α", json.dumps(res, ensure_ascii=False))


class DoneContractStudioTest(unittest.TestCase):
    def test_studio_contract_validates_and_docs_are_in_sync(self) -> None:
        self.assertEqual(dc.audit_repository(REPO_ROOT), [])
        self.assertTrue(dc.ci_check(REPO_ROOT, dc.load_contract(REPO_ROOT))["valid"])

    def test_template_is_not_done(self) -> None:
        res = dc.evaluate_contract(REPO_ROOT, dc.load_contract(REPO_ROOT))
        self.assertTrue(res["valid"])
        self.assertNotEqual(res["action"], "DONE")

    def test_every_workboard_card_is_a_node(self) -> None:
        contract = dc.load_contract(REPO_ROOT)
        for card in ("D1", "D2", "D3", "P1", "P2", "V1"):
            self.assertEqual(contract["nodes"][card]["level"], "card")

    def test_brief_embeds_done_anchor(self) -> None:
        brief = so.build_delegation_brief(REPO_ROOT, "systems_designer", "Write the core loop spec", done_node="D1")
        anchor = brief["part_4_acceptance_and_oracles"]["done_contract"]
        self.assertEqual(anchor["node_id"], "D1")
        self.assertEqual([a["node_id"] for a in anchor["ancestry"]], ["M0", "product"])
        self.assertEqual(brief["part_5_context_quarantine_and_output"]["default_fail_handoff_template"]["done_node_id"], "D1")
        self.assertEqual(anchor["commit_trailer"], "Done-Node: D1")
        self.assertIn(">= 9.0", anchor["done_rule"])

    def test_brief_without_anchor_demands_one(self) -> None:
        brief = so.build_delegation_brief(REPO_ROOT, "systems_designer", "Write the core loop spec")
        self.assertEqual(brief["part_4_acceptance_and_oracles"]["done_contract"]["status"], "unanchored")

    def test_brief_rejects_unknown_done_node(self) -> None:
        with self.assertRaises(ValueError):
            so.build_delegation_brief(REPO_ROOT, "systems_designer", "Write the core loop spec", done_node="NOPE")

    def test_handoff_done_node_checks(self) -> None:
        payload = {"handoff_id": "h1", "from_role": "systems_designer", "to_role": "qa_lead", "commit_sha": "abcdef1", "artifacts": [], "checks_run": [{"command": "x", "exit_code": 1}], "verdict": "FAIL"}
        res = so.validate_handoff_payload(REPO_ROOT, {**payload, "done_node_id": "NOPE"})
        self.assertTrue(any("done_node_id 'NOPE'" in e for e in res["errors"]))
        res = so.validate_handoff_payload(REPO_ROOT, payload, require_done_node=True)
        self.assertTrue(any("--require-done-node" in e for e in res["errors"]))
        self.assertTrue(so.validate_handoff_payload(REPO_ROOT, {**payload, "done_node_id": "D1"}, require_done_node=True)["valid"])


if __name__ == "__main__":
    unittest.main()
