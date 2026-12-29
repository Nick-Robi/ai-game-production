import sys
import unittest
from pathlib import Path
import struct

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import character_face_wrap as app


class Regression(unittest.TestCase):
    def test_selected_bounds(self):
        head = [(-1, 0, 1), (1, 1, 3)]
        self.assertEqual(app.estimate_geometric_face_landmarks(head + [(100, 0, -1)], [True, True, False]),
                         app.estimate_geometric_face_landmarks(head))
        with self.assertRaises(ValueError):
            app.estimate_geometric_face_landmarks(head, [True])

    def test_accessor_units(self):
        for component, fmt, lo, hi in [(5121, "B", 0, 255), (5123, "H", 0, 65535), (5122, "h", -32768, 32767)]:
            acc = dict(type="VEC2", bufferView=0, count=2, componentType=component, normalized=True, byteOffset=2)
            doc = dict(accessors=[acc], bufferViews=[dict(byteStride=8)])
            data = struct.pack("<2x" + fmt * 2, lo, hi).ljust(10, b" ") + struct.pack("<" + fmt * 2, hi, lo)
            rows = app._read_accessor_vec(doc, data, 0)
            lower = -1.0 if lo else 0.0
            self.assertEqual(rows, [(lower, 1.0), (1.0, lower)])
            acc["normalized"] = False
            self.assertEqual(app._read_accessor_vec(doc, data, 0)[0], (lo, hi))

    def test_landmark_space(self):
        uv = dict(a=(0, 0), b=(0, 1), c=(1, 0), d=(1, 1))
        xyz = {key: (*point, int(key == "a")) for key, point in uv.items()}
        for source in [xyz, {}]:
            try:
                with self.assertRaisesRegex(ValueError, "2D"):
                    app.remap_uv1_coords([(.2, .3)], source, uv)
            except IndexError:
                self.fail("Unchecked TPS dimensions")
        out = app.remap_uv1_coords([(.2, .3)], uv, uv, flip_v_for_gltf=False)
        self.assertAlmostEqual(out[0][0], .2)
        self.assertAlmostEqual(out[0][1], .3)


if __name__ == "__main__":
    unittest.main()
