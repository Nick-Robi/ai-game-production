from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import mobile_release_pipeline as api


class MobileAudit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "trace.json"

    def soak(self, **fields):
        self.path.write_text(json.dumps(dict(frames_ms=[5, 5], duration_minutes=16, **fields)))
        return api.audit_mobile_soak(self.path, max_ram_mb=500)["valid"]

    def test_peak(self):
        self.assertFalse(self.soak(peak_ram_mb=100, ram_mb_samples=[900]))
        self.assertFalse(self.soak())
        self.assertTrue(api.audit_mobile_soak(self.path)["valid"])
        self.assertTrue(self.soak(peak_ram_mb=100))
        self.assertFalse(self.soak(ram_mb_samples=[float("nan")]))

    def test_thermal(self):
        self.assertFalse(self.soak(peak_ram_mb=100, thermal_states="critical"))
        self.assertTrue(self.soak(peak_ram_mb=100, thermal_states=["normal"]))
        csv = self.path.with_suffix(".csv")
        csv.write_text("timestamp_s,frame_ms,thermal_state\n0,5,normal\n32,,critical\n960,5,normal")
        self.assertFalse(api.audit_mobile_soak(csv)["valid"])

    def test_flags(self):
        play = dict(title="App", short_description="Short", full_description="Text")
        for uses, ok in [(False, True), ("true", False), (None, False), (True, False)]:
            self.path.write_text(json.dumps(dict(platforms=["android"], google_play=play, elf_16kb_verified=True,
                                                 target_api_level=api.MIN_ANDROID_TARGET_SDK, uses_iap=uses)))
            self.assertEqual(api.audit_mobile_storefront(self.path)["valid"], ok)
