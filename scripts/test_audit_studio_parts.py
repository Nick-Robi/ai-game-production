import contextlib
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import partcrafter_clean_wrapper as app


class Parts(unittest.TestCase):
    def test_part_geometry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pipeline = root / "src/pipelines/pipeline_partcrafter.py"
            pipeline.parent.mkdir(parents=True)
            pipeline.touch()
            target = root / "export"
            export = Mock()
            mesh = SimpleNamespace(export=export, area=0.5, vertices=[0, 1, 2], faces=[[0, 1, 2]])
            invalid = SimpleNamespace(export=export, area=0, vertices=[0], faces=[[0, 0, 0]])
            runner = Mock()
            runner.to.return_value = runner
            modules = {
                "torch": Mock(no_grad=contextlib.nullcontext),
                "trimesh": Mock(),
                "src.pipelines.pipeline_partcrafter": Mock(),
                "src.utils.data_utils": Mock(),
            }
            modules["src.pipelines.pipeline_partcrafter"].PartCrafterPipeline.from_pretrained.return_value = runner
            with patch.dict(sys.modules, modules), patch.object(app, "preflight_check", return_value={"valid": True}), \
                    patch.object(app, "verify_repo_commit", return_value="fixture"), \
                    patch.object(app, "_prepare_rgb_image"), patch.object(app, "sha256_file", return_value="fixture"):
                def generate(parts):
                    runner.return_value = SimpleNamespace(meshes=parts)
                    return app.run_partcrafter(partcrafter_repo=root, weights_dir=root, input_image=root / "input",
                                               output_dir=target, num_parts=2, project_root=root)
                for parts in ([mesh], [mesh, None], [mesh, invalid], [mesh, mesh, mesh]):
                    with self.assertRaises(ValueError):
                        generate(parts)
                    export.assert_not_called()
                    self.assertFalse(target.exists())
                self.assertEqual(len(generate([mesh, mesh])["parts"]), 2)

    def test_color_key(self):
        for mode, info, composite in (("RGB", {"transparency": (0, 0, 0)}, True), ("L", {"transparency": 0}, True),
                                      ("RGBA", {}, True), ("P", {"transparency": 1}, True), ("RGB", {}, False)):
            image = Mock(mode=mode, info=info)
            pil = Mock()
            pil.open.return_value = image
            with patch.object(app.importlib, "import_module", return_value=pil):
                app._prepare_rgb_image(Path("unused"))
            self.assertEqual(pil.alpha_composite.called, composite)
            if composite:
                image.convert.assert_called_once_with("RGBA")
                pil.new.assert_called_once_with("RGBA", image.convert.return_value.size, (255, 255, 255, 255))


if __name__ == "__main__":
    unittest.main()
