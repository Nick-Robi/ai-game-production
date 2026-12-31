import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import mobile_audit_helpers as app


class Regression(unittest.TestCase):
    def test_manifest(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertFalse(app.audit_android_bundle(root)["valid"])
            path = root / "bundle.apk"
            with ZipFile(path, "w"):
                pass
            self.assertFalse(app.audit_android_bundle(path)["valid"])
            for contents, valid in ((b"", False), (b"<other/>", False), (b"<manifest/>", True), (b"\x03\x00", True)):
                with ZipFile(path, "w") as bundle:
                    bundle.writestr("AndroidManifest.xml", contents)
                report = app.audit_android_bundle(path)
                self.assertIs(report["valid"], valid)
            self.assertIn("unverified", " ".join(report["warnings"]))
            (root / "AndroidManifest.xml").write_text("<manifest/>")
            self.assertTrue(app.audit_android_bundle(root)["valid"])

    def test_android_preset(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "project.godot").write_text("textures/vram_compression/import_etc2_astc=true\n")
            android = '[preset.0]\nplatform="Android"\n'
            other = '[preset.1]\nplatform="iOS"\narchitectures/arm64-v8a=true\n'
            for options, expected in (("architectures/arm64-v8a=false", False), ("", False),
                                      ("architectures/arm64-v8a=true", True),
                                      ("[preset.0.options]\narchitectures/arm64-v8a = true", True)):
                (root / "export_presets.cfg").write_text(android + options + "\n" + other)
                self.assertIs(app.audit_mobile_project(root, engine="godot")["valid"], expected)


if __name__ == "__main__":
    unittest.main()
