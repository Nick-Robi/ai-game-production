#!/usr/bin/env python3
from __future__ import annotations

import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import vork_pipeline as vp


class VorkPipelineTests(unittest.TestCase):
    def test_license_check_permits_commercial_and_blocks_hosted_service(self) -> None:
        ok = vp.check_vork_license(["local_render", "commercial_game_media", "ai_agent_operation", "client_delivery"])
        self.assertEqual(ok["verdict"], "PASS")
        self.assertTrue(ok["outputs_owned_by_user"])
        self.assertFalse(ok["hosted_service_permitted"])

        bad = vp.check_vork_license(["hosted_render_service", "redistribute_modified_vork"])
        self.assertEqual(bad["verdict"], "FAIL")
        self.assertIn("hosted_render_service", bad["prohibited_use_cases"])
        self.assertIn("redistribute_modified_vork", bad["prohibited_use_cases"])

        gpl = vp.check_vork_license(["local_render"], include_blender_bridge=True)
        self.assertEqual(gpl["verdict"], "PASS")
        self.assertTrue(any("GPL-3.0-or-later" in w for w in gpl["warnings"]))

    def test_build_all_presets_and_scaffold_no_clobber(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for preset in vp.VORK_PRESETS:
                out_dir = root / preset
                res = vp.scaffold_project(
                    out_dir,
                    preset=preset,
                    asset_file="hero.glb" if preset == "asset-inspect" else None,
                    language="python",
                )
                self.assertEqual(res["verdict"], "PASS")
                scene_path = out_dir / "scene.json"
                self.assertTrue(scene_path.is_file())
                self.assertTrue((out_dir / "scene.py").is_file())
                self.assertTrue((out_dir / "CREDITS.json").is_file())
                self.assertTrue((out_dir / "vork_shot_plan.json").is_file())
                scene = json.loads(scene_path.read_text(encoding="utf-8"))
                self.assertEqual(scene["version"], 2)
                self.assertTrue(scene["nodes"])

            with self.assertRaises(FileExistsError):
                vp.scaffold_project(root / "still-lookdev", preset="still-lookdev", force=False)

            forced = vp.scaffold_project(root / "still-lookdev", preset="still-lookdev", language="typescript", force=True)
            self.assertEqual(forced["verdict"], "PASS")
            self.assertTrue((root / "still-lookdev" / "scene.ts").is_file())

    def test_inspect_scene_static_detects_missing_asset_and_root_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scene_path = root / "scene.json"
            doc = vp.build_preset_scene("asset-inspect", asset_file="missing.glb")
            doc["render"]["root"] = "hero_asset"
            scene_path.write_text(json.dumps(doc), encoding="utf-8")

            report = vp.inspect_scene_static(scene_path)
            self.assertEqual(report["verdict"], "FAIL")
            self.assertIn("missing.glb", report["missing_files"])
            self.assertTrue(any("render.root" in w for w in report["warnings"]))

            (root / "missing.glb").write_bytes(b"glTF")
            (root / "CREDITS.json").write_text("{}", encoding="utf-8")
            report_ok = vp.inspect_scene_static(scene_path)
            self.assertEqual(report_ok["verdict"], "WARN")
            self.assertEqual(report_ok["missing_files"], [])

    def test_audit_render_meta_enforces_exposure_nan_and_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            artifact = root / "final.png"
            artifact.write_bytes(b"\x89PNG\r\n\x1a\n")
            meta_path = root / "final.png.meta.json"

            good_meta = {
                "version": 3,
                "profile": {"name": "std/final", "version": 2},
                "output_display": "sRGB",
                "output_png_depth": 8,
                "provisional": False,
                "exposure": {"clipped": 0.004, "near_black": 0.02, "mean": 0.48, "coverage": 1.0},
                "frames": [
                    {
                        "index": 0,
                        "invalid_pixel_count": 0,
                        "dropped_light_samples": 0,
                        "dropped_path_samples": 0,
                    }
                ],
                "warnings": [],
            }
            meta_path.write_text(json.dumps(good_meta), encoding="utf-8")
            ok = vp.audit_render_meta(meta_path, require_final=True, artifact_path=artifact)
            self.assertEqual(ok["verdict"], "PASS", msg=str(ok))

            bad_nan = json.loads(json.dumps(good_meta))
            bad_nan["frames"][0]["invalid_pixel_count"] = 3
            meta_path.write_text(json.dumps(bad_nan), encoding="utf-8")
            res_nan = vp.audit_render_meta(meta_path)
            self.assertEqual(res_nan["verdict"], "FAIL")
            self.assertEqual(res_nan["invalid_pixel_count"], 3)

            bad_drop = json.loads(json.dumps(good_meta))
            bad_drop["warnings"] = ["WARNING: REQUESTED EFFECT DROPPED: fog volume"]
            meta_path.write_text(json.dumps(bad_drop), encoding="utf-8")
            res_drop = vp.audit_render_meta(meta_path, allow_warnings=True)
            self.assertEqual(res_drop["verdict"], "FAIL")

            bad_clip = json.loads(json.dumps(good_meta))
            bad_clip["exposure"]["clipped"] = 0.18
            meta_path.write_text(json.dumps(bad_clip), encoding="utf-8")
            res_clip = vp.audit_render_meta(meta_path, max_clipped=0.05)
            self.assertEqual(res_clip["verdict"], "FAIL")

            bad_prov = json.loads(json.dumps(good_meta))
            bad_prov["provisional"] = True
            meta_path.write_text(json.dumps(bad_prov), encoding="utf-8")
            res_prov = vp.audit_render_meta(meta_path, require_final=True)
            self.assertEqual(res_prov["verdict"], "FAIL")

    def test_plan_parallel_chunks_covers_exact_frames(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            scene = root / "scene.json"
            out_mp4 = root / "movie.mp4"
            plan = vp.plan_parallel_chunks(
                scene,
                out_mp4,
                total_frames=100,
                workers=3,
                fps=24,
                profile="std/final",
                with_audio=True,
                explicit_bin="vork",
            )
            self.assertEqual(plan["workers"], 3)
            self.assertEqual(len(plan["chunks"]), 3)
            ranges = [(c["frame_start"], c["frame_end"]) for c in plan["chunks"]]
            self.assertEqual(ranges, [(0, 33), (34, 66), (67, 99)])
            self.assertTrue(all("--no-audio --export-identity" in c["command"] for c in plan["chunks"]))
            self.assertIsNotNone(plan["audio_command"])
            self.assertIn("--frames 100", plan["stitch_command"])
            self.assertIn("--audio", plan["stitch_command"])

    def test_doctor_and_cli_entry_points_handle_missing_binary(self) -> None:
        with patch.object(vp, "resolve_vork_executable", return_value={
            "found": False,
            "executable": None,
            "source": "missing",
            "install_dir": None,
            "python_sdk_dir": None,
            "ts_sdk_dir": None,
            "bundled_skill_dir": None,
            "chunk_export_script": None,
            "checked_locations": [],
        }):
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = vp.main(["doctor", "--skip-gpu-probe"])
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["verdict"], "FAIL")

    def test_cli_license_check_markdown(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = vp.main(["license-check", "--use-case", "commercial_game_media", "--format", "markdown"])
        self.assertEqual(rc, 0)
        self.assertIn("LicenseRef-vork-Preview", buf.getvalue())
        self.assertIn("PASS", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
