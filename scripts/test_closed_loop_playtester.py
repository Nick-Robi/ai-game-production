#!/usr/bin/env python3
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts import agent_memory as am
from scripts import closed_loop_playtester as clp
from scripts import gameplay_benchmark_ext as gbe


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = clp.main(argv)
    return code, buf.getvalue()


class ClosedLoopPlaytesterTests(unittest.TestCase):
    def test_fault_injection_self_test_catches_all_6_faults(self) -> None:
        report = gbe.run_fault_injection_suite()
        self.assertTrue(report["passed"], report)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["failed_checks"], [])
        self.assertEqual(len(report["checks"]), 7)

    def test_six_point_health_potion_oracle_fails_on_missing_feedback_or_reload_loss(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f40 = gbe.write_hud_frame_png(root / "f40.png", hp_fill_ratio=0.40)
            f80 = gbe.write_hud_frame_png(root / "f80.png", hp_fill_ratio=0.80)
            before = {"hp": 40, "max_hp": 100, "potions": 3}
            after = {"hp": 80, "max_hp": 100, "potions": 2}

            no_fb = clp.verify_health_potion_oracle(
                before_state=before, after_state=after, reloaded_state=dict(after),
                before_frame=f40, after_frame=f80, reloaded_frame=f80,
                hud_spec=gbe.DEFAULT_HUD_SPEC, feedback_events=[],
            )
            self.assertFalse(no_fb["passed"])
            self.assertIn("4_feedback_occurred", no_fb["failed_points"])

            late_fb = clp.verify_health_potion_oracle(
                before_state=before, after_state=after, reloaded_state=dict(after),
                before_frame=f40, after_frame=f80, reloaded_frame=f80,
                hud_spec=gbe.DEFAULT_HUD_SPEC, feedback_events=[{"kind": "animation", "latency_frames": 9}],
            )
            self.assertFalse(late_fb["passed"])
            self.assertIn("4_feedback_occurred", late_fb["failed_points"])

            no_inv_drop = clp.verify_health_potion_oracle(
                before_state=before, after_state={"hp": 80, "max_hp": 100, "potions": 3},
                reloaded_state={"hp": 80, "max_hp": 100, "potions": 3},
                before_frame=f40, after_frame=f80, reloaded_frame=f80,
                hud_spec=gbe.DEFAULT_HUD_SPEC, feedback_events=[{"kind": "sfx", "latency_frames": 1}],
            )
            self.assertFalse(no_inv_drop["passed"])
            self.assertIn("1_inventory_decreased", no_inv_drop["failed_points"])

            unsettled = clp.verify_health_potion_oracle(
                before_state=before, after_state={**after, "animations": ["hpBarPulse"]},
                reloaded_state=dict(after), before_frame=f40, after_frame=f80, reloaded_frame=f80,
                hud_spec=gbe.DEFAULT_HUD_SPEC, feedback_events=[{"kind": "sfx", "latency_frames": 1}],
            )
            self.assertFalse(unsettled["passed"])
            self.assertIn("3_hud_bar_visibly_updated", unsettled["failed_points"])

    def test_detects_action_history_overrides_vision(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f_clear = gbe.write_hud_frame_png(root / "clear.png", hp_fill_ratio=0.9, obstacle=False)
            f_obs = gbe.write_hud_frame_png(root / "obs.png", hp_fill_ratio=0.9, obstacle=True)
            store = root / "mem.json"
            steps = [
                {"step": 0, "action": "dash", "frame_path": str(f_clear), "progressed": True, "state": {"hp": 90, "max_hp": 100}},
                {"step": 1, "action": "dash", "frame_path": str(f_obs), "progressed": False, "state": {"hp": 90, "max_hp": 100}},
                {"step": 2, "action": "dash", "frame_path": str(f_obs), "progressed": False, "state": {"hp": 90, "max_hp": 100}},
                {"step": 3, "action": "dash", "frame_path": str(f_obs), "progressed": False, "state": {"hp": 90, "max_hp": 100}},
            ]
            ep = clp.run_closed_loop_episode(
                objective="cross_bridge", steps=steps, hud_spec=gbe.DEFAULT_HUD_SPEC,
                stall_threshold=10, memory_store=store, commit_sha="a92a8c8", build_id="b-1",
                scope="studio.qa.closed_loop", now="2026-12-25T00:00:00Z",
            )
            self.assertFalse(ep["passed"])
            self.assertTrue(ep["vision_audit"]["action_history_overrides_vision"])
            self.assertTrue(any("action_history_overrides_vision" in f for f in ep["faults"]))
            self.assertEqual(ep["receipts_recorded"], 4)
            audit = am.audit_store(store, current_commit_sha="a92a8c8", now="2026-12-25T01:00:00Z")
            self.assertTrue(audit["valid"], audit)

    def test_delta_minimization_shrinks_long_tape_under_10s(self) -> None:
        long_tape = [{"step": i, "action": "walk", "fault": "none"} for i in range(250)]
        long_tape[180]["fault"] = "softlock"
        long_tape[181]["fault"] = "softlock"
        res = clp.delta_minimize_tape(
            long_tape, lambda cand: sum(1 for x in cand if x["fault"] == "softlock") >= 2,
            max_duration_s=10.0, tick_hz=10.0,
        )
        self.assertTrue(res["reproduced"])
        self.assertTrue(res["deterministic_retest"])
        self.assertTrue(res["within_budget"])
        self.assertEqual(res["minimized_steps"], 2)
        self.assertLessEqual(res["minimized_duration_s"], 10.0)

    def test_unigamebench_and_decoupled_4_stage_scoring(self) -> None:
        ok_traj = clp.evaluate_unigamebench_trajectory(["a", "b", "c"], ["x", "a", "b", "y", "c"])
        self.assertTrue(ok_traj["passed"])
        self.assertEqual(ok_traj["completion_ratio"], 1.0)

        bad_traj = clp.evaluate_unigamebench_trajectory(["a", "b", "c"], ["a", "c"])
        self.assertFalse(bad_traj["passed"])
        self.assertEqual(bad_traj["missing"], ["b", "c"])

        masked = clp.score_gamefactory_4_stage(
            {"greybox": 0.95, "asset_creation": 0.99, "integration": 0.92, "playtesting": 0.40}, pass_floor=0.75,
        )
        self.assertFalse(masked["passed"])
        self.assertEqual(masked["failing_stages"], ["playtesting"])
        self.assertEqual(masked["decisive_min_score"], 0.4)

    def test_cli_subcommands(self) -> None:
        code, out = _run_cli(["self-test", "--format", "json"])
        self.assertEqual(code, 0, out)
        self.assertTrue(json.loads(out)["passed"])

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f40 = gbe.write_hud_frame_png(root / "f40.png", hp_fill_ratio=0.40)
            f80 = gbe.write_hud_frame_png(root / "f80.png", hp_fill_ratio=0.80)
            spec = root / "potion.json"
            spec.write_text(
                json.dumps({
                    "before_state": {"hp": 40, "max_hp": 100, "potions": 2},
                    "after_state": {"hp": 80, "max_hp": 100, "potions": 1},
                    "reloaded_state": {"hp": 80, "max_hp": 100, "potions": 1},
                    "before_frame": str(f40), "after_frame": str(f80), "reloaded_frame": str(f80),
                    "hud_spec": gbe.DEFAULT_HUD_SPEC,
                    "feedback_events": [{"kind": "animation", "latency_frames": 1}],
                }),
                encoding="utf-8",
            )
            c1, o1 = _run_cli(["run-potion-oracle", "--spec", str(spec)])
            self.assertEqual(c1, 0, o1)
            self.assertTrue(json.loads(o1)["passed"])

            tape_file = root / "tape.json"
            tape_data = [{"step": i, "fault": "trap" if i == 90 else ""} for i in range(150)]
            tape_file.write_text(json.dumps({"tape": tape_data}), encoding="utf-8")
            c2, o2 = _run_cli(["minimize-tape", "--tape", str(tape_file), "--target-fault", "trap"])
            self.assertEqual(c2, 0, o2)
            self.assertEqual(json.loads(o2)["minimized_steps"], 1)

            stage_file = root / "stages.json"
            stage_file.write_text(
                json.dumps({"stages": {"greybox": 0.9, "asset_creation": 0.9, "integration": 0.9, "playtesting": 0.5}}),
                encoding="utf-8",
            )
            c3, o3 = _run_cli(["score-stages", "--report", str(stage_file), "--format", "markdown"])
            self.assertEqual(c3, 1)
            self.assertIn("FAIL", o3)


if __name__ == "__main__":
    unittest.main()
