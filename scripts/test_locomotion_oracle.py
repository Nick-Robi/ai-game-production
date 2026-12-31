from __future__ import annotations

import contextlib
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import locomotion_oracle as lo


def _clean_walk_clip(n: int = 30, fps: float = 60.0) -> dict[str, object]:
    frames = []
    for i in range(n):
        phase = 2.0 * math.pi * i / float(n)
        left_contact = i < n // 2 + 2
        right_contact = i >= n // 2 - 2
        ly = 0.0005 if left_contact else 0.0005 + 0.08 * math.sin(math.pi * (i - n // 2) / max(1, n // 2))
        ry = 0.0005 if right_contact else 0.0005 + 0.08 * math.sin(math.pi * i / max(1, n // 2))
        lx = -0.10
        lz = 0.0 if left_contact else 0.20 * ((i - n // 2) / max(1, n // 2))
        rx = 0.10
        rz = 0.20 if right_contact else 0.20 * (i / max(1, n // 2))
        knee_l = 30.0 - 22.0 * math.cos(phase)
        knee_r = 30.0 + 22.0 * math.cos(phase)
        frames.append({
            "feet": {
                "left": {"heel": [lx, ly, lz], "ball": [lx, ly, lz + 0.12]},
                "right": {"heel": [rx, ry, rz], "ball": [rx, ry, rz + 0.12]},
            },
            "planted": {"left": left_contact, "right": right_contact},
            "knee_bend_deg": {"left": knee_l, "right": knee_r},
            "grf_y_bw": 1.0,
        })
    return {"move": "walk", "fps": fps, "ground": {"floor": 0.0}, "frames": frames}


def _quat_y(deg: float) -> list[float]:
    rad = math.radians(deg) * 0.5
    return [0.0, math.sin(rad), 0.0, math.cos(rad)]


def _smooth_transition_pair() -> tuple[dict[str, object], dict[str, object]]:
    src_frames = []
    for k in range(4):
        z = k * 0.02
        src_frames.append({
            "root_pos": [0.0, 0.0, z],
            "joints": {"Hips": [0.0, 0.95, z], "LeftFoot": [-0.1, 0.05 + k * 0.002, z + 0.05]},
            "rotations": {"Hips": _quat_y(k * 0.4), "LeftFoot": _quat_y(k * 0.2)},
        })
    tgt_frames = []
    for k in range(4):
        m = k + 3
        z = m * 0.02
        tgt_frames.append({
            "root_pos": [0.0, 0.0, z],
            "joints": {"Hips": [0.0, 0.95, z], "LeftFoot": [-0.1, 0.05 + m * 0.002, z + 0.05]},
            "rotations": {"Hips": _quat_y(m * 0.4), "LeftFoot": _quat_y(m * 0.2)},
        })
    return {"frames": src_frames}, {"frames": tgt_frames}


class LocomotionOracleTests(unittest.TestCase):
    def test_clean_walk_clip_passes_all_checks(self) -> None:
        clip = _clean_walk_clip()
        res = lo.audit_clip(clip)
        self.assertEqual(res["verdict"], "PASS", res["failures"])
        self.assertLessEqual(res["metrics"]["max_slide_cm"], 1.0)
        self.assertLessEqual(res["metrics"]["max_sink_mm"], 2.0)
        self.assertLessEqual(res["metrics"]["max_float_mm"], 2.0)
        self.assertLessEqual(res["metrics"]["max_knee_delta_deg"], lo.fukuchi_knee_ceiling_deg("walk"))

    def test_planted_foot_slide_fault_fails(self) -> None:
        clip = _clean_walk_clip()
        for i in range(10):
            clip["frames"][i]["feet"]["left"]["heel"][2] = i * 0.0035
        res = lo.audit_clip(clip)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertGreater(res["metrics"]["max_slide_cm"], 1.0)
        self.assertTrue(any(f.startswith("foot_slide_cm:") for f in res["failures"]))

    def test_planted_ground_sink_and_float_faults_fail(self) -> None:
        sunk = _clean_walk_clip()
        sunk["frames"][5]["feet"]["left"]["heel"][1] = -0.008
        res_sink = lo.audit_clip(sunk)
        self.assertEqual(res_sink["verdict"], "FAIL")
        self.assertGreater(res_sink["metrics"]["max_sink_mm"], 2.0)
        self.assertTrue(any(f.startswith("ground_sink_mm:") for f in res_sink["failures"]))

        floating = _clean_walk_clip()
        for f in floating["frames"]:
            f["feet"]["left"]["heel"][1] = 0.012
            f["feet"]["left"]["ball"][1] = 0.012
            f["feet"]["right"]["heel"][1] = 0.012
            f["feet"]["right"]["ball"][1] = 0.012
        res_flt = lo.audit_clip(floating)
        self.assertEqual(res_flt["verdict"], "FAIL")
        self.assertGreater(res_flt["metrics"]["max_float_mm"], 2.0)
        self.assertGreater(res_flt["metrics"]["airborne_samples"], 0)

    def test_planted_fukuchi_knee_pop_fault_fails(self) -> None:
        popped = _clean_walk_clip()
        popped["frames"][10]["knee_bend_deg"]["left"] = 12.0
        popped["frames"][11]["knee_bend_deg"]["left"] = 0.0
        popped["frames"][12]["knee_bend_deg"]["left"] = 12.0
        res = lo.audit_clip(popped)
        self.assertEqual(res["verdict"], "FAIL")
        self.assertGreater(res["metrics"]["max_knee_delta_deg"], lo.fukuchi_knee_ceiling_deg("walk"))
        self.assertTrue(any(f.startswith("knee_bend_speed_deg:") for f in res["failures"]))

    def test_knee_bend_computed_from_3d_joints_and_stair_ceiling(self) -> None:
        frames = []
        for i in range(6):
            ang = math.radians(15.0 + i * 2.0)
            frames.append({
                "feet": {"left": [0.0, 0.0, 0.0], "right": [0.2, 0.0, 0.0]},
                "joints": {
                    "LeftUpperLeg": [0.0, 0.9, 0.0],
                    "LeftLowerLeg": [0.0, 0.5, 0.0],
                    "LeftFoot": [0.0, 0.5 - 0.4 * math.cos(ang), -0.4 * math.sin(ang)],
                    "RightUpperLeg": [0.2, 0.9, 0.0],
                    "RightLowerLeg": [0.2, 0.5, 0.0],
                    "RightFoot": [0.2, 0.1, 0.0],
                },
            })
        res = lo.audit_clip({"move": "stairs", "fps": 60.0, "frames": frames})
        self.assertEqual(res["verdict"], "PASS", res["failures"])
        self.assertAlmostEqual(res["metrics"]["knee_ceiling_deg"], round(10.04 * 1.25, 4))

    def test_transition_clean_and_planted_half_frame_seam_faults(self) -> None:
        src, tgt = _smooth_transition_pair()
        ok = lo.audit_transition(src, tgt)
        self.assertEqual(ok["verdict"], "PASS", ok["failures"])
        self.assertLessEqual(ok["metrics"]["seam_pos_mm"], 1.0)
        self.assertLessEqual(ok["metrics"]["half_frame_pos_mm"], 1.0)
        self.assertLessEqual(ok["metrics"]["seam_rot_deg"], 0.5)
        self.assertLessEqual(ok["metrics"]["half_frame_rot_deg"], 0.5)

        bad_half_src, bad_half_tgt = _smooth_transition_pair()
        bad_half_tgt["frames"][1]["joints"]["LeftFoot"][1] += 0.008
        bad_half_tgt["frames"][1]["rotations"]["Hips"] = _quat_y(4.5)
        fail = lo.audit_transition(bad_half_src, bad_half_tgt)
        self.assertEqual(fail["verdict"], "FAIL")
        self.assertAlmostEqual(fail["metrics"]["seam_pos_mm"], 0.0)
        self.assertGreater(fail["metrics"]["half_frame_pos_mm"], 1.0)
        self.assertGreater(fail["metrics"]["half_frame_rot_deg"], 0.5)

    def test_cli_exit_codes_and_out_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clip_p = root / "walk.json"
            out_p = root / "out.json"
            clip_p.write_text(json.dumps(_clean_walk_clip()), encoding="utf-8")
            src, tgt = _smooth_transition_pair()
            src_p, tgt_p = root / "src.json", root / "tgt.json"
            src_p.write_text(json.dumps(src), encoding="utf-8")
            tgt_p.write_text(json.dumps(tgt), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(lo.main(["audit-clip", str(clip_p), "--out-json", str(out_p)]), 0)
                self.assertEqual(lo.main(["audit-transition", str(src_p), str(tgt_p)]), 0)
            self.assertEqual(json.loads(out_p.read_text(encoding="utf-8"))["verdict"], "PASS")

            bad = _clean_walk_clip()
            bad["frames"][4]["feet"]["left"]["heel"][1] = -0.015
            bad_p = root / "bad.json"
            bad_p.write_text(json.dumps(bad), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(lo.main(["audit-clip", str(bad_p)]), 1)


if __name__ == "__main__":
    unittest.main()
