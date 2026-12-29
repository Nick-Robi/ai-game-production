import sys
import unittest
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.character_studio import adversarial_visual_oracles as app


class Regression(unittest.TestCase):
    def test_render_receipts(self):
        from scripts.character_studio import oracle_render as renderer
        bpy = Mock()
        mesh = NS(name="synthetic")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {"bpy": bpy}):
            folder = Path(tmp)
            bpy.ops.render.render.return_value = {"CANCELLED"}
            with patch.object(renderer, "inspect_strips", side_effect=RuntimeError("cancelled")) as inspect:
                with self.assertRaises(RuntimeError):
                    app.render_adversarial_oracle_strips_in_blender(mesh, folder)
            api, target, dest, size, modes, views = inspect.call_args.args
            self.assertIs(api, bpy)
            self.assertIs(target, mesh)
            self.assertEqual((dest, size, modes), (folder, 512, app.REQUIRED_VLM_STRIPS))
            self.assertEqual(len({v for row in views for v in row}), 32)
            path = folder / "synthetic"
            with self.assertRaises(RuntimeError):
                renderer._capture(bpy, bpy.context.scene, path)
            bpy.ops.render.render.return_value = {"FINISHED"}
            with self.assertRaises(RuntimeError):
                renderer._capture(bpy, bpy.context.scene, path)
            bpy.ops.render.render.side_effect = lambda **kw: path.write_text("frame") and {"FINISHED"}
            renderer._capture(bpy, bpy.context.scene, path)
            self.assertTrue(path.is_file())


if __name__ == "__main__":
    unittest.main()
