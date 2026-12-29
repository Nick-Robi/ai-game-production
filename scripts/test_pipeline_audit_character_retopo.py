from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import character_retopo_pipeline as api


class CharacterAudit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.model = Path(tmp.name) / "mesh.glb"
        self.model.write_bytes(b"synthetic")
    def test_landmarks(self):
        command = ["remap-uv1", str(self.model), str(self.model.with_name("out.glb")), "--landmark-space", "uv0"]
        landmarks = self.model.with_suffix(".json")
        with patch.object(api, "remap_glb_uv1", return_value={}) as remap, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(api.main(command), 1)
            landmarks.write_text(json.dumps({"landmarks_3d": {"a": [1, 2, 3]}}))
            self.assertEqual(api.main(command + ["--landmarks", str(landmarks)]), 1)
            remap.assert_not_called()
            from scripts.character_face_wrap import DEFAULT_STANDARD_FACE_CONTRACT
            landmarks.write_text(json.dumps({"landmarks": DEFAULT_STANDARD_FACE_CONTRACT}))
            self.assertEqual(api.main(command + ["--landmarks", str(landmarks)]), 0)

    def test_weights(self):
        with patch.object(api, "read_glb", return_value=({}, b"")), contextlib.redirect_stdout(io.StringIO()):
            for suffix in ("h5", "onnx", "gguf", "safetensors"):
                self.assertEqual(api.main(["audit", str(self.model), "--weight", "model." + suffix]), int(suffix == "h5"))
        self.assertEqual(api.build_export_kwargs(self.model, engine="godot", allow_web_webp=True)["export_image_format"], "AUTO")
