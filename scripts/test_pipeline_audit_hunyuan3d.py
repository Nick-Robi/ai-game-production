from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import hunyuan3d_pipeline as api


class RequestAudit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_registration(self):
        fake = dict(derived_outputs=[dict(path="staged.glb")])
        with patch.object(api.ap, "ingest_local_asset", return_value=fake) as ingest:
            with patch.object(api.vp, "record_visual_provenance", return_value={}) as record:
                api.register_hunyuan_asset(self.root / "a.glb", project_root=self.root, asset_id="actor", c2pa_uri="urn:sample")
                self.assertFalse(record.call_args.kwargs["c2pa_signed"])
                self.assertFalse(record.call_args.kwargs["human_authorship_actions"])
                self.assertNotIn("verified clean", ingest.call_args.kwargs.get("trademark_or_rfn_notes", ""))
                api.register_hunyuan_asset(self.root / "a.glb", project_root=self.root, asset_id="actor",
                                           c2pa_signed=True, human_actions=["edit"])
                self.assertTrue(record.call_args.kwargs["c2pa_signed"])
                self.assertEqual(record.call_args.kwargs["human_authorship_actions"], ["edit"])

    def test_export(self):
        script = api.emit_blender_cleanup_script()
        compile(script, "worker", "exec")
        self.assertLess(script.index("calc_loop_triangles()"), script.index("total_tris = sum(len(m.data.loop_triangles) for"))
    def test_unresolved(self):
        image = self.root / "test.png"
        image.write_bytes(b"synthetic")
        bundle = api.build_generation_request(image_paths=[image])
        with patch.dict(api.os.environ, {"TENCENT_TOKENHUB_API_KEY": "fake"}, clear=True):
            with patch.object(api, "urlopen", side_effect=AssertionError("unexpected transport")) as transport:
                with self.assertRaisesRegex(ValueError, "unresolved"):
                    api.execute_tokenhub_request(bundle)
                transport.assert_not_called()
        urls = ["https://example.invalid/a", "https://example.invalid/b"]
        self.assertEqual(api.build_generation_request(image_urls=urls)["payload"]["task_mode"], "multi-image")
        with self.assertRaises(ValueError):
            api.build_generation_request(api_style="classic-ai3d", image_urls=urls)
