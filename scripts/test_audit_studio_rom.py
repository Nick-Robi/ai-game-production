import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.character_studio import modular_rom_audit as app


class Regression(unittest.TestCase):
    def test_observations(self):
        for counts in ({}, {"front": -1}, {"front": []}):
            with self.assertRaises(ValueError):
                app._resolve_magenta_count({"camera_views": counts})
        self.assertEqual(app._resolve_magenta_count({"camera_views": {"front": 0}}), 0)
        self.assertEqual(app.audit_joint_volume({"p": {}})["status"], "FAIL")
        self.assertEqual(app.audit_joint_volume({"p": {"elbow": 1}})["status"], "PASS")

    def simulate(self, visible=True, vertices=True, missing=False, body_group=4):
        body, garment = MagicMock(), MagicMock()
        body.vertex_groups = [NS(name="mask", index=body_group)]
        garment.vertex_groups = [NS(name="spine", index=0), NS(name="mask", index=1)]
        point = MagicMock()
        (point - point).dot.return_value = 1
        garment.matrix_world.__matmul__.return_value = point
        mesh = garment.evaluated_get.return_value.to_mesh.return_value
        mesh.vertices = [NS(co=point, groups=[NS(group=0, weight=1)])] if vertices else []
        bvh = MagicMock()
        bvh.BVHTree.FromPolygons.return_value.find_nearest.return_value = (point, point, 0, 0.001)
        visibility = (lambda lod, pose: {"front": 0}) if visible else None
        options = {}
        if visible and 'measure_visibility' in app.run_blender_multi_lod_rom_audit.__code__.co_varnames:
            options['measure_visibility'] = visibility
        pose = {"missing_bones": ["spine"] if missing else []}
        with patch.dict(sys.modules, {"bpy": MagicMock(), "mathutils.bvhtree": bvh}), \
                patch.object(app, "reset_pose"), patch.object(app, "apply_rom_pose", return_value=pose):
            return app.run_blender_multi_lod_rom_audit(
                MagicMock(), dict.fromkeys(app.LOD_LEVELS, body), dict.fromkeys(app.LOD_LEVELS, garment),
                cull_mask_groups=["mask"], **options)

    def test_measurements(self):
        for kwargs in ({"visible": False}, {"vertices": False}, {"missing": True}):
            result = self.simulate(**kwargs)
            self.assertEqual(result["status"], "FAIL")
            self.assertIn("unverified_evidence", result["hard_cap_defects"])
        self.assertEqual(self.simulate()["status"], "PASS")

    def test_group_owner(self):
        self.assertEqual(self.simulate(body_group=0)["min_signed_sdf_mm"], 1.0)


if __name__ == "__main__":
    unittest.main()
