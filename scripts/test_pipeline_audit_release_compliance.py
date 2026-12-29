from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import release_compliance_pipeline as api


class ReleaseAudit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "game").mkdir()

    def put(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        return path

    def test_licenses(self):
        for ids, ok in [(("MIT", "Apache-2.0"), True), (("MIT", "GPL-3.0-only"), False),
                        (("GPL-3.0-only", "MIT"), False), (("MIT", None), False)]:
            comp = dict(name="sample", licenses=[dict(license=dict(id=value)) for value in ids])
            report = api.audit_sbom(self.put("sbom.json", dict(components=[comp])))
            self.assertEqual(report["valid"], ok)
            self.assertEqual(report["summary"]["components_audited"], 1)

    def scan(self, name, data):
        (self.root / "game" / name).write_text(data)
        return " ".join(api.audit_third_party_compliance(self.root, target="console")["errors"])

    def test_guards(self):
        ref = "using AltTester;\n"
        header = "#if ALT_TESTER && DEVELOPMENT_BUILD\n"
        for code in (header + "#endif\n" + ref, header + "#else\n" + ref + "#endif",
                     header.replace("&&", "||") + ref + "#endif"):
            self.assertIn("AltTester", self.scan("Test.cs", code))
        for guard in (header + ref + "#endif", "#if ALT_TESTER\n#if DEVELOPMENT_BUILD\n" + ref + "#endif\n#endif"):
            self.assertNotIn("AltTester", self.scan("Test.cs", guard))

    def test_build_settings(self):
        for name, dep in [("WITH_FFMPEG", "find_package(OpenCV REQUIRED)"),
                          ("LIBKTX_FEATURE_ETC_UNPACK", "add_subdirectory(deps/KTX-Software)")]:
            setting = f"set({name} OFF)\n"
            self.assertNotIn(name, self.scan("CMakeLists.txt", setting + dep))
            for bad in ("#" + setting, setting + f"set({name} ON)\n", "if(FALSE)\n" + setting + "endif()\n"):
                self.assertIn(name, self.scan("CMakeLists.txt", bad + dep))

    def test_shipping(self):
        row = dict(asset_id="prop", ai_generated=True, generator_model="TRELLIS.2", c2pa_signed="false")
        self.put("game/assets/manifest.spdx.json", dict(assets=[row]))
        ledger = "game/compliance/human_authorship_ledger.json"
        self.put(ledger, dict(entries=[]))
        errors = " ".join(api.audit_ai_compliance(self.root)["errors"])
        self.assertIn("C2PA", errors)
        self.assertIn("missing entry", errors)
        self.put("game/assets/manifest.spdx.json", dict(assets=[dict(row, c2pa_signed=True)]))
        self.put(ledger, dict(entries=[dict(asset_id="prop", human_authorship_actions=["retopo"])]))
        self.assertTrue(api.audit_ai_compliance(self.root)["valid"])

    def test_sections(self):
        def check(**bundle):
            return api.audit_compliance_bundle(self.put("bundle.json", bundle))["valid"]
        self.assertTrue(check(weight_files=[], security=dict(weight_files=["good.safetensors"])))
        self.assertFalse(check(weight_files=[], security=dict(weight_files=["bad.pt"])))
        self.assertFalse(check(models=[], steam=dict(models=["Suno"])))
        self.assertFalse(check(platforms="pc"))

    def test_rider(self):
        for rider, valid in [([], False), ({}, False), ("RIDER-2026", True)]:
            path = self.put("bundle.json", dict(real_person_clone=True, written_rider_id=rider))
            self.assertEqual(api.audit_compliance_bundle(path)["valid"], valid)

    def test_tags(self):
        for tags, bad in [("abcde", True), (["a", "b", "c", "d", "e"], False)]:
            result = api.audit_storefront_manifest(self.put("tags.json", dict(steam_tags=tags)))
            self.assertEqual(any("steam_tags" in msg for msg in result["errors"]), bad)
    def test_notices(self):
        name = api.ANTHROPIC_APACHE2_VENDORED_SKILLS[0]
        for source in (name, "impeccable"):
            skill = self.root / ".agents/skills" / source / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text("Example")
            expected = f"{source}/SKILL.md: missing prominent modification notice"
            self.assertIn(expected, " ".join(api.audit_third_party_compliance(self.root)["errors"]))
            skill.write_text("Modified from the original")
            self.assertNotIn(expected, " ".join(api.audit_third_party_compliance(self.root)["errors"]))

    def test_voice(self):
        row = dict(line_id="a", status="approved_synthetic", generator_model="ElevenLabs-v4",
                   ai_provenance=dict(c2pa_manifest="synthetic"))
        self.put("game/audio/voice_manifest.json", dict(lines=[row]))
        self.assertIn("C2PA", " ".join(api.audit_ai_compliance(self.root)["errors"]))
