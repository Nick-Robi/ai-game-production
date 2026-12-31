from unittest import TestCase

from scripts.studio_render.inventory import has_text


class GuardedText(TestCase):
    def test_exact_fields(self):
        for expected, good, bad in [
            ("0 error(s), 0 warning(s)", "total: 0 error(s), 0 warning(s).", "total: 10 error(s), 0 warning(s)."),
            ("12 faces, 12 tris", "Cube: 12 faces, 12 tris", "Cube: 112 faces, 12 tris"),
            ("8 verts", "Cube: 8 verts, 12 edges", "Cube: 18 verts, 12 edges"),
            ("8 verts", "8 verts", "8.8 verts"),
            ("8 verts", "8 verts", "-8 verts"),
            ("coverage 37.5%", "coverage 37.5%, 8 m", "coverage 137.5%, 8 m"),
            ("location[0]: 2 key(s)", "  location[0]: 2 key(s) 1:0", "location[0]: 12 key(s) 1:0"),
            ("loc (1, 0, 0)", "Cube  loc (1, 0, 0)", "Cube  loc (11, 0, 0)"),
            ("size (2, 2, 2)", "size (2, 2, 2)", "resize (2, 2, 2)"),
            ("Closed pid 27", "Closed pid 27", "Closed pid 270"),
            ("Closed pid 27", "Closed pid 27", "Closed pid 127"),
            ("float[3]", "Object.location: float[3]", "Object.location: float[30]"),
        ]:
            with self.subTest(bad=bad):
                self.assertTrue(has_text({"content": [{"type": "text", "text": good}]}, expected))
                self.assertFalse(has_text({"content": [{"type": "text", "text": bad}]}, expected))
        self.assertFalse(has_text({"content": [{"type": "image", "data": "8 verts"}]}, "8 verts"))
