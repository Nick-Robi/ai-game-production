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

from scripts import gameplay_benchmark_ext as gbe
from scripts import gameplay_perception as gp


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = gp.main(argv)
    return code, buf.getvalue()


def _write_ppm_p6(path: Path, width: int, height: int, fill_ratio: float) -> Path:
    bx, by, bw, bh = gbe.HUD_BAR_ROI
    filled_cols = int(round(fill_ratio * bw))
    buf = bytearray()
    for y in range(height):
        for x in range(width):
            if bx <= x < bx + bw and by <= y < by + bh:
                rgb = gbe.HUD_FILL_RGB if (x - bx < filled_cols) else gbe.HUD_BG_RGB
            else:
                rgb = (40 + (x % 20), 60 + (y % 20), 90)
            buf.extend(rgb)
    header = f"P6\n{width} {height}\n255\n".encode("ascii")
    path.write_bytes(header + bytes(buf))
    return path


class GameplayPerceptionTests(unittest.TestCase):
    def test_hud_parity_png_and_ppm_pass_across_fill_levels(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for hp in (0, 25, 50, 75, 100):
                png = gbe.write_hud_frame_png(root / f"hp_{hp}.png", hp_fill_ratio=hp / 100.0)
                res = gp.audit_hud_parity(png, {"hp": hp, "max_hp": 100}, gbe.DEFAULT_HUD_SPEC)
                self.assertTrue(res["passed"], res)
                self.assertEqual(res["verdict"], "PASS")
                self.assertAlmostEqual(res["checks"][0]["observed_ratio"], hp / 100.0, delta=0.02)

            ppm = _write_ppm_p6(root / "hp_60.ppm", 96, 48, 0.60)
            ppm_res = gp.audit_hud_parity(ppm, {"hp": 60, "max_hp": 100}, gbe.DEFAULT_HUD_SPEC)
            self.assertTrue(ppm_res["passed"], ppm_res)

    def test_rest_state_settlement_flags_unsettled_entrance_and_tween_animations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f80 = gbe.write_hud_frame_png(root / "hp80.png", hp_fill_ratio=0.80)

            mid_tween = gp.audit_hud_parity(
                f80,
                {"hp": 80, "max_hp": 100, "animations": [{"animationName": "awardRise", "playState": "running"}]},
                gbe.DEFAULT_HUD_SPEC,
            )
            self.assertFalse(mid_tween["passed"])
            self.assertFalse(mid_tween["rest_state_check"]["settled"])
            self.assertTrue(any("ui_not_settled:active_animation:awardRise:running" in e for e in mid_tween["errors"]))

            explicit_unsettled = gp.audit_hud_parity(
                f80, {"hp": 80, "max_hp": 100, "ui_settled": False}, gbe.DEFAULT_HUD_SPEC,
            )
            self.assertFalse(explicit_unsettled["passed"])
            self.assertIn("ui_not_settled:explicit_unsettled_state", explicit_unsettled["errors"])

            missing_proof = gp.audit_hud_parity(
                f80, {"hp": 80, "max_hp": 100}, gbe.DEFAULT_HUD_SPEC, require_settled=True,
            )
            self.assertFalse(missing_proof["passed"])
            self.assertIn("ui_not_settled:missing_settlement_proof", missing_proof["errors"])

            settled_ok = gp.audit_hud_parity(
                f80,
                {"hp": 80, "max_hp": 100, "ui_settled": True, "animations": [{"animationName": "awardRise", "playState": "finished"}]},
                gbe.DEFAULT_HUD_SPEC,
                require_settled=True,
            )
            self.assertTrue(settled_ok["passed"], settled_ok)
            self.assertTrue(settled_ok["rest_state_check"]["settled"])

    def test_potion_stale_hud_detected_despite_valid_hp_math(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            stale_frame = gbe.write_hud_frame_png(root / "stale_hp40.png", hp_fill_ratio=0.40)
            res = gp.audit_hud_parity(stale_frame, {"hp": 80, "max_hp": 100}, gbe.DEFAULT_HUD_SPEC)
            self.assertFalse(res["passed"])
            self.assertEqual(res["verdict"], "FAIL")
            self.assertEqual(len(res["mismatches"]), 1)
            self.assertTrue(any("hud_parity_mismatch:health" in e for e in res["errors"]))

            zero_frame = gbe.write_hud_frame_png(root / "zero_hp.png", hp_fill_ratio=0.0)
            res_zero = gp.audit_hud_parity(zero_frame, {"hp": 100, "max_hp": 100}, gbe.DEFAULT_HUD_SPEC)
            self.assertFalse(res_zero["passed"])
            self.assertEqual(res_zero["verdict"], "FAIL")

    def test_blank_and_magenta_frames_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            blank = gbe.write_hud_frame_png(root / "blank.png", blank=True)
            res_blank = gp.audit_hud_parity(blank, {"hp": 0, "max_hp": 100}, gbe.DEFAULT_HUD_SPEC)
            self.assertFalse(res_blank["passed"])
            self.assertIn("frame_rejected:uniform_or_blank_frame", res_blank["errors"])

            magenta = gbe.write_hud_frame_png(root / "magenta.png", hp_fill_ratio=0.5, room_color=(255, 0, 255))
            res_mag = gp.audit_hud_parity(magenta, {"hp": 50, "max_hp": 100}, gbe.DEFAULT_HUD_SPEC)
            self.assertFalse(res_mag["passed"])
            self.assertIn("frame_rejected:missing_shader_magenta_frame", res_mag["errors"])

    def test_detect_stale_vision_and_action_history_overrides_vision(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f_clear = gbe.write_hud_frame_png(root / "clear.png", hp_fill_ratio=0.8, obstacle=False)
            f_obs = gbe.write_hud_frame_png(root / "obs.png", hp_fill_ratio=0.8, obstacle=True)

            adaptive_trace = [
                {"step": 0, "action": "move_right", "frame_path": str(f_clear)},
                {"step": 1, "action": "move_right", "frame_path": str(f_clear)},
                {"step": 2, "action": "jump_over", "frame_path": str(f_obs)},
                {"step": 3, "action": "move_right", "frame_path": str(f_clear)},
            ]
            ok_res = gp.detect_stale_vision(adaptive_trace)
            self.assertTrue(ok_res["passed"], ok_res)
            self.assertFalse(ok_res["action_history_overrides_vision"])

            blind_trace = [
                {"step": 0, "action": "move_right", "frame_path": str(f_clear)},
                {"step": 1, "action": "move_right", "frame_path": str(f_obs)},
                {"step": 2, "action": "move_right", "frame_path": str(f_obs)},
                {"step": 3, "action": "move_right", "frame_path": str(f_obs)},
            ]
            bad_res = gp.detect_stale_vision(blind_trace)
            self.assertFalse(bad_res["passed"])
            self.assertTrue(bad_res["action_history_overrides_vision"])
            self.assertEqual(len(bad_res["override_incidents"]), 1)

            stale_obs_trace = [
                {"step": 0, "action": "look", "frame_hash": "aaa111", "visual_delta": 0.0},
                {"step": 1, "action": "use", "frame_hash": "bbb222", "observation_hash": "outdated_hash", "visual_delta": 0.0},
            ]
            stale_res = gp.detect_stale_vision(stale_obs_trace)
            self.assertFalse(stale_res["passed"])
            self.assertEqual(len(stale_res["stale_observation_events"]), 1)
            self.assertFalse(gp.detect_stale_vision([])["passed"])

    def test_audit_revisit_consistency_and_drift_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            before = gbe.write_hud_frame_png(root / "before.png", hp_fill_ratio=0.8, landmark_color=(210, 180, 60))
            same = gbe.write_hud_frame_png(root / "same.png", hp_fill_ratio=0.8, landmark_color=(210, 180, 60))
            morphed = gbe.write_hud_frame_png(root / "morphed.png", hp_fill_ratio=0.8, landmark_color=(20, 40, 240))
            state_ok = {"landmarks": {"bell_tower": "standing"}, "persistent_flags": {"gate_open": True}, "removed_objects": ["key_01"], "active_objects": ["guard"]}

            res_ok = gp.audit_revisit(before, same, state_ok, state_ok, landmark_rois={"tower": gbe.LANDMARK_ROI})
            self.assertTrue(res_ok["passed"], res_ok)

            state_bad = {"landmarks": {"bell_tower": "missing"}, "persistent_flags": {"gate_open": False}, "active_objects": ["key_01"]}
            res_bad = gp.audit_revisit(before, morphed, state_ok, state_bad, landmark_rois={"tower": gbe.LANDMARK_ROI})
            self.assertFalse(res_bad["passed"])
            joined = "\n".join(res_bad["errors"])
            self.assertIn("revisit_landmark_visual_drift:tower", joined)
            self.assertIn("revisit_landmark_state_drift:bell_tower", joined)
            self.assertIn("revisit_persistent_flag_reset:gate_open", joined)
            self.assertIn("revisit_object_resurrected:key_01", joined)

    def test_cli_subcommands_json_and_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f80 = gbe.write_hud_frame_png(root / "f80.png", hp_fill_ratio=0.80)
            st, sp, tr = root / "state.json", root / "spec.json", root / "trace.json"
            st.write_text(json.dumps({"hp": 80, "max_hp": 100, "ui_settled": True, "landmarks": {"a": 1}, "persistent_flags": {"d": True}}), encoding="utf-8")
            sp.write_text(json.dumps(gbe.DEFAULT_HUD_SPEC), encoding="utf-8")
            tr.write_text(json.dumps({"events": [{"step": 0, "action": "idle", "frame_path": str(f80)}]}), encoding="utf-8")

            c1, out1 = _run_cli(["audit-hud-parity", "--frame", str(f80), "--state", str(st), "--spec", str(sp), "--require-settled"])
            self.assertEqual(c1, 0)
            self.assertEqual(json.loads(out1)["verdict"], "PASS")

            c2, out2 = _run_cli(["detect-stale-vision", "--trace", str(tr), "--format", "markdown"])
            self.assertEqual(c2, 0)
            self.assertIn("PASS", out2)

            c3, out3 = _run_cli(["audit-revisit", "--before-frame", str(f80), "--after-frame", str(f80), "--before-state", str(st), "--after-state", str(st)])
            self.assertEqual(c3, 0)
            self.assertTrue(json.loads(out3)["passed"])


if __name__ == "__main__":
    unittest.main()
