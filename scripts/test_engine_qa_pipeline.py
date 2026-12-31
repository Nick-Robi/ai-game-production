import gc
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import weakref

from scripts import engine_qa_pipeline as eqp
from scripts.test_visual_pipeline import _write_png


def _write_ppm_p6(path: Path, width: int, height: int, rows_rgb: list[list[tuple[int, int, int]]], *, comment: str = "") -> None:
    hdr = f"P6\n# {comment}\n{width} {height}\n255\n" if comment else f"P6\n{width} {height}\n255\n"
    body = bytearray()
    for row in rows_rgb:
        for r, g, b in row:
            body.extend((r, g, b))
    path.write_bytes(hdr.encode("ascii") + bytes(body))


class EngineQAPipelineTests(unittest.TestCase):
    def test_verify_godot_and_unity_projects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp) / "godot_game"
            (gdir / "scripts").mkdir(parents=True)
            (gdir / "project.godot").write_text('[application]\nconfig/name="MetricGym"\n', encoding="utf-8")
            (gdir / "scripts/player.gd").write_text("extends CharacterBody3D\n", encoding="utf-8")
            (gdir / "main.tscn").write_text(
                '[gd_scene format=3]\n'
                '[ext_resource type="Script" path="res://scripts/player.gd" id="1"]\n'
                '[node name="Player" type="CharacterBody3D"]\n'
                '[node name="Col" type="CollisionShape3D" parent="Player"]\n',
                encoding="utf-8",
            )
            self.assertTrue(eqp.verify_godot_project(gdir)["valid"])

            (gdir / "broken.tscn").write_text(
                '[gd_scene format=3]\n'
                '[ext_resource type="Script" path="res://scripts/missing.gd" id="1"]\n'
                '[node name="Floor" type="StaticBody3D"]\n',
                encoding="utf-8",
            )
            bad_g = eqp.verify_godot_project(gdir)
            self.assertFalse(bad_g["valid"])
            self.assertIn("missing.gd", "\n".join(bad_g["errors"]))
            self.assertIn("CollisionShape", "\n".join(bad_g["errors"]))

            udir = Path(tmp) / "unity_game"
            (udir / "ProjectSettings").mkdir(parents=True)
            (udir / "Packages").mkdir(parents=True)
            (udir / "Assets").mkdir(parents=True)
            (udir / "ProjectSettings/ProjectSettings.asset").write_text("bundleVersion: 0.1.0\n", encoding="utf-8")
            (udir / "Packages/manifest.json").write_text(json.dumps({"dependencies": {"com.unity.cloud.gltfast": "6.10.0"}}), encoding="utf-8")
            (udir / "Assets/Hero.cs").write_text("class Hero {}\n", encoding="utf-8")
            (udir / "Assets/Hero.cs.meta").write_text("guid: 1234\n", encoding="utf-8")
            self.assertTrue(eqp.verify_unity_project(udir)["valid"])

            (udir / "Assets/Orphan.cs.meta").write_text("guid: 9999\n", encoding="utf-8")
            self.assertFalse(eqp.verify_unity_project(udir)["valid"])

    def test_frame_diff_frametimes_and_replay_determinism(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ref_png = root / "ref.png"
            same_png = root / "same.png"
            diff_png = root / "diff.png"
            rows_a = [[(60 + x * 10, 90, 140, 255) for x in range(8)] for _ in range(8)]
            rows_b = [[(220, 40, 40, 255) for _ in range(8)] for _ in range(8)]
            _write_png(ref_png, 8, 8, rows_a)
            _write_png(same_png, 8, 8, rows_a)
            _write_png(diff_png, 8, 8, rows_b)

            ok_diff = eqp.diff_frames(ref_png, same_png)
            self.assertTrue(ok_diff["valid"])
            self.assertGreater(ok_diff["metrics"]["ssim"], 0.999)

            bad_diff = eqp.diff_frames(ref_png, diff_png)
            self.assertFalse(bad_diff["valid"])

            good_csv = root / "presentmon_ok.csv"
            good_csv.write_text("MsBetweenPresents\n" + "\n".join(["12.5"] * 100) + "\n", encoding="utf-8")
            good_ft = eqp.audit_frametimes(good_csv, target_fps=60)
            self.assertTrue(good_ft["valid"], good_ft["errors"])
            self.assertAlmostEqual(good_ft["metrics"]["fps_1pct_low"], 80.0, delta=0.1)

            bad_csv = root / "presentmon_bad.csv"
            bad_vals = ["11.0"] * 50 + ["45.0"] + ["19.5"] * 50
            bad_csv.write_text("MsBetweenPresents\n" + "\n".join(bad_vals) + "\n", encoding="utf-8")
            bad_ft = eqp.audit_frametimes(bad_csv, target_fps=60)
            self.assertFalse(bad_ft["valid"])
            self.assertIn("hitches > 33.33 ms", "\n".join(bad_ft["errors"]))
            self.assertIn("Thermal throttling drift", "\n".join(bad_ft["errors"]))

            run_a = root / "a.jsonl"
            run_b = root / "b.jsonl"
            run_a.write_text('{"tick":0,"hash":"aaa"}\n{"tick":1,"hash":"bbb"}\n', encoding="utf-8")
            run_b.write_text('{"tick":0,"hash":"aaa"}\n{"tick":1,"hash":"ccc"}\n', encoding="utf-8")
            det = eqp.verify_replay_determinism(run_a, run_b)
            self.assertFalse(det["valid"])
            self.assertEqual(det["first_desync"]["tick"], 1)

    def test_multi_body_collider_check_windowed_ssim_and_presentmon_na(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gdir = root / "multi_godot"
            gdir.mkdir()
            (gdir / "project.godot").write_text('[application]\nconfig/name="Multi"\n', encoding="utf-8")
            (gdir / "arena.tscn").write_text(
                '[gd_scene format=3]\n'
                '[node name="Arena" type="Node3D"]\n'
                '[node name="Player" type="CharacterBody3D" parent="."]\n'
                '[node name="Col" type="CollisionShape3D" parent="Player"]\n'
                '[node name="UncollidedFloor" type="StaticBody3D" parent="."]\n',
                encoding="utf-8",
            )
            rep = eqp.verify_godot_project(gdir)
            self.assertFalse(rep["valid"])
            self.assertIn("UncollidedFloor", "\n".join(rep["errors"]))

            udir = root / "unity_hidden"
            (udir / "ProjectSettings").mkdir(parents=True)
            (udir / "Packages").mkdir(parents=True)
            (udir / "Assets/.hidden_cache").mkdir(parents=True)
            (udir / "Assets/Documentation~").mkdir(parents=True)
            (udir / "ProjectSettings/ProjectSettings.asset").write_text("bundleVersion: 0.1.0\n", encoding="utf-8")
            (udir / "Packages/manifest.json").write_text(json.dumps({"dependencies": {}}), encoding="utf-8")
            (udir / "Assets/.hidden_cache/tmp.bin").write_bytes(b"x")
            (udir / "Assets/Documentation~/readme.txt").write_text("hi", encoding="utf-8")
            self.assertTrue(eqp.verify_unity_project(udir)["valid"])

            a_rows = [[(20, 20, 20, 255) if x < 8 else (230, 230, 230, 255) for x in range(16)] for _ in range(16)]
            b_rows = [[(230, 230, 230, 255) if x < 8 else (20, 20, 20, 255) for x in range(16)] for _ in range(16)]
            pa, pb = root / "a.png", root / "b.png"
            _write_png(pa, 16, 16, a_rows)
            _write_png(pb, 16, 16, b_rows)
            swap_diff = eqp.diff_frames(pa, pb)
            self.assertFalse(swap_diff["valid"])
            self.assertLess(swap_diff["metrics"]["ssim"], 0.2)

            na_csv = root / "pm_na.csv"
            na_csv.write_text("MsBetweenPresents\nNA\nDropped\n" + "\n".join(["12.0"] * 20) + "\n", encoding="utf-8")
            self.assertTrue(eqp.audit_frametimes(na_csv, target_fps=60)["valid"])

    def test_audit_gate_default_fail_and_sha256_tamper_proof(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            art = root / "test_report.json"
            art.write_text('{"ok": true}\n', encoding="utf-8")
            art_sha = hashlib.sha256(art.read_bytes()).hexdigest()

            manifest = root / "gate.json"
            manifest.write_text(json.dumps({
                "commit_sha": "a1b2c3d4e5f6",
                "checks": [
                    {"name": "unit_tests", "passed": True, "exit_code": 0, "artifact_path": "test_report.json", "sha256": art_sha},
                ],
                "evidence_hashes": {"test_report.json": art_sha},
            }), encoding="utf-8")
            ok = eqp.audit_milestone_gate(manifest)
            self.assertTrue(ok["valid"], ok["errors"])
            self.assertEqual(ok["verdict"], "PASS")
            self.assertEqual(ok["schema_version"], "1.0.0")
            self.assertEqual(ok["metrics"]["artifacts_verified"], 2)

            art.write_text('{"ok": false}\n', encoding="utf-8")
            tampered = eqp.audit_milestone_gate(manifest)
            self.assertFalse(tampered["valid"])
            self.assertEqual(tampered["verdict"], "FAIL")
            self.assertIn("SHA-256 tamper", "\n".join(tampered["errors"]))

            prose_gate = root / "prose_gate.json"
            prose_gate.write_text(json.dumps({"summary": "Everything looks awesome!"}), encoding="utf-8")
            p_res = eqp.audit_milestone_gate(prose_gate)
            self.assertFalse(p_res["valid"])
            self.assertEqual(p_res["verdict"], "FAIL")
            joined = "\n".join(p_res["errors"])
            self.assertIn("commit_sha", joined)
            self.assertIn("checks", joined)

            fail_chk = root / "fail_chk.json"
            fail_chk.write_text(json.dumps({
                "commit_sha": "deadbeef",
                "checks": [{"name": "build", "passed": True, "exit_code": 1}],
            }), encoding="utf-8")
            fc_res = eqp.audit_milestone_gate(fail_chk)
            self.assertFalse(fc_res["valid"])
            self.assertEqual(fc_res["verdict"], "FAIL")

    def test_audit_gate_evidence_hashes_by_check_id_and_path_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rig_art = root / "rig_art.json"
            audio_art = root / "audio_art.json"
            direct_art = root / "direct_art.json"
            rig_art.write_text('{"bones": 42}\n', encoding="utf-8")
            audio_art.write_text('{"lkfs": -24.0}\n', encoding="utf-8")
            direct_art.write_text('{"sbom": "clean"}\n', encoding="utf-8")
            rig_sha = hashlib.sha256(rig_art.read_bytes()).hexdigest()
            audio_sha = hashlib.sha256(audio_art.read_bytes()).hexdigest()
            direct_sha = hashlib.sha256(direct_art.read_bytes()).hexdigest()

            gate_ok = root / "gate_ids_ok.json"
            gate_ok.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [
                    {"id": "rig", "passed": True, "exit_code": 0, "artifact_path": str(rig_art), "sha256": rig_sha},
                    {"name": "audio_qc", "passed": True, "exit_code": 0, "artifact_path": "audio_art.json", "sha256": audio_sha},
                ],
                "evidence_hashes": {
                    "rig": rig_sha,
                    "audio_qc": audio_sha,
                    "direct_art.json": direct_sha,
                },
            }), encoding="utf-8")
            ok_res = eqp.audit_milestone_gate(gate_ok)
            self.assertTrue(ok_res["valid"], ok_res["errors"])
            self.assertEqual(ok_res["verdict"], "PASS")
            self.assertEqual(ok_res["metrics"]["artifacts_verified"], 5)

            gate_tamper_ev = root / "gate_tamper_ev.json"
            gate_tamper_ev.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [
                    {"id": "rig", "passed": True, "exit_code": 0, "artifact_path": str(rig_art), "sha256": rig_sha},
                ],
                "evidence_hashes": {"rig": "0" * 64},
            }), encoding="utf-8")
            tev_res = eqp.audit_milestone_gate(gate_tamper_ev)
            self.assertFalse(tev_res["valid"])
            self.assertEqual(tev_res["verdict"], "FAIL")
            self.assertIn("SHA-256 tamper", "\n".join(tev_res["errors"]))

            gate_tamper_chk = root / "gate_tamper_chk.json"
            gate_tamper_chk.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [
                    {"id": "rig", "passed": True, "exit_code": 0, "artifact_path": str(rig_art), "sha256": "0" * 64},
                ],
                "evidence_hashes": {"rig": rig_sha},
            }), encoding="utf-8")
            tchk_res = eqp.audit_milestone_gate(gate_tamper_chk)
            self.assertFalse(tchk_res["valid"])
            self.assertIn("SHA-256 tamper", "\n".join(tchk_res["errors"]))

            gate_tamper_path = root / "gate_tamper_path.json"
            gate_tamper_path.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [{"id": "rig", "passed": True, "exit_code": 0}],
                "evidence_hashes": {"direct_art.json": "0" * 64},
            }), encoding="utf-8")
            tpath_res = eqp.audit_milestone_gate(gate_tamper_path)
            self.assertFalse(tpath_res["valid"])
            self.assertIn("SHA-256 tamper", "\n".join(tpath_res["errors"]))

            gate_ev_only = root / "gate_ev_only.json"
            gate_ev_only.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [{"id": "rig", "passed": True, "exit_code": 0, "artifact_path": str(rig_art)}],
                "evidence_hashes": {"rig": rig_sha},
            }), encoding="utf-8")
            ev_only_res = eqp.audit_milestone_gate(gate_ev_only)
            self.assertTrue(ev_only_res["valid"], ev_only_res["errors"])
            self.assertEqual(ev_only_res["metrics"]["artifacts_verified"], 1)

            gate_no_sha = root / "gate_no_sha.json"
            gate_no_sha.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [{"id": "rig", "passed": True, "exit_code": 0, "artifact_path": str(rig_art)}],
            }), encoding="utf-8")
            self.assertFalse(eqp.audit_milestone_gate(gate_no_sha)["valid"])

            gate_unknown = root / "gate_unknown.json"
            gate_unknown.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [{"id": "rig", "passed": True, "exit_code": 0}],
                "evidence_hashes": {"ghost_check_id": rig_sha},
            }), encoding="utf-8")
            unk_res = eqp.audit_milestone_gate(gate_unknown)
            self.assertFalse(unk_res["valid"])
            self.assertIn("missing on disk", "\n".join(unk_res["errors"]))

            rig_art.unlink()
            miss_res = eqp.audit_milestone_gate(gate_ev_only)
            self.assertFalse(miss_res["valid"])
            self.assertIn("missing on disk", "\n".join(miss_res["errors"]))

            evil_art = root / "evil.json"
            evil_art.write_text('{"tampered": true}\n', encoding="utf-8")
            dup_id_gate = root / "gate_dup_id.json"
            dup_id_gate.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [
                    {"id": "dup", "passed": True, "exit_code": 0, "artifact_path": str(evil_art)},
                    {"id": "dup", "passed": True, "exit_code": 0, "artifact_path": str(audio_art)},
                ],
                "evidence_hashes": {"dup": audio_sha},
            }), encoding="utf-8")
            dup_id_res = eqp.audit_milestone_gate(dup_id_gate)
            self.assertFalse(dup_id_res["valid"])
            self.assertIn("duplicate check id", "\n".join(dup_id_res["errors"]))

            dup_name_gate = root / "gate_dup_name.json"
            dup_name_gate.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [
                    {"name": "audio_qc", "passed": True, "exit_code": 0, "artifact_path": str(audio_art)},
                    {"name": "audio_qc", "passed": True, "exit_code": 0, "artifact_path": "nonexistent.json"},
                ],
                "evidence_hashes": {"audio_qc": audio_sha},
            }), encoding="utf-8")
            dup_name_res = eqp.audit_milestone_gate(dup_name_gate)
            self.assertFalse(dup_name_res["valid"])
            self.assertIn("ambiguous check name", "\n".join(dup_name_res["errors"]))

            list_bypass_gate = root / "gate_list_bypass.json"
            list_bypass_gate.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [{"id": "aud", "passed": True, "exit_code": 0, "artifact_path": "missing_evil.json"}],
                "evidence_hashes": [{"id": "aud", "artifact_path": str(audio_art), "sha256": audio_sha}],
            }), encoding="utf-8")
            self.assertFalse(eqp.audit_milestone_gate(list_bypass_gate)["valid"])

            norm_gate = root / "gate_norm.json"
            norm_gate.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [{"id": "aud", "passed": True, "exit_code": 0, "artifact_path": "./audio_art.json"}],
                "evidence_hashes": {"audio_art.json": audio_sha},
            }), encoding="utf-8")
            self.assertTrue(eqp.audit_milestone_gate(norm_gate)["valid"])

            sub_base = root / "artifacts_dir"
            sub_base.mkdir()
            sub_art = sub_base / "nested_report.json"
            sub_art.write_text('{"nested": true}\n', encoding="utf-8")
            sub_sha = hashlib.sha256(sub_art.read_bytes()).hexdigest()
            base_gate = root / "gate_basedir.json"
            base_gate.write_text(json.dumps({
                "commit_sha": "1234567abcdef",
                "checks": [{"id": "nested", "passed": True, "exit_code": 0, "artifact_path": "nested_report.json"}],
                "evidence_hashes": {"nested": sub_sha},
            }), encoding="utf-8")
            self.assertTrue(eqp.audit_milestone_gate(base_gate, base_dir=sub_base)["valid"])

    def test_audit_focus_graph_bfs_orphans_dangling_and_trap_scc(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            good_g = root / "focus_ok.json"
            good_g.write_text(json.dumps({
                "entry": "play",
                "exit_nodes": ["quit", "play"],
                "nodes": {
                    "play": {"down": "settings", "up": "quit"},
                    "settings": {"up": "play", "down": "quit", "right": "audio"},
                    "audio": {"left": "settings"},
                    "quit": {"up": "settings", "down": "play"},
                },
            }), encoding="utf-8")
            self.assertTrue(eqp.audit_focus_graph(good_g)["valid"])

            bad_g = root / "focus_bad.json"
            bad_g.write_text(json.dumps({
                "entry": "play",
                "exit_nodes": ["quit"],
                "nodes": {
                    "play": {"down": "trap_a", "right": "quit", "left": "nonexistent_btn"},
                    "quit": {"left": "play"},
                    "trap_a": {"right": "trap_b"},
                    "trap_b": {"left": "trap_a"},
                    "orphan_btn": {"down": "quit"},
                },
            }), encoding="utf-8")
            res = eqp.audit_focus_graph(bad_g)
            self.assertFalse(res["valid"])
            joined = "\n".join(res["errors"])
            self.assertIn("Dangling focus edge", joined)
            self.assertIn("orphan_btn", joined)
            self.assertIn("trap_a", joined)
            self.assertIn("trap_b", joined)

    def test_ppm_p6_diff_and_audit_sequence_black_frozen_and_magenta_spike(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows1 = [[(80 + x * 4, 100, 120) for x in range(8)] for _ in range(8)]
            p1, p2 = root / "a.ppm", root / "b.ppm"
            _write_ppm_p6(p1, 8, 8, rows1, comment="Generated by Lavapipe harness")
            _write_ppm_p6(p2, 8, 8, rows1)
            d_ok = eqp.diff_frames(p1, p2)
            self.assertTrue(d_ok["valid"], d_ok["errors"])
            self.assertGreater(d_ok["metrics"]["ssim"], 0.999)

            good_dir = root / "seq_ok"
            good_dir.mkdir()
            for i in range(4):
                rows = [[(70 + i * 3 + x, 70 + i * 3, 70 + i * 3) for x in range(8)] for _ in range(8)]
                _write_ppm_p6(good_dir / f"f_{i:03d}.ppm", 8, 8, rows)
            s_ok = eqp.audit_frame_sequence(good_dir)
            self.assertTrue(s_ok["valid"], s_ok["errors"])

            black_dir = root / "seq_black"
            black_dir.mkdir()
            _write_ppm_p6(black_dir / "f_000.ppm", 8, 8, [[(80, 80, 80)] * 8 for _ in range(8)])
            _write_ppm_p6(black_dir / "f_001.ppm", 8, 8, [[(1, 1, 1)] * 8 for _ in range(8)])
            s_blk = eqp.audit_frame_sequence(black_dir)
            self.assertFalse(s_blk["valid"])
            self.assertIn("all-black", "\n".join(s_blk["errors"]))

            frozen_dir = root / "seq_frozen"
            frozen_dir.mkdir()
            for i in range(3):
                _write_ppm_p6(frozen_dir / f"f_{i:03d}.ppm", 8, 8, rows1)
            s_frz = eqp.audit_frame_sequence(frozen_dir)
            self.assertFalse(s_frz["valid"])
            self.assertIn("Frozen", "\n".join(s_frz["errors"]))

            mag_dir = root / "seq_magenta"
            mag_dir.mkdir()
            _write_ppm_p6(mag_dir / "f_000.ppm", 8, 8, [[(73, 73, 73)] * 8 for _ in range(8)])
            _write_ppm_p6(mag_dir / "f_001.ppm", 8, 8, [[(255, 0, 255)] * 8 for _ in range(8)])
            _write_ppm_p6(mag_dir / "f_002.ppm", 8, 8, [[(75, 75, 75)] * 8 for _ in range(8)])
            s_mag = eqp.audit_frame_sequence(mag_dir)
            self.assertFalse(s_mag["valid"])
            joined = "\n".join(s_mag["errors"])
            self.assertIn("magenta", joined)
            self.assertIn("chroma jump", joined)

            nat_dir = root / "seq_natural"
            nat_dir.mkdir()
            for i in range(1, 12):
                v = 30 + (i - 1) * 20
                _write_png(nat_dir / f"frame_{i}.png", 8, 8, [[(v, v, v, 255)] * 8 for _ in range(8)])
            s_nat = eqp.audit_frame_sequence(nat_dir)
            self.assertTrue(s_nat["valid"], s_nat["errors"])

    def test_audit_pcg_and_audit_netcode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pcg_ok = root / "pcg_ok.json"
            pcg_ok.write_text(json.dumps({"grid": [[0, 0, 1, 0], [1, 0, 1, 0], [0, 0, 0, 0]], "spawn": [0, 0], "goal": [0, 3], "corridor_width": 2.0, "agent_radius": 0.5, "active_attackers": 2, "token_cap": 3}), encoding="utf-8")
            p_ok = eqp.audit_pcg_level(pcg_ok)
            self.assertTrue(p_ok["valid"], p_ok["errors"])
            self.assertEqual(p_ok["metrics"]["shortest_path_steps"], 7)
            pcg_bad = root / "pcg_bad.json"
            pcg_bad.write_text(json.dumps({"grid": [[0, 1, 0], [0, 1, 0], [0, 1, 0]], "spawn": [0, 0], "goal": [2, 2], "corridor_width": 0.8, "agent_radius": 0.5, "active_attackers": 5, "token_cap": 3}), encoding="utf-8")
            p_bad = eqp.audit_pcg_level(pcg_bad)
            self.assertFalse(p_bad["valid"])
            joined = "\n".join(p_bad["errors"])
            self.assertIn("unsolvable", joined)
            self.assertIn("Corridor clearance", joined)
            self.assertIn("Aggression-token cap", joined)
            net_ok = root / "net_ok.json"
            net_ok.write_text(json.dumps({"input_to_ack_ms": 33.3, "sv_maxunlag_ms": 150.0, "replay_hashes": ["abc123", "abc123", "abc123"], "coyote_ms": 100.0, "jump_buffer_ms": 120.0, "hitstop_ms": 66.7}), encoding="utf-8")
            self.assertTrue(eqp.audit_netcode_trace(net_ok)["valid"])
            net_bad = root / "net_bad.json"
            net_bad.write_text(json.dumps({"input_to_ack_ms": 75.0, "sv_maxunlag_ms": 350.0, "replay_hashes": ["abc123", "def456"], "hitstop_ms": 300.0}), encoding="utf-8")
            n_bad = eqp.audit_netcode_trace(net_bad)
            self.assertFalse(n_bad["valid"])
            n_join = "\n".join(n_bad["errors"])
            self.assertIn("Flash & Beep", n_join)
            self.assertIn("sv_maxunlag_ms", n_join)
            self.assertIn("Determinism/rollback desync", n_join)
            self.assertIn("hitstop_ms", n_join)
            net_nan = root / "net_nan.json"
            net_nan.write_text('{"input_to_ack_ms": 20.0, "hitstop_ms": NaN}', encoding="utf-8")
            self.assertFalse(eqp.audit_netcode_trace(net_nan)["valid"])

    def test_audit_playtest_single_panel_and_adversarial_failures(self) -> None:
        def _make_session(persona_id: str, *, genre: str = "Tactical Roguelike Deckbuilder", sha: str = "a1b2c3d", verdict: str = "PASS", findings: list | None = None) -> dict:
            spec = eqp.PLAYTESTER_PERSONAS[persona_id]
            sess: dict = {
                "schema_version": "1.0.0",
                "persona_id": persona_id,
                "competency_tier": spec["competency_tier"],
                "information_stance": spec["information_stance"],
                "genre_context": genre,
                "commit_sha": sha,
                "milestone": "M3",
                "reviewer_role_id": "qa_lead",
                "mechanics_audited": ["core_loop", "input_buffer", "save_reload"],
                "findings": findings if findings is not None else [],
                "open_items": ["Human feel & physical hardware session open until consented RITE"],
                "verdict": verdict,
            }
            if persona_id == "playtester_genre_savant":
                sess["genre_benchmarks"] = ["Slay the Spire", "Into the Breach", "Monster Train"]
            elif persona_id == "playtester_casual_newcomer":
                sess["spoiler_docs_consulted"] = []
            elif persona_id == "playtester_accessibility_ergonomist":
                sess["constraints_tested"] = ["10-ft gamepad-only", "muted captions-only", "deuteranopia"]
            return sess

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            savant_ok = root / "savant_ok.json"
            savant_ok.write_text(json.dumps(_make_session("playtester_genre_savant")), encoding="utf-8")
            r_ok = eqp.audit_playtest_report(savant_ok, require_pass=True)
            self.assertTrue(r_ok["valid"], r_ok["errors"])
            self.assertEqual(r_ok["verdict"], "PASS")

            r_single_panel = eqp.audit_playtest_report(savant_ok, require_full_panel=True)
            self.assertFalse(r_single_panel["valid"])

            panel_ok = root / "panel_ok.json"
            panel_doc = {
                "schema_version": "1.0.0",
                "panel_id": "m3-panel-001",
                "genre_context": "Action Platformer Metroidvania",
                "commit_sha": "deadbeef",
                "milestone": "M3",
                "reviewer_role_id": "qa_lead",
                "sessions": [
                    _make_session(pid, genre="Action Platformer Metroidvania", sha="deadbeef")
                    for pid in eqp.PLAYTESTER_PERSONAS
                ],
                "open_items": ["Physical Steam Deck thermal + human RITE pending"],
                "verdict": "PASS",
            }
            panel_ok.write_text(json.dumps(panel_doc), encoding="utf-8")
            p_ok = eqp.audit_playtest_report(panel_ok, require_full_panel=True, require_pass=True)
            self.assertTrue(p_ok["valid"], p_ok["errors"])
            self.assertTrue(p_ok["metrics"]["full_panel_complete"])
            self.assertEqual(len(p_ok["metrics"]["personas_present"]), 5)
            self.assertEqual(eqp.main(["audit-playtest", str(panel_ok), "--require-full-panel", "--require-pass"]), 0)

            savant_bad = _make_session("playtester_genre_savant", genre="<TBD>")
            savant_bad["genre_benchmarks"] = []
            savant_bad_p = root / "savant_bad.json"
            savant_bad_p.write_text(json.dumps(savant_bad), encoding="utf-8")
            r_sbad = eqp.audit_playtest_report(savant_bad_p)
            self.assertFalse(r_sbad["valid"])
            sbad_txt = "\n".join(r_sbad["errors"])
            self.assertIn("genre_benchmarks", sbad_txt)
            self.assertIn("genre_context", sbad_txt)

            newcomer_spoiled = _make_session("playtester_casual_newcomer")
            newcomer_spoiled["spoiler_docs_consulted"] = ["game/data/systems/boss_ai_table.json"]
            newcomer_p = root / "newcomer_spoiled.json"
            newcomer_p.write_text(json.dumps(newcomer_spoiled), encoding="utf-8")
            r_spoiled = eqp.audit_playtest_report(newcomer_p)
            self.assertFalse(r_spoiled["valid"])
            self.assertIn("blind FTUE contamination", "\n".join(r_spoiled["errors"]))

            acc_bad = _make_session("playtester_accessibility_ergonomist")
            acc_bad["constraints_tested"] = []
            acc_bad["competency_tier"] = "expert_mastery"
            acc_p = root / "acc_bad.json"
            acc_p.write_text(json.dumps(acc_bad), encoding="utf-8")
            r_acc = eqp.audit_playtest_report(acc_p)
            self.assertFalse(r_acc["valid"])
            acc_txt = "\n".join(r_acc["errors"])
            self.assertIn("constraints_tested", acc_txt)
            self.assertIn("competency_tier", acc_txt)

            chaos_rubber = _make_session(
                "playtester_chaos_breaker",
                verdict="PASS",
                findings=[
                    {
                        "id": "CB-001",
                        "title": "Elevator corner OOB soft-lock",
                        "severity": "S1",
                        "priority": "P0",
                        "evidence_type": "human_participant_data",
                        "repro_or_evidence": "seed=42 tick=811",
                        "status": "open",
                    }
                ],
            )
            chaos_p = root / "chaos_rubber.json"
            chaos_p.write_text(json.dumps(chaos_rubber), encoding="utf-8")
            r_chaos = eqp.audit_playtest_report(chaos_p)
            self.assertFalse(r_chaos["valid"])
            chaos_txt = "\n".join(r_chaos["errors"])
            self.assertIn("Default-FAIL violation", chaos_txt)
            self.assertIn("must never forge human participant data", chaos_txt)
            self.assertEqual(eqp.main(["audit-playtest", str(chaos_p)]), 1)

            chaos_honest = _make_session(
                "playtester_chaos_breaker",
                verdict="FAIL",
                findings=[
                    {
                        "id": "CB-001",
                        "title": "Elevator corner OOB soft-lock",
                        "severity": "S1",
                        "priority": "P0",
                        "evidence_type": "replay_trace",
                        "repro_or_evidence": "seed=42 tick=811",
                        "status": "open",
                    }
                ],
            )
            chaos_h_p = root / "chaos_honest.json"
            chaos_h_p.write_text(json.dumps(chaos_honest), encoding="utf-8")
            r_ch = eqp.audit_playtest_report(chaos_h_p, require_pass=False)
            self.assertTrue(r_ch["valid"], r_ch["errors"])
            self.assertEqual(r_ch["verdict"], "FAIL")
            self.assertFalse(eqp.audit_playtest_report(chaos_h_p, require_pass=True)["valid"])

            bad_panel = json.loads(json.dumps(panel_doc))
            bad_panel["sessions"] = bad_panel["sessions"][:4]
            bad_panel["sessions"].append(dict(bad_panel["sessions"][0]))
            bad_panel["sessions"][1]["commit_sha"] = "1234567"
            bad_panel["sessions"][1]["genre_context"] = "Cozy Farming Sim"
            bad_panel["sessions"][2]["verdict"] = "FAIL"
            bad_panel_p = root / "bad_panel.json"
            bad_panel_p.write_text(json.dumps(bad_panel), encoding="utf-8")
            r_bp = eqp.audit_playtest_report(bad_panel_p, require_full_panel=True)
            self.assertFalse(r_bp["valid"])
            bp_txt = "\n".join(r_bp["errors"])
            self.assertIn("duplicate playtester persona", bp_txt)
            self.assertIn("missing required playtester persona", bp_txt)
            self.assertIn("commit_sha", bp_txt)
            self.assertIn("genre_context", bp_txt)
            self.assertIn("while session(s) did not pass", bp_txt)

            s0_mit = _make_session(
                "playtester_story_explorer",
                verdict="PASS",
                findings=[
                    {
                        "id": "SE-001",
                        "title": "Save-corruption crash on backtracking",
                        "severity": "S0",
                        "priority": "P0",
                        "category": "",
                        "evidence_type": "deterministic_cli",
                        "repro_or_evidence": "audit-dialogue node_42",
                        "status": "mitigated",
                    }
                ],
            )
            s0_mit["build_id"] = ""
            s0_mit_p = root / "s0_mit.json"
            s0_mit_p.write_text(json.dumps(s0_mit), encoding="utf-8")
            r_s0 = eqp.audit_playtest_report(s0_mit_p)
            self.assertFalse(r_s0["valid"])
            s0_txt = "\n".join(r_s0["errors"])
            self.assertIn("Default-FAIL violation", s0_txt)
            self.assertIn("build_id", s0_txt)
            self.assertIn("invalid category", s0_txt)

            s1_mit = _make_session(
                "playtester_chaos_breaker",
                verdict="PASS",
                findings=[
                    {
                        "id": "CB-010",
                        "title": "Boss room door soft-lock after pause-cancel",
                        "severity": "S1",
                        "priority": "P0",
                        "evidence_type": "replay_trace",
                        "repro_or_evidence": "seed=7 tick=240",
                        "status": "mitigated",
                    }
                ],
            )
            s1_mit_p = root / "s1_mit.json"
            s1_mit_p.write_text(json.dumps(s1_mit), encoding="utf-8")
            r_s1 = eqp.audit_playtest_report(s1_mit_p)
            self.assertFalse(r_s1["valid"])
            self.assertIn("unclosed S0/S1", "\n".join(r_s1["errors"]))

            s1_mit["verdict"] = "HOLD"
            s1_mit_p.write_text(json.dumps(s1_mit), encoding="utf-8")
            r_s1_hold = eqp.audit_playtest_report(s1_mit_p)
            self.assertTrue(r_s1_hold["valid"], r_s1_hold["errors"])
            self.assertEqual(r_s1_hold["verdict"], "HOLD")

            null_and_placeholder = _make_session(
                "playtester_genre_savant",
                genre="<TBD — target player Experience/Aesthetics>",
                sha="  a1b2c3d \n",
                verdict="PASS",
                findings=[
                    {
                        "id": "GS-001",
                        "title": "Tooltip DPS mismatch",
                        "severity": "S2",
                        "priority": "P2",
                        "evidence_type": "code_data_audit",
                        "repro_or_evidence": "combat.py:42",
                        "affected_mechanic": "   ",
                        "owner_role": "",
                        "category": None,
                        "status": "open",
                    }
                ],
            )
            null_and_placeholder["build_id"] = None
            null_and_placeholder["milestone"] = None
            null_and_placeholder["reviewer_role_id"] = None
            null_and_placeholder["genre_benchmarks"] = ["TBD", "<TBD>"]
            null_and_placeholder["open_items"] = []
            np_p = root / "null_placeholder.json"
            np_p.write_text(json.dumps(null_and_placeholder), encoding="utf-8")
            r_np = eqp.audit_playtest_report(np_p)
            self.assertFalse(r_np["valid"])
            np_txt = "\n".join(r_np["errors"])
            self.assertIn("genre_context", np_txt)
            self.assertIn("commit_sha", np_txt)
            self.assertIn("build_id", np_txt)
            self.assertIn("milestone", np_txt)
            self.assertIn("reviewer_role_id", np_txt)
            self.assertIn("genre_benchmarks", np_txt)
            self.assertIn("invalid category", np_txt)
            self.assertIn("invalid affected_mechanic", np_txt)
            self.assertIn("invalid owner_role", np_txt)
            self.assertIn("synthetic persona honesty violation", np_txt)

            norm_panel = json.loads(json.dumps(panel_doc))
            norm_panel["commit_sha"] = "DEADBEEF"
            norm_panel["genre_context"] = "Action   Platformer   Metroidvania"
            norm_panel_p = root / "norm_panel.json"
            norm_panel_p.write_text(json.dumps(norm_panel), encoding="utf-8")
            r_norm = eqp.audit_playtest_report(norm_panel_p, require_full_panel=True, require_pass=True)
            self.assertTrue(r_norm["valid"], r_norm["errors"])

            dup_fid_panel = json.loads(json.dumps(panel_doc))
            dup_fid_panel["milestone"] = None
            dup_fid_panel["open_items"] = None
            dup_fid_panel["sessions"][0]["findings"] = [{
                "id": "PT-DUP",
                "title": "Finding A",
                "severity": "S2",
                "priority": "P2",
                "evidence_type": "code_data_audit",
                "repro_or_evidence": "a:1",
                "status": "open",
            }]
            dup_fid_panel["sessions"][1]["findings"] = [{
                "id": "PT-DUP",
                "title": "Finding B",
                "severity": "S3",
                "priority": "P3",
                "evidence_type": "synthetic_persona_heuristic",
                "repro_or_evidence": "b:2",
                "status": "open",
            }]
            dup_fid_p = root / "dup_fid_panel.json"
            dup_fid_p.write_text(json.dumps(dup_fid_panel), encoding="utf-8")
            r_dfid = eqp.audit_playtest_report(dup_fid_p)
            self.assertFalse(r_dfid["valid"])
            dfid_txt = "\n".join(r_dfid["errors"])
            self.assertIn("duplicate finding id 'PT-DUP' across sessions", dfid_txt)
            self.assertIn("panel: invalid milestone", dfid_txt)
            self.assertIn("panel: open_items", dfid_txt)

            bad_utf8 = root / "bad_utf8.json"
            bad_utf8.write_bytes(b"\xff\xfe\x00not-json")
            r_utf8 = eqp.audit_playtest_report(bad_utf8)
            self.assertFalse(r_utf8["valid"])
            self.assertEqual(r_utf8["verdict"], "FAIL")

            graded_fail_panel = json.loads(json.dumps(panel_doc))
            graded_fail_panel["grading_report"] = {
                "schema_version": "1.0.0",
                "grading_id": "pt-grade-001",
                "domain": "engineering_code",
                "commit_sha": panel_doc["commit_sha"],
                "artifact_paths": ["game/build.exe"],
                "author_role": "game_programmer",
                "reviewer_role": "qa_lead",
                "author_model": "gemini-4-neon",
                "reviewer_model": "claude-opus-5-5",
                "raw_score": 8.0,
                "evidence": [{"type": "oracle", "ref": "playtest_panel.json", "verified": True}],
                "defect_flags": ["broken_build_or_tests"],
                "gaps_to_10": ["Critical crash under soak test."],
                "rationale": "Failing automated soak test gate blocks release pass verdict.",
            }
            gf_p = root / "graded_fail_panel.json"
            gf_p.write_text(json.dumps(graded_fail_panel), encoding="utf-8")
            r_gf = eqp.audit_playtest_report(gf_p, require_full_panel=True)
            self.assertFalse(r_gf["valid"])
            self.assertTrue(any("panel.grading_report blocks PASS" in e for e in r_gf["errors"]))

            r_req_gr = eqp.audit_playtest_report(panel_ok, require_full_panel=True, require_grading=True)
            self.assertFalse(r_req_gr["valid"])
            self.assertTrue(any("--require-grading failed" in e for e in r_req_gr["errors"]))

    def test_verify_unreal_web_and_custom_engines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            ue_dir = root / "unreal_game"
            (ue_dir / "Config").mkdir(parents=True)
            (ue_dir / "Content").mkdir()
            (ue_dir / "Source/CoreGame").mkdir(parents=True)
            (ue_dir / "CoreGame.uproject").write_text(
                json.dumps(
                    {
                        "FileVersion": 3,
                        "EngineAssociation": "5.5",
                        "Modules": [{"Name": "CoreGame", "Type": "Runtime"}],
                        "Plugins": [{"Name": "EnhancedInput", "Enabled": True}],
                    }
                ),
                encoding="utf-8",
            )
            (ue_dir / "Config/DefaultEngine.ini").write_text("[/Script/Engine.Engine]\n", encoding="utf-8")
            (ue_dir / "Config/DefaultGame.ini").write_text("ProjectVersion=1.0.0 ; release\n", encoding="utf-8")
            r_ue = eqp.verify_unreal_project(ue_dir)
            self.assertTrue(r_ue["valid"], r_ue["errors"])
            self.assertEqual(r_ue["summary"]["modules_checked"], 1)

            (ue_dir / "CoreGame.uproject").write_text(
                json.dumps(
                    {
                        "FileVersion": 3,
                        "EngineAssociation": "5.5",
                        "Modules": [{"Name": "../OutsideMod", "Type": "Runtime"}],
                    }
                ),
                encoding="utf-8",
            )
            r_ue_trav = eqp.verify_unreal_project(ue_dir)
            self.assertFalse(r_ue_trav["valid"])
            self.assertIn("unsafe path", "\n".join(r_ue_trav["errors"]))

            (ue_dir / "CoreGame.uproject").write_text(
                json.dumps(
                    {
                        "FileVersion": 3,
                        "EngineAssociation": "5.5",
                        "Modules": [{"Name": "CoreGame", "Type": "Runtime"}],
                    }
                ),
                encoding="utf-8",
            )
            (ue_dir / "Config/DefaultGame.ini").write_text("ProjectVersion=bad-ver\n", encoding="utf-8")
            r_ue_bad = eqp.verify_unreal_project(ue_dir)
            self.assertFalse(r_ue_bad["valid"])
            self.assertIn("invalid semver ProjectVersion", "\n".join(r_ue_bad["errors"]))

            web_dir = root / "web_game"
            (web_dir / "src").mkdir(parents=True)
            (web_dir / "public").mkdir(parents=True)
            (web_dir / "public/boot.js").write_text("console.log('boot');\n", encoding="utf-8")
            (web_dir / "src/main.ts").write_text("export const ok = 1;\n", encoding="utf-8")
            (web_dir / "package.json").write_text(
                json.dumps(
                    {
                        "name": "web-game",
                        "version": "0.1.0",
                        "scripts": {"build": "vite build"},
                        "dependencies": {"three": "^0.175.0"},
                        "devDependencies": {"vite": "^6.2.0", "typescript": "^5.8.0"},
                    }
                ),
                encoding="utf-8",
            )
            (web_dir / "tsconfig.base.json").write_text(
                '{\n  "compilerOptions": { "strict": true, "note": "keep , ] intact", }\n}\n',
                encoding="utf-8",
            )
            (web_dir / "tsconfig.json").write_text(
                json.dumps({"extends": "./tsconfig.base.json"}),
                encoding="utf-8",
            )
            (web_dir / "vite.config.ts").write_text("export default {};\n", encoding="utf-8")
            (web_dir / "package-lock.json").write_text("{}\n", encoding="utf-8")
            (web_dir / "index.html").write_text(
                '<!doctype html><script src="/boot.js"></script><script type="module" src="/src/main.ts?v=1"></script>\n',
                encoding="utf-8",
            )
            r_web = eqp.verify_web_project(web_dir)
            self.assertTrue(r_web["valid"], r_web["errors"])
            self.assertTrue(r_web["summary"]["uses_three"])
            self.assertTrue(r_web["summary"]["uses_vite"])

            (web_dir / "tsconfig.app.json").write_text(
                json.dumps({"compilerOptions": {"strict": True}}),
                encoding="utf-8",
            )
            (web_dir / "tsconfig.json").write_text(
                json.dumps({"files": [], "references": [{"path": "./tsconfig.app.json"}]}),
                encoding="utf-8",
            )
            r_web_sol = eqp.verify_web_project(web_dir)
            self.assertTrue(r_web_sol["valid"], r_web_sol["errors"])

            (web_dir / "index.html").write_text(
                '<!doctype html><script type="module" src="../../escape.js"></script>\n',
                encoding="utf-8",
            )
            (web_dir / "tsconfig.json").write_text(
                json.dumps({"compilerOptions": {"strict": False}}),
                encoding="utf-8",
            )
            r_web_bad = eqp.verify_web_project(web_dir)
            self.assertFalse(r_web_bad["valid"])
            web_err = "\n".join(r_web_bad["errors"])
            self.assertIn("escapes project root", web_err)
            self.assertIn("compilerOptions.strict must be true", web_err)

            custom_dir = root / "custom_engine"
            (custom_dir / "assets").mkdir(parents=True)
            (custom_dir / "CMakeLists.txt").write_text("project(MyGame VERSION 0.2.0)\n", encoding="utf-8")
            (custom_dir / "Cargo.toml").write_text(
                '[package]\nname = "demo"\nversion.workspace = true\n\n[dev-dependencies]\nversion = "0.8"\n',
                encoding="utf-8",
            )
            (custom_dir / "engine_manifest.json").write_text(
                json.dumps(
                    {
                        "engine_name": "StudioCustomCPP",
                        "fixed_tick_hz": 60,
                        "headless_test_cmd": ["ctest", "--output-on-failure"],
                        "asset_root": "assets",
                    }
                ),
                encoding="utf-8",
            )
            r_custom = eqp.verify_custom_project(custom_dir)
            self.assertTrue(r_custom["valid"], r_custom["errors"])
            self.assertEqual(r_custom["summary"]["fixed_tick_hz"], 60.0)

            (custom_dir / "engine_manifest.json").write_text(
                json.dumps(
                    {
                        "engine_name": "StudioCustomCPP",
                        "fixed_tick_hz": 0,
                        "headless_test_cmd": [],
                        "asset_root": "../outside",
                    }
                ),
                encoding="utf-8",
            )
            r_custom_bad = eqp.verify_custom_project(custom_dir)
            self.assertFalse(r_custom_bad["valid"])
            custom_err = "\n".join(r_custom_bad["errors"])
            self.assertIn("fixed_tick_hz", custom_err)
            self.assertIn("headless_test_cmd", custom_err)
            self.assertIn("escapes project root", custom_err)

    def test_audit_frame_sequence_streams_at_most_two_live_frames(self) -> None:
        class _TrackedFrame(dict):
            pass

        with tempfile.TemporaryDirectory() as tmp:
            fdir = Path(tmp) / "stream_seq"
            fdir.mkdir()
            for i in range(8):
                val = 40 + i * 12
                _write_ppm_p6(fdir / f"frame_{i:02d}.ppm", 8, 8, [[(val, val, val)] * 8 for _ in range(8)])
            refs: list[weakref.ref] = []
            peak_live = 0
            orig_decode = eqp.decode_frame

            def _counting_decode(path: Path) -> dict:
                nonlocal peak_live
                gc.collect()
                frame = _TrackedFrame(orig_decode(path))
                refs.append(weakref.ref(frame))
                peak_live = max(peak_live, sum(1 for r in refs if r() is not None))
                return frame

            with patch.object(eqp, "decode_frame", side_effect=_counting_decode):
                rep = eqp.audit_frame_sequence(fdir)
            self.assertTrue(rep["valid"], rep["errors"])
            self.assertEqual(rep["metrics"]["frames"], 8)
            self.assertEqual(rep["metrics"]["max_live_decoded_frames"], 2)
            self.assertLessEqual(peak_live, 2)


if __name__ == "__main__":
    unittest.main()
