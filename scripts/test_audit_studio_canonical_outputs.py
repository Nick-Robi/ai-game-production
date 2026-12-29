import sys
import unittest
from pathlib import Path
import tempfile
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.character_studio import canonical_base_fixture as app


class Regression(unittest.TestCase):
    def test_cancelled_export(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {"bpy": Mock(), "bmesh": Mock(), "mathutils": Mock()}):
            bpy = sys.modules["bpy"]
            bpy.ops.export_scene.gltf.return_value = {"CANCELLED"}
            with patch.object(app, "_build_mannequin_object", return_value={"object": Mock(), "neck_indices": []}), \
                 patch.object(app, "_create_armature_and_bind"), patch.object(app, "_add_shape_keys"):
                for status in ({"CANCELLED"}, {"FINISHED"}):
                    bpy.ops.wm.save_as_mainfile.return_value = status
                    try:
                        with self.assertRaisesRegex(RuntimeError, "Blender"):
                            app._build_in_blender(Path(tmp), "stylized_anime_vrm", "1.0.0", False)
                    except KeyError:
                        self.fail("Missing save accepted before sidecar creation")
                self.assertFalse(bpy.ops.export_scene.gltf.called)
                path = Path(tmp) / "synthetic"
                app.write_checked(lambda filepath: Path(filepath).write_text("ok") and {"FINISHED"}, path)
                with self.assertRaises(RuntimeError):
                    app.write_checked(lambda filepath: {"FINISHED"}, path)
                self.assertFalse((Path(tmp) / "canonical_domain_v1.json").exists())


if __name__ == "__main__":
    unittest.main()
