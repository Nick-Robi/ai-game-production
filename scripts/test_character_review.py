from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import character_retopo_pipeline as pipeline
from scripts import character_face_wrap
from scripts.character_studio import frames, review
from scripts.test_character_retopo_pipeline import _build_box_mesh_parts_glb


class ReviewTests(unittest.TestCase):
    def test_unwrap_stops_on_operator_failure(self):
        bpy = Mock()
        bpy.ops.uv.unwrap.return_value = {"CANCELLED"}
        with self.assertRaises(RuntimeError):
            frames.unwrap(bpy)
        bpy.ops.object.mode_set.assert_called_with(mode="OBJECT")
        bpy.ops.uv.unwrap.side_effect = ValueError("no chart")
        with self.assertRaisesRegex(ValueError, "no chart"):
            frames.unwrap(bpy)
        self.assertEqual(bpy.ops.object.mode_set.call_count, 2)

    def test_finished_operator_can_leave_bad_islands(self):
        bpy = Mock()
        bpy.ops.uv.unwrap.return_value = {"FINISHED"}
        bpy.context.active_object.data.vertices = []
        result = dict(uv_overlap_pairs=0, uncut_marked_seams=0, uv_max_anisotropy=10.2, uv_density_ratio=1)
        with patch.object(frames.uv_metrics, "audit", return_value=result):
            with self.assertRaisesRegex(ValueError, "Unusable unwrap"):
                frames.unwrap(bpy)
            result["uv_max_anisotropy"] = 1
            frames.unwrap(bpy)

    def test_preview_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "123-candidate-abcd1234.ply"
            for name in ("." + path.name, "agent.py", "bad.ply", path.name):
                (root / name).touch()
            self.assertEqual(frames.pending(root, set()), path)
            self.assertIsNone(frames.pending(root, {path.name}))

    def test_distinct_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.glb"
            source.write_bytes(b"original")
            link = source.with_name("alias.glb")
            link.hardlink_to(source)
            for target in (source, link):
                with self.assertRaisesRegex(ValueError, "aliases"):
                    character_face_wrap.remap_glb_uv1(source, target)
                with self.assertRaisesRegex(ValueError, "aliases"):
                    pipeline.run_blender_worker_job(input_mesh=source, output_glb=source.with_name("output.glb"),
                        report_out=target, engine="godot", profile="stylized_humanoid", target_tris=800,
                        use_qremeshify=False)
            self.assertEqual(source.read_bytes(), b"original")

    def test_launch_modes(self):
        for mode in ("watch", "guide", "rig", "compare"):
            args = [mode, "scene.blend"]
            if mode != "watch":
                args.append("revision")
                args.extend(["--source", "High", "--cage", "Low"] if mode == "compare" else ["--mesh", "Body"])
            with patch.object(subprocess, "call", return_value=0) as command:
                review.launch(["--blender", "blender", *args])
            cmd = command.call_args.args[0]
            self.assertIn("--disable-autoexec", cmd)
            self.assertEqual("--background" in cmd, mode in ("compare", "rig"))

    @unittest.skipUnless(pipeline.resolve_blender_binary(), "Blender required")
    def test_staged_job_and_rejected_export(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.glb"
            dest = root / "existing.glb"
            _build_box_mesh_parts_glb(source)
            before = source.read_bytes()
            dest.write_bytes(b"prior")
            args = dict(input_mesh=source, output_glb=dest, engine="godot", profile="stylized_humanoid",
                        target_tris=1200, use_qremeshify=False, stage="segment")
            with patch.object(pipeline, "inspect_rig", return_value={"valid": False, "errors": ["blocked"]}):
                with self.assertRaisesRegex(RuntimeError, "blocked"):
                    pipeline.run_blender_worker_job(**args)
            self.assertEqual(dest.read_bytes(), b"prior")
            report = pipeline.run_blender_worker_job(**args, review_dir=root / "watch")
            self.assertEqual(report["review_status"], "HOLD")
            stages = sorted((root / "watch").glob("*.ply"))
            self.assertIn("-source-", stages[0].name)
            self.assertIn("-candidate-", stages[-1].name)
            self.assertTrue(all(p.read_bytes().startswith(b"ply") for p in stages))
            self.assertEqual(before, source.read_bytes())
            self.assertTrue(dest.read_bytes().startswith(b"glTF"))
