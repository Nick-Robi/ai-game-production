import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import vrm1_rig_guards as app


class Regression(unittest.TestCase):
    def test_outline_index(self):
        for textures, index, ok in (([], 0, False), ([{}], False, False), ([{}], 0, True)):
            mtoon = dict(specVersion="1.0", shadeColorFactor=[1, 1, 1], outlineColorFactor=[0, 0, 0],
                         outlineWidthMode="worldCoordinates", outlineWidthMultiplyTexture={"index": index})
            doc = dict(materials=[{"extensions": {"VRMC_materials_mtoon": mtoon}}], textures=textures)
            self.assertIs(not app.validate_vrm1_extensions(doc, None)[0], ok)

    def spring(self, name="a_Tip", indices=(0, 0, 0, 0)):
        node, collider, group, joint = indices
        sb = dict(specVersion="1.0", colliders=[dict(node=node, shape={"sphere": {}})],
                  colliderGroups=[{"colliders": [collider]}],
                  springs=[dict(colliderGroups=[group], joints=[{"node": joint}])])
        doc = {"nodes": [{"name": name}], "extensions": {"VRMC_springBone": sb}}
        return app.validate_vrm1_extensions(doc, None)[0]

    def test_spring_tip(self):
        self.assertTrue(self.spring(""))
        self.assertFalse(self.spring())

    def test_spring_indices(self):
        for field in (3, 0, 1, 2):
            indices = [0] * 4
            indices[field] = False
            self.assertTrue(self.spring(indices=indices), field)
        self.assertFalse(self.spring())

    def test_bone_budget(self):
        for setting, ok in (("false", False), (False, False), (True, True)):
            doc = dict(extras=dict(bone_texture_skinning=setting), skins=[{"joints": list(range(65))}])
            self.assertIs(not app.validate_vrm1_extensions(doc, None, target_engine="web")[0], ok)

    def test_inline_ring(self):
        good = dict(xyz_m=[0, 0, 0], normal_xyz=[0, 1, 0])
        for vertex in (dict(good, xyz_m=[0, float("nan"), 0]), {}, dict(good, weights=False), dict(good, normal_xyz=[]), good):
            extras = dict(neck_seam_head_ring={"vertices": [vertex] * 24}, neck_seam_body_ring=[good] * 24)
            errors = app.validate_neck_seam_in_gltf({"extras": extras}, None)[0]
            self.assertIs(any("neck_seam" in error for error in errors), vertex is not good)


if __name__ == "__main__":
    unittest.main()
