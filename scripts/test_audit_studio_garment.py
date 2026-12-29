import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import modular_garment_worker as app


class Regression(unittest.TestCase):
    def test_coverage(self):
        def mask(*equipment):
            parts = [{"part_id": slot, "slot_id": slot} for slot in equipment]
            return app.resolve_interaction_states(parts)["body_cull_regions"]
        for slots in ([], ["top"], ["bottom"], ["footwear"]):
            self.assertEqual(mask(*slots), [])
        self.assertIn("shin_left", mask("bottom", "footwear"))

    def test_solver(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            checkout = root / app.CLOTH_BACKENDS[0]["rel_dir"]
            checkout.mkdir(parents=True)
            (checkout / "README").touch()
            select = app.select_cloth_drape_backend
            for modules in (set(), {"warp"}):
                self.assertFalse(select(repo_root=root, gpu_available=True, available_modules=modules)["requires_gpu"])
            self.assertTrue(select(repo_root=root, gpu_available=True, available_modules={"ac9_cloth_sim"})["requires_gpu"])
            with patch.object(app.importlib.util, "find_spec", side_effect=lambda name: name == "ac9_cloth_sim" or None):
                self.assertFalse(select(repo_root=root, gpu_available=True)["requires_gpu"])

    def test_rigid(self):
        square = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
        rhombus = [*square[:2], (1.5, 0.75 ** 0.5, 0), (0.5, 0.75 ** 0.5, 0)]
        for faces in ([(0, 1, 2, 3)], [(0, 1, 2), (0, 2, 3)]):
            self.assertFalse(app.measure_rigid_isometry(square, rhombus, faces)["passes"])
            self.assertTrue(app.measure_rigid_isometry(square, square, faces)["passes"])

    def test_execution(self):
        route = dict(backend="ac9_cloth_sim", fallback_used=False)
        with patch.dict(sys.modules, {"bmesh": MagicMock(), "bpy": MagicMock()}), \
                patch.object(app, "select_cloth_drape_backend", return_value=route):
            report = app.drape_garment_in_blender("top", "body", preferred_backend="ac9_cloth_sim", gpu_available=True)
            self.assertEqual(report["backend"], "blender_builtin_shrinkwrap_cloth")
            self.assertTrue(report["fallback_used"])
            self.assertEqual(report["selected_backend"], route["backend"])


if __name__ == "__main__":
    unittest.main()
