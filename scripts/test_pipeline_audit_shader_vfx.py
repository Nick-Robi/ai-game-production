from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import shader_vfx_pipeline as api


class ShaderAudit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.library = self.root / "library"
        self.trace = self.root / "trace.json"

    def test_budget(self):
        for v, ok in [("NaN", False), (3, True)]:
            em = dict(max_particles=10, overdraw_avg=v, near_plane_fade_m=1, supports_reduced_flash=True)
            self.trace.write_text(json.dumps(dict(emitters=[em])))
            self.assertEqual(api.audit_vfx_budget(self.trace)["valid"], ok)

    def test_strobe(self):
        text = "uniform float reduced_flash; float value = sin(TIME * 60.0)"
        self.assertFalse(api.audit_shader_text(text + ";")["valid"])
        self.assertTrue(api.audit_shader_text(text + " * reduced_flash;")["valid"])

    def test_origin(self):
        origin = "// Ported from https://shadertoy.com/view/test\n"
        self.assertFalse(api.audit_shader_text(origin + "// no MIT license provided")["valid"])
        self.assertTrue(api.audit_shader_text("// SPDX-License-Identifier: MIT\n" + origin)["valid"])

    def test_fps(self):
        for fps, frames, ok in [(0, [0, 1], False), (60, [], False), (60, [0, 0], True)]:
            self.trace.write_text(json.dumps(dict(fps=fps, frames=frames)))
            self.assertEqual(api.audit_pse_input(self.trace)["valid"], ok)
        result = api.audit_pse_sequence([(x, 30 * x) for x in [0, 1] * 6])
        self.assertFalse(result["valid"])
        self.assertEqual(result["metrics"]["max_luminance_flashes_1s"], result["metrics"]["max_red_flashes_1s"])

    def test_frames(self):
        for row in ({}, {"luminance": "NaN"}, {"r": 1}, None):
            self.trace.write_text(json.dumps([row, row]))
            self.assertFalse(api.audit_pse_input(self.trace)["valid"])

    def test_order(self):
        seen = []
        for idx in (1, 2, 10):
            (self.root / f"frame{idx}.png").touch()

        def sample(path):
            seen.append(path.stem)
            return [(0, 0)] * (1 if "10" in path.stem else 5)

        with patch.object(api, "_frame_regions_from_png", side_effect=sample):
            result = api.audit_pse_input(self.root)
        self.assertEqual(seen, ["frame1", "frame2", "frame10"])
        self.assertFalse(result["valid"])

    def catalog(self, paths):
        entries = []
        for ref, rel in paths.items():
            f = self.library / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("void main() {}" if "lib/" not in rel else "float a;")
            entries.append(dict(id=ref, title=ref, path=rel, kind="module", collection=rel.split("/")[0]))
        (self.root / "catalog.json").write_text(json.dumps(dict(entries=entries)))

    def assemble(self, ref, **kwargs):
        return api.toolkit_assemble(ref, toolkit_root=self.root, **kwargs)

    def test_study(self):
        self.catalog(dict(tool="sculpt/lib/21_tool.glsl", common="sculpt/lib/00_common.glsl",
                          base="sculpt/lib/16_damgroove.glsl", example="sculpt/examples/tool_studies.glsl"))
        self.assertFalse(self.assemble("tool", with_example=True, defines=["TOOL_STUDY=99"])["valid"])
        numbered = self.assemble("tool", with_example=True)
        direct = self.assemble("example")
        self.assertTrue(numbered["valid"], numbered)
        self.assertTrue(direct["valid"], direct)
        self.assertEqual(numbered["source"], direct["source"])

    def test_ids(self):
        self.catalog(dict(Item="x/a.glsl", item="x/b.glsl"))
        self.assertFalse(self.assemble("Item")["valid"])

    def test_experiment(self):
        self.catalog(dict(scene="volumes/lib/22_scene.glsl", common="volumes/lib/00_common.glsl",
                          base="volumes/examples/experiment_common.glsl", check="volumes/checks/experiments.glsl"))
        self.assertFalse(self.assemble("scene", check="experiments", defines=["STUDY=23"])["valid"])
        auto = self.assemble("check", defines=["STUDY=22"])
        explicit = self.assemble("check", check="experiments", defines=["STUDY=22"])
        self.assertEqual(auto["source"], explicit["source"])

    def test_library(self):
        self.catalog(dict(item="x/a.glsl"))
        original = Path.is_symlink
        with patch.object(Path, "is_symlink", lambda p: p == self.library or original(p)):
            self.assertFalse(self.assemble("item")["valid"])

    def test_main(self):
        self.catalog(dict(test="interfaces/checks/reflection.glsl", render="interfaces/examples/render.glsl"))
        f = self.root / "catalog.json"
        doc = json.loads(f.read_text())
        doc["entries"][0]["assembly_prepend"] = ["interfaces/examples/render.glsl"]
        f.write_text(json.dumps(doc))
        (self.library / "interfaces/examples/render.glsl").write_text("// void main()\nvoid main() {}")
        code = api._strip_c_comments(self.assemble("test")["source"])
        self.assertEqual(code.count("void main()"), 1)
        self.assertIn("void cameraMain()", code)
