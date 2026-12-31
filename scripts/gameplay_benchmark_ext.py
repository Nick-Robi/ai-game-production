#!/usr/bin/env python3
from __future__ import annotations

import struct
import sys
import tempfile
import zlib
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import closed_loop_playtester as clp
from scripts import gameplay_perception as gp

HUD_BAR_ROI = [8, 6, 80, 8]
HUD_FILL_RGB = [40, 210, 80]
HUD_BG_RGB = [30, 30, 36]
LANDMARK_ROI = [60, 18, 20, 20]
DEFAULT_HUD_SPEC: dict[str, Any] = {
    "backend": "software_rasterizer",
    "bars": [
        {
            "name": "health",
            "roi": HUD_BAR_ROI,
            "value_key": "hp",
            "max_key": "max_hp",
            "fill_rgb": HUD_FILL_RGB,
            "bg_rgb": HUD_BG_RGB,
        }
    ],
}


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_hud_frame_png(
    path: Path,
    *,
    width: int = 96,
    height: int = 48,
    hp_fill_ratio: float = 1.0,
    room_color: tuple[int, int, int] = (45, 70, 95),
    landmark_color: tuple[int, int, int] = (210, 180, 60),
    obstacle: bool = False,
    blank: bool = False,
) -> Path:
    bx, by, bw, bh = HUD_BAR_ROI
    lx, ly, lw, lh = LANDMARK_ROI
    filled_cols = max(0, min(bw, int(round(max(0.0, min(1.0, hp_fill_ratio)) * bw))))
    rows: list[bytes] = []
    for y in range(height):
        row = bytearray([0])
        for x in range(width):
            if blank:
                r, g, b = 0, 0, 0
            elif bx <= x < bx + bw and by <= y < by + bh:
                if x - bx < filled_cols:
                    r, g, b = HUD_FILL_RGB[0], HUD_FILL_RGB[1], HUD_FILL_RGB[2]
                else:
                    r, g, b = HUD_BG_RGB[0], HUD_BG_RGB[1], HUD_BG_RGB[2]
            elif obstacle and 24 <= x < 52 and 16 <= y < 44:
                r, g, b = 220, 45, 45
            elif lx <= x < lx + lw and ly <= y < ly + lh:
                r, g, b = landmark_color
            else:
                r = min(255, room_color[0] + (x % 16))
                g = min(255, room_color[1] + (y % 16))
                b = min(255, room_color[2] + ((x + y) % 16))
            row.extend((r, g, b))
        rows.append(bytes(row))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", zlib.compress(b"".join(rows))) + _png_chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return path


def run_fault_injection_suite() -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="gameplay-bench-") as tmp_dir:
        root = Path(tmp_dir)
        f40 = write_hud_frame_png(root / "hp40.png", hp_fill_ratio=0.40)
        f80 = write_hud_frame_png(root / "hp80.png", hp_fill_ratio=0.80)
        f_obs = write_hud_frame_png(root / "obs.png", hp_fill_ratio=0.80, obstacle=True)
        f_drift = write_hud_frame_png(root / "drift.png", hp_fill_ratio=0.80, landmark_color=(20, 200, 220))
        mem_store = root / "memory.json"

        before_state = {"hp": 40, "max_hp": 100, "potions": 3, "ui_settled": True}
        after_state = {"hp": 80, "max_hp": 100, "potions": 2, "ui_settled": True}
        feedback = [{"kind": "potion_feedback", "latency_frames": 1}]

        golden_potion = clp.verify_health_potion_oracle(
            before_state=before_state, after_state=after_state, reloaded_state=dict(after_state),
            before_frame=f40, after_frame=f80, reloaded_frame=f80,
            hud_spec=DEFAULT_HUD_SPEC, feedback_events=feedback,
        )
        golden_revisit = gp.audit_revisit(
            f80, f80,
            {"landmarks": {"shrine": "intact"}, "persistent_flags": {"door_north_opened": True}, "removed_objects": ["chest_01"]},
            {"landmarks": {"shrine": "intact"}, "persistent_flags": {"door_north_opened": True}, "active_objects": ["npc_guide"]},
            landmark_rois={"shrine": LANDMARK_ROI},
        )
        golden_traj = clp.evaluate_unigamebench_trajectory(
            ["pickup_potion", "drink_potion", "hud_updated", "save_reload_persisted"],
            ["pickup_potion", "drink_potion", "hud_updated", "save_reload_persisted"],
        )
        golden_stages = clp.score_gamefactory_4_stage(
            {"greybox": 0.9, "asset_creation": 0.88, "integration": 0.85, "playtesting": 0.92}
        )
        golden_ok = all(x["passed"] for x in (golden_potion, golden_revisit, golden_traj, golden_stages))

        softlock_steps = [{"step": i, "action": "move_north", "progressed": i < 120, "state": {"hp": 80, "max_hp": 100}} for i in range(140)]
        fault_1 = clp.run_closed_loop_episode(
            objective="clear_dungeon", steps=softlock_steps, stall_threshold=8,
            tick_hz=10.0, max_repro_seconds=10.0, memory_store=mem_store,
        )
        caught_1 = bool(
            not fault_1["passed"]
            and fault_1["softlock_detected"]
            and fault_1["minimized_repro"] is not None
            and fault_1["minimized_repro"]["within_budget"]
            and fault_1["minimized_repro"]["deterministic_retest"]
        )

        fault_2 = clp.verify_health_potion_oracle(
            before_state=before_state, after_state=after_state, reloaded_state=dict(after_state),
            before_frame=f40, after_frame=f40, reloaded_frame=f40,
            hud_spec=DEFAULT_HUD_SPEC, feedback_events=feedback,
        )
        caught_2 = bool(not fault_2["passed"] and "3_hud_bar_visibly_updated" in fault_2["failed_points"])

        fault_3 = clp.verify_health_potion_oracle(
            before_state=before_state, after_state=after_state, reloaded_state=dict(before_state),
            before_frame=f40, after_frame=f80, reloaded_frame=f40,
            hud_spec=DEFAULT_HUD_SPEC, feedback_events=feedback,
        )
        caught_3 = bool(not fault_3["passed"] and "6_state_persisted_after_reload" in fault_3["failed_points"])

        upgrades = [{"source": "auction_house"}] * 17 + [{"source": "core_loop"}] * 3
        fault_4 = clp.detect_reward_displacement(upgrades)
        caught_4 = bool(not fault_4["passed"] and fault_4["reward_displaced"])

        pcg_fault = clp.check_pcg_connectivity({"start": ["hall"], "hall": ["start"], "boss": []}, "start", ["hall", "boss"])
        revisit_fault = gp.audit_revisit(
            f80, f_drift,
            {"landmarks": {"shrine": "intact"}, "persistent_flags": {"door_north_opened": True}, "removed_objects": ["chest_01"]},
            {"landmarks": {"shrine": "collapsed"}, "persistent_flags": {"door_north_opened": False}, "active_objects": ["chest_01"]},
            landmark_rois={"shrine": LANDMARK_ROI},
        )
        caught_5 = bool(not pcg_fault["passed"] and "boss" in pcg_fault["unreachable_nodes"] and not revisit_fault["passed"])

        ahov_steps = [
            {"step": 0, "action": "move_right", "frame_path": str(f80), "progressed": True, "state": {"hp": 80, "max_hp": 100}},
            {"step": 1, "action": "move_right", "frame_path": str(f80), "progressed": True, "state": {"hp": 80, "max_hp": 100}},
            {"step": 2, "action": "move_right", "frame_path": str(f_obs), "progressed": False, "state": {"hp": 80, "max_hp": 100}},
            {"step": 3, "action": "move_right", "frame_path": str(f_obs), "progressed": False, "state": {"hp": 80, "max_hp": 100}},
            {"step": 4, "action": "move_right", "frame_path": str(f_obs), "progressed": False, "state": {"hp": 80, "max_hp": 100}},
        ]
        fault_6 = clp.run_closed_loop_episode(objective="dodge_hazard", steps=ahov_steps, stall_threshold=20)
        caught_6 = bool(not fault_6["passed"] and fault_6["vision_audit"]["action_history_overrides_vision"])

        results = {
            "golden_baseline_passed": golden_ok,
            "1_softlock_caught_and_minimized": caught_1,
            "2_stale_hud_health_bar_caught": caught_2,
            "3_lost_save_progression_caught": caught_3,
            "4_reward_displacement_caught": caught_4,
            "5_broken_pcg_and_revisit_drift_caught": caught_5,
            "6_action_history_overrides_vision_caught": caught_6,
        }
        passed = all(results.values())
        return {
            "schema_version": "1.0.0",
            "verdict": "PASS" if passed else "FAIL",
            "passed": passed,
            "checks": results,
            "failed_checks": [k for k, v in results.items() if not v],
        }
