import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import blender_character_worker as app


class Regression(unittest.TestCase):
    def test_normals_applied(self):
        point = NS(x=0, y=1, z=0)
        obj = NS(data=Mock(vertices=[NS(co=point, normal=point)]))
        setter = obj.data.normals_split_custom_set_from_vertices
        with patch.object(app, "compute_ellipsoid_face_normals", return_value=[(0, 1, 0)]):
            setter.side_effect = RuntimeError("cannot set normals")
            with self.assertRaisesRegex(RuntimeError, "cannot set"):
                app._polish_face_normals(obj)
            setter.side_effect = None
            self.assertTrue(app._polish_face_normals(obj))
            setter.assert_called_with([(0, 1, 0)])
            obj.data.vertices = []
            self.assertFalse(app._polish_face_normals(obj))


if __name__ == "__main__":
    unittest.main()
