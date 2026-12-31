from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import voice_audio_pipeline as api


class VoiceAudit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "data.json"
        self.line = dict(character_id="actor", line_id="line", script_rev="r1", locale="en-US", rights_id="ok",
                         status="approved_synthetic", generator_model="ElevenLabs-v4", sync_mode="strict_sync",
                         duration_ms=1000, c2pa_signed=True)

    def manifest(self, rows, **kwargs):
        self.path.write_text(json.dumps(dict(lines=rows)))
        return api.validate_voice_manifest(self.path, **kwargs)

    def test_shape(self):
        self.path.write_text("{}")
        self.assertTrue(api.validate_voice_manifest(self.path))
        self.assertTrue(self.manifest([None]))
        self.assertFalse(self.manifest([]))

    def test_declarations(self):
        self.assertFalse(self.manifest([self.line]))
        self.assertTrue(self.manifest([dict(self.line, c2pa_signed="false")]))
        self.assertTrue(self.manifest([dict(self.line, unauthorized_likeness=False,
                                            ai_provenance=dict(unauthorized_likeness=True))]))

    def test_efforts(self):
        row = dict(self.line, effort_cell="short")
        self.assertTrue(self.manifest([row] * 4))
        self.assertFalse(self.manifest([dict(row, take=n) for n in range(4)]))

    def test_audio_root(self):
        root = self.root / "audio"
        root.mkdir()
        (self.root / "test.wav").write_bytes(b"x")
        self.assertTrue(self.manifest([dict(self.line, filename="../test.wav")], audio_root=root))
        (root / "test.wav").write_bytes(b"x")
        self.assertFalse(self.manifest([dict(self.line, filename="test.wav")], audio_root=root))

    def test_drift(self):
        dub = dict(self.line, locale="fr")
        self.assertTrue(self.manifest([dub]))
        self.assertTrue(self.manifest([dict(dub, sync_mode="strict_synC")]))
        self.assertFalse(self.manifest([self.line, dub]))

    def visemes(self, first, second):
        frames = [dict(row, weights=dict(jawOpen=0.5)) for row in (first, second)]
        self.path.write_text(json.dumps(frames))
        return api.audit_viseme_sidecar(self.path)["valid"]

    def test_units(self):
        self.assertFalse(self.visemes(dict(t_s=1), dict(t_ms=500)))
        self.assertTrue(self.visemes(dict(t_ms=500), dict(t_s=1)))
        self.assertFalse(self.visemes(dict(frame=0), dict(t_s=1)))

    def test_offset(self):
        self.assertFalse(self.visemes(dict(t_ms=0, offset_ms=100), dict(t_ms=10)))
        self.assertTrue(self.visemes(dict(t_ms=0, offset_ms=10), dict(t_ms=10)))
    def test_limits(self):
        with patch.object(api, "read_pcm_wav", side_effect=ValueError("decoded")) as decoder:
            self.assertFalse(api.analyze_wav(self.path, target_lkfs=float("nan"))["valid"])
            self.assertFalse(api.audit_music_loop(self.path, bpm=100, max_seam_delta=float("nan"))["valid"])
            decoder.assert_not_called()

    def test_stereo(self):
        good = [0.0004] * 4800 + [0.08, -0.08] * 7200 + [0.0004] * 4800
        data = dict(sample_rate=48000, bit_depth=24, n_channels=2, channels=[good, good.copy()],
                    n_frames=len(good), duration_ms=500)
        with patch.object(api, "read_pcm_wav", return_value=data):
            self.assertTrue(api.analyze_wav(self.path, check_vo_handles=True, lkfs_tolerance=100)["valid"])
            data["channels"][1][:4800] = [0.02] * 4800
            result = api.analyze_wav(self.path, check_vo_handles=True, lkfs_tolerance=100)
            self.assertIn("Room-tone", " ".join(result["errors"]))
